"""Commit-værktøj uden shell — beskeden kan ikke fortolkes.

Målt 30/10-2026: en commit-besked med backticks blev skåret, fordi
``bash "git commit -m '<besked>'"`` sender beskeden gennem en shell FØR git
ser den. Reglen om at bruge en quoted heredoc stod i prompten den tur og
blev ikke anvendt — information var tilgængelig, men fik ingen indflydelse
på handlingen.

Dette værktøj flytter sikkerheden fra *hukommelse* til *handlingsvej*:
beskeden er et JSON-argument, og ``commit_with_attribution`` skriver den til
en temp-fil som ``git commit -F`` læser. Der er ingen shell imellem, så
backticks, ``$variabel`` og citationstegn er bare tegn.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


COMMIT_ATTRIBUTED_TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "commit_attributed",
            "description": (
                "Commit explicit file paths with canonical attribution WITHOUT "
                "going through a shell. The message is a JSON argument, so "
                "backticks, $variables and quotes cannot be interpreted by bash. "
                "Explicit `files` are REQUIRED — implicit `git add -A` is "
                "forbidden so concurrent sessions sharing a working tree cannot "
                "sweep each other's uncommitted files. Six audit trailers "
                "(Actor, Actor-Type, Run-ID, Session-ID, Origin, Approved-By) "
                "are appended automatically."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "message": {
                        "type": "string",
                        "description": (
                            "Commit subject and optional body. Attribution "
                            "trailers are appended automatically."
                        ),
                    },
                    "files": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": (
                            "Required explicit repo-relative paths to stage and "
                            "commit. Blanket pathspecs ('.', '*', '-A') and "
                            "empty lists are rejected."
                        ),
                    },
                    "repo": {
                        "type": "string",
                        "description": (
                            "Repository root. Defaults to the Jarvis project root."
                        ),
                    },
                },
                "required": ["message", "files"],
            },
        },
    },
]


def _resolve_session_id(args: dict[str, Any]) -> str:
    """Resolve the active session id from tool args or ContextVar."""
    sid = str(args.get("_runtime_session_id") or args.get("_session_id") or "").strip()
    if sid:
        return sid
    try:
        from core.services.session_context_resolve import aktiv_session_id
        return aktiv_session_id("")
    except Exception as exc:
        logger.debug("commit_attributed: session_id lookup failed: %s", exc)
        return ""


def _register_agent_commit(repo: str, result: dict[str, Any]) -> None:
    """Anchor agent-branch commits durably so the ref gate survives branch deletion."""
    branch = str(result.get("branch") or "")
    if not branch.startswith("agent/"):
        return
    try:
        import subprocess

        oid = subprocess.run(
            ["git", "-C", repo, "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10
        ).stdout.strip()
        if oid:
            from core.services.integration_authorization import record_agent_commit

            record_agent_commit(repo=repo, commit_oid=oid, branch=branch)
    except Exception as exc:  # commit exists; registration failure is surfaced
        logger.warning("commit_attributed: agent commit registration failed: %s", exc)
        result["note"] = (str(result.get("note") or "") +
                          " WARNING: agent-commit not registered with ref gate").strip()


def _exec_commit_attributed(args: dict[str, Any]) -> dict[str, Any]:
    """Commit eksplicitte stier med canonical attribution uden at gå gennem en shell."""
    message = str(args.get("message") or "").strip()
    if not message:
        return {"status": "error", "error": "message is required"}

    from core.runtime.config import PROJECT_ROOT

    repo = str(args.get("repo") or "").strip() or str(PROJECT_ROOT)

    raw_paths = args.get("files") or args.get("paths") or []
    if isinstance(raw_paths, str):
        raw_paths = [raw_paths]
    if not isinstance(raw_paths, list):
        raw_paths = []
    selected = tuple(str(p) for p in raw_paths if str(p))

    session_id = _resolve_session_id(args)
    session_touched: list[str] = []
    if session_id:
        try:
            from core.tools.simple_tools_enforcement import get_session_touched_paths
            session_touched = get_session_touched_paths(session_id)
        except Exception as exc:
            logger.debug("commit_attributed: could not load session touched paths: %s", exc)

    try:
        from core.services.git_actions import commit_paths_as_jarvis

        result = commit_paths_as_jarvis(
            repo,
            message,
            selected,
            session_touched_paths=session_touched or None,
        )
    except Exception as exc:  # self-safe: værktøjet må svare, ikke vælte turen
        return {"status": "error", "error": f"commit failed: {exc}"}

    if result.get("status") == "ok":
        if session_id:
            try:
                from core.tools.simple_tools_enforcement import record_session_commit
                record_session_commit(
                    session_id,
                    result.get("committed_files") or selected,
                )
            except Exception as exc:
                logger.debug("commit_attributed: record_session_commit failed: %s", exc)
        _register_agent_commit(repo, result)
        subject = message.splitlines()[0][:80]
        text = f"Committed {result.get('sha')} on {result.get('branch')}: {subject}"
        # Noten bærer det git's exit-kode ikke kunne sige: at der ER committet
        # alligevel, eller at der var fremmede staged / ikke-session-rørte filer.
        note = str(result.pop("note", "") or "").strip()
        result["text"] = f"{text}\n{note}" if note else text
    return result


COMMIT_ATTRIBUTED_TOOL_HANDLERS = {
    "commit_attributed": _exec_commit_attributed,
}
