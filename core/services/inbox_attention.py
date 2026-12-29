"""Session-local receipt obligations. A receipt can never settle the underlying work.

Open work is projected from the original run/message. Only reminder counts and
an explicit next action live in runtime_state_kv. No payloads or credentials.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
import hashlib
import json
import logging
import sqlite3
from functools import wraps

from core.runtime import db_inbox_admission as admission, db_inbox_decisions as decisions
from core.services import inbox_binding as binding

logger = logging.getLogger(__name__)
ACTIONS = {"investigate": "undersøg", "retry": "planlæg nyt forsøg",
           "answer": "besvar", "needs_owner": "afvent ejerbeslutning"}
_PREFIX = "inbox_attention:v1:"


def _hash(value):
    return hashlib.sha256(admission._json(value).encode()).hexdigest()


@dataclass(frozen=True)
class Obligation:
    auth: binding.SourceAuthority
    created: str
    revision: str
    label: str

    @property
    def key(self):
        return "ack-" + _hash([asdict(self.auth), self.created, self.revision])[:32]


def _failures(conn, scope):
    # The visible execution record is the source. Never import an unscoped,
    # interrupted, cancelled or different session's run into this gate.
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='visible_runs'").fetchone():
        return
    for row in conn.execute("""SELECT run_id, user_id, started_at, finished_at, recovery_task_id,
            recovery_attempt FROM visible_runs WHERE session_id=? AND status='failed'
            AND tool_scope=? AND finished_at<>'' AND run_id<>'' ORDER BY finished_at""",
            (scope.session_id, scope.domain)):
        rid, owner, start, end, task, attempt = row
        if not binding.ejer_matcher(owner, scope.owner_id):
            continue
        if task and task.strip() and conn.execute("""SELECT 1 FROM visible_runs WHERE session_id=? AND user_id=?
            AND tool_scope=? AND recovery_task_id=? AND recovery_task_id<>'' AND recovery_attempt>?
            AND julianday(started_at)>julianday(?)
            AND status='completed' AND verified_delivery=1 AND julianday(finished_at)>=julianday(started_at)
            AND COALESCE(error,'')='' LIMIT 1""",
            (scope.session_id, owner, scope.domain, task, attempt, end)).fetchone():
            continue
        auth = binding.SourceAuthority(scope, "failed_run", rid, rid, "visible-run:" + rid, 1)
        yield Obligation(auth, end, _hash([owner, start, task, attempt]), "Fejlet kørsel")


def _messages(conn, scope):
    if scope.domain != "code" or not conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='inbox_items'").fetchone():
        return
    from core.services import nexus_inbox, nexus_inbox_adapter as adapter
    data = gates = None
    for row in conn.execute("""SELECT kilde_id, binding_json, binding_version, created_at
            FROM inbox_items WHERE bruger_id=? AND session_id=? AND binding_version>0
            AND origin='nexus-inbox-routine' AND kildetype='vaekning'""",
            (scope.owner_id, scope.session_id)):
        kid, raw, version, created = row
        try:
            auth = binding.authority_from_dict(json.loads(raw))
        except (ValueError, KeyError, TypeError):  # Unbound rows stay with their source.
            continue
        mid = auth.source_id
        if (auth.scope != scope or auth.source_kind != "nexus" or auth.occurrence_id != mid
                or kid != admission.occurrence_key(scope.owner_id, "nexus", mid, mid)):
            continue
        if data is None:
            data = nexus_inbox._load()
        msg = data.get(mid)
        if (not msg or msg.get("message_id") != mid or not msg.get("sender_principal", "").startswith("external:")
                or msg.get("recipient_principals") not in (None, [], ["jarvis"]) or msg.get("room_id")
                or msg.get("delivery_status") != "stored" or msg.get("automatic")
                or not msg.get("content_hash")):
            continue
        current = adapter._resolve(data, mid, mid)
        if current is None or replace(current, active=True) != auth:
            continue
        if gates is None:
            from core.services import nexus_response_gate
            gates = nexus_response_gate._load()
        gate = gates.get(mid)
        if gate and (gate.get("message_id") != mid or gate.get("principal") != msg["sender_principal"]
                     or gate.get("thread_id") != msg.get("thread_id")):
            continue
        # A question can stand alone. An explicit work obligation always
        # takes precedence, including when a progress reply was already sent.
        if not gate or not (gate.get("obligation_open") or gate.get("obligation_created_at")):
            if msg.get("message_type") != "question":
                continue
            gate = None
        if _answered(msg, data, gate):
            continue
        # A delivery ACK, a completed wake or a generic processing mark is
        # not a signed answer. Retain the obligation in all three cases.
        yield Obligation(auth, created, _hash([version, msg["content_hash"], msg["message_type"]]),
                         "Nexus med svarpligt")


def _answered(msg, data, gate):
    from core.services import nexus_inbox, nexus_inbox_adapter as adapter
    from core.services.inbox_verified_closure import _message_file
    if gate and (gate.get("obligation_open") or not gate.get("communicatively_closed")
                 or not gate.get("terminal_reply_id") or gate.get("work_status") != "completed"):
        return False
    if msg.get("processing_status") != "processed" or not msg.get("processed_at"):
        return False
    refs = [gate["terminal_reply_id"]] if gate else msg.get("response_refs") or []
    for ref in refs:
        reply = data.get(ref)
        if (reply and reply.get("message_id") == ref and reply.get("message_type") == "answer"
                and reply.get("reply_to") == msg["message_id"] and not reply.get("automatic")
                and reply.get("sender_principal") == "jarvis"
                and reply.get("recipient_principal") == msg["sender_principal"]
                and reply.get("recipient_principals") in (None, [], [msg["sender_principal"]])
                and not reply.get("room_id") and not reply.get("auto_reply")
                and nexus_inbox._default_delivery_status(reply) in {"stored", "notification_queued", "notification_delivered"}
                and reply.get("thread_id") and reply["thread_id"] == msg.get("thread_id")
                and reply.get("created_at", 0) >= msg["created_at"]
                and (gate or
                     msg.get("processed_evidence") == "besvaret af jarvis med " + ref)
                and adapter.verified_routing(reply) and _message_file(reply) and _message_file(msg)):
            return True
    return False


def _current(conn, scope):
    return {entry.key: entry for entries in (_failures, _messages) for entry in entries(conn, scope)}


def _state(conn, key):
    row = conn.execute("SELECT value_json FROM runtime_state_kv WHERE key=?", (_PREFIX + key,)).fetchone()
    return json.loads(row[0]) if row else {}


def _save(conn, key, state):
    conn.execute("""INSERT INTO runtime_state_kv(key,value_json,updated_at) VALUES(?,?,?)
        ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, updated_at=excluded.updated_at""",
        (_PREFIX + key, admission._json(state), datetime.now(UTC).isoformat()))


def _retry_snapshot(func):
    """Retry the entire read/validate/write on a competing SQLite writer."""
    @wraps(func)
    def retry(*args):
        for attempt in range(3):
            try:
                return func(*args)
            except sqlite3.OperationalError as exc:
                if attempt == 2 or (getattr(exc, "sqlite_errorcode", 0) & 255) not in (
                        sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                    raise
    return retry


def acknowledge(key, action):
    try:
        return _acknowledge(key, action)
    except (sqlite3.Error, OSError, ValueError) as exc:
        logger.warning("inbox receipt unavailable (%s)", type(exc).__name__)
        return {"status": "error", "code": "ACK_FAILED", "error": "Kvitteringen kunne ikke bekræftes."}


@_retry_snapshot
def _acknowledge(key, action):
    """Read before writing. A concurrent SQLite change aborts the snapshot upgrade."""
    if not isinstance(action, str) or action not in ACTIONS:
        return {"status": "error", "code": "INVALID_ARGUMENT", "error": "Vælg en konkret action."}
    with admission._authority_connection() as conn:
        conn.execute("PRAGMA busy_timeout=250")
        conn.execute("BEGIN")
        scope, role = decisions.capture_verified_decision_scope(conn)
        item = _current(conn, scope).get(key) if scope and role == "owner" else None
        if not item:
            return {"status": "error", "code": "INVALID_SCOPE", "error": "Ukendt post i denne session."}
        if (action == "answer" and item.auth.source_kind != "nexus"
                or action == "retry" and item.auth.source_kind != "failed_run"):
            return {"status": "error", "code": "INVALID_ARGUMENT", "error": "Handlingen passer ikke til posten."}
        state = _state(conn, key)
        replay = bool(state.get("ack_at"))
        if not replay:
            state.update(ack_at=datetime.now(UTC).isoformat(), action=action)
            _save(conn, key, state)
        return {"status": "ok", "id": key, "acknowledged": True, "replayed": replay,
                "action": state["action"], "settled": False, "open": True}


def _pending(conn, scope, turn, limit):
    pending, blocked = [], []
    for key, entry in _current(conn, scope).items():
        state = _state(conn, key)
        if state.get("ack_at") and state.get("action") in ACTIONS:
            continue
        if not turn or (state.get("turn") != turn and state.get("count", 0) >= limit):
            blocked.append((key, entry))
        elif state.get("turn") != turn:
            pending.append((key, entry))
    return pending, blocked


def check(user, turn, limit):
    """Warn once per run. Never count an undisplayed item or serialize clean mutations."""
    from core.services.operator_channel import er_agent_koersel
    if er_agent_koersel():
        return None
    scope, role = decisions.capture_verified_decision_scope()
    if not scope or role != "owner" or binding.canonical_owner(user) != scope.owner_id:
        return None
    try:
        return _check_scope(scope, role, turn, limit)
    except Exception as exc:  # Fail closed only in the known owner session.
        logger.warning("inbox receipt check unavailable (%s)", type(exc).__name__)
        return {"blokeret": True, "poster": [], "status": "unknown", "grund": "attention_unavailable",
                "varsel": "Kan ikke verificere kvitteringer i denne session. Prøv igen."}


@_retry_snapshot
def _check_scope(scope, role, turn, limit):
    from core.runtime import db_core
    stamp = _hash(turn) if turn else ""
    with db_core.connect() as conn:
        pending, blocked = _pending(conn, scope, stamp, limit)
    if pending and not blocked:
        with admission._authority_connection() as conn:
            conn.execute("PRAGMA busy_timeout=250")
            conn.execute("BEGIN")
            if decisions.capture_verified_decision_scope(conn) != (scope, role):
                raise RuntimeError("attention scope changed")
            pending, blocked = _pending(conn, scope, stamp, limit)
            if not blocked:
                for key, _ in pending[:5]:
                    state = _state(conn, key)
                    _save(conn, key, {"turn": stamp, "count": state.get("count", 0) + 1})
    entries = (blocked or pending)[:5]
    if not entries:
        return None
    from core.services.inbox_gate import _system_maerke, _flugtvej_findes
    missing = not _flugtvej_findes()
    stop = bool(blocked or missing)
    text = "\n".join(f"{e.label} {e.auth.source_id} → {k}" for k, e in entries)
    msg = ("Ændringen venter på kvittering." if stop else "Tag stilling til disse poster.")
    return {"blokeret": stop, "poster": [k for k, _ in entries],
            **({"missing_tool": "inbox_ack"} if missing else {}),
            "status": "missing_recovery_tool" if missing else ("blocked" if stop else "reminded"),
            "grund": "inbox_ack_required",
            "varsel": f"{_system_maerke()}\n{msg}\n{text}\nLæs inbox. Brug inbox_ack(id, action) med "
                      "investigate, retry, answer eller needs_owner. Kvittering lukker intet."}


def project(scope, result):
    """Extend the scoped poster projection without mutating sources or creating duplicate wakes."""
    from core.runtime import db_core
    from core.services.inbox_view_scope import _failed_source

    if not scope or scope.domain not in ("chat", "code"):
        return result
    try:
        if decisions.capture_verified_decision_scope() != (scope, "owner"):
            return result
        with db_core.connect() as conn:
            items = _current(conn, scope)
            states = {k: _state(conn, k) for k in items}
        if not items:
            return result
        replaced = {(e.auth.source_kind, e.auth.source_id, e.auth.occurrence_id) for e in items.values()}
        keep = [(row, a) for row, a in result.authorized
                if (a.source_kind, a.source_id, a.occurrence_id) not in replaced]
        for key, item in items.items():
            state = states[key]
            ack = state.get("ack_at") and state.get("action") in ACTIONS
            hint = ("Kvitteret, stadig åben. Næste skridt: " + ACTIONS[state["action"]]
                    if ack else "Brug inbox_ack(id, action).")
            row = {"id": key, "kilde_id": key, "bruger_id": scope.owner_id, "session_id": scope.session_id,
                   "kildetype": item.auth.source_kind, "status": "aaben", "verificeret_ejer": "jarvis",
                   "bloker": not ack, "kraever_handling": not ack, "created_at": item.created,
                   "importance": "normal" if ack else "high",
                   "beskrivelse": f"{item.label} {item.auth.source_id}. {hint}"}
            keep.append((row, item.auth))
        cov = result.coverage
        total = None if cov.known_total is None else cov.known_total + len(keep) - len(result.authorized)
        return replace(result, authorized=keep, coverage=replace(cov, authorized_count=len(keep), known_total=total))
    except Exception as exc:
        logger.warning("inbox attention unavailable (%s)", type(exc).__name__)
        return replace(result, coverage=_failed_source("poster", "attention_unavailable").coverage)
