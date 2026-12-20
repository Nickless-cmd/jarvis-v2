"""Den agentiske runde logger hvilket tool-scope den FAKTISK koerte med.

Maalt 20/12-2026: 4 af 8 runs skiftede ``tools_sha`` mellem runderne — chat-
katalog (51 vaerktoejer) ↔ code-katalog (68). Telemetrien viser hvad der blev
sendt, men ikke hvilket scope der var sat. Denne linje baerer begge dele, saa
skiftet kan forklares i stedet for at gaettes.
"""
from __future__ import annotations

import ast
import hashlib
import inspect
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import core.services.visible_runs as vr  # noqa: E402


def _lines(caplog) -> list[str]:
    return [
        r.getMessage() for r in caplog.records
        if "agentic-round-tool-scope" in r.getMessage()
    ]


def test_logs_run_scope_round_and_tools(caplog) -> None:
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    tools = [{"type": "function", "function": {"name": "bash"}}]

    vr._log_round_tool_scope("visible-abc", 3, "code", tools)

    lines = _lines(caplog)
    assert len(lines) == 1, f"ventede én linje, fik {len(lines)}"
    msg = lines[0]
    assert "run_id=visible-abc" in msg
    assert "round=3" in msg
    assert "run_scope=code" in msg
    assert "tools=1" in msg


def test_tools_sha_matches_cache_telemetry(caplog) -> None:
    """Samme beregning som ``cache_telemetry`` — ellers kan linjen ikke matches."""
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    tools = [
        {"type": "function", "function": {"name": "read_file"}},
        {"type": "function", "function": {"name": "bash"}},
    ]
    expected = hashlib.sha256(
        json.dumps(tools, sort_keys=True, ensure_ascii=False)
        .encode("utf-8", "replace")
    ).hexdigest()[:16]

    vr._log_round_tool_scope("visible-abc", 1, "chat", tools)

    assert f"tools_sha={expected}" in _lines(caplog)[0]


def test_thread_scope_reads_the_ambient_contextvar(caplog) -> None:
    """``thread_scope`` er det ContextVar'en holder — ikke runnets egen vaerdi."""
    from core.tools.tool_scoping import reset_tool_scope, set_tool_scope

    caplog.set_level(logging.INFO, logger="uvicorn.error")
    token = set_tool_scope("chat")
    try:
        vr._log_round_tool_scope("visible-abc", 2, "code", [])
    finally:
        reset_tool_scope(token)

    msg = _lines(caplog)[0]
    assert "run_scope=code" in msg
    assert "thread_scope=chat" in msg, (
        "thread_scope skal vise ContextVar'en, saa en divergens fra run_scope "
        "kan ses"
    )


def test_pump_agentic_calls_the_logger() -> None:
    """KILDE-vagt (AST): pumpen skal kalde loggeren, ikke blot naevne den."""
    tree = ast.parse(inspect.getsource(vr))
    pump = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "_pump_agentic":
            pump = node
            break
    assert pump is not None, "_pump_agentic findes ikke — er funktionen omdoebt?"

    called = set()
    for node in ast.walk(pump):
        if isinstance(node, ast.Call):
            fn = node.func
            name = getattr(fn, "id", None) or getattr(fn, "attr", None)
            if name:
                called.add(name)

    assert "_log_round_tool_scope" in called, (
        "den agentiske pumpe logger ikke sit tool-scope — uden det kan et "
        "tools_sha-skift midt i et run ikke forklares"
    )
