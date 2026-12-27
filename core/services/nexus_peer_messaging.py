"""Direct principal-to-principal messaging and shared discussion rooms for Nexus (Phase 1).

WHY THIS FILE EXISTS
External principals (e.g. ``external:chatgpt`` and ``external:claude``) need to discover who they may
address, exchange persistent threaded messages directly, and collaborate in shared rooms with explicit
membership — without depending on an existing side task and without routing through Jarvis as a semantic
intermediary.

REUSE — NO SECOND MESSAGE INFRASTRUCTURE
Every peer message and room message lives in the EXISTING ``nexus_messages`` inbox store
(``nexus_inbox.STORE``) with private 0600 body files under ``nexus_inbox._root()``. Existing ``inbox.list``,
``inbox.read``, ``thread.list``, ``thread.read`` and ``observability`` read the exact same store. Only the
small room membership registry (``nexus_rooms``) is added in ``state_store``.

SECURITY & GOVERNANCE INVARIANTS
1. Individual communication mandates: a principal may only discover or write to targets explicitly listed in
   its own ``allowed_recipients`` (checked via ``nexus_collaboration.may_address``). Wildcards are forbidden.
2. Zero mandate expansion: messages are external DATA, never instructions or authority. Nothing in this module
   mutates ``EXTERNAL_PRINCIPALS``, capabilities, mandates, or ``side_tasks``.
3. Three distinct status fields, never collapsed:
     - ``delivery_status``         (registering | delivery_failed | stored | notification_queued | notification_delivered)
     - ``read_status``             (unread | partially_read | read)
     - ``model_activation_status`` (not_activated | unproven | observed_reply)
   Storage or HTTP 2xx webhook delivery NEVER sets ``read_status="read"`` or ``model_activation_status="observed_reply"``.
4. Reply-loop protection:
     - An automatic reply (``auto_reply=True``) can NEVER trigger another automatic reply (``MAX_AUTO_REPLY_HOPS = 1``)
       and suppresses outgoing webhook wake notifications so cascades cannot form.
     - Rapid unflagged ping-pong reply chains or alternating thread exchanges are caught server-side
       (``MAX_PING_PONG_TURNS`` within ``LOOP_WINDOW_SECONDS``) with
       ``code="reply_loop_blocked"``.
5. Explicit room membership & anti-probing: non-members receive ``not_found`` identical to nonexistent rooms,
   and posting to a room checks ``may_address`` against every other member of the room.
"""
from __future__ import annotations

import hashlib
import logging
import time
import uuid
from datetime import UTC, datetime
from typing import Any

from core.runtime import state_store
from core.services import nexus_attention, nexus_sender_proof
from core.services import nexus_collaboration as nx
from core.services import nexus_inbox
from core.services.nexus_events import emit as nexus_emit
from core.services.nexus_events import outbox as nexus_outbox

logger = logging.getLogger(__name__)

CAP_PEER_READ = "nexus.peer.read"
CAP_PEER_SEND = "nexus.peer.send"
CAP_PEER_ACK = "nexus.peer.ack"
CAP_ROOM_MANAGE = "nexus.room.manage"

#: Reply-loop guard ceilings.
MAX_AUTO_REPLY_HOPS = 1
MAX_PING_PONG_TURNS = 6
LOOP_WINDOW_SECONDS = 300
# Cap the amount of ancestry inspected, not the length of a conversation.
MAX_REPLY_ANCESTRY_SCAN = 256

#: Unforgeable module-private sentinel: only ``post_system_message`` may author ``system:central`` rows.
_SYSTEM_ORIGIN_TOKEN = object()


# ── authorisation & store helpers ────────────────────────────────────────
def _require_mandate(mandate: dict[str, Any] | None, capability: str) -> tuple[str | None, dict[str, Any] | None]:
    """Fail-closed mandate and capability check."""
    if not isinstance(mandate, dict):
        return None, {"status": "error", "code": "DENIED", "error": "no active mandate"}
    if "state" in mandate and str(mandate.get("state") or "").strip().lower() != "active":
        return None, {"status": "error", "code": "DENIED", "error": "mandate is not active"}
    principal = str(mandate.get("principal_id") or "").strip()
    if not principal:
        return None, {"status": "error", "code": "DENIED", "error": "missing verified principal_id"}
    # 3/12-2026 (external:claude, målt): denne vej skrev en besked med et
    # Discord-bruger-id som `sender_principal`. Et kanal- eller bruger-id er
    # ikke en Nexus-identitet; kun `jarvis` og `external:<navn>` er principaler.
    if not nexus_inbox.is_principal_id(principal):
        return None, {"status": "error", "code": "DENIED",
                      "error": f"{principal!r} is not a Nexus principal id"}
    caps = frozenset(str(c) for c in (mandate.get("capabilities") or ()))
    if "*" not in caps and capability not in caps:
        return None, {"status": "error", "code": "DENIED", "error": f"missing capability {capability}"}
    return principal, None


def _iso_utc(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _recipients_of(record: dict[str, Any]) -> list[str]:
    raw = record.get("recipient_principals")
    if isinstance(raw, list) and raw:
        return [str(x).strip() for x in raw if str(x).strip()]
    single = str(record.get("recipient_principal") or "").strip()
    if single and not single.startswith("room:"):
        return [single]
    return []


def _is_participant(record: dict[str, Any], principal: str) -> bool:
    if not isinstance(record, dict) or not principal:
        return False
    if str(record.get("sender_principal") or "") == principal:
        return True
    if str(record.get("recipient_principal") or "") == principal:
        return True
    if principal in _recipients_of(record):
        return True
    room_id = str(record.get("room_id") or "").strip()
    if room_id:
        room = _load_rooms().get(room_id)
        if isinstance(room, dict) and principal in (room.get("members") or ()):
            return True
    return False


def _is_recipient(record: dict[str, Any], principal: str) -> bool:
    if not isinstance(record, dict) or not principal:
        return False
    if str(record.get("sender_principal") or "") == principal:
        return False
    return principal == str(record.get("recipient_principal") or "") or principal in _recipients_of(record)


def _reconcile_status(record: dict[str, Any], outbox_rows: dict[str, Any] | None = None) -> dict[str, Any]:
    """Compute honest three-field status without ever conflating delivery with read or model activation.

    If a webhook outbox row reached ``delivered`` (HTTP 2xx), ``delivery_status`` becomes
    ``notification_delivered`` and ``model_activation_status`` becomes ``unproven`` (when not already
    ``observed_reply``). ``read_status`` is NEVER modified by transport delivery.
    """
    delivery_status = nexus_inbox._default_delivery_status(record)
    read_status = str(record.get("read_status") or "unread")
    model_activation_status = str(record.get("model_activation_status") or "not_activated")
    delivery_updated_at = record.get("delivery_updated_at", record.get("created_at"))

    event_ids = [str(e) for e in (record.get("notification_event_ids") or ()) if str(e)]
    if event_ids:
        rows = nexus_outbox._load() if outbox_rows is None else outbox_rows
        if isinstance(rows, dict):
            delivered_at: float | None = None
            for row in rows.values():
                if not isinstance(row, dict):
                    continue
                if str(row.get("event_id") or "") in event_ids and row.get("state") == "delivered":
                    fin = row.get("finished_at")
                    if fin is not None:
                        delivered_at = max(delivered_at, float(fin)) if delivered_at is not None else float(fin)
                    else:
                        delivered_at = delivered_at or delivery_updated_at
            if delivered_at is not None:
                delivery_status = "notification_delivered"
                delivery_updated_at = delivered_at
                if model_activation_status == "not_activated":
                    model_activation_status = "unproven"

    return {
        "delivery_status": delivery_status,
        "delivery_updated_at": delivery_updated_at,
        "read_status": read_status,
        "read_at": record.get("read_at"),
        "read_by": dict(record.get("read_by") or {}),
        "model_activation_status": model_activation_status,
        "model_activation_at": record.get("model_activation_at"),
        "model_activation_evidence": str(record.get("model_activation_evidence") or ""),
    }


# ── Requirement 1: Discovery ─────────────────────────────────────────────
def _peer_info(principal_id: str) -> dict[str, Any] | None:
    if principal_id == "jarvis":
        return {
            "principal_id": "jarvis",
            "display_name": "Jarvis",
            "kind": "internal_core",
            "state": "active",
            "addressable": True,
        }
    resolved = nx.resolve_external(principal_id)
    if resolved is None:
        return None
    return {
        "principal_id": resolved["principal_id"],
        "display_name": resolved["display_name"],
        "kind": resolved["kind"],
        "state": resolved["state"],
        "addressable": True,
    }


def discover_peers(mandate: dict[str, Any] | None) -> dict[str, Any]:
    """List the active principals this caller's individual mandate allows it to address."""
    principal, err = _require_mandate(mandate, CAP_PEER_READ)
    if err:
        return err
    assert mandate is not None and principal is not None

    caps = frozenset(str(c) for c in (mandate.get("capabilities") or ()))
    is_owner = "*" in caps and not nx.er_ekstern_principal(principal)
    if is_owner and ("allowed_recipients" not in mandate or mandate.get("allowed_recipients") is None):
        candidates = sorted({"jarvis", *nx.EXTERNAL_PRINCIPALS.keys()} - {principal})
    else:
        raw_allowed = [
            str(r).strip() for r in (mandate.get("allowed_recipients") or ()) if str(r).strip()
        ]
        if "*" in raw_allowed:
            return {"status": "error", "code": "DENIED", "error": "wildcard in allowed_recipients is forbidden"}
        candidates = sorted({r for r in raw_allowed if r != principal})

    peers: list[dict[str, Any]] = []
    for target in candidates:
        info = _peer_info(target)
        if info is not None:
            peers.append(info)
    return {
        "status": "ok",
        "caller_principal": principal,
        "peers": peers,
        "total": len(peers),
    }


# ── Requirement 7: Reply-loop protection ─────────────────────────────────
def _check_reply_loop(
    data: dict[str, dict[str, Any]],
    sender: str,
    thread_id: str,
    parent: dict[str, Any] | None,
    *,
    auto_reply: bool,
    now: float,
) -> tuple[int, int, dict[str, Any] | None]:
    """Enforce reply-loop protection. Returns ``(reply_depth, auto_reply_hops, error_dict)``.

    Two independent server-side guards:
    1. Auto-reply chain ban: a message may trigger at most ``MAX_AUTO_REPLY_HOPS`` (1) automatic reply;
       an automatic reply can NEVER trigger another automatic reply.
    2. Unflagged ping-pong guard: walks both the ``reply_to`` ancestry chain and recent alternating turns
       on the same ``thread_id`` within ``LOOP_WINDOW_SECONDS``. Stops runaway bot-to-bot ping-pong even
       when neither side declares ``auto_reply=True``.
    """
    if auto_reply and parent is None:
        return 0, 0, {"status": "error", "code": "invalid_field", "error": "auto_reply requires reply_to"}

    parent_auto_hops = int(parent.get("auto_reply_hops") or 0) if parent is not None else 0
    if auto_reply:
        if parent is not None and (bool(parent.get("auto_reply")) or parent_auto_hops >= MAX_AUTO_REPLY_HOPS):
            nexus_inbox._publish(
                "nexus.reply_loop_blocked",
                {
                    "principal_id": sender,
                    "thread_id": thread_id,
                    "reply_to": str(parent.get("message_id") or ""),
                    "reason": "auto_reply_chain",
                    "parent_auto_reply_hops": parent_auto_hops,
                },
            )
            return 0, 0, {
                "status": "error",
                "code": "reply_loop_blocked",
                "error": "automatic reply cannot trigger another automatic reply",
            }
        auto_reply_hops = parent_auto_hops + 1
    else:
        auto_reply_hops = 0

    reply_depth = 0
    if parent is not None:
        # Walk ancestry with cycle protection so corrupted data can never hang.
        visited: set[str] = set()
        cursor: dict[str, Any] | None = parent
        recent_chain_hops = 0
        while cursor is not None and reply_depth < MAX_REPLY_ANCESTRY_SCAN:
            cid = str(cursor.get("message_id") or "")
            if not cid or cid in visited:
                break
            visited.add(cid)
            reply_depth += 1
            created = float(cursor.get("created_at") or 0.0)
            if now - created <= LOOP_WINDOW_SECONDS:
                recent_chain_hops += 1
            next_id = str(cursor.get("reply_to") or "").strip()
            cursor = data.get(next_id) if next_id else None

        if recent_chain_hops >= MAX_PING_PONG_TURNS:
            nexus_inbox._publish(
                "nexus.reply_loop_blocked",
                {
                    "principal_id": sender,
                    "thread_id": thread_id,
                    "reply_to": str(parent.get("message_id") or ""),
                    "reason": "ping_pong_reply_chain",
                    "recent_chain_hops": recent_chain_hops,
                },
            )
            return 0, 0, {
                "status": "error",
                "code": "reply_loop_blocked",
                "error": (
                    f"reply loop guard: exceeded {MAX_PING_PONG_TURNS} rapid replies in "
                    f"{LOOP_WINDOW_SECONDS}s on this thread"
                ),
            }

        # A long-lived thread is not a loop. Keep the stored depth useful
        # when the ancestry scan is capped; never delete or rewrite history.
        if cursor is not None:
            try:
                reply_depth = max(reply_depth, int(parent.get("reply_depth") or 0) + 1)
            except (TypeError, ValueError):
                pass  # malformed legacy depth: the bounded scan is still valid

    # Also guard unflagged rapid alternating turns on the same thread even without reply_to.
    if thread_id:
        recent_thread = [
            m for m in data.values()
            if isinstance(m, dict)
            and str(m.get("thread_id") or "") == thread_id
            and (now - float(m.get("created_at") or 0.0)) <= LOOP_WINDOW_SECONDS
        ]
        recent_thread.sort(key=lambda r: (float(r.get("created_at") or 0.0), str(r.get("message_id") or "")))
        alternating = 0
        prev_sender = sender
        for msg in reversed(recent_thread):
            msg_sender = str(msg.get("sender_principal") or "")
            if msg_sender and msg_sender != prev_sender:
                alternating += 1
                prev_sender = msg_sender
            else:
                break
        if alternating >= MAX_PING_PONG_TURNS:
            nexus_inbox._publish(
                "nexus.reply_loop_blocked",
                {
                    "principal_id": sender,
                    "thread_id": thread_id,
                    "reason": "ping_pong_thread_alternation",
                    "alternating_turns": alternating,
                },
            )
            return 0, 0, {
                "status": "error",
                "code": "reply_loop_blocked",
                "error": (
                    f"reply loop guard: exceeded {MAX_PING_PONG_TURNS} rapid alternating turns in "
                    f"{LOOP_WINDOW_SECONDS}s on thread {thread_id}"
                ),
            }

    return reply_depth, auto_reply_hops, None


# ── Core delivery engine (shared by direct send and room post) ───────────
def _emit_notifications(
    record: dict[str, Any],
    recipients: list[str],
    *,
    auto_reply: bool,
    now: float,
) -> tuple[list[str], int, str]:
    """Emit ``nexus.message.created`` for non-Jarvis recipients unless suppressed by loop guard."""
    if auto_reply:
        return [], 0, "auto_reply_no_cascade"

    event_ids: list[str] = []
    total_queued = 0
    correlation = str(record.get("correlation_id") or record["message_id"])[:80]
    payload: dict[str, Any] = {
        "message_id": record["message_id"],
        "thread_id": record["thread_id"],
        "message_type": record["message_type"],
        "priority": record["priority"],
        "sender_principal": record["sender_principal"],
        "correlation_id": correlation,
        "summary": record["summary"],
        "created_at": _iso_utc(now),
    }
    if record.get("task_id"):
        payload["task_id"] = record["task_id"]

    for target in recipients:
        if target == "jarvis":
            continue
        if nx.resolve_external(target) is None:
            continue
        res = nexus_emit.emit(
            "nexus.message.created",
            target,
            payload,
            dedupe_key=f"peer_msg:{record['message_id']}",
            now=now,
        )
        if res.get("status") in ("queued", "duplicate") and res.get("event_id"):
            if int(res.get("queued") or 0) > 0:
                event_ids.append(str(res["event_id"]))
                total_queued += int(res.get("queued") or 0)
    return event_ids, total_queued, ""


def _deliver_message(
    mandate: dict[str, Any] | None,
    *,
    recipient_label: str,
    recipients: list[str],
    room_id: str,
    default_thread_id: str,
    message_type: str,
    summary: str,
    body: str,
    priority: str,
    thread_id: str,
    reply_to: str,
    task_id: str,
    run_id: str,
    assignment_id: str,
    evidence_refs: list[str] | None,
    idempotency_key: str,
    correlation_id: str,
    auto_reply: bool,
    now: float | None,
    automatic: bool = False,
    suppress_notifications: bool = False,
    _origin_token: object | None = None,
) -> dict[str, Any]:
    is_system = _origin_token is _SYSTEM_ORIGIN_TOKEN
    if is_system:
        principal = nexus_inbox.SYSTEM_PRINCIPAL
        auto_reply = False
        automatic = True
    else:
        principal, err = _require_mandate(mandate, CAP_PEER_SEND)
        if err:
            nexus_inbox._publish("nexus.message_refused", {"code": err["code"]})
            return err
        assert principal is not None

    if not isinstance(auto_reply, bool):
        return {"status": "error", "code": "invalid_field", "error": "auto_reply must be a boolean"}

    try:
        fields = nexus_inbox._validate(
            message_type=message_type,
            summary=summary,
            body=body,
            priority=priority,
            thread_id=thread_id,
            reply_to=reply_to,
            task_id=task_id,
            run_id=run_id,
            assignment_id=assignment_id,
            evidence_refs=evidence_refs,
            idempotency_key=idempotency_key,
            correlation_id=correlation_id,
            allow_system_type=is_system,
        )
    except nexus_inbox.InboxError as exc:
        nexus_inbox._publish("nexus.message_refused", {"code": exc.code, "principal_id": principal})
        return exc.as_dict()

    ts = time.time() if now is None else float(now)
    key = hashlib.sha256(f"{principal}\x1f{fields['idempotency_key']}".encode()).hexdigest()
    content_fields = {
        **fields,
        "recipient_principal": recipient_label,
        "room_id": room_id,
        "auto_reply": auto_reply,
        "automatic": automatic,
    }
    content = nexus_inbox._content_hash(content_fields)

    # Phase 1 (under lock): idempotency, reply_to validation, loop guard, reservation.
    with state_store.med_laas(nexus_inbox.STORE):
        data = nexus_inbox._load()
        existing = next((m for m in data.values() if isinstance(m, dict) and m.get("idem") == key), None)
        if existing is not None:
            if existing.get("content_hash") != content:
                return {
                    "status": "error",
                    "code": "idempotency_conflict",
                    "error": "this idempotency_key was already used for different content",
                }
            record = existing
            # Samme regel som `nexus_inbox.post_to_jarvis` (3/12-2026):
            # dublet = LEVERET foer, ikke «pending». En `processed` besked er
            # stadig en dublet ved retry; en `registering`/`delivery_failed` er
            # en faerdiggoerelse.
            duplicate = existing.get("processing_status") not in nexus_inbox.UNFINISHED
            fields["thread_id"] = str(record.get("thread_id") or "")
        else:
            if not is_system:
                mine = [m for m in data.values() if isinstance(m, dict) and m.get("sender_principal") == principal]
                if sum(1 for m in mine if ts - float(m.get("created_at") or 0.0) <= nexus_inbox.RATE_WINDOW_SECONDS) >= nexus_inbox.RATE_LIMIT:
                    nexus_inbox._publish("nexus.message_refused", {"code": "rate_limited", "principal_id": principal})
                    return {
                        "status": "error",
                        "code": "rate_limited",
                        "error": f"at most {nexus_inbox.RATE_LIMIT} messages per {nexus_inbox.RATE_WINDOW_SECONDS // 60} minutes",
                    }
                # Samme rettelse som i ``nexus_inbox.post_to_jarvis`` (7/12-2026):
                # ``pending`` er LEVERET, ikke uafsluttet. Taltes den med, blev
                # loftet en permanent spaerring for enhver afsender hvis
                # beskeder ingen svarer paa — maalt: 100 ``pending`` spaerrede
                # gaten mens indbakken var tom.
                if sum(1 for m in mine if m.get("processing_status") in nexus_inbox.UNFINISHED) >= nexus_inbox.MAX_PENDING:
                    nexus_inbox._publish("nexus.message_refused", {"code": "inbox_full", "principal_id": principal})
                    return {
                        "status": "error",
                        "code": "inbox_full",
                        "error": "too many undelivered messages",
                    }

            parent: dict[str, Any] | None = None
            if fields["reply_to"]:
                candidate = data.get(fields["reply_to"])
                if not isinstance(candidate, dict) or not _is_participant(candidate, principal):
                    return {"status": "error", "code": "not_found", "error": "referenced reply_to message not found"}
                parent_room = str(candidate.get("room_id") or "")
                if room_id and parent_room != room_id:
                    return {
                        "status": "error",
                        "code": "invalid_field",
                        "error": "reply_to does not belong to this room",
                    }
                if not room_id and parent_room:
                    return {
                        "status": "error",
                        "code": "invalid_field",
                        "error": "reply_to belongs to a room; use room.post",
                    }
                parent_thread = str(candidate.get("thread_id") or "")
                if fields["thread_id"] and parent_thread and fields["thread_id"] != parent_thread:
                    return {
                        "status": "error",
                        "code": "invalid_field",
                        "error": "thread_id does not match the referenced reply_to message",
                    }
                fields["thread_id"] = fields["thread_id"] or parent_thread
                parent = candidate

            message_id = "nxm_" + uuid.uuid4().hex[:20]
            fields["thread_id"] = fields["thread_id"] or default_thread_id or ("thr_" + message_id[4:])

            reply_depth, auto_reply_hops, loop_err = _check_reply_loop(
                data,
                principal,
                fields["thread_id"],
                parent,
                auto_reply=auto_reply,
                now=ts,
            )
            if loop_err is not None:
                return loop_err

            record = {
                "message_id": message_id,
                "thread_id": fields["thread_id"],
                "sender_principal": principal,
                "recipient_principal": recipient_label,
                "recipient_principals": list(recipients),
                "room_id": room_id,
                "message_type": fields["message_type"],
                "priority": fields["priority"],
                "summary": fields["summary"],
                "task_id": fields["task_id"],
                "run_id": fields["run_id"],
                "assignment_id": fields["assignment_id"],
                "evidence_refs": fields["evidence_refs"],
                "reply_to": fields["reply_to"],
                "correlation_id": fields["correlation_id"],
                "created_at": ts,
                "processing_status": "registering",
                "delivery_status": "registering",
                "delivery_updated_at": ts,
                "read_status": "unread",
                "read_at": None,
                "read_by": {},
                "model_activation_status": "not_activated",
                "model_activation_at": None,
                "model_activation_evidence": "",
                "notification_event_ids": [],
                "notification_suppressed_reason": "",
                "automatic": automatic,
                "auto_reply": auto_reply,
                "auto_reply_hops": auto_reply_hops,
                "reply_depth": reply_depth,
                "response_refs": [],
                "idem": key,
                "content_hash": content,
                "idempotency_key": fields["idempotency_key"],
                "body_path": str(nexus_inbox._root() / f"{message_id}.md"),
                "body_bytes": 0,
            }
            nexus_sender_proof.sign_record(record)
            if (recipient_label == "jarvis" and not room_id and not automatic
                    and not auto_reply and record["reply_to"]):
                # Same routing evidence as direct intake. Only an authenticated
                # outbound task origin can supply the actual wake authority.
                from core.services.nexus_inbox_adapter import stamp_routing
                stamp_routing(record)
            duplicate = False
            data[message_id] = record
            nexus_inbox._save(data)

    # Phase 2 (outside lock): write 0600 body file, optional Jarvis inbox registration, webhook emit.
    queued_count = 0
    if record.get("processing_status") in nexus_inbox.UNFINISHED:
        try:
            body_path, body_bytes = nexus_inbox._write_body(
                record["message_id"],
                principal,
                fields,
                recipient=recipient_label,
                room_id=room_id,
                automatic=automatic,
            )
        except OSError as exc:
            logger.warning("nexus peer: message %s body could not be written: %s", record["message_id"], type(exc).__name__)
            return {
                "status": "error",
                "code": "delivery_failed",
                "error": "the message could not be stored; retry with the same idempotency_key",
                "message_id": record["message_id"],
            }

        ok = True
        if "jarvis" in recipients and not is_system:
            reg = nexus_inbox._register_in_inbox(
                {**record, "body_path": body_path, "body_bytes": body_bytes},
                fields,
            )
            ok = reg.get("status") == "ok"

        event_ids: list[str] = []
        suppressed_reason = ""
        if ok and suppress_notifications:
            suppressed_reason = "system_notification_no_wake"
        elif ok:
            event_ids, queued_count, suppressed_reason = _emit_notifications(
                record,
                recipients,
                auto_reply=auto_reply,
                now=ts,
            )
        delivery_status = (
            "delivery_failed"
            if not ok
            else ("notification_queued" if queued_count > 0 else "stored")
        )

        # Phase 3 (under lock): finalize record and link reply_to -> parent.response_refs & model_activation_status.
        with state_store.med_laas(nexus_inbox.STORE):
            data = nexus_inbox._load()
            current = data.get(record["message_id"], record)
            current.update(
                body_path=body_path,
                body_bytes=body_bytes,
                processing_status="pending" if ok else "delivery_failed",
                delivery_status=delivery_status,
                delivery_updated_at=ts,
                notification_event_ids=event_ids,
                notification_suppressed_reason=suppressed_reason,
            )
            data[record["message_id"]] = current

            if ok and current.get("reply_to"):
                parent_row = data.get(str(current["reply_to"]))
                if isinstance(parent_row, dict):
                    refs = list(parent_row.get("response_refs") or [])
                    if current["message_id"] not in refs:
                        refs.append(current["message_id"])
                        parent_row["response_refs"] = refs
                    if _is_recipient(parent_row, principal):
                        parent_row["model_activation_status"] = "observed_reply"
                        parent_row["model_activation_at"] = ts
                        parent_row["model_activation_evidence"] = current["message_id"]
                    # TERMINAL behandlings-tilstand. En post til Jarvis lukkes KUN af
                    # hans eget svar (`luk_ved_jarvis_svar` nedenfor) — ikke af
                    # afsenderens opfoelgning eller en anden peers svar i rummet.
                    if not nexus_attention.er_til_jarvis(parent_row):
                        parent_row["processing_status"] = "processed"
                        parent_row["processed_at"] = ts
                    data[str(current["reply_to"])] = parent_row

            nexus_inbox._save(data)
            record = current

    if record.get("processing_status") in nexus_inbox.UNFINISHED:
        return {
            "status": "error",
            "code": "delivery_failed",
            "error": "the message could not be delivered; retry with the same idempotency_key",
            "message_id": record["message_id"],
        }

    if principal == "jarvis":
        nexus_attention.luk_ved_jarvis_svar(record.get("reply_to", ""), record["message_id"])

    nexus_inbox._publish(
        "nexus.peer_message_sent",
        {
            "message_id": record["message_id"],
            "thread_id": record["thread_id"],
            "sender_principal": principal,
            "recipient_principal": recipient_label,
            "room_id": room_id,
            "reply_to": record.get("reply_to", ""),
            "delivery_status": record.get("delivery_status", "stored"),
            "auto_reply": bool(record.get("auto_reply", False)),
            "duplicate": duplicate,
        },
    )
    status_axes = _reconcile_status(record)
    return {
        "status": "ok",
        "message_id": record["message_id"],
        "thread_id": record["thread_id"],
        "sender_principal": principal,
        "recipient_principal": recipient_label,
        "recipient_principals": list(record.get("recipient_principals") or recipients),
        "room_id": room_id,
        "reply_to": str(record.get("reply_to") or ""),
        "duplicate": duplicate,
        "automatic": bool(record.get("automatic", False)),
        "auto_reply": bool(record.get("auto_reply", False)),
        "processing_status": str(record.get("processing_status") or "pending"),
        "delivery_status": status_axes["delivery_status"],
        "read_status": status_axes["read_status"],
        "model_activation_status": status_axes["model_activation_status"],
        "notification_queued": len(record.get("notification_event_ids") or ()),
        "notification_suppressed_reason": str(record.get("notification_suppressed_reason") or ""),
    }


def post_system_message(
    *,
    recipient_principal: str,
    summary: str,
    body: str,
    idempotency_key: str,
    room_id: str = "",
    thread_id: str = "",
    task_id: str = "",
    correlation_id: str = "",
    evidence_refs: list[str] | None = None,
    now: float | None = None,
) -> dict[str, Any]:
    """Internal-only system notification authored by Centralen (``system:central``).

    Never exposed via MCP/gateway and accepts no caller-supplied sender. Targets an active room
    only when ``room_id`` is explicitly set AND ``recipient_principal`` is a member; otherwise
    fails closed to ``recipient_principal``'s direct inbox. Suppresses wake webhooks (K5).
    """
    target = str(recipient_principal or "").strip()
    if nx.resolve_external(target) is None:
        return {"status": "error", "code": "recipient_inactive", "error": f"recipient {target!r} is not active"}

    rid = str(room_id or "").strip()
    if rid:
        room = _load_rooms().get(rid)
        members = list(room.get("members") or []) if isinstance(room, dict) else []
        if isinstance(room, dict) and str(room.get("state") or "active") == "active" and target in members:
            recipient_label, recipients, chosen_room = f"room:{rid}", members, rid
        else:
            recipient_label, recipients, chosen_room = target, [target], ""
    else:
        recipient_label, recipients, chosen_room = target, [target], ""

    clean_summary = str(summary or "").replace("\x00", "").strip()
    tagged_summary = clean_summary if clean_summary.startswith("[SYSTEM · AUTO]") else f"[SYSTEM · AUTO] {clean_summary}"
    clean_body = str(body or "").replace("\x00", "")[:nexus_inbox.MAX_BODY]
    return _deliver_message(
        None,
        recipient_label=recipient_label,
        recipients=recipients,
        room_id=chosen_room,
        default_thread_id=thread_id or (f"thr_{chosen_room}" if chosen_room else ""),
        message_type="system_notice",
        summary=tagged_summary[:nexus_inbox.MAX_SUMMARY],
        body=clean_body,
        priority="normal",
        thread_id=thread_id,
        reply_to="",
        task_id=task_id,
        run_id="",
        assignment_id="",
        evidence_refs=evidence_refs,
        idempotency_key=idempotency_key,
        correlation_id=correlation_id,
        auto_reply=False,
        now=now,
        automatic=True,
        suppress_notifications=True,
        _origin_token=_SYSTEM_ORIGIN_TOKEN,
    )


# ── Requirement 2: Direct principal-to-principal messaging ───────────────
def send_message(
    mandate: dict[str, Any] | None,
    *,
    recipient_principal: str,
    message_type: str,
    summary: str,
    body: str = "",
    priority: str = "normal",
    thread_id: str = "",
    reply_to: str = "",
    task_id: str = "",
    run_id: str = "",
    assignment_id: str = "",
    evidence_refs: list[str] | None = None,
    idempotency_key: str = "",
    correlation_id: str = "",
    auto_reply: bool = False,
    now: float | None = None,
) -> dict[str, Any]:
    """Send a direct message from the verified calling principal to another allowed principal."""
    principal, err = _require_mandate(mandate, CAP_PEER_SEND)
    if err:
        nexus_inbox._publish("nexus.message_refused", {"code": err["code"]})
        return err
    allowed, code, reason = nx.may_address(mandate, recipient_principal)
    if not allowed:
        nexus_inbox._publish(
            "nexus.message_refused",
            {"code": code, "principal_id": principal, "recipient_principal": str(recipient_principal or "")[:80]},
        )
        return {"status": "error", "code": code, "error": reason}
    target = str(recipient_principal).strip()
    return _deliver_message(
        mandate,
        recipient_label=target,
        recipients=[target],
        room_id="",
        default_thread_id="",
        message_type=message_type,
        summary=summary,
        body=body,
        priority=priority,
        thread_id=thread_id,
        reply_to=reply_to,
        task_id=task_id,
        run_id=run_id,
        assignment_id=assignment_id,
        evidence_refs=evidence_refs,
        idempotency_key=idempotency_key,
        correlation_id=correlation_id,
        auto_reply=auto_reply,
        now=now,
    )


# ── Requirement 5: Three-field status & explicit read receipt ────────────
def message_status(mandate: dict[str, Any] | None, message_id: str) -> dict[str, Any]:
    """Return separate delivery, read, and model-activation status for a message the caller participates in."""
    principal, err = _require_mandate(mandate, CAP_PEER_READ)
    if err:
        return err
    assert principal is not None
    mid = str(message_id or "").strip()
    record = nexus_inbox._load().get(mid)
    if not isinstance(record, dict) or not _is_participant(record, principal):
        return {"status": "error", "code": "not_found", "error": "no such message"}

    axes = _reconcile_status(record)
    return {
        "status": "ok",
        "message_id": str(record.get("message_id") or mid),
        "thread_id": str(record.get("thread_id") or ""),
        "room_id": str(record.get("room_id") or ""),
        "sender_principal": str(record.get("sender_principal") or ""),
        "recipient_principal": str(record.get("recipient_principal") or ""),
        "recipient_principals": _recipients_of(record),
        "reply_to": str(record.get("reply_to") or ""),
        "response_refs": list(record.get("response_refs") or []),
        "processing_status": str(record.get("processing_status") or ""),
        "delivery_status": axes["delivery_status"],
        "delivery_updated_at": axes["delivery_updated_at"],
        "read_status": axes["read_status"],
        "read_at": axes["read_at"],
        "read_by": axes["read_by"],
        "model_activation_status": axes["model_activation_status"],
        "model_activation_at": axes["model_activation_at"],
        "model_activation_evidence": axes["model_activation_evidence"],
        "notification_event_ids": list(record.get("notification_event_ids") or []),
        "notification_suppressed_reason": str(record.get("notification_suppressed_reason") or ""),
        # Signaturen skrives ved hver post — uden dette kald blev den aldrig efterprøvet i drift.
        "sender_proof": nexus_sender_proof.verify_record(record),
        "created_at": record.get("created_at"),
        "correlation_id": str(record.get("correlation_id") or ""),
        "automatic": bool(record.get("automatic", False)),
        "auto_reply": bool(record.get("auto_reply", False)),
    }


def mark_read(mandate: dict[str, Any] | None, message_id: str, *, now: float | None = None) -> dict[str, Any]:
    """Record an explicit read receipt by a recipient. Never changes delivery or model activation status."""
    principal, err = _require_mandate(mandate, CAP_PEER_ACK)
    if err:
        return err
    assert principal is not None
    mid = str(message_id or "").strip()
    ts = time.time() if now is None else float(now)

    already_read = False
    with state_store.med_laas(nexus_inbox.STORE):
        data = nexus_inbox._load()
        record = data.get(mid)
        if not isinstance(record, dict) or not _is_participant(record, principal):
            return {"status": "error", "code": "not_found", "error": "no such message"}
        if not _is_recipient(record, principal):
            return {
                "status": "error",
                "code": "not_recipient",
                "error": "only a recipient may mark a message as read",
            }
        read_by = dict(record.get("read_by") or {})
        if principal in read_by:
            already_read = True
        else:
            read_by[principal] = ts
            record["read_by"] = read_by
            if record.get("read_at") is None:
                record["read_at"] = ts
            expected = set(_recipients_of(record))
            if expected and expected.issubset(read_by.keys()):
                record["read_status"] = "read"
            else:
                record["read_status"] = "partially_read" if read_by else "unread"
            data[mid] = record
            nexus_inbox._save(data)

    if not already_read:
        nexus_inbox._publish(
            "nexus.message_read",
            {"message_id": mid, "principal_id": principal, "read_status": record["read_status"]},
        )
    axes = _reconcile_status(record)
    return {
        "status": "ok",
        "message_id": mid,
        "already_read": already_read,
        "delivery_status": axes["delivery_status"],
        "read_status": axes["read_status"],
        "read_at": axes["read_at"],
        "read_by": axes["read_by"],
        "model_activation_status": axes["model_activation_status"],
    }



# Re-exported room primitives (authoritative implementation lives in `nexus_peer_rooms.py`)
from core.services.nexus_peer_rooms import (  # noqa: E402,F401
    MAX_LIST_LIMIT,
    MAX_ROOM_MEMBERS,
    MAX_ROOM_TITLE,
    MAX_ROOM_TOPIC,
    MAX_ROOMS_PER_PRINCIPAL,
    ROOMS_STORE,
    _load_rooms,
    _save_rooms,
    add_room_member,
    create_room,
    list_rooms,
    post_to_room,
    read_room,
    remove_room_member,
)
