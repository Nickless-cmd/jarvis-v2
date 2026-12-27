"""Persistent-session execution for the ordinary ``bash`` tool.

Kept separate from the web-tool facade so session lifecycle, retry and result
normalisation form one coherent unit.  The facade passes its compatibility
seams explicitly; older tests and callers may therefore still patch the
re-exported helpers on ``simple_tools_web``.
"""
from __future__ import annotations

import logging
from typing import Any, Callable

logger = logging.getLogger(__name__)


def execute_in_persistent_session(
    args: dict[str, Any],
    *,
    kanal_note: str,
    session_scope: Callable[[dict[str, Any]], str],
    get_session: Callable[[str | None], str | None],
    reset_session: Callable[[str | None], None],
    clip_output: Callable[..., str],
    max_output_chars: int,
) -> dict[str, Any] | None:
    """Run through the shared PTY session.

    ``None`` means that no command was dispatched because the session could
    not be opened.  Once dispatched, every terminal result is returned to the
    caller; re-running it in another shell could duplicate side effects and
    changes cwd/filesystem namespace.
    """
    command = str(args.get("command") or "")
    from core.services.parallel_shell_reads import isolated_read
    if command and isolated_read.get() == command:
        # Continue via the existing confined one-shot path in _exec_bash.
        # Operator routing, command policy and approvals already ran there.
        return None
    try:
        from core.tools.bash_session import _exec_bash_session_run

        bash_scope = session_scope(args)
        sid = get_session(bash_scope)
    except Exception as exc:
        logger.warning(
            "bash: kunne ikke aabne persistent session (%s) — "
            "falder tilbage til engangs-subprocess",
            exc,
        )
        return None

    if not sid:
        return None

    run_result = _exec_bash_session_run({
        "session_id": sid,
        "command": command,
        "timeout": 120.0,
        "_runtime_tool_use_id": args.get("_runtime_tool_use_id"),
    })
    # If the session died between resolve and run (rare but possible),
    # transparently retry with a fresh session once.
    err = str(run_result.get("error") or "")
    if "unknown session_id" in err or "session terminated" in err:
        reset_session(bash_scope)
        try:
            sid2 = get_session(bash_scope)
        except Exception:
            sid2 = None
        if sid2:
            run_result = _exec_bash_session_run({
                "session_id": sid2,
                "command": command,
                "timeout": 120.0,
                "_runtime_tool_use_id": args.get("_runtime_tool_use_id"),
            })
            err = str(run_result.get("error") or "")

    if run_result.get("status") not in ("ok", None) or "exit_code" not in run_result:
        logger.warning(
            "bash: persistent session returned uden fallback: %s",
            err or run_result.get("status") or "ukendt fejl",
        )
        output = str(run_result.get("output") or "").strip()
        status = str(run_result.get("status") or "error")
        response: dict[str, Any] = {
            "status": status,
            "text": output or str(run_result.get("note") or err or "[no output]"),
        }
        if status == "timeout" or run_result.get("timed_out"):
            response["timed_out"] = True
        if err:
            response["error"] = err
        if "exit_code" in run_result:
            response["exit_code"] = run_result.get("exit_code")
        if kanal_note:
            response["kanal"] = {"note": kanal_note}
        return response

    output = str(run_result.get("output") or "").strip()
    # ``text_full`` keeps the complete output for the tool-result store.
    full = output
    if len(output) > max_output_chars:
        output = clip_output(output, limit=max_output_chars)
    response: dict[str, Any] = {
        "text": output or "[no output]",
        "exit_code": run_result.get("exit_code"),
        "status": "ok",
    }
    if kanal_note:
        response["kanal"] = {"note": kanal_note}

    # A persistent shell cannot be confined per command.  Report that fact
    # when confinement was requested instead of implying that it was honoured.
    try:
        from core.services.bash_sandbox import is_enabled, kan_koere

        if is_enabled():
            response["confinement"] = {
                "requested": True,
                "actual": False,
                "honored": False,
                "available": kan_koere()[0],
                "enabled": True,
                "reason": (
                    "vedvarende delt shell — kan ikke indespærres "
                    "pr. kommando; kun engangs-stien kan"
                ),
            }
    except Exception:
        logger.warning(
            "bash: kunne ikke afgoere indespaerring paa den vedvarende sti",
            exc_info=True,
        )
    if full != output:
        response["text_full"] = full
    return response


__all__ = ["execute_in_persistent_session"]
