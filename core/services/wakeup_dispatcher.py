"""Wakeup dispatcher — autonomous fire of self-wakeups.

Self-wakeups land in awareness when Jarvis has a turn. Without this
dispatcher, a wakeup that fires when no user is talking just sits in
state forever — the prompt is never built, awareness never renders.

Three actions per fired wakeup (matches user's A+B+C plan):

A) Push to webchat — actively notify the user (wakeup is "loud")
B) Trigger heartbeat phase tick — wakes Jarvis' inner loop
C) Send webchat message FROM Jarvis — quote the wakeup prompt
   so when the user sees it they can engage

Idempotent: each wakeup is only dispatched once. After dispatch, the
wakeup stays in 'fired' status until Jarvis calls mark_wakeup_consumed.
We track dispatched-already in the wakeup record itself.

Aktiv-guard (12/9-2026): fyrer et wakeup mens en visible-tur ALLEREDE kører
i samme session, starter vi ikke et konkurrerende autonomt run. Recorden får
`dispatch_skipped_reason="user_active"`, og awareness-vejen bærer
instruktionerne inde i den aktive tur. Målt på wake-d07eaea13d (16:57:35),
der fyrede 26 s efter Bjørn selv skrev — uden spor og uden forklaring.
"""
from __future__ import annotations

import logging
import threading
from datetime import UTC, datetime
from typing import Any

logger = logging.getLogger(__name__)

# Serialiser adgang til dispatch-sektionen — forhindrer TOCTOU-race
# mellem _load() og _save() når dispatch_due_wakeups() kaldes
# samtidigt fra f.eks. periodic_jobs_scheduler + heartbeat poll.
_dispatch_lock = threading.Lock()

# Hvor frisk en aktiv visible-tur skal være for at blokere et wakeup-run.
# Samme tærskel som visible_runs bruger for «same-session stale» (120 s): et
# run der ikke har rørt sig i to minutter er ikke længere «nogen taler nu».
_ACTIVE_TURN_FRESH_S = 120.0
#: Karantæne efter brugerens SIDSTE besked i samtalen (Bjørn 20/9-2026).
#: Et levende run er ikke hele historien: mellem hans beskeder er der ingen
#: kørsel, og dér smuttede en autonom ind mens han sad og læste svaret og var
#: ved at skrive videre. Ti minutter er hans eget valg.
_BRUGER_KARANTAENE_S = 600.0
#: Hvor mange beskeder vi ser tilbage for at finde hans seneste. Et BUNDET
#: vindue — se `verify_history_reads`: ingen nye fulde historik-læsninger.
_KARANTAENE_VINDUE = 8

#: Karantæne efter MIN egen sidste besked i samtalen (Bjørn 19/10-2026).
#: Den symmetriske side af `_BRUGER_KARANTAENE_S`, og den manglede: uden den
#: kunne en session-rutine vække et run i det øjeblik jeg havde svaret, mens
#: han sad og læste svaret. Han beskrev det selv: «hvis du har feks. Skrevet en
#: besked inden for de sidste 5 min. Skal vækningen enten udsættes yderligere
#: eller returnere til inbox med fremhævet markering».
#:
#: Fem minutter, ikke ti: hans eget vindue er ti fordi han SKRIVER (og kan
#: bruge lang tid). Mit er kortere — jeg har svaret, og der er intet mere i
#: gang. Posten går ikke tabt; den venter i indbakken til vinduet er ude.
_JARVIS_KARANTAENE_S = 300.0


def _bruger_skrev_for_nylig(session_id: str) -> bool:
    """Skrev brugeren inden for karantænen? Self-safe → False ved enhver fejl."""
    return _nylig_rolle_i_session(
        session_id, rolle="user", vindue_s=_BRUGER_KARANTAENE_S,
    )


def _jarvis_skrev_for_nylig(session_id: str) -> bool:
    """Skrev JEG inden for karantænen? Self-safe → False ved enhver fejl.

    Den symmetriske side (19/10-2026). Uden den kunne en session-rutine starte
    et run i det øjeblik jeg havde afsluttet et svar — posten ville lande oven
    i en samtale hvor Bjørn stadig var ved at læse. Han kaldte det selv
    forurening af en kørende session.
    """
    return _nylig_rolle_i_session(
        session_id, rolle="assistant", vindue_s=_JARVIS_KARANTAENE_S,
    )


def _nylig_rolle_i_session(session_id: str, *, rolle: str, vindue_s: float) -> bool:
    """Findes der en besked fra `rolle` yngre end `vindue_s`? Self-safe.

    Fælles for begge karantæner med vilje: to kopier af «læs de seneste
    beskeder og find den nyeste af en rolle» driver fra hinanden, og så bliver
    den ene stille virkningsløs — præcis den fejl der allerede er målt fire
    gange i dette spor.
    """
    try:
        from core.services.chat_sessions import recent_chat_session_messages
        beskeder = recent_chat_session_messages(session_id, limit=_KARANTAENE_VINDUE) or []
    except Exception as exc:
        logger.debug("wakeup: kunne ikke læse seneste beskeder i %s: %s",
                     session_id[:28], exc)
        return False
    nu = datetime.now(UTC)
    for m in beskeder:                      # nyeste først
        if str(m.get("role") or "") != rolle:
            continue
        raa = str(m.get("created_at") or "")
        if not raa:
            return False                    # uden et tidspunkt gætter vi ikke
        try:
            t = datetime.fromisoformat(raa.replace("Z", "+00:00"))
        except ValueError:
            # Et ulæseligt tidsstempel må ikke blokere et wakeup for evigt —
            # så hellere lade det køre end at tie det ihjel på et gæt.
            return False
        if t.tzinfo is None:
            t = t.replace(tzinfo=UTC)
        return (nu - t).total_seconds() < vindue_s
    return False


def _active_turn_blocks(session_id: str, *, karantaene: bool = True) -> str:
    """Returnér en skip-årsag hvis en FERSK visible-tur kører i sessionen.

    `karantaene=False` springer de to TIDSVINDUER over (efter hans og efter min
    sidste besked) og spørger kun om et LEVENDE run. Det er indbakke-vækkerens
    regel (Bjørn 12/11-2026: «karantænen mener sessionen er aktiv selv om den er
    inaktiv»): målt blev wake-eee651a4e1 holdt tilbage i 7 minutter i en samtale
    hvor intet kørte, og 17 vækninger blev holdt tilbage samme dag mod 2 der
    startede. Standarden er UÆNDRET — rutiner, sideopgaver og kvitteringer har
    deres egne grunde til vinduerne og er ikke besluttet om.

    12/9-2026: wake-d07eaea13d fyrede 16:57:35 mens Bjørn skrev (16:58:01).
    Dispatcheren startede alligevel sit eget run oveni turen. Målt: intet
    `dispatched`-flag, intet autonomt run — den faldt stille tilbage, og
    koden kunne ikke fortælle hvorfor.

    Nu spørger vi FØRST om nogen taler i den session wakeup'en hører til.
    Er svaret ja, starter vi IKKE et konkurrerende run: awareness-vejen bærer
    instruktionerne inde i den aktive tur, og recorden får et spor så Jarvis
    kan se at den blev afvist med vilje — ikke glemt.

    Self-safe: enhver fejl → "" (ingen blokering). Et wakeup må aldrig
    forsvinde fordi aktiv-tilstanden ikke kunne læses.
    """
    # 1) KØRER DER NOGET I SAMTALEN OVERHOVEDET? (Bjørn 20/9-2026)
    #
    # «Hvis han selv er i gang må en autonom session ikke kunne starte og køre
    # i baggrunden i samme session.» Den gamle vej spurgte kun den GLOBALE
    # aktiv-plads, og den holder kun ét run. Et run der venter på et
    # godkendelses-kort kan stå i minutter uden at være færdigt — og efter
    # 120 s regnede vagten ham for gået.
    #
    # Run-loggen ved det præcist og pr. samtale. Den bor i API-processen, som
    # også er dér brugerens ture kører.
    if session_id:
        # 13/10-2026: kilden er nu den FÆLLES vagt, ikke kun den lokale log.
        # `run_event_log` er in-memory per proces, og daemonerne kører i
        # jarvis-runtime mens Bjørns tur kører i jarvis-api — så dette tjek
        # svarede «ingen» præcis når svaret betød mest. `run_guard` spørger
        # BÅDE loggen og den delte journal (`in_flight_runs`), som er
        # ejer-verificeret på tværs af processer.
        try:
            from core.services.run_guard import levende_run_i_session

            if levende_run_i_session(session_id):
                return "session_har_levende_run"
        except Exception as exc:
            # Self-safe: et wakeup må aldrig forsvinde fordi loggen ikke
            # kunne læses. Men sig hvilken, så tavsheden kan efterprøves.
            logger.debug("wakeup: kunne ikke læse run-loggen for %s: %s",
                         session_id[:28], exc)

    # 2) KARANTÆNE EFTER HANS SIDSTE BESKED.
    #
    # Mellem to af hans beskeder kører der ingenting, og dér smuttede en
    # autonom ind mens han læste svaret. Vinduet er BUNDET (8 beskeder), så
    # det her ikke bliver en ny fuld historik-læsning.
    if karantaene and session_id and _bruger_skrev_for_nylig(session_id):
        return "bruger_skrev_for_nylig"

    # 3) KARANTÆNE EFTER MIN EGEN SIDSTE BESKED (19/10-2026).
    #
    # Den symmetriske side, og den manglede. Har jeg svaret for under fem
    # minutter siden, er samtalen ikke ledig — Bjørn læser måske stadig, og et
    # rutine-run ville lande oven i hans læsning. Posten venter; den er ikke
    # tabt. Egen årsag, ikke slået sammen med hans: de to vinduer er
    # forskellige (10 min vs. 5), og et sammenlagt svar ville skjule hvilken
    # der holdt runnet tilbage.
    if karantaene and session_id and _jarvis_skrev_for_nylig(session_id):
        return "jarvis_skrev_for_nylig"

    # 4) ER TUREN HELT AFSLUTTET? (11/11-2026)
    #
    # Bjørn: «en tur skal afsluttes helt før et wakeup kan begyndes».
    #
    # Her lå det sidste hul. Blokken nedenfor læser aktiv-slot'en, som
    # `unregister_visible_run` rydder SYKRONT i `finally` — før det sidste frame
    # er nået klienten og før `mark_completed` (i en daemon-tråd) har fjernet
    # posten fra journalen. Og den gav op efter `_ACTIVE_TURN_FRESH_S` (120 s),
    # så et run der ventede på et godkendelses-kort blev regnet for dødt.
    # Resultatet: wakeup'en startede i vinduet, dens frames landede i den
    # forrige turs besked, og der stod de til appen blev genstartet.
    #
    # `turn_is_open` spørger den DELTE journal og run-loggen — et faktum, ikke
    # et ur. Den er self-safe: kan den ikke læses, falder vi tilbage til de
    # gamle regler nedenfor frem for at gætte.
    if session_id:
        try:
            from core.services.visible_runs import turn_is_open

            if turn_is_open(session_id):
                return "session_har_levende_run"
        except Exception as exc:
            logger.debug("wakeup: kunne ikke afgoere om turen er lukket: %s", exc)

    try:
        from core.services.visible_runs import _get_active_visible_run_state

        state = _get_active_visible_run_state() or {}
    except Exception:  # self-safe: aktiv-run-tilstand kan ikke læses → ingen blokering (tom streng)
        return ""
    if not state or not bool(state.get("active", True)):
        return ""
    active_sid = str(state.get("session_id") or "")
    # Anden session taler → wakeup'en hører ikke til der. Kun når vi ikke kan
    # afgøre det (wakeup uden session, eller aktiv uden session) blokerer vi.
    if session_id and active_sid and active_sid != session_id:
        return ""
    ts = str(state.get("last_activity_at") or state.get("started_at") or "")
    if not ts:
        return "user_active"
    try:
        started = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        if started.tzinfo is None:
            started = started.replace(tzinfo=UTC)
        age_s = (datetime.now(UTC) - started).total_seconds()
    except Exception:  # self-safe: ulæseligt tidsstempel → antag aktiv bruger (konservativt)
        return "user_active"
    if age_s > _ACTIVE_TURN_FRESH_S:
        return ""
    return "user_active"


def pick_wakeup_run_target(
    *,
    channel: str,
    record_session: str,
    app_resolver,
    owner_resolver,
    is_external,
    allow_guess: bool = False,
) -> str | None:
    """Resolve exact bound Chat/Code home only; never guess or wake externally.

    Explicit external channels (e.g. Discord/Telegram) are delivery-only opt-in
    and never produce an autonomous wake target or alternative user turn.
    `app_resolver` and `owner_resolver` fallbacks are forbidden under M2.
    """
    del app_resolver, owner_resolver, allow_guess
    ch = (channel or "app").strip().lower()
    if ch not in {"", "app", "webchat", "desk"}:
        logger.info(
            "wakeup guard: eksplicit kanal %s er kun leverings-opt-in — ingen autonom vækning",
            ch,
        )
        return None
    cand = (record_session or "").strip()
    if not cand:
        return None
    if is_external(cand):
        logger.info(
            "wakeup guard: eksplicit session %s er ekstern kanal — "
            "afvist uden omdirigering for app-wakeup",
            cand,
        )
        return None
    if cand.startswith("auto-"):
        logger.info(
            "wakeup guard: adresse %s er en autonom silo, ikke en samtale "
            "— posten venter",
            cand,
        )
        return None
    return cand


#: Baggrundstråden der kører heartbeat-tick'et efter en vækning. Single-flight:
#: kører et tick allerede, startes der ikke et nyt — et tick er «reagér på at en
#: vækning fyrede», og ét tick dækker flere vækninger lige så godt som to.
_tick_traad: threading.Thread | None = None
_tick_laas = threading.Lock()


def _udloes_heartbeat_tick() -> None:
    """Kør heartbeat-tick'et UDEN for dispatchens kritiske sti (12/11-2026).

    Tick'et lå før INDE i løkken, før afleveringen og under `_dispatch_lock`.
    Målt: 2 min 37 s for wake-bd36c1b2ea, og 57/59/173 s fyret → afleveret for de
    tre vækninger vi har tal for. Alt i den tid stod i kø bag låsen. Tick'et skal
    reagere på en vækning, ikke bestemme hvornår den starter.
    """
    global _tick_traad
    with _tick_laas:
        if _tick_traad is not None and _tick_traad.is_alive():
            return

        def _tick() -> None:
            try:
                from core.services.heartbeat_phases import tick_with_phases

                tick_with_phases(name="default", trigger="self-wakeup-fire")
            except Exception as exc:  # noqa: BLE001 — et tick må aldrig vælte en vækning
                logger.debug("wakeup heartbeat trigger failed: %s", exc)

        _tick_traad = threading.Thread(target=_tick, name="wakeup-heartbeat-tick", daemon=True)
        _tick_traad.start()


def _resolve_bound_discord_recipient(owner_id: str) -> str:
    """Resolve a Discord recipient strictly for `owner_id`; never global owner."""
    if not owner_id:
        return ""
    try:
        from core.services import discord_identity
    except Exception:  # self-safe: discord_identity kan ikke importeres → intet id (tom streng)
        return ""
    for attr in ("get_user_discord_id", "discord_id_for_user"):
        fn = getattr(discord_identity, attr, None)
        if callable(fn):
            try:
                val = str(fn(owner_id) or "").strip()
                if val:
                    return val
            except Exception:  # self-safe: opslag fejler → intet id (tom streng), aldrig et gæt
                return ""
    return ""


def _deliver_due_notification(
    *,
    wid: str,
    prompt: str,
    reason: str,
    wakeup_channel: str,
    delivery_only: bool,
    scope: Any,
    booking_role: str,
) -> dict[str, Any]:
    """Deliver due notification strictly to the bound principal/home or verified external target.

    Never falls back to global owner Discord ID, never crosses chat/code homes,
    never falls through explicit external channels (Discord/Telegram) to Desk,
    and never returns `delivered` unless the scoped transport succeeded.
    """
    from core.identity.workspace_context import reset_context, set_context
    from core.services.inbox_binding import validate_scope

    if scope is None or not validate_scope(scope):
        return {"status": "failed", "reason": "invalid_scope"}

    ch = (wakeup_channel or "app").strip().lower()
    if delivery_only:
        if ch == "telegram":
            return {
                "status": "unsupported",
                "reason": "unsupported_external_channel:telegram",
            }
        if ch == "discord":
            recipient = _resolve_bound_discord_recipient(scope.owner_id)
            if not recipient:
                return {
                    "status": "unsupported",
                    "reason": "unverified_external_recipient:discord",
                }
            try:
                from core.services.discord_gateway import (
                    is_gateway_connected,
                    send_dm_to_user,
                )
                if not is_gateway_connected():
                    return {"status": "failed", "reason": "discord_gateway_disconnected"}
                sent = send_dm_to_user(
                    recipient,
                    f"⏰ Self-wakeup: {prompt}\n_(wakeup_id: {wid})_",
                )
                if sent is False:
                    return {"status": "failed", "reason": "discord_send_failed"}
                return {
                    "status": "delivered",
                    "target": {
                        "channel": "discord",
                        "recipient": recipient,
                        "owner_id": scope.owner_id,
                    },
                }
            except Exception as exc:
                logger.warning("wakeup discord due notification failed: %s", exc)
                return {"status": "failed", "reason": f"discord_error:{type(exc).__name__}"}
        return {
            "status": "unsupported",
            "reason": f"unsupported_external_channel:{ch}",
        }

    if scope.domain not in {"chat", "code"} or not scope.session_id:
        return {"status": "failed", "reason": "invalid_scope"}

    nudge_message = (
        f"Self-wakeup fyrede ({reason or 'no reason'}): {prompt} "
        f"[wakeup_id={wid}, channel={scope.domain}]"
    )
    try:
        from core.runtime.settings import load_settings as _ls_w
        if not _ls_w().nudge_system_enabled:
            return {"status": "unsupported", "reason": "scoped_in_app_nudge_disabled"}
        from core.services.outbound_nudges import push_nudge
        tok = set_context(
            workspace_name=scope.workspace,
            user_id=scope.owner_id,
            role=booking_role,
            session_id=scope.session_id,
        )
        try:
            res = push_nudge(
                source="wakeup_dispatcher",
                kind="other",
                message=nudge_message,
                importance="normal",
                parent_session_id=scope.session_id,
            )
        finally:
            reset_context(tok)
        if res is False:
            return {"status": "failed", "reason": "nudge_returned_false"}
        if isinstance(res, dict) and (
            res.get("ok") is False
            or str(res.get("status") or "").lower() in {"error", "failed", "rejected", "skipped"}
        ):
            return {
                "status": "failed",
                "reason": str(res.get("error") or res.get("reason") or "nudge_rejected")[:160],
            }
        return {
            "status": "delivered",
            "target": {
                "channel": scope.domain,
                "session_id": scope.session_id,
                "owner_id": scope.owner_id,
                "workspace": scope.workspace,
            },
        }
    except Exception as exc:
        logger.warning("wakeup due notification failed: %s", exc)
        return {"status": "failed", "reason": f"nudge_error:{type(exc).__name__}"}


def dispatch_due_wakeups() -> dict[str, Any]:
    """Gateway-only handoff of due wakeups; never marks accepted/dispatched/consumed.

    User wakeups never initiate system heartbeat/cadence ticks; canonical
    `wake_gateway` + `inbox_idle_waker` own wake admission exclusively.
    """
    from core.services.inbox_binding import evaluate_authority
    from core.services.self_wakeup import (
        due_wakeups,
        er_stadig_fyret,
        marker_gateway_handoff,
        record_due_notify_result,
    )
    from core.services.self_wakeup_inbox_adapter import (
        SOURCE_KIND,
        register_self_wakeup_occurrence,
    )

    with _dispatch_lock:
        fired = due_wakeups(include_fired_unconsumed=True)
        if not fired:
            return {
                "status": "ok",
                "queued": 0,
                "queued_ids": [],
                "dispatched": 0,
                "dispatched_ids": [],
                "parked": 0,
                "parked_ids": [],
                "skipped": 0,
                "skipped_ids": [],
                "consumed_during": [],
            }

        queued: list[str] = []
        parked: list[str] = []
        skipped: list[str] = []
        consumed_during: list[str] = []
        for record in fired:
            wid = str(record.get("wakeup_id") or "")
            if not wid:
                continue
            if (
                record.get("dispatched")
                or record.get("dispatch_skipped")
                or record.get("m1_accepted")
                or record.get("m1_terminal")
                or record.get("gateway_parked")
            ):
                continue
            if record.get("gateway_registered") and (
                record.get("due_notified_at")
                or str(record.get("due_notify_status") or "")
                in {"delivered", "attempting", "failed", "unsupported", "unknown"}
            ):
                continue

            if not er_stadig_fyret(wid):
                logger.info(
                    "wakeup %s blev kvitteret/annulleret under dispatchen — afleveres ikke",
                    wid,
                )
                consumed_during.append(wid)
                continue

            occ = str(record.get("occurrence_id") or wid)
            prompt = str(record.get("prompt", ""))
            reason = str(record.get("reason", ""))
            if not prompt.strip():
                marker_gateway_handoff(
                    wid,
                    registered=False,
                    parked=True,
                    status="rejected",
                    reason="empty_prompt",
                )
                parked.append(wid)
                skipped.append(wid)
                continue

            decision = evaluate_authority(SOURCE_KIND, wid, occ, action="register")
            if not decision.allowed or decision.authority is None:
                gw_status = "parked"
                try:
                    kv = register_self_wakeup_occurrence(record)
                    gw_status = str((kv or {}).get("status") or "parked")
                except Exception as exc:
                    logger.warning("wakeup legacy/denied park handoff failed: %s", exc)
                    if decision.reason == "authority_unavailable":
                        skipped.append(wid)
                        continue
                if decision.reason == "authority_unavailable":
                    skipped.append(wid)
                    continue
                marker_gateway_handoff(
                    wid,
                    registered=False,
                    parked=True,
                    status=gw_status,
                    reason=decision.reason,
                )
                parked.append(wid)
                skipped.append(wid)
                continue

            auth = decision.authority
            try:
                kv = register_self_wakeup_occurrence(record)
            except Exception as exc:
                logger.warning("wakeup gateway hand-off failed: %s", exc)
                skipped.append(wid)
                continue

            gw_status = str((kv or {}).get("status") or "")
            gw_reason = str((kv or {}).get("grund") or (kv or {}).get("reason") or "")
            if gw_status in {"queued", "deduped"}:
                handoff = marker_gateway_handoff(
                    wid,
                    registered=True,
                    status=gw_status,
                    reason=gw_reason,
                    begin_due_notify=True,
                )
                h_status = str(handoff.get("status") or "")
                if h_status == "no-op":
                    consumed_during.append(wid)
                    continue
                if h_status == "denied":
                    parked.append(wid)
                    skipped.append(wid)
                    continue
                if h_status != "ok":
                    skipped.append(wid)
                    continue
                delivery_only = bool(record.get("delivery_only"))
                if handoff.get("should_notify"):
                    wakeup_channel = str(record.get("channel") or "app").strip().lower()
                    notify_res = _deliver_due_notification(
                        wid=wid,
                        prompt=prompt,
                        reason=reason,
                        wakeup_channel=wakeup_channel,
                        delivery_only=delivery_only,
                        scope=auth.scope,
                        booking_role=str(record.get("booking_role") or ""),
                    )
                    n_status = str(notify_res.get("status") or "unknown")
                    record_due_notify_result(
                        wid,
                        status=n_status,
                        reason=str(notify_res.get("reason") or ""),
                        target=notify_res.get("target"),
                        park_unsupported=delivery_only,
                    )
                    if n_status == "unsupported" and delivery_only:
                        parked.append(wid)
                        skipped.append(wid)
                        continue
                    if n_status == "delivered":
                        try:
                            from core.eventbus.bus import event_bus
                            event_bus.publish(
                                "self_wakeup.queued",
                                {"wakeup_id": wid, "reason": reason[:80]},
                            )
                        except Exception:  # best-effort: event-publicering må ikke vælte wakeup-køen
                            pass
                queued.append(wid)
                continue

            if gw_status == "parked" or (gw_status == "rejected" and gw_reason != "authority_unavailable"):
                marker_gateway_handoff(
                    wid,
                    registered=False,
                    parked=True,
                    status=gw_status or "parked",
                    reason=gw_reason or "gateway_rejected",
                )
                parked.append(wid)
            skipped.append(wid)

        return {
            "status": "ok",
            "queued": len(queued),
            "queued_ids": queued,
            "dispatched": 0,
            "dispatched_ids": [],
            "parked": len(parked),
            "parked_ids": parked,
            "skipped": len(skipped),
            "skipped_ids": skipped,
            "consumed_during": consumed_during,
        }


def _exec_dispatch_due_wakeups(args: dict[str, Any]) -> dict[str, Any]:
    return dispatch_due_wakeups()


WAKEUP_DISPATCHER_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "dispatch_due_wakeups",
            "description": (
                "Manually run the wakeup dispatcher (normally automatic via the wakeup ticker thread, "
                "with periodic_jobs_scheduler every 60s as safety net). Pushes any fired-but-undispatched "
                "wakeups to webchat + triggers heartbeat tick."
            ),
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
]
