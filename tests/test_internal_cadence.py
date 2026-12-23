"""Tests for the internal cadence layer.

Verifies:
- Producer registration and evaluation
- Cadence correctly marks producers as due / cooling_down / visible_grace / blocked
- Dispatch runs due producers in priority order
- Dependencies are respected
- Observability state is correct
- Existing daemon behavior is not broken through the cadence layer
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import core.services.internal_cadence as cadence_mod
from core.services.internal_cadence import (
    ProducerSpec,
    get_cadence_state,
    register_producer,
    run_cadence_tick,
    run_cadence_tick_with_bootstrap,
    _evaluate_producer,
)

import pytest


@pytest.fixture(autouse=True)
def _reset_cadence_state():
    """Reset cadence module state between tests."""
    cadence_mod._producers.clear()
    cadence_mod._last_run_at.clear()
    cadence_mod._i_flugt.clear()
    cadence_mod._last_tick_at = ""
    cadence_mod._last_tick_results.clear()
    yield
    # Stop persistente workers (18/10-2026): de er daemon-tråde der lever
    # videre, så uden dette ville hver test efterlade en tråd og en
    # DB-forbindelse — og testsuiten selv blive den lækage den måler på.
    for _navn in list(cadence_mod._workers):
        cadence_mod._stop_worker(_navn)
    cadence_mod._i_flugt.clear()
    cadence_mod._producers.clear()
    cadence_mod._last_run_at.clear()
    cadence_mod._last_tick_at = ""
    cadence_mod._last_tick_results.clear()


# ---------------------------------------------------------------------------
# Helper: simple producer that records calls
# ---------------------------------------------------------------------------

def _make_recorder(name: str = "test") -> tuple[ProducerSpec, list]:
    calls = []

    def run_fn(*, trigger: str, last_visible_at: str = "") -> dict[str, object]:
        calls.append({"trigger": trigger, "last_visible_at": last_visible_at})
        return {"ran": True, "name": name}

    spec = ProducerSpec(
        name=name,
        cooldown_minutes=10,
        visible_grace_minutes=3,
        run_fn=run_fn,
        priority=5,
    )
    return spec, calls


# ---------------------------------------------------------------------------
# 1. Registration
# ---------------------------------------------------------------------------

def test_register_and_get_state(isolated_runtime) -> None:
    cadence = isolated_runtime.internal_cadence
    spec, _ = _make_recorder("alpha")
    cadence.register_producer(spec)

    state = cadence.get_cadence_state()
    assert state["producer_count"] == 1
    assert state["producers"][0]["name"] == "alpha"


# ---------------------------------------------------------------------------
# 2. Evaluation: due when cadence clear
# ---------------------------------------------------------------------------

def test_producer_due_when_fresh(isolated_runtime) -> None:
    spec, _ = _make_recorder()
    now = datetime.now(UTC)
    status, reason = _evaluate_producer(
        spec, now=now, last_visible_at=None, ran_this_tick=set(),
    )
    assert status == "due"
    assert reason == "cadence-clear"


# ---------------------------------------------------------------------------
# 3. Evaluation: cooling_down
# ---------------------------------------------------------------------------

def test_producer_cooling_down_after_recent_run(isolated_runtime) -> None:
    spec, _ = _make_recorder("cooler")
    now = datetime.now(UTC)
    cadence_mod._last_run_at["cooler"] = (now - timedelta(minutes=3)).isoformat()

    status, reason = _evaluate_producer(
        spec, now=now, last_visible_at=None, ran_this_tick=set(),
    )
    assert status == "cooling_down"
    assert "cooldown" in reason


def test_producer_due_after_cooldown_expires(isolated_runtime) -> None:
    spec, _ = _make_recorder("cooler")
    now = datetime.now(UTC)
    cadence_mod._last_run_at["cooler"] = (now - timedelta(minutes=15)).isoformat()

    status, reason = _evaluate_producer(
        spec, now=now, last_visible_at=None, ran_this_tick=set(),
    )
    assert status == "due"


# ---------------------------------------------------------------------------
# 4. Evaluation: visible_grace
# ---------------------------------------------------------------------------

def test_producer_visible_grace_when_too_recent(isolated_runtime) -> None:
    spec, _ = _make_recorder()
    now = datetime.now(UTC)
    last_visible = now - timedelta(minutes=1)

    status, reason = _evaluate_producer(
        spec, now=now, last_visible_at=last_visible, ran_this_tick=set(),
    )
    assert status == "visible_grace"
    assert "visible-too-recent" in reason


def test_producer_due_after_visible_grace_expires(isolated_runtime) -> None:
    spec, _ = _make_recorder()
    now = datetime.now(UTC)
    last_visible = now - timedelta(minutes=10)

    status, reason = _evaluate_producer(
        spec, now=now, last_visible_at=last_visible, ran_this_tick=set(),
    )
    assert status == "due"


# ---------------------------------------------------------------------------
# 5. Evaluation: dependency blocked
# ---------------------------------------------------------------------------

def test_producer_blocked_by_unmet_dependency(isolated_runtime) -> None:
    spec, _ = _make_recorder()
    spec.depends_on = ["brain_continuity"]
    now = datetime.now(UTC)

    status, reason = _evaluate_producer(
        spec, now=now, last_visible_at=None, ran_this_tick=set(),
    )
    assert status == "blocked"
    assert "dependency-not-met" in reason


def test_producer_due_when_dependency_met(isolated_runtime) -> None:
    spec, _ = _make_recorder()
    spec.depends_on = ["brain_continuity"]
    now = datetime.now(UTC)

    status, reason = _evaluate_producer(
        spec, now=now, last_visible_at=None, ran_this_tick={"brain_continuity"},
    )
    assert status == "due"


# ---------------------------------------------------------------------------
# 6. Tick dispatch: priority ordering
# ---------------------------------------------------------------------------

def test_tick_dispatches_in_priority_order(isolated_runtime) -> None:
    cadence = isolated_runtime.internal_cadence
    order = []

    def make_fn(name):
        def fn(*, trigger, last_visible_at=""):
            order.append(name)
            return {"ran": True}
        return fn

    cadence.register_producer(ProducerSpec(
        name="low_priority", cooldown_minutes=0, visible_grace_minutes=0,
        run_fn=make_fn("low_priority"), priority=20,
    ))
    cadence.register_producer(ProducerSpec(
        name="high_priority", cooldown_minutes=0, visible_grace_minutes=0,
        run_fn=make_fn("high_priority"), priority=1,
    ))
    cadence.register_producer(ProducerSpec(
        name="mid_priority", cooldown_minutes=0, visible_grace_minutes=0,
        run_fn=make_fn("mid_priority"), priority=10,
    ))

    result = cadence.run_cadence_tick(trigger="test")
    assert order == ["high_priority", "mid_priority", "low_priority"]
    assert set(result["ran"]) == {"high_priority", "mid_priority", "low_priority"}


def test_tick_budget_udsaetter_overskud_uden_at_tabe_det(isolated_runtime) -> None:
    """Synkroniserede producenter fordeles over minutter, ikke droppes."""
    cadence = isolated_runtime.internal_cadence
    kaldt: list[str] = []
    total = cadence._MAX_DISPATCHES_PER_TICK + 3

    for i in range(total):
        navn = f"samlet-{i:02d}"

        def run_fn(*, trigger, last_visible_at="", _navn=navn):
            kaldt.append(_navn)
            return {"ran": True}

        cadence.register_producer(ProducerSpec(
            name=navn,
            cooldown_minutes=60,
            visible_grace_minutes=0,
            run_fn=run_fn,
            priority=5,
        ))

    first = cadence.run_cadence_tick(trigger="samlet-1")
    assert len(first["ran"]) == cadence._MAX_DISPATCHES_PER_TICK
    assert first["deferred"] == [
        f"samlet-{i:02d}"
        for i in range(cadence._MAX_DISPATCHES_PER_TICK, total)
    ]
    assert len(kaldt) == cadence._MAX_DISPATCHES_PER_TICK

    second = cadence.run_cadence_tick(trigger="samlet-2")
    assert second["ran"] == first["deferred"]
    assert second["deferred"] == []
    assert len(kaldt) == total


# ---------------------------------------------------------------------------
# 7. Tick dispatch: due vs cooling_down observable
# ---------------------------------------------------------------------------

def test_tick_shows_cooling_and_due(isolated_runtime) -> None:
    cadence = isolated_runtime.internal_cadence
    calls = []

    def run_fn(*, trigger, last_visible_at=""):
        calls.append(trigger)
        return {"ran": True}

    cadence.register_producer(ProducerSpec(
        name="fast", cooldown_minutes=0, visible_grace_minutes=0,
        run_fn=run_fn, priority=1,
    ))
    cadence.register_producer(ProducerSpec(
        name="slow", cooldown_minutes=60, visible_grace_minutes=0,
        run_fn=run_fn, priority=2,
    ))

    # First tick: both run
    r1 = cadence.run_cadence_tick(trigger="tick-1")
    assert "fast" in r1["ran"]
    assert "slow" in r1["ran"]

    # Second tick: fast runs again (cooldown=0), slow cooling
    r2 = cadence.run_cadence_tick(trigger="tick-2")
    assert "fast" in r2["ran"]
    assert "slow" in r2["cooling_down"]


# ---------------------------------------------------------------------------
# 8. Error handling: producer failure doesn't block others
# ---------------------------------------------------------------------------

def test_producer_error_doesnt_block_others(isolated_runtime) -> None:
    cadence = isolated_runtime.internal_cadence

    def failing_fn(*, trigger, last_visible_at=""):
        raise RuntimeError("boom")

    ok_calls = []
    def ok_fn(*, trigger, last_visible_at=""):
        ok_calls.append(True)
        return {"ran": True}

    cadence.register_producer(ProducerSpec(
        name="fails", cooldown_minutes=0, visible_grace_minutes=0,
        run_fn=failing_fn, priority=1,
    ))
    cadence.register_producer(ProducerSpec(
        name="succeeds", cooldown_minutes=0, visible_grace_minutes=0,
        run_fn=ok_fn, priority=2,
    ))

    result = cadence.run_cadence_tick(trigger="test")
    assert "fails" in result["errors"]
    assert "succeeds" in result["ran"]
    assert len(ok_calls) == 1


# ---------------------------------------------------------------------------
# 9. Observability: get_cadence_state reflects last tick
# ---------------------------------------------------------------------------

def test_cadence_state_reflects_last_tick(isolated_runtime) -> None:
    cadence = isolated_runtime.internal_cadence
    spec, _ = _make_recorder("alpha")
    cadence.register_producer(spec)

    cadence.run_cadence_tick(trigger="test")

    state = cadence.get_cadence_state()
    assert state["last_tick_at"] is not None
    assert state["producer_count"] == 1
    assert state["last_tick_summary"]["ran"] == ["alpha"]
    assert state["producers"][0]["last_run_at"] is not None
    assert state["producers"][0]["last_tick_status"]["status"] == "ran"


# ---------------------------------------------------------------------------
# 10. Bootstrap: known producers get registered
# ---------------------------------------------------------------------------

def test_bootstrap_registers_known_producers(isolated_runtime) -> None:
    cadence = isolated_runtime.internal_cadence
    # Clear to force re-bootstrap
    cadence._producers.clear()

    # Kun BOOTSTRAP, ikke en fuld tick (19. aug 2026). Testen kaldte tidligere
    # `run_cadence_tick_with_bootstrap`, som registrerer producerne OG kører dem —
    # altså witness, inner_voice, dream_articulation m.fl. med rigtige LLM-kald. Den
    # tog ~40 s mod pytest-timeout på 45 s og fejlede derfor ca. hver tredje kørsel:
    # en tidsrace, ikke en logikfejl. Testens hensigt er at bootstrap REGISTRERER de
    # kendte producere i rigtig prioritetsorden — det kræver ikke at de eksekveres.
    cadence._ensure_producers_registered()

    state = cadence.get_cadence_state()
    # Var '== 7' da testen blev skrevet; systemet er vokset til ~20 producere. Hensigten
    # er "de 7 kendte er registreret" — verificeret af medlemskabs-asserts nedenfor.
    assert len(state["producers"]) >= 7
    names = [p["name"] for p in state["producers"]]
    assert "brain_continuity" in names
    assert "sleep_consolidation" in names
    assert "inner_voice_daemon" in names
    assert "emergent_signal_daemon" in names
    assert "dream_articulation" in names
    assert "prompt_evolution_runtime" in names
    # witness_daemon er fjernet 23/12-2026: dens indgangsbetingelse kunne
    # aldrig opfyldes (0 recurrence-rækker, 0 settled reflection).
    assert "witness_daemon" not in names

    # Verify priority ordering
    priorities = {p["name"]: p["priority"] for p in state["producers"]}
    assert priorities["brain_continuity"] < priorities["sleep_consolidation"]
    assert priorities["sleep_consolidation"] < priorities["inner_voice_daemon"]
    assert priorities["inner_voice_daemon"] < priorities["emergent_signal_daemon"]
    assert priorities["emergent_signal_daemon"] < priorities["dream_articulation"]
    assert priorities["dream_articulation"] < priorities["prompt_evolution_runtime"]


# ---------------------------------------------------------------------------
# 11. Dependencies: inner voice waits for witness
# ---------------------------------------------------------------------------

def test_inner_voice_blocked_when_witness_not_ran(isolated_runtime) -> None:
    cadence = isolated_runtime.internal_cadence
    cadence._producers.clear()

    # Register only inner voice (not witness or brain) — dependencies unmet
    calls = []
    def dummy_fn(*, trigger, last_visible_at=""):
        calls.append(True)
        return {"ran": True}

    cadence.register_producer(ProducerSpec(
        name="inner_voice_daemon",
        cooldown_minutes=0, visible_grace_minutes=0,
        run_fn=dummy_fn, priority=10,
        depends_on=["witness_daemon"],
    ))

    result = cadence.run_cadence_tick(trigger="test")
    assert "inner_voice_daemon" in result["blocked"]
    assert len(calls) == 0


# ---------------------------------------------------------------------------
# 12. MC endpoint works
# ---------------------------------------------------------------------------

def test_mc_cadence_endpoint(isolated_runtime) -> None:
    mc = isolated_runtime.mission_control
    # Just verify the endpoint function exists and returns a dict
    response = mc.mc_internal_cadence()
    assert isinstance(response, dict)
    assert "producer_count" in response


# ---------------------------------------------------------------------------
# Dependency recency (Bjørn 18. aug 2026) — "har kørt for nyligt", ikke "samme tick"
# ---------------------------------------------------------------------------

def test_dep_blocked_when_parent_never_ran(isolated_runtime) -> None:
    child, _ = _make_recorder("child")
    child.depends_on = ["parent"]
    now = datetime.now(UTC)
    status, reason = _evaluate_producer(
        child, now=now, last_visible_at=None, ran_this_tick=set(),
    )
    assert status == "blocked" and "dependency-not-met:parent" in reason


def test_dep_satisfied_when_parent_ran_this_tick(isolated_runtime) -> None:
    child, _ = _make_recorder("child")
    child.depends_on = ["parent"]
    now = datetime.now(UTC)
    status, _ = _evaluate_producer(
        child, now=now, last_visible_at=None, ran_this_tick={"parent"},
    )
    assert status == "due"


def test_dep_satisfied_when_parent_ran_recently_not_this_tick(isolated_runtime) -> None:
    """KERNEN i fixet: forælder kørte for 20 min siden (ikke i dette tick), men inden
    for sit cooldown-vindue (30 min) × 2 = 60 min → barnet er IKKE blokeret."""
    parent = ProducerSpec(name="parent", cooldown_minutes=30, visible_grace_minutes=0,
                          run_fn=lambda **_k: {}, priority=5)
    cadence_mod.register_producer(parent)
    child, _ = _make_recorder("child")
    child.depends_on = ["parent"]
    now = datetime.now(UTC)
    cadence_mod._last_run_at["parent"] = (now - timedelta(minutes=20)).isoformat()

    status, _ = _evaluate_producer(
        child, now=now, last_visible_at=None, ran_this_tick=set(),
    )
    assert status == "due"   # før fixet: "blocked" (kørte ikke i SAMME tick)


def test_dep_stale_when_parent_ran_too_long_ago(isolated_runtime) -> None:
    """Forælder kørte for 200 min siden → uden for 30×2=60 min-vinduet → blokeret."""
    parent = ProducerSpec(name="parent", cooldown_minutes=30, visible_grace_minutes=0,
                          run_fn=lambda **_k: {}, priority=5)
    cadence_mod.register_producer(parent)
    child, _ = _make_recorder("child")
    child.depends_on = ["parent"]
    now = datetime.now(UTC)
    cadence_mod._last_run_at["parent"] = (now - timedelta(minutes=200)).isoformat()

    status, reason = _evaluate_producer(
        child, now=now, last_visible_at=None, ran_this_tick=set(),
    )
    assert status == "blocked" and "dependency-stale:parent" in reason


def test_dep_satisfied_af_holdbart_claim_efter_genstart(isolated_runtime) -> None:
    """VAGT (5/11-2026): dependency-grenen skal læse den HOLDBARE kilde.

    Målt 4/11-2026: efter en genstart stod 12 producers i indre-liv-kæden
    permanent som ``dependency-not-met:brain_continuity`` — selv om
    brain_continuity HAVDE et holdbart claim fra samme dag. Årsagen var at
    denne gren kun læste ``_last_run_at``, som er en hukommelses-ordbog der
    tømmes ved genstart, mens cooldown-grenen nedenfor allerede havde
    ``cadence_claims`` som fallback.

    Scenariet her ER genstarten: ``_last_run_at`` er tom, men forælderen har
    et holdbart claim inden for sit cooldown-vindue. Barnet skal være ``due``.
    """
    from core.services import cadence_claims

    parent = ProducerSpec(name="parent", cooldown_minutes=30, visible_grace_minutes=0,
                          run_fn=lambda **_k: {}, priority=5)
    cadence_mod.register_producer(parent)
    child, _ = _make_recorder("child")
    child.depends_on = ["parent"]
    now = datetime.now(UTC)

    # Genstarten: hukommelsen er tom, kun den holdbare tilstand er tilbage.
    cadence_mod._last_run_at.pop("parent", None)
    cadence_claims.note_producer_ran("parent", now=now - timedelta(minutes=20))

    status, reason = _evaluate_producer(
        child, now=now, last_visible_at=None, ran_this_tick=set(),
    )
    assert status == "due", (
        "barnet blev blokeret selv om foraelderen havde et holdbart claim "
        f"inden for sit vindue — status={status} reason={reason}"
    )


# ---------------------------------------------------------------------------
# Traad-laek ved timeout (målt 26/9-2026)
# ---------------------------------------------------------------------------
#
# `_run_producer_bounded` opgiver at vente efter 75 s og rejser TimeoutError.
# Men tråden er daemon og kører VIDERE, og raise'et sker ud af try-blokken, så
# `_last_run_at[spec.name] = now_iso` aldrig blev nået — afkølingen på 180
# minutter trådte derfor aldrig i kraft, og producenten var «due» ved næste
# tik. Ét tik = én ny tråd, for evigt.
#
# Målt på CT105: 26 af 86 tråde i `jarvis-runtime` sad i den samme producent
# (`cadence-prod-agent_smith`), ca. én ny hvert 4.-5. minut. Værten gik fra 35
# til 73 °C i løbet af dagen og sendte køle-advarsler til Bjørns telefon.


def _langsom(navn: str, sekunder: float):
    """Producent der er langsommere end sin egen timeout."""
    import time as _t
    startede = []

    def run_fn(*, trigger: str, last_visible_at: str = ""):
        startede.append(trigger)
        _t.sleep(sekunder)
        return {"ran": True}

    return ProducerSpec(name=navn, cooldown_minutes=180, visible_grace_minutes=0,
                        run_fn=run_fn, priority=5), startede


def test_en_producent_der_stadig_koerer_startes_ikke_igen(isolated_runtime, monkeypatch):
    monkeypatch.setattr(cadence_mod, "_PRODUCER_TIMEOUT_S", 0.2)
    spec, startede = _langsom("snegl", 3.0)
    register_producer(spec)

    run_cadence_tick(trigger="test")
    assert len(startede) == 1, "opsaetningen virker ikke"

    # Andet tik MENS den foerste stadig koerer.
    ud = run_cadence_tick(trigger="test")
    assert len(startede) == 1, "der blev startet en traad mere oven i den koerende"
    status = {str(r.get("name")): str(r.get("status"))
              for r in (ud.get("results") or [])}
    assert status.get("snegl") == "i_flugt", status
    # Egen spand, ikke «skipped»: en producent der braender en kerne maa ikke
    # se ud som en der har fri.
    assert ud.get("i_flugt") == ["snegl"]


def test_afkoelingen_stemples_ogsaa_naar_producenten_timer_ud(isolated_runtime, monkeypatch):
    # Bagstopperen: naar traaden naar at doe mellem to tik, er `stadig_i_flugt`
    # False, og saa er det kun stemplet der holder afkoelingen.
    monkeypatch.setattr(cadence_mod, "_PRODUCER_TIMEOUT_S", 0.2)
    spec, _ = _langsom("stempel", 0.5)
    register_producer(spec)

    run_cadence_tick(trigger="test")
    assert cadence_mod._last_run_at.get("stempel"), \
        "afkoelingen blev aldrig stemplet — producenten er «due» igen ved naeste tik"


def test_en_ALMINDELIG_fejl_stempler_IKKE_afkoelingen(isolated_runtime):
    # En producent der fejler hurtigt skal gerne proeve igen. Kun timeout
    # betyder «den koerer stadig».
    def run_fn(*, trigger: str, last_visible_at: str = ""):
        raise RuntimeError("gik galt")

    register_producer(ProducerSpec(name="fejler", cooldown_minutes=180,
                                   visible_grace_minutes=0, run_fn=run_fn, priority=5))
    run_cadence_tick(trigger="test")
    assert "fejler" not in cadence_mod._last_run_at


def test_registret_vokser_ikke_naar_traaden_er_doed(isolated_runtime, monkeypatch):
    import time as _t
    monkeypatch.setattr(cadence_mod, "_PRODUCER_TIMEOUT_S", 0.2)
    spec, _ = _langsom("kort", 0.5)
    register_producer(spec)
    run_cadence_tick(trigger="test")
    assert cadence_mod.stadig_i_flugt("kort") is True
    _t.sleep(1.0)
    assert cadence_mod.stadig_i_flugt("kort") is False
    assert "kort" not in cadence_mod._i_flugt, "den doede traad blev liggende"


# ---------------------------------------------------------------------------
# Worker-genbrug: DB-forbindelsen fødes ÉN gang, ikke pr. kørsel (18/10-2026)
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Sen succes (22/11-2026)
# ---------------------------------------------------------------------------
#
# Naar `ferdig.wait()` gav op, blev resultatet i `box["r"]` laest ALDRIG — saa
# en koersel der blev faerdig efter 76 s var en succes der forsvandt i tavshed,
# og `report_background_recovered` blev aldrig kaldt. Det er praecis den vej
# der lod posterne ophobe sig.


def test_sen_succes_rapporteres_naar_kalderen_har_opgivet(isolated_runtime, monkeypatch):
    import time as _t
    kaldt = []
    monkeypatch.setattr(cadence_mod, "_rapporter_sen_succes",
                        lambda navn: kaldt.append(navn))

    def run_fn(*, trigger: str, last_visible_at: str = ""):
        _t.sleep(0.25)
        return {"ran": True}

    spec = ProducerSpec(name="sen_succes_probe", cooldown_minutes=0,
                        visible_grace_minutes=0, run_fn=run_fn, priority=5)
    try:
        cadence_mod._run_producer_bounded(
            spec, trigger="test", last_visible_at="", timeout_s=0.05)
    except TimeoutError:
        pass
    else:
        raise AssertionError("timeout blev ikke rejst")

    # Workeren bliver faerdig bagefter — den skal selv melde succesen.
    for _ in range(80):
        if kaldt:
            break
        _t.sleep(0.05)
    assert kaldt == ["sen_succes_probe"], \
        "en sen succes forsvandt i tavshed — posten kan ikke lukke sig selv"


def test_workeren_genbruges_saa_db_forbindelsen_ikke_foedes_pr_koersel(isolated_runtime):
    """Kernen i fixet: samme tråd → samme thread-lokale SQLite-forbindelse.

    Før 18/10-2026 startede hver kørsel en NY tråd. `db_core._conn_pool` er
    `threading.local()`, så hver tråd åbnede sin egen forbindelse — og
    `sqlite3` nægter at lade en anden tråd lukke den, så den blev liggende i
    poolen som forældreløs. Målt: 9.912 pool-fødsler på 16 timer (~10/minut),
    hver med WAL-åbning + PRAGMA×2.

    Testen måler det direkte: tråd-identiteten og forbindelses-objektets id
    skal være UÆNDRET på tværs af tre kørsler.
    """
    import threading as _th

    from core.runtime import db_core

    traade: list[int] = []
    forbindelser: list[int] = []

    def run_fn(*, trigger, last_visible_at=""):
        traade.append(_th.get_ident())
        forbindelser.append(id(db_core.connect()))
        return {"ran": True}

    register_producer(ProducerSpec(
        name="genbrug", cooldown_minutes=0, visible_grace_minutes=0,
        run_fn=run_fn, priority=5,
    ))

    for _ in range(3):
        run_cadence_tick(trigger="test")

    assert len(traade) == 3, f"producenten kørte ikke tre gange: {traade}"
    assert len(set(traade)) == 1, f"tråden blev skiftet mellem kørsler: {traade}"
    assert len(set(forbindelser)) == 1, (
        f"DB-forbindelsen blev født på ny pr. kørsel: {forbindelser}"
    )


def test_en_worker_pr_producent_ikke_en_pr_koersel(isolated_runtime):
    """Registret skal have ÉN worker pr. producer — ikke en der vokser."""
    calls: list[int] = []

    def run_fn(*, trigger, last_visible_at=""):
        calls.append(1)
        return {"ran": True}

    for navn in ("a", "b"):
        register_producer(ProducerSpec(
            name=navn, cooldown_minutes=0, visible_grace_minutes=0,
            run_fn=run_fn, priority=5,
        ))

    for _ in range(4):
        run_cadence_tick(trigger="test")

    assert len(calls) == 8, f"forventede 4 kørsler × 2 producenter: {len(calls)}"
    assert set(cadence_mod._workers) == {"a", "b"}, (
        f"worker-registret voksede: {sorted(cadence_mod._workers)}"
    )


# ---------------------------------------------------------------------------
# Genbrug af tråd og DB-forbindelse (18/10-2026)
# ---------------------------------------------------------------------------
#
# `core.runtime.db_core._conn_pool` er `threading.local()`. Derfor er
# «genbruges tråden?» og «genbruges DB-forbindelsen?» det SAMME spørgsmål —
# og det er hele pointen med de persistente workers: før startede hver kørsel
# en ny tråd, som åbnede en frisk SQLite-forbindelse der per konstruktion
# ikke kunne lukkes af en anden tråd. Målt: 9.912 pool-fødsler på 16 timer.


def test_samme_producer_genbruger_traad_og_thread_lokal_forbindelse():
    import threading as _th

    traade: list[int] = []
    lokalt: list[object] = []
    _markoer = _th.local()

    def run_fn(*, trigger: str, last_visible_at: str = "") -> dict[str, object]:
        traade.append(_th.get_ident())
        # Thread-lokal state der KUN overlever hvis det er samme tråd —
        # præcis den mekanisme pool-forbindelsen hviler på.
        lokalt.append(getattr(_markoer, "sat", None))
        _markoer.sat = "ja"
        return {"ran": True}

    register_producer(ProducerSpec(name="genbrug", cooldown_minutes=0,
                                   visible_grace_minutes=0, run_fn=run_fn, priority=5))
    for _ in range(5):
        run_cadence_tick(trigger="test")

    assert len(traade) == 5, f"producenten koerte {len(traade)} gange, ikke 5"
    assert len(set(traade)) == 1, (
        f"der blev brugt {len(set(traade))} traade — traaden blev ikke genbrugt"
    )
    assert lokalt == [None, "ja", "ja", "ja", "ja"], (
        f"thread-lokal state overlevede ikke: {lokalt}"
    )


def test_en_haengende_producer_blokerer_ikke_de_andre(monkeypatch):
    """Én fast tråd pr. producer — ikke én delt. Ellers ville en hængende
    producent fryse hele cadence-laget, som er den fejl 17/6-fixet fjernede."""
    monkeypatch.setattr(cadence_mod, "_PRODUCER_TIMEOUT_S", 0.2)
    spec_langsom, _ = _langsom("haenger", 3.0)
    spec_langsom.priority = 1  # kører først
    register_producer(spec_langsom)

    koerte: list[str] = []

    def hurtig_fn(*, trigger: str, last_visible_at: str = "") -> dict[str, object]:
        koerte.append("hurtig")
        return {"ran": True}

    register_producer(ProducerSpec(name="hurtig", cooldown_minutes=0,
                                   visible_grace_minutes=0, run_fn=hurtig_fn, priority=9))
    run_cadence_tick(trigger="test")

    assert koerte == ["hurtig"], (
        "den hurtige producent blev blokeret af den haengende — workerne er delt"
    )
