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

Continuity-v1 §5: forberedelse og levering er to ting.

- ``prepare_wakeup`` bygger et ``WakeupManifest`` uden sideeffekt. Manifestet
  følger den assembly der bærer teksten, og er bundet til session, scope,
  ejer, workspace og rolle.
- ``confirm_delivery`` kaldes med netop det manifest, når modelforsøget der
  bar teksten er afsluttet gyldigt. Først da rykker mærket — aldrig ved
  promptbygning, preview, prewarm eller cache-hit, og aldrig hen over hændelser
  der ikke er gjort rede for.
"""
from __future__ import annotations

import logging
import threading
import uuid
from collections import Counter, OrderedDict
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from hashlib import sha256
from typing import Any

from core.runtime.state_store import load_json, save_json

logger = logging.getLogger(__name__)

_STATE_KEY = "session_wakeup_marks"
_DELIVERED_KEY = "session_wakeup_delivered"
_DELIVERY_LOG_KEY = "session_wakeup_deliveries"
_MAX_DIGEST_EVENTS = 5
_LOOKBACK_LIMIT = 200  # how many recent events to scan per turn
_FIRST_TURN_LIMIT = 30
_MAX_DELIVERED_IDS = 500  # hul-hukommelse pr. session; ældre ids rykker ud med mærket
_MAX_DELIVERY_LOG = 100
_MAX_LOGGED_EVENT_IDS = 50
_MAX_CONFIRMED_REMEMBERED = 256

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

# Manifester der allerede er kvitteret, så et genbrugt manifest (turn-cache,
# opfølgningsrunder) ikke kvitterer to gange. Kun hukommelse: efter en
# genstart er mærket i state_store den sandhed der gælder.
_CONFIRMED: OrderedDict[str, None] = OrderedDict()
_LOCK = threading.Lock()


@dataclass(frozen=True, slots=True)
class WakeupManifest:
    """Hvad ÉN forberedelse dækker, bundet til den kontekst den blev bygget i."""

    manifest_id: str
    session_id: str
    binding: tuple[str, str, str, str]  # (scope, ejer, workspace, rolle)
    text: str | None
    last_id: int
    scanned_to: int
    covered: frozenset[int] = field(default_factory=frozenset)
    included: bool = True

    def with_inclusion(self, included: bool) -> "WakeupManifest":
        """Den endelige request indeholdt teksten (eller ej) efter budgettering.

        Er en tekst ikke med, er intet leveret: ``covered`` tømmes, så kun
        stille hændelser kan kvitteres."""
        if included:
            return replace(self, included=True)
        return replace(self, included=False, covered=frozenset())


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


def current_binding() -> tuple[str, str, str, str]:
    """(scope, ejer, workspace, rolle) i den aktuelle kontekst.

    Samme felter som turn-cachens nøgle. En manglende værdi bliver en tom
    streng og sammenlignes ens begge steder: en tabt kontekst kan ikke bruges
    til at kvittere for en andens manifest, men blokerer heller ikke en sti der
    aldrig havde en ejer (CLI, tests)."""
    def _safe(fetch) -> str:
        try:
            return str(fetch() or "").strip()
        except Exception:  # ukendt kontekst → tom værdi, ens på begge sider af sammenligningen
            return ""

    def _scope() -> str:
        from core.tools.tool_scoping import current_tool_scope
        return current_tool_scope()

    def _user() -> str:
        from core.identity.workspace_context import current_user_id
        return current_user_id()

    def _workspace() -> str:
        from core.identity.workspace_context import current_workspace_name
        return current_workspace_name()

    def _role() -> str:
        from core.identity.workspace_context import current_role
        return current_role()

    return (_safe(_scope), _safe(_user), _safe(_workspace), _safe(_role))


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


def prepare_wakeup(session_id: str | None) -> WakeupManifest | None:
    """Byg digesten og dens manifest. Ingen sideeffekt på mærket.

    None kun når der hverken er noget at fortælle eller stille hændelser at
    kvittere forbi. Et manifest uden tekst er gyldigt: det lader mærket rykke
    forbi støj, når et svar er observeret."""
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
    base = {
        "manifest_id": uuid.uuid4().hex[:16],
        "session_id": sid,
        "binding": current_binding(),
        "last_id": last_id,
        "scanned_to": scanned_to,
    }

    if not notable:
        if scanned_to > last_id or delivered:
            return WakeupManifest(text=None, **base)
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

    covered = frozenset(
        _event_id(e) for e in notable if str(e.get("kind", "")) in shown_kinds
    )
    omitted_kinds = len(kind_counts) - len(shown_kinds)
    header = (
        "Siden vi sidst snakkede er disse hændelser sket i baggrunden "
        "(nævn dem kun hvis relevant for nu):"
    )
    if omitted_kinds > 0:
        bullets.append(f"- (+{omitted_kinds} flere hændelsesarter afventer til næste tur)")
    return WakeupManifest(text=header + "\n" + "\n".join(bullets), covered=covered, **base)


def wakeup_digest(session_id: str | None) -> str | None:
    """Digest-teksten alene. Ren forberedelse — kvitterer aldrig."""
    manifest = prepare_wakeup(session_id)
    return manifest.text if manifest else None


def _record_delivery(
    manifest: WakeupManifest, *, position: int, attempt_id: str, run_id: str, round_key: str,
) -> None:
    """Afgrænset leveringslog (spec §4, «Delivery record»). Kun id'er og
    pseudonym for ejeren — aldrig tekst eller indhold."""
    scope, user, workspace, role = manifest.binding
    entry = {
        "manifest_id": manifest.manifest_id,
        "session_id": manifest.session_id,
        "scope": scope,
        "owner": sha256(user.encode()).hexdigest()[:8] if user else "",
        "workspace": workspace,
        "role": role,
        "run_id": run_id,
        "round": round_key,
        "attempt_id": attempt_id,
        "event_ids": sorted(manifest.covered)[-_MAX_LOGGED_EVENT_IDS:],
        "position": position,
        "stage": "response_complete",
        "at": datetime.now(UTC).isoformat(),
    }
    raw = load_json(_DELIVERY_LOG_KEY, [])
    log = list(raw) if isinstance(raw, list) else []
    log.append(entry)
    save_json(_DELIVERY_LOG_KEY, log[-_MAX_DELIVERY_LOG:])


def confirm_delivery(
    manifest: WakeupManifest | None,
    *,
    attempt_id: str = "",
    run_id: str = "",
    round_key: str = "",
) -> int | None:
    """Kvittér for netop dette manifest, når modelforsøget der bar det er
    afsluttet gyldigt. Returnerer mærket efter kvitteringen, ellers None.

    None betyder at intet blev kvitteret: intet manifest, allerede kvitteret,
    binding der ikke matcher den aktuelle kontekst, eller en eventbus der ikke
    kunne læses. Mærket rykker kun gennem hændelser der er gjort rede for
    (stille hændelser og det digesten dækkede); udeladte notable hændelser
    holder det tilbage, mens leverede hændelser bag hullet huskes.
    """
    if manifest is None:
        return None
    with _LOCK:
        if manifest.manifest_id in _CONFIRMED:
            return None
    if current_binding() != manifest.binding:
        logger.debug("session_wakeup: confirm afvist, bindingen matcher ikke konteksten")
        return None

    sid = manifest.session_id
    last_id = max(last_seen_event_id(sid), manifest.last_id)
    try:
        events = _fetch_since(last_id)
    except Exception as exc:
        logger.debug("session_wakeup: eventbus fetch failed on confirm: %s", exc)
        return None

    delivered = _load_delivered(sid) | set(manifest.covered)
    position = last_id
    for e in events:
        eid = _event_id(e)
        # Hul-reglen dækker også hændelser der opstod EFTER forberedelsen: en sen
        # notable hændelse er hverken dækket eller leveret og stopper derfor mærket.
        if _is_notable(str(e.get("kind", ""))) and eid not in delivered:
            break  # hul: forbliver ventende
        position = eid
    if position > last_id:
        mark_seen(sid, position)
    _save_delivered(sid, {i for i in delivered if i > position})
    _record_delivery(
        manifest, position=position, attempt_id=attempt_id, run_id=run_id, round_key=round_key,
    )
    with _LOCK:
        _CONFIRMED[manifest.manifest_id] = None
        while len(_CONFIRMED) > _MAX_CONFIRMED_REMEMBERED:
            _CONFIRMED.popitem(last=False)
    return position
