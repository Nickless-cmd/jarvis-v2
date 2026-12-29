"""Eventbus → visible-prompt wake-up digest.

When a visible session starts a new turn, this module assembles a short
"siden vi sidst snakkede" block of *notable* events that fired on the
eventbus while the session was idle (or while another channel was
active). Without this, every turn starts cold — the model has no idea
that Discord crashed twice, an approval card is waiting, or a
recurring task failed in the background.

Pattern lifted from how Claude Code's harness wakes me when a Monitor
fires: the event isn't a user message, but it lands in my context as
a system observation so I can react proactively.

Per-session ``last_seen_event_id`` is persisted via state_store so the
digest doesn't repeat events across restarts.

Continuity-v1 §5: forberedelse og levering er to ting. ``wakeup_digest``
bygger teksten uden sideeffekter; ``confirm_delivery`` rykker mærket, når et
svar er observeret på den request der bar teksten.
"""
from __future__ import annotations

import logging
import threading
from collections import Counter
from typing import Any

from core.runtime.state_store import load_json, save_json

logger = logging.getLogger(__name__)

_STATE_KEY = "session_wakeup_marks"
_DELIVERED_KEY = "session_wakeup_delivered"
_MAX_DIGEST_EVENTS = 5
_LOOKBACK_LIMIT = 200  # how many recent events to scan per turn
_FIRST_TURN_LIMIT = 30
_MAX_DELIVERED_IDS = 500  # hul-hukommelse pr. session; ældre ids rykker ud med mærket

# Event kinds worth surfacing to the visible model. Everything else is
# either too noisy (circadian/heartbeat ticks, tool.invoked spam) or
# already implicit in the conversation (the user's own run events).
_NOTABLE_KINDS = (
    "runtime.error",
    "runtime.warning",
    "runtime.crash",
    "runtime.autonomous_run_failed",
    "runtime.api_unhandled_exception",
    "channel.bridge_offline",
    "channel.bridge_recovered",
    "channel.discord_dm_failed_unrecoverable",
    "channel.discord_send_failed",
    "tool.invocation_failed",
    "tool.execution_error",
    "approval.pending",
    "approval.denied",
    "cost.budget_threshold",
    "cost.budget_exceeded",
    "heartbeat.degraded",
    "heartbeat.recovered",
    "self_review.flagged",
    "incident.opened",
    "incident.escalated",
    "surprise.detected",
)

# Den senest forberedte digest pr. session, til den bekræftes eller kasseres.
# Bevidst kun i hukommelsen: en nedlagt arbejder har ikke leveret noget, så
# intet kvitteres, og næste forberedelse afleder det hele på ny fra mærket.
_PENDING: dict[str, dict[str, Any]] = {}
_LOCK = threading.Lock()


def _is_notable(kind: str) -> bool:
    if not kind:
        return False
    if kind in _NOTABLE_KINDS:
        return True
    # Allow any incident.* and any runtime.*_failed pattern by prefix.
    if kind.startswith("incident."):
        return True
    if kind.startswith("runtime.") and kind.endswith("_failed"):
        return True
    return False


def _event_id(ev: dict[str, Any]) -> int:
    return int(ev.get("id", 0) or 0)


def _load_marks() -> dict[str, int]:
    raw = load_json(_STATE_KEY, {})
    if not isinstance(raw, dict):
        return {}
    out: dict[str, int] = {}
    for k, v in raw.items():
        try:
            out[str(k)] = int(v)
        except (TypeError, ValueError):  # beskadiget mærke: spring over, ikke fejl
            continue
    return out


def _save_marks(marks: dict[str, int]) -> None:
    save_json(_STATE_KEY, marks)


def last_seen_event_id(session_id: str) -> int:
    return int(_load_marks().get(str(session_id or "_default"), 0))


def mark_seen(session_id: str, event_id: int) -> None:
    sid = str(session_id or "_default")
    marks = _load_marks()
    if int(event_id) > int(marks.get(sid, 0)):
        marks[sid] = int(event_id)
        _save_marks(marks)


def _load_delivered(sid: str) -> set[int]:
    raw = load_json(_DELIVERED_KEY, {})
    ids = raw.get(sid) if isinstance(raw, dict) else None
    out: set[int] = set()
    for v in ids or []:
        try:
            out.add(int(v))
        except (TypeError, ValueError):  # ødelagt id i hul-listen: dropper kun det ene
            continue
    return out


def _save_delivered(sid: str, ids: set[int]) -> None:
    raw = load_json(_DELIVERED_KEY, {})
    raw = dict(raw) if isinstance(raw, dict) else {}
    if ids:
        raw[sid] = sorted(ids)[-_MAX_DELIVERED_IDS:]
    else:
        raw.pop(sid, None)
    save_json(_DELIVERED_KEY, raw)


def _format_event(ev: dict[str, Any]) -> str:
    kind = str(ev.get("kind", "?"))
    payload = ev.get("payload") or {}
    # Pick the most informative single field: error > message > summary > focus.
    detail = ""
    for key in ("error", "message", "summary", "focus", "tool", "reason"):
        val = payload.get(key) if isinstance(payload, dict) else None
        if val:
            detail = str(val)[:140]
            break
    ts = str(ev.get("created_at", ""))[11:19]  # HH:MM:SS slice
    if detail:
        return f"- [{ts}] {kind}: {detail}"
    return f"- [{ts}] {kind}"


def _fetch_since(last_id: int) -> list[dict[str, Any]]:
    from core.eventbus.bus import event_bus

    if last_id > 0:
        recent = event_bus.recent_since_id(last_id, limit=_LOOKBACK_LIMIT)
    else:
        # First turn ever — only show very recent activity, not full history.
        recent = event_bus.recent(limit=_FIRST_TURN_LIMIT)
    return sorted(recent, key=_event_id)


def wakeup_digest(session_id: str | None) -> str | None:
    """Return a short digest of notable events since this session last saw,
    or None if nothing notable.

    Forberedelsen har INGEN sideeffekter på mærket: en prompt der bygges og
    kasseres (prewarm, afvist request, nedlagt tur) må ikke æde næste anledning
    til at fortælle om hændelsen. Hvad digesten dækker, huskes i ``_PENDING``
    til ``confirm_delivery`` kalder.
    """
    sid = str(session_id or "_default")
    last_id = last_seen_event_id(sid)
    try:
        events = _fetch_since(last_id)
    except Exception as exc:
        logger.debug("session_wakeup: eventbus fetch failed: %s", exc)
        return None

    delivered = _load_delivered(sid)
    notable = [
        e for e in events
        if _is_notable(str(e.get("kind", ""))) and _event_id(e) not in delivered
    ]
    scanned_to = max((_event_id(e) for e in events), default=last_id)

    if not notable:
        with _LOCK:
            if scanned_to > last_id or delivered:
                # Stille hændelser kan kvitteres sammen med næste observerede svar.
                _PENDING[sid] = {"scanned_to": scanned_to, "covered": set(), "last_id": last_id}
            else:
                _PENDING.pop(sid, None)
        return None

    # Newest first. 2026-06-22 (Jarvis' review): collapse repeated identical
    # events into ONE line with a count — "cheap_lane_provider_failed ×5" —
    # instead of five near-identical bullets. It's telemetry, not five events.
    notable_sorted = sorted(notable, key=_event_id, reverse=True)
    kind_counts = Counter(str(e.get("kind", "")) for e in notable_sorted)
    shown_kinds: set[str] = set()
    bullets: list[str] = []
    for e in notable_sorted:
        k = str(e.get("kind", ""))
        if k in shown_kinds:
            continue
        if len(bullets) >= _MAX_DIGEST_EVENTS:
            break
        shown_kinds.add(k)
        line = _format_event(e)
        if kind_counts[k] > 1:
            line = f"{line} (×{kind_counts[k]})"
        bullets.append(line)

    covered = {_event_id(e) for e in notable if str(e.get("kind", "")) in shown_kinds}
    omitted_kinds = len(kind_counts) - len(shown_kinds)
    with _LOCK:
        _PENDING[sid] = {"scanned_to": scanned_to, "covered": covered, "last_id": last_id}

    header = (
        "Siden vi sidst snakkede er disse hændelser sket i baggrunden "
        "(nævn dem kun hvis relevant for nu):"
    )
    if omitted_kinds > 0:
        bullets.append(f"- (+{omitted_kinds} flere hændelsesarter afventer til næste tur)")
    return header + "\n" + "\n".join(bullets)


def confirm_delivery(session_id: str | None) -> int | None:
    """Kvittér for den senest forberedte digest, efter et svar er observeret.

    Rykker kun mærket gennem hændelser der er gjort rede for: stille hændelser
    og de notable hændelser digesten dækkede. Udeladte notable hændelser
    holder mærket tilbage; leverede hændelser BAG hullet huskes, så næste
    digest viser det udeladte frem for at gentage det leverede. Returnerer
    mærket efter kvitteringen, eller None hvis intet afventede (idempotent).
    """
    sid = str(session_id or "_default")
    with _LOCK:
        pending = _PENDING.pop(sid, None)
    if pending is None:
        return None

    last_id = max(last_seen_event_id(sid), int(pending["last_id"]))
    try:
        events = _fetch_since(last_id)
    except Exception as exc:
        logger.debug("session_wakeup: eventbus fetch failed on confirm: %s", exc)
        return None

    delivered = _load_delivered(sid) | set(pending["covered"])
    position = last_id
    for e in events:
        eid = _event_id(e)
        if eid > int(pending["scanned_to"]):
            break  # opstod efter forberedelsen: ikke gjort rede for
        if _is_notable(str(e.get("kind", ""))) and eid not in delivered:
            break  # hul: forbliver ventende
        position = eid
    if position > last_id:
        mark_seen(sid, position)
    _save_delivered(sid, {i for i in delivered if i > position})
    return position
