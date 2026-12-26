"""Recovery: en ny brugerbesked må ikke hægte sig på et afsluttet run — men
``recovering`` er IKKE i sig selv et afsluttet run.

Målt i Smoke6 (behandling): m15's run `visible-71d99c84` endte `recovering`
(pending-tool-intent). De næste to ture (m21, m25) fik tom leverance — 0 tegn,
0 events, HTTP 200 — og ingen egen række i `visible_runs`/`visible_prompt_turns`.
Run-loggen stod stadig åben for det afsluttede run, så `claim_or_create` kunne
genbruge det i stedet for at starte et friskt run.

Tre tilstande skelnes: (1) afsluttet run → frisk run, (2) aktiv
recovery-forpligtelse (journalen i ``in_flight_runs`` vil genoptage) → beskeden
leveres til det eksisterende arbejde, (3) ``recovering`` uden forpligtelse →
reelt afsluttet → frisk run.

Testene kører mod RIGTIG sqlite (`isolated_runtime`) og den rigtige
run_event_log/journal — ikke en fake forbindelse der svarer det samme uanset SQL.
"""
from __future__ import annotations

import pytest

from core.services import run_event_log as rel


def _skriv_run_raekke(run_id: str, *, status: str) -> None:
    from core.runtime.db import connect
    from core.runtime.db_visible import ensure_visible_tables

    with connect() as conn:
        ensure_visible_tables(conn)
        conn.execute(
            "INSERT OR REPLACE INTO visible_runs "
            "(run_id, lane, provider, model, status, started_at, finished_at, "
            " text_preview, error, capability_id) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                run_id, "primary", "deepseek", "deepseek-flash", status,
                "2026-12-25T14:52:40+00:00", "2026-12-25T14:52:49+00:00",
                "kør E nu", None, None,
            ),
        )


def _journal_aktiv_forpligtelse(run_id: str, session_id: str) -> None:
    """Skriv en reel genoptagelses-forpligtelse i in_flight_runs-journalen."""
    from core.services.in_flight_runs import mark_started, settle_recovering

    mark_started(run_id=run_id, session_id=session_id, user_message="kør E nu")
    settle_recovering(run_id, reason="pending-tool-intent", summary="kør E nu")


@pytest.fixture(autouse=True)
def _ren_log():
    rel._RUNS.clear()
    yield
    rel._RUNS.clear()


@pytest.fixture
def startet(monkeypatch):
    """Fanger de runs der faktisk startes — uden at spawn'e tråde."""
    kald: list[dict] = []

    def _start(**kw):
        kald.append(kw)
        return kw.get("run_id") or "visible-nyt"

    monkeypatch.setattr(
        "core.services.visible_runs_sections.detached_run.start_user_run_detached",
        _start,
    )
    return kald


@pytest.fixture
def steer_ok(monkeypatch):
    """Steer-stien tager imod beskeden (ingen nudge-støj i testen)."""
    leveret: list[tuple[str, str]] = []
    monkeypatch.setattr(
        "core.services.visible_runs.append_visible_run_steer",
        lambda run_id, content: leveret.append((run_id, content)) or True,
    )
    return leveret


def test_runnet_er_afsluttet_laeser_den_autoritative_raekke(isolated_runtime):
    from core.services.visible_runs_sections.detached_run import _runnet_er_afsluttet

    _skriv_run_raekke("visible-rec-x1", status="recovering")
    _skriv_run_raekke("visible-rec-x2", status="running")
    _skriv_run_raekke("visible-rec-x3", status="completed")

    # `recovering` UDEN aktiv forpligtelse er reelt afsluttet
    assert _runnet_er_afsluttet("visible-rec-x1") is True
    assert _runnet_er_afsluttet("visible-rec-x2") is False
    assert _runnet_er_afsluttet("visible-rec-x3") is True
    assert _runnet_er_afsluttet("visible-findes-ikke") is False


def test_recovering_run_attaches_ikke_ny_besked(isolated_runtime, startet, steer_ok):
    """Kernen i Smoke6: et afsluttet recovering-run må ikke sluge den næste besked."""
    rid, new = rel.claim_or_create("chat-rec-1")
    assert new is True
    _skriv_run_raekke(rid, status="recovering")

    from core.services.visible_runs_sections.detached_run import start_or_attach_user_run

    ny_rid, attached = start_or_attach_user_run(
        message="næste besked", session_id="chat-rec-1"
    )
    assert attached is False, "en ny besked skal starte sit EGET run"
    assert ny_rid != rid
    assert rel._RUNS[rid]["done"] is True, "det afsluttede run skal lukkes i loggen"
    assert len(startet) == 1
    assert startet[0]["run_id"] == ny_rid, "beskeden skal bindes til det nye run"


def test_aktiv_recovery_forpligtelse_attacher_ikke_nyt_run(
    isolated_runtime, startet, steer_ok
):
    """``recovering`` MED aktiv forpligtelse: intet nyt run, intet tabt arbejde.

    Journalen vil genoptage runnet. En ny besked må ikke lukke loggen og starte
    et konkurrerende run — den leveres til det eksisterende arbejde.
    """
    rid, _ = rel.claim_or_create("chat-rec-2")
    _skriv_run_raekke(rid, status="recovering")
    _journal_aktiv_forpligtelse(rid, "chat-rec-2")

    from core.services.visible_runs_sections.detached_run import (
        _runnet_er_afsluttet,
        start_or_attach_user_run,
    )

    assert _runnet_er_afsluttet(rid) is False, "aktiv forpligtelse er ikke afsluttet"

    valgt, attached = start_or_attach_user_run(
        message="midt i genoptagelsen", session_id="chat-rec-2"
    )
    assert attached is True
    assert valgt == rid
    assert startet == [], "intet konkurrerende run må startes"
    assert rel._RUNS[rid]["done"] is False, "loggen må ikke lukkes under forpligtelsen"
    assert steer_ok == [(rid, "midt i genoptagelsen")]


def test_samtidig_dispatcher_attacher_og_starte_ikke_nyt(
    isolated_runtime, startet, steer_ok
):
    """Dispatcheren har kravet opgaven (running + recovery_owner) — samme dom."""
    from core.services.in_flight_runs import (
        claim_due_recovery,
        mark_started,
        settle_recovering,
    )

    rid, _ = rel.claim_or_create("chat-rec-3")
    _skriv_run_raekke(rid, status="recovering")
    mark_started(run_id=rid, session_id="chat-rec-3", user_message="kør E nu")
    settle_recovering(rid, reason="pending-tool-intent")
    kravet = claim_due_recovery(owner="dispatcher-1")
    assert kravet is not None, "dispatcher skal kunne kravet opgaven"
    assert str(kravet.get("status") or "") == "running"

    from core.services.visible_runs_sections.detached_run import start_or_attach_user_run

    valgt, attached = start_or_attach_user_run(
        message="samtidig besked", session_id="chat-rec-3"
    )
    assert attached is True and valgt == rid
    assert startet == [], "dispatcherens kørsel og et nyt run må ikke konkurrere"


def test_processtop_efterlader_forpligtelse_og_ny_besked_attacher(
    isolated_runtime, startet, steer_ok
):
    """Efter processtop står journalen stadig `recovering` — den skal respekteres."""
    rid, _ = rel.claim_or_create("chat-rec-4")
    _skriv_run_raekke(rid, status="recovering")
    _journal_aktiv_forpligtelse(rid, "chat-rec-4")

    from core.services.visible_runs_sections.detached_run import start_or_attach_user_run

    valgt, attached = start_or_attach_user_run(
        message="efter genstart", session_id="chat-rec-4"
    )
    assert attached is True and valgt == rid
    assert startet == []


def test_idempotent_genoptagelse_ved_gentagne_kald(isolated_runtime, startet, steer_ok):
    """To hurtige kald efter en afsluttet recovering giver ÉT nyt run."""
    rid, _ = rel.claim_or_create("chat-rec-5")
    _skriv_run_raekke(rid, status="recovering")

    from core.services.visible_runs_sections.detached_run import start_or_attach_user_run

    ny1, a1 = start_or_attach_user_run(message="første", session_id="chat-rec-5")
    ny2, a2 = start_or_attach_user_run(message="anden", session_id="chat-rec-5")
    assert a1 is False and ny1 != rid
    assert a2 is True and ny2 == ny1
    assert len(startet) == 1


def test_levende_run_attaches_stadig(isolated_runtime, startet, steer_ok):
    """Uændret adfærd: et run der faktisk kører, får beskeden som steer."""
    rid, _ = rel.claim_or_create("chat-rec-6")
    _skriv_run_raekke(rid, status="running")

    from core.services.visible_runs_sections.detached_run import start_or_attach_user_run

    valgt, attached = start_or_attach_user_run(
        message="midt i turen", session_id="chat-rec-6"
    )
    assert attached is True
    assert valgt == rid
    assert steer_ok == [(rid, "midt i turen")]
    assert startet == []


def test_steer_kan_ikke_leveres_startes_ikke_konkurrerende_run(
    isolated_runtime, startet, monkeypatch
):
    """Kan beskeden ikke leveres, må den IKKE «reddes» med et konkurrerende run.

    Den ligger persisteret i chat_messages; single-flight og lease ejer
    beslutningen. Ingen implicit omgåelse af den eksisterende mekanisme.
    """
    rid, _ = rel.claim_or_create("chat-rec-7")
    _skriv_run_raekke(rid, status="running")
    monkeypatch.setattr(
        "core.services.visible_runs.append_visible_run_steer", lambda r, c: False
    )
    monkeypatch.setattr(
        "core.services.in_flight_runs.queue_steer", lambda r, t: False
    )

    from core.services.visible_runs_sections.detached_run import start_or_attach_user_run

    valgt, attached = start_or_attach_user_run(
        message="bliver den væk?", session_id="chat-rec-7"
    )
    assert attached is False, "attached=True må kun returneres når beskeden blev leveret"
    assert valgt == rid
    assert startet == [], "intet konkurrerende run"
    assert rel._RUNS[rid]["done"] is False


def test_claim_or_create_exclude_springer_det_afsluttede_over():
    rid, new = rel.claim_or_create("chat-rec-8")
    assert new is True
    rid2, new2 = rel.claim_or_create("chat-rec-8", exclude={rid})
    assert new2 is True
    assert rid2 != rid
    # uden exclude er adfærden uændret
    rid3, new3 = rel.claim_or_create("chat-rec-8")
    assert new3 is False and rid3 in {rid, rid2}
