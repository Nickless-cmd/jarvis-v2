"""End-to-end regressionstests for Active Pursuit-vejen (mål → skridt → evaluering → næste skridt).

Alle tests kører mod rigtig isoleret SQLite-DB (``isolated_runtime``) — ingen DB-mocks.
Testene beviser både selve kæden og at de levende indgangsveje (``heartbeat_phases.act_phase``,
``governance_bootstrap`` + ``periodic_jobs_scheduler`` og ``heartbeat_sections``) faktisk
kalder kæden og læser skridtet/evalueringen tilbage. Fjernes kaldet, fejler testene.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from core.runtime import db_goal_pursuit, db_goals
from core.services import goal_pursuit, initiative_queue, long_horizon_goals


def test_umaalt_baseline_er_ikke_fremgang(isolated_runtime):
    goal = db_goals.create_goal(title="Mål med manglende måling")
    gid = goal["goal_id"]
    db_goals.append_goal_update(goal_id=gid, note="ingen måling", measured=False)
    step = goal_pursuit.register_pursuit_step(
        db_goals.get_goal(gid), step_title="Undersøg målets dækningsgrundlag"
    )
    db_goals.append_goal_update(goal_id=gid, note="målt igen", absolute_progress=30)
    result = goal_pursuit.evaluate_pursuit_step(step["step_id"], force=True)
    assert result["outcome"] == "measurement_gap"
    assert result["moved_goal"] is False and result["progress_delta"] == 0


def test_umaalt_mellem_to_maalte_er_ikke_fremgang(isolated_runtime):
    goal = db_goals.create_goal(title="Mål med afbrudt måling")
    gid = goal["goal_id"]
    db_goals.append_goal_update(goal_id=gid, note="baseline", absolute_progress=20)
    step = goal_pursuit.register_pursuit_step(
        db_goals.get_goal(gid), step_title="Undersøg målets dækningsgrundlag"
    )
    db_goals.append_goal_update(goal_id=gid, note="ingen måling", measured=False)
    db_goals.append_goal_update(goal_id=gid, note="målt igen", absolute_progress=30)
    result = goal_pursuit.evaluate_pursuit_step(step["step_id"], force=True)
    assert result["outcome"] == "measurement_gap"
    assert result["moved_goal"] is False and result["progress_delta"] == 0


def test_ende_til_ende_maal_til_skridt_til_evaluering_til_naeste_skridt(isolated_runtime):
    """Fuld kæde mod rigtig DB: opret mål → udled + registrér skridt → mål effekt → næste skridt."""
    goal = long_horizon_goals.create_goal(
        title="Bevis pålidelighed over tid",
        description="Tick-kvalitet skal op over 75. R2 heed-rate over 80%.",
        priority=100,
        created_by="test",
    )
    gid = goal["goal_id"]
    long_horizon_goals.update_goal(
        goal_id=gid,
        note=(
            "Ugentlig måling (vindue 7 d):\n"
            "- tick-kvalitet: 93.2/100 (mål ≥75/100) ✓\n"
            "- heed-rate: 36% (mål ≥80%) ✗\n"
            "→ 45% — sat af det svageste led: heed-rate"
        ),
        progress_delta=45,
        source="goal_reporter",
    )

    # Runde 1: vælg mål → udled skridt rettet mod svageste led → registrér i initiative_queue.
    r1 = goal_pursuit.run_goal_pursuit_cycle()
    assert r1["status"] == "ok"
    assert r1["goal_id"] == gid
    assert r1["evaluation"] is None
    step1 = r1["step"]
    assert step1 is not None
    assert step1["status"] == "open"
    assert step1["baseline_progress_pct"] == 45
    assert "heed-rate" in step1["step_title"].lower()
    init1_id = step1["initiative_id"]
    assert init1_id.startswith("init-")

    # Bevis at skridtet faktisk ligger i en kø der læses af heartbeat + synlig chat.
    pending = initiative_queue.get_pending_initiatives()
    assert any(
        p["initiative_id"] == init1_id and p["source"] == "goal_pursuit"
        for p in pending
    ), f"Skridtet mangler i pending initiatives: {pending}"
    prompt_sec = initiative_queue.initiatives_prompt_section()
    assert prompt_sec is not None and step1["step_title"][:40] in prompt_sec

    # Idempotens: kaldes kæden igen mens skridtet stadig venter og er friskt, spammes intet nyt.
    r_wait = goal_pursuit.run_goal_pursuit_cycle()
    assert r_wait["status"] == "waiting"
    assert r_wait["step"] is None
    assert len(db_goal_pursuit.list_pursuit_steps(goal_id=gid)) == 1

    # Simulér reel udførelse + målbar fremgang i DB (45% → 65%).
    assert initiative_queue.mark_acted(
        init1_id, action_summary="Skærpede verification-gate og verificerede heed-rate-stigning"
    )
    long_horizon_goals.update_goal(
        goal_id=gid,
        note=(
            "Ugentlig måling (vindue 7 d):\n"
            "- tick-kvalitet: 94/100 ✓\n"
            "- heed-rate: 52% (mål ≥80%) ✗\n"
            "→ 65% — sat af det svageste led: heed-rate"
        ),
        progress_delta=20,
        source="goal_reporter",
    )

    # Runde 2: evaluér skridt 1 (målte +20%!) → gem evaluering → udled + registrér skridt 2.
    r2 = goal_pursuit.run_goal_pursuit_cycle()
    assert r2["status"] == "ok"
    ev = r2["evaluation"]
    assert ev is not None
    assert ev["evaluated"] is True
    assert ev["moved_goal"] is True
    assert ev["progress_delta"] == 20
    assert ev["outcome"] == "moved"

    # Tjek at evalueringen er persisteret i SQLite på skridt 1.
    step1_after = db_goal_pursuit.get_pursuit_step(step1["step_id"])
    assert step1_after is not None
    assert step1_after["status"] == "evaluated"
    assert step1_after["moved_goal"] is True
    assert step1_after["evaluated_progress_pct"] == 65
    assert step1_after["progress_delta"] == 20
    assert step1_after["initiative_status"] == "acted"
    assert step1_after["next_step_hint"]

    # Tjek at skridt 2 er oprettet med nyt baseline (65%) og registreret i køen.
    step2 = r2["step"]
    assert step2 is not None
    assert step2["step_id"] != step1["step_id"]
    assert step2["baseline_progress_pct"] == 65
    assert step2["initiative_id"] != init1_id
    assert "65%" in step2["step_title"]

    # Tjek at næste tur faktisk kan læse både aktivt skridt og seneste evaluering.
    hb_line = goal_pursuit.format_pursuit_for_heartbeat()
    assert "aktivt skridt:" in hb_line
    assert "seneste evaluering: moved (+20%)" in hb_line
    assert "næste:" in hb_line

    # Tjek at goal_get / get_goal_with_history også ser pursuit-historikken.
    full = long_horizon_goals.get_goal_with_history(gid)
    assert full is not None
    assert len(full["pursuit_steps"]) == 2


def test_ingen_fremgang_skifter_vinkel_og_gemmer_evaluering(isolated_runtime):
    """Hvis et udført skridt ikke rykkede målet, må evalueringen sige no_movement og skifte vinkel."""
    goal = long_horizon_goals.create_goal(
        title="Hæv svarhastighed på heartbeat",
        description="Mål og reducer p95-latens i heartbeat-tikket.",
        priority=85,
    )
    r1 = goal_pursuit.run_goal_pursuit_cycle(goal_id=goal["goal_id"])
    step1 = r1["step"]
    assert step1 is not None

    # Initiativet udføres, men ingen progress_delta blev logget på målet.
    assert initiative_queue.mark_acted(
        step1["initiative_id"], action_summary="Kiggede på logs uden målt ændring"
    )

    r2 = goal_pursuit.run_goal_pursuit_cycle(goal_id=goal["goal_id"])
    assert r2["status"] == "ok"
    ev = r2["evaluation"]
    assert ev["outcome"] == "no_movement"
    assert ev["moved_goal"] is False
    assert ev["progress_delta"] == 0

    step2 = r2["step"]
    assert step2 is not None
    assert step2["step_title"].lower() != step1["step_title"].lower()


def test_afvist_initiativ_evalueres_som_declined_og_planlaegger_nyt_skridt(isolated_runtime):
    """Et afvist initiativ skal lukkes som declined med årsagen bevaret til næste skridt."""
    goal = long_horizon_goals.create_goal(
        title="Ryd op i gamle mål-tabeller",
        description="Afklar hvilke mål-tabeller der stadig bruges.",
        priority=60,
    )
    r1 = goal_pursuit.run_goal_pursuit_cycle(goal_id=goal["goal_id"])
    step1 = r1["step"]
    assert step1 is not None

    assert initiative_queue.decline_initiative(
        step1["initiative_id"], reason="for bredt omfang til ét tick"
    )

    r2 = goal_pursuit.run_goal_pursuit_cycle(goal_id=goal["goal_id"])
    assert r2["status"] == "ok"
    assert r2["evaluation"]["outcome"] == "declined"
    assert r2["evaluation"]["moved_goal"] is False

    stored1 = db_goal_pursuit.get_pursuit_step(step1["step_id"])
    assert stored1 is not None
    assert "for bredt omfang" in stored1["evaluation_note"]
    assert "for bredt omfang" in stored1["next_step_hint"]
    assert r2["step"] is not None
    assert r2["step"]["step_title"].lower() != step1["step_title"].lower()


def test_allerede_udfoert_afvisning_giver_backoff_ikke_nyt_skridt(isolated_runtime):
    """En afvisning der skyldes en gammel «allerede-udfoert»-blokering må ikke give
    et nyt identisk skridt med det samme — køen afviser det uanset ordlyden.

    Målt 1/1-2027: samme opgave blev skubbet 35 gange i døgnet (37 skridt, 32
    declined) fordi hver afvisning straks blev afløst af et nyt skridt.
    """
    goal = long_horizon_goals.create_goal(
        title="Bevis pålidelighed over tid",
        description="Tick-kvalitet skal op over 75.",
        priority=100,
    )
    gid = goal["goal_id"]
    r1 = goal_pursuit.run_goal_pursuit_cycle(goal_id=gid)
    step1 = r1["step"]
    assert step1 is not None

    assert initiative_queue.decline_initiative(
        step1["initiative_id"],
        reason="koordineret: allerede-udfoert (task task-e7c2d3de86d9 done)",
    )

    # Runde 2: skridtet evalueres som declined — men intet nyt skridt oprettes.
    r2 = goal_pursuit.run_goal_pursuit_cycle(goal_id=gid)
    assert r2["evaluation"]["outcome"] == "declined"
    assert r2["status"] == "backoff"
    assert r2["step"] is None
    assert len(db_goal_pursuit.list_pursuit_steps(goal_id=gid)) == 1

    # Runde 3: efter fristen (24 t) må cyklussen gerne prøve igen.
    later = datetime.now(UTC) + timedelta(hours=25)
    r3 = goal_pursuit.run_goal_pursuit_cycle(goal_id=gid, now=later)
    assert r3["status"] == "ok"
    assert r3["step"] is not None
    assert len(db_goal_pursuit.list_pursuit_steps(goal_id=gid)) == 2


def test_foraeldet_ventende_skridt_evalueres_som_blocked(isolated_runtime):
    """Et åbent skridt der aldrig blev taget inden for tidsvinduet skal ikke fryse målet for evigt."""
    goal = long_horizon_goals.create_goal(
        title="Styrk hukommelseskonsolidering",
        priority=70,
    )
    r1 = goal_pursuit.run_goal_pursuit_cycle(goal_id=goal["goal_id"])
    step1 = r1["step"]
    assert step1 is not None

    future = datetime.now(UTC) + timedelta(hours=26)
    r2 = goal_pursuit.run_goal_pursuit_cycle(
        goal_id=goal["goal_id"], stale_after_hours=24.0, now=future
    )
    assert r2["status"] == "ok"
    assert r2["evaluation"]["outcome"] == "blocked"
    assert r2["evaluation"]["moved_goal"] is False
    assert r2["step"] is not None
    assert r2["step"]["step_id"] != step1["step_id"]


def test_vaelger_hoejeste_prioritet_og_derefter_aeldste_fremskridt(isolated_runtime):
    """Ved flere aktive mål vælges højeste prioritet, og ved lighed det mest forsømte mål."""
    g_low = long_horizon_goals.create_goal(title="Lav prioritet", priority=20)
    g_hi_fresh = long_horizon_goals.create_goal(title="Høj prio frisk", priority=90)
    g_hi_stale = long_horizon_goals.create_goal(title="Høj prio forsømt", priority=90)

    long_horizon_goals.update_goal(
        goal_id=g_hi_fresh["goal_id"], note="frisk fremgang", progress_delta=10, source="test"
    )
    # Sæt forsømt mål kunstigt tilbage i tid så det tydeligt har ældre fødsel/fremskridt.
    old_ts = (datetime.now(UTC) - timedelta(days=30)).isoformat()
    with db_goals.connect() as conn:
        conn.execute(
            "UPDATE long_horizon_goals SET created_at = ?, updated_at = ? WHERE goal_id = ?",
            (old_ts, old_ts, g_hi_stale["goal_id"]),
        )
        conn.commit()

    picked = goal_pursuit.select_active_goal()
    assert picked is not None
    assert picked["goal_id"] == g_hi_stale["goal_id"]
    assert picked["goal_id"] != g_low["goal_id"]


def test_act_phase_kalder_pursuit_kaeden_mod_rigtig_db(isolated_runtime):
    """BEVIS FOR AT KÆDEN FAKTISK KALDES: ``act_phase`` opretter pursuit-skridt + initiativ i DB.

    Fjernes ``run_goal_pursuit_cycle()``-kaldet fra ``heartbeat_phases.act_phase``,
    fejler denne test direkte — intet mock skjuler en afbrudt ledning.
    """
    from core.services.heartbeat_phases import act_phase

    goal = long_horizon_goals.create_goal(
        title="Hold aktive mål i bevægelse",
        description="Minst ét målrettet skridt registreres i køen pr. cyklus.",
        priority=95,
    )

    with (
        patch("core.services.visible_stream_gate.visible_streaming", return_value=False),
        patch("core.services.heartbeat_phases._user_active_recently", return_value=False),
        patch("core.services.heartbeat_phases._inner_tick_during_chat_enabled", return_value=True),
        patch("core.services.heartbeat_phases._propose_skill_chains_in_idle", return_value=[]),
        patch("core.services.heartbeat_runtime.run_heartbeat_tick") as fake_tick,
    ):
        fake_tick.return_value = type("R", (), {"status": "ok", "tick": {}})()
        res = act_phase(
            signals={"active_goals": [goal]},
            reflection={"activity_level": "normal", "priorities": ["advance_goals"]},
        )

    assert res["kind"] == "tick_dispatched"
    assert res["goal_pursuit"]["status"] == "ok"

    steps = db_goal_pursuit.list_pursuit_steps(goal_id=goal["goal_id"])
    assert len(steps) == 1
    assert steps[0]["status"] == "open"
    pending = initiative_queue.get_pending_initiatives()
    assert any(p["initiative_id"] == steps[0]["initiative_id"] for p in pending)


def test_periodic_scheduler_og_governance_bootstrap_ejer_goal_pursuit(isolated_runtime, monkeypatch):
    """``goal_pursuit`` skal både være skemalagt og registreret som job-handler mod rigtig DB."""
    from core.services import governance_bootstrap, jobs_engine, periodic_jobs_scheduler

    assert "goal_pursuit" in periodic_jobs_scheduler._SCHEDULE

    registered: dict = {}
    monkeypatch.setattr(
        jobs_engine, "register_handler", lambda kind, fn: registered.__setitem__(kind, fn)
    )
    governance_bootstrap.ensure_default_job_handlers()
    assert "goal_pursuit" in registered

    goal = long_horizon_goals.create_goal(
        title="Sikr periodisk målforfølgelse",
        priority=80,
    )
    out = registered["goal_pursuit"]({"reason": "periodic-scheduled"})
    assert out["status"] == "ok"
    assert out["result"]["status"] == "ok"

    steps = db_goal_pursuit.list_pursuit_steps(goal_id=goal["goal_id"])
    assert len(steps) == 1
    assert steps[0]["initiative_id"]


def test_heartbeat_sections_injicerer_goal_pursuit_linje(isolated_runtime):
    """Næste heartbeat-tur skal faktisk se ``goal_pursuit:``-linjen i sin prompt-sektion."""
    from core.services.prompt_sections.heartbeat_sections import _heartbeat_living_context_line

    goal = long_horizon_goals.create_goal(
        title="Gør fremdrift synlig mellem ture",
        priority=85,
    )
    r1 = goal_pursuit.run_goal_pursuit_cycle(goal_id=goal["goal_id"])
    step1 = r1["step"]
    assert step1 is not None

    section = _heartbeat_living_context_line({})
    assert "goal_pursuit:" in section
    assert step1["initiative_id"] in section


def test_akse_skift_taeller_ikke_som_fremgang(isolated_runtime):
    """Et spring hen over et omdefineret nævner er ikke fremgang.

    Målt 13/12-2026 på det levende mål: tre skridt fik +7, +28 og +1 fordi
    nævneren skiftede (heed → readback), ikke fordi adfærden ændrede sig.
    Springet skal stadig stå i rækken som et MÅLT spring — men ikke som
    ``moved``, for det er den påstand løkken bygger videre på.
    """
    goal = long_horizon_goals.create_goal(title="Akse-test", priority=100, created_by="test")
    gid = goal["goal_id"]

    db_goals.append_goal_update(
        goal_id=gid, note="heed: 20%", progress_delta=20, axis="heed", source="goal_reporter"
    )
    step = db_goal_pursuit.create_pursuit_step(
        goal_id=gid,
        step_title="Mål det svageste led",
        baseline_progress_pct=20,
        baseline_axis="heed",
    )

    # Nævneren omdefineres, og tallet springer 20 → 55 uden at adfærden ændres.
    db_goals.append_goal_update(
        goal_id=gid,
        note="readback: 55%",
        absolute_progress=55,
        axis="readback_60m",
        source="goal_reporter",
    )

    ev = goal_pursuit.evaluate_pursuit_step(step["step_id"], force=True)

    assert ev["evaluated"] is True
    assert ev["moved_goal"] is False, "et akse-skift må ikke meldes som fremgang"
    assert ev["outcome"] == "axis_redefined"
    assert ev["step"]["progress_delta"] == 35, "springet skal stadig være målt"
    assert "omdefineret" in ev["step"]["evaluation_note"]
    assert "heed" in ev["step"]["evaluation_note"]


def test_samme_akse_taeller_som_fremgang(isolated_runtime):
    """Kontrol: uden akse-skift er det samme spring stadig fremgang."""
    goal = long_horizon_goals.create_goal(title="Akse-kontrol", priority=100, created_by="test")
    gid = goal["goal_id"]

    db_goals.append_goal_update(
        goal_id=gid, note="heed: 20%", progress_delta=20, axis="heed", source="goal_reporter"
    )
    step = db_goal_pursuit.create_pursuit_step(
        goal_id=gid,
        step_title="Mål det svageste led",
        baseline_progress_pct=20,
        baseline_axis="heed",
    )
    db_goals.append_goal_update(
        goal_id=gid, note="heed: 55%", absolute_progress=55, axis="heed", source="goal_reporter"
    )

    ev = goal_pursuit.evaluate_pursuit_step(step["step_id"], force=True)

    assert ev["moved_goal"] is True
    assert ev["outcome"] == "moved"


def test_ukendt_baseline_akse_slaar_ikke_alarm(isolated_runtime):
    """En tom baseline betyder «ukendt», ikke «uændret» — rækker fra før 13/12."""
    goal = long_horizon_goals.create_goal(title="Akse-ukendt", priority=100, created_by="test")
    gid = goal["goal_id"]

    db_goals.append_goal_update(
        goal_id=gid, note="20%", progress_delta=20, source="goal_reporter"
    )
    step = db_goal_pursuit.create_pursuit_step(
        goal_id=gid, step_title="Mål noget", baseline_progress_pct=20
    )
    db_goals.append_goal_update(
        goal_id=gid, note="55%", absolute_progress=55, axis="readback_60m", source="goal_reporter"
    )

    ev = goal_pursuit.evaluate_pursuit_step(step["step_id"], force=True)

    assert ev["moved_goal"] is True, "uden en kendt baseline er der intet skift at afvise"
    assert ev["outcome"] == "moved"


# ── Reporterens dom må ikke drukne i mine egne målinger (13/12-2026) ─────────
#
# Målt i drift: `goal_reporter` skrev «→ N% — sat af det svageste led: X» i
# 23 af 25 noter, men `derive_next_step` læste kun de tre nyeste updates uanset
# kilde. Mine egne `measurement`-noter (8 af de seneste 8) skubbede reporterens
# note ud, `weakest` blev tom, og generatoren faldt til `hint`-grenen — hvor
# hint er MIN EGEN sætning fra forrige runde. Resultatet var 156 skridt hvor
# 71,8% endte som no_movement, og hver titel var en genbrugt sætning.
# Uden prioriteringen nedenfor fejler denne test.

def test_reporterens_svageste_led_vinder_over_nyere_maale_noter():
    goal = {"goal_id": "g1", "title": "Bevis pålidelighed over tid", "progress_pct": 57}
    recent = [
        {"source": "measurement", "note": "Runde 6 — målte aksen igen, ingen ændring."},
        {"source": "measurement", "note": "Runde 5 — undersøgte vinduet."},
        {"source": "measurement", "note": "Runde 4 — kiggede på nævneren."},
        {
            "source": "goal_reporter",
            "note": "→ 57% — sat af det svageste led: dækning",
        },
    ]
    prev = [
        {
            "step_id": "s-prev",
            "status": "evaluated",
            "outcome": "no_movement",
            "step_title": "Forrige skridt",
            "next_step_hint": "Skift vinkel og prøv igen",
        }
    ]
    out = goal_pursuit.derive_next_step(goal, recent_updates=recent, previous_steps=prev)
    # Skridtet skal ramme det MÅLTE svage led — ikke genbruge hintet.
    assert "dækning" in out["step_title"]
    assert "Afprøv ny vinkel" not in out["step_title"]
    assert "dækning" in out["rationale"]


def test_uden_reporter_note_falder_den_tilbage_paa_hintet():
    """Modstykket: findes der ingen reporter-dom, må generatoren gerne bruge hintet.

    Rettelsen må ikke gøre `weakest` til noget den ikke er.
    """
    goal = {"goal_id": "g2", "title": "Bevis pålidelighed over tid", "progress_pct": 57}
    recent = [{"source": "measurement", "note": "Runde 6 — ingen ændring."}]
    prev = [
        {
            "step_id": "s-prev",
            "status": "evaluated",
            "outcome": "no_movement",
            "step_title": "Forrige skridt",
            "next_step_hint": "Undersøg vinduet",
        }
    ]
    out = goal_pursuit.derive_next_step(goal, recent_updates=recent, previous_steps=prev)
    assert "Undersøg vinduet" in out["step_title"]


# ── «Runde N» skal være forsøgsnummeret, ikke vinduesstørrelsen ─────────────
#
# `previous_steps` hentes med limit=5. Uden `attempt_total` blev «runde N»
# derfor altid 5 — mens målet havde 156 skridt. Tallet stod i titlen på hver
# tur i Bjørns kø.

def test_runde_nummer_kommer_fra_historikken_ikke_vinduet():
    goal = {"goal_id": "g3", "title": "Bevis pålidelighed over tid", "progress_pct": 57}
    prev = [
        {"step_id": f"s{i}", "status": "evaluated", "outcome": "no_movement",
         "step_title": f"Skridt {i}"}
        for i in range(4)
    ]
    uden = goal_pursuit.derive_next_step(goal, recent_updates=[], previous_steps=prev)
    assert "runde 5" in uden["step_title"]          # vinduesstørrelse — den gamle adfærd

    med = goal_pursuit.derive_next_step(
        goal, recent_updates=[], previous_steps=prev, attempt_total=156
    )
    assert "runde 157" in med["step_title"]          # det faktiske forsøgsnummer


def test_count_pursuit_steps_taeller_hele_historikken(isolated_runtime):
    goal = long_horizon_goals.create_goal(
        title="Tæl skridt", description="test", created_by="test"
    )
    gid = goal["goal_id"]
    for i in range(7):
        db_goal_pursuit.create_pursuit_step(
            goal_id=gid, step_title=f"Skridt {i}", rationale=""
        )
    assert db_goal_pursuit.count_pursuit_steps(gid) == 7
    # Vinduet på 5 må ikke sætte tallet.
    assert len(db_goal_pursuit.list_pursuit_steps(goal_id=gid, limit=5)) == 5


def test_skridttekst_viser_ikke_maalt_aldrig_nul_procent(isolated_runtime):
    g = db_goals.create_goal(title="Tekstmål")
    gid = g["goal_id"]
    db_goals.append_goal_update(goal_id=gid, note="start", absolute_progress=40)
    goal = db_goals.get_goal(gid)
    assert "(40%" in goal_pursuit.derive_next_step(goal)["step_title"]
    db_goals.append_goal_update(goal_id=gid, note="ingen måling", measured=False)
    step = goal_pursuit.derive_next_step(db_goals.get_goal(gid))
    assert "ikke målt" in step["step_title"] and "0%" not in step["step_title"]
    db_goals.append_goal_update(goal_id=gid, note="igen", absolute_progress=55)
    assert "(55%" in goal_pursuit.derive_next_step(db_goals.get_goal(gid))["step_title"]
