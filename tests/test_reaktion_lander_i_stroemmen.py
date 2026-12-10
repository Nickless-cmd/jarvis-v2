"""Reaktionen skal lande i STRØMMEN — ikke først ved næste poll.

Bjørn 10/12-2026: «Emojien lander stadig først når turen er slut». Værktøjet
skrev til DB, og Desk hentede først reaktionen ved næste poll (op til 3 s), så
emojiet dukkede op længe efter kaldet.

Rettelsen sender reaktionen som sit eget SSE-event i SAMME bølge som kaldet.
Testen her driver den ÆGTE `run_tool_batch` med et ÆGTE `react_to_message`-kald
— ingen mock af værktøjet — og fanger de frames funktionen yield'er. Det er
beviset for at eventet faktisk forlader serveren, ikke kun at koden findes.

Værnet mod at emojiet OGSÅ bliver et svar er dækket separat i
`test_reaktion_er_ikke_et_svar.py`.
"""
from __future__ import annotations

import asyncio
import json

import pytest

from core.services import visible_tool_exec as vte


class _Run:
    def __init__(self, session_id: str, run_id: str, user_id: str = "u-1"):
        self.run_id = run_id
        self.session_id = session_id
        self.user_id = user_id
        self.origin = "interactive"
        self.autonomous = False
        self.local_tool_exec = False
        self.trust_all = False
        self.user_message = "sæt en emoji"


def _opret_session(session_id: str, uid: str = "u-1") -> None:
    from core.runtime.db import connect

    with connect() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO chat_sessions "
            "(session_id, title, created_at, updated_at, owner_user_id) "
            "VALUES (?,?,?,?,?)",
            (session_id, "Fixture", "2026-12-10", "2026-12-10", uid),
        )
        conn.commit()


def _slaa_reaktioner_til(uid: str = "u-1") -> None:
    """Reaktioner er en præference — værktøjet svarer `disabled` uden den."""
    from core.runtime.db import connect

    with connect() as conn:
        conn.execute(
            "INSERT INTO chat_flow_preferences "
            "(principal_id, message_reactions_enabled, updated_at) "
            "VALUES (?, 1, ?) "
            "ON CONFLICT(principal_id) DO UPDATE SET message_reactions_enabled = 1",
            (f"user:{uid}", "2026-12-10T00:00:00+00:00"),
        )
        conn.commit()


def _opret_koerende_tur(run: _Run, started_at: str = "2026-12-10T13:00:00+00:00") -> None:
    from core.runtime.db import connect

    with connect() as conn:
        conn.execute(
            "INSERT INTO visible_runs "
            "(run_id, lane, provider, model, status, finished_at, user_id, "
            " tool_scope, session_id, started_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (run.run_id, "primary", "test", "test", "running", "",
             run.user_id, "chat", run.session_id, started_at),
        )
        conn.commit()


def _opret_brugermeddelelse(session_id: str, uid: str = "u-1",
                            created_at: str = "2026-12-10T12:59:00+00:00") -> str:
    from core.runtime.db import connect

    mid = "message-bruger-fixture"
    with connect() as conn:
        conn.execute(
            "INSERT INTO chat_messages "
            "(message_id, session_id, role, content, user_id, created_at) "
            "VALUES (?,?,?,?,?,?)",
            (mid, session_id, "user", "sæt en emoji", uid, created_at),
        )
        conn.commit()
    return mid


def _kald_rea(monkeypatch):
    """Løsn budget-gaten; den er ikke det der måles her."""
    from core.services import execution_budget as eb

    monkeypatch.setattr(vte, "_bruger_til_stede", lambda _r: True)
    monkeypatch.setattr(eb, "haarde_graenser", lambda: eb.Graenser(
        max_dispatched=5, max_concurrent=5, max_attempts=3, max_seconds=0.0,
    ))


def _koer(run: _Run, emoji: str) -> list[str]:
    calls = [{
        "id": "call_rea",
        "function": {"name": "react_to_message", "arguments": {"reaction": emoji}},
    }]
    out: dict = {}

    async def _go():
        # `_runtime_user_id` stemples fra denne contextvar; uden den svarer
        # værktøjet `authenticated visible turn required`.
        from core.identity.workspace_context import reset_context, set_context

        token = set_context(workspace_name="bjorn", user_id=run.user_id)
        try:
            frames: list[str] = []
            async for frame in vte.run_tool_batch(
                calls, run=run, loop=asyncio.get_running_loop(), tool_scope="chat",
                step_counter=0, heartbeat_interval_s=0.05,
                heartbeat_phase="agentic_tools", out=out,
                round_key=f"{run.run_id}:round:0",
            ):
                frames.append(frame)
            return frames
        finally:
            reset_context(token)

    return asyncio.run(_go())


def _reaktion_events(frames: list[str]) -> list[dict]:
    fundet = []
    for frame in frames:
        if not frame.startswith("event: reaction"):
            continue
        for linje in frame.splitlines():
            if linje.startswith("data: "):
                fundet.append(json.loads(linje[len("data: "):]))
    return fundet


def test_reaktionen_udsendes_som_eget_event_i_samme_boelge(isolated_runtime, monkeypatch):
    """Kernen: et gennemført reaktionskald skal yield'e et `reaction`-event."""
    _kald_rea(monkeypatch)
    session_id = "chat-stroem-test"
    _opret_session(session_id)
    _slaa_reaktioner_til()
    run = _Run(session_id, "visible-stroem-test")
    _opret_koerende_tur(run)
    mid = _opret_brugermeddelelse(session_id)

    frames = _koer(run, "🤔")
    events = _reaktion_events(frames)

    assert len(events) == 1, f"forventede præcis ét reaction-event, fik {len(events)}"
    ev = events[0]
    assert ev["message_id"] == mid, "eventet skal pege på den boble emojiet hører til"
    assert ev["reaction"] == "🤔"
    assert ev["run_id"] == run.run_id
    assert isinstance(ev["revision"], int)


def test_et_afvist_reaktionskald_udsender_intet_event(isolated_runtime, monkeypatch):
    """Uden en kørende tur svarer værktøjet `error` — og så må intet event gå ud.

    Ellers ville klienten vise et emoji på en boble serveren ikke har rørt.
    """
    _kald_rea(monkeypatch)
    session_id = "chat-stroem-uden-tur"
    _opret_session(session_id)
    _slaa_reaktioner_til()
    run = _Run(session_id, "visible-stroem-uden-tur")
    # Ingen visible_runs-række: værktøjet afviser.
    _opret_brugermeddelelse(session_id)

    frames = _koer(run, "🤔")

    assert _reaktion_events(frames) == []


def test_et_andet_vaerktoej_udsender_ikke_reaktion_eventet(isolated_runtime, monkeypatch):
    """Kun `react_to_message` må trigge eventet — ikke hvert et værktøjskald."""
    _kald_rea(monkeypatch)
    session_id = "chat-stroem-andet-vaerktoej"
    _opret_session(session_id)
    _slaa_reaktioner_til()
    run = _Run(session_id, "visible-stroem-andet")
    _opret_koerende_tur(run)
    _opret_brugermeddelelse(session_id)

    calls = [{
        "id": "call_gl",
        "function": {"name": "get_chat_flow_state", "arguments": {}},
    }]
    out: dict = {}

    async def _go():
        frames: list[str] = []
        async for frame in vte.run_tool_batch(
            calls, run=run, loop=asyncio.get_running_loop(), tool_scope="chat",
            step_counter=0, heartbeat_interval_s=0.05,
            heartbeat_phase="agentic_tools", out=out,
            round_key=f"{run.run_id}:round:0",
        ):
            frames.append(frame)
        return frames

    frames = asyncio.run(_go())
    assert _reaktion_events(frames) == []
