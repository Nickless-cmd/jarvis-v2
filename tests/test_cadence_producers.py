"""Minimal tests for cadence_producers (coverage-gate + B-batch-2 observe smoke).

Den tunge produce_signals_from_run rører DB + mange daemons; her dækker vi import +
hjælpere + at heartbeat-producer-observe-nerven er registreret.
"""
from __future__ import annotations


def test_module_imports():
    from core.services import cadence_producers as cp
    assert hasattr(cp, "produce_signals_from_run")


def test_meaningful_run_topic_is_str():
    from core.services.cadence_producers import _meaningful_run_topic
    out = _meaningful_run_topic("Jarvis kører på localhost nu")
    assert isinstance(out, str)


def test_cadence_producers_nerve_in_catalog():
    from core.services import central_catalog as cc
    names = [n.name for n in cc.by_cluster("stream")]
    assert "cadence_producers" in names
    assert "notification_route" in names


def test_tick_frozen_detectors_cadence(isolated_runtime):
    # LivingNeuron Fase B: emergence hver 30., contradiction hver 20., ellers no-op. Self-safe.
    from core.services.cadence_producers import tick_frozen_detectors
    off = tick_frozen_detectors(7)   # hverken 15, 20 el. 30
    assert off == {"emergence": 0, "contradiction": 0}
    both = tick_frozen_detectors(60)  # 15, 20 OG 30 → emergence+contradiction+boredom
    assert {"emergence", "contradiction"} <= set(both)
    assert both.get("boredom") == 1
    # må aldrig kaste selv på skæve tal
    tick_frozen_detectors(0)
    tick_frozen_detectors(20)
    tick_frozen_detectors(30)


# ---------------------------------------------------------------------------
# Verdensmodellen skal kunne merge — ellers er den en logfil
#
# canonical_key var `world-model:run:{run_id}` — unik pr. tur. Merge-opslaget
# sker PÅ canonical_key, så det kunne aldrig finde en eksisterende række. Hver
# tur gav en ny `active` post, og tabellen voksede til 16.747 rækker hvor 16.746
# var samme boilerplate. 16.707 af dem kunne ikke nås af nogen kodesti.
# ---------------------------------------------------------------------------


def _kilde() -> str:
    import inspect

    from core.services import cadence_producers

    return inspect.getsource(cadence_producers)


def test_verdensmodellen_noegles_paa_emne_ikke_paa_run():
    kilde = _kilde()
    assert 'canonical_key=f"world-model:topic:{topic_slug}"' in kilde, (
        "verdensmodellens canonical_key er ikke emne-baseret — så kan merge "
        "aldrig finde en eksisterende antagelse"
    )
    assert 'canonical_key=f"world-model:run:{run_id}"' not in kilde, (
        "run_id er tilbage i canonical_key — det gør nøglen unik pr. tur og "
        "gør tabellen til en append-only kopi af chat-loggen"
    )


def test_verdensmodellen_gates_paa_at_der_ER_et_emne():
    """En triviel besked («ok», «tak») er ikke en antagelse om verden."""
    import re

    kilde = _kilde()
    i = kilde.find('canonical_key=f"world-model:topic:{topic_slug}"')
    assert i > 0
    foran = kilde[max(0, i - 600):i]
    assert re.search(r"if\s+topic_slug\s*:", foran), (
        "world-model-blokken er ikke gatet på topic_slug"
    )


def test_titlen_er_emnet_ikke_brugerens_raa_besked():
    """Titlen blev serveret tilbage som «dominerende verdenstråd» — altså hans
    samtalepartners sidste sætning præsenteret som en uafhængig observation."""
    kilde = _kilde()
    i = kilde.find('canonical_key=f"world-model:topic:{topic_slug}"')
    blok = kilde[i:i + 900]
    assert "title=meaningful_topic[:80]" in blok
    assert "title=user_message[:80]" not in blok


def test_fladen_viser_HELE_registret_ikke_en_frossen_liste():
    """15/9-2026: fladen viste 11 haardkodede navne mod 119 registrerede."""
    from core.services import internal_cadence as ic
    from core.services.cadence_producers import build_cadence_producers_surface

    ic._ensure_producers_registered()
    flade = build_cadence_producers_surface()

    assert flade["antal"] == len(ic._producers)
    assert set(flade["producers"]) == set(ic._producers)
    assert len(flade["producers"]) > 11
    # Formen er uaendret for eksisterende laesere, og grafen staar der stadig.
    assert all(isinstance(n, str) for n in flade["producers"])
    assert "afhaengighedsgraf" in flade
    detalje = flade["producer_detaljer"][0]
    assert {"name", "priority", "cooldown_minutes", "depends_on"} <= set(detalje)


# ── Droemme-hypotesens EMNE (25/9-2026) ──────────────────────────────────
#
# Indtil i dag skrev 13e `dream:topic:{slug af Bjoerns besked}`. Droemme-kaeden
# foejer paa emne — hypotese moeder maal eller fokus i SAMME emne — saa en
# samtale-slug kan aldrig moede noget. Maalt i produktionen: 42 hypoteser paa
# den form siden 9/6, nul adoptions-kandidater, og de fyldte alle tolv pladser
# i overfladen saa de fire med et rigtigt emne ikke kunne ses.

def _opsaet(monkeypatch, domaene):
    """Fang hypoteserne og bestem hvad domaene-opslaget svarer."""
    import core.services.cadence_producers as CP
    import core.services.dream_domains as DD
    fanget: list[dict] = []
    monkeypatch.setattr(CP, "upsert_runtime_dream_hypothesis_signal",
                        lambda **kw: fanget.append(kw) or kw)
    monkeypatch.setattr(DD, "domaene_for_tur", lambda t, **kw: domaene)
    monkeypatch.setattr("core.services.living_heartbeat_cycle.determine_life_phase",
                        lambda: {"phase": "dreaming"})
    return fanget


def test_emnet_er_domaenet_ikke_beskeden(monkeypatch):
    import core.services.cadence_producers as CP
    fanget = _opsaet(monkeypatch, "memory")
    CP.produce_signals_from_run(
        run_id="r0", session_id="s1",
        # Skal igennem stoejfilteret foerst: det kraever tekniske signalord.
        user_message="din hukommelse paa tvaers af sessioner i runtime holder ikke",
        assistant_response="ok", outcome_status="completed")
    noegler = [k["canonical_key"] for k in fanget]
    assert noegler == ["dream-hypothesis:post_run_hypothesis:memory"], noegler


def test_uden_domaene_skrives_der_INGEN_hypotese(monkeypatch):
    """DEN fejl. Ordret fra produktionen — den blev til
    `dream:topic:vis-mig-de-to-nye-commits-fra-claude.`"""
    import core.services.cadence_producers as CP
    fanget = _opsaet(monkeypatch, None)
    CP.produce_signals_from_run(
        run_id="r0", session_id="s1",
        user_message="vis mig de to nye commits fra claude og kør testene",
        assistant_response="ok", outcome_status="completed")
    assert fanget == [], (
        f"en samtale-slug blev skrevet som emne igen: "
        f"{[k['canonical_key'] for k in fanget]}")


def test_en_IKKE_teknisk_besked_naar_frem_til_domaene_opslaget(monkeypatch):
    """DEN begraensning der blev taget 25/9-2026.

    `is_noisy_signal_text` kraever tekniske signalord. Maalt: «Du glemmer hele
    tiden hvad vi aftalte» kasseres, «din hukommelse paa tvaers af sessioner i
    runtime» slipper igennem. De tekster der baerer et staaende domaene er
    netop de IKKE-tekniske, saa 13e sad bag en port bygget til det modsatte af
    hvad droemme-kaeden vil have.
    """
    import core.services.cadence_producers as CP
    import core.services.dream_domains as DD
    set_tekst: list[str] = []
    fanget: list[dict] = []
    monkeypatch.setattr(CP, "upsert_runtime_dream_hypothesis_signal",
                        lambda **kw: fanget.append(kw) or kw)
    monkeypatch.setattr(DD, "domaene_for_tur",
                        lambda t, **kw: set_tekst.append(t) or "memory")
    monkeypatch.setattr("core.services.living_heartbeat_cycle.determine_life_phase",
                        lambda: {"phase": "dreaming"})

    besked = "Du glemmer hele tiden hvad vi aftalte i går"
    from core.services.signal_noise_guard import is_noisy_signal_text
    assert is_noisy_signal_text(besked), (
        "forudsaetningen holder ikke laengere — vagten kasserer den ikke")

    CP.produce_signals_from_run(
        run_id="r0", session_id="s1", user_message=besked,
        assistant_response="ok", outcome_status="completed")

    assert set_tekst == [besked], (
        "beskeden naaede ikke domaene-opslaget — 13e er bag stoejvagten igen")
    assert [k["canonical_key"] for k in fanget] == [
        "dream-hypothesis:post_run_hypothesis:memory"]


def test_stoejvagten_er_UROERT_for_de_andre():
    """Vagten gater syv moduler. 13e er taget ud bag den; de seks staar.

    Aendres selve vagten, aendres ogsaa maal-, fokus- og refleksions-signaler
    — og det er en anden beslutning end denne.
    """
    from core.services.signal_noise_guard import is_noisy_signal_text
    assert is_noisy_signal_text("hej")
    assert is_noisy_signal_text("Du glemmer hele tiden hvad vi aftalte i går")
    assert not is_noisy_signal_text(
        "din hukommelse på tværs af sessioner i runtime holder ikke")


# ── support_count er ANTAL OBSERVATIONER, ikke et versionsnummer ────────────
# Målt 4/11-2026: `support_count=int(pv.get("version", 1))` gav op til 51.808
# med session_count=1 — altså 51.808 observationer i én session. Et
# versionsnummer er ikke en observation, og tallet forgiftede de signaler der
# byggede videre på det (internal-opposition rapporterede 51.808 «supports»).


def test_support_count_er_ikke_personality_version(isolated_runtime, monkeypatch) -> None:
    from core.services import cadence_producers

    monkeypatch.setattr(
        cadence_producers,
        "get_latest_cognitive_personality_vector",
        lambda: {
            "version": 51808,
            "confidence_by_domain": '{"python": 0.4}',
            "current_bearing": "neutral",
            "strengths_discovered": '["kan måle"]',
            "recurring_mistakes": '["målte ikke"]',
        },
    )

    cadence_producers.sync_personality_to_self_model()

    db = isolated_runtime.db
    rows = db.list_runtime_self_model_signals(limit=50)
    assert rows, "producenten skulle have skrevet mindst ét signal"
    for row in rows:
        assert int(row.get("support_count") or 0) <= 10, (
            f"support_count={row.get('support_count')} er versionsnummeret, ikke antal observationer"
        )


# ── En titel der slutter midt i et ord lyver om at tanken er hel (5/11-2026) ─
#
# Målt: alle 51 open-loop-titler sluttede i et ordfragment («… og bekræfter
# det med»). Kilden er `title=bearing[:80]` i fokus-producenten — et råt
# tegn-snit der hverken respekterer ordgrænser eller markerer at noget
# mangler. Læseren ser en færdig sætning; virkeligheden er et afsnit af en
# længere tanke. Det er samme fejlform som de to nøgle-fejl ovenfor: teksten
# ser rigtig ud, men bærer ikke den betydning den udgiver sig for.


def test_klippet_respekterer_ordgraensen():
    # MUTATION: brug `udsnit` direkte i stedet for ordgrænse-grenen → snittet
    # lander inde i et ord og denne test fejler. (Første udgave af testen
    # brugte bredde 40, hvor snittet tilfældigvis ramte et mellemrum, og
    # mutationen slap igennem — målt, ikke gættet.)
    from core.services.cadence_producers import _klippet

    lang = (
        "Får open-loop-opgaven ud af blokering og i faktisk kørsel, "
        "og bekræfter det med en måling"
    )
    ud = _klippet(lang, 39)
    assert ud.endswith("…"), "afskæringen er ikke markeret — så lyver titlen"
    kerne = ud[:-1]
    assert lang.startswith(kerne), "afskæringen er ikke et præfiks af kilden"
    assert lang[len(kerne)] == " ", (
        f"snittet lander inde i et ord: {lang[len(kerne)-6:len(kerne)+6]!r}"
    )


def test_klippet_roerer_ikke_korte_tekster():
    # MUTATION: fjern længde-gaten → korte tekster får en falsk «…».
    from core.services.cadence_producers import _klippet

    kort = "Kort sætning"
    assert _klippet(kort, 80) == kort
    assert _klippet("", 80) == ""


def test_fokus_titlen_bruger_ordgraense():
    # MUTATION: skriv `title=bearing[:80]` tilbage → denne fejler.
    kilde = _kilde()
    assert "title=_klippet(bearing, 80)" in kilde
    assert "title=bearing[:80]" not in kilde


def test_boredom_monotony_is_observed_not_counter_derived(monkeypatch):
    import core.runtime.db_heartbeat as dbh
    from core.services import boredom_engine, cadence_producers

    boredom_engine.reset_boredom_state()
    assert "tick_count % 100" not in _kilde().replace(
        "`tick_count % 100`", "")  # only the explanatory comment may mention it
    # too little history -> attempted but unavailable, not 0
    monkeypatch.setattr(dbh, "recent_heartbeat_runtime_ticks", lambda limit=10: [])
    assert cadence_producers._measure_tick_monotony() is None
    cadence_producers.tick_frozen_detectors(15)
    field = boredom_engine.get_boredom_state()["fields"]["tick_monotony"]
    assert field["unavailable"] and field["stale"]

    def rows(types):
        return lambda limit=10: [{"decision_type": t, "action_type": a} for t, a in types]

    same = [("execute", "follow_open_loop")] * 7 + [("noop", "")] * 3
    monkeypatch.setattr(dbh, "recent_heartbeat_runtime_ticks",
                        rows([("tick_dispatched", "")] * 5 + same))
    assert cadence_producers._measure_tick_monotony() == 7  # dispatch rows skipped
    cadence_producers.tick_frozen_detectors(15)
    assert boredom_engine.get_boredom_state()["fields"]["tick_monotony"]["value"] == 7

    # a failing source invalidates instead of leaving the old value fresh
    def boom(limit=10):
        raise RuntimeError("db down")
    monkeypatch.setattr(dbh, "recent_heartbeat_runtime_ticks", boom)
    cadence_producers.tick_frozen_detectors(15)
    f = boredom_engine.get_boredom_state()["fields"]["tick_monotony"]
    assert f["unavailable"] and f["stale"]
    boredom_engine.reset_boredom_state()


def test_monotony_not_scheduled_leaves_existing_field_untouched(monkeypatch):
    from core.services import boredom_engine, cadence_producers

    boredom_engine.reset_boredom_state()
    boredom_engine.update_boredom_state(
        tick_monotony=6, source="cadence_producers"
    )
    before = boredom_engine.get_boredom_state()["fields"]["tick_monotony"].copy()

    monkeypatch.setattr(
        cadence_producers,
        "_measure_tick_monotony",
        lambda: pytest.fail("monotony producer must not run off cadence"),
    )
    cadence_producers.tick_frozen_detectors(7)

    assert boredom_engine.get_boredom_state()["fields"]["tick_monotony"] == before
    boredom_engine.reset_boredom_state()
