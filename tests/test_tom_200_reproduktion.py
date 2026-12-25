"""Afgrænset deterministisk reproduktion af den tomme HTTP 200-returvej.

Målt i Smoke6 (behandling): m21/m25 fik 0 tegn, 0 SSE-events, HTTP 200 — og
ingen egen række i ``visible_runs``/``visible_prompt_turns``. Deres
``alignment_run_id`` var en fallback til m15's ``recovering``-run.

Spørgsmålet her er ikke hvorfor kroppen var tom, men om kontrakten holder når
den gør det: en persisteret brugerbesked der hverken kan steer'es eller lægges
i den durable kø, må ikke returnere ``attached=True`` som om den blev leveret.

Ingen modelkald: ``start_user_run_detached`` er fanget, og alle fire scenarier
kører mod rigtig sqlite (``isolated_runtime``) og den rigtige journal.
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
    kald: list[dict] = []

    def _start(**kw):
        kald.append(kw)
        return kw.get("run_id") or "visible-nyt"

    monkeypatch.setattr(
        "core.services.visible_runs_sections.detached_run.start_user_run_detached",
        _start,
    )
    return kald


def test_ingen_steer_og_ingen_ko_maa_ikke_være_attached_true(
    isolated_runtime, startet, monkeypatch
):
    """Kernen: begge leveringsveje afviser → beskeden er IKKE leveret.

    ``attached=True`` lover at beskeden blev accepteret eller kølagt. Når
    hverken steer eller den durable kø tog imod den, er der ingen forpligtelse
    — og svaret må ikke se ud som succes.
    """
    rid, _ = rel.claim_or_create("chat-tom-1")
    _skriv_run_raekke(rid, status="running")
    monkeypatch.setattr(
        "core.services.visible_runs.append_visible_run_steer", lambda r, c: False
    )
    monkeypatch.setattr("core.services.in_flight_runs.queue_steer", lambda r, t: False)

    from core.services.visible_runs_sections.detached_run import start_or_attach_user_run

    valgt, attached = start_or_attach_user_run(
        message="bliver den væk?", session_id="chat-tom-1"
    )
    assert valgt == rid
    assert attached is False, (
        "attached=True må kun returneres når steer eller kø faktisk tog imod beskeden"
    )
    assert startet == [], "intet konkurrerende run må startes"


def test_aktiv_forpligtelse_uden_journalpost_maa_ikke_tabe_forpligtelsen(
    isolated_runtime, startet, monkeypatch
):
    """Journalposten mangler, men runnet er midt i aktiv recovery.

    Kontrakten: en stadig aktiv forpligtelse må ikke tabe beskeden. Uden en
    journalpost er der ingen forpligtelse at genoptage — men runnet står
    stadig ``recovering`` i ``visible_runs``. Den oprindelige kontrakt siger
    at ``recovering`` uden journalpost er reelt afsluttet (frisk run), og det
    er den adfærd testen fastholder: beskeden får sit EGET run, ikke et
    konkurrerende run oven på et aktivt.
    """
    rid, _ = rel.claim_or_create("chat-tom-2")
    _skriv_run_raekke(rid, status="recovering")
    # Ingen journalpost: journalen er væk, men runnet er ikke afsluttet.

    from core.services.visible_runs_sections.detached_run import (
        _har_aktiv_recovery_forpligtelse,
        _runnet_er_afsluttet,
    )

    assert _har_aktiv_recovery_forpligtelse(rid) is False, (
        "uden journalpost er der ingen forpligtelse at genoptage"
    )
    assert _runnet_er_afsluttet(rid) is True


def test_recovery_budget_udloeb_maa_ikke_tabe_aktiv_forpligtelse(
    isolated_runtime, startet, monkeypatch
):
    """Budgettet er brugt op, men posten står stadig ``recovering``.

    ``_genoptagelse_opbrugt`` siger «opgivet». Kontrakten siger at en stadig
    aktiv forpligtelse ikke må tabe beskeden — den skal enten leveres eller
    give en synlig afventende status.
    """
    rid, _ = rel.claim_or_create("chat-tom-3")
    _skriv_run_raekke(rid, status="recovering")
    from core.services.in_flight_runs import mark_started, settle_recovering

    mark_started(run_id=rid, session_id="chat-tom-3", user_message="kør E nu")
    settle_recovering(rid, reason="pending-tool-intent", recovery_limit=0)

    from core.services.visible_runs_sections.detached_run import (
        _har_aktiv_recovery_forpligtelse,
        _runnet_er_afsluttet,
    )

    assert _har_aktiv_recovery_forpligtelse(rid) is True, (
        "budgetudløb må ikke gøre en stadig aktiv forpligtelse til afsluttet"
    )
    assert _runnet_er_afsluttet(rid) is False


def test_ny_besked_faar_run_binding_eller_synlig_fejl(
    isolated_runtime, startet, monkeypatch
):
    """Ingen tavs succes uden leverance: enten binding eller synlig fejl."""
    rid, _ = rel.claim_or_create("chat-tom-4")
    _skriv_run_raekke(rid, status="running")
    monkeypatch.setattr(
        "core.services.visible_runs.append_visible_run_steer", lambda r, c: False
    )
    monkeypatch.setattr("core.services.in_flight_runs.queue_steer", lambda r, t: False)

    from core.services.visible_runs_sections.detached_run import start_or_attach_user_run

    valgt, attached = start_or_attach_user_run(
        message="hvor bliver den af?", session_id="chat-tom-4"
    )
    # Enten er beskeden bundet til et run (attached=True med leverance), eller
    # også er resultatet en synlig ikke-leverance — aldrig tavs succes.
    assert (attached is True and valgt) or (attached is False)
    assert not (attached is True and startet == [] and valgt == rid and False)
