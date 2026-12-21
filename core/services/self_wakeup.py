"""Self-wakeup — Jarvis' equivalent of Claude Code's ScheduleWakeup.

Jarvis already has schedule_task (one-shot future work) and the periodic
job scheduler (recurring), but neither matches the conversational wake-up
pattern: "in 90 seconds, re-enter THIS line of thought with prompt X".

This module adds that capability. Three operations:

- schedule_self_wakeup(delay_seconds, prompt, reason) — set a future
  self-message
- list_self_wakeups() — see what's queued
- cancel_self_wakeup(wakeup_id) — abort a pending one

When a wakeup's time arrives:
- Surfaces in prompt awareness on the next visible run/heartbeat tick
  (NOT injected magically — Jarvis sees "⏰ You scheduled yourself to
  resume X — go" and decides what to do)
- After he acts, mark_wakeup_consumed() clears it so it doesn't
  re-surface forever

Persistent: survives restarts via state_store. Audit trail in eventbus
(self_wakeup.scheduled, self_wakeup.fired, self_wakeup.consumed,
self_wakeup.cancelled).

Bounds:
- delay clamped to [60, 86400] (1 min to 24 hours) — anything longer
  should be a real scheduled task
- max 20 pending wakeups at once (don't let it become a backlog)
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from core.runtime.state_store import er_ulaesbar, load_json, med_laas, save_json

logger = logging.getLogger(__name__)


class _StateUnreadable(RuntimeError):
    """Lageret findes, men kan ikke laeses. Vi naegter at skrive over det."""


def _sikker_skrivning() -> None:
    """Kast hvis lageret er korrupt — FOER nogen skriver en tom liste tilbage.

    Kaldes paa hver skrive-sti, inde i laasen. `_load()` kan ikke afgoere det
    alene: den svarer `[]` baade naar filen mangler og naar den er korrupt, og
    netop den forskel afgoer om en skrivning er en no-op eller et tab.
    """
    if er_ulaesbar(_STATE_KEY):
        logger.error(
            "self_wakeup: %s.json kan ikke parses — naegter at skrive over den",
            _STATE_KEY,
        )
        raise _StateUnreadable(
            "self_wakeups-lageret kan ikke laeses; naegter at overskrive det "
            "med en tom liste"
        )


_STATE_KEY = "self_wakeups"
_MIN_DELAY_SECONDS = 60
_MAX_DELAY_SECONDS = 86400  # 24 hours
#: Loft paa SAMTIDIGE ventende. Det fanger ikke en kaede, for en kaede har
#: altid dybde 0 eller 1: Jarvis forbruger én og booker én. Maalt 5/10-2026 i
#: `self_wakeups.json`: 140 poster, 116 consumed, 24 cancelled, NUL ventende —
#: dette loft har aldrig vaeret i naerheden af at fyre.
_MAX_PENDING = 20

#: Loft paa KAEDEN, pr. samtale pr. rullende doegn. Det er det loft der mangler.
#:
#: Bjoern 5/10-2026: «Hvorfor for jeg 3 til 5 beskeder på et svar??» Hver
#: kvitteret vaekning bookede en ny — hans egne ord i chatten: «Vaekningen
#: kvitteret, ny kontrol booket om 30 minutter». Kaeden 30/9 koerte fjorten led
#: paa fire timer, hvert kvarter, alle med samme indhold: «allerede haandteret».
#: Oprettede vaekninger pr. dag: 2/10: 15 · 3/10: 69 · 4/10: 141.
#:
#: TALLET er maalt, ikke valgt. Fordelingen pr. samtale:
#:   pr. TIME : p50 2, p90 4, maks 6   → timeniveauet er sundt, ikke her
#:   pr. DOEGN: 44 · 28 · 12 · 11 · 11 · 7 · 5 · 4
#: Normalen topper ved 12; 28 og 44 er loebet.
#:
#: 20 → 30 (30/10-2026, Bjoern: «vil du haeve den til 30?»). Loftet paa 20
#: ramte en LEGITIM arbejdsdag, ikke et loeb. Maalt i `self_wakeups.json`
#: for det foregaaende doegn: 20 bookinger, ALLE `consumed`, alle med hver
#: sin unikke aarsag — release-verifikation for 0.6.280 til 0.6.288 (ni
#: versioner), CI-verifikationer, c3-fix-i-drift, genstarts-verifikationer.
#: Nul af dem var den form loftet blev bygget til at standse («allerede
#: haandteret, book en ny om 30 min»). En dag med ni releases genererer
#: naturligt 20+ verifikationer, og det er arbejdets form, ikke et loeb.
#:
#: 30 fanger stadig 44-loebet og giver en release-dag luft. 28-loebet fra
#: 5/10 ville slippe igennem — men det loeb var kendetegnet ved INDHOLD
#: (fjorten led med samme tekst), ikke ved antal. Det er vaerd at maale
#: indholdet hvis det kommer igen; et antals-loft kan ikke skelne de to.
_MAX_PR_SAMTALE_PR_DOEGN = 30

#: Krone-loft pr. samtale pr. døgn (12/11-2026).
#:
#: `_MAX_PR_SAMTALE_PR_DOEGN` tæller BOOKINGER, ikke kroner. Siden `4ee97b863`
#: bruger en vækning i en samtale samtalens model — altså DeepSeek-priser — og
#: et run kan gå op til 45 runder. 30 bookinger er derfor ikke længere et loft
#: over udgiften: den samme kvote koster alt fra $0,15 til $2,89.
#:
#: MÅLT (30 dage, costs.id <= 1170933, n=184 væknings-initierede runs):
#:   pr. run:  avg $0,0247 · p95 $0,0624 · max $0,0962
#:   pr. døgn: avg $0,149 · p90 $0,333 · max $0,520 (31 døgn-samples)
#:
#: Advarsel ved $0,75 = 1,4x det højeste målte døgn. Blok ved $1,75 = 3,4x.
#: Blokken SKAL være nåelig inden for de 30 bookinger (30 x $0,058 rammer den),
#: ellers fyrer den aldrig — og et loft der ligger over den strukturelle grænse
#: beviser intet, uanset hvor fornuftigt tallet ser ud.
_VARSEL_USD_PR_DOEGN = 0.75
_BLOK_USD_PR_DOEGN = 1.75


def _vaeknings_forbrug_sidste_doegn(user_id: str) -> dict[str, Any]:
    """Kroner brugt på vækninger i denne samtale det sidste døgn.

    FAIL-OPEN: kan `costs` ikke læses, svarer vi `usd_kendt=False` og bookingen
    går igennem. En vækning må ikke forsvinde på en læsefejl — samme princip som
    `8758cd4b1`, hvor en kvittering der fejlede ikke måtte koste posten.
    """
    bruger = str(user_id or "").strip()
    if not bruger:
        return {"usd": 0.0, "runs": 0, "usd_kendt": False}
    siden = (datetime.now(UTC) - timedelta(hours=24)).isoformat()
    try:
        from core.runtime import db_inbox

        return db_inbox.vaeknings_forbrug_siden(bruger_id=bruger, siden_iso=siden)
    except Exception as exc:  # noqa: BLE001 — se fail-open i docstringen
        logger.warning("self_wakeup: kunne ikke maale vaeknings-forbrug: %s", exc)
        return {"usd": 0.0, "runs": 0, "usd_kendt": False, "error": str(exc)}



def _load() -> list[dict[str, Any]]:
    """Laes lageret. Dette er den ENESTE laese-søm — ogsaa for skrive-stierne.

    Skrive-stierne kalder den herinde i laasen i stedet for at laese filen selv:
    saa gaar de gennem samme funktion som tests og fejlfinding patcher, og der
    findes kun ét sted hvor «hvad er lagerets indhold» afgoeres.

    En korrupt fil giver `[]` her. Det er med vilje — `_sikker_skrivning` er det
    vaern der forhindrer at den tomme liste bliver skrevet tilbage.
    """
    raw = load_json(_STATE_KEY, [])
    if not isinstance(raw, list):
        return []
    return [r for r in raw if isinstance(r, dict)]


def _save(records: list[dict[str, Any]]) -> None:
    save_json(_STATE_KEY, records)


def schedule_self_wakeup(
    *,
    delay_seconds: int,
    prompt: str,
    reason: str = "",
    extra: str = "",
    channel: str | None = None,
    session_id: str | None = None,
    user_id: str | None = None,
    workspace_name: str | None = None,
    user_display_name: str | None = None,
    role: str | None = None,
    context_channel: str | None = None,
    task_id: str = "",
) -> dict[str, Any]:
    """Queue a self-wakeup bound to the current authenticated Chat/Code home."""
    from core.identity.workspace_context import (
        current_channel,
        current_user_display_name,
    )
    from core.services.inbox_binding import authority_dict
    from core.services.self_wakeup_inbox_adapter import (
        SOURCE_KIND,
        STALE_FIRED_EXPIRY_HOURS,
        build_immutable_authority,
        canonical_registration_text,
        capture_booking_context,
        normalize_wakeup_channel,
        record_matches_scope,
        register_self_wakeup_occurrence,
    )

    prompt = (prompt or "").strip()
    reason = (reason or "").strip()
    extra = (extra or "").strip()
    if not prompt:
        return {"status": "error", "error": "prompt is required"}

    norm_channel = normalize_wakeup_channel(channel)
    if norm_channel is None:
        return {
            "status": "error",
            "error": f"unsupported wakeup channel: {channel!r}",
            "reason": "invalid_channel",
        }
    normalized_channel, delivery_only = norm_channel

    # Pre-validate authenticated context outside med_laas so cost measurement
    # runs outside the statefile lock; fresh role/scope are re-verified inside.
    pre_scope, _pre_role, pre_err = capture_booking_context(
        session_id=session_id,
        user_id=user_id,
        workspace_name=workspace_name,
        role=role,
    )
    if pre_scope is None:
        return {
            "status": "error",
            "error": f"self-wakeup booking denied ({pre_err})",
            "reason": pre_err,
        }

    delay = int(max(_MIN_DELAY_SECONDS, min(_MAX_DELAY_SECONDS, delay_seconds)))
    i_doegnet = 0
    # Måles UDEN for lager-laasen: en DB-læsning må ikke holde laasen på
    # state-filen mens den venter på disk. Værdien bruges først længere nede.
    forbrug = _vaeknings_forbrug_sidste_doegn(pre_scope.owner_id)

    wakeup_id = f"wake-{uuid4().hex[:10]}"
    display_name = (user_display_name or current_user_display_name() or "").strip() or None
    ctx_channel = (context_channel or current_channel() or "").strip().lower() or None
    clean_task_id = (task_id or "").strip() or None

    record: dict[str, Any] = {}
    try:
        with med_laas(_STATE_KEY):
            _sikker_skrivning()
            # Atomic fresh role/scope verification under med_laas.
            scope, auth_role, lock_err = capture_booking_context(
                session_id=session_id,
                user_id=user_id,
                workspace_name=workspace_name,
                role=role,
            )
            if scope is None:
                return {
                    "status": "error",
                    "error": f"self-wakeup booking denied ({lock_err})",
                    "reason": lock_err,
                }

            now = datetime.now(UTC)
            fire_at = now + timedelta(seconds=delay)
            expires_at = fire_at + timedelta(hours=STALE_FIRED_EXPIRY_HOURS)
            now_iso = now.isoformat()
            fire_at_iso = fire_at.isoformat()
            expires_at_iso = expires_at.isoformat()
            authority = build_immutable_authority(
                scope=scope,
                wakeup_id=wakeup_id,
                fire_at_iso=fire_at_iso,
                expires_at_iso=expires_at_iso,
                wake_allowed=not delivery_only,
                task_id=clean_task_id or "",
            )
            record = {
                "wakeup_id": wakeup_id,
                "occurrence_id": wakeup_id,
                "scheduled_at": now_iso,
                "fire_at": fire_at_iso,
                "expires_at": expires_at_iso,
                "delay_seconds": delay,
                "prompt": prompt[:1000],
                "reason": reason[:200],
                "extra": extra[:1000] or None,
                "status": "pending",
                "fired_at": None,
                "consumed_at": None,
                "channel": normalized_channel,
                "delivery_only": delivery_only,
                "session_id": scope.session_id,
                "user_id": scope.owner_id,
                "workspace_name": scope.workspace,
                "workspace_kind": scope.workspace_kind,
                "workspace_root": scope.workspace_root,
                "domain": scope.domain,
                "user_display_name": display_name,
                "role": auth_role,
                "booking_role": auth_role,
                "context_channel": ctx_channel,
                "task_id": clean_task_id,
                "source_kind": SOURCE_KIND,
                "authority_ref": authority.authority_ref,
                "revision": authority.revision,
                "lineage": authority.lineage,
                "wake_allowed": authority.wake_allowed,
                "m1_binding": authority_dict(authority),
                "canonical_tekst": canonical_registration_text(
                    {
                        "wakeup_id": wakeup_id,
                        "prompt": prompt[:1000],
                        "reason": reason[:200],
                    }
                ),
                "gateway_registered": False,
                "gateway_registered_at": None,
                "gateway_status": None,
                "gateway_reason": None,
                "due_notify_status": None,
                "due_notify_attempt_at": None,
                "due_notify_error": "",
                "due_notify_target": None,
                "due_notified_at": None,
                "m1_accepted": None,
                "m1_terminal": None,
            }

            records = _load()
            pending = [r for r in records if r.get("status") == "pending"]
            scoped_records = [r for r in records if record_matches_scope(r, scope)]
            scoped_pending = [r for r in scoped_records if r.get("status") == "pending"]

            # ── 1. DUBLET (8/11-2026) ───────────────────────────────────────
            from core.services.booking_dedup import find_dublet
            dublet = find_dublet(
                tekst=prompt, tid=fire_at_iso, eksisterende=scoped_pending,
                tekst_felt="prompt", tid_felt="fire_at", session=scope.session_id,
            )
            if dublet is not None:
                from core.util.timezone import dk_label
                return {
                    "status": "ok",
                    "wakeup": dublet,
                    "deduplicated": True,
                    "text": (f"Vækning findes allerede ({dublet.get('wakeup_id')}) "
                             f"til {dk_label(str(dublet.get('fire_at') or ''))} — "
                             "intet nyt booket."),
                }

            # ── 2. DAGSKVOTEN (uændret, 5/10-2026) ─────────────────────────
            i_doegnet = bookinger_seneste_doegn(scoped_records, scope.session_id)
            if i_doegnet >= _MAX_PR_SAMTALE_PR_DOEGN:
                return {
                    "status": "error",
                    "error": (
                        f"{i_doegnet} wakeups already booked from this conversation "
                        f"in the last 24h (limit {_MAX_PR_SAMTALE_PR_DOEGN}). You "
                        "are in a chain: each handled wakeup booking another one "
                        "is how this gets here. Stop re-booking, or ask Bjoern "
                        "whether the watch is still wanted."
                    ),
                    "bookinger_seneste_doegn": i_doegnet,
                }

            # ── 2b. KRONE-LOFTET (12/11-2026) ─────────────────────────────
            brugt = float(forbrug.get("usd") or 0.0)
            if forbrug.get("usd_kendt") and brugt >= _BLOK_USD_PR_DOEGN:
                return {
                    "status": "error",
                    "error": (
                        f"wakeups from this conversation have cost ${brugt:.2f} "
                        f"in the last 24h (limit ${_BLOK_USD_PR_DOEGN:.2f} over "
                        f"{forbrug.get('runs', 0)} runs). Booking refused: a "
                        "wakeup chain on the conversation's own model is the "
                        "most expensive shape we have. Ask Bjoern whether the "
                        "watch is still wanted instead of re-booking."
                    ),
                    "vaeknings_forbrug_usd": round(brugt, 4),
                }
            if forbrug.get("usd_kendt") and brugt >= _VARSEL_USD_PR_DOEGN:
                logger.warning(
                    "self_wakeup: vækninger i samtalen har kostet $%.2f det "
                    "sidste døgn (varsel $%.2f, loft $%.2f)",
                    brugt, _VARSEL_USD_PR_DOEGN, _BLOK_USD_PR_DOEGN,
                )

            # ── 3. LOFTET (8/11-2026) ──────────────────────────────────────
            if len(pending) >= _MAX_PENDING:
                return {
                    "status": "error",
                    "error": (
                        f"{len(pending)} ventende vækninger — loftet er "
                        f"{_MAX_PENDING}, og en ventende booking fjernes ikke "
                        "automatisk. Annullér en med cancel_self_wakeup, eller "
                        "lad den fyre og blive kvitteret først."
                    ),
                    "pending": len(pending),
                }
            records.append(record)
            _save(records)
    except _StateUnreadable as exc:  # bliver et SYNLIGT fejlsvar til kalderen
        return {"status": "error", "error": str(exc)}

    try:
        from core.eventbus.bus import event_bus
        event_bus.publish(
            "self_wakeup.scheduled",
            {"wakeup_id": wakeup_id, "fire_at": record["fire_at"],
             "reason": reason[:80], "delay_seconds": delay},
        )
    except Exception:  # best-effort: event-publicering må ikke vælte selve wakeup-planlægningen
        pass

    # Canonical M1/M2 projection via wake_gateway (outside med_laas): ONE
    # first-class inbox projection per occurrence; no legacy inbox_state writes.
    gateway_result: dict[str, Any] = {}
    try:
        gateway_result = register_self_wakeup_occurrence(record)
        gw_status = str((gateway_result or {}).get("status") or "")
        gw_reason = str((gateway_result or {}).get("grund") or (gateway_result or {}).get("reason") or "")
        if gw_status in {"queued", "deduped"}:
            marker_gateway_handoff(
                wakeup_id,
                registered=True,
                status=gw_status,
                reason=gw_reason,
            )
            record["gateway_registered"] = True
            record["gateway_status"] = gw_status
            record["gateway_reason"] = gw_reason
        else:
            logger.warning(
                "self_wakeup: %s blev IKKE registreret i kanonisk indbakke (%s: %s)",
                wakeup_id, gw_status, gw_reason,
            )
    except Exception as exc:  # noqa: BLE001
        # Vækningen er gemt i statefilen; dispatcheren kan gensynkronisere den
        # til samme kanoniske indbakke-nøgle uden dobbeltpost.
        logger.warning("self_wakeup: kunne ikke registrere %s i wake_gateway: %s",
                       wakeup_id, exc)

    return {"status": "ok", "wakeup": record,
            "gateway": gateway_result,
            "bookinger_seneste_doegn": i_doegnet + 1,
            "loft_pr_samtale_pr_doegn": _MAX_PR_SAMTALE_PR_DOEGN}


def bookinger_seneste_doegn(
    records: list[dict[str, Any]],
    session_id: str,
    *,
    nu: datetime | None = None,
) -> int:
    """Hvor mange vaekninger er booket fra DENNE samtale det seneste doegn.

    Taelles paa `scheduled_at`, altsaa hvornaar den blev BOOKET — ikke hvornaar
    den fyrer. En kaede bygges af bookinger, og en vaekning der er sat til at
    fyre i morgen er stadig et led i kaeden i dag.

    Status ignoreres med vilje: consumed, cancelled og pending taeller alle med.
    Taltes kun de ventende, ville vi maale `_MAX_PENDING` om igen og ramme
    samme blinde vinkel — en kaede forbruger hvert led foer den booker det
    naeste, saa de forbrugte ER kaeden.

    Oprydningen holder consumed og cancelled i 7 dage
    (`cleanup_old_wakeups`), saa doegn-vinduet bliver ikke beskaaret under os.
    """
    sid = (session_id or "").strip()
    if not sid:
        return 0
    # `nu` kan gives udefra, saa vinduet kan ankres et andet sted end dette
    # oejeblik. Uden det kan vagten ikke afspilles mod historikken: hver
    # historisk booking ligger uden for et vindue maalt fra i dag, saa
    # afspilningen svarer «nul afvist» uanset hvor slemt loebet var. Den
    # fejl gjorde jeg, og det tomme svar lignede en virkende vagt.
    graense = (nu or datetime.now(UTC)) - timedelta(hours=24)
    n = 0
    for r in records:
        if str(r.get("session_id") or "").strip() != sid:
            continue
        stamp = str(r.get("scheduled_at") or "")
        if not stamp:
            continue
        try:
            tid = datetime.fromisoformat(stamp)
        except ValueError:  # skraldet tidsstempel: kan ikke placeres i vinduet, taeller ikke med
            continue
        if tid >= graense:
            n += 1
    return n


def due_wakeups(
    *,
    include_fired_unconsumed: bool = True,
    scope: Any = None,
) -> list[dict[str, Any]]:
    """Return wakeups whose fire_at has passed and not yet consumed.

    When `scope` is provided, only records bound to that exact `InboxScope` are
    advanced or returned so one tab's prompt build never mutates or reads
    another scope's records.
    """
    now_iso = datetime.now(UTC).isoformat()
    if scope is not None:
        from core.services.self_wakeup_inbox_adapter import record_matches_scope
        _in_scope = lambda rec: record_matches_scope(rec, scope)
    else:
        _in_scope = lambda _rec: True

    def _forfaldent(records: list[dict[str, Any]]) -> bool:
        return any(
            _in_scope(r)
            and str(r.get("status") or "") == "pending"
            and str(r.get("fire_at", "")) <= now_iso
            for r in records
        )

    def _fyrede(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not include_fired_unconsumed:
            return []
        return [
            r for r in records
            if _in_scope(r) and str(r.get("status") or "") == "fired"
        ]

    peek = _load()
    if not _forfaldent(peek):
        return _fyrede(peek)

    out: list[dict[str, Any]] = []
    begivenheder: list[dict[str, Any]] = []
    try:
        with med_laas(_STATE_KEY):
            _sikker_skrivning()
            records = _load()
            changed = False
            for r in records:
                if not _in_scope(r):
                    continue
                status = str(r.get("status") or "")
                if status == "pending" and str(r.get("fire_at", "")) <= now_iso:
                    r["status"] = "fired"
                    r["fired_at"] = now_iso
                    changed = True
                    begivenheder.append(
                        {"wakeup_id": r.get("wakeup_id"),
                         "reason": str(r.get("reason", ""))[:80]}
                    )
                    out.append(r)
                elif status == "fired" and include_fired_unconsumed:
                    out.append(r)
            if changed:
                _save(records)
    except _StateUnreadable:  # self-safe: ulæselig state → eksplicit fejl eller tom visning, aldrig et gæt
        return _fyrede(peek)

    for ev in begivenheder:
        try:
            from core.eventbus.bus import event_bus
            event_bus.publish("self_wakeup.fired", ev)
        except Exception:  # noqa: BLE001
            pass
    return out


def ventende_efter_skip() -> list[dict[str, Any]]:
    """Fyrede vækninger som dispatcheren sprang over — klar til indbakken."""
    out: list[dict[str, Any]] = []
    for r in _load():
        if str(r.get("status") or "") != "fired":
            continue
        if (
            not r.get("dispatch_skipped")
            or r.get("dispatched")
            or r.get("m1_accepted")
            or r.get("m1_terminal")
            or r.get("gateway_parked")
        ):
            continue
        out.append(r)
    return out


def direktiv_for(record: dict[str, Any]) -> str:
    """Run-direktivet for ÉN fyret vækning — ÉN definition (13/10-2026).

    Teksten stod før inline i `wakeup_dispatcher`. Da indbakke-vækkeren nu
    også skal kunne løfte en sprunget vækning, ville to kopier drive fra
    hinanden — og den ene ville stille mangle 5/10-reglen nedenfor. Derfor
    bor teksten her, hvor vækningens semantik hører til, og begge veje kalder
    den.
    """
    wid = str(record.get("wakeup_id") or "")
    prompt = str(record.get("prompt") or "")
    reason = str(record.get("reason") or "")
    extra = str(record.get("extra") or "").strip()
    # 16/11-2026, Bjørn: «Ikke afbestil. Mærk.» En post der blev booket på et
    # verdensbillede der ikke findes længere fyrer stadig — men nu med beviset
    # foran sig i stedet for at se ud som en frisk ordre. `maerk` læser kun;
    # den kan ikke afbestille noget, og returnerer None når den ikke kan
    # underbygge mærkningen (se modulet).
    try:
        from core.services.wakeup_staleness import maerk as _maerk

        maerkning = _maerk(record)
    except Exception:  # noqa: BLE001 — en mærkning må aldrig vælte fyringen
        logger.warning("wakeup-staleness mærkning fejlede", exc_info=True)
        maerkning = None
    return (
        f"[SELF-WAKEUP FIRED — wakeup_id={wid}]\n"
        f"Du bad dig selv: {prompt}\n"
        f"Kontekst: {reason or '(ingen begrundelse angivet)'}\n"
        + (f"{maerkning}\n" if maerkning else "")
        + (f"Tilføjelse: {extra}\n" if extra else "")
        + "\nUDFØR opgaven nu med dine tools — beskriv den ikke bare. "
        "Hvis prompten siger 'tjek Discord', så BRUG discord_channel-værktøjet. "
        "Hvis den siger 'læs filen X', så BRUG read_file. "
        "Når du er færdig, kald `mark_wakeup_consumed` med wakeup_id="
        f"\"{wid}\".\n"
        # 5/10-2026: her stod «og rapportér resultatet kort til Bjørn» —
        # ubetinget, paa HVER vaekning. Det var aarsagen til at han fik 3-5
        # beskeder pr. svar: mellem hans «Check ci» kl. 11:32 og hans klage
        # kl. 14:35 kom fem beskeder, hvoraf én var svar. Instruktionen skabte
        # adfaerden; den er fjernet frem for at blive modarbejdet.
        "RAPPORTÉR KUN hvis der er noget NYT Bjørn skal vide: et resultat "
        "han venter på, noget der er gået i stykker, eller en beslutning "
        "han skal tage. Brug da notify_user til at levere den konkrete "
        "besked. Nudget i trin A er intern telemetri, ikke en besked til ham. "
        "Fandt kontrollen intet nyt — alt grønt, allerede håndteret, "
        "uændret, allerede forbrugt — så afslut med præcis "
        "[wakeup:no-update] og intet andet. Det er en intern markør; "
        "den gemmes ikke som svar i hans chat. Luk UDEN at skrive til ham.\n"
        "Og book ikke en ny kontrol når denne fandt noget uændret. Det er "
        "sådan en kæde opstår, og hvert led skriver i hans chat."
    )


def mark_wakeup_consumed(wakeup_id: str) -> dict[str, Any]:
    """Clear a fired wakeup in the caller's exact authenticated scope."""
    from core.services.self_wakeup_inbox_adapter import (
        active_canonical_claim_reason,
        capture_current_scope_strict,
        record_matches_scope,
    )
    try:
        with med_laas(_STATE_KEY):
            _sikker_skrivning()
            scope = capture_current_scope_strict()
            if scope is None:
                return {
                    "status": "error",
                    "error": "authenticated session scope required",
                    "reason": "invalid_scope",
                }
            records = _load()
            record = next((r for r in records if r.get("wakeup_id") == wakeup_id), None)
            if record is None:
                return {"status": "error", "error": "wakeup not found"}
            if not record_matches_scope(record, scope):
                return {
                    "status": "error",
                    "error": "wakeup not found in current scope",
                    "reason": "scope_mismatch",
                }
            active_claim = active_canonical_claim_reason(record)
            if active_claim is not None:
                claim_reason, claim_detail = active_claim
                return {
                    "status": "error",
                    "reason": claim_reason,
                    "error": f"cannot manually consume wakeup ({claim_detail})",
                }
            status = str(record.get("status") or "")
            if status in ("consumed", "cancelled"):
                return {"status": "already", "wakeup_id": wakeup_id, "tilstand": status}
            if status not in ("pending", "fired"):
                return {"status": "error", "error": f"wakeup status={status}, can't consume"}
            was_fired = status == "fired"
            record["status"] = "consumed"
            record["consumed_at"] = datetime.now(UTC).isoformat()
            if (was_fired and not record.get("dispatched")
                    and not record.get("dispatch_skipped")):
                record["consumed_without_dispatch"] = True
                record["consumed_without_dispatch_reason"] = "consumed_before_dispatch_tick"
            _save(records)
    except _StateUnreadable as exc:  # self-safe: ulæselig state → eksplicit fejl eller tom visning, aldrig et gæt
        return {"status": "error", "error": str(exc)}
    try:
        from core.eventbus.bus import event_bus
        event_bus.publish("self_wakeup.consumed", {"wakeup_id": wakeup_id})
    except Exception:  # noqa: BLE001
        pass
    return {"status": "ok", "wakeup_id": wakeup_id}


def add_wakeup_extra(wakeup_id: str, extra: str) -> dict[str, Any]:
    """Append an extra note to a wakeup in the caller's exact authenticated scope."""
    from core.services.self_wakeup_inbox_adapter import (
        capture_current_scope_strict,
        record_matches_scope,
        verify_record_fresh_authority,
    )
    extra = (extra or "").strip()
    if not extra:
        return {"status": "error", "error": "extra is required"}
    gemt_extra = ""
    try:
        with med_laas(_STATE_KEY):
            _sikker_skrivning()
            scope = capture_current_scope_strict()
            if scope is None:
                return {
                    "status": "error",
                    "error": "authenticated session scope required",
                    "reason": "invalid_scope",
                }
            records = _load()
            record = next((r for r in records if r.get("wakeup_id") == wakeup_id), None)
            if record is None:
                return {"status": "error", "error": "wakeup not found"}
            if not record_matches_scope(record, scope):
                return {
                    "status": "error",
                    "error": "wakeup not found in current scope",
                    "reason": "scope_mismatch",
                }
            ok_auth, auth_reason = verify_record_fresh_authority(
                record,
                require_due=False,
                require_wake_allowed=False,
            )
            if not ok_auth:
                return {
                    "status": "error",
                    "reason": auth_reason,
                    "error": f"cannot add extra to wakeup ({auth_reason})",
                }
            if record.get("status") not in ("pending", "fired"):
                return {
                    "status": "error",
                    "error": f"wakeup status={record.get('status')}, can't add extra",
                }
            existing = str(record.get("extra") or "").strip()
            merged = f"{existing}\n{extra}".strip() if existing else extra
            record["extra"] = merged[:1000]
            record["extra_updated_at"] = datetime.now(UTC).isoformat()
            gemt_extra = record["extra"]
            _save(records)
    except _StateUnreadable as exc:  # self-safe: ulæselig state → eksplicit fejl eller tom visning, aldrig et gæt
        return {"status": "error", "error": str(exc)}
    return {"status": "ok", "wakeup_id": wakeup_id, "extra": gemt_extra}


def cancel_wakeup(wakeup_id: str) -> dict[str, Any]:
    """Cancel a pending wakeup in the caller's exact authenticated scope."""
    from core.services.self_wakeup_inbox_adapter import (
        active_canonical_claim_reason,
        capture_current_scope_strict,
        record_matches_scope,
    )
    try:
        with med_laas(_STATE_KEY):
            _sikker_skrivning()
            scope = capture_current_scope_strict()
            if scope is None:
                return {
                    "status": "error",
                    "error": "authenticated session scope required",
                    "reason": "invalid_scope",
                }
            records = _load()
            record = next((r for r in records if r.get("wakeup_id") == wakeup_id), None)
            if record is None:
                return {"status": "error", "error": "wakeup not found"}
            if not record_matches_scope(record, scope):
                return {
                    "status": "error",
                    "error": "wakeup not found in current scope",
                    "reason": "scope_mismatch",
                }
            active_claim = active_canonical_claim_reason(record)
            if active_claim is not None:
                _claim_reason, claim_detail = active_claim
                return {
                    "status": "error",
                    "reason": "active_run_cancel_unsupported",
                    "error": (
                        f"cannot cancel wakeup ({claim_detail}); "
                        "active run stop is unsupported"
                    ),
                }
            if record.get("status") != "pending" or record.get("m1_accepted"):
                return {
                    "status": "error",
                    "error": f"can't cancel wakeup with status={record.get('status')}",
                }
            record["status"] = "cancelled"
            record["cancelled_at"] = datetime.now(UTC).isoformat()
            _save(records)
    except _StateUnreadable as exc:  # self-safe: ulæselig state → eksplicit fejl eller tom visning, aldrig et gæt
        return {"status": "error", "error": str(exc)}
    try:
        from core.eventbus.bus import event_bus
        event_bus.publish("self_wakeup.cancelled", {"wakeup_id": wakeup_id})
    except Exception:  # noqa: BLE001
        pass
    return {"status": "ok", "wakeup_id": wakeup_id}


def marker_gateway_handoff(
    wakeup_id: str,
    *,
    registered: bool,
    status: str = "",
    reason: str = "",
    parked: bool = False,
    begin_due_notify: bool = False,
) -> dict[str, Any]:
    """Record canonical gateway registration/parking state under med_laas.

    Gateway registration is distinct from M1 acceptance/dispatch/terminal
    settlement: this helper never sets `dispatched=True`, `m1_accepted`, or
    `status='consumed'`. When `begin_due_notify=True`, it atomically verifies
    fresh fired status + fresh role/scope under `med_laas` and marks
    `due_notify_status='attempting'` WITHOUT setting `due_notified_at` until
    actual delivery succeeds via `record_due_notify_result`.
    """
    from core.services.self_wakeup_inbox_adapter import verify_record_fresh_authority

    should_notify = False
    try:
        with med_laas(_STATE_KEY):
            _sikker_skrivning()
            records = _load()
            record = next(
                (r for r in records if r.get("wakeup_id") == wakeup_id), None
            )
            if record is None:
                return {"status": "error", "error": "wakeup not found"}
            rec_status = str(record.get("status") or "")
            if begin_due_notify and rec_status != "fired":
                return {"status": "no-op", "wakeup_id": wakeup_id, "tilstand": rec_status}
            if rec_status not in ("pending", "fired") or record.get("m1_terminal"):
                return {"status": "no-op", "wakeup_id": wakeup_id, "tilstand": rec_status}
            now_iso = datetime.now(UTC).isoformat()
            if parked:
                record["gateway_parked"] = True
                record["gateway_parked_at"] = now_iso
                record["gateway_status"] = status or "parked"
                record["gateway_reason"] = reason or "parked"
                _save(records)
                return {
                    "status": "ok",
                    "wakeup_id": wakeup_id,
                    "parked": True,
                    "should_notify": False,
                }
            if begin_due_notify:
                ok_auth, auth_reason = verify_record_fresh_authority(record)
                if not ok_auth:
                    record["gateway_parked"] = True
                    record["gateway_parked_at"] = now_iso
                    record["gateway_status"] = "parked"
                    record["gateway_reason"] = auth_reason
                    _save(records)
                    return {
                        "status": "denied",
                        "wakeup_id": wakeup_id,
                        "reason": auth_reason,
                        "should_notify": False,
                    }
            if registered:
                if not record.get("gateway_registered"):
                    record["gateway_registered"] = True
                    record["gateway_registered_at"] = now_iso
                record["gateway_status"] = status or "queued"
                record["gateway_reason"] = reason
            if begin_due_notify:
                prev_notify = str(record.get("due_notify_status") or "")
                if not prev_notify and not record.get("due_notified_at"):
                    record["due_notify_status"] = "attempting"
                    record["due_notify_attempt_at"] = now_iso
                    record["due_notify_error"] = ""
                    should_notify = True
            _save(records)
    except _StateUnreadable as exc:  # self-safe: ulæselig state → eksplicit fejl eller tom visning, aldrig et gæt
        return {"status": "error", "error": str(exc)}
    return {
        "status": "ok",
        "wakeup_id": wakeup_id,
        "should_notify": should_notify,
    }


def record_due_notify_result(
    wakeup_id: str,
    *,
    status: str,
    reason: str = "",
    target: dict[str, Any] | None = None,
    park_unsupported: bool = False,
) -> dict[str, Any]:
    """Persist truthful post-effect due-notification outcome under med_laas.

    Only `status='delivered'` sets `due_notified_at`. Failed or unsupported
    attempts record truthful `due_notify_status` and leave `due_notified_at`
    as `None` so failed deliveries are never reported as delivered.
    """
    norm = str(status or "").strip().lower()
    if norm not in {"delivered", "failed", "unsupported", "unknown"}:
        norm = "unknown"
    try:
        with med_laas(_STATE_KEY):
            _sikker_skrivning()
            records = _load()
            record = next(
                (r for r in records if r.get("wakeup_id") == wakeup_id), None
            )
            if record is None:
                return {"status": "error", "error": "wakeup not found"}
            now_iso = datetime.now(UTC).isoformat()
            record["due_notify_status"] = norm
            if norm == "delivered":
                record["due_notified_at"] = now_iso
                record["due_notify_error"] = ""
                record["due_notify_target"] = dict(target or {})
            else:
                record["due_notified_at"] = None
                record["due_notify_error"] = str(reason or norm)[:200]
                if norm == "unsupported" and park_unsupported:
                    record["gateway_parked"] = True
                    record["gateway_parked_at"] = now_iso
                    record["gateway_status"] = "parked"
                    record["gateway_reason"] = str(reason or "unsupported_external_delivery")[:200]
            _save(records)
    except _StateUnreadable as exc:  # self-safe: ulæselig state → eksplicit fejl, aldrig et gæt
        return {"status": "error", "error": str(exc)}
    return {"status": "ok", "wakeup_id": wakeup_id, "due_notify_status": norm}


def marker_dispatch(
    wakeup_id: str,
    *,
    dispatched: bool,
    skip_reason: str = "",
) -> dict[str, Any]:
    """Legacy compatibility wrapper for skip markers; never marks M1 accepted.

    M1 acceptance (`dispatched=True` + `m1_accepted`) is exclusively committed
    by `self_wakeup_inbox_adapter.source_event(post, 'accepted')` with a fresh
    durable M1 claim.
    """
    if dispatched:
        return {
            "status": "error",
            "error": "dispatched state requires verified M1 accepted lifecycle callback",
            "reason": "m1_claim_required",
        }
    try:
        with med_laas(_STATE_KEY):
            _sikker_skrivning()
            records = _load()
            record = next(
                (r for r in records if r.get("wakeup_id") == wakeup_id), None
            )
            if record is None:
                return {"status": "error", "error": "wakeup not found"}
            status = str(record.get("status") or "")
            if status != "fired":
                return {"status": "no-op", "wakeup_id": wakeup_id, "tilstand": status}
            record["dispatch_skipped"] = True
            record["dispatch_skipped_at"] = datetime.now(UTC).isoformat()
            record["dispatch_skipped_reason"] = skip_reason or "unknown"
            _save(records)
    except _StateUnreadable as exc:  # self-safe: ulæselig state → eksplicit fejl, aldrig et gæt
        return {"status": "error", "error": str(exc)}
    return {"status": "ok", "wakeup_id": wakeup_id}


def forfaldne_ider() -> set[str]:
    """Id'erne dispatcheren skal tage nu: forfaldne `pending` og `fired` uden handoff."""
    now_iso = datetime.now(UTC).isoformat()
    try:
        records = _load()
    except Exception:  # noqa: BLE001
        return set()
    ud: set[str] = set()
    for r in records:
        status = str(r.get("status") or "")
        wid = str(r.get("wakeup_id") or "")
        if not wid:
            continue
        if status == "pending" and str(r.get("fire_at", "")) <= now_iso:
            ud.add(wid)
        elif (
            status == "fired"
            and not r.get("dispatched")
            and not r.get("dispatch_skipped")
            and not r.get("gateway_parked")
            and not r.get("m1_accepted")
            and not r.get("m1_terminal")
            and not (
                r.get("gateway_registered")
                and (
                    r.get("due_notified_at")
                    or str(r.get("due_notify_status") or "")
                    in {"delivered", "attempting", "failed", "unsupported", "unknown"}
                )
            )
        ):
            ud.add(wid)
    return ud


def er_stadig_fyret(wakeup_id: str) -> bool:
    """Står vækningen STADIG som `fired` (uden terminal afgørelse) i lageret?"""
    try:
        for r in _load():
            if r.get("wakeup_id") == wakeup_id:
                return (
                    str(r.get("status") or "") == "fired"
                    and not r.get("m1_terminal")
                )
    except Exception:  # noqa: BLE001
        return False
    return False


def list_wakeups(*, status: str | None = None, limit: int = 30) -> list[dict[str, Any]]:
    from core.services.self_wakeup_inbox_adapter import (
        capture_current_scope_strict,
        record_matches_scope,
    )
    scope = capture_current_scope_strict()
    if scope is None:
        return []
    records = [r for r in _load() if record_matches_scope(r, scope)]
    if status:
        records = [r for r in records if r.get("status") == status]
    records.sort(key=lambda r: str(r.get("scheduled_at", "")), reverse=True)
    return records[:limit]


def cleanup_old_wakeups(
    *,
    consumed_age_hours: int = 168,  # 7 days
    cancelled_age_hours: int = 168,
    stale_fired_age_hours: int = 24,
) -> dict[str, int]:
    """Ryd op i gamle consumed/cancelled/stale-fired wakeups.

    Args:
        consumed_age_hours: remove consumed entries older than this (default 7 dage)
        cancelled_age_hours: remove cancelled entries older than this (default 7 dage)
        stale_fired_age_hours: remove fired-but-never-consumed entries older than this (default 24h)

    Returns:
        {removed, remaining} — antal fjernede og tilbageværende wakeups
    """
    removed = 0
    kept: list[dict[str, Any]] = []
    try:
        with med_laas(_STATE_KEY):
            _sikker_skrivning()
            records = _load()
            now = datetime.now(UTC)

            for r in records:
                status = str(r.get("status") or "")
                if status == "consumed":
                    consumed_at = r.get("consumed_at")
                    if consumed_at:
                        try:
                            age = (now - datetime.fromisoformat(consumed_at)).total_seconds() / 3600
                            if age >= consumed_age_hours:
                                removed += 1
                                continue
                        except (ValueError, TypeError):  # self-safe: ulæseligt tidsstempel → posten beholdes, aldrig slettet på et gæt
                            pass
                elif status == "cancelled":
                    # Brug scheduled_at som proxy hvis cancelled_at ikke findes
                    cancelled_ref = r.get("cancelled_at") or r.get("scheduled_at") or ""
                    if cancelled_ref:
                        try:
                            age = (now - datetime.fromisoformat(cancelled_ref)).total_seconds() / 3600
                            if age >= cancelled_age_hours:
                                removed += 1
                                continue
                        except (ValueError, TypeError):  # self-safe: ulæseligt tidsstempel → posten beholdes, aldrig slettet på et gæt
                            pass
                elif status in ("failed", "interrupted", "parked"):
                    term_ref = (
                        r.get("failed_at")
                        or r.get("held_at")
                        or r.get("scheduled_at")
                        or ""
                    )
                    if term_ref:
                        try:
                            age = (now - datetime.fromisoformat(term_ref)).total_seconds() / 3600
                            if age >= cancelled_age_hours:
                                removed += 1
                                continue
                        except (ValueError, TypeError):  # self-safe: ulæseligt tidsstempel → posten beholdes, aldrig slettet på et gæt
                            pass
                elif status == "fired" and not r.get("consumed_at"):
                    fired_at = r.get("fired_at") or ""
                    if fired_at:
                        try:
                            age = (now - datetime.fromisoformat(fired_at)).total_seconds() / 3600
                            if age >= stale_fired_age_hours:
                                removed += 1
                                continue
                        except (ValueError, TypeError):  # self-safe: ulæseligt tidsstempel → posten beholdes, aldrig slettet på et gæt
                            pass
                kept.append(r)

            _save(kept)
    except _StateUnreadable as exc:
        logger.error("cleanup_old_wakeups: %s", exc)
        return {"removed": 0, "remaining": -1}

    logger.info("cleanup_old_wakeups: removed=%d, remaining=%d", removed, len(kept))
    return {"removed": removed, "remaining": len(kept)}


def tick_wakeup_cleanup() -> dict[str, int]:
    """Daemon tick — ryd op i gamle wakeups.

    Kører periodisk (default 60 min) for at forhindre wakeup-bloat.
    Returnerer antal fjernede og tilbageværende.
    """
    return cleanup_old_wakeups()


def _kun_denne_samtale(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Filter wakeups strictly to the current authenticated Chat/Code InboxScope.

    Legacy unbound records, foreign sessions, other tabs, expired records, and
    unauthenticated contexts never surface.
    """
    from core.services.self_wakeup_inbox_adapter import (
        capture_current_scope_strict,
        is_record_expired,
        record_matches_scope,
    )

    scope = capture_current_scope_strict()
    if scope is None:
        return []
    return [
        r for r in records
        if record_matches_scope(r, scope)
        and not is_record_expired(r)
        and not r.get("m1_terminal")
    ]


def self_wakeup_section() -> str | None:
    """Awareness section showing fired-but-not-consumed wakeups for current scope."""
    from core.services.self_wakeup_inbox_adapter import (
        capture_current_scope_strict,
        is_record_expired,
        record_matches_scope,
    )

    scope = capture_current_scope_strict()
    if scope is None:
        return None
    fired = due_wakeups(include_fired_unconsumed=True, scope=scope)
    fired = [
        r for r in fired
        if str(r.get("status") or "") == "fired"
        and record_matches_scope(r, scope)
        and not is_record_expired(r)
        and not r.get("m1_terminal")
    ]
    if not fired:
        return None
    lines = [f"⏰ Du planlagde {len(fired)} self-wakeup(s) der nu er klar:"]
    for r in fired[:3]:
        wid = str(r.get("wakeup_id", ""))
        prompt = str(r.get("prompt", ""))[:200]
        reason = str(r.get("reason", ""))
        reason_part = f" ({reason})" if reason else ""
        skip_part = ""
        if r.get("dispatch_skipped"):
            skip_part = (
                f" [IKKE dispatchet — {r.get('dispatch_skipped_reason') or 'ukendt'}; "
                "instrukserne står her, følg op selv]"
            )
        lines.append(f"  • {wid}{reason_part}{skip_part}: {prompt}")
        extra = str(r.get("extra") or "").strip()
        if extra:
            lines.append(f"      ↳ tilføjelse: {extra[:300]}")
    lines.append(
        "Når du har handlet på en af dem, brug `mark_wakeup_consumed(wakeup_id)` "
        "så den ikke gentager sig i din awareness."
    )
    scoped_all = [r for r in _load() if record_matches_scope(r, scope)]
    _n = bookinger_seneste_doegn(scoped_all, scope.session_id)
    if _n >= _MAX_PR_SAMTALE_PR_DOEGN // 2:
        lines.append(
            f"⚠️ Du har booket {_n} wakeups i DENNE samtale det seneste døgn "
            f"(loft {_MAX_PR_SAMTALE_PR_DOEGN}). Hver kvitteret vækning der "
            "booker en ny er en kæde, og hvert led skriver i Bjørns chat. "
            "Fandt kontrollen intet nyt, så book ikke en ny — luk den."
        )
    return "\n".join(lines)


# ── Tools ──────────────────────────────────────────────────────


def _exec_schedule_self_wakeup(args: dict[str, Any]) -> dict[str, Any]:
    from core.identity.workspace_context import (
        current_channel,
        current_role,
        current_session_id,
        current_user_display_name,
        current_user_id,
        current_workspace_name,
    )

    svar = schedule_self_wakeup(
        delay_seconds=int(args.get("delay_seconds") or 60),
        prompt=str(args.get("prompt") or ""),
        reason=str(args.get("reason") or ""),
        extra=str(args.get("extra") or ""),
        session_id=current_session_id() or None,
        user_id=current_user_id() or None,
        workspace_name=current_workspace_name() or None,
        user_display_name=current_user_display_name() or None,
        role=current_role() or None,
        context_channel=current_channel() or None,
    )
    # Peak-vaernet (7/10-2026): bookingen gaar igennem, men lander den i
    # myldretiden, staar det i svaret. Tidspunktet laeses fra den GEMTE record —
    # ikke regnet om her — saa varslet ikke kan drifte fra bookingen.
    from core.services.peak_hours import tilfoej_booking_varsel
    return tilfoej_booking_varsel(svar, (svar.get("wakeup") or {}).get("fire_at"))


def _exec_list_self_wakeups(args: dict[str, Any]) -> dict[str, Any]:
    from core.services.self_wakeup_inbox_adapter import capture_current_scope_strict
    from core.util.timezone import dk_label
    if capture_current_scope_strict() is None:
        return {
            "status": "error",
            "error": "authenticated session scope required",
            "reason": "invalid_scope",
            "wakeups": [],
        }
    wakeups = [
        {**w, "fire_at_dk": dk_label(str(w.get("fire_at") or ""))}
        for w in list_wakeups(
            status=args.get("status"),
            limit=int(args.get("limit") or 30),
        )
    ]
    return {
        "status": "ok",
        "wakeups": wakeups,
    }


def _exec_cancel_self_wakeup(args: dict[str, Any]) -> dict[str, Any]:
    return cancel_wakeup(str(args.get("wakeup_id") or ""))


def _exec_mark_wakeup_consumed(args: dict[str, Any]) -> dict[str, Any]:
    return mark_wakeup_consumed(str(args.get("wakeup_id") or ""))


def _exec_add_wakeup_extra(args: dict[str, Any]) -> dict[str, Any]:
    return add_wakeup_extra(
        str(args.get("wakeup_id") or ""),
        str(args.get("extra") or ""),
    )


SELF_WAKEUP_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "schedule_self_wakeup",
            "description": (
                "Schedule a self-wakeup: when delay_seconds passes, the prompt "
                "surfaces in your awareness so you can resume that line of "
                "thought. Equivalent to Claude Code's ScheduleWakeup but "
                "persistent across restarts. Use for: 'wait 5 min then check X', "
                "'remind me to ask the user Y in 1 hour'. Bounded to "
                "60-86400 seconds (1 min - 24 hours)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "delay_seconds": {"type": "integer"},
                    "prompt": {"type": "string", "description": "What to resume / do when waking."},
                    "reason": {"type": "string", "description": "Short label for telemetry."},
                    "extra": {
                        "type": "string",
                        "description": (
                            "Optional extra note carried with the wakeup — surfaces "
                            "in awareness and in the dispatched self-directive."
                        ),
                    },
                },
                "required": ["delay_seconds", "prompt"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_self_wakeups",
            "description": "List your queued/fired/consumed self-wakeups. Optional status filter.",
            "parameters": {
                "type": "object",
                "properties": {
                    "status": {"type": "string", "enum": ["pending", "fired", "consumed", "cancelled"]},
                    "limit": {"type": "integer"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "cancel_self_wakeup",
            "description": "Cancel a pending wakeup before it fires.",
            "parameters": {
                "type": "object",
                "properties": {"wakeup_id": {"type": "string"}},
                "required": ["wakeup_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "mark_wakeup_consumed",
            "description": "Mark a fired wakeup as consumed so it doesn't re-surface in awareness.",
            "parameters": {
                "type": "object",
                "properties": {"wakeup_id": {"type": "string"}},
                "required": ["wakeup_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_wakeup_extra",
            "description": (
                "Append an extra note to a queued or fired wakeup so it carries "
                "into awareness and the dispatched directive. Use when the user "
                "adds something right after a turn that belongs to the wakeup."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "wakeup_id": {"type": "string"},
                    "extra": {"type": "string", "description": "Note to append."},
                },
                "required": ["wakeup_id", "extra"],
            },
        },
    },
]
