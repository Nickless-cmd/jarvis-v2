"""Unified proactive notification routing (spec docs/specs/2026-06-20-...).

ÉT indgangspunkt — `route_proactive_notification()` — som ALLE proaktive kilder
(reach_out, central_flag, membrane_breach, infra_security, keymaker_key_earned,
moltbook_mention, team-invites, wakeups) kalder i stedet for hver sin
hardcodede sti. Lag-ansvar:

  notification_router  =  POLICY (per-bruger-præference, quiet hours, kanal-resolve,
                           fallback) + MEKANIK (device-aware levering + eskalering,
                           inlined fra det tidligere proactive_router i Phase 5)
                           + FEED (opgave "routeren-foeder", 2026-09-22): laegger
                           selv en raekke i notifikations-feeden for enhver slags
                           den leverer, medmindre kalderen (notifikations_emittere)
                           allerede har lagt den selv — se `route_proactive_
                           notification()`s `feed`-parameter.
  push_dispatcher / desktop_notifications / gateways  =  lavniveau-transport

Kanalværdier: auto | mobile | desktop | push | discord | telegram.

`briefing`/`reminder`/`initiative` er IKKE rigtige kilder — der findes ingen
afsender for dem nogen steder i repoet (se docs/superpowers/specs/2026-09-21-
notifikations-feed-design.md). De naevnes ikke ovenfor, i modsaetning til en
tidligere version af denne docstring.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone

from core.runtime.db import connect

_log = logging.getLogger(__name__)

VALID_CHANNELS = {"auto", "mobile", "desktop", "push", "discord", "telegram"}
# Kolonner i notification_preferences der er per-type-overrides:
_TYPE_KEYS = ("briefing", "reminder", "reach_out", "team_invite", "wakeup")
_PREF_KEYS = ("global", *_TYPE_KEYS, "quiet_start", "quiet_end")


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ── Preferences CRUD ───────────────────────────────────────────────────────────
def get_preferences(user_id: str) -> dict:
    """Returnér brugerens præferencer (defaults hvis ingen række)."""
    uid = (user_id or "").strip()
    with connect() as conn:
        r = conn.execute(
            "SELECT pref_global, briefing, reminder, reach_out, team_invite, wakeup, "
            "quiet_start, quiet_end FROM notification_preferences WHERE user_id = ?",
            (uid,),
        ).fetchone()
    if not r:
        return {"global": "auto", "briefing": None, "reminder": None, "reach_out": None,
                "team_invite": None, "wakeup": None, "quiet_start": "23:00", "quiet_end": "07:00"}
    return {"global": r[0], "briefing": r[1], "reminder": r[2], "reach_out": r[3],
            "team_invite": r[4], "wakeup": r[5], "quiet_start": r[6], "quiet_end": r[7]}


def set_preferences(user_id: str, **kwargs) -> dict:
    """Upsert. Kun kendte nøgler ('global' + per-type + quiet_start/end). Validerer
    kanalværdier. Returnerer den nye fulde præference."""
    uid = (user_id or "").strip()
    cur = get_preferences(uid)
    for k in _PREF_KEYS:
        if k in kwargs and kwargs[k] is not None:
            v = str(kwargs[k]).strip()
            if k in ("global", *_TYPE_KEYS) and v and v not in VALID_CHANNELS:
                raise ValueError(f"ugyldig kanal '{v}' for '{k}' (skal være {sorted(VALID_CHANNELS)})")
            cur[k] = v
    with connect() as conn:
        conn.execute(
            "INSERT INTO notification_preferences "
            "(user_id, pref_global, briefing, reminder, reach_out, team_invite, wakeup, "
            " quiet_start, quiet_end, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET pref_global=excluded.pref_global, "
            "briefing=excluded.briefing, reminder=excluded.reminder, reach_out=excluded.reach_out, "
            "team_invite=excluded.team_invite, wakeup=excluded.wakeup, "
            "quiet_start=excluded.quiet_start, quiet_end=excluded.quiet_end, "
            "updated_at=excluded.updated_at",
            (uid, cur["global"], cur["briefing"], cur["reminder"], cur["reach_out"],
             cur["team_invite"], cur["wakeup"], cur["quiet_start"], cur["quiet_end"], _now_iso()),
        )
    return cur


# ── Pure policy-logik (let at teste) ───────────────────────────────────────────
def resolve_channel(prefs: dict, notification_type: str) -> str:
    """Prioritet: type-specifik override → global → 'auto'."""
    t = (notification_type or "").strip()
    if t in _TYPE_KEYS and prefs.get(t):
        return prefs[t]
    return prefs.get("global") or "auto"


def is_quiet_hours(prefs: dict, now_hm: str | None = None) -> bool:
    """Er vi i quiet hours? now_hm = 'HH:MM' (server-lokal hvis None). Håndterer
    midnats-wrap (fx 23:00–07:00). start==end → ingen quiet hours."""
    start = (prefs.get("quiet_start") or "23:00").strip()
    end = (prefs.get("quiet_end") or "07:00").strip()
    if start == end:
        return False
    now = now_hm or datetime.now().strftime("%H:%M")
    if start < end:
        return start <= now < end
    return now >= start or now < end  # wrapper over midnat


# ── Quiet-hours-kø ─────────────────────────────────────────────────────────────
def _next_delivery_iso(deliver_after_hm: str, *, now: datetime | None = None) -> str:
    """Næste lokale forekomst af ``HH:MM`` som fuldt UTC-tidsstempel."""
    local_now = now or datetime.now().astimezone()
    if local_now.tzinfo is None:
        local_now = local_now.astimezone()
    try:
        hour, minute = (int(part) for part in str(deliver_after_hm).split(":", 1))
        target = local_now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    except (TypeError, ValueError):
        target = local_now
    if target <= local_now:
        target += timedelta(days=1)
    return target.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _enqueue_delayed(user_id: str, ntype: str, payload: dict, importance: str,
                     deliver_after_hm: str) -> None:
    """Gem en notifikation til næste forekomst af quiet_end."""
    with connect() as conn:
        conn.execute(
            "INSERT INTO delayed_notifications "
            "(user_id, notif_type, payload_json, importance, deliver_after, created_at, delivered) "
            "VALUES (?,?,?,?,?,?,0)",
            (user_id, ntype, json.dumps(payload, ensure_ascii=False), importance,
             _next_delivery_iso(deliver_after_hm), _now_iso()),
        )


# Hvor længe en udskudt notifikation er værd at levere. Alt ældre er ikke
# "forsinket", det er forældet: en "brute_force BLOKERET af pfSense" fra juli
# er ikke en nyhed i september, og et godkendelses-kort der ikke blev set mens
# handlingen skete, kan ikke besvares bagefter. Målt 23/9-2026: 1.542 rækker,
# 0 leveret, ældste 2. juli — hele køen var forældet gæld, og uden denne
# grænse ville den FØRSTE tømning fyre dem alle på én gang.
_LEVETID_TIMER: dict[str, int] = {"approval": 2}
_LEVETID_TIMER_DEFAULT = 24

# Batch: hvor mange BRUGER-DIGESTS der maksimalt leveres pr. kald. Alle en
# brugers forfaldne rækker samles i én digest, så heartbeat-kadencen ikke
# spreder den samme nats kø ud som en byge over mange polls.
_MAX_PR_RUN = 5
_DIGEST_LINES = 6


def _alder_timer(created_at: str | None, nu: datetime) -> float | None:
    """Timer siden rækken blev lagt i kø. None hvis tidspunktet er ulæseligt —
    så behandler vi den som frisk (lever den) frem for at kassere noget vi ikke
    kan bedømme."""
    if not created_at:
        return None
    try:
        t = datetime.strptime(str(created_at), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:  # ulaeseligt tidsstempel → "frisk" (se docstring); intet at logge, intet gik tabt
        return None
    return (nu - t).total_seconds() / 3600.0


def _effective_now(now_hm: str | None) -> datetime:
    local_now = datetime.now().astimezone()
    if not now_hm:
        return local_now
    try:
        hour, minute = (int(part) for part in str(now_hm).split(":", 1))
        return local_now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    except (TypeError, ValueError):  # Ugyldig test/legacy-tid falder sikkert tilbage til nu.
        return local_now


def _delivery_due(deliver_after: str, *, now_local: datetime) -> bool:
    value = str(deliver_after or "").strip()
    if not value:
        return True
    try:
        target = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        # Bagudkompatibilitet for de gamle rækker, der kun bar HH:MM. Nye
        # rækker tager altid ISO-vejen og har derfor ingen cross-midnight-fejl.
        return now_local.strftime("%H:%M") >= value
    if target.tzinfo is None:
        target = target.replace(tzinfo=timezone.utc)
    return now_local.astimezone(timezone.utc) >= target.astimezone(timezone.utc)


def _digest_line(ntype: str, payload: dict) -> str:
    title = str(payload.get("title") or "").strip()
    text = (str(payload.get("preview") or "").strip()
            or str(payload.get("body") or "").strip()
            or str(payload.get("message") or "").strip()
            or str(payload.get("text") or "").strip())
    label = title or str(ntype).removeprefix("msg:").replace("_", " ") or "Hændelse"
    if title and text:
        line = f"{title}: {text}"
    else:
        line = text or label
    return " ".join(line.split())[:220]


def _quiet_digest(rows: list[tuple]) -> dict:
    lines: list[str] = []
    for row in rows[:_DIGEST_LINES]:
        try:
            payload = json.loads(row[3])
        except (TypeError, ValueError):
            payload = {}
        lines.append(f"• {_digest_line(str(row[2]), payload)}")
    remaining = len(rows) - len(lines)
    if remaining > 0:
        lines.append(f"• +{remaining} flere")
    return {
        "kind": "quiet_digest",
        "title": f"{len(rows)} hændelser i nat",
        "body": "\n".join(lines),
        "preview": "\n".join(lines),
        "count": len(rows),
    }


def _mark_delivered(ids: list[int], delivered_at: str) -> None:
    with connect() as conn:
        conn.executemany(
            "UPDATE delayed_notifications SET delivered = 1, delivered_at = ? WHERE id = ?",
            [(delivered_at, rid) for rid in ids],
        )


def fire_due_delayed(now_hm: str | None = None, *, max_per_run: int = _MAX_PR_RUN) -> dict:
    """Lever forfaldne udskudte notifikationer (kaldes af heartbeat-poll'en).

    Returnerer {"leveret": rækker, "digests": notifikationer,
    "foraeldet": rækker, "tilbage": rækker}.

    23/9-2026: funktionen havde NUL kaldere uden for tests, så alt der ramte
    quiet hours blev spist i stilhed (1.542 rækker, 0 leveret). Den er nu
    hooket i `poll_heartbeat_schedule`. Tre værn følger med, fordi en kø der
    har stået i månedsvis ikke må tømmes naivt:

    - **Forældelse**: rækker over deres levetid (`_LEVETID_TIMER`, 24t —
      `approval` kun 2t) markeres `delivered = 2` ("forældet, bevidst ikke
      leveret") i stedet for at fyre. 1 = leveret, 0 = venter; ingen anden
      læser rører 2-tallet.
    - **Digest-batch** (`max_per_run`): højst så mange bruger-digests pr. kald;
      alle samme brugers forfaldne rækker samles i én notifikation.
    - **Eget tidspunkt**: en række fyrer ikke før sin egen `deliver_after`.
    """
    now_local = _effective_now(now_hm)
    now = now_local.strftime("%H:%M")
    nu_dt = now_local.astimezone(timezone.utc)
    leveret = 0
    digests = 0
    foraeldede_ids: list[int] = []
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, user_id, notif_type, payload_json, importance, deliver_after, created_at "
            "FROM delayed_notifications WHERE delivered = 0 ORDER BY id ASC",
        ).fetchall()
    tilbage = len(rows)
    due_by_user: dict[str, list[tuple]] = {}
    for row in rows:
        rid, uid, ntype, pj, imp, deliver_after, created_at = row
        if (_alder_timer(created_at, nu_dt) or 0.0) > _LEVETID_TIMER.get(
                str(ntype), _LEVETID_TIMER_DEFAULT):
            foraeldede_ids.append(rid)
            tilbage -= 1
            continue
        prefs = get_preferences(uid)
        if is_quiet_hours(prefs, now):
            continue  # stadig stille — vent
        if not _delivery_due(str(deliver_after or ""), now_local=now_local):
            continue  # rækkens eget tidspunkt ikke nået endnu
        due_by_user.setdefault(str(uid), []).append(tuple(row))

    for uid, due_rows in list(due_by_user.items())[:max(0, max_per_run)]:
        payload = _quiet_digest(due_rows)
        importance = "high" if any(str(row[4]) in {"high", "critical"} for row in due_rows) else "normal"
        route_proactive_notification(
            uid, "quiet_digest", payload, importance=importance, _skip_quiet=True, feed=False)
        ids = [int(row[0]) for row in due_rows]
        _mark_delivered(ids, _now_iso())
        leveret += len(ids)
        digests += 1
        tilbage -= len(ids)
    # Forældelsen skrives i ÉT hug: en kø der har stået i månedsvis kan rumme
    # tusindvis af rækker (målt 23/9: 1.539), og én forbindelse pr. række i en
    # heartbeat-poll der kører hvert 30s er spild. Værdien 2 = "forældet,
    # bevidst ikke leveret" (1 = leveret, 0 = venter).
    if foraeldede_ids:
        with connect() as conn:
            conn.executemany("UPDATE delayed_notifications SET delivered = 2 WHERE id = ?",
                             [(rid,) for rid in foraeldede_ids])
    return {"leveret": leveret, "digests": digests,
            "foraeldet": len(foraeldede_ids), "tilbage": tilbage}


# ── Levering (mekanik — delegerer til eksisterende primitiver) ─────────────────
def _deliver_ntfy(payload: dict) -> bool:
    try:
        from core.services.ntfy_gateway import send_notification
        send_notification(payload.get("preview") or payload.get("body") or "Jarvis",
                          title=payload.get("title"))
        return True
    except Exception:
        return False


def _deliver_to_channel(uid: str, channel: str, payload: dict, ntype: str) -> bool:
    """Lever til én konkret kanal. Returnerer True ved succes."""
    kind = payload.get("kind") or ntype
    try:
        if channel in ("auto",):
            # Web-abonnementer er ikke i device-rangeringen (en browser kan
            # ikke melde presence som en app), så de skal have beskeden uanset
            # hvilken enhed rangeringen vælger — samme politik som
            # `_route_or_blast` (push_dispatcher.py), der kalder `_push_to_web`
            # FØR routing. Uden dette kald nåede feed-stien ALDRIG web-push:
            # målt 7/11 var der 43 `run_done` i feeden og 4 `push.web_sent`,
            # alle fra rutine-stien — og nul `push.web_skipped`, hvilket
            # beviser at funktionen aldrig blev kaldt, ikke at abonnementerne
            # manglede (alle tre brugere havde et, målt samme dag).
            from core.services import push_dispatcher as pd
            pd._push_to_web(uid, {**payload, "kind": kind})
            route_device_aware(uid, payload, kind)  # inlined device-aware (Phase 5)
            return True
        if channel in ("mobile", "push"):
            from core.services import push_dispatcher as pd
            # Returværdien blev ignoreret her også — en kanal der IKKE nåede
            # frem meldte succes, og eskaleringen til næste enhed skete
            # derfor aldrig. Nu bæres det ægte svar videre.
            #
            # Web-abonnementer er ikke i device-rangeringen (en browser kan
            # ikke melde presence som en app), så de skal have beskeden
            # UANSET om FCM nåede frem — samme politik som `_route_or_blast`.
            # Uden dette kald nåede feed-stien ALDRIG web-push: målt 7/11 var
            # der 43 `run_done` i feeden og 4 `push.web_sent`, alle fra
            # rutine-stien. Nul `push.web_skipped`/`push.web_failed` beviste
            # at funktionen aldrig blev kaldt — ikke at brugerne manglede
            # abonnementer (alle tre havde et, målt samme dag).
            med_kind = {**payload, "kind": kind}
            fcm_ok = bool(pd._push_to_user(uid, med_kind))
            web_ok = bool(pd._push_to_web(uid, med_kind))
            return fcm_ok or web_ok
        if channel == "desktop":
            from core.services import desktop_notifications as dn
            dn.enqueue(uid, {"kind": kind, "title": payload.get("title", "Jarvis"),
                             "body": payload.get("preview") or payload.get("body", ""),
                             "session_id": payload.get("session_id", "")})
            return True
        if channel == "discord":
            from core.services.discord_gateway import send_dm_to_user
            r = send_dm_to_user(uid, payload.get("preview") or payload.get("body") or "Jarvis")
            return bool(isinstance(r, dict) and r.get("ok", True))
        if channel == "telegram":
            from core.services.telegram_gateway import send_message  # type: ignore
            return bool(send_message(uid, payload.get("preview") or payload.get("body") or "Jarvis"))
    except Exception as e:
        _log.warning("notification_router: levering til %s fejlede: %s", channel, e)
    return False


# ── Feed-fødsel (opgave "routeren-foeder", 2026-09-22) ──────────────────────
# Denne docstring kaldte routeren "ÉT indgangspunkt — som ALLE proaktive
# kilder kalder" længe før det var sandt for notifikations-FEEDEN: seks
# rigtige slags (reach_out, central_flag, membrane_breach, infra_security,
# keymaker_key_earned, moltbook_mention) gik allerede herigennem til push,
# men ingen af dem lagde en række i feeden. Fra nu af gør denne funktion
# netop det — for ENHVER slags, ikke kun de seks, saa det naeste nogen
# tilfoejer foder feeden af sig selv uden at nogen skal huske det.
#
# Fald-tilbage-titel pr. slags, kun brugt naar payloaden selv ikke satte en
# (fx `autonomous_outreach_daemon` sender `title=None`, og `moltbook_mention`
# har aldrig haft en title-noegle). NAVN i NotifikationsValg.tsx er
# BRUGERENS ord for slags'en i indstillinger; denne er FEED-raekkens egen
# titel naar payloaden intet siger — de to noedvendigvis overlapper i
# betydning, men lever hver sit sted.
_FEED_TITEL_FALDBACK: dict[str, str] = {
    "reach_out": "Jarvis tager kontakt",
    "central_flag": "Signal fra Centralen",
    "membrane_breach": "Membran-brud",
    "infra_security": "Infrastruktur-sikkerhed",
    "keymaker_key_earned": "Nøgle optjent",
    "keymaker_key_pending": "Nøgler venter",
    "moltbook_mention": "Moltbook",
}


def _feed_titel_og_tekst(notification_type: str, payload: dict) -> tuple[str, str]:
    """Payloads er ikke ens — nogle sender title+body, andre title+preview+body,
    andre title+message, moltbook_mention kun text. Ét sted der overs.ætter til
    feedens (titel, tekst), med et fald-tilbage der aldrig giver en tom titel."""
    titel = str(payload.get("title") or "").strip()
    if not titel:
        titel = _FEED_TITEL_FALDBACK.get(notification_type, "Jarvis")
    tekst = (str(payload.get("body") or "").strip()
             or str(payload.get("message") or "").strip()
             or str(payload.get("preview") or "").strip()
             or str(payload.get("text") or "").strip())
    return titel, tekst


def _foed_feed_raekke(user_id: str, notification_type: str, payload: dict) -> None:
    """Læg én åben række i notifikations-feeden for en router-drevet slags.

    `kilde="egen"`: der er ingen anden ejer at hydrere mod (ingen approval_id,
    intet run_id) — rækkens titel/tekst ER sandheden, ligesom
    `notifikations_emittere.fra_jarvis()`. `ref=None` med vilje: to
    `central_flag`-flag er to virkelige haendelser, ikke gentagelser af samme
    raekke, saa de skal IKKE afdubleres paa (slags, ref) som en godkendelse
    ville."""
    from core.services import notifikationer as _lager
    titel, tekst = _feed_titel_og_tekst(notification_type, payload)
    _lager.opret(user_id=user_id, slags=notification_type, kilde="egen",
                titel=titel, tekst=tekst,
                session_id=str(payload.get("session_id") or "") or None)


def route_proactive_notification(
    user_id: str,
    notification_type: str,
    payload: dict,
    importance: str = "normal",
    *,
    _skip_quiet: bool = False,
    feed: bool = True,
) -> dict:
    """Samlet routing for alle proaktive notifikationer — B-batch 2: leverings-udfald
    synligt i Centralen (delivery-fejl/fallback var stille). Tynd self-safe observe-wrapper.

    `feed` (default True): laeg ogsaa en raekke i notifikations-feeden — se
    modulets docstring foroven for hvorfor. `notifikations_emittere._maaske_push()`
    kalder med `feed=False`: den har ALLEREDE lagt sin egen raekke foer den
    kalder routeren udelukkende for pushet, og en ekstra raekke her ville
    duplere approval/run_failed/run_done/release/incident/quota (dobbelt-fødsel).
    Alle andre kaldere (de seks router-ejede slags, og hvad end der kommer
    senere) laegger INGEN raekke selv, saa default skal vaere True.

    Skrives IKKE naar:
    - `feed=False` (se ovenfor),
    - `_skip_quiet=True` — det er en genudsendelse fra quiet-hours-koeen
      (`fire_due_delayed`); raekken blev allerede lagt foerste gang
      notifikationen blev sat i koe, og en ny her ville duplere den,
    - `importance == "low"` — defensivt gulv mod fremtidig stoej. Maalt
      2026-09-22: ingen af de seks nuvaerende router-kilder bruger "low"
      (se rapporten), saa gulvet filtrerer intet i dag — det er ren
      forsikring mod en fremtidig kilde der kalder routeren tit uden selv at
      have dedup/cooldown.
    - intet `user_id` (routerens egen tidlige udgang for det).

    Feed-skrivningen kan IKKE tage pushet med sig hvis den fejler — kaldet til
    `_foed_feed_raekke()` herunder staar i sit EGET try/except, EFTER
    `_route_proactive_notification_impl()` allerede har afgjort/forsoegt
    leveringen. Routeren er den varme sti; feed-raekken er tilbehøret."""
    result = _route_proactive_notification_impl(
        user_id, notification_type, payload, importance, _skip_quiet=_skip_quiet)
    if feed and not _skip_quiet and str(importance or "").strip().lower() != "low":
        uid = (user_id or "").strip()
        if uid:
            try:
                _foed_feed_raekke(uid, notification_type, payload)
            except Exception:
                _log.warning("notification_router: feed-raekke for %s til %s fejlede",
                             notification_type, uid, exc_info=True)
    try:
        from core.services.central_core import central
        central().observe({"cluster": "stream", "nerve": "notification_route",
                           "notif_type": str(notification_type or ""),
                           "delivered": bool(result.get("delivered")),
                           "channel": str(result.get("channel") or ""),
                           "fallback_used": bool(result.get("fallback_used"))})
    except Exception:
        pass
    return result


def _route_proactive_notification_impl(
    user_id: str,
    notification_type: str,
    payload: dict,
    importance: str = "normal",
    *,
    _skip_quiet: bool = False,
) -> dict:
    """Samlet routing for alle proaktive notifikationer.

    Returnerer {delivered, channel, target, fallback_used}.
    importance: low | normal | high | critical (critical omgår quiet hours).
    """
    uid = (user_id or "").strip()
    if not uid:
        return {"delivered": False, "channel": "none", "target": "", "fallback_used": False}
    prefs = get_preferences(uid)
    # Raekker foerst, kolonner som fald-tilbage. En halvvejs migreret base maa
    # ikke tabe nogens valg (spec 2026-09-21).
    from core.services.notifikations_valg import kanal_for as _kanal_for
    valgt = _kanal_for(uid, notification_type)
    if valgt == "ingen":
        # Brugeren har selv slaaet den slags fra. Returformen er den samme som
        # alle andre udgange — kalderne laeser `delivered` og `channel`, og en
        # ny form her ville braekke dem.
        return {"delivered": False, "channel": "fravalgt", "target": uid,
                "fallback_used": False}
    channel = valgt if valgt != "auto" else resolve_channel(prefs, notification_type)

    # Quiet hours (kø, medmindre critical eller allerede afkøet)
    if not _skip_quiet and importance != "critical" and is_quiet_hours(prefs):
        _enqueue_delayed(uid, notification_type, payload, importance, prefs.get("quiet_end") or "07:00")
        return {"delivered": False, "channel": "queued", "target": uid, "fallback_used": False}

    # Primær levering
    if _deliver_to_channel(uid, channel, payload, notification_type):
        return {"delivered": True, "channel": channel, "target": uid, "fallback_used": False}

    # Fallback: prøv device-aware auto, så ntfy som sidste udvej
    if channel != "auto" and _deliver_to_channel(uid, "auto", payload, notification_type):
        return {"delivered": True, "channel": "auto", "target": uid, "fallback_used": True}
    if _deliver_ntfy(payload):
        return {"delivered": True, "channel": "ntfy", "target": uid, "fallback_used": True}
    return {"delivered": False, "channel": "failed", "target": uid, "fallback_used": True}


# ── Device-aware levering + eskalering (inlined fra proactive_router, Phase 5) ──
# Den "auto"-kanal: ranger brugerens enheder, lever til den bedste, og eskalér til
# næste hvis ingen ack inden _ESCALATE_S. Tom/0-rank → FCM-blast (mister aldrig et
# signal). ack(notif_id) annullerer eskalering.
import threading as _threading  # noqa: E402
from uuid import uuid4 as _uuid4  # noqa: E402
import core.services.device_presence as _device_presence  # noqa: E402

_ESCALATE_S = 180.0
_deliv_lock = _threading.Lock()
_PENDING: dict[str, dict] = {}   # notif_id -> {user_id, payload, kind, remaining, timer}


def reset_delivery() -> None:
    with _deliv_lock:
        for p in _PENDING.values():
            t = p.get("timer")
            if t:
                t.cancel()
        _PENDING.clear()


def _new_id() -> str:
    return f"notif-{_uuid4().hex}"


def _send_fcm(user_id: str, device_key: str, data: dict) -> None:
    from core.services import push_dispatcher as pd
    pd._fcm_send(device_key, data)  # device_key == FCM-token for mobil


def _send_desktop(user_id: str, item: dict) -> None:
    from core.services import desktop_notifications as dn
    dn.enqueue(user_id, item)


def _fallback_blast(user_id: str, data: dict) -> None:
    from core.services import push_dispatcher as pd
    pd._push_to_user(user_id, data)


def _deliver(user_id: str, target, notif_id: str, payload: dict) -> None:
    if target.reachable_via == "desktop_queue":
        _send_desktop(user_id, {
            "notif_id": notif_id,
            "kind": payload.get("kind", ""),
            "title": payload.get("title", "Jarvis"),
            "body": payload.get("preview", "") or payload.get("body", ""),
            "session_id": payload.get("session_id", ""),
        })
    else:
        # MOBIL: `device_key` er enhedens ID, ikke et FCM-token — det rigtige
        # token ligger i `push_token`. Målt 23/10-2026: begge Bjørns og Mikkels
        # presence-poster bærer syntetiske nøgler («mobile-mtsz1dse-…»), så
        # denne gren sendte til et id FCM ikke kender, og svaret blev ignoreret
        # (`_send_fcm` kaster returværdien væk). Bjørn slap fordi hans
        # kanalvalg er 'mobile' → `_deliver_to_channel` → `_push_to_user`, som
        # bruger de registrerede tokens. En bruger UDEN kanalvalg (→ 'auto')
        # faldt herind og fik intet, mens alt så leveret ud.
        token = getattr(target, "push_token", "") or target.device_key
        _send_fcm(user_id, token, {**payload, "notif_id": notif_id})


def _arm_timer(notif_id: str) -> None:
    t = _threading.Timer(_ESCALATE_S, _escalate, args=(notif_id,))
    t.daemon = True
    with _deliv_lock:
        if notif_id in _PENDING:
            _PENDING[notif_id]["timer"] = t
    t.start()


# Fladen en tur blev skrevet fra → den enheds-platform den hoerer hjemme paa.
_FLADE_PLATFORM = {"desk": "desktop", "desktop": "desktop",
                   "mobil": "mobile", "mobile": "mobile"}


def _ordn_efter_flade(ranked: list, surface: str) -> list:
    """Saet enhederne paa DEN flade turen blev skrevet fra forrest.

    ## Hvorfor (Bjoern 20/9-2026)

    «jeg sidder og laver noget med ham i desk og saa staar han bare og haenger,
    indtil jeg kigger paa min telefon og saa ligger der et approval card».
    Ranglisten kender kun hvor brugeren var SIDST og hvor frisk et ping var —
    ikke hvor turen kom fra. Sad telefonen med et friskere ping (den pinger i
    baggrunden), vandt den, og kortet landede et sted han ikke kiggede.

    Fladen er den eneste kilde der VED hvor han skrev fra. Den flytter kun
    raekkefoelgen: findes der ingen naabar enhed paa fladen, staar ranglisten
    uroert, og eskaleringen naar stadig de oevrige. Et signal tabes aldrig.
    """
    plat = _FLADE_PLATFORM.get(str(surface or "").strip().lower(), "")
    if not plat:
        return ranked
    traf = [i for i, r in enumerate(ranked) if r.platform == plat and r.score > 0.0]
    if not traf:
        return ranked
    valgt = set(traf)
    return [ranked[i] for i in traf] + [r for i, r in enumerate(ranked) if i not in valgt]


def route_device_aware(user_id: str, payload: dict, kind: str) -> None:
    """Lever en notifikation til brugerens bedste enhed + arm eskalering."""
    uid = (user_id or "").strip()
    if not uid:
        return
    ranked = _device_presence.rank(uid)
    _log.warning("notification_router.route_device_aware: kind=%s rank=%s",
                 kind, [(r.platform, round(r.score, 1), r.reachable_via) for r in ranked])
    if not ranked:
        _log.warning("notification_router: tom rank -> fallback FCM-blast")
        _fallback_blast(uid, payload)
        return
    if ranked[0].score <= 0.0:
        _log.warning("notification_router: bedste score %.1f <= 0 -> fallback FCM-blast",
                     ranked[0].score)
        _fallback_blast(uid, payload)
        return
    ranked = _ordn_efter_flade(ranked, str(payload.get("surface") or ""))
    notif_id = _new_id()
    with _deliv_lock:
        _PENDING[notif_id] = {"user_id": uid, "payload": payload, "kind": kind,
                              "remaining": ranked[1:], "timer": None}
    _deliver(uid, ranked[0], notif_id, payload)
    _arm_timer(notif_id)


def _escalate(notif_id: str) -> None:
    with _deliv_lock:
        p = _PENDING.get(notif_id)
        if not p or not p["remaining"]:
            _PENDING.pop(notif_id, None)
            return
        nxt = p["remaining"].pop(0)
        uid, payload = p["user_id"], p["payload"]
    _deliver(uid, nxt, notif_id, payload)
    _arm_timer(notif_id)


def ack(notif_id: str, user_id: str) -> bool:
    """Annullér eskalering for en leveret notifikation (kaldt af /notifications/ack).

    Kun transport-/eskalerings-ack: kræver eksplicit auth'et user_id der matcher
    pending-postens ejerskab. Returnerer True hvis en aktiv post blev annulleret.
    """
    nid = (notif_id or "").strip()
    uid = (user_id or "").strip()
    if not nid or not uid:
        return False
    with _deliv_lock:
        p = _PENDING.get(nid)
        if not p or (p.get("user_id") or "").strip() != uid:
            return False
        _PENDING.pop(nid, None)
        t = p.get("timer")
        if t:
            t.cancel()
        return True


# ── Proaktiv INDHOLD-levering (morgenbriefing, reach_out) ──────────────────────
# Til forskel fra route_device_aware (korte notifikationer) leverer dette selve
# TEKSTEN dér hvor brugeren ser den: i app-samtalen (webchat, delt mobil↔desktop)
# hvis han er online på en app — ellers Discord — efter hans præference.
# Erstatter den hardcodede discord/webchat-hint i outreach_composer (Bjørn 2026-06-21).
def _discord_connected() -> bool:
    try:
        from core.services.discord_gateway import get_discord_status
        return bool(get_discord_status().get("connected"))
    except Exception:
        return False


def _app_device_live(uid: str) -> bool:
    """Er en app-enhed AKTIVT online (frisk ping), ikke bare en registreret token?

    Navnet `_REGISTERED_FCM_SCORE` stod ubundet her (fundet 20/9-2026 med
    ruff F821): NameError'en blev slugt af den bare except, saa funktionen
    svarede ALTID nej, og en proaktiv besked gik til Discord selv naar han
    sad med appen aaben. Konstanten bor i `device_presence`.
    """
    try:
        for r in _device_presence.rank(uid):
            if r.score > _device_presence._REGISTERED_FCM_SCORE:  # aktivt ping slår en bar token
                return True
    except Exception:
        pass
    return False


def _deliver_content(uid: str, channel: str, text: str) -> dict:
    if channel in ("webchat", "mobile", "desktop"):
        ok = False
        try:
            from core.services.notification_bridge import (
                delivery_succeeded,
                send_session_notification,
            )
            ok = delivery_succeeded(
                send_session_notification(text, source="notification-router")
            )
        except Exception:
            ok = False
        try:  # best-effort surface-notifikation så han kigger
            route_device_aware(uid, {"kind": "proactive", "preview": text[:120], "body": text})
        except Exception:
            pass
        return {"sent": ok, "channel": "webchat"}
    if channel == "discord":
        try:
            from core.services.discord_config import load_discord_config
            from core.services.discord_gateway import send_discord_message, get_discord_status
            cfg = load_discord_config() or {}
            if not get_discord_status().get("connected"):
                return {"sent": False, "channel": "discord", "reason": "not connected"}
            send_discord_message(int(cfg.get("default_user_id") or cfg.get("notify_user_id") or 0), text)
            return {"sent": True, "channel": "discord"}
        except Exception as e:
            return {"sent": False, "channel": "discord", "reason": str(e)}
    if channel in ("push", "telegram"):
        ok = _deliver_to_channel(uid, channel, {"body": text, "preview": text[:200]}, "reach_out")
        return {"sent": ok, "channel": channel}
    return {"sent": False, "channel": channel}


def deliver_message(user_id: str, text: str, ntype: str = "reach_out", importance: str = "normal") -> dict:
    """Lever proaktivt INDHOLD efter brugerens kanal-præference.

    auto = app hvis du er online der (mobil/desktop) → vises i samtalen; ellers
    Discord; ellers post i webchat-sessionen (ses næste gang app åbnes). Returnerer
    {sent, channel}."""
    uid = (user_id or "").strip()
    text = (text or "").strip()
    if not uid or not text:
        return {"sent": False, "channel": "none"}
    prefs = get_preferences(uid)
    channel = resolve_channel(prefs, ntype)
    if importance != "critical" and is_quiet_hours(prefs):
        _enqueue_delayed(uid, f"msg:{ntype}", {"body": text}, importance, prefs.get("quiet_end") or "07:00")
        return {"sent": False, "channel": "queued"}
    if channel == "auto":
        if _app_device_live(uid):
            channel = "webchat"
        elif _discord_connected():
            channel = "discord"
        else:
            channel = "webchat"
    return _deliver_content(uid, channel, text)
