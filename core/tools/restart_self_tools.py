"""Schedule a version-pinned restart. Only verified outcomes reach the session."""
from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

from core.runtime.config import JARVIS_HOME

logger = logging.getLogger(__name__)

PENDING_RESTART_FILE = Path(JARVIS_HOME) / "state" / "pending_restart_confirmation.json"

ALLOWED_SERVICES = {"jarvis-api", "jarvis-runtime"}

RESTART_SELF_TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "restart_self",
            "description": (
                "Deploy current HEAD with defer_until_idle=true. Shares the deploy lock "
                "and checks live versions. Already current services are skipped. "
                "Use maintenance=true only for an explicitly requested restart of the same version."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "services": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Service names to restart. Default: ['jarvis-api', 'jarvis-runtime']",
                        "default": ["jarvis-api", "jarvis-runtime"],
                    },
                    "channel": {
                        "type": "string",
                        "description": "Channel for confirmation after restart (discord, telegram, webchat). Default: discord",
                        "default": "discord",
                    },
                    "defer_until_idle": {
                        "type": "boolean",
                        "description": (
                            "Vent til der IKKE koerer noget — hverken din EGEN "
                            "tur eller en ANDEN session — og genstart saa. "
                            "Brug denne naar genstarten ikke kan vente paa at "
                            "du svarer — den draeber ALDRIG turen og giver "
                            "derfor intet dublet-svar. I stedet for et antal "
                            "sekunder venter den paa et faktum: at ingen "
                            "koersler er i live. Koerer der stadig nogen naar "
                            "vinduet lober ud, ABBRYDES genstarten (den "
                            "udskydes, den draeber ikke)."
                        ),
                        "default": False,
                    },
                    "maintenance": {
                        "type": "boolean",
                        "description": "Genstart også samme version ved udtrykkelig vedligeholdelse. Venter stadig på idle med defer_until_idle.",
                        "default": False,
                    },
                    "force": {
                        "type": "boolean",
                        "description": (
                            "Genstart OGSAA hvis der koerer noget. Uden den "
                            "svarer vaerktoejet med hvad der koerer, saa du kan "
                            "vente. Med den bliver koerslerne stemplet "
                            "'api-nedlukning' — og det er dét der faar Bjoern "
                            "til at skrive «Forsæt»."
                        ),
                        "default": False,
                    },
                    "message": {
                        "type": "string",
                        "description": "Custom confirmation message. Default: auto-generated.",
                        "default": "",
                    },
                },
                "required": [],
            },
        },
    }
]


def _aktive_koersler(graense: int = 5) -> list[dict[str, str]]:
    """Hvilke synlige koersler LEVER lige nu?

    Tabellen kan ikke svare paa det. `visible_runs.status` bliver staaende paa
    `running` indtil noget rydder den, og der findes intet heartbeat i raekken
    — den har hverken `updated_at` eller andet der bevaeger sig. Derfor spoerger
    vi `is_visible_run_alive()`, som modulet selv kalder «den AUTORITATIVE
    liveness-test — CROSS-PROCES»: den laeser `last_activity_at` fra den DELTE
    tilstand, som et levende run toucher hvert par sekunder, med en
    stale-taerskel paa 75 sekunder.

    HER STOD FOER ET ALDERSLOFT PAA ÉN TIME (30/9-2026). Det var en proxy for
    det samme spoergsmaal, opfundet fordi forfatteren vidste at tabellen lyver
    — og proxyen fejler i begge retninger:

      * den slap et run paa TRE MINUTTER igennem som «levende», mens
        `is_visible_run_alive` sagde False. Det blokerede en noedvendig
        genstart, maalt samme dag;
      * og den ville lade et run der HAR koert over en time — og stadig lever —
        slippe forbi vagten, hvilket er den fejl vagten findes for.

    Samme dag stod en `autonomous`-raekke `running` i 191 minutter uden ét spor
    i journalen. Loftet skjulte den; heartbeatet doemte den doed med det samme.
    Raekken ryddes foerst af `_ryd_visible_drift` ved 6-timers-graensen — tre
    forskellige tal for det samme, hvoraf kun ét maaler noget.

    Selv-sikker: kan vi ikke spoerge, svarer vi TOMT — altsaa «ingen kendte».
    En vagt der blokerer paa sin egen fejl ville goere en noedvendig genstart
    umulig, og det er vaerre end den fejl den beskytter mod.
    """
    try:
        from core.runtime.db import connect
        from core.services.visible_runs import is_visible_run_alive
        with connect() as conn:
            raekker = conn.execute(
                "SELECT run_id, substr(text_preview, 1, 60) FROM visible_runs "
                "WHERE status = 'running' AND (finished_at IS NULL OR "
                "finished_at = '') "
                "ORDER BY started_at DESC LIMIT ?",
                (int(graense),),
            ).fetchall()
        # Tabellen giver KANDIDATER; heartbeatet giver svaret.
        from core.services.visible_preview_crypto import laesbaar_preview
        return [
            {"run_id": str(r[0]),
             "preview": str(laesbaar_preview(r[1]) or "")}
            for r in raekker
            if is_visible_run_alive(str(r[0]))
        ]
    except Exception:
        logger.debug("restart_self: kunne ikke slaa aktive koersler op",
                     exc_info=True)
        return []


def _andre_aktive_koersler(egen_run_id: str, graense: int = 5) -> list[dict[str, str]]:
    """Levende koersler UD OVER min egen (13/10-2026).

    Den udskudte genstart venter nu paa at ALLE koersler er faerdige — ikke kun
    mit eget run. Uden dette svar vidste jeg ikke hvad genstarten stod og ventede
    paa, og et svar der ikke kan ses er et svar man ikke kan stole paa.
    """
    return [
        k for k in _aktive_koersler(graense)
        if str(k.get("run_id") or "") != str(egen_run_id or "")
    ]


def _head() -> str:
    """Bind the request to the checkout at scheduling time, never to BOOT_COMMIT."""
    root = Path(__file__).resolve().parents[2]
    return subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True,
                          text=True, timeout=5, check=True).stdout.strip()


def _exec_restart_self(args: dict[str, Any]) -> dict[str, Any]:
    services = args.get("services") or ["jarvis-api", "jarvis-runtime"]
    channel = args.get("channel") or "discord"
    custom_message = args.get("message") or ""

    # Validate — only allow known Jarvis services
    services = list(dict.fromkeys(s for s in services if s in ALLOWED_SERVICES))
    if not services:
        return {
            "status": "error",
            "error": "No valid services. Allowed: jarvis-api, jarvis-runtime",
        }

    # 0. Koerer der noget lige nu?
    #
    # Maalt 13/9-2026: SYV nedlukninger paa 75 minutter, FEM draebte koersler.
    # To af dem havde preview'et «Forsæt» — altsaa den besked Bjoern skriver
    # NAAR en koersel er doed. Baade denne vej og mine egne ssh-genstarter
    # spurgte ikke foerst.
    #
    # Vagten AFVISER ikke; den svarer med hvad der koerer, saa Jarvis selv kan
    # vaelge at vente. En genstart der bare naegter ville han omgaa ad en anden
    # vej, og saa er vi vaerre stillet end nu.
    # 3/10-2026: `defer_until_idle` skal springe vagten over.
    #
    # Vagten spoerger «koerer der noget nu?». Med defer er svaret JA — det er
    # MIN egen tur, og det er praecis derfor vi venter. At afvise dér er
    # bagvendt: den naegter paa det faktum den skulle vente paa. Maalt samme
    # dag: vaerktoejet svarede «der koerer noget lige nu» og pegede paa den tur
    # der kaldte det, saa den udskudte sti blev aldrig naaet.
    #
    # 13/10-2026: vagten bliver ogsaa sprunget over naar en ANDEN session
    # koerer — men svaret er ikke laengere «saa koer bare». Den udskudte sti
    # tager selv ansvaret: `deferred_restart.py` venter nu paa at ALLE koersler
    # er faerdige og ABBRYDER hvis nogen stadig koerer naar vinduet lober ud.
    # (Bjoern: «den der checker om turen er slut foer genstart udvides.. du
    # draebte lige en anden session.»)
    _defer = bool(args.get("defer_until_idle"))
    if not bool(args.get("force")) and not _defer:
        aktive = _aktive_koersler()
        if aktive:
            return {
                "status": "afvist",
                "grund": "der koerer noget lige nu",
                "aktive": aktive,
                "raad": "vent til de er faerdige, eller kald igen med force=true "
                        "hvis genstarten ikke kan vente. De bliver stemplet "
                        "'api-nedlukning'.",
            }

    # 1. Write pending confirmation file
    #
    # 13/10-2026: SAMTALEN med i filen. Foer bar bekræftelsen kun en kanal
    # (Discord), ikke den samtale genstarten blev bedt om i. Bjørn: «den
    # verifikation burde lande i den session genstartet blev sendt fra.»
    # Konteksten fanges HER, hvor den er levende — ved opstart er den væk, og
    # et gæt på hvilken samtale det gjaldt er værre end intet svar.
    try:
        from core.identity.workspace_context import (
            current_session_id as _csid,
            current_user_id as _cuid,
        )
        _session_id = str(_csid() or "")
        _user_id = str(_cuid() or "")
    except Exception:
        _session_id = ""
        _user_id = ""
    confirmation = {
        "timestamp": time.time(),
        "services": services,
        "channel": channel,
        "custom_message": custom_message,
        "session_id": _session_id,
        "user_id": _user_id,
    }
    from scripts import restart_coordination as coordinator
    from core.services.run_autonomy_context import current_run_id
    _rid = str(current_run_id() or "") if _defer else ""
    root = Path(__file__).resolve().parents[2]
    request = uuid.uuid4().hex
    pending = coordinator.waiting(request)
    try:
        target = _head()
        if len(target) != 40 or any(c not in "0123456789abcdef" for c in target):
            raise ValueError("Ingen gyldig Git-revision")
        pending.parent.mkdir(parents=True, exist_ok=True)
        pending.write_text(json.dumps(confirmation))
        command = [sys.executable, str(root / "scripts/deferred_restart.py"), _rid, ",".join(services), "5"]
        env = dict(os.environ, JARVIS_DEPLOY_REPO=str(root), JARVIS_DEPLOY_EXPECTED_OID=target,
                   JARVIS_RESTART_REQUEST=request,
                   JARVIS_RESTART_MAINTENANCE="1" if (not _defer and args.get("force")) or args.get("maintenance") is True else "0",
                   JARVIS_RESTART_IMMEDIATE="")
        if not _defer:
            # Preserve the explicit operator path and its delay, but take the same lock.
            env["JARVIS_RESTART_IMMEDIATE"] = "force" if args.get("force") else "check"
            command = ["bash", "-c", 'sleep 3 && exec "$@"', "restart", *command]
        proc = subprocess.Popen(command, env=env, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, start_new_session=True)
    except Exception as exc:
        pending.unlink(missing_ok=True)
        return {"status": "error", "error": f"Failed to schedule restart: {exc}"}
    if _defer:
        logger.info("restart_self: deferred restart scheduled pid=%s run_id=%s", proc.pid, _rid)
        andre = _andre_aktive_koersler(_rid)
        return {
            "status": "ok",
            "scheduled": True,
            "deferred": True,
            "run_id": _rid,
            "services": services,
            "pid": proc.pid,
            "channel": channel,
            "andre_koersler": andre,
            "note": (
                f"Kontrollerer {target[:9]} naar INGEN koersler er i live — hverken min tur "
                "eller en anden session. Samme version springes over uden maintenance."
                + (f" Venter ogsaa paa: {', '.join(k['run_id'][:12] for k in andre)}."
                   if andre else "")
            ),
        }
    return {
        "status": "ok",
        "scheduled": True,
        "services": services,
        "pid": proc.pid,
        "delay_seconds": 3,
        "channel": channel,
    }


def _wait_for_gateway_connected(max_wait: float = 40.0, interval: float = 2.0) -> bool:
    """Vent på at Discord gateway er connected efter restart.

    Gateway'en startes i en baggrundstråd under lifespan startup og tager
    typisk 5-20s at connecte (on_ready). I stedet for at prøve at sende
    og tjekke fejl, venter vi på at get_discord_status() rapporterer
    connected=True. Dette er mere robust fordi:
    - Ingen afhængighed af runtime process (som måske genstartes)
    - Læser direkte fra gateway-thread'ens _status dict i samme proces
    - 40s timeout giver god margin til Discord rate limits
    """
    from core.services.discord_gateway import get_discord_status

    start = time.monotonic()
    while time.monotonic() - start < max_wait:
        status = get_discord_status()
        if status.get("connected") and not status.get("stale"):
            elapsed = time.monotonic() - start
            logger.info("restart confirmation: discord connected after %.1fs", elapsed)
            return True
        time.sleep(interval)

    logger.warning("restart confirmation: discord NOT connected after %.1fs", max_wait)
    return False


def _send_discord_restart_msg(base_msg: str) -> bool:
    """Send restart-bekræftelse til Bjørn via Discord DM.

    Discord gateway skal være connected før kald — _wait_for_gateway_connected
    skal returnere True først.
    """
    from core.services.discord_gateway import send_dm_to_owner

    try:
        result = send_dm_to_owner(base_msg, timeout=15.0)
        if isinstance(result, dict) and result.get("status") in ("ok", "sent"):
            logger.info("restart confirmation: discord DM sent successfully")
            return True
        reason = result.get("reason", "ukendt") if isinstance(result, dict) else str(result)
        logger.warning("restart confirmation: discord DM failed: %s", reason)
        return False
    except Exception as exc:
        logger.warning("restart confirmation: discord DM exception: %s", exc)
        return False


def _try_fallback_channels(base_msg: str) -> bool:
    """Forsøg at sende restart-bekræftelse via Telegram eller ntfy som fallback.

    Kaldes når Discord gateway ikke kunne connecte eller sende.
    """
    # Forsøg Telegram
    try:
        from core.services.telegram_gateway import send_message as tg_send
        result = tg_send(base_msg)
        if isinstance(result, dict) and result.get("status") == "sent":
            logger.info("restart confirmation: sent via Telegram fallback")
            return True
        logger.info("restart confirmation: Telegram fallback failed: %s", result)
    except Exception as exc:
        logger.info("restart confirmation: Telegram fallback exception: %s", exc)

    # Sidste udvej: gennem routeren (device-aware, ntfy som bageste led)
    try:
        from core.services.alarm_ud import send_alert
        ok = send_alert(titel="Jarvis genstartet", tekst=base_msg,
                        slags="infra_security", importance="high")
        if ok:
            logger.info("restart confirmation: sent via router")
            return True
        logger.info("restart confirmation: router kunne ikke levere")
    except Exception as exc:
        logger.info("restart confirmation: router exception: %s", exc)

    return False


def _claim_restart_file() -> Path | None:
    """Atomic claim af restart-confirmation-fil — kun én uvicorn worker vinder.

    Brug: når jarvis-api kører med --workers 4, vil 4 worker-processer hver
    kalde send_pending_restart_confirmation ved startup. Uden en claim-mekanisme
    sender alle 4 beskeden uafhængigt (= duplikater).

    Løsning: atomisk rename via os.rename(). Den worker der først får lov at
    omdøbe filen til .claimed, vinder. Resten ser den ikke længere på den
    oprindelige sti og afbryder stille.

    Returns: stien til den claimede fil (skal slettes af kaldende worker),
    eller None hvis en anden worker allerede har claimet.
    """
    if not PENDING_RESTART_FILE.exists():
        return None

    claimed_path = PENDING_RESTART_FILE.with_name(
        f"pending_restart_confirmation.{os.getpid()}.claimed.json"
    )
    try:
        os.rename(str(PENDING_RESTART_FILE), str(claimed_path))
    except FileNotFoundError:
        return None  # En anden worker nåede først
    except OSError:
        return None  # Race tabt

    logger.info("restart confirmation: claimed file as pid=%s", os.getpid())
    return claimed_path


def _genstart_bruger_id(user_id: str = "") -> str:
    """Bruger-id til indbakke-posten — fanget ved genstart, ellers ejeren."""
    b = str(user_id or "").strip()
    if b:
        return b
    try:
        from core.services.inbox_state import bruger_for_workspace
        from core.identity.workspace_context import current_workspace_name
        b = bruger_for_workspace(current_workspace_name() or "")
        if b:
            return b
        return bruger_for_workspace("bjorn")
    except Exception as exc:
        logger.debug("restart confirmation: kunne ikke slaa bruger op: %s", exc)
        return ""


def _lever_til_samtalen(
    besked: str, *, session_id: str, user_id: str, services: list[str],
) -> bool:
    """Verifikationen til den SAMTALE genstarten blev sendt fra.

    Bjørn 13/10-2026: «den verifikation burde lande i den session genstartet
    blev sendt fra.. genstart <-> verifikation -> inbox aktive/idle wakeup».

    Rækkefølgen er med vilje:

      1. INDBakken FØRST — durabel, synlig i prompten uanset om samtalen
         stadig findes når nogen kigger.
      2. Derefter samtalen, gennem `send_session_notification` — som ER
         aktiv/idle-mekanikken: er samtalen aktiv, køes beskeden og flushes
         når turen er omme; er den idle, leveres den straks.

    `push=False`: verifikationen er informerende og hører i samtalen. En
    mobil-push for hver genstart ville være støj, og Bjørn bad om det
    MODSATTE af en kanal udenom.
    """
    bruger = _genstart_bruger_id(user_id)

    # 1. Indbakken (durabel). Kildetypen `genstart` står i
    #    IKKE_GATENDE_KILDETYPER: posten er synlig, men kan aldrig nægte en
    #    mutation — en post fra et AFLUTTET run må ikke lamme det næste.
    if bruger:
        try:
            from core.services.inbox_state import registrer_kilde
            registrer_kilde(
                bruger_id=bruger,
                kildetype="genstart",
                kilde_id=f"genstart-{session_id}",
                beskrivelse=besked,
            )
        except Exception:
            logger.warning("restart confirmation: kunne ikke skrive til indbakken",
                           exc_info=True)

    # 2. Samtalen — aktiv/idle-bevidst.
    try:
        from core.services.notification_bridge import (
            delivery_succeeded,
            send_session_notification,
        )
        r = send_session_notification(
            besked,
            session_id=session_id,
            user_id=bruger or None,
            source="genstart",
            push=False,
        )
        return bool(delivery_succeeded(r))
    except Exception as exc:
        logger.warning("restart confirmation: samtale-levering fejlede: %s", exc)
        return False


def send_pending_restart_confirmation() -> None:
    """On startup, check for a pending restart confirmation file and send it.

    Flow:
    0. Atomisk claim af filen (kun én uvicorn worker vinder)
    1. Discord: vent på gateway connected (op til 40s) → send DM
    2. Hvis Discord fejler: prøv Telegram fallback
    3. Hvis Telegram også fejler: prøv ntfy push notifikation
    4. Hvis alt fejler: behold filen med retry-tæller (max 3)
    5. Filen slettes KUN når en kanal har sendt succesfuldt

    Problemet før: send_dm_to_owner blev kaldt før Discord gateway'en var
    færdig med at connecte (= silent failure). Nu venter vi på connected
    status før vi prøver at sende, med op til 40s margin.
    """
    from scripts import restart_coordination as coordinator
    if (coordinator.STATE / "deploy-inflight.json").exists():
        # Never block /health waiting for our own startup.
        import threading
        def finish():
            coordinator.recover()
            deliver_verified_restarts()
        threading.Thread(target=finish, daemon=True, name="restart-recovery").start()
    else:
        deliver_verified_restarts()
    claimed = _claim_restart_file()
    if claimed is not None:
        _deliver_restart_file(claimed)


def deliver_verified_restarts() -> None:
    """One claim per verified request, even with multiple API workers."""
    from scripts import restart_coordination as coordinator
    for ready in coordinator.STATE.glob("restart-*.ready"):
        claimed = ready.with_suffix(f".{os.getpid()}.claimed")
        try:
            ready.rename(claimed)
        except FileNotFoundError:  # En anden worker har allerede taget denne kvittering.
            continue
        _deliver_restart_file(claimed)


def _deliver_restart_file(claimed_path: Path) -> None:
    """Preserve the originating session, including on retry."""
    retry = PENDING_RESTART_FILE
    if claimed_path.name.startswith("restart-"):
        retry = claimed_path.with_suffix("").with_suffix(".ready")
    try:
        data = json.loads(claimed_path.read_text())
    except Exception as e:
        logger.warning("restart confirmation: failed to read claimed file: %s", e)
        claimed_path.unlink(missing_ok=True)
        return

    channel = data.get("channel", "discord")
    custom_message = data.get("custom_message", "")
    services = data.get("services", [])
    retries = data.get("retries", 0)
    session_id = str(data.get("session_id") or "")
    user_id = str(data.get("user_id") or "")

    base_msg = custom_message or f"Restart af {', '.join(services)} gennemført — jeg er tilbage."

    sent_ok = False

    # 13/10-2026: verifikationen hører i SAMTALEN, ikke i en kanal. Kender vi
    # samtalen, er Discord ikke længere førstevalget — den er reservevejen for
    # det tilfælde hvor samtalen er væk.
    if session_id:
        sent_ok = _lever_til_samtalen(
            base_msg, session_id=session_id, user_id=user_id, services=services,
        )
        if sent_ok:
            logger.info("restart confirmation: leveret til samtalen %s", session_id[:12])

    try:
        if sent_ok:
            pass  # allerede leveret til samtalen
        elif channel == "telegram":
            from core.services.telegram_gateway import send_message as tg_send
            result = tg_send(base_msg)
            sent_ok = isinstance(result, dict) and result.get("status") == "sent"
            if not sent_ok:
                logger.warning("restart confirmation: telegram failed: %s", result)
        else:
            if _wait_for_gateway_connected(max_wait=40.0, interval=2.0):
                sent_ok = _send_discord_restart_msg(base_msg)
            else:
                logger.warning("restart confirmation: discord gateway not ready, trying fallbacks")

            if not sent_ok:
                logger.info("restart confirmation: trying fallback channels...")
                sent_ok = _try_fallback_channels(base_msg)

        if sent_ok:
            claimed_path.unlink(missing_ok=True)
            logger.info("restart confirmation: claimed file deleted — confirmation sent")
        else:
            if retries < 3:
                data["retries"] = retries + 1
                # Genopret filen på den oprindelige sti til næste startup
                try:
                    claimed_path.write_text(json.dumps(data, indent=2))
                    claimed_path.replace(retry)
                    logger.info(
                        "restart confirmation: recreated file for retry %d/3",
                        retries + 1,
                    )
                except Exception as _write_err:
                    logger.warning("restart confirmation: failed to recreate retry file: %s", _write_err)
                claimed_path.unlink(missing_ok=True)
            else:
                logger.error(
                    "restart confirmation: max retries (3) reached — "
                    "confirmation never sent. Deleting file."
                )
                claimed_path.unlink(missing_ok=True)

    except Exception as e:
        logger.warning("restart confirmation: unexpected error: %s", e)
        claimed_path.unlink(missing_ok=True)
