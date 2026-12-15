# core/services/proactivity_bridge.py
"""Proaktivitets-broen — samler initiativer og konkrete proaktive signaler til
Bjørn gennem en presence-bevidst contact-gate + delte caps. Hybrid: urgent-item straks, ellers
'mens du var væk'-digest, ellers observe-suppressed (synlig, ikke sendt). Live-governed via
kill-switch; fail-closed for afsendelse. Self-safe — kaster aldrig i cadence-hot-path."""
from __future__ import annotations

from typing import Any
from core.identity.samtale_scope import aktuel_samtale_workspace

_DIGEST_MAX = 5           # højst så mange normale items i én digest
_PRESENT_WINDOW_S = 900   # owner regnes "til stede" hvis synlig < 15 min siden
_AWAY_MIN_S = 3600        # digest kræver ≥1t fravær (urgent kræver ikke)
_URGENT_PRIORITIES = {"high", "critical"}
_URGENT_KINDS = {"critical_impulse"}
# Dedikeret session hvor proaktive spørgsmål persisteres som RIGTIGE chat-beskeder,
# så Bjørn kan se og svare på dem i companion — ikke kun en forsvindende notifikation.
_PROACTIVITY_SESSION_ID = "proactivity-bridge"
_PROACTIVITY_SESSION_TITLE = "Proaktive signaler"


def classify(candidate: dict[str, Any]) -> str:
    """'urgent' hvis høj/kritisk prioritet eller kritisk kind; ellers 'normal'. Ren."""
    if str(candidate.get("priority") or "").lower() in _URGENT_PRIORITIES:
        return "urgent"
    if str(candidate.get("kind") or "") in _URGENT_KINDS:
        return "urgent"
    return "normal"


def select(candidates: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Dedup på source_id, split i urgent/normal, sortér (urgent først/friskest), cap normal-listen."""
    seen: set[str] = set()
    urgent: list[dict[str, Any]] = []
    normal: list[dict[str, Any]] = []
    for c in candidates or []:
        sid = str(c.get("source_id") or "")
        if sid and sid in seen:
            continue
        if sid:
            seen.add(sid)
        (urgent if classify(c) == "urgent" else normal).append(c)
    normal.sort(key=lambda c: str(c.get("ts") or ""), reverse=True)
    return {"urgent": urgent, "normal": normal[:_DIGEST_MAX]}


def should_reach_owner(*, owner_present: bool, is_quiet: bool, sent_today: int, cap: int,
                       within_cooldown: bool, urgent: bool) -> tuple[bool, str]:
    """Ren contact-gate (kalderen injicerer signalerne). Rækkefølge = spam-værn:
    owner til stede → aldrig afbryd; quiet-hours blokerer normal (urgent må bryde); daily-cap;
    cooldown. Returnér (ok, reason) — reason bruges til observe ved suppression."""
    if owner_present:
        return (False, "owner_present")
    if is_quiet and not urgent:
        return (False, "quiet_hours")
    if sent_today >= cap:
        return (False, "daily_cap")
    if within_cooldown:
        return (False, "cooldown")
    return (True, "ok")


def build_urgent(item: dict[str, Any]) -> str:
    """Enkelt-item besked (urgent-gren)."""
    text = str(item.get("text") or "").strip()
    kind = str(item.get("kind") or "note")
    return f"💭 Jarvis ({kind}): {text}"


def build_digest(normal: list[dict[str, Any]]) -> str:
    """Sand, kildemærket fraværs-digest af normale items."""
    lines = ["Mens du var væk blev dette flagget:"]
    try:
        from core.services.thought_leak_guard import ligner_ikke_en_tanke
    except Exception:
        def ligner_ikke_en_tanke(_t: str) -> str:  # type: ignore[misc]
            return ""
    for c in (normal or [])[:_DIGEST_MAX]:
        text = str(c.get("text") or "").strip()
        # Andet lag med vilje: vaernet staar ved koeens indgang, men digesten er
        # det Bjoern faktisk laeser, og en post der er kommet ind ad en anden vej
        # (eller foer vaernet fandtes) maa ikke naa ud herfra.
        if text and not ligner_ikke_en_tanke(text):
            source = str(c.get("source") or "ukendt").strip() or "ukendt"
            kind = str(c.get("kind") or "signal").strip() or "signal"
            lines.append(f"  • [{source}/{kind}] {text}")
    if len(lines) == 1:
        return ""      # kun overskriften tilbage → send ingenting
    return "\n".join(lines)


def _norm_digest(text: str) -> str:
    """Normalisér digest til gentagelses-sammenligning (trim/lowercase/kollaps whitespace)."""
    return " ".join((text or "").strip().lower().split())


def _digest_is_repeat(text: str) -> bool:
    """True hvis digest-teksten ~= den sidst postede assistant-besked i proactivity-sessionen.

    Broen dedup'er på source_id INDEN for ét tik, men upstream-poster kan være
    statiske i dagevis. Denne gate stopper
    at sende/persistere en digest der er identisk med den forrige. Self-safe → False."""
    want = _norm_digest(text)
    if not want:
        return False
    try:
        from core.services.chat_sessions import recent_chat_session_messages
        # Samme session som beskeden VILLE lande i (8/9-2026). Da digesten
        # flyttede til hans sidst aktive samtale, kiggede dette vaern stadig i
        # den gamle dedikerede session — og et gentagelses-vaern der kigger det
        # forkerte sted er ikke et vaern.
        sid = _sidst_aktive_samtale() or _PROACTIVITY_SESSION_ID
        for m in reversed(recent_chat_session_messages(sid, limit=8)):
            if str(m.get("role")) == "assistant":
                return _norm_digest(str(m.get("content"))) == want
    except Exception:
        pass
    return False


# ── I/O layer ────────────────────────────────────────────────────────────
import logging as _logging
from datetime import UTC, datetime

logger = _logging.getLogger(__name__)
_KILL_SCOPE, _KILL_NAME = "autonomy", "proactivity_bridge"   # central_switches kill-switch


def _owner_uid() -> str:
    """Kanonisk owner-uid = owner-resolver'ens discord-id (samme som den virkende outreach-daemon
    bruger). settings.extra.owner_user_id er tom i praksis → brug owner_resolver."""
    try:
        from core.identity.owner_resolver import get_owner_discord_id
        uid = (get_owner_discord_id() or "").strip()
        if uid:
            return uid
    except Exception:
        pass
    try:
        from core.runtime.settings import load_settings
        return str(load_settings().extra.get("owner_user_id") or "").strip()
    except Exception:
        return ""


def _owner_presence(uid: str) -> tuple[bool, float]:
    """(present, away_seconds) fra ÆGTE owner-signaler — IKKE runs (som inkluderer autonome →
    den gamle outreach-bug). present = owner's app-enhed pinger aktivt. away = tid siden owner's
    SIDSTE user-turn-besked (role='user' i chat_messages — ikke assistant/tool/autonom)."""
    now = datetime.now(UTC)
    try:
        from core.services.notification_router import _app_device_live
        if uid and _app_device_live(uid):
            return (True, 0.0)
    except Exception:
        pass
    last_seen = None
    try:
        from core.runtime.db import connect
        ws = aktuel_samtale_workspace()
        if ws:
            with connect() as conn:
                row = conn.execute(
                    # LÆKKEN 26/9-2026 — se core/identity/samtale_scope.py.
                    "SELECT MAX(created_at) AS t FROM chat_messages "
                    "WHERE role='user' AND workspace_name = ?",
                    (ws,),
                ).fetchone()
            ts = row["t"] if row else None
            if ts:
                last_seen = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
                if last_seen.tzinfo is None:
                    last_seen = last_seen.replace(tzinfo=UTC)
    except Exception:
        last_seen = None
    if last_seen is None:
        return (False, float(_AWAY_MIN_S * 2))       # ukendt → antag væk (cooldown+cap værner mod spam)
    away = max(0.0, (now - last_seen).total_seconds())
    return (away < _PRESENT_WINDOW_S, away)


def collect_candidates() -> list[dict[str, Any]]:
    """Læs de EKSISTERENDE kilder (egress-frit, skriver intet). Self-safe → []."""
    out: list[dict[str, Any]] = []
    try:
        from core.services.initiative_queue import get_pending_initiatives
        for it in get_pending_initiatives() or []:
            out.append({"kind": "initiative", "text": str(it.get("focus") or "").strip(),
                        "priority": str(it.get("priority") or "medium"),
                        "source": "initiative_queue", "source_id": str(it.get("initiative_id") or ""),
                        "ts": str(it.get("detected_at") or "")})
    except Exception:
        pass
    # Redesign 4. sep 2026: den fælles kø for alt daemons vil sige Bjørn
    # (run_closure_gate, mail, wakeups, outreach, indre stemmer …).
    try:
        from core.services.proactive_candidates import bridge_candidates
        out.extend(bridge_candidates(_owner_uid()))
    except Exception:
        pass
    # Eksistentiel undren er privat hjerneindhold, ikke en fraværsnotifikation.
    # Den behandles i sin egen vurderingskæde og må aldrig blandes i digesten.
    return [c for c in out if c.get("text")]


def _route(uid: str, text: str, importance: str) -> dict[str, Any]:
    """Send direkte via den eksisterende notifikations-router (springer nudge-brønden over — broen
    ER beslutnings-laget) og LOG i action_routers delte cap-ledger. Self-safe.

    `outcome` foelger `delivered` (K4, 2026-09-22): den stod tidligere fast som
    "sent" uanset hvad routeren svarede, saa en `reach_out` der blev slaaet
    fra af `kanal_for()` blev bogfoert som leveret — den samme regression som
    slog reach_out helt fra, men usynlig i ledger'en, fordi ledger'en loej."""
    from core.services.notification_router import route_proactive_notification
    res = route_proactive_notification(uid, "reach_out", {"preview": text, "body": text}, importance)
    try:
        from core.services.action_router import _append_proactive
        leveret = bool(res.get("delivered"))
        _append_proactive({"at": datetime.now(UTC).isoformat(),
                           "outcome": "sent" if leveret else "skipped",
                           "reason": "proactivity_bridge" if leveret else str(res.get("channel") or "ikke leveret"),
                           "channel": str(res.get("channel") or ""),
                           "message": text[:240], "importance": importance, "source": "proactivity_bridge"})
    except Exception:
        pass
    return res


# Hvor gammel må den sidst aktive samtale være, før en proaktiv besked hellere
# skal ligge for sig selv? Et døgn: kommer han tilbage dagen efter, hører
# beskeden stadig til dér hvor han slap. Er der gået længere, ville den lande
# i en samtale han for længst har lukket.
_SIDST_AKTIV_MAKS_TIMER = 24


def _sidst_aktive_samtale() -> str:
    """Den senest rørte af HANS egne samtaler — ikke en baggrunds-session.

    Bjørn 8/9-2026: de proaktive spørgsmål «ligger i en session for sig selv så
    ser dem ikke rigtigt... de burde komme i den aktive og sidste aktive
    session». En besked skrevet TIL ham hører hjemme dér hvor han er.

    Autonome kørsler flyttes bevidst IKKE med: målt samme dag fyldte én af dem
    168 beskeder, hvoraf 155 var tool-resultater. De ville både drukne samtalen
    og æde hans prompt-kontekst. Deres RESULTAT når ham allerede gennem denne
    kanal; selve arbejdet bliver i sin egen session.

    Self-safe og fail-closed → tom streng.
    """
    try:
        from datetime import UTC, datetime, timedelta

        from core.identity.owner_resolver import owner_user_id
        from core.runtime.db_core import connect
        ejer = (owner_user_id() or "").strip()
        if not ejer:
            return ""
        graense = (datetime.now(UTC) - timedelta(hours=_SIDST_AKTIV_MAKS_TIMER)).isoformat()
        with connect() as conn:
            row = conn.execute(
                """SELECT session_id FROM chat_sessions
                   WHERE session_id LIKE 'chat-%'
                     AND owner_user_id = ?
                     AND updated_at > ?
                   ORDER BY updated_at DESC LIMIT 1""",
                (ejer, graense)).fetchone()
        return str(row["session_id"]) if row else ""
    except Exception as exc:
        logger.debug("proactivity_bridge: kunne ikke finde sidst aktive samtale: %s", exc)
        return ""


def _sikker_proactivity_silo(uid: str) -> str:
    """Den dedikerede proactivity-silo — men KUN hvis den beviseligt er hans.

    Siloen ligger uden for ``chat-%`` og kan derfor ikke rammes af
    ``_sidst_aktive_samtale``. Den bruges som fallback naar han ikke har skrevet
    i et doegn: hellere hans egen dedikerede samtale end at tabe beskeden.

    12/11-2026: siloen stod med TOM ``owner_user_id`` og var derfor et frit
    maal — den blev stempelt med ejeren i samme omgang. Nu kraeves stemplet
    eksplicit foer brug, saa en fremmed eller ejerloes silo aldrig kan bruges.
    Self-safe → tom streng.
    """
    try:
        from core.identity.session_access import ejerstempel_tilhoerer_bruger
        from core.runtime.db_core import connect

        with connect() as conn:
            row = conn.execute(
                "SELECT owner_user_id FROM chat_sessions WHERE session_id=?",
                (_PROACTIVITY_SESSION_ID,),
            ).fetchone()
        if not row:
            return ""
        ejer = str(row[0] or "").strip()
        if not ejer or not ejerstempel_tilhoerer_bruger(ejer, str(uid or "")):
            return ""
        return _PROACTIVITY_SESSION_ID
    except Exception as exc:
        logger.debug("proactivity_bridge: kunne ikke afgoere silo-ejer: %s", exc)
        return ""


def _persist_as_chat(uid: str, text: str) -> str:
    """Skriv beskeden som en RIGTIG chat-besked, så Bjørn kan se og SVARE på den
    — ikke kun en forsvindende notifikation.

    Lander i hans SIDST AKTIVE samtale når der er en ejerstemplet samtale fra
    det sidste døgn; ellers i hans egen dedikerede proactivity-silo, men kun når
    den beviseligt er stempelt med ham. Uden et sikkert match skrives intet.
    Self-safe; returnerer session_id ('' ved fejl eller manglende match)."""
    try:
        from core.services.notification_bridge import (
            delivery_succeeded,
            send_session_notification,
        )
        sid = _sidst_aktive_samtale()
        if not sid:
            sid = _sikker_proactivity_silo(uid)
        if not sid:
            return ""
        # 2/10-2026: gennem daemon-vagten. Foer skrev vi direkte, saa et
        # «Mens du var vaek taenkte jeg paa» kunne lande midt i en saetning —
        # seks gange paa tre doegn i Bjoerns arbejdssession. Sessionen vaelges
        # STADIG her (sidst aktive, ellers den dedikerede), saa flytningen
        # aendrer kun HVORNAAR beskeden lander, ikke hvor.
        # `push=False`: denne vej sendte ikke mobil-push foer.
        svar = send_session_notification(
            text,
            source="proactivity-bridge",
            session_id=sid,
            user_id=uid,
            workspace_name="default",
            push=False,
        )
        if not delivery_succeeded(svar):
            logger.warning("proactivity_bridge: levering afvist: %s", svar)
            return ""
        return sid
    except Exception:
        logger.warning("proactivity_bridge: kunne ikke levere initiativ", exc_info=True)
        return ""


def _mark_sent_items_acted(items: list[dict[str, Any]]) -> None:
    """Markér afsendte initiativer som acted, så de ikke sendes igen senere (før kun
    cap+cooldown beskyttede mod gentagelse). Self-safe — ukendte id'er returnerer False."""
    try:
        from core.services.proactive_candidates import mark as _pc_mark
        _pc_ids = [str(it.get("source_id") or "") for it in (items or [])
                   if str(it.get("source") or "") == "proactive_candidates" and it.get("source_id")]
        if _pc_ids:
            _pc_mark(_pc_ids, "surfaced")
    except Exception:
        pass
    for it in items or []:
        if str(it.get("source") or "") != "initiative_queue":
            continue
        iid = str(it.get("source_id") or "")
        if not iid:
            continue
        try:
            from core.services.initiative_queue import mark_acted
            mark_acted(iid, action_summary="surfaced via proactivity_bridge")
        except Exception:
            pass


def _observe(nerve: str, meta: dict[str, Any]) -> None:
    try:
        from core.services.central_core import central
        central().observe({"cluster": "proactivity", "nerve": nerve, **meta})
    except Exception:
        pass


def run_proactivity_bridge_tick(*, trigger: str = "cadence", last_visible_at: str = "") -> dict[str, object]:
    """Cadence run_fn. Hybrid: urgent straks / ellers digest / ellers observe suppressed.
    Fail-CLOSED for afsendelse (kill-switch-fejl → suppress). Self-safe."""
    try:
        from core.services import central_switches
        enabled = central_switches.is_enabled(_KILL_SCOPE, _KILL_NAME)
    except Exception:
        _observe("bridge_suppressed", {"reason": "switch_read_error"})
        return {"status": "ok", "action": "suppressed", "reason": "switch_read_error"}
    if not enabled:
        _observe("bridge_suppressed", {"reason": "disabled"})
        return {"status": "ok", "action": "suppressed", "reason": "disabled"}
    try:
        uid = _owner_uid()
        if not uid:
            _observe("bridge_suppressed", {"reason": "no_owner_uid"})
            return {"status": "ok", "action": "suppressed", "reason": "no_owner_uid"}
        sel = select(collect_candidates())
        if not sel["urgent"] and not sel["normal"]:
            _observe("bridge_suppressed", {"reason": "no_candidates"})
            return {"status": "ok", "action": "suppressed", "reason": "no_candidates"}
        present, away = _owner_presence(uid)
        from core.services.action_router import (_proactive_messages_today, _within_cooldown,
                                                 _max_proactive_per_day)
        sent_today, cap, cooldown = _proactive_messages_today(), _max_proactive_per_day(), _within_cooldown()
        try:
            from core.services.notification_router import is_quiet_hours, get_preferences
            is_quiet = is_quiet_hours(get_preferences(uid))
        except Exception as exc:
            # Fail-closed: kan quiet-hours ikke læses, behandles det som quiet, så
            # normal-digesten udskydes frem for at bryde natten. Urgent bryder
            # stadig igennem (should_reach_owner) — samme undtagelse som ellers.
            is_quiet = True
            _observe("bridge_quiet_read_failed", {"error": str(exc)[:120]})
        if sel["urgent"]:
            ok, reason = should_reach_owner(owner_present=present, is_quiet=is_quiet, sent_today=sent_today,
                                            cap=cap, within_cooldown=cooldown, urgent=True)
            if ok:
                item = sel["urgent"][0]
                text = build_urgent(item)
                res = _route(uid, text, "high")
                sid = _persist_as_chat(uid, text)
                if not (bool(res.get("delivered")) or sid):
                    _observe("bridge_delivery_failed", {"kind": "urgent", "source_id": item.get("source_id")})
                    return {"status": "ok", "action": "delivery_failed"}
                _mark_sent_items_acted([item])
                _observe("bridge_surfaced", {"kind": "urgent", "delivered": bool(res.get("delivered")),
                                             "persisted": bool(sid), "source_id": item.get("source_id")})
                return {"status": "ok", "action": "surfaced_urgent"}
            _observe("bridge_suppressed", {"reason": reason, "branch": "urgent"})
        if sel["normal"] and away >= _AWAY_MIN_S:
            ok, reason = should_reach_owner(owner_present=present, is_quiet=is_quiet, sent_today=sent_today,
                                            cap=cap, within_cooldown=cooldown, urgent=False)
            if ok:
                text = build_digest(sel["normal"])
                if _digest_is_repeat(text):
                    _observe("bridge_suppressed", {"reason": "duplicate_digest", "branch": "digest"})
                    return {"status": "ok", "action": "suppressed", "reason": "duplicate_digest"}
                res = _route(uid, text, "normal")
                sid = _persist_as_chat(uid, text)
                if not (bool(res.get("delivered")) or sid):
                    # Begge veje fejlede: kandidaterne forbliver åbne til næste tick.
                    _observe("bridge_delivery_failed", {"kind": "digest", "n": len(sel["normal"])})
                    return {"status": "ok", "action": "delivery_failed"}
                _mark_sent_items_acted(sel["normal"])
                _observe("bridge_surfaced", {"kind": "digest", "n": len(sel["normal"]),
                                             "delivered": bool(res.get("delivered")),
                                             "persisted": bool(sid)})
                return {"status": "ok", "action": "surfaced_digest"}
            _observe("bridge_suppressed", {"reason": reason, "branch": "digest"})
            return {"status": "ok", "action": "suppressed", "reason": reason}
        _observe("bridge_suppressed", {"reason": "not_away_enough" if sel["normal"] else "urgent_gated",
                                       "away_s": int(away)})
        return {"status": "ok", "action": "suppressed"}
    except Exception as exc:
        logger.debug("proactivity_bridge tick failed: %s", exc)
        _observe("bridge_error", {"error": str(exc)[:160]})
        return {"status": "error"}


def register_proactivity_bridge_producer() -> None:
    """Registrér broen som cadence-producer (~10 min, visible_grace 15 min)."""
    from core.services.internal_cadence import ProducerSpec, register_producer
    register_producer(ProducerSpec(name="proactivity_bridge", cooldown_minutes=10,
                                   visible_grace_minutes=15, run_fn=run_proactivity_bridge_tick, priority=12))


def build_proactivity_bridge_surface() -> dict[str, Any]:
    """Read-only surface til /central/proactivity + jc. Self-safe."""
    try:
        from core.services import central_switches
        enabled = central_switches.is_enabled(_KILL_SCOPE, _KILL_NAME)
    except Exception:
        enabled = None
    try:
        sel = select(collect_candidates())
        return {"status": "ok", "enabled": enabled,
                "pending_urgent": len(sel["urgent"]), "pending_normal": len(sel["normal"]),
                "candidates": (sel["urgent"] + sel["normal"])[:8]}
    except Exception:
        return {"status": "unavailable", "enabled": enabled}
