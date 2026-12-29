"""Read-only Nexus operations for the owner-approved visible-conversation audit (v2).

Five read-only operations behind the closed registry, granted to
``external:chatgpt`` after Bjørn's approval of the Audit v2 spec
(nxm_6b85505cae8f499fa7ae, 2026-12-28):

  visible.audit.runs     visible runs per mode: ids, trigger, status, counts
  visible.audit.rounds   recorded prompt rounds for one run + run-level cost
  visible.audit.calls    recorded tool calls for one run (event journal)
  visible.audit.script   masked command/script excerpt for one call
  visible.audit.summary  7/30/90-day aggregates over the same cohort

Data sources are the deployed stores, not UI state: ``visible_runs``,
``chat_sessions``, ``visible_prompt_rounds``, ``costs`` and the ``events``
journal (``tool.completed`` / ``tool.execution_timing``). Gaps are reported as
gaps — missing telemetry is never read as zero activity.

Measured 28/12-2026 before writing this module:
  - ``agent_tool_calls`` joins to ``agent_runs`` only; zero rows match a
    visible run id. Visible tool calls live in the ``events`` journal.
  - mode: ``chat_sessions.kind`` is 'chat' or 'code' for the sessions that
    have a row; many runs have no session row — reported as unknown mode.
  - cost is recorded per run (``costs.run_id``), never per round — exposed
    once with attribution='run'.
  - no parent/child call relation is recorded for visible runs — reported,
    not guessed.
"""
from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from core.services import nexus_brain_readonly as ro
from core.services import nexus_ops_audit_read as audit
from core.services.nexus_ops_repo import OperationRefused

logger = logging.getLogger(__name__)

CAP_AUDIT_READ = audit.CAP_AUDIT_READ
MAX_ROWS = audit.MAX_ROWS
MAX_EXCERPT_BYTES = audit.MAX_EXCERPT_BYTES

_MODES = ("chat", "code")
_TRIGGERS = ("user", "wakeup", "retry", "routine", "autonomous", "unknown")

#: Derived from the fields that exist in ``visible_runs`` (measured 28/12-2026).
_TRIGGER_SQL = (
    "CASE WHEN r.recovery_attempt > 0 THEN 'retry' "
    "WHEN r.session_id LIKE 'routine-%' THEN 'routine' "
    "WHEN r.session_id LIKE 'auto-%' THEN 'wakeup' "
    "WHEN r.session_id LIKE 'chat-%' THEN 'user' "
    "WHEN r.run_id LIKE 'autonomous-%' THEN 'autonomous' "
    "ELSE 'unknown' END"
)


# ── shared helpers ───────────────────────────────────────────────────────
def _parse_utc(value: Any, key: str) -> str:
    raw = str(value or "").strip()
    if not raw:
        raise OperationRefused(f"{key} is required", code="INVALID_PARAMS")
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise OperationRefused(f"{key} must be an ISO-8601 UTC timestamp",
                               code="INVALID_PARAMS") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _window(params: dict[str, Any], default_days: int = 7) -> tuple[str, str]:
    now = datetime.now(timezone.utc)
    to_utc = _parse_utc(params.get("to_utc") or now.isoformat(), "to_utc")
    from_raw = params.get("from_utc")
    if from_raw:
        from_utc = _parse_utc(from_raw, "from_utc")
    else:
        from_utc = (datetime.fromisoformat(to_utc.replace("Z", "+00:00"))
                    - timedelta(days=default_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    f_dt = datetime.fromisoformat(from_utc.replace("Z", "+00:00"))
    t_dt = datetime.fromisoformat(to_utc.replace("Z", "+00:00"))
    if f_dt > t_dt:
        raise OperationRefused("from_utc must be before to_utc", code="INVALID_PARAMS")
    if (t_dt - f_dt).days > 90:
        raise OperationRefused("window must not exceed 90 days", code="INVALID_PARAMS")
    return from_utc, to_utc


def _require_run(conn: sqlite3.Connection, run_id: str, scope: str) -> dict[str, Any] | None:
    cur = conn.execute(
        "SELECT r.run_id, r.session_id, r.status, r.started_at, r.finished_at, "
        "r.provider, r.model, s.kind AS mode "
        "FROM visible_runs r LEFT JOIN chat_sessions s ON s.session_id = r.session_id "
        "WHERE r.run_id = ? AND r.user_id = ?",
        (run_id, scope),
    )
    names = [d[0] for d in cur.description]
    row = cur.fetchone()
    return dict(zip(names, row)) if row else None


def _session_ref(session_id: str) -> str:
    if not session_id:
        return ""
    return "sess_" + hashlib.sha256(session_id.encode("utf-8")).hexdigest()[:12]


def _connect() -> sqlite3.Connection:
    return sqlite3.connect(f"file:{audit._MAIN_DB}?mode=ro", uri=True)


# ── visible.audit.runs ───────────────────────────────────────────────────
def _runs(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    principal, err = audit._check(mandate, "visible.audit.runs")
    if err:
        return err
    mode = str(params.get("mode") or "").strip().lower()
    if mode not in _MODES:
        return audit._refuse("visible.audit.runs", principal, "INVALID_PARAMS",
                             "mode must be 'chat' or 'code'")
    trigger = str(params.get("trigger") or "").strip().lower()
    if trigger and trigger not in _TRIGGERS:
        return audit._refuse("visible.audit.runs", principal, "INVALID_PARAMS",
                             "trigger must be one of: " + ", ".join(_TRIGGERS))
    run_id = str(params.get("run_id") or "").strip()
    if run_id and not (len(run_id) <= 80 and all(ch.isalnum() or ch in "-_" for ch in run_id)):
        return audit._refuse("visible.audit.runs", principal, "INVALID_PARAMS", "invalid run_id")
    limit = audit._int_param(params, "limit", default=MAX_ROWS, minimum=1, maximum=MAX_ROWS)
    offset = audit._int_param(params, "cursor", default=0, minimum=0, maximum=100_000)
    from_utc, to_utc = _window(params)
    scope = audit._owner_scope(mandate)
    if not scope:
        return audit._refuse("visible.audit.runs", principal, "DENIED", "no verified owner scope")
    if not audit._MAIN_DB.is_file():
        return audit._refuse("visible.audit.runs", principal, "NOT_FOUND", "main db not found")

    conn = _connect()
    try:
        where = ["r.user_id = ?", "datetime(r.started_at) >= datetime(?)",
                 "datetime(r.started_at) <= datetime(?)", "s.kind = ?"]
        args: list[Any] = [scope, from_utc, to_utc, mode]
        if trigger:
            where.append(f"({_TRIGGER_SQL}) = ?")
            args.append(trigger)
        if run_id:
            where.append("r.run_id = ?")
            args.append(run_id)
        base = ("FROM visible_runs r LEFT JOIN chat_sessions s ON s.session_id = r.session_id "
                "WHERE " + " AND ".join(where))
        total = conn.execute("SELECT COUNT(*) " + base, args).fetchone()[0]
        cur = conn.execute(
            "SELECT r.run_id, r.session_id, r.lane, r.provider, r.model, r.status, "
            "r.started_at, r.finished_at, r.recovery_attempt, s.kind, " + _TRIGGER_SQL +
            " AS trigger " + base + " ORDER BY r.started_at DESC, r.run_id DESC LIMIT ? OFFSET ?",
            (*args, limit, offset),
        )
        names = [d[0] for d in cur.description]
        raw_rows = [dict(zip(names, r)) for r in cur.fetchall()]
        page_ids = [r["run_id"] for r in raw_rows]
        rounds: dict[str, int] = {}
        calls: dict[str, int] = {}
        cost: dict[str, float] = {}
        if page_ids:
            marks = ",".join("?" * len(page_ids))
            for rid, n in conn.execute(
                f"SELECT run_id, COUNT(*) FROM visible_prompt_rounds WHERE run_id IN ({marks}) "
                "GROUP BY run_id", page_ids):
                rounds[rid] = int(n)
            for rid, n in conn.execute(
                "SELECT json_extract(payload_json,'$.run_id') rid, COUNT(*) FROM events "
                f"WHERE kind='tool.completed' AND json_extract(payload_json,'$.run_id') IN ({marks}) "
                "GROUP BY rid", page_ids):
                calls[str(rid)] = int(n)
            for rid, total_cost in conn.execute(
                f"SELECT run_id, SUM(cost_usd) FROM costs WHERE run_id IN ({marks}) GROUP BY run_id",
                page_ids):
                cost[rid] = round(float(total_cost or 0.0), 6)
        unknown_mode = conn.execute(
            "SELECT COUNT(*) FROM visible_runs r LEFT JOIN chat_sessions s "
            "ON s.session_id = r.session_id WHERE r.user_id = ? "
            "AND datetime(r.started_at) >= datetime(?) AND datetime(r.started_at) <= datetime(?) "
            "AND s.kind IS NULL", (scope, from_utc, to_utc)).fetchone()[0]
    except Exception as exc:
        logger.warning("nexus visible-audit: runs query failed: %s", type(exc).__name__)
        return audit._refuse("visible.audit.runs", principal, "QUERY_FAILED", "runs query failed")
    finally:
        conn.close()

    rows = [{
        "run_id": r["run_id"],
        "session_ref": _session_ref(r["session_id"] or ""),
        "mode": r["kind"],
        "trigger": r["trigger"],
        "status": r["status"],
        "started_at": r["started_at"],
        "finished_at": r["finished_at"],
        "lane": r["lane"],
        "provider": r["provider"],
        "model": r["model"],
        "recovery_attempt": int(r["recovery_attempt"] or 0),
        "counts": {"rounds": rounds.get(r["run_id"], 0),
                   "tool_calls": calls.get(r["run_id"], 0),
                   "cost_usd": cost.get(r["run_id"], 0.0)},
    } for r in raw_rows]
    audit._emit("visible.audit.runs", principal, status="ok", rows=len(rows))
    return audit._clip_response({
        "status": "ok", "operation": "visible.audit.runs",
        "window": {"from_utc": from_utc, "to_utc": to_utc}, "mode": mode,
        "rows": rows, "limit": limit, "cursor": offset,
        "coverage": {
            "total_matching": int(total),
            "returned": len(rows),
            "has_more": offset + len(rows) < int(total),
            "next_cursor": offset + len(rows) if offset + len(rows) < int(total) else None,
            "runs_without_mode": int(unknown_mode),
            "note": "runs without a chat_sessions row have unknown mode and are excluded "
                    "by the mode filter; agent_tool_calls is agent-only and never joined here",
        },
    })


# ── visible.audit.rounds ─────────────────────────────────────────────────
def _rounds(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    principal, err = audit._check(mandate, "visible.audit.rounds")
    if err:
        return err
    run_id = str(params.get("run_id") or "").strip()
    if not run_id:
        return audit._refuse("visible.audit.rounds", principal, "INVALID_PARAMS", "run_id is required")
    limit = audit._int_param(params, "limit", default=MAX_ROWS, minimum=1, maximum=MAX_ROWS)
    offset = audit._int_param(params, "cursor", default=0, minimum=0, maximum=100_000)
    scope = audit._owner_scope(mandate)
    if not scope:
        return audit._refuse("visible.audit.rounds", principal, "DENIED", "no verified owner scope")
    if not audit._MAIN_DB.is_file():
        return audit._refuse("visible.audit.rounds", principal, "NOT_FOUND", "main db not found")

    conn = _connect()
    try:
        run = _require_run(conn, run_id, scope)
        if run is None:
            return audit._refuse("visible.audit.rounds", principal, "NOT_FOUND",
                                 "no such run in your owner scope")
        total = conn.execute("SELECT COUNT(*) FROM visible_prompt_rounds WHERE run_id = ?",
                             (run_id,)).fetchone()[0]
        cur = conn.execute(
            "SELECT round_num, provider, model, prompt_chars, section_count, created_at "
            "FROM visible_prompt_rounds WHERE run_id = ? ORDER BY round_num LIMIT ? OFFSET ?",
            (run_id, limit, offset),
        )
        names = [d[0] for d in cur.description]
        rows = [dict(zip(names, r)) for r in cur.fetchall()]
        cost_row = conn.execute(
            "SELECT COUNT(*), COALESCE(SUM(input_tokens),0), COALESCE(SUM(output_tokens),0), "
            "COALESCE(SUM(cache_hit_tokens),0), COALESCE(SUM(cache_miss_tokens),0), "
            "COALESCE(SUM(cost_usd),0), MIN(created_at), MAX(created_at) "
            "FROM costs WHERE run_id = ?", (run_id,)).fetchone()
        start_events = conn.execute(
            "SELECT COUNT(*) FROM events WHERE kind='runtime.agentic_round_start' "
            "AND json_extract(payload_json,'$.run_id') = ?", (run_id,)).fetchone()[0]
    except Exception as exc:
        logger.warning("nexus visible-audit: rounds query failed: %s", type(exc).__name__)
        return audit._refuse("visible.audit.rounds", principal, "QUERY_FAILED", "rounds query failed")
    finally:
        conn.close()

    audit._emit("visible.audit.rounds", principal, status="ok", rows=len(rows))
    return audit._clip_response({
        "status": "ok", "operation": "visible.audit.rounds", "run_id": run_id,
        "rows": rows, "limit": limit, "cursor": offset,
        "coverage": {
            "total_matching": int(total),
            "returned": len(rows),
            "has_more": offset + len(rows) < int(total),
            "agentic_round_start_events": int(start_events),
            "note": "visible_prompt_rounds is the recorded prompt-round projection; "
                    "cost exists only per run (attribution='run') and is never "
                    "distributed to rounds by time proximity",
        },
        "cost": {
            "attribution": "run",
            "rows": int(cost_row[0]),
            "input_tokens": int(cost_row[1]),
            "output_tokens": int(cost_row[2]),
            "cache_hit_tokens": int(cost_row[3]),
            "cache_miss_tokens": int(cost_row[4]),
            "cost_usd": round(float(cost_row[5] or 0.0), 6),
            "first_at": cost_row[6], "last_at": cost_row[7],
        },
    })


# ── visible.audit.calls ──────────────────────────────────────────────────
def _calls(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    principal, err = audit._check(mandate, "visible.audit.calls")
    if err:
        return err
    run_id = str(params.get("run_id") or "").strip()
    if not run_id:
        return audit._refuse("visible.audit.calls", principal, "INVALID_PARAMS", "run_id is required")
    round_raw = params.get("round_id")
    round_num: int | None = None
    if round_raw is not None:
        try:
            round_num = int(round_raw)
        except (TypeError, ValueError):  # non-integer round_id is a client error, refused below
            return audit._refuse("visible.audit.calls", principal, "INVALID_PARAMS",
                                 "round_id must be an integer round number")
    parent = str(params.get("parent_call_id") or "").strip()
    limit = audit._int_param(params, "limit", default=MAX_ROWS, minimum=1, maximum=MAX_ROWS)
    offset = audit._int_param(params, "cursor", default=0, minimum=0, maximum=100_000)
    scope = audit._owner_scope(mandate)
    if not scope:
        return audit._refuse("visible.audit.calls", principal, "DENIED", "no verified owner scope")
    if not audit._MAIN_DB.is_file():
        return audit._refuse("visible.audit.calls", principal, "NOT_FOUND", "main db not found")

    conn = _connect()
    try:
        run = _require_run(conn, run_id, scope)
        if run is None:
            return audit._refuse("visible.audit.calls", principal, "NOT_FOUND",
                                 "no such run in your owner scope")
        sql = ("SELECT id, created_at, payload_json FROM events "
               "WHERE kind='tool.completed' AND json_extract(payload_json,'$.run_id') = ?")
        args: list[Any] = [run_id]
        if round_num is not None:
            sql += " AND json_extract(payload_json,'$.round_key') = ?"
            args.append(f"{run_id}:round:{round_num}")
        sql += " ORDER BY id"
        raw = conn.execute(sql, args).fetchall()
        timing: dict[str, float] = {}
        for payload in conn.execute(
            "SELECT payload_json FROM events WHERE kind='tool.execution_timing' "
            "AND json_extract(payload_json,'$.run_id') = ?", (run_id,)):
            try:
                d = json.loads(payload[0] or "{}")
            except Exception as exc:
                logger.warning("nexus visible-audit: timing payload unparseable: %s", type(exc).__name__)
                continue
            ms = d.get("total_visible_ms")
            if ms is not None and d.get("tool_use_id"):
                timing[str(d["tool_use_id"])] = float(ms)
    except Exception as exc:
        logger.warning("nexus visible-audit: calls query failed: %s", type(exc).__name__)
        return audit._refuse("visible.audit.calls", principal, "QUERY_FAILED", "calls query failed")
    finally:
        conn.close()

    calls: list[dict[str, Any]] = []
    for idx, (eid, created_at, payload) in enumerate(raw, start=1):
        try:
            d = json.loads(payload or "{}")
        except Exception as exc:
            logger.warning("nexus visible-audit: call payload unparseable: %s", type(exc).__name__)
            continue
        if parent and str(d.get("call_id") or "") != parent:
            continue
        tuid = str(d.get("tool_use_id") or "")
        calls.append({
            "sequence": idx,
            "call_id": str(d.get("call_id") or tuid),
            "tool_use_id": tuid,
            "tool": str(d.get("tool") or ""),
            "status": str(d.get("status") or ""),
            "exit_code": d.get("exit_code"),
            "round_key": str(d.get("round_key") or ""),
            "execution_target": str(d.get("execution_target") or ""),
            "mutating": bool(d.get("mutating")) if d.get("mutating") is not None else None,
            "completed_at": created_at,
            "duration_ms": timing.get(tuid),
            "parent_call_id": None,
        })
    total = len(calls)
    page = calls[offset:offset + limit]
    ptc_parents = [c for c in calls if c["tool"] == "run_code"]
    ptc_parent_ms = round(sum(float(c["duration_ms"] or 0.0) for c in ptc_parents), 1)
    timed = sum(1 for c in calls if c["duration_ms"] is not None)
    with_round = sum(1 for c in calls if c["round_key"])
    audit._emit("visible.audit.calls", principal, status="ok", rows=len(page))
    return audit._clip_response({
        "status": "ok", "operation": "visible.audit.calls", "run_id": run_id,
        "rows": page, "limit": limit, "cursor": offset,
        "coverage": {
            "total_matching": total,
            "returned": len(page),
            "has_more": offset + len(page) < total,
            "parentage_recorded": False,
            "observed_children": 0,
            "children_unknown": True,
            "timing_joined": timed,
            "round_key_present": with_round,
            "note": "call rows come from the events journal (tool.completed); no parent/child "
                    "relation is recorded for visible runs, so parent_call_id is null and "
                    "dependencies are not asserted; timing joins tool.execution_timing by "
                    "tool_use_id; observed_children=0 is what was found, children_unknown=true "
                    "means the true count cannot be established from existing data",
        },
        "proxy": {
            "kind": "parent_duration_upper_bound",
            "ptc_parents": len(ptc_parents),
            "ptc_parent_duration_ms": ptc_parent_ms,
            "note": "nested/PTC child calls are not persisted for visible runs. A run_code "
                    "call's duration_ms is an UPPER BOUND on its nested work (it also covers "
                    "script execution and tool overhead) and is NOT a child count. Use it as a "
                    "magnitude proxy only; an exact child list needs new registration in the "
                    "run_code execution path",
        },
    })


# ── visible.audit.script ─────────────────────────────────────────────────
def _classify(tool: str, command: str) -> str:
    if tool == "run_code":
        return "ptc_dispatch"
    if tool in ("bash", "bash_session_run"):
        if "<<" in command or "\n" in command:
            return "script"
        if any(tok in command for tok in ("&&", ";", "|")):
            return "compound_shell"
        return "direct_shell"
    return "other"


def _script(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    principal, err = audit._check(mandate, "visible.audit.script")
    if err:
        return err
    run_id = str(params.get("run_id") or "").strip()
    call_id = str(params.get("call_id") or "").strip()
    if not run_id or not call_id:
        return audit._refuse("visible.audit.script", principal, "INVALID_PARAMS",
                             "run_id and call_id are required")
    scope = audit._owner_scope(mandate)
    if not scope:
        return audit._refuse("visible.audit.script", principal, "DENIED", "no verified owner scope")
    if not audit._MAIN_DB.is_file():
        return audit._refuse("visible.audit.script", principal, "NOT_FOUND", "main db not found")

    conn = _connect()
    try:
        run = _require_run(conn, run_id, scope)
        if run is None:
            return audit._refuse("visible.audit.script", principal, "NOT_FOUND",
                                 "no such run in your owner scope")
        row = conn.execute(
            "SELECT created_at, payload_json FROM events WHERE kind='tool.completed' "
            "AND json_extract(payload_json,'$.run_id') = ? "
            "AND (json_extract(payload_json,'$.call_id') = ? "
            "     OR json_extract(payload_json,'$.tool_use_id') = ?) LIMIT 1",
            (run_id, call_id, call_id)).fetchone()
    except Exception as exc:
        logger.warning("nexus visible-audit: script query failed: %s", type(exc).__name__)
        return audit._refuse("visible.audit.script", principal, "QUERY_FAILED", "script query failed")
    finally:
        conn.close()
    if row is None:
        return audit._refuse("visible.audit.script", principal, "NOT_FOUND", "no such call")

    created_at, payload = row
    try:
        d = json.loads(payload or "{}")
    except Exception:
        d = {}
    tool = str(d.get("tool") or "")
    command = str(d.get("command") or "")
    masked, was_redacted = ro.redact_text(command) if command else ("", False)
    encoded = masked.encode("utf-8")
    truncated = len(encoded) > MAX_EXCERPT_BYTES
    if truncated:
        masked = encoded[:MAX_EXCERPT_BYTES].decode("utf-8", "ignore")
    audit._emit("visible.audit.script", principal, status="ok", rows=1,
                redacted=was_redacted or truncated)
    return audit._clip_response({
        "status": "ok", "operation": "visible.audit.script",
        "run_id": run_id, "call_id": call_id, "tool": tool,
        "execution_kind": _classify(tool, command),
        "language": "shell" if tool in ("bash", "bash_session_run") else
                    ("javascript" if tool == "run_code" else "unknown"),
        "status_code": str(d.get("status") or ""),
        "exit_code": d.get("exit_code"),
        "excerpt": masked if command else None,
        "excerpt_available": bool(command),
        "truncated": truncated, "redacted": was_redacted,
        "completed_at": created_at,
        "observed_children": 0,
        "coverage": {
            "children_recorded": False,
            "children_unknown": True,
            "note": "PTC child operations and script result summaries are not persisted "
                    "separately for visible runs (measured 28/12-2026); a successful parent "
                    "or a run_code label is not evidence of executed children; "
                    "observed_children=0 is what was found, children_unknown=true means the "
                    "true count cannot be established from existing data",
        },
        "proxy": {
            "kind": "parent_duration_upper_bound",
            "note": "the parent call's duration_ms (visible.audit.calls) is an upper bound on "
                    "nested work and is not a child count",
        },
    })


# ── visible.audit.summary ────────────────────────────────────────────────
def _summary(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    principal, err = audit._check(mandate, "visible.audit.summary")
    if err:
        return err
    mode = str(params.get("mode") or "").strip().lower()
    if mode not in _MODES:
        return audit._refuse("visible.audit.summary", principal, "INVALID_PARAMS",
                             "mode must be 'chat' or 'code'")
    cutoff = _parse_utc(params.get("cutoff_utc") or datetime.now(timezone.utc).isoformat(),
                        "cutoff_utc")
    days = audit._int_param(params, "window_days", default=7, minimum=1, maximum=90)
    scope = audit._owner_scope(mandate)
    if not scope:
        return audit._refuse("visible.audit.summary", principal, "DENIED", "no verified owner scope")
    if not audit._MAIN_DB.is_file():
        return audit._refuse("visible.audit.summary", principal, "NOT_FOUND", "main db not found")
    c_dt = datetime.fromisoformat(cutoff.replace("Z", "+00:00"))
    from_utc = (c_dt - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")

    conn = _connect()
    try:
        base = ("FROM visible_runs r LEFT JOIN chat_sessions s ON s.session_id = r.session_id "
                "WHERE r.user_id = ? AND s.kind = ? "
                "AND datetime(r.started_at) >= datetime(?) AND datetime(r.started_at) <= datetime(?)")
        args = (scope, mode, from_utc, cutoff)
        tot = conn.execute(
            "SELECT COUNT(*), "
            "SUM(CASE WHEN r.status='completed' THEN 1 ELSE 0 END), "
            "SUM(CASE WHEN r.status='failed' THEN 1 ELSE 0 END), "
            "SUM(CASE WHEN r.status='interrupted' THEN 1 ELSE 0 END), "
            "MIN(r.started_at), MAX(r.started_at) " + base, args).fetchone()
        rounds_n = conn.execute(
            "SELECT COUNT(*) FROM visible_prompt_rounds p JOIN visible_runs r ON r.run_id=p.run_id "
            "LEFT JOIN chat_sessions s ON s.session_id=r.session_id "
            "WHERE r.user_id=? AND s.kind=? AND datetime(r.started_at)>=datetime(?) "
            "AND datetime(r.started_at)<=datetime(?)", args).fetchone()[0]
        ev = conn.execute(
            "SELECT COUNT(*), COUNT(DISTINCT json_extract(e.payload_json,'$.run_id')), "
            "SUM(CASE WHEN json_extract(e.payload_json,'$.tool')='run_code' THEN 1 ELSE 0 END), "
            "SUM(CASE WHEN json_extract(e.payload_json,'$.tool') IN ('bash','bash_session_run') "
            "THEN 1 ELSE 0 END) "
            "FROM events e JOIN visible_runs r "
            "ON r.run_id = json_extract(e.payload_json,'$.run_id') "
            "LEFT JOIN chat_sessions s ON s.session_id = r.session_id "
            "WHERE e.kind='tool.completed' AND r.user_id=? AND s.kind=? "
            "AND datetime(r.started_at)>=datetime(?) AND datetime(r.started_at)<=datetime(?)",
            args).fetchone()
        cost = conn.execute(
            "SELECT COALESCE(SUM(c.cost_usd),0), COALESCE(SUM(c.input_tokens),0), "
            "COALESCE(SUM(c.output_tokens),0) "
            "FROM costs c JOIN visible_runs r ON r.run_id=c.run_id "
            "LEFT JOIN chat_sessions s ON s.session_id=r.session_id "
            "WHERE r.user_id=? AND s.kind=? AND datetime(r.started_at)>=datetime(?) "
            "AND datetime(r.started_at)<=datetime(?)", args).fetchone()
    except Exception as exc:
        logger.warning("nexus visible-audit: summary query failed: %s", type(exc).__name__)
        return audit._refuse("visible.audit.summary", principal, "QUERY_FAILED",
                             "summary query failed")
    finally:
        conn.close()

    total = int(tot[0] or 0)
    audit._emit("visible.audit.summary", principal, status="ok", rows=total)
    return audit._clip_response({
        "status": "ok", "operation": "visible.audit.summary",
        "mode": mode, "cutoff_utc": cutoff, "window_days": days,
        "from_utc": from_utc,
        "covered_from": tot[4], "covered_to": tot[5],
        "runs": total,
        "completed": int(tot[1] or 0), "failed": int(tot[2] or 0),
        "interrupted": int(tot[3] or 0),
        "rounds": int(rounds_n or 0),
        "tool_calls": int(ev[0] or 0),
        "runs_with_tool_calls": int(ev[1] or 0),
        "ptc_calls": int(ev[2] or 0),
        "shell_calls": int(ev[3] or 0),
        "cost_usd": round(float(cost[0] or 0.0), 6),
        "input_tokens": int(cost[1] or 0),
        "output_tokens": int(cost[2] or 0),
        "coverage": {
            "unknown_mode_excluded": True,
            "note": "aggregates cover owner runs in the window whose chat_sessions.kind "
                    "matches mode; runs without a session row are excluded and counted "
                    "separately in visible.audit.runs.coverage.runs_without_mode",
        },
    })


# ── operation contracts ──────────────────────────────────────────────────
_OP_PARAMS: dict[str, dict[str, Any]] = {
    "visible.audit.runs": {
        "mode": {"type": "string", "enum": list(_MODES)},
        "from_utc": {"type": "string"},
        "to_utc": {"type": "string"},
        "trigger": {"type": "string", "enum": list(_TRIGGERS)},
        "run_id": {"type": "string"},
        "cursor": {"type": "integer", "minimum": 0},
        "limit": {"type": "integer", "minimum": 1, "maximum": MAX_ROWS},
    },
    "visible.audit.rounds": {
        "run_id": {"type": "string"},
        "cursor": {"type": "integer", "minimum": 0},
        "limit": {"type": "integer", "minimum": 1, "maximum": MAX_ROWS},
    },
    "visible.audit.calls": {
        "run_id": {"type": "string"},
        "round_id": {"type": "integer", "minimum": 1},
        "parent_call_id": {"type": "string"},
        "cursor": {"type": "integer", "minimum": 0},
        "limit": {"type": "integer", "minimum": 1, "maximum": MAX_ROWS},
    },
    "visible.audit.script": {
        "run_id": {"type": "string"},
        "call_id": {"type": "string"},
    },
    "visible.audit.summary": {
        "mode": {"type": "string", "enum": list(_MODES)},
        "cutoff_utc": {"type": "string"},
        "window_days": {"type": "integer", "minimum": 1, "maximum": 90},
    },
}


def _op(operation_id: str, summary: str, *, boundary: str, evidence: str,
        load: Any) -> Any:
    return audit._op(
        operation_id, summary, boundary=boundary,
        service=f"nexus_ops_visible_audit.{load.__name__}",
        evidence=evidence, params=_OP_PARAMS[operation_id],
        limits=dict(audit._LIMITS), load=load)


OPERATIONS: dict[str, Any] = {
    "visible.audit.runs": _op(
        "visible.audit.runs", "Owner-scoped visible runs by mode and time window",
        boundary="owner-scoped visible_runs only; opaque session ref; no prompts or bodies",
        evidence="visible_runs + chat_sessions.kind + visible_prompt_rounds + costs + "
                 "events(tool.completed) counts; audited",
        load=_runs),
    "visible.audit.rounds": _op(
        "visible.audit.rounds", "Recorded prompt rounds for one run + run-level cost",
        boundary="one owner-scoped run; prompt metadata only, never prompt text",
        evidence="visible_prompt_rounds rows + costs run aggregate (attribution=run); audited",
        load=_rounds),
    "visible.audit.calls": _op(
        "visible.audit.calls", "Recorded tool calls for one visible run",
        boundary="events journal tool.completed for one owner-scoped run; metadata only",
        evidence="events tool.completed + tool.execution_timing by tool_use_id; audited",
        load=_calls),
    "visible.audit.script": _op(
        "visible.audit.script", "Masked command/script excerpt for one call (max 2 KiB)",
        boundary="one call; masked excerpt only; child operations reported as not recorded",
        evidence="events tool.completed command field, redacted and truncated; audited",
        load=_script),
    "visible.audit.summary": _op(
        "visible.audit.summary", "7/30/90-day aggregates over one mode's visible runs",
        boundary="owner-scoped aggregates only; no rows, no prompts, no bodies",
        evidence="visible_runs + visible_prompt_rounds + costs + events aggregates; audited",
        load=_summary),
}
