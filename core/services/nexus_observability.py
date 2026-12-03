"""Read-only Nexus observability projection across existing durable stores.

Implements the Nexus addendum (3/12-2026, "Observability") without parallel data sources,
new tables, schedulers or writes. Keeps all seven delivery stages explicitly distinct:

    produced   -> event emitted or suppressed (outbox or eventbus)          [measured]
    queued     -> durable row in nexus_event_outbox                         [measured]
    delivered  -> HTTP attempt reached callback endpoint (status received)  [measured]
    accepted   -> callback returned HTTP 2xx to signed webhook              [measured]
    woken      -> target conversation resumed                               [unproven unless inferred from correlated reply]
    processed  -> event processed by receiver / completed into Nexus inbox  [unproven unless inferred from correlated message]
    answered   -> correlated answer registered in nexus_inbox               [measured]

HARD INVARIANTS:
1. HTTP 200 (or any 2xx) NEVER sets ``woken``, ``processed`` or ``answered`` to True.
2. Missing or unreadable sources produce ``"unknown"`` rather than guessing False or 0.
3. Strictly read-only: never writes files, never chmods, never creates locks or tables.
4. Never exposes secrets, tokens, callback paths or local body file paths.
"""
from __future__ import annotations

import json
import re
import sqlite3
import statistics
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from core.runtime import db_core, state_store
from core.services import nexus_collaboration as nx
from core.services import nexus_inbox
from core.services.nexus_events import control, emit, outbox, subscriptions

STAGE_ORDER: tuple[str, ...] = ("produced", "queued", "delivered", "accepted", "woken", "processed", "answered")
UNKNOWN = "unknown"

_EVENTBUS_FETCH_LIMIT = 500
_INBOX_FETCH_LIMIT = 500

_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"whsec_[A-Za-z0-9+/=_-]+"),
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._~+/=-]+"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{8,}\b"),
    re.compile(r"(?i)\b(?:token|secret|password|apikey|api_key)\s*[:=]\s*\S+"),
)
_URL_WITH_PATH_RE = re.compile(r"(https?://[^/\s]+)([^\s\"']*)", re.IGNORECASE)


@dataclass(frozen=True)
class SourceResult:
    """Outcome of reading one existing authoritative store without side effects."""

    status: str  # "ok" | "missing" | "unreadable" | "absent"
    data: Any
    detail: str = ""

    @property
    def ok(self) -> bool:
        return self.status == "ok"


# --------------------------------------------------------------------------- helpers & sanitisation


def _iso_utc(ts: float | None = None) -> str:
    moment = datetime.now(UTC) if ts is None else datetime.fromtimestamp(ts, tz=UTC)
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_iso_ts(value: Any) -> float | None:
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text[:-1] + "+00:00" if text.endswith("Z") else text).astimezone(UTC).timestamp()
    except ValueError:  # malformed timestamp from a store row is treated as absent, never guessed
        return None


def _callback_host(url: Any) -> str:
    """Hostname only; never exposes callback path, query or credentials."""
    try:
        return urlsplit(str(url or "")).hostname or ""
    except ValueError:  # invalid URL syntax yields empty host rather than breaking projection
        return ""


def _sanitize_text(value: Any, *, limit: int = 240) -> str:
    """Strip secrets, bearer tokens and URL paths from any diagnostic string."""
    text = str(value or "").strip()
    if not text:
        return ""
    for pat in _SECRET_PATTERNS:
        text = pat.sub("[redacted]", text)
    text = _URL_WITH_PATH_RE.sub(
        lambda m: f"{m.group(1)}/[redacted_path]" if m.group(2) and m.group(2) != "/" else m.group(1), text
    )
    return text[:limit]


def _safe_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):  # non-numeric field in a store row cannot produce a timestamp
        return None


def _lag(later: float | None, earlier: float | None) -> float | None:
    return None if (later is None or earlier is None) else round(later - earlier, 3)


def _latency_stats(values: list[float]) -> dict[str, Any]:
    if not values:
        return {"count": 0, "min": None, "median": None, "p95": None, "max": None}
    ordered = sorted(values)
    p95_idx = min(len(ordered) - 1, max(0, int((len(ordered) - 1) * 0.95)))
    return {"count": len(ordered), "min": round(ordered[0], 3), "median": round(float(statistics.median(ordered)), 3),
            "p95": round(ordered[p95_idx], 3), "max": round(ordered[-1], 3)}


def _stage(reached: Any, basis: str, at: float | None, source: str, meaning: str, **extra: Any) -> dict[str, Any]:
    return {"reached": reached, "basis": basis, "at": at, "source": source, **extra, "meaning": meaning}


# --------------------------------------------------------------------------- strictly read-only loaders


def _read_json_file(path: Path, *, expected_type: type, absent_default: Any = None) -> SourceResult:
    """Read one JSON file strictly read-only. Never creates dirs, locks or chmods."""
    try:
        exists = path.exists()
    except OSError as exc:  # stat failure surfaces explicitly as unreadable -> unknown
        return SourceResult("unreadable", None, f"os_error:{type(exc).__name__}")
    if not exists:
        return SourceResult("absent", absent_default, "file_absent") if absent_default is not None else SourceResult("missing", None, "file_missing")
    try:
        raw_text = path.read_text(encoding="utf-8")
    except OSError as exc:  # unreadable file surfaces explicitly as unreadable -> unknown
        return SourceResult("unreadable", None, f"os_error:{type(exc).__name__}")
    try:
        data = json.loads(raw_text)
    except ValueError:  # corrupt JSON surfaces explicitly as unreadable -> unknown
        return SourceResult("unreadable", None, "invalid_json")
    if not isinstance(data, expected_type):
        return SourceResult("unreadable", None, f"unexpected_type:{type(data).__name__}")
    return SourceResult("ok", data, "")


def _read_revocations() -> SourceResult:
    try:
        path = nx._revocation_sti()
    except Exception as exc:  # unresolved revocation path must fail closed as unreadable -> unknown
        return SourceResult("unreadable", None, f"path_error:{type(exc).__name__}")
    if not path.exists():
        return SourceResult("absent", {"revoked": frozenset(), "at": None, "reason": ""}, "no_revocations_file")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:  # unreadable revocation list must fail closed -> unknown
        return SourceResult("unreadable", None, f"revocations_error:{type(exc).__name__}")
    items = raw.get("revoked") if isinstance(raw, dict) else raw
    if not isinstance(items, list):
        return SourceResult("unreadable", None, "invalid_revocations_shape")
    return SourceResult("ok", {
        "revoked": frozenset(str(x).strip() for x in items if str(x).strip()),
        "at": (str(raw.get("at") or "") or None) if isinstance(raw, dict) else None,
        "reason": _sanitize_text(raw.get("reason", "")) if isinstance(raw, dict) else "",
    }, "")


def _read_lifecycle() -> SourceResult:
    res = _read_json_file(state_store._path(subscriptions.LIFECYCLE_STORE), expected_type=dict)
    if not res.ok:
        return res
    entries = res.data.get("entries")
    if not isinstance(entries, list):
        return SourceResult("unreadable", None, "invalid_lifecycle_entries")
    return SourceResult("ok", [e for e in entries if isinstance(e, dict)], "")


def _open_ro_sqlite(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=2.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only = ON")
    return conn


def _read_eventbus(db_path: Path, *, limit: int = _EVENTBUS_FETCH_LIMIT) -> SourceResult:
    if not db_path.exists():
        return SourceResult("missing", None, "db_not_found")
    try:
        conn = _open_ro_sqlite(db_path)
    except sqlite3.Error as exc:  # DB open error surfaces explicitly as unreadable -> unknown
        return SourceResult("unreadable", None, f"sqlite_open:{type(exc).__name__}")
    try:
        try:
            col_rows = conn.execute("PRAGMA table_info(events)").fetchall()
        except sqlite3.Error as exc:  # schema inspection error surfaces explicitly as unreadable -> unknown
            return SourceResult("unreadable", None, f"sqlite_query:{type(exc).__name__}")
        cols = {row["name"] for row in col_rows}
        if not cols:
            return SourceResult("missing", None, "events_table_missing")
        actor_expr = "actor_json" if "actor_json" in cols else "NULL AS actor_json"
        try:
            rows = conn.execute(
                f"SELECT id, kind, payload_json, created_at, {actor_expr} FROM events "
                "WHERE kind LIKE 'nexus.%' OR kind = 'tool.mcp_denied' ORDER BY id DESC LIMIT ?",
                (max(int(limit), 1),),
            ).fetchall()
        except sqlite3.Error as exc:  # query error surfaces explicitly as unreadable -> unknown
            return SourceResult("unreadable", None, f"sqlite_query:{type(exc).__name__}")
    finally:
        conn.close()

    parsed: list[dict[str, Any]] = []
    for row in rows:
        try:
            payload_obj = json.loads(row["payload_json"]) if row["payload_json"] else {}
        except ValueError:  # corrupt payload_json on one event row degrades to empty dict instead of hiding other rows
            payload_obj = {}
        try:
            actor_obj = json.loads(row["actor_json"]) if row["actor_json"] else None
        except ValueError:  # corrupt actor_json on one event row degrades to None instead of hiding the event
            actor_obj = None
        parsed.append({"id": int(row["id"]), "kind": str(row["kind"] or ""),
                       "payload": payload_obj if isinstance(payload_obj, dict) else {},
                       "actor": actor_obj if isinstance(actor_obj, dict) else None,
                       "created_at": str(row["created_at"] or ""), "created_ts": _parse_iso_ts(row["created_at"])})
    return SourceResult("ok", parsed, "")


def _read_inbox_items(db_path: Path, *, limit: int = _INBOX_FETCH_LIMIT) -> SourceResult:
    if not db_path.exists():
        return SourceResult("missing", None, "db_not_found")
    try:
        conn = _open_ro_sqlite(db_path)
    except sqlite3.Error as exc:  # DB open error surfaces explicitly as unreadable -> unknown
        return SourceResult("unreadable", None, f"sqlite_open:{type(exc).__name__}")
    try:
        try:
            col_rows = conn.execute("PRAGMA table_info(inbox_items)").fetchall()
        except sqlite3.Error as exc:  # schema inspection error surfaces explicitly as unreadable -> unknown
            return SourceResult("unreadable", None, f"sqlite_query:{type(exc).__name__}")
        cols = {row["name"] for row in col_rows}
        if not cols:
            return SourceResult("missing", None, "inbox_items_table_missing")
        try:
            rows = conn.execute(
                "SELECT kilde_id, status, verificeret_ejer, kraever_handling, created_at, afgjort_at "
                "FROM inbox_items WHERE kildetype = ? ORDER BY id DESC LIMIT ?",
                (nexus_inbox.KILDETYPE, max(int(limit), 1)),
            ).fetchall()
        except sqlite3.Error as exc:  # query error surfaces explicitly as unreadable -> unknown
            return SourceResult("unreadable", None, f"sqlite_query:{type(exc).__name__}")
    finally:
        conn.close()

    by_id: dict[str, dict[str, Any]] = {}
    for row in rows:
        kid = str(row["kilde_id"] or "")
        if kid and kid not in by_id:
            by_id[kid] = {"kilde_id": kid, "status": str(row["status"] or ""),
                          "verificeret_ejer": str(row["verificeret_ejer"] or ""),
                          "kraever_handling": bool(row["kraever_handling"]),
                          "created_at": str(row["created_at"] or ""),
                          "afgjort_at": str(row["afgjort_at"] or "") or None}
    return SourceResult("ok", by_id, "")


def _read_reviews(db_path: Path, *, limit: int = 500) -> SourceResult:
    """Rows of ``nexus_review_store`` (table nexus_reviews), strictly read-only.

    The store's own ``list_reviews`` runs CREATE TABLE IF NOT EXISTS (a write), so the
    table is read here through a ``mode=ro`` connection instead. Rationale text is NOT read.
    """
    if not db_path.exists():
        return SourceResult("missing", None, "db_not_found")
    try:
        conn = _open_ro_sqlite(db_path)
    except sqlite3.Error as exc:  # DB open error surfaces explicitly as unreadable -> unknown
        return SourceResult("unreadable", None, f"sqlite_open:{type(exc).__name__}")
    try:
        try:
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(nexus_reviews)").fetchall()}
        except sqlite3.Error as exc:  # schema inspection error surfaces explicitly as unreadable -> unknown
            return SourceResult("unreadable", None, f"sqlite_query:{type(exc).__name__}")
        if not cols:
            return SourceResult("missing", None, "nexus_reviews_table_missing")
        try:
            rows = conn.execute(
                "SELECT review_id, principal_id, requested_by, target_kind, target_ref, base_commit, status, "
                "decision, created_at, decided_at FROM nexus_reviews ORDER BY created_at DESC, review_id LIMIT ?",
                (max(int(limit), 1),),
            ).fetchall()
        except sqlite3.Error as exc:  # query error surfaces explicitly as unreadable -> unknown
            return SourceResult("unreadable", None, f"sqlite_query:{type(exc).__name__}")
    finally:
        conn.close()
    return SourceResult("ok", [{k: str(row[k] or "") for k in row.keys()} for row in rows], "")


def _load_all_sources(*, db_path: Path | None = None) -> dict[str, SourceResult]:
    resolved_db = db_path if db_path is not None else db_core.DB_PATH
    return {
        "principal_registry": SourceResult("ok", nx.EXTERNAL_PRINCIPALS, ""),
        "revocations": _read_revocations(),
        "subscriptions": _read_json_file(state_store._path(subscriptions.STORE), expected_type=dict),
        "lifecycle": _read_lifecycle(),
        "outbox": _read_json_file(state_store._path(outbox.STORE), expected_type=dict),
        "control": _read_json_file(state_store._path(control.STORE), expected_type=dict,
                                   absent_default={"paused": False, "since": None, "reason": "", "history": []}),
        "nexus_inbox": _read_json_file(state_store._path(nexus_inbox.STORE), expected_type=dict),
        "proposals": _read_json_file(nx._lager(), expected_type=dict),
        "eventbus": _read_eventbus(resolved_db),
        "inbox_items": _read_inbox_items(resolved_db),
        "reviews": _read_reviews(resolved_db),
    }


# --------------------------------------------------------------------------- row helpers


def _row_correlation_id(row: dict[str, Any]) -> str:
    try:
        body = json.loads(str(row.get("body") or ""))
    except ValueError:  # a row whose body is not valid JSON has no correlation_id we can claim
        return ""
    data = body.get("data") if isinstance(body, dict) else None
    return str(data.get("correlation_id") or "").strip() if isinstance(data, dict) else ""


def _row_log(row: dict[str, Any]) -> list[dict[str, Any]]:
    raw = row.get("log")
    return [e for e in raw if isinstance(e, dict)] if isinstance(raw, list) else []


def _row_http_statuses(row: dict[str, Any]) -> list[tuple[float | None, int]]:
    entries = [(_safe_float(e.get("at")), e["http_status"]) for e in _row_log(row)
               if isinstance(e.get("http_status"), int) and not isinstance(e.get("http_status"), bool)]
    if not entries and isinstance(row.get("last_status"), int) and not isinstance(row.get("last_status"), bool):
        entries.append((_safe_float(row.get("finished_at")), row["last_status"]))
    return entries


def _row_has_2xx(row: dict[str, Any]) -> tuple[bool, float | None, int | None]:
    two_xx = [(at, st) for at, st in _row_http_statuses(row) if 200 <= st < 300]
    if two_xx:
        return True, min((at for at, _ in two_xx if at is not None), default=_safe_float(row.get("finished_at"))), two_xx[0][1]
    if row.get("state") == "delivered":
        last_st = row.get("last_status")
        return True, _safe_float(row.get("finished_at")), (last_st if isinstance(last_st, int) and not isinstance(last_st, bool) else None)
    return False, None, None


def _sanitize_outbox_row(row: dict[str, Any]) -> dict[str, Any]:
    """Projection of one outbox row. Never includes body text, signing keys or callback URLs."""
    return {
        "event_id": str(row.get("event_id") or ""), "event_name": str(row.get("event_name") or ""),
        "subscription_id": str(row.get("subscription_id") or ""), "principal_id": str(row.get("principal_id") or ""),
        "state": str(row.get("state") or ""), "attempts": int(row.get("attempts") or 0),
        "redeliveries": int(row.get("redeliveries") or 0), "created_at": _safe_float(row.get("created_at")),
        "finished_at": _safe_float(row.get("finished_at")),
        "last_status": row.get("last_status") if isinstance(row.get("last_status"), int) else None,
        "last_error": _sanitize_text(row.get("last_error", "")),
        "log": [
            {"at": _safe_float(e.get("at")), "state": str(e.get("state") or ""), "attempt": int(e.get("attempt") or 0),
             "http_status": e.get("http_status") if isinstance(e.get("http_status"), int) else None,
             "error": _sanitize_text(e.get("error", "")), "redelivery": int(e.get("redelivery") or 0),
             **({"note": _sanitize_text(e.get("note", ""))} if e.get("note") else {})}
            for e in _row_log(row)
        ],
    }


def _sanitize_inbox_msg(msg: dict[str, Any], inbox_items: SourceResult) -> dict[str, Any]:
    mid = str(msg.get("message_id") or "")
    item = inbox_items.data.get(mid) if inbox_items.ok else None
    jarvis_status = (item["status"] if item else "not_registered") if inbox_items.ok else UNKNOWN
    return {
        "message_id": mid, "thread_id": str(msg.get("thread_id") or ""),
        "sender_principal": str(msg.get("sender_principal") or ""), "message_type": str(msg.get("message_type") or ""),
        "priority": str(msg.get("priority") or ""), "processing_status": str(msg.get("processing_status") or ""),
        "correlation_id": str(msg.get("correlation_id") or ""), "reply_to": str(msg.get("reply_to") or ""),
        "created_at": _safe_float(msg.get("created_at")), "body_bytes": int(msg.get("body_bytes") or 0),
        "response_refs_count": len(msg.get("response_refs") or []),
        "jarvis_inbox_status": jarvis_status, "jarvis_resolved_at": item["afgjort_at"] if item else None,
    }


# --------------------------------------------------------------------------- 7-stage correlation trace


def _build_correlation_trace(correlation_id: str, sources: dict[str, SourceResult], *, now: float) -> dict[str, Any]:
    cid = str(correlation_id or "").strip()
    outbox_src, inbox_src = sources["outbox"], sources["nexus_inbox"]
    bus_src, items_src, ctrl_src = sources["eventbus"], sources["inbox_items"], sources["control"]

    rows = [r for r in outbox_src.data.values() if isinstance(r, dict) and _row_correlation_id(r) == cid] if (outbox_src.ok and cid) else []
    bus_emitted = [e for e in bus_src.data if e["kind"] == "nexus.event_emitted" and str(e["payload"].get("correlation_id") or "").strip() == cid] if (bus_src.ok and cid) else []
    bus_suppressed = [e for e in bus_src.data if e["kind"] == "nexus.event_suppressed" and str(e["payload"].get("correlation_id") or "").strip() == cid] if (bus_src.ok and cid) else []
    messages = sorted(
        (m for m in inbox_src.data.values() if isinstance(m, dict) and str(m.get("correlation_id") or "").strip() == cid),
        key=lambda m: _safe_float(m.get("created_at")) or 0.0,
    ) if (inbox_src.ok and cid) else []

    # 1. produced
    prod_times = [t for t in (_safe_float(r.get("created_at")) for r in rows) if t is not None] + [
        t for t in (e["created_ts"] for e in bus_emitted + bus_suppressed) if t is not None
    ]
    produced_at = min(prod_times, default=None)
    if rows or bus_emitted or bus_suppressed:
        src_lbl = "outbox+eventbus" if (rows and (bus_emitted or bus_suppressed)) else ("outbox" if rows else "eventbus")
        produced = _stage(
            True, "measured", produced_at, src_lbl,
            "An event with this correlation_id was produced on the Jarvis side.",
            suppressed=bool(bus_suppressed) and not rows,
            no_subscription=any(int(e["payload"].get("queued", 0)) == 0 for e in bus_emitted) and not rows,
        )
    elif not outbox_src.ok:
        src_lbl = f"outbox:{outbox_src.status}" + (f",eventbus:{bus_src.status}" if not bus_src.ok else "")
        produced = _stage(UNKNOWN, "unproven", None, src_lbl, "Outbox source is unavailable; production cannot be ruled out.")
    else:
        produced = _stage(False, "measured", None, "outbox+eventbus" if bus_src.ok else "outbox",
                          "No produced event with this correlation_id was found in available stores.")

    # 2. queued
    paused_val: Any = bool(ctrl_src.data.get("paused")) if ctrl_src.status in ("ok", "absent") else UNKNOWN
    if not outbox_src.ok:
        queued = _stage(UNKNOWN, "unproven", None, f"outbox:{outbox_src.status}",
                        "Outbox source is unavailable; queue state is unknown.", states=UNKNOWN, delivery_paused=paused_val)
    elif rows:
        q_at = min((t for t in (_safe_float(r.get("created_at")) for r in rows) if t is not None), default=None)
        queued = _stage(True, "measured", q_at, "outbox", "Event is (or was) durably queued in the Nexus outbox.",
                        states=sorted({str(r.get("state") or "?") for r in rows}), row_count=len(rows), delivery_paused=paused_val)
    else:
        queued = _stage(False, "measured", None, "outbox", "No durable outbox row exists for this correlation_id.",
                        states=[], row_count=0, delivery_paused=paused_val)

    # 3. delivered (HTTP attempt reached callback endpoint and received an HTTP status)
    http_events = [item for r in rows for item in _row_http_statuses(r)]
    attempts_sum = sum(int(r.get("attempts") or 0) for r in rows)
    if not outbox_src.ok:
        delivered = _stage(UNKNOWN, "unproven", None, f"outbox:{outbox_src.status}",
                           "Outbox source is unavailable; HTTP delivery cannot be determined.", http_statuses=UNKNOWN)
    elif http_events or any(r.get("state") == "delivered" for r in rows):
        del_at = min((at for at, _ in http_events if at is not None), default=None) or min(
            (t for t in (_safe_float(r.get("finished_at")) for r in rows if r.get("state") == "delivered") if t is not None), default=None
        )
        delivered = _stage(True, "measured", del_at, "outbox",
                           "Signed webhook request reached the callback endpoint and received an HTTP status (does not imply 2xx acceptance or wake).",
                           http_statuses=[st for _, st in http_events], attempts_total=attempts_sum)
    else:
        delivered = _stage(False, "measured", None, "outbox", "No HTTP response has been received from the callback endpoint.",
                           http_statuses=[], attempts_total=attempts_sum,
                           last_errors=[_sanitize_text(r.get("last_error", "")) for r in rows if r.get("last_error")])

    # 4. accepted (callback returned HTTP 2xx)
    hits_2xx = [_row_has_2xx(r) for r in rows]
    accepted_at = min((at for ok, at, _ in hits_2xx if ok and at is not None), default=None)
    accepted_codes = [st for ok, _, st in hits_2xx if ok and st is not None]
    if not outbox_src.ok:
        accepted = _stage(UNKNOWN, "unproven", None, f"outbox:{outbox_src.status}",
                          "Outbox source is unavailable; HTTP 2xx acceptance cannot be determined.", http_status=None)
    elif any(ok for ok, _, _ in hits_2xx):
        accepted = _stage(True, "measured", accepted_at, "outbox",
                          "Callback endpoint answered HTTP 2xx to the signed webhook. Transport acceptance ONLY — NOT proof of wake.",
                          http_status=accepted_codes[0] if accepted_codes else None)
    else:
        accepted = _stage(False, "measured", None, "outbox",
                          "The callback endpoint has not accepted the webhook with HTTP 2xx.", http_status=None)

    # `processing_status == "pending"` betyder at REGISTRERINGEN er færdig og beskeden
    # ligger i indbakken — ikke at den er BEHANDLET. Der findes ingen terminal
    # behandlings-tilstand i indbakken; behandling måles udelukkende i
    # `model_activation_status` (not_activated | unproven | observed_reply).
    # Navnet `stored_msgs` afløser `finished_msgs` (3/12-2026), fordi det gamle navn
    # fik en lagret besked til at se behandlet ud — netop den forveksling
    # external:chatgpt pegede på: levering, opmærksomhed og faglig behandling skal
    # kunne skelnes, og et variabelnavn må ikke slå to af dem sammen.
    stored_msgs = [m for m in messages if m.get("processing_status") == "pending"]
    unfinished_msgs = [m for m in messages if m.get("processing_status") in nexus_inbox.UNFINISHED]
    answer_msgs = [m for m in stored_msgs if m.get("message_type") == "answer"]
    non_answer_msgs = [m for m in stored_msgs if m.get("message_type") != "answer"]

    # 5. woken — NEVER inferred from HTTP 200
    if not inbox_src.ok:
        woken = _stage(UNKNOWN, "unproven", None, f"nexus_inbox:{inbox_src.status}",
                       "Nexus inbox source is unavailable and wakes are never observable from HTTP 200.",
                       inferred_from_http_200=False)
    elif messages:
        first_msg_at = min((t for t in (_safe_float(m.get("created_at")) for m in messages) if t is not None), default=None)
        woken = _stage(True, "inferred", first_msg_at, "nexus_inbox",
                       "Inferred because a correlated message arrived in Nexus; never inferred from HTTP 200. Direct wake time is unobservable.",
                       inferred_from_http_200=False,
                       inferred_from="correlated_reply" if answer_msgs else "correlated_message",
                       evidence_message_ids=[str(m.get("message_id") or "") for m in messages])
    else:
        woken = _stage(UNKNOWN, "unproven", None, "nexus_inbox",
                       "Not observable from our side; HTTP 200 is NOT proof of wake. Remains unknown until a correlated reply arrives in Nexus.",
                       inferred_from_http_200=False)

    # 6. processed
    if not inbox_src.ok:
        processed = _stage(UNKNOWN, "unproven", None, f"nexus_inbox:{inbox_src.status}",
                           "Nexus inbox source is unavailable; processing cannot be determined.",
                           client_processing=UNKNOWN, jarvis_inbox_status=UNKNOWN)
    elif stored_msgs:
        first_fin = min((t for t in (_safe_float(m.get("created_at")) for m in stored_msgs) if t is not None), default=None)
        san_fin = [_sanitize_inbox_msg(m, items_src) for m in stored_msgs]
        j_statuses = sorted({s["jarvis_inbox_status"] for s in san_fin})
        processed = _stage(True, "inferred", first_fin, "nexus_inbox+inbox_items" if items_src.ok else "nexus_inbox",
                           "Peer processing is inferred from a completed correlated message registered in Nexus inbox; direct peer processing is unobservable.",
                           client_processing="inferred_from_correlated_message", nexus_inbox_registered=True,
                           jarvis_inbox_status=j_statuses[0] if len(j_statuses) == 1 else j_statuses,
                           message_ids=[s["message_id"] for s in san_fin])
    elif unfinished_msgs:
        first_unf = min((t for t in (_safe_float(m.get("created_at")) for m in unfinished_msgs) if t is not None), default=None)
        processed = _stage(False, "measured", first_unf, "nexus_inbox",
                           "A correlated message was initiated by the peer, but local Nexus inbox registration is unfinished (registering/delivery_failed).",
                           client_processing="inferred_from_correlated_message", nexus_inbox_registered=False,
                           unfinished_states=sorted({str(m.get("processing_status") or "") for m in unfinished_msgs}),
                           message_ids=[str(m.get("message_id") or "") for m in unfinished_msgs])
    else:
        processed = _stage(UNKNOWN, "unproven", None, "nexus_inbox",
                           "Peer processing is not observable from our side and no correlated message has arrived in Nexus.",
                           client_processing=UNKNOWN, jarvis_inbox_status=UNKNOWN)

    # 7. answered
    answered_at = min((t for t in (_safe_float(m.get("created_at")) for m in answer_msgs) if t is not None), default=None)
    if not inbox_src.ok:
        answered = _stage(UNKNOWN, "unproven", None, f"nexus_inbox:{inbox_src.status}",
                          "Nexus inbox source is unavailable; whether a correlated answer arrived is unknown.",
                          message_ids=UNKNOWN, senders=UNKNOWN)
    elif answer_msgs:
        answered = _stage(True, "measured", answered_at, "nexus_inbox",
                          "A correlated answer message from the peer is durably registered in Nexus inbox.",
                          message_ids=[str(m.get("message_id") or "") for m in answer_msgs],
                          senders=sorted({str(m.get("sender_principal") or "") for m in answer_msgs}),
                          duplicate_answers=len(answer_msgs) > 1)
    else:
        answered = _stage(False, "measured", None, "nexus_inbox",
                          "No completed correlated answer message has arrived in Nexus inbox.",
                          message_ids=[], senders=[],
                          non_answer_message_ids=[str(m.get("message_id") or "") for m in non_answer_msgs],
                          unfinished_message_ids=[str(m.get("message_id") or "") for m in unfinished_msgs])

    return {
        "correlation_id": cid, "evaluated_at": _iso_utc(now), "stage_order": list(STAGE_ORDER),
        "stages": {"produced": produced, "queued": queued, "delivered": delivered, "accepted": accepted,
                   "woken": woken, "processed": processed, "answered": answered},
        "latency_s": {
            "produced_to_delivered": _lag(delivered["at"], produced_at),
            "produced_to_accepted": _lag(accepted_at, produced_at),
            "accepted_to_answered": _lag(answered_at, accepted_at),
            "produced_to_answered": _lag(answered_at, produced_at),
            "wake_latency_direct": None,
            "wake_latency_basis": "unobservable_directly; accepted_to_answered is the upper bound when answered",
        },
        "deliveries": [_sanitize_outbox_row(r) for r in rows],
        "correlated_messages": [_sanitize_inbox_msg(m, items_src) for m in messages],
    }


def trace_correlation(correlation_id: str, *, now: float | None = None, db_path: Path | None = None) -> dict[str, Any]:
    """Trace one correlation_id across all 7 explicit stages, strictly read-only."""
    ts = time.time() if now is None else float(now)
    sources = _load_all_sources(db_path=db_path)
    out = _build_correlation_trace(correlation_id, sources, now=ts)
    out["sources"] = {n: {"status": s.status, **({"detail": s.detail} if s.detail else {})} for n, s in sources.items()}
    return out


# --------------------------------------------------------------------------- domain builders


def _effective_mandate_state(principal_id: str, sources: dict[str, SourceResult]) -> tuple[str, bool]:
    reg, rev_src = sources["principal_registry"].data, sources["revocations"]
    registered = principal_id in reg
    if rev_src.status == "unreadable":
        return UNKNOWN, registered
    if principal_id in rev_src.data["revoked"]:
        return "revoked", registered
    if not registered:
        return "unregistered", False
    return (str(reg[principal_id].get("state") or "").strip().lower() or "inactive"), True


def _build_subscriptions_view(sources: dict[str, SourceResult], *, now: float, principal_filter: str, limit: int) -> dict[str, Any]:
    sub_src, life_src, moment = sources["subscriptions"], sources["lifecycle"], _iso_utc(now)
    if life_src.ok:
        entries = [e for e in life_src.data if not principal_filter or str(e.get("principal_id") or "") == principal_filter]
        j_counts: Any = {k: sum(1 for e in entries if e.get("kind") == k) for k in ("created", "refreshed", "unsubscribed", "removed", "expired")}
        recent_life: Any = [
            {"at": str(e.get("at") or ""), "subscription_id": str(e.get("subscription_id") or ""), "kind": str(e.get("kind") or ""),
             "principal_id": str(e.get("principal_id") or ""), "refresh_before": e.get("refresh_before"),
             "detail": _sanitize_text(e.get("detail", ""))}
            for e in entries[-limit:]
        ]
    else:
        j_counts, recent_life = UNKNOWN, UNKNOWN

    if not sub_src.ok:
        return {"source_status": sub_src.status, "lifecycle_source_status": life_src.status,
                "counts": UNKNOWN, "journal_counts": j_counts, "items": UNKNOWN, "lifecycle": recent_life}

    counts = {"active": 0, "expired": 0, "revoked": 0, "unknown": 0}
    items: list[dict[str, Any]] = []
    for sub in sub_src.data.values():
        if not isinstance(sub, dict):
            continue
        pid = str(sub.get("principal_id") or "")
        if principal_filter and pid != principal_filter:
            continue
        m_state, _ = _effective_mandate_state(pid, sources)
        if m_state == UNKNOWN:
            state = UNKNOWN
        elif m_state != "active" or str(sub.get("status") or "") != "active":
            state = "revoked"
        elif str(sub.get("refresh_before") or "") <= moment:
            state = "expired"
        else:
            state = "active"
        counts[state] += 1
        items.append({"id": str(sub.get("id") or ""), "principal_id": pid, "event": str(sub.get("name") or ""),
                      "filter": sub.get("arguments") if isinstance(sub.get("arguments"), dict) else {},
                      "callback_host": _callback_host(sub.get("url")), "state": state,
                      "created_at": sub.get("created_at"), "verified_at": sub.get("verified_at"),
                      "refreshed_at": sub.get("refreshed_at"), "refresh_before": sub.get("refresh_before")})
    return {"source_status": sub_src.status, "lifecycle_source_status": life_src.status,
            "counts": counts, "journal_counts": j_counts, "items": items[:limit], "lifecycle": recent_life}


def _collect_all_principals(sources: dict[str, SourceResult], principal_filter: str) -> list[str]:
    pids: set[str] = set(sources["principal_registry"].data.keys())
    if sources["revocations"].status in ("ok", "absent"):
        pids.update(sources["revocations"].data["revoked"])
    for store_key, field in (("subscriptions", "principal_id"), ("outbox", "principal_id"),
                             ("nexus_inbox", "sender_principal"), ("proposals", "principal_id")):
        if sources[store_key].ok:
            pids.update(str(v.get(field) or "") for v in sources[store_key].data.values() if isinstance(v, dict) and v.get(field))
    if principal_filter:
        pids = {principal_filter}
    return sorted(p for p in pids if p)


def _is_nexus_denial(ev: dict[str, Any], known_principals: set[str]) -> tuple[bool, str, str, str]:
    kind, p, actor = ev["kind"], ev["payload"], ev["actor"] or {}
    pid = str(actor.get("principal_id") or p.get("principal_id") or "")
    role = str(actor.get("role") or p.get("role") or "")
    if kind == "nexus.surface_denied":
        return True, pid or UNKNOWN, "/nexus", f"surface_denied:role={_sanitize_text(role, limit=40)}"
    if kind == "nexus.events_call" and p.get("decision") == "refused":
        return True, pid or UNKNOWN, str(p.get("method") or "events/*"), _sanitize_text(p.get("reason") or f"code:{p.get('code')}")
    if kind == "nexus.message_refused":
        code = str(p.get("code") or "refused")
        if code in ("not_authorized", "rate_limited", "inbox_full", "idempotency_conflict", "invalid_field"):
            return True, pid or UNKNOWN, "nexus_inbox_post", _sanitize_text(code)
    if kind == "tool.mcp_denied":
        target = str(p.get("target") or "")
        if target.startswith("nexus_") or pid.startswith("external:") or pid in known_principals or role == "external_peer":
            return True, pid or UNKNOWN, target or UNKNOWN, f"{p.get('stage') or 'capability'}:{_sanitize_text(p.get('grund') or 'denied')}"
    return False, "", "", ""


def _build_mandate_denials(sources: dict[str, SourceResult], known_principals: set[str], *, principal_filter: str, limit: int) -> dict[str, Any]:
    bus = sources["eventbus"]
    if not bus.ok:
        return {"source_status": bus.status, "count": UNKNOWN, "by_principal": UNKNOWN, "by_kind": UNKNOWN, "recent": UNKNOWN}
    denials: list[dict[str, Any]] = []
    by_principal: dict[str, int] = {}
    by_kind: dict[str, int] = {}
    for ev in bus.data:
        matched, pid, target, reason = _is_nexus_denial(ev, known_principals)
        if not matched or (principal_filter and pid != principal_filter):
            continue
        by_principal[pid] = by_principal.get(pid, 0) + 1
        by_kind[ev["kind"]] = by_kind.get(ev["kind"], 0) + 1
        denials.append({"at": ev["created_at"], "kind": ev["kind"], "principal_id": pid,
                        "target": _sanitize_text(target, limit=80), "reason": _sanitize_text(reason)})
    return {"source_status": bus.status, "count": len(denials), "by_principal": by_principal, "by_kind": by_kind, "recent": denials[:limit]}


def _build_events_and_errors(sources: dict[str, SourceResult], *, now: float, principal_filter: str, limit: int) -> tuple[dict[str, Any], dict[str, Any]]:
    outbox_src, bus_src, ctrl_src, inbox_src = sources["outbox"], sources["eventbus"], sources["control"], sources["nexus_inbox"]
    pause_info = (
        {"paused": bool(ctrl_src.data.get("paused")), "since": ctrl_src.data.get("since"),
         "reason": _sanitize_text(ctrl_src.data.get("reason", "")), "source_status": ctrl_src.status}
        if ctrl_src.status in ("ok", "absent")
        else {"paused": UNKNOWN, "since": None, "reason": "", "source_status": ctrl_src.status}
    )

    if bus_src.ok:
        emitted_ev = [e for e in bus_src.data if e["kind"] == "nexus.event_emitted"
                      and (not principal_filter or str(e["payload"].get("principal_id") or "") == principal_filter)]
        suppressed_ev = [e for e in bus_src.data if e["kind"] == "nexus.event_suppressed"
                         and (not principal_filter or str(e["payload"].get("principal_id") or "") == principal_filter)]
        sup_reason: dict[str, int] = {}
        sup_principal: dict[str, int] = {}
        for e in suppressed_ev:
            r_key = _sanitize_text(e["payload"].get("reason") or "unknown", limit=80)
            p_key = str(e["payload"].get("principal_id") or UNKNOWN)
            sup_reason[r_key] = sup_reason.get(r_key, 0) + 1
            sup_principal[p_key] = sup_principal.get(p_key, 0) + 1
        suppression_view: dict[str, Any] = {
            "source_status": "ok", "basis": "measured", "count": len(suppressed_ev),
            "by_reason": sup_reason, "by_principal": sup_principal,
            "recent": [{"at": e["created_at"], "principal_id": str(e["payload"].get("principal_id") or ""),
                        "event_name": str(e["payload"].get("event_name") or ""), "reason": _sanitize_text(e["payload"].get("reason") or "")}
                       for e in suppressed_ev[:limit]],
        }
        bus_prod: dict[str, Any] = {
            "source_status": "ok", "emitted_events": len(emitted_ev),
            "no_subscription_events": sum(1 for e in emitted_ev if int(e["payload"].get("queued", 0)) == 0),
            "suppressed_events": len(suppressed_ev),
        }
    else:
        suppression_view = {"source_status": bus_src.status, "basis": "unproven", "count": UNKNOWN,
                            "by_reason": UNKNOWN, "by_principal": UNKNOWN, "recent": UNKNOWN}
        bus_prod = {"source_status": bus_src.status, "emitted_events": UNKNOWN, "no_subscription_events": UNKNOWN, "suppressed_events": UNKNOWN}

    unfinished_inbox: Any = (
        [_sanitize_inbox_msg(m, sources["inbox_items"]) for m in inbox_src.data.values()
         if isinstance(m, dict) and m.get("processing_status") in nexus_inbox.UNFINISHED
         and (not principal_filter or str(m.get("sender_principal") or "") == principal_filter)]
        if inbox_src.ok else UNKNOWN
    )

    if not outbox_src.ok:
        return (
            {"source_status": outbox_src.status, "delivery_control": pause_info,
             "production": {"outbox_unique_events": UNKNOWN, "by_event_name": UNKNOWN, **bus_prod},
             "delivery": UNKNOWN, "retries": UNKNOWN, "suppression": suppression_view,
             "dead_letters": {"source_status": outbox_src.status, "count": UNKNOWN, "by_error": UNKNOWN, "items": UNKNOWN}},
            {"source_status": outbox_src.status, "outbox_error_attempts": UNKNOWN, "by_error": UNKNOWN,
             "by_http_status": UNKNOWN, "by_principal": UNKNOWN, "recent": UNKNOWN,
             "inbox_unfinished_count": len(unfinished_inbox) if isinstance(unfinished_inbox, list) else UNKNOWN,
             "inbox_unfinished": unfinished_inbox[:limit] if isinstance(unfinished_inbox, list) else UNKNOWN},
        )

    rows = [r for r in outbox_src.data.values() if isinstance(r, dict)
            and (not principal_filter or str(r.get("principal_id") or "") == principal_filter)]
    by_state: dict[str, int] = {"pending": 0, "delivered": 0, "dead": 0}
    by_event_name: dict[str, int] = {}
    unique_events: set[str] = set()
    attempts_total = http_2xx_rows = http_non_2xx = transport_errs = rows_retried = pending_retry = redeliveries_total = 0
    dead_items: list[dict[str, Any]] = []
    dead_by_error: dict[str, int] = {}
    err_by_code: dict[str, int] = {}
    err_by_status: dict[str, int] = {}
    err_by_principal: dict[str, int] = {}
    recent_errors: list[dict[str, Any]] = []

    for r in rows:
        st, eid, ename, pid = str(r.get("state") or "?"), str(r.get("event_id") or ""), str(r.get("event_name") or ""), str(r.get("principal_id") or "")
        by_state[st] = by_state.get(st, 0) + 1
        if eid:
            unique_events.add(eid)
        if ename:
            by_event_name[ename] = by_event_name.get(ename, 0) + 1
        att, redel = int(r.get("attempts") or 0), int(r.get("redeliveries") or 0)
        attempts_total += att
        redeliveries_total += redel
        if _row_has_2xx(r)[0]:
            http_2xx_rows += 1

        log_entries = _row_log(r)
        attempt_records = log_entries or [{"at": r.get("finished_at") or r.get("next_attempt_at"), "attempt": att,
                                           "http_status": r.get("last_status"), "error": r.get("last_error", ""), "state": st}]
        row_had_error = False
        for e in attempt_records:
            http_st = e.get("http_status") if isinstance(e.get("http_status"), int) else None
            err_txt = _sanitize_text(e.get("error", ""))
            non_2xx = http_st is not None and not (200 <= http_st < 300)
            if non_2xx:
                http_non_2xx += 1
            if err_txt.startswith(("network:", "callback_refused:")):
                transport_errs += 1
            if err_txt or non_2xx:
                row_had_error = True
                code_key = err_txt or f"http_{http_st}"
                err_by_code[code_key] = err_by_code.get(code_key, 0) + 1
                if http_st is not None:
                    err_by_status[str(http_st)] = err_by_status.get(str(http_st), 0) + 1
                err_by_principal[pid] = err_by_principal.get(pid, 0) + 1
                recent_errors.append({"at": _safe_float(e.get("at")), "event_id": eid, "subscription_id": str(r.get("subscription_id") or ""),
                                      "principal_id": pid, "attempt": int(e.get("attempt") or 0), "http_status": http_st,
                                      "error": code_key, "state": str(e.get("state") or st)})
        if att > 1 or row_had_error:
            rows_retried += 1
        if st == "pending" and (att >= 1 or row_had_error):
            pending_retry += 1
        if st == "dead":
            d_err = _sanitize_text(r.get("last_error", "")) or "unknown_error"
            dead_by_error[d_err] = dead_by_error.get(d_err, 0) + 1
            dead_items.append({"event_id": eid, "event_name": ename, "subscription_id": str(r.get("subscription_id") or ""),
                               "principal_id": pid, "attempts": att,
                               "last_status": r.get("last_status") if isinstance(r.get("last_status"), int) else None,
                               "last_error": d_err, "created_at": _safe_float(r.get("created_at")),
                               "finished_at": _safe_float(r.get("finished_at")), "log_count": len(log_entries)})

    oldest_pending = min((t for t in (_safe_float(r.get("created_at")) for r in rows if r.get("state") == "pending") if t is not None), default=None)
    leased = sum(1 for r in rows if r.get("state") == "pending" and (_safe_float(r.get("lease_until")) or 0.0) > now)
    recent_errors.sort(key=lambda item: item.get("at") or 0.0, reverse=True)
    dead_items.sort(key=lambda item: item.get("finished_at") or item.get("created_at") or 0.0, reverse=True)

    return (
        {"source_status": "ok", "delivery_control": pause_info,
         "production": {"outbox_unique_events": len(unique_events), "by_event_name": by_event_name, **bus_prod},
         "delivery": {"total_rows": len(rows), "by_state": by_state, "leased": leased, "oldest_pending_at": oldest_pending,
                      "attempts_total": attempts_total, "http_2xx_accepted_rows": http_2xx_rows,
                      "http_non_2xx_attempts": http_non_2xx, "transport_error_attempts": transport_errs},
         "retries": {"rows_retried": rows_retried, "pending_retry": pending_retry, "redeliveries_requested": redeliveries_total},
         "suppression": suppression_view,
         "dead_letters": {"source_status": "ok", "count": len(dead_items), "by_error": dead_by_error, "items": dead_items[:limit]}},
        {"source_status": "ok", "outbox_error_attempts": len(recent_errors), "by_error": err_by_code,
         "by_http_status": err_by_status, "by_principal": err_by_principal, "recent": recent_errors[:limit],
         "inbox_unfinished_count": len(unfinished_inbox) if isinstance(unfinished_inbox, list) else UNKNOWN,
         "inbox_unfinished": unfinished_inbox[:limit] if isinstance(unfinished_inbox, list) else UNKNOWN},
    )


def _build_correlations_summary(sources: dict[str, SourceResult], *, now: float, principal_filter: str, limit: int) -> dict[str, Any]:
    outbox_src, inbox_src, bus_src = sources["outbox"], sources["nexus_inbox"], sources["eventbus"]
    if not outbox_src.ok and not inbox_src.ok:
        return {"source_status": f"outbox:{outbox_src.status},nexus_inbox:{inbox_src.status}",
                "tracked_correlations": UNKNOWN, "accepted_count": UNKNOWN, "answered_count": UNKNOWN,
                "accepted_without_reply_woken_unknown": UNKNOWN, "latency_s": UNKNOWN, "recent": UNKNOWN}

    cids_ts: dict[str, float] = {}
    if outbox_src.ok:
        for r in outbox_src.data.values():
            if isinstance(r, dict) and (not principal_filter or str(r.get("principal_id") or "") == principal_filter):
                cid = _row_correlation_id(r)
                if cid:
                    cids_ts[cid] = max(cids_ts.get(cid, 0.0), _safe_float(r.get("created_at")) or 0.0)
    if inbox_src.ok:
        for m in inbox_src.data.values():
            if isinstance(m, dict) and (not principal_filter or str(m.get("sender_principal") or "") == principal_filter):
                cid = str(m.get("correlation_id") or "").strip()
                if cid:
                    cids_ts[cid] = max(cids_ts.get(cid, 0.0), _safe_float(m.get("created_at")) or 0.0)
    if bus_src.ok:
        for ev in bus_src.data:
            p = ev["payload"]
            if ev["kind"] in ("nexus.event_emitted", "nexus.event_suppressed") and (not principal_filter or str(p.get("principal_id") or "") == principal_filter):
                cid = str(p.get("correlation_id") or "").strip()
                if cid:
                    cids_ts[cid] = max(cids_ts.get(cid, 0.0), ev["created_ts"] or 0.0)

    ordered = [cid for cid, _ in sorted(cids_ts.items(), key=lambda kv: kv[1], reverse=True)]
    traces = [_build_correlation_trace(cid, sources, now=now) for cid in ordered]
    prod_to_acc = [t["latency_s"]["produced_to_accepted"] for t in traces if t["latency_s"]["produced_to_accepted"] is not None]
    acc_to_ans = [t["latency_s"]["accepted_to_answered"] for t in traces if t["latency_s"]["accepted_to_answered"] is not None]
    prod_to_ans = [t["latency_s"]["produced_to_answered"] for t in traces if t["latency_s"]["produced_to_answered"] is not None]
    accepted_cnt = sum(1 for t in traces if t["stages"]["accepted"]["reached"] is True)
    answered_cnt = sum(1 for t in traces if t["stages"]["answered"]["reached"] is True)
    acc_no_reply = sum(1 for t in traces if t["stages"]["accepted"]["reached"] is True and t["stages"]["answered"]["reached"] is not True)

    return {
        "source_status": "ok" if (outbox_src.ok and inbox_src.ok) else f"partial(outbox:{outbox_src.status},nexus_inbox:{inbox_src.status})",
        "tracked_correlations": len(ordered),
        "accepted_count": accepted_cnt if outbox_src.ok else UNKNOWN,
        "answered_count": answered_cnt if inbox_src.ok else UNKNOWN,
        "accepted_without_reply_woken_unknown": acc_no_reply if outbox_src.ok else UNKNOWN,
        "latency_s": {
            "produced_to_accepted": _latency_stats(prod_to_acc), "accepted_to_answered": _latency_stats(acc_to_ans),
            "produced_to_answered": _latency_stats(prod_to_ans), "wake_latency_direct": None,
            "wake_latency_basis": "unobservable_directly; accepted_to_answered is the upper bound when answered",
        },
        "recent": [
            {"correlation_id": t["correlation_id"], "stage_reached": {k: t["stages"][k]["reached"] for k in STAGE_ORDER},
             "stage_basis": {k: t["stages"][k]["basis"] for k in STAGE_ORDER},
             "latency_s": {k: t["latency_s"][k] for k in ("produced_to_accepted", "accepted_to_answered", "produced_to_answered")}}
            for t in traces[:limit]
        ],
    }


def _build_participants_and_activity(
    sources: dict[str, SourceResult], principal_ids: list[str], *, now: float, known_principals: set[str]
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    reg = sources["principal_registry"].data
    sub_src, life_src, outbox_src = sources["subscriptions"], sources["lifecycle"], sources["outbox"]
    inbox_src, prop_src, bus_src = sources["nexus_inbox"], sources["proposals"], sources["eventbus"]
    moment = _iso_utc(now)
    participants: dict[str, dict[str, Any]] = {}
    per_participant: dict[str, dict[str, Any]] = {}

    for pid in principal_ids:
        entry = reg.get(pid) or {}
        m_state, registered = _effective_mandate_state(pid, sources)

        if sub_src.ok:
            my_subs = [s for s in sub_src.data.values() if isinstance(s, dict) and str(s.get("principal_id") or "") == pid]
            active_subs = [s for s in my_subs if m_state == "active" and str(s.get("status") or "") == "active" and str(s.get("refresh_before") or "") > moment]
            expired_subs = [s for s in my_subs if m_state == "active" and str(s.get("status") or "") == "active" and str(s.get("refresh_before") or "") <= moment]
            channel = (UNKNOWN if m_state == UNKNOWN else "mandate_inactive" if m_state != "active"
                       else "subscribed_active" if active_subs else "subscription_expired" if expired_subs else "no_active_subscription")
            sub_quota: Any = {"stored": len(my_subs), "active": len(active_subs), "expired": len(expired_subs),
                              "limit": subscriptions.MAX_SUBSCRIPTIONS_PER_PRINCIPAL}
            sub_last = max((t for s in my_subs for t in (_parse_iso_ts(s.get("refreshed_at")), _parse_iso_ts(s.get("verified_at"))) if t is not None), default=None)
            cb_hosts: Any = sorted({_callback_host(s.get("url")) for s in my_subs if _callback_host(s.get("url"))})
        else:
            channel, sub_quota, sub_last, cb_hosts = UNKNOWN, UNKNOWN, None, UNKNOWN

        life_last = max((t for t in (_parse_iso_ts(e.get("at")) for e in life_src.data if str(e.get("principal_id") or "") == pid) if t is not None), default=None) if life_src.ok else None

        if outbox_src.ok:
            my_rows = [r for r in outbox_src.data.values() if isinstance(r, dict) and str(r.get("principal_id") or "") == pid]
            outbox_bytes = sum(len(str(r.get("body") or "").encode("utf-8")) for r in my_rows)
            std_recent = {str(r.get("event_id") or "") for r in my_rows if r.get("event_name") != "nexus.priority.ping" and now - (_safe_float(r.get("created_at")) or 0.0) <= emit.RATE_WINDOW_SECONDS}
            ping_recent = {str(r.get("event_id") or "") for r in my_rows if r.get("event_name") == "nexus.priority.ping" and now - (_safe_float(r.get("created_at")) or 0.0) <= emit.PING_WINDOW_SECONDS}
            outbox_last_acc = max((at for ok2, at, _ in (_row_has_2xx(r) for r in my_rows) if ok2 and at is not None), default=None)
            outbox_act: Any = {
                "rows": len(my_rows), "by_state": {st: sum(1 for r in my_rows if r.get("state") == st) for st in ("pending", "delivered", "dead")},
                "attempts_total": sum(int(r.get("attempts") or 0) for r in my_rows),
                "redeliveries_total": sum(int(r.get("redeliveries") or 0) for r in my_rows),
                "outbox_bytes": outbox_bytes,
                "rate_window_usage": {
                    "standard": {"used": len(std_recent), "limit": emit.RATE_LIMIT, "window_s": emit.RATE_WINDOW_SECONDS},
                    "priority_ping": {"used": len(ping_recent), "limit": emit.PING_LIMIT, "window_s": emit.PING_WINDOW_SECONDS},
                },
            }
        else:
            outbox_act, outbox_last_acc = UNKNOWN, None

        if inbox_src.ok:
            my_msgs = [m for m in inbox_src.data.values() if isinstance(m, dict) and str(m.get("sender_principal") or "") == pid]
            inbox_last = max((t for t in (_safe_float(m.get("created_at")) for m in my_msgs) if t is not None), default=None)
            inbox_act: Any = {
                "messages_total": len(my_msgs), "answers": sum(1 for m in my_msgs if m.get("message_type") == "answer"),
                "pending_or_unfinished": sum(1 for m in my_msgs if m.get("processing_status") in ("pending", *nexus_inbox.UNFINISHED)),
                "pending_limit": nexus_inbox.MAX_PENDING,
                "rate_window_used": sum(1 for m in my_msgs if now - (_safe_float(m.get("created_at")) or 0.0) <= nexus_inbox.RATE_WINDOW_SECONDS),
                "rate_window_limit": nexus_inbox.RATE_LIMIT, "rate_window_s": nexus_inbox.RATE_WINDOW_SECONDS,
                "body_bytes_total": sum(int(m.get("body_bytes") or 0) for m in my_msgs),
            }
        else:
            inbox_act, inbox_last = UNKNOWN, None

        if prop_src.ok:
            my_props = [p for p in prop_src.data.values() if isinstance(p, dict) and str(p.get("principal_id") or "") == pid]
            prop_counts: dict[str, int] = {}
            for p in my_props:
                prop_counts[str(p.get("status") or "?")] = prop_counts.get(str(p.get("status") or "?"), 0) + 1
            proposals_act: Any = {"total": len(my_props), "by_status": prop_counts}
        else:
            proposals_act = UNKNOWN

        if bus_src.ok:
            calls_ok = calls_ref = denials_cnt = supp_cnt = 0
            bus_ts: list[float] = []
            for ev in bus_src.data:
                actor_pid = str((ev["actor"] or {}).get("principal_id") or ev["payload"].get("principal_id") or "")
                if ev["kind"] == "nexus.events_call" and actor_pid == pid:
                    if ev["created_ts"] is not None:
                        bus_ts.append(ev["created_ts"])
                    calls_ok += int(ev["payload"].get("decision") == "allowed")
                    calls_ref += int(ev["payload"].get("decision") == "refused")
                if ev["kind"] == "nexus.event_suppressed" and str(ev["payload"].get("principal_id") or "") == pid:
                    supp_cnt += 1
                is_den, den_pid, _, _ = _is_nexus_denial(ev, known_principals)
                if is_den and den_pid == pid:
                    denials_cnt += 1
                    if ev["created_ts"] is not None:
                        bus_ts.append(ev["created_ts"])
            bus_last = max(bus_ts, default=None)
            bus_act: Any = {"events_rpc_allowed": calls_ok, "events_rpc_refused": calls_ref,
                            "mandate_denials": denials_cnt, "events_suppressed": supp_cnt}
        else:
            bus_act, bus_last = UNKNOWN, None

        last_seen = max((t for t in (sub_last, life_last, outbox_last_acc, inbox_last, bus_last) if t is not None), default=None)
        participants[pid] = {
            "principal_id": pid, "registered": registered, "display_name": str(entry.get("display_name") or pid),
            "kind": str(entry.get("kind") or UNKNOWN), "role": str(entry.get("role") or UNKNOWN),
            "mandate_state": m_state, "fail_closed_refused": m_state != "active",
            "capabilities": sorted(str(c) for c in (entry.get("capabilities") or ())),
            "max_side_effect": str(entry.get("max_side_effect") or UNKNOWN),
            "runtime_authority": str(entry.get("runtime_authority") or UNKNOWN),
            "delegation": str(entry.get("delegation") or UNKNOWN),
            "connection_status": {
                "webhook_channel": channel, "callback_hosts": cb_hosts, "transport_liveness": UNKNOWN,
                "transport_liveness_reason": "MCP over HTTP and outbound webhooks have no live presence probe; last_seen_at is historical.",
                "last_seen_at": _iso_utc(last_seen) if last_seen is not None else None,
                "last_inbound_at": _iso_utc(inbox_last) if inbox_last is not None else None,
                "last_accepted_delivery_at": _iso_utc(outbox_last_acc) if outbox_last_acc is not None else None,
            },
        }
        per_participant[pid] = {
            "principal_id": pid, "mandate_state": m_state, "subscriptions": sub_quota,
            "outbox": outbox_act, "inbox": inbox_act, "proposals": proposals_act, "audit": bus_act,
            "resource_usage": {
                "outbox_bytes": outbox_act["outbox_bytes"] if isinstance(outbox_act, dict) else UNKNOWN,
                "inbox_body_bytes": inbox_act["body_bytes_total"] if isinstance(inbox_act, dict) else UNKNOWN,
                "subscription_slots_used": sub_quota["stored"] if isinstance(sub_quota, dict) else UNKNOWN,
                "subscription_slots_limit": subscriptions.MAX_SUBSCRIPTIONS_PER_PRINCIPAL,
                "external_compute_cost": UNKNOWN,
                "external_compute_cost_reason": "No per-principal token or compute telemetry exists for external peers.",
            },
        }
    return participants, per_participant


# --------------------------------------------------------------------------- reviews & quota


def _review_bucket(rows: list[dict[str, Any]]) -> dict[str, Any]:
    from core.services import nexus_review_store as rs

    by_status = {st: sum(1 for r in rows if r["status"] == st) for st in rs.STATUSES}
    by_decision = {d: sum(1 for r in rows if r["status"] == "decided" and r["decision"] == d) for d in rs.DECISIONS}
    decided = by_status["decided"]
    # "decided" with a decision outside the §19 domain is surfaced, never folded into a known outcome
    other = decided - sum(by_decision.values())
    return {
        "total": len(rows), "by_status": by_status, "by_decision": by_decision,
        "decided_outside_domain": other,
        "open": by_status["requested"] + by_status["claimed"],
        "accepted": by_decision["accepted"],
        # insufficient_evidence/blocked mean "reviewer could not decide" — never counted as approval
        "not_decided_by_reviewer": by_decision["insufficient_evidence"] + by_decision["blocked"],
    }


def _build_reviews_view(sources: dict[str, SourceResult], *, principal_filter: str, limit: int) -> dict[str, Any]:
    src = sources["reviews"]
    if not src.ok:
        return {"source_status": src.status, "reason": src.detail or "reviews_source_unavailable",
                "totals": UNKNOWN, "by_principal": UNKNOWN, "recent": UNKNOWN}
    rows = [r for r in src.data if not principal_filter or r["principal_id"] == principal_filter]
    pids = sorted({r["principal_id"] for r in rows})
    return {
        "source_status": "ok", "source": "nexus_review_store (table nexus_reviews)",
        "totals": _review_bucket(rows),
        "by_principal": {p: _review_bucket([r for r in rows if r["principal_id"] == p]) for p in pids},
        "recent": [{k: r[k] for k in ("review_id", "principal_id", "requested_by", "target_kind", "target_ref",
                                      "status", "decision", "created_at", "decided_at")} for r in rows[:limit]],
    }


def _build_quota_view(*, include: bool) -> dict[str, Any]:
    """Plan quota per external AI backend, reusing ``dispatch_quota.quota_advisory``.

    Opt-in because quota_advisory may do network/CLI I/O (Claude usage API, ``agy usage``, Codex
    rollout files). A backend that cannot be measured is ``status: missing`` with the reason — never 0 %.
    """
    if not include:
        return {"status": "not_requested", "reason": "snapshot(include_quota=False): quota reads may do network/CLI I/O",
                "backends": UNKNOWN}
    from core.services import dispatch_quota

    backends: dict[str, Any] = {}
    for name in ("claude", "codex", "agy"):
        try:
            adv = dispatch_quota.quota_advisory(name)
        except Exception as exc:  # noqa: BLE001 — a failing probe is reported as missing, never as 0 %
            backends[name] = {"status": "missing", "reason": f"probe_error:{type(exc).__name__}", "windows": UNKNOWN}
            continue
        if adv.get("measured"):
            backends[name] = {"status": "ok", "source": "dispatch_quota.quota_advisory", "windows": adv.get("windows"),
                              "observed_at": adv.get("observed_at"), "stale_hours": adv.get("stale_hours")}
        else:
            backends[name] = {"status": "missing", "reason": _sanitize_text(adv.get("reason") or "unmeasured"),
                              "windows": UNKNOWN, "stale_hours": adv.get("stale_hours")}
    # Ollama: own usage meter (api key required); None means unavailable, not zero
    try:
        from core.services import ollama_usage

        ref = ollama_usage.kvote_reference()
    except Exception as exc:  # noqa: BLE001
        ref, err = None, type(exc).__name__
    else:
        err = ""
    if ref is None:
        backends["ollama"] = {"status": "missing", "reason": f"probe_error:{err}" if err else "usage_endpoint_unavailable_or_no_key",
                              "usage": UNKNOWN}
    else:
        backends["ollama"] = {"status": "ok", "source": "ollama_usage.kvote_reference",
                              "usage": {k: ref.get(k) for k in ("range", "fra", "til", "kald", "usage_usd", "input_tokens",
                                                                "cached_input_tokens", "output_tokens")},
                              "plan_percent": UNKNOWN,
                              "plan_percent_reason": "Ollama usage endpoint exposes usage, not a plan-limit percentage."}
    return {"status": "ok", "backends": backends}


# --------------------------------------------------------------------------- public snapshot


def snapshot(
    *, correlation_id: str = "", principal_id: str = "", limit: int = 20, now: float | None = None, db_path: Path | None = None,
    include_quota: bool = False,
) -> dict[str, Any]:
    """Build the complete read-only Nexus observability projection from existing stores."""
    ts = time.time() if now is None else float(now)
    bounded = max(1, min(int(limit), 100))
    cid, pfilter = str(correlation_id or "").strip(), str(principal_id or "").strip()

    sources = _load_all_sources(db_path=db_path)
    principal_ids = _collect_all_principals(sources, pfilter)
    known_principals = set(sources["principal_registry"].data.keys()) | set(principal_ids)

    participants, per_participant = _build_participants_and_activity(sources, principal_ids, now=ts, known_principals=known_principals)
    subs_view = _build_subscriptions_view(sources, now=ts, principal_filter=pfilter, limit=bounded)
    events_view, errors_view = _build_events_and_errors(sources, now=ts, principal_filter=pfilter, limit=bounded)
    denials_view = _build_mandate_denials(sources, known_principals, principal_filter=pfilter, limit=bounded)
    correlations_view = _build_correlations_summary(sources, now=ts, principal_filter=pfilter, limit=bounded)
    reviews_view = _build_reviews_view(sources, principal_filter=pfilter, limit=bounded)
    for pid, entry in per_participant.items():
        by_p = reviews_view["by_principal"] if isinstance(reviews_view["by_principal"], dict) else None
        entry["reviews"] = UNKNOWN if by_p is None else by_p.get(pid, _review_bucket([]))
    unavailable = sorted(n for n, s in sources.items() if s.status in ("missing", "unreadable"))

    out: dict[str, Any] = {
        "generated_at": _iso_utc(ts), "read_only": True,
        "filter": {"correlation_id": cid or None, "principal_id": pfilter or None, "limit": bounded},
        "sources": {n: {"status": s.status, **({"detail": s.detail} if s.detail else {})} for n, s in sources.items()},
        "participants": participants, "subscriptions": subs_view, "events": events_view,
        "correlations": correlations_view, "mandate_denials": denials_view, "delivery_errors": errors_view,
        "per_participant": per_participant,
        "reviews": reviews_view, "quota": _build_quota_view(include=include_quota),
        "epistemic_summary": {
            "stage_order": list(STAGE_ORDER),
            "measured_from_existing_stores": [
                "principal registry & runtime revocations",
                "subscription store (host only) & lifecycle journal",
                "outbox rows, per-attempt logs, retries, redeliveries, dead letters, delivery pause",
                "eventbus nexus.* & tool.mcp_denied rows (when DB available)",
                "nexus_inbox rows & Jarvis inbox_items status (when available)",
                "produced_to_delivered, produced_to_accepted, accepted_to_answered, produced_to_answered latencies",
            ],
            "inferred": [
                "woken=true ONLY when a correlated message/reply exists in nexus_inbox (never from HTTP 200)",
                "processed=true (peer-side) ONLY when a correlated message is registered in nexus_inbox",
            ],
            "unproven_or_unobservable": [
                "direct conversation wake without a correlated Nexus reply (HTTP 200 proves webhook acceptance only)",
                "direct peer wake latency (accepted_to_answered is an upper bound only)",
                "live transport presence (HTTP/webhook has no persistent socket)",
                "external peer compute/token cost",
                "quota windows for a backend whose probe fails (status: missing, never 0 %)",
                "review rationale text is intentionally not projected",
                *([f"unavailable_sources:{','.join(unavailable)}"] if unavailable else []),
            ],
        },
    }
    if cid:
        out["trace"] = _build_correlation_trace(cid, sources, now=ts)
    try:  # Response Completion Gate: the Mission Control view of every external task request
        from core.services import nexus_response_gate

        out["response_gate"] = nexus_response_gate.mission_control_surface()
    except Exception as exc:  # noqa: BLE001 — a missing view is reported, never hidden
        out["response_gate"] = {"status": "unavailable", "error": type(exc).__name__}
    return out
