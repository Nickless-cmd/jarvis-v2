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

from core.runtime.state_store import load_json, med_laas, save_json_strict

logger = logging.getLogger(__name__)

_STATE_KEY = "session_wakeup_marks"
_DELIVERED_KEY = "session_wakeup_delivered"
_DELIVERY_LOG_KEY = "session_wakeup_deliveries"
_GENERATION_KEY = "session_wakeup_generation"
_COMMIT_LOCK = "session_wakeup"  # fil-lås pr. commit: api- og runtime-processen deler filerne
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
    # Sessionens skriver-generation da manifestet blev bygget. En ældre generation
    # er en gammel skriver og afvises ved commit (spec §3: «old writer rejected»).
    generation: int = 0
    # Kildens id-sekvens blev nulstillet (fx restore af en ældre snapshot): mærket
    # stod over alle nye id'er. Manifestet er bygget på en frisk sekvens, og dets
    # commit ERSTATTER mærket frem for at tage max.
    reset: bool = False
    # Første id (inklusiv) i det vindue forberedelsen læste, når den ikke havde et mærke at læse fra (første tur eller
    # nulstilling). Kvitteringen skal scanne FREM fra den, ikke vælge et nyt «seneste 30»: ellers kan en udeladt notabel
    # hændelse falde ud af vinduet mens modellen svarer, og mærket rykker forbi den uden at den er leveret. 0 = intet vindue.
    window_start: int = 0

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
    # Strikt: en skrivning der fejler må ikke ligne en kvittering (spec §3, «storage
    # cannot commit»). Self-safe `save_json` ville sluge fejlen og lade mærket stå.
    save_json_strict(_STATE_KEY, marks)


def _load_generation(sid: str) -> int:
    raw = load_json(_GENERATION_KEY, {})
    try:
        return int(raw.get(sid, 0)) if isinstance(raw, dict) else 0
    except (TypeError, ValueError):  # ødelagt generation læses som 0: den ældste, aldrig en nyere
        return 0


def _save_generation(sid: str, generation: int) -> None:
    raw = load_json(_GENERATION_KEY, {})
    raw = dict(raw) if isinstance(raw, dict) else {}
    raw[sid] = int(generation)
    save_json_strict(_GENERATION_KEY, raw)


def _newest_event_id() -> int | None:
    """Højeste id kilden har lige nu, eller None (tom/ulæselig kilde)."""
    from core.eventbus.bus import event_bus

    try:
        newest = event_bus.recent(limit=1)
    except Exception as exc:
        logger.debug("session_wakeup: newest-id fetch failed: %s", exc)
        return None
    return _event_id(newest[0]) if newest else None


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
    save_json_strict(_DELIVERED_KEY, raw)


def _format_event(ev: dict[str, Any]) -> str:
    kind = str(ev.get("kind", "?"))
    subject = _group_key(ev)[1]
    if subject:
        kind = f"{kind} ({subject})"  # to emner af samme type skal kunne skelnes i teksten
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


# Payload-felter der kan bære hvad en hændelse handler OM, i prioriteret rækkefølge.
# En producent uden nogen af dem grupperes efter type alene (som før). Listen er en
# antagelse om producenternes feltnavne, ikke en kontrakt.
_SUBJECT_KEYS = (
    "subject", "incident_id", "approval_id", "component", "service",
    "channel", "tool", "target", "name", "run_id",
)


def _group_key(ev: dict[str, Any]) -> tuple[str, str]:
    payload = ev.get("payload")
    subject = ""
    if isinstance(payload, dict):
        for key in _SUBJECT_KEYS:
            val = payload.get(key)
            if val:
                subject = str(val)[:60]
                break
    return (str(ev.get("kind", "")), subject)


def _fetch_since(last_id: int, window_start: int = 0) -> list[dict[str, Any]]:
    from core.eventbus.bus import event_bus

    if last_id > 0:
        recent = event_bus.recent_since_id(last_id, limit=_LOOKBACK_LIMIT)
    elif window_start > 0:
        # Kvitteringen genlæser forberedelsens eget vindue og alt efter det, så intet bliver stående bag mærket.
        recent = event_bus.recent_since_id(window_start - 1, limit=_LOOKBACK_LIMIT)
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
    generation = _load_generation(sid)
    reset = False
    try:
        events = _fetch_since(last_id)
        if last_id > 0 and not events:
            # Et mærke over kildens højeste id kan ikke være sket ved at se hændelser:
            # sekvensen er nulstillet (restore af en ældre snapshot, genskabt tabel).
            # Uden dette ville digesten tie for altid, mens alt ser roligt ud.
            newest = _newest_event_id()
            if newest is not None and newest < last_id:
                reset, generation, last_id = True, generation + 1, 0
                events = _fetch_since(0)
    except Exception as exc:
        logger.debug("session_wakeup: eventbus fetch failed: %s", exc)
        return None

    delivered = set() if reset else _load_delivered(sid)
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
        "generation": generation,
        "reset": reset,
        "window_start": min(_event_id(e) for e in events) if last_id == 0 and events else 0,
    }

    if not notable:
        if scanned_to > last_id or delivered:
            return WakeupManifest(text=None, **base)
        return None

    # Newest first. 2026-06-22 (Jarvis' review): collapse repeated identical
    # events into ONE line with a count — "cheap_lane_provider_failed ×5" —
    # instead of five near-identical bullets. It's telemetry, not five events.
    #
    # Continuity-v1 R1: grupperet pr. TYPE OG EMNE. To `incident.opened` for forskellige
    # emner blev før til én linje («B ×2»); det skjuler at der er to hændelser.
    notable_sorted = sorted(notable, key=_event_id, reverse=True)
    group_counts = Counter(_group_key(e) for e in notable_sorted)
    shown_groups: set[tuple[str, str]] = set()
    bullets: list[str] = []
    for e in notable_sorted:
        g = _group_key(e)
        if g in shown_groups:
            continue
        if len(bullets) >= _MAX_DIGEST_EVENTS:
            break
        shown_groups.add(g)
        line = _format_event(e)
        if group_counts[g] > 1:
            line = f"{line} (×{group_counts[g]})"
        bullets.append(line)

    covered = frozenset(_event_id(e) for e in notable if _group_key(e) in shown_groups)
    omitted_groups = len(group_counts) - len(shown_groups)
    header = (
        "Siden vi sidst snakkede er disse hændelser sket i baggrunden "
        "(nævn dem kun hvis relevant for nu):"
    )
    if omitted_groups > 0:
        bullets.append(f"- (+{omitted_groups} flere hændelsesgrupper afventer til næste tur)")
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
    save_json_strict(_DELIVERY_LOG_KEY, log[-_MAX_DELIVERY_LOG:])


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
    binding der ikke matcher den aktuelle kontekst, en GAMMEL skriver (manifestets
    generation er overhalet af en nulstilling), en eventbus der ikke kunne læses
    eller en lagring der ikke kunne commit'es. Mærket rykker kun gennem hændelser
    der er gjort rede for (stille hændelser og det digesten dækkede); udeladte
    notable hændelser holder det tilbage, mens leverede hændelser bag hullet
    huskes. Hele commit'en kører under fil-lås, fordi api- og runtime-processen
    deler filerne og hver gemning skriver hele filen.
    """
    if manifest is None:
        return None
    with _LOCK:
        if manifest.manifest_id in _CONFIRMED:
            return None
    if current_binding() != manifest.binding:
        logger.debug("session_wakeup: confirm afvist, bindingen matcher ikke konteksten")
        return None

    try:
        with med_laas(_COMMIT_LOCK):
            position = _commit_locked(
                manifest, attempt_id=attempt_id, run_id=run_id, round_key=round_key,
            )
    except Exception as exc:
        # Intet er kvitteret hvis lagringen ikke kunne commit'es: næste forsøg
        # bærer samme hændelser igen. En gentagelse koster intet; et tabt mærke gør.
        logger.warning("session_wakeup: commit fejlede for %s: %s", manifest.session_id, exc)
        return None
    if position is None:
        return None
    with _LOCK:
        _CONFIRMED[manifest.manifest_id] = None
        while len(_CONFIRMED) > _MAX_CONFIRMED_REMEMBERED:
            _CONFIRMED.popitem(last=False)
    return position


def _commit_locked(
    manifest: WakeupManifest, *, attempt_id: str, run_id: str, round_key: str,
) -> int | None:
    """Selve commit'en. Kaldes KUN under ``_COMMIT_LOCK``.

    Skriverækkefølgen er valgt så et nedbrud midt i kan genoprettes: generationen
    først (en nulstilling opdages ellers igen og lander på samme resultat), derefter
    de leverede id'er, så mærket, og leveringsloggen sidst."""
    sid = manifest.session_id
    stored_generation = _load_generation(sid)
    is_reset_commit = manifest.reset and manifest.generation == stored_generation + 1
    if manifest.generation != stored_generation and not is_reset_commit:
        logger.info(
            "session_wakeup: gammel skriver afvist for %s (manifest g%s, lager g%s)",
            sid, manifest.generation, stored_generation,
        )
        return None

    # En nulstilling erstatter mærket; ellers kan det kun rykke fremad. Har en anden
    # arbejder allerede committet samme nulstilling, er generationerne ens, og dette
    # manifest er bygget på den friske sekvens: mærket læses som det er.
    last_id = 0 if is_reset_commit else max(last_seen_event_id(sid), manifest.last_id)
    try:
        events = _fetch_since(last_id, manifest.window_start)
    except Exception as exc:
        logger.debug("session_wakeup: eventbus fetch failed on confirm: %s", exc)
        return None

    base_delivered = set() if is_reset_commit else _load_delivered(sid)
    delivered = base_delivered | set(manifest.covered)
    # Uden mærke starter mærket ved forberedelsens vindue (det der lå FØR vinduet blev bevidst ikke vist ved første tur). Så en
    # udeladt notabel hændelse i vinduet ligger efter mærket og bliver fundet af næste forberedelse, i stedet for at falde ud
    # af «seneste 30» når mærket står på 0.
    position = last_id if last_id > 0 else max(0, manifest.window_start - 1)
    for e in events:
        eid = _event_id(e)
        # Hul-reglen dækker også hændelser der opstod EFTER forberedelsen: en sen
        # notable hændelse er hverken dækket eller leveret og stopper derfor mærket.
        if _is_notable(str(e.get("kind", ""))) and eid not in delivered:
            break  # hul: forbliver ventende
        position = eid

    if is_reset_commit:
        _save_generation(sid, manifest.generation)
    _save_delivered(sid, {i for i in delivered if i > position})
    if is_reset_commit:
        marks = _load_marks()
        marks[sid] = position
        _save_marks(marks)
    elif position > last_id:
        mark_seen(sid, position)
    _record_delivery(
        manifest, position=position, attempt_id=attempt_id, run_id=run_id, round_key=round_key,
    )
    return position
