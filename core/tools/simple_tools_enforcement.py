"""Commit-enforcement (repo-state attachment) for Jarvis' tool results.

Udskilt fra ``simple_tools.py`` (Boy Scout, 2026-07). Hver succesful mutation
(bash/write_file/edit_file/operator_*) får en ``{_repo_state: {...}}``-blok i
tool-resultatet der viser branch + dirty + edits_since_commit og eskalerer ved
tærskler 5 og 10 ("enforce, don't remind"). shared_cache-backed tæller pr.
session, nulstilles når en "git commit" lykkes. INGEN logik-ændring — kun flyt.
Fuldt selvstændig (kun lazy imports); re-importeret i ``simple_tools`` så
``get_tool_definitions``' handler-wrapping er uændret.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Sequence  # noqa: F401

logger = logging.getLogger(__name__)

_REPO_STATE_KEY_PREFIX = "commit_enforcement:"
_REPO_STATE_TTL_SECONDS = 24 * 60 * 60
_MAX_TOUCHED_PATHS = 100


def _normalize_touched_path(raw: str) -> str:
    """Normalize a mutated path to repo-relative POSIX form when inside PROJECT_ROOT."""
    text = str(raw or "").strip().replace("\\", "/")
    if not text:
        return ""
    candidate = Path(text)
    if candidate.is_absolute():
        try:
            from core.runtime.config import PROJECT_ROOT
            text = candidate.resolve().relative_to(Path(PROJECT_ROOT).resolve()).as_posix()
        except Exception as exc:
            logger.debug("could not relativize touched path %s: %s", raw, exc)
    while text.startswith("./") and len(text) > 2:
        text = text[2:]
    return text


def _extract_mutated_paths(tool_name: str, args: dict) -> list[str]:
    """Extract file paths mutated by a file-writing tool call."""
    if not isinstance(args, dict):
        return []
    out: list[str] = []
    if tool_name in ("write_file", "edit_file", "operator_write_file", "operator_edit_file"):
        for key in ("path", "file_path"):
            val = args.get(key)
            if isinstance(val, str) and val.strip():
                norm = _normalize_touched_path(val)
                if norm:
                    out.append(norm)
                break
    elif tool_name == "operator_multi_edit":
        raw_edits = args.get("edits")
        if isinstance(raw_edits, list):
            for item in raw_edits:
                if isinstance(item, dict):
                    val = item.get("path") or item.get("file_path")
                    if isinstance(val, str) and val.strip():
                        norm = _normalize_touched_path(val)
                        if norm and norm not in out:
                            out.append(norm)
    return out


def _repo_state_record_touched_paths(session_id: str, paths: Sequence[str]) -> None:
    """Record repo paths mutated by this session for commit-ownership checks."""
    cleaned = [_normalize_touched_path(p) for p in paths if str(p or "").strip()]
    cleaned = [p for p in cleaned if p]
    if not session_id or not cleaned:
        return
    try:
        from core.services import shared_cache as _sc
        cur = _sc.get(_repo_state_session_key(session_id))
        if not isinstance(cur, dict):
            cur = {"edits": 0}
        existing = list(cur.get("touched_paths") or [])
        for p in cleaned:
            if p in existing:
                existing.remove(p)
            existing.append(p)
        if len(existing) > _MAX_TOUCHED_PATHS:
            existing = existing[-_MAX_TOUCHED_PATHS:]
        cur["touched_paths"] = existing
        _sc.set(_repo_state_session_key(session_id), cur, ttl_seconds=_REPO_STATE_TTL_SECONDS)
    except Exception as exc:
        logger.debug("_repo_state_record_touched_paths failed: %s", exc)


def get_session_touched_paths(session_id: str) -> list[str]:
    """Return normalized file paths mutated in this session since last commit."""
    if not session_id:
        return []
    try:
        from core.services import shared_cache as _sc
        cur = _sc.get(_repo_state_session_key(session_id))
        if isinstance(cur, dict):
            return [str(p) for p in (cur.get("touched_paths") or []) if str(p).strip()]
    except Exception as exc:
        logger.debug("get_session_touched_paths failed: %s", exc)
    return []


def record_session_commit(session_id: str, committed_paths: Sequence[str] = ()) -> None:
    """Remove committed paths from the session's touched-path list and update counter."""
    if not session_id:
        return
    try:
        from core.services import shared_cache as _sc
        cur = _sc.get(_repo_state_session_key(session_id))
        if not isinstance(cur, dict):
            cur = {"edits": 0}
        committed_set = {_normalize_touched_path(p) for p in committed_paths if str(p or "").strip()}
        if committed_set:
            remaining = [
                str(p) for p in (cur.get("touched_paths") or [])
                if _normalize_touched_path(str(p)) not in committed_set
            ]
        else:
            remaining = []
        cur["touched_paths"] = remaining
        cur["edits"] = len(remaining)
        _sc.set(_repo_state_session_key(session_id), cur, ttl_seconds=_REPO_STATE_TTL_SECONDS)
    except Exception as exc:
        logger.debug("record_session_commit failed: %s", exc)


def _repo_state_session_key(session_id: str) -> str:
    return _REPO_STATE_KEY_PREFIX + session_id


def _repo_state_get_counter(session_id: str) -> int:
    try:
        from core.services import shared_cache as _sc
        v = _sc.get(_repo_state_session_key(session_id))
        if isinstance(v, dict):
            return int(v.get("edits", 0))
    except Exception:
        pass
    return 0


def _repo_state_bump_counter(session_id: str, delta: int = 1) -> int:
    try:
        from core.services import shared_cache as _sc
        cur = _sc.get(_repo_state_session_key(session_id))
        if not isinstance(cur, dict):
            cur = {"edits": 0}
        new_count = max(0, int(cur.get("edits", 0)) + delta)
        cur["edits"] = new_count
        _sc.set(_repo_state_session_key(session_id), cur, ttl_seconds=_REPO_STATE_TTL_SECONDS)
        return new_count
    except Exception:
        return 0


def _repo_state_reset_counter(session_id: str) -> None:
    try:
        from core.services import shared_cache as _sc
        _sc.set(
            _repo_state_session_key(session_id),
            {"edits": 0, "touched_paths": []},
            ttl_seconds=_REPO_STATE_TTL_SECONDS,
        )
    except Exception as exc:
        logger.debug("_repo_state_reset_counter failed: %s", exc)


def _detect_git_commit_in_bash(command: str, stdout: str) -> bool:
    """True when raw Git or the attributed wrapper completed a commit."""
    cmd = (command or "").lower()
    if "git commit" not in cmd and "commit_with_attribution.py" not in cmd:
        return False
    out = (stdout or "").lower()
    if "nothing to commit" in out or "working tree clean" in out:
        return False
    # Tegn pa succes: "master|main" og en commit-SHA-prefix
    if "[" in out and "]" in out:
        return True
    return True  # default optimistic - kommandoen kørte uden at fejle åbenlyst


def _attach_repo_state(
    result: dict,
    *,
    session_id: str,
    bumped: bool = True,
    bash_command: str = "",
) -> dict:
    """Augmenter tool-result med _repo_state-blok. Idempotent ved fejl."""
    try:
        if not isinstance(result, dict):
            return result
        if result.get("status") and result.get("status") != "ok":
            return result  # fejlede resultater får ikke en bump

        # Reset counter hvis dette var en succesful git commit
        if bash_command and _detect_git_commit_in_bash(bash_command, str(result.get("stdout") or "")):
            _repo_state_reset_counter(session_id)
            bumped = False
            edits = 0
        elif bumped:
            edits = _repo_state_bump_counter(session_id, delta=1)
        else:
            edits = _repo_state_get_counter(session_id)

        # Hent live git-state via eksisterende endpoint-helper (container)
        try:
            from apps.api.jarvis_api.routes.chat import _git_status_sync
            git_state = _git_status_sync("container", "")
        except Exception:
            git_state = {}

        dirty_count = int(git_state.get("dirty") or 0)
        block = {
            "branch": git_state.get("branch") or "?",
            "dirty": dirty_count > 0,
            "modified_count": dirty_count,
            "lines_added": int(git_state.get("added") or 0),
            "lines_removed": int(git_state.get("removed") or 0),
            "edits_since_commit": edits,
        }

        # Phase B - eskalering
        if edits >= 10 and block["dirty"]:
            block["urgency"] = "high"
            block["warning"] = (
                f"⚠️⚠️  {edits} ulandede mutations-kald uden commit. "
                "Commit NU. Du blokerer din egen tråd."
            )
        elif edits >= 5 and block["dirty"]:
            block["urgency"] = "elevated"
            block["warning"] = (
                f"⚠️  {edits} mutations-kald uden commit siden sidst. "
                "Kør git commit nu så next-turn ikke er rebase-helvede."
            )
        elif block["dirty"]:
            block["urgency"] = "normal"
        else:
            block["urgency"] = "clean"

        result["_repo_state"] = block
        return result
    except Exception as exc:
        try:
            from logging import getLogger
            getLogger(__name__).debug("_attach_repo_state failed: %s", exc)
        except Exception:
            pass
        return result



def _enforce_wrapper(tool_name: str, fn):
    """Returner en wrapper der attacher _repo_state efter fn er kørt.
    Mutation-tools får bumped=True; alt andet bumped=False (men stadig
    repo-state for context)."""
    MUTATION_TOOLS = {
        "bash", "write_file", "edit_file",
        "operator_bash", "operator_write_file", "operator_edit_file",
        "operator_multi_edit",
    }
    bumped = tool_name in MUTATION_TOOLS
    def _wrapped(args: dict) -> dict:
        out = fn(args)
        try:
            sid = _commit_enforcement_session_id(args)
            if bumped and isinstance(out, dict) and (not out.get("status") or out.get("status") == "ok"):
                mutated = _extract_mutated_paths(tool_name, args)
                if mutated:
                    _repo_state_record_touched_paths(sid, mutated)
            bash_cmd = str(args.get("command") or "") if tool_name in ("bash", "operator_bash") else ""
            return _attach_repo_state(out, session_id=sid, bumped=bumped, bash_command=bash_cmd)
        except Exception as exc:
            logger.debug("_enforce_wrapper failed for %s: %s", tool_name, exc)
            return out
    return _wrapped


def _commit_enforcement_session_id(args: dict) -> str:
    return str(
        args.get("_runtime_session_id")
        or args.get("_session_id")
        or "default"
    )
