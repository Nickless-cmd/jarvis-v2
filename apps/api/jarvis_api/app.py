from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from apps.api.jarvis_api.ui_static import DeskUiFiles, ui_build_dir
from apps.api.jarvis_api.mcp_slash_rewrite import McpSlashRewrite



from core.services.heartbeat_runtime import (
    start_heartbeat_scheduler,
    stop_heartbeat_scheduler,
)
from core.services.notification_bridge import (
    start_notification_bridge,
    stop_notification_bridge,
)
from core.services.scheduled_tasks import (
    start_scheduled_tasks_service,
    stop_scheduled_tasks_service,
)
from core.services.recurring_tasks import start_recurring_tasks_service
from core.services.runtime_hook_runtime import (
    start_runtime_hook_runtime,
    stop_runtime_hook_runtime,
)
from core.services.approval_feedback_subscriber import (
    start_approval_feedback_subscriber,
    stop_approval_feedback_subscriber,
)
from core.services.inner_voice_notifier import (
    start_inner_voice_notifier,
    stop_inner_voice_notifier,
)
from core.services.mood_regulator_subscriber import (
    start_mood_regulator_subscriber,
    stop_mood_regulator_subscriber,
)
from core.services.semantic_indexer import (
    start_semantic_indexer,
    stop_semantic_indexer,
)
from core.services.mood_oscillator import (
    register_event_listeners as start_mood_listener,
    stop_event_listeners as stop_mood_listener,
)
from core.services.emotion_concepts import (
    register_event_listeners as start_emotion_concept_listener,
    stop_event_listeners as stop_emotion_concept_listener,
)
from core.services.global_workspace import (
    register_event_listeners as start_global_workspace_listener,
    stop_event_listeners as stop_global_workspace_listener,
)
from core.coding_lane.auto_reviewer import (
    register_event_listeners as start_coding_lane_reviewer,
    stop_event_listeners as stop_coding_lane_reviewer,
)
from core.services.run_closure_gate import (
    start_run_closure_gate,
    stop_run_closure_gate,
)
from core.services.metacognition_signal_tracker import (
    start_metacognition_tracker,
    stop_metacognition_tracker,
)
from core.services.theory_of_mind import (
    start_theory_of_mind_tracker,
    stop_theory_of_mind_tracker,
)
from core.services.spatial_entity_ledger import (
    start_spatial_entity_ledger,
    stop_spatial_entity_ledger,
)
from core.services.session_inbox import (
    start_session_inbox,
    stop_session_inbox,
)
from core.services.post_run_compaction import (
    start_post_run_compaction,
    stop_post_run_compaction,
)
from core.services.auto_remember_subscriber import (
    start_auto_remember_subscriber,
    stop_auto_remember_subscriber,
)
from core.services.daily_journal import (
    start_daily_journal_daemon,
    stop_daily_journal_daemon,
)
from core.services.discord_gateway import (
    start_discord_gateway,
    stop_discord_gateway,
)
from core.services.telegram_gateway import (
    start_telegram_gateway,
    stop_telegram_gateway,
)
from core.services.voice_daemon import (
    start_voice_daemon,
    stop_voice_daemon,
)
from apps.api.jarvis_api.routes.attachments import router as attachments_router
from apps.api.jarvis_api.routes.composer_suggest_routes import (
    router as composer_suggest_router,
)
from apps.api.jarvis_api.routes.workbench import router as workbench_router
from apps.api.jarvis_api.routes.companion import router as companion_router
from apps.api.jarvis_api.routes.files import router as files_router
from apps.api.jarvis_api.routes.visning import router as visning_router
from apps.api.jarvis_api.routes.chat import router as chat_router
from apps.api.jarvis_api.routes.chat_run_streams import (
    router as chat_run_streams_router,
)
from apps.api.jarvis_api.routes.chat_workspace_trust import (
    router as chat_workspace_trust_router,
)
from apps.api.jarvis_api.routes.chat_inbox import (
    router as chat_inbox_router,
)
from apps.api.jarvis_api.routes.review import router as review_router
from apps.api.jarvis_api.routes.mobile_memory import router as mobile_memory_router
from apps.api.jarvis_api.routes.family_sharing import router as family_sharing_router
from apps.api.jarvis_api.routes.chat_stream_v2 import router as chat_stream_v2_router
from apps.api.jarvis_api.routes.flade_deferred_turn import (
    router as flade_deferred_turn_router,
)
from apps.api.jarvis_api.routes.cowork import router as cowork_router
from apps.api.jarvis_api.routes.plugins import router as plugins_router
from apps.api.jarvis_api.routes.totp import router as totp_router
from apps.api.jarvis_api.routes.account import router as account_router
from apps.api.jarvis_api.routes.transcribe import router as transcribe_router
from apps.api.jarvis_api.routes.health import router as health_router
from apps.api.jarvis_api.routes.jarvisx import router as jarvisx_router
from apps.api.jarvis_api.routes.status import router as status_router
from apps.api.jarvis_api.routes.peak import router as peak_router
from apps.api.jarvis_api.routes.sensory import router as sensory_router
from apps.api.jarvis_api.routes.live import router as live_router
from apps.api.jarvis_api.routes.browser_stream import router as browser_stream_router
from apps.api.jarvis_api.routes.mermaid_diagram import router as mermaid_diagram_router
from apps.api.jarvis_api.routes.desktop_stream import router as desktop_stream_router
from apps.api.jarvis_api.routes.jarvisx_bridge import router as jarvisx_bridge_router
from apps.api.jarvis_api.routes.tts import router as tts_router
from apps.api.jarvis_api.routes.voice_live import router as voice_live_router
from apps.api.jarvis_api.routes.mission_control import router as mc_router
from apps.api.jarvis_api.routes.interlanguage_blind import router as interlanguage_blind_router
from apps.api.jarvis_api.routes.cheap_balancer import router as cheap_balancer_router
from apps.api.jarvis_api.routes.provider_registry import router as provider_registry_router
from apps.api.jarvis_api.routes.cheap_lane_control import router as cheap_lane_control_router
from apps.api.jarvis_api.routes.agent_pool import router as agent_pool_router
from apps.api.jarvis_api.routes.agent_pool_control import router as agent_pool_control_router
from apps.api.jarvis_api.routes.agent_approvals import router as agent_approvals_router
from apps.api.jarvis_api.routes.agent_contract_view import router as agent_contract_view_router
from apps.api.jarvis_api.routes.chat_projects import router as chat_projects_router
from apps.api.jarvis_api.routes.chat_documents import router as chat_documents_router
from apps.api.jarvis_api.routes.agentic_guards import router as agentic_guards_router
from apps.api.jarvis_api.routes.tool_router import router as tool_router_router
from apps.api.jarvis_api.routes.anthropic_compat import router as anthropic_compat_router
from apps.api.jarvis_api.routes.openai_compat import router as openai_compat_router
from apps.api.jarvis_api.routes.openai_auth import router as openai_auth_router
from apps.api.jarvis_api.routes.system_health import router as system_health_router
from apps.api.jarvis_api.routes.internal_discord import router as internal_discord_router
from apps.api.jarvis_api.routes.internal_errors import router as internal_errors_router
from apps.api.jarvis_api.routes.internal_run_stream import (
    router as internal_run_stream_router,
)
from apps.api.jarvis_api.routes.routines import router as routines_router
from apps.api.jarvis_api.mcp_server import create_mcp_app
from core.eventbus.bus import event_bus
from core.identity.workspace_bootstrap import ensure_default_workspace
from core.runtime.bootstrap import ensure_runtime_dirs
from core.runtime.db import init_db
from core.services import flade_action_receipt

logger = logging.getLogger("uvicorn.error")


def _runtime_services_enabled() -> bool:
    raw = str(os.getenv("JARVIS_ENABLE_RUNTIME_SERVICES", "1")).strip().lower()
    return raw not in {"0", "false", "no", "off"}


def wire_root_logging() -> dict[str, int]:
    """Giv modul-loggere et sted at lande. Uden dette er de ALLE stumme.

    uvicorn opsætter kun sine EGNE loggere (`uvicorn`, `uvicorn.error`,
    `uvicorn.access`). Der er ingen rod-konfiguration i processen, så enhver
    `logging.getLogger(__name__)` — 364 moduler i core/services alene — skriver
    ud i ingenting. Ikke som en fejl; som tavshed.

    Det kostede konkret: det agentiske loop har hele tiden skrevet
    «agentic-loop-exit run_id=… reason=…» ved HVER kørsel, og den linje er gået
    i gulvet hver gang. Bjørn jagtede «cutoff» i dagevis mens systemet regnede
    årsagen ud og smed den væk.

    Fikset ét sted frem for i 364 filer: rod-loggeren låner uvicorns handlers,
    så modulnavne bevares (de er brugbare at filtrere på) og linjerne faktisk
    kommer ud. Tredjeparts-biblioteker holdes på WARNING — ellers drukner vores
    egne linjer i deres, og så har vi byttet én slags tavshed for en anden.
    """
    root = logging.getLogger()
    # Handleren sidder på «uvicorn», IKKE på «uvicorn.error». Sidstnævnte har en
    # tom .handlers og propagerer op — derfor virker den at logge på, og derfor
    # gav et naivt opslag på «uvicorn.error» nul handlers at låne. Gå op ad
    # kæden og tag den første der faktisk HAR nogen.
    handlers: list[logging.Handler] = []
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        lg: logging.Logger | None = logging.getLogger(name)
        # Stop FØR roden. Går man hele vejen op, låner roden sine egne handlers
        # af sig selv — det ser ud som om det lykkedes, og ændrer intet.
        while lg is not None and lg is not root:
            if lg.handlers:
                handlers = list(lg.handlers)
                break
            lg = lg.parent
        if handlers:
            break
    if not handlers:
        return {"added": 0, "quieted": 0}
    seen = {id(h) for h in root.handlers}
    added = 0
    for h in handlers:
        if id(h) not in seen:
            root.addHandler(h)
            added += 1
    if root.level in (logging.NOTSET, 0) or root.level > logging.INFO:
        root.setLevel(logging.INFO)
    _NOISY = (
        "httpx", "httpcore", "urllib3", "asyncio", "botocore", "boto3",
        "openai", "anthropic", "PIL", "markdown_it", "multipart",
        "watchfiles", "filelock", "chardet", "charset_normalizer",
    )
    for name in _NOISY:
        logging.getLogger(name).setLevel(logging.WARNING)
    return {"added": added, "quieted": len(_NOISY)}


def create_app() -> FastAPI:
    ensure_runtime_dirs()
    init_db()
    # Kvitteringsvagten skal staa foer trafik: en gammel destruktiv
    # session-delete-trigger ville ellers slette kvitteringer indtil foerste
    # kvitteringskald. Bevidst uden try — fejler den, starter API'et ikke.
    flade_action_receipt.migrate()
    ensure_default_workspace()

    mcp_app = create_mcp_app()
    from apps.api.jarvis_api.nexus_surface import create_nexus_app

    nexus_app = create_nexus_app()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        runtime_services_enabled = _runtime_services_enabled()
        # FØRST: giv alle modul-loggere et sted at lande. Alt hvad der logges
        # herefter i opstarten ville ellers være tabt.
        # SIGNALVAGTEN FOERST: lifespan-shutdown koerer SIDST i uvicorns
        # nedlukning, efter forbindelserne er revet ned. Saettes flaget foerst
        # dér, er det to sekunder for sent — maalt med tre offer-ture der blev
        # kappet uden at loekkens vagt kunne fyre én eneste gang.
        try:
            from core.runtime.process_lifecycle import installer_signalvagt
            installer_signalvagt()
        except Exception:
            pass
        if runtime_services_enabled:
            try:
                from core.services.reboot_awareness_daemon import _install_signal_handlers
                _install_signal_handlers()
            except Exception:
                logger.warning("reboot signal handlers kunne ikke installeres", exc_info=True)
        _wired = wire_root_logging()
        logger.info("jarvis api startup begin")
        logger.info("root-logging wired handlers=%s quieted=%s",
                    _wired.get("added"), _wired.get("quieted"))
        logger.info(
            "jarvis api startup mode runtime_services_enabled=%s",
            runtime_services_enabled,
        )
        # Notifikations-feeden: migrér gamle kolonne-valg og ryd klarede
        # raekker aeldre end 7 dage. DB-skemaet er sikret i create_app()
        # (init_db(), foer lifespan overhovedet koeres). Begge dele er
        # idempotente og pakket ind i koer_ved_opstart() saa de aldrig kan
        # vaelte opstarten.
        try:
            from core.services.notifikations_opstart import koer_ved_opstart
            koer_ved_opstart()
        except Exception:
            logger.warning("notifikations-opstart fejlede", exc_info=True)
        # Register the main asyncio loop so sync tool-handlers can submit
        # bridge-dispatch coroutines via run_coroutine_threadsafe instead
        # of spawning their own loops (which broke cross-loop semantics).
        try:
            import asyncio as _asyncio_mod
            from core.services.jarvisx_bridge import set_main_loop
            set_main_loop(_asyncio_mod.get_running_loop())
        except Exception:
            pass
        # Anomali-detektor: sikkerhedsnettet under nettet — fang de fejl Centralen IKKE
        # har en nerve til (uhåndterede exceptions + ERROR-logs ingen cluster dækker),
        # klassificér + kategoriser dem, så usynlige fejl bliver synlige. UDENFOR runtime-
        # gaten: skal køre i API-processen (den serverer brugerne). Self-safe.
        try:
            import asyncio as _aio
            from core.services.central_anomaly import install_hooks, install_asyncio_hook
            install_hooks()
            install_asyncio_hook(_aio.get_running_loop())
        except Exception:
            pass
        # "Uret" (Bjørn 4. jul): event-loop-lag-monitor. SKAL køre i API-processen
        # (den serverer streams), uden for runtime-gaten. Måler den sultning der
        # skærer en stream → korreleres mod cutoffs af conservation-laget.
        try:
            from core.services.central_loop_lag import start_loop_lag_monitor
            start_loop_lag_monitor()
        except Exception:
            pass
        # Tools-cluster: snapshot registrerede ruter → dead-endpoint-detektion cross-proces.
        # UDENFOR runtime_services_enabled-gaten: skal køre i API-processen (den der serverer
        # de ~412 ruter), ikke kun runtime-processen. Begge skriver samme data — harmløst.
        try:
            from core.services.endpoint_usage_store import store_registered_routes
            _routes = []
            for _r in app.routes:
                _p = getattr(_r, "path", None)
                for _m in (getattr(_r, "methods", None) or set()):
                    if _p:
                        _routes.append((_m, _p))
            store_registered_routes(_routes)
            logger.info("endpoint_usage: %d registrerede ruter snapshottet", len(_routes))
        except Exception as _exc:
            logger.warning("endpoint_usage route snapshot failed: %s", _exc)
        # Session-persistence boot-reconciler (§5.2): flip crash-zombie 'running'
        # runs -> 'interrupted' så den eksisterende interruption_prompt_section
        # genoptager sessionen næste tur. UDENFOR runtime-gaten: api- OG runtime-
        # processen deler dette entrypoint (kun JARVIS_ENABLE_RUNTIME_SERVICES
        # adskiller dem), og reconcileren er idempotent, så begge må køre den.
        # Kill-switch session_persistence default OFF (shadow) -> observe-only.
        # Fail-open: en fejl her må ALDRIG stoppe opstart.
        try:
            from core.services.session_boot_reconciler import reconcile_on_boot
            _rec = reconcile_on_boot()
            logger.info("session_boot_reconciler: %s", _rec)
        except Exception as _exc:
            logger.warning("session_boot_reconciler failed at boot: %s", _exc)
        # Genoptagelses-dispatcheren (opgave 4, 17/9-2026): ÉN ejer af
        # fortsættelsen, og det er API-processen. Den starter EFTER
        # boot-forligeren, så de forladte poster allerede står som
        # `recovering` når den tager sit første krav. Runtime-processen siger
        # selv nej (`start_recovery_dispatcher` → False), så begge processer må
        # kalde den.
        try:
            from core.services.visible_run_recovery_dispatcher import (
                start_recovery_dispatcher,
            )
            logger.info("recovery-dispatcher startet=%s", start_recovery_dispatcher())
        except Exception:
            logger.warning("kunne ikke starte recovery-dispatcheren", exc_info=True)
        if runtime_services_enabled:
            try:
                from core.services.routine_runtime import start_routine_runtime
                start_routine_runtime()
                logger.info("routine runtime started")
            except Exception:
                logger.warning("routine runtime could not start", exc_info=True)
            try:
                # Lytterne bor her, men desk'ens chat kører i API-processen.
                # Relæet leverer den anden proces' events til lokale lyttere
                # (core/eventbus/krydsproces.py, målt 19/9-2026).
                from core.eventbus.krydsproces import start_relae
                start_relae()
            except Exception:
                logger.warning("krydsproces-relæ kunne ikke starte", exc_info=True)
            start_runtime_hook_runtime()
            start_approval_feedback_subscriber()
            start_inner_voice_notifier()
            start_mood_regulator_subscriber()
            start_semantic_indexer()
            start_heartbeat_scheduler()
            # Cluster-familierne har deres EGEN løkke. De sad i den monolitiske
            # heartbeat-sti som scheduleren blev lagt væk fra 18/5, og kørte derfor
            # kun når act-fasen tilfældigvis fandt priorities. Se
            # core/services/cluster_family_scheduler.py for hele historien.
            try:
                from core.services.cluster_family_scheduler import (
                    start as start_cluster_family_scheduler,
                )
                start_cluster_family_scheduler()
            except Exception as _exc:
                logger.warning("cluster_family_scheduler failed at boot: %s", _exc)
            start_notification_bridge()
            try:
                # Continuity-v1: indtager bussen i continuity.db. Skriver kun dér; handoff, lokalt svar og
                # notifikationer er egne kontakter (FRA), og kontakten `ingest` kan slukke indtagelsen.
                from core.services.continuity_runtime import start_continuity_runtime
                start_continuity_runtime()
            except Exception:
                logger.warning("continuity-runtime kunne ikke starte", exc_info=True)
            start_scheduled_tasks_service()
            start_recurring_tasks_service()
            start_mood_listener()
            start_emotion_concept_listener()
            start_global_workspace_listener()
            start_coding_lane_reviewer()
            start_run_closure_gate()
            start_metacognition_tracker()
            start_theory_of_mind_tracker()
            start_spatial_entity_ledger()
            start_session_inbox()
            start_post_run_compaction()
            start_auto_remember_subscriber()
            start_daily_journal_daemon()
            start_discord_gateway()
            # Vagthund: gatewayens klienttraad doer paa en enkelt 503 fra
            # Discord og blev aldrig rejst igen — 11 timer doed kanal
            # 1-2/10-2026. Supervisoren tjekker ejerskabet og rejser den.
            from core.services.discord_gateway_supervisor import (
                start_discord_gateway_supervisor,
            )
            start_discord_gateway_supervisor()
            start_telegram_gateway()
            start_voice_daemon()
            try:
                from core.services.approval_outbox import (
                    start_approval_outbox_dispatcher,
                )

                start_approval_outbox_dispatcher()
                logger.info("approval outbox dispatcher started")
            except Exception as _exc:
                logger.warning("approval outbox dispatcher start failed: %s", _exc)
            try:
                from core.services.nexus_events.dispatcher import start_dispatcher

                start_dispatcher()
                logger.info("nexus events dispatcher started")
            except Exception as _exc:
                logger.warning("nexus events dispatcher start failed: %s", _exc)
            # Vækninger fyres af en dedikeret tråd (12/11-2026), ikke kun af 60 s-jobbet
            # via jobkøen: målt 3-59 s for sent (median 32 s). Jobbet er sikkerhedsnet.
            try:
                from core.services.wakeup_ticker import start_wakeup_ticker

                start_wakeup_ticker()
                logger.info("wakeup ticker started")
            except Exception as _exc:
                logger.warning("wakeup ticker start failed: %s", _exc)
            try:
                from core.services.my_projects import ensure_my_projects_running
                _mp_result = ensure_my_projects_running()
                logger.info("my_projects boot spawn: %s", _mp_result)
            except Exception as _exc:
                logger.warning("my_projects boot spawn failed: %s", _exc)
            try:
                from core.services.process_watcher import start_watcher_daemon
                start_watcher_daemon()
                logger.info("process_watcher daemon started")
            except Exception as _exc:
                logger.warning("process_watcher start failed: %s", _exc)
            try:
                from core.services.self_repair_engine import start_listener as start_self_repair
                start_self_repair()
                logger.info("self_repair_engine listener started")
            except Exception as _exc:
                logger.warning("self_repair_engine start failed: %s", _exc)
            try:
                from core.services.experience_correction_listener import (
                    start_listener as start_experience_correction,
                )
                start_experience_correction()
                logger.info("experience_correction listener started")
            except Exception as _exc:
                logger.warning("experience_correction start failed: %s", _exc)
            try:
                # Levende selvmodel: poller eventtabellen (ser svar fra begge
                # processer); gør intet før selvmodel_enabled er tændt.
                from core.services.selvmodel_kobling import start_lytter as start_selvmodel
                start_selvmodel()
            except Exception as _exc:
                logger.warning("selvmodel poller start failed: %s", _exc)
            try:
                from core.services.living_executive import start_listener as start_living_executive
                start_living_executive()
                logger.info("living_executive listener started")
            except Exception as _exc:
                logger.warning("living_executive start failed: %s", _exc)
            try:
                from core.services.agency_cartographer import start_agency_cartographer_daemon
                start_agency_cartographer_daemon()
                logger.info("agency_cartographer daemon started")
            except Exception as _exc:
                logger.warning("agency_cartographer start failed: %s", _exc)
            try:
                from core.services.system_cartographer import start_system_cartographer_daemon
                start_system_cartographer_daemon()
                logger.info("system_cartographer daemon started")
            except Exception as _exc:
                logger.warning("system_cartographer start failed: %s", _exc)
            try:
                from core.services.jarvis_brain_daemon import start_brain_daemon
                start_brain_daemon()
                logger.info("jarvis_brain daemon started")
            except Exception as _exc:
                logger.warning("jarvis_brain daemon start failed: %s", _exc)
            try:
                # Drømme-konsolidering — afkoblet fra heartbeat (2026-08-30).
                # Var: heartbeat kaldte tick() midt i sin daemon-sekvens. Men
                # gaten kræver >= 30 min stilhed, og på 30 dage faldt 0 af 237
                # heartbeat-ticks i et stille vindue — selvom der var 440 af dem.
                # Samme fejl som cadence-scheduleren fik rettet 2026-05-13.
                from core.services.dream_consolidation_daemon import (
                    start_dream_consolidation_daemon,
                )
                start_dream_consolidation_daemon()
                logger.info("dream_consolidation daemon started")
            except Exception as _exc:
                logger.warning("dream_consolidation start failed: %s", _exc)
            try:
                from core.services.tool_router_runtime import start_tool_router_runtime
                start_tool_router_runtime()
                logger.info("tool_router_runtime daemon started")
            except Exception as _exc:
                logger.warning("tool_router_runtime start failed: %s", _exc)
            try:
                # Cadence scheduler — decoupled from heartbeat (2026-05-13).
                # Was: heartbeat called cadence at end of tick. But heartbeat
                # gets blocked during active-chat-gate or already-ticking,
                # which silently killed cache-warmer + other cadence
                # producers. Now runs independently every 60s.
                from core.services.internal_cadence import start_cadence_scheduler
                start_cadence_scheduler()
                logger.info("cadence_scheduler daemon started")
            except Exception as _exc:
                logger.warning("cadence_scheduler start failed: %s", _exc)
            try:
                # pfSense syslog-lytter (UDP 5514) — realtids-sikkerhedsdetektion.
                # Kun runtime-processen (under gaten) → ingen dobbelt-bind.
                from core.services.pfsense_syslog import start_syslog_listener
                start_syslog_listener()
                logger.info("pfsense_syslog listener started (udp:5514)")
            except Exception as _exc:
                logger.warning("pfsense_syslog start failed: %s", _exc)
            try:
                from core.services.counterfactual_engine_runtime import start_counterfactual_runtime
                start_counterfactual_runtime()
                logger.info("counterfactual_runtime daemon started")
            except Exception as _exc:
                logger.warning("counterfactual_runtime start failed: %s", _exc)
            try:
                from core.services.forgetting_runtime import start_forgetting_runtime
                start_forgetting_runtime()
                logger.info("forgetting_runtime daemon started")
            except Exception as _exc:
                logger.warning("forgetting_runtime start failed: %s", _exc)
            try:
                from core.services.user_temperature_runtime import start_user_temperature_runtime
                start_user_temperature_runtime()
                logger.info("user_temperature_runtime daemon started")
            except Exception as _exc:
                logger.warning("user_temperature_runtime start failed: %s", _exc)
            try:
                # Fase 11: udloebne intentioner der aldrig blev spurgt til igen.
                # Udloebet er DOVENT — det sker kun ved et nyt opslag — saa en
                # glemt intention staar `pending` for evigt.
                from core.services.tool_intent_approval_runtime import (
                    sweep_expired_intents,
                )
                _int = sweep_expired_intents()
                if _int.get("lukket"):
                    logger.info("udloebne intentioner lukket: %s", _int)
            except Exception as _exc:
                logger.warning("intentions-fejning fejlede: %s", _exc)
            try:
                # Udløbne godkendelses-kort (11/11-2026). `sweep_expired` fandtes
                # men blev kaldt af INGEN i produktionen — kun af tests. Målt
                # 11/11: fire kort, 5,7–14,5 timer gamle, lå i
                # `pending_approvals.json` og blev returneret som «ventende».
                # Klienten ryddede dem ved fristen og fik dem igen to sekunder
                # senere: en notifikations-løkke og 3.778 kald til
                # /chat/approvals/pending på fire minutter.
                from core.services.approval_runtime import sweep_expired
                _fej = sweep_expired()
                if _fej.get("fejet"):
                    logger.info("udloebne godkendelses-kort fejet: %s", _fej)
            except Exception as _exc:
                logger.warning("godkendelses-fejning fejlede: %s", _exc)
            try:
                # Et stille arbejdsforløb flyttes tilbage til ventende. Kun
                # eksplicit verificering må markere sideopgaven færdig.
                from core.services.side_tasks import fej_faerdige as _fej_side
                _side = _fej_side()
                if _side.get("tilbage_til_venter"):
                    logger.info("side-opgaver tilbage til ventende ved opstart: %s", _side)
            except Exception as _exc:
                logger.warning("side-opgave-fejning fejlede: %s", _exc)
            try:
                # Fase 8: et raad hvis proces doede staar i «deliberating» for
                # evigt — `run_council_round`s finally naar ikke at koere.
                from core.services.council_settlement import (
                    settle_interrupted_councils,
                )
                _raad = settle_interrupted_councils()
                if _raad["afregnet"]:
                    logger.info("raad afregnet efter genstart: %s", _raad)
            except Exception as _exc:
                logger.warning("raads-afregning fejlede: %s", _exc)
            try:
                from core.services.agent_contract_service import resume_after_restart
                _agent_resume = resume_after_restart()
                if _agent_resume:
                    logger.info("contract agent restart recovery: %s", _agent_resume)
            except Exception as _exc:
                logger.warning("contract agent restart recovery failed: %s", _exc)
            try:
                from core.services.agent_runtime import recover_crashed_agents
                recovery = recover_crashed_agents()
                if recovery["recovered"]:
                    logger.info("agent recovery: %s", recovery)
            except Exception as _exc:
                logger.warning("agent recovery failed: %s", _exc)
            try:
                # Sweep jobs_engine zombies — "running" jobs from a dead
                # process that never reached completed/error. Without this,
                # periodic_jobs_scheduler can silently lose recurring work
                # (e.g. wakeup_dispatch) because zombies look like recent
                # activity inside the cadence window.
                from core.services.jobs_engine import sweep_zombie_jobs
                _zsr = sweep_zombie_jobs(stale_seconds=600)
                if _zsr.get("swept", 0):
                    logger.info("jobs_engine zombie sweep: %s", _zsr)
            except Exception as _exc:
                logger.warning("jobs_engine zombie sweep failed: %s", _exc)
            try:
                from core.services.cadence_producers import produce_emergent_signals_from_history
                produce_emergent_signals_from_history()
            except Exception as _exc:
                logger.warning("emergent signal warm-start failed: %s", _exc)
            try:
                from core.services.governance_bootstrap import bootstrap_all
                _gov_result = bootstrap_all()
                logger.info("governance bootstrap: %s", _gov_result)
            except Exception as _exc:
                logger.warning("governance bootstrap failed: %s", _exc)
            try:
                from core.identity.user_attribution_migrations import run_user_attribution_migrations
                _attr_result = run_user_attribution_migrations()
                logger.info("user_attribution migrations: added=%d present=%d",
                            len(_attr_result.get("added", [])),
                            len(_attr_result.get("already_present", [])))
            except Exception as _exc:
                logger.warning("user_attribution migrations failed: %s", _exc)
            event_bus.publish("runtime.started", {"component": "api"})
        # Send restart confirmation if pending
        from core.tools.restart_self_tools import send_pending_restart_confirmation
        try:
            send_pending_restart_confirmation()
        except Exception as _exc:
            logger.warning("restart confirmation check failed: %s", _exc)

        # Pre-warm prompt-assembly caches in EVERY worker process. Each
        # uvicorn worker has its own module-level cache for
        # build_runtime_awareness_signal_surface; without warm-up the
        # first visible turn that lands on a fresh worker pays a ~7s
        # cold-call cost. Run in background thread so startup itself
        # doesn't block. Two limits (8 default, 6 from autonomy_pressure
        # / proactive_question_gate) — warm both slots.
        try:
            import threading
            def _prewarm_prompt_caches() -> None:
                try:
                    from core.services.runtime_awareness_signal_tracking import (
                        build_runtime_awareness_signal_surface,
                    )
                    build_runtime_awareness_signal_surface(limit=8)
                    build_runtime_awareness_signal_surface(limit=6)
                    logger.info("prompt-cache prewarm complete")
                except Exception as _e:
                    logger.warning("prompt-cache prewarm failed: %s", _e)
            threading.Thread(
                target=_prewarm_prompt_caches,
                name="prompt-cache-prewarm",
                daemon=True,
            ).start()
        except Exception as _exc:
            logger.warning("prompt-cache prewarm dispatch failed: %s", _exc)

        # PERIODISK pre-warm (12. jul): boot-pre-warmen ovenfor overlever ikke en
        # nats tomgang, så "Godmorgen" rammer stadig kold assembly (~10,5s vs varm
        # ~3,6s). Denne loop bygger en throwaway-assembly på en kadence i DENNE
        # proces (chat-latensen bor her) og holder caches varme. Kun aktiv når
        # runtime-state assembly_prewarm_enabled=True (kan tændes uden restart).
        try:
            from core.services.assembly_prewarm import start_prewarm_loop
            start_prewarm_loop()
        except Exception as _exc:
            logger.warning("assembly prewarm loop dispatch failed: %s", _exc)

        # Erfaring-substratets embedder (24/10-2026). Kold initialisering måler
        # 153 % CPU i 0,39 s (130 % med threads=4) og efterlader 10-12 tråde —
        # samme signatur som bygerne på 8011. Uden denne varmning rammer
        # spidsen den første tur der rører substratet; med den rammer den
        # opstarten, hvor ingen tur venter. Samme mønster som prewarm ovenfor.
        try:
            import threading as _threading

            def _prewarm_experience_embedder() -> None:
                from core.services.experience_substrate import warm_embedder

                if warm_embedder():
                    logger.info("experience-substrate embedder prewarm complete")
                else:
                    logger.warning("experience-substrate embedder prewarm failed")

            _threading.Thread(
                target=_prewarm_experience_embedder,
                name="experience-embedder-prewarm",
                daemon=True,
            ).start()
        except Exception as _exc:
            logger.warning("experience embedder prewarm dispatch failed: %s", _exc)

        # Release-vagten (20/9-2026). GitHub kan ikke skubbe til en klient, saa
        # appen ventede op til 15 min (desktop, electron/main.ts) eller til man
        # gik ind og ud af appen (mobil). Vagten opdager releasen selv og laegger
        # den paa event-bussen; /ws sender den videre, og klienten tjekker straks.
        # KUN i API-processen (JARVIS_ENABLE_RUNTIME_SERVICES=0): baade API og
        # runtime koerer denne lifespan, og to vagter ville udsende to ens
        # events pr. release. /ws bor her, og bussen skriver til DB — én
        # udgiver er nok. stop_release_vagt() er no-op naar den ikke startede.
        if not runtime_services_enabled:
            try:
                from apps.api.jarvis_api.routes.app_release import start_release_vagt
                start_release_vagt()
            except Exception as _exc:
                logger.warning("release-vagt kunne ikke startes: %s", _exc)

            # Efterladte RUN (14/11-2026). `stamp_visible_run_interrupted`
            # fandtes, men blev kun kaldt ved opstart og ved nedlukning — saa et
            # run der doede midt i en tur blev staaende `running` indtil næste
            # genstart. Raekken laaser sin session: `ChatView` saetter
            # `bgActive` saa længe `/chat/active-runs` melder den, og klienten
            # genaabner `subscribe` i det uendelige mod et run der aldrig sender
            # flere events. Maalt i journalen: attach/detach flere gange i
            # sekundet paa et KONSTANT `from_idx`. For Bjørn: «streamen resetter
            # hele tiden».
            #
            # Cross-proces (den delte `in_flight_runs` + /proc), saa den ser
            # ogsaa runtime-processens runs — men stempler kun naar BEGGE
            # kilder siger at runnet ikke lever. Se modulet for vaernene.
            try:
                from core.services.efterladt_run_vagt import start_efterladt_run_vagt
                start_efterladt_run_vagt()
            except Exception as _exc:
                logger.warning("efterladt-run-vagt kunne ikke startes: %s", _exc)

        # Efterladte API-processer (18/10-2026). En genstart efterlod den gamle
        # proces i live med 172 traade og 261 DB-forbindelser mod samme
        # jarvis.db. Den lyttede ikke paa porten, saa intet syntes galt — men
        # den skrev videre som en konkurrerende skriver. Aarsag: KillMode=process
        # draeber kun MainPID. Vagten venter 90 s (saa en legitim nedlukning er
        # forbi) og RAPPORTERER; den draeber ikke.
        try:
            from core.services.process_identity import start_efterladt_vagt
            start_efterladt_vagt()
        except Exception as _exc:
            logger.warning("efterladt-proces-vagt kunne ikke startes: %s", _exc)

        logger.info("jarvis api startup complete")
        async with mcp_app.lifespan(app), nexus_app.lifespan(app):
            stop_writer_watch = None
            try:
                from core.runtime import db_core, sqlite_writer_watch
                stop_writer_watch = sqlite_writer_watch.start(db_core.DB_PATH)
            except Exception as exc:  # SQLite diagnostics are optional on hosts without procfs.
                logger.warning("sqlite_writer startup unavailable: %s", type(exc).__name__)
            try:
                yield
            finally:
                if stop_writer_watch:
                    stop_writer_watch()
        # FOERST af alt i nedlukningen: saet flaget, saa alt arbejde der naar en
        # naturlig graense kan stoppe selv i stedet for at blive tvunget.
        #
        # Maalt 11/9-2026: uden det koerte en tur runde 3 -> 10 EFTER
        # shutdown-signalet og blev derefter annulleret med alt arbejdet tabt.
        # `--timeout-graceful-shutdown 30` var spild frem for udsaettelse, fordi
        # ingen kunne spoerge om vi lukkede.
        # Nedlukningen afregner, men dispatcher ALDRIG nyt arbejde: en
        # fortsættelse startet her ville arve en proces der er ved at dø.
        try:
            from core.services.visible_run_recovery_dispatcher import (
                stop_recovery_dispatcher,
            )
            stop_recovery_dispatcher()
        except Exception:
            logger.warning("kunne ikke stoppe recovery-dispatcheren", exc_info=True)
        try:
            from apps.api.jarvis_api.routes.app_release import stop_release_vagt
            stop_release_vagt()
        except Exception:
            logger.warning("kunne ikke stoppe release-vagten", exc_info=True)
        # Stop FØR nedluknings-sweepen nedenfor: begge stempler `running`-rækker,
        # og vagten skal ikke køre midt i den bogføring der allerede er i gang.
        try:
            from core.services.efterladt_run_vagt import stop_efterladt_run_vagt
            stop_efterladt_run_vagt()
        except Exception:
            logger.warning("kunne ikke stoppe efterladt-run-vagten", exc_info=True)
        try:
            from core.runtime.process_lifecycle import markér_nedlukning
            markér_nedlukning("lifespan-shutdown")
        except Exception:
            logger.warning("kunne ikke markere nedlukning", exc_info=True)
        # Og BOGFOER de ture vi er ved at afbryde. Selv naar loekken ikke naar at
        # stoppe selv, maa arbejdet ikke forsvinde tavst: `interrupted_for_session`
        # er det samme spor genoptagelses-stien laeser paa naeste tur.
        try:
            from core.services.in_flight_runs import (
                current_owner, list_running_orphans, mark_completed, mark_interrupted,
            )
            from core.services.visible_runs_outcomes import run_er_terminal
            # 12/9-2026: send VORES identitet med. Sweepen deler fil med
            # soester-processen (api og runtime koerer samme app), og uden
            # dette stemplede en nedlukning af den ene den andens aktive ture —
            # maalt paa visible-d1fa743d, der stod `interrupted`/`api-nedlukning`
            # mens den koerte videre og sluttede `completed`.
            for _r in list_running_orphans(0.0, dying_owner=current_owner()):
                _rid = str(_r.get("run_id") or "")
                # SPOERG, GAET IKKE. Sweepens egen docstring kalder disse
                # «crash-zombies whose finally never ran» — men med
                # stale_after_s=0.0 tager den ogsaa poster som en HELT ALMINDELIG
                # fejlet tur efterlod. Fem saadanne blev stemplet
                # «api-nedlukning» 17-56 sekunder efter de var doede af noget
                # helt andet. En grund der er falsk om det den beskriver.
                if run_er_terminal(_rid) is True:
                    mark_completed(_rid)      # turen var slut — ikke vores offer
                    continue
                # GENOPTAGELIG, ikke bare afbrudt (17/9-2026). En `interrupted`
                # post er ikke forfalden for dispatcheren, så en synlig tur
                # dræbt af nedlukningen ville aldrig blive taget op igen —
                # arbejdet, værktøjskaldene og checkpointet var tabt ved
                # genstarten.
                #
                # Autonome kørsler har ingen scheduler der tager dem (målt
                # 14/10-2026 — se `session_boot_reconciler`): de stemples
                # `interrupted` og udløber nu efter genoptagelses-vinduet i
                # stedet for at ligge urørt for evigt.
                if str(_r.get("kind") or "visible") == "visible":
                    from core.services.in_flight_runs import settle_recovering
                    settle_recovering(
                        _rid, reason="shutdown",
                        summary=str(_r.get("original_request") or "api-nedlukning"))
                else:
                    mark_interrupted(_rid,
                                     reason="api-nedlukning",
                                     summary="processen lukkede mens turen koerte")
                # 12/9-2026: og spejl stemplet ind i `visible_runs`, så rækken
                # ikke bliver staaende `running` for evigt. Kun `running` rækker
                # rammes — et rigtigt udfald kan ikke overskrives.
                try:
                    from core.services.visible_runs_outcomes import (
                        stamp_visible_run_interrupted,
                    )
                    stamp_visible_run_interrupted(_rid, reason="api-nedlukning")
                except Exception:
                    pass
        except Exception:
            logger.debug("kunne ikke bogfoere afbrudte ture ved nedlukning", exc_info=True)
        logger.info("jarvis api shutdown begin")
        # SAMME kald, SAMME orden. Det eneste der aendrer sig er tavsheden.
        #
        # Maalt 13/9-2026 havde blokken TO modsatte fejl paa én gang: 15 kald
        # stod HELT uden vaern (fejlede `stop_heartbeat_scheduler()`, blev de
        # 14 efterfoelgende aldrig koert), og 14 laa i `except: pass` og
        # fejlede tavst. Den ene halvdel mistede resten af listen, den anden
        # mistede sandheden.
        #
        # Listen er en haandskrevet raekkefoelge, ikke en registrerings-stak —
        # derfor `koer_nedlukning` og ikke et `Omfang`, som ville vende ordenen.
        def _senere(sti: str, navn: str):
            """Dovent kald. En manglende import rapporteres som ethvert andet
            fejlet trin i stedet for at forsvinde."""
            def _koer():
                import importlib
                getattr(importlib.import_module(sti), navn)()
            return _koer

        _trin: list[tuple[str, object]] = []
        if runtime_services_enabled:
            _trin += [
                ("stop_routine_runtime",
                 _senere("core.services.routine_runtime", "stop_routine_runtime")),
                ("stop_heartbeat_scheduler", stop_heartbeat_scheduler),
                ("stop_notification_bridge", stop_notification_bridge),
                ("stop_continuity_runtime",
                 _senere("core.services.continuity_runtime", "stop_continuity_runtime")),
                ("stop_scheduled_tasks_service", stop_scheduled_tasks_service),
                ("stop_discord_gateway_supervisor",
                 _senere("core.services.discord_gateway_supervisor",
                         "stop_discord_gateway_supervisor")),
                ("stop_discord_gateway", stop_discord_gateway),
                ("stop_telegram_gateway", stop_telegram_gateway),
                ("stop_auto_remember_subscriber", stop_auto_remember_subscriber),
                ("stop_post_run_compaction", stop_post_run_compaction),
                ("stop_session_inbox", stop_session_inbox),
                ("stop_spatial_entity_ledger", stop_spatial_entity_ledger),
                ("stop_theory_of_mind_tracker", stop_theory_of_mind_tracker),
                ("stop_metacognition_tracker", stop_metacognition_tracker),
                ("stop_run_closure_gate", stop_run_closure_gate),
                ("stop_daily_journal_daemon", stop_daily_journal_daemon),
                ("stop_voice_daemon", stop_voice_daemon),
                ("stop_watcher_daemon", _senere("core.services.process_watcher",
                                                "stop_watcher_daemon")),
                ("stop_self_repair", _senere("core.services.self_repair_engine",
                                             "stop_listener")),
                ("stop_living_executive", _senere("core.services.living_executive",
                                                  "stop_listener")),
                ("stop_agency_cartographer_daemon",
                 _senere("core.services.agency_cartographer",
                         "stop_agency_cartographer_daemon")),
                ("stop_system_cartographer_daemon",
                 _senere("core.services.system_cartographer",
                         "stop_system_cartographer_daemon")),
                ("stop_brain_daemon", _senere("core.services.jarvis_brain_daemon",
                                              "stop_brain_daemon")),
                ("stop_tool_router_runtime", _senere("core.services.tool_router_runtime",
                                                     "stop_tool_router_runtime")),
                ("stop_counterfactual_runtime",
                 _senere("core.services.counterfactual_engine_runtime",
                         "stop_counterfactual_runtime")),
                ("stop_forgetting_runtime", _senere("core.services.forgetting_runtime",
                                                    "stop_forgetting_runtime")),
                ("stop_user_temperature_runtime",
                 _senere("core.services.user_temperature_runtime",
                         "stop_user_temperature_runtime")),
                ("stop_global_workspace_listener", stop_global_workspace_listener),
                ("stop_coding_lane_reviewer", stop_coding_lane_reviewer),
                ("stop_emotion_concept_listener", stop_emotion_concept_listener),
                ("stop_mood_listener", stop_mood_listener),
                ("stop_semantic_indexer", stop_semantic_indexer),
                ("stop_mood_regulator_subscriber", stop_mood_regulator_subscriber),
                ("stop_inner_voice_notifier", stop_inner_voice_notifier),
                ("stop_approval_feedback_subscriber", stop_approval_feedback_subscriber),
                ("stop_runtime_hook_runtime", stop_runtime_hook_runtime),
            ]
        _trin.append(("stop_browser_session",
                      _senere("core.browser.playwright_session", "stop_browser_session")))
        if runtime_services_enabled:
            _trin.append(("write_inheritance_seed",
                          _senere("core.services.inheritance_seed",
                                  "write_inheritance_seed")))

        from core.runtime.plugin_lifecycle import koer_nedlukning
        _rapport = koer_nedlukning(_trin, navn="api-nedlukning")
        if _rapport.uafklarede:
            logger.error("jarvis api shutdown: %d af %d trin efterlod uafklaret "
                         "ejerskab", len(_rapport.uafklarede), len(_trin))
        logger.info("jarvis api shutdown complete — %d/%d trin, %.2fs",
                    len(_rapport.afhaendte), len(_trin), _rapport.varighed_s)

    # Sikkerhed (Bjørn 16.jul): slå Swagger/ReDoc/OpenAPI-schema HELT fra i produktion.
    # api.srvlab.dk er offentligt eksponeret (pfSense→Caddy); alle rigtige endpoints er
    # auth-gatede (401), men /docs + /openapi.json var offentligt læsbare og gav enhver
    # angriber hele API-kortet. Owner-gating er IKKE vejen her — vi fjerner dem fra fladen
    # helt. Docs-generatorerne læser fra source (ikke HTTP), så de er upåvirkede; behøver
    # nogen schema in-process kan de kalde app.openapi() direkte.
    app = FastAPI(title="Jarvis V2 API", lifespan=lifespan,
                  docs_url=None, redoc_url=None, openapi_url=None)

    # CORS for desktop-apps (jarvis-desk, JarvisX) der konsumerer SSE
    # endpoints fra ikke-samme origin. Tilføjet 2026-06-10 fordi jarvis-desk's
    # renderer (file:// eller localhost:5174) blev blokeret af browseren med
    # "No 'Access-Control-Allow-Origin' header" på preflight til
    # /chat/sessions og /chat/stream/v2.
    #
    # Sikkerhed: Authorization Bearer-token tjekkes stadig — CORS giver kun
    # browseren lov til at LÆSE responsen. Uden gyldigt token får man 401.
    # allow_origins=["*"] er acceptabelt fordi token-baseret auth altid er
    # i header (ikke cookie), så CSRF er irrelevant.
    # §20: security-headers (altid) + rate-limit (env-gated) + CORS-whitelist
    # (env-gated; default ["*"] bevarer desk-adgang indtil JARVISX_CORS_ORIGINS sættes).
    from apps.api.jarvis_api.middleware.security_headers import (
        SecurityHeadersMiddleware, SimpleRateLimitMiddleware, HttpsRedirectMiddleware,
        cors_allowed_origins,
    )
    # BEMÆRK: §20-middlewares tilføjes NEDENFOR (efter auth-middleware'en) så de bliver
    # OUTERMOST — ellers 401'er auth uautentificerede requests FØR redirect/headers når
    # at køre. add_middleware: sidst tilføjet = yderst = kører først.

    from fastapi.middleware.cors import CORSMiddleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_allowed_origins(),
        allow_credentials=False,  # vi bruger Bearer-token, ikke cookies
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[
            "X-Stream-Protocol",
            "X-TTS-Provider",
            "Content-Type",
            "Last-Event-ID",
        ],
        max_age=3600,  # cache preflight 1 time
    )

    # JarvisX user-routing — binds workspace ContextVars from the
    # X-JarvisX-User header injected by the desktop app. Webchat / Discord
    # / Telegram paths are unaffected (no header → default context).
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import (
        jarvisx_user_routing_middleware,
    )
    app.middleware("http")(jarvisx_user_routing_middleware)

    # Hvilken udgave af appen sidder der i den anden ende? 28/9-2026 gik der en
    # time med at afgoere om en telefon koerte 218 eller 219: manifestet sagde
    # hvad der var UDGIVET, ingen kunne sige hvad der var INSTALLERET. Klienten
    # ved det selv — den skal bare sige det. Skrives i traaden, fordi det er en
    # fil-skrivning og event-loopet koerer med --workers 1.
    @app.middleware("http")
    async def _klient_version_middleware(request, call_next):
        try:
            import asyncio
            klient = request.headers.get("x-jarvis-klient") or ""
            version = request.headers.get("x-jarvis-klientversion") or ""
            # Build-id'et (git-sha) er det ENESTE der kan skelne to builds af
            # samme version — målt 25/10-2026 stod begge som 0.6.263. Klienten
            # har sendt det siden da; her blev det kastet væk (målt 20/11-2026).
            build = request.headers.get("x-jarvis-build") or ""
            if klient and version:
                from core.services.klient_versioner import noter
                asyncio.get_running_loop().run_in_executor(
                    None, noter, klient, version, build)
        except Exception as exc:  # noqa: BLE001 — en version er ikke kaldet vaerd
            logger.debug("kunne ikke notere klientversion: %s", exc)
        return await call_next(request)

    # Tools-cluster: endpoint-usage-tæller (parallel til tool-statistik). Offloadet til tråd
    # — sync DB-UPSERT må ALDRIG blokere event-loopet med --workers 1 (blocking-freeze-mønstret).
    # Fire-and-forget; rute-TEMPLATE (request.scope["route"].path) så alle kald til samme
    # endpoint aggregeres. Self-safe.
    @app.middleware("http")
    async def _endpoint_usage_middleware(request, call_next):
        response = await call_next(request)
        try:
            import asyncio
            from core.services.endpoint_usage_store import record_request
            _route = request.scope.get("route")
            _path = getattr(_route, "path", None) or request.url.path
            asyncio.get_running_loop().run_in_executor(
                None, record_request, request.method, _path, response.status_code)
            # Tools-cluster: REALTID endpoint-anomali (4xx/5xx) → observe nu, ikke
            # først ved daglig aggregering. Kun fejl-svar (succes ville støje). Self-safe.
            if int(response.status_code) >= 400:
                from core.services.central_core import central
                central().observe({
                    "cluster": "tools", "nerve": "endpoint_call",
                    "method": str(request.method or ""), "path": str(_path or ""),
                    "status_code": int(response.status_code),
                })
        except Exception:
            pass
        return response

    # §20: tilføjet EFTER auth-middleware'en → outermost. HttpsRedirect kører først
    # (redirect før auth), SecurityHeaders dækker også 401/error-svar.
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(SimpleRateLimitMiddleware)
    app.add_middleware(HttpsRedirectMiddleware)

    # API-forbindelses-nerve (6. jul): YDERST (sidst tilføjet=kører først) så den wrapper alt +
    # kan læse user_id som jarvisx_user_routing (indre) satte i scope-state. Metadata-only,
    # self-safe — Jarvis mærker hvem/hvad der forbinder til hans API. GDPR: fuld IP → /24 efter 48t.
    from apps.api.jarvis_api.middleware.api_connection_nerve import ApiConnectionNerveMiddleware
    app.add_middleware(ApiConnectionNerveMiddleware)

    app.include_router(attachments_router)
    app.include_router(composer_suggest_router)
    # Operator-kanal, checkpoints og runtime-kontakter (6/9-2026): bygget som
    # vaerktoejer, men uden ruter kunne hverken desk eller mobil se dem.
    app.include_router(workbench_router)
    app.include_router(companion_router)
    from apps.api.jarvis_api.routes.paste import router as paste_router
    app.include_router(paste_router)
    # Artefakt-menuen i desk' code mode (18/9-2026). Se core.runtime.db_artifact_index.
    from apps.api.jarvis_api.routes.chat_artifacts import router as chat_artifacts_router
    app.include_router(chat_artifacts_router)
    # Samtalens visningstilstand (normal/thinking/verbose) — Claude Desktop §1.
    from apps.api.jarvis_api.routes.chat_session_view import router as chat_session_view_router
    app.include_router(chat_session_view_router)
    # Spol tilbage + fortryd (Claude Desktop §8).
    from apps.api.jarvis_api.routes.chat_rewind import router as chat_rewind_router
    app.include_router(chat_rewind_router)
    # Visnings-forespørgsler: Jarvis spørger desk, desk svarer (CC's ccd_view).
    from apps.api.jarvis_api.routes.ui_view_requests import router as ui_view_requests_router
    app.include_router(ui_view_requests_router)
    # Enheder: list/fjern/registrér + reglen «code mode kræver tilføjet enhed».
    from apps.api.jarvis_api.routes.auth_enheder import router as auth_enheder_router
    app.include_router(auth_enheder_router)
    app.include_router(files_router)
    from apps.api.jarvis_api.routes.nexus_shared_files import router as nexus_shared_files_router
    app.include_router(nexus_shared_files_router)
    app.include_router(visning_router)
    # Klientlog ved renderbeslutningen (25/10-2026, side-155f2dc398). Bærer et
    # øjebliksbillede af hvad browseren så da en jarvis-ui-blok IKKE blev en
    # flade. `POST /internal-errors/report` kunne ikke bruges: den er
    # loopback-only og afviser proxy-forwarded, og desk'en taler gennem Caddy.
    from apps.api.jarvis_api.routes.flade_log import router as flade_log_router
    app.include_router(flade_log_router)
    # G5 lag 2: durable flade-revisioner. Lageret er `core/services/
    # flade_revision.py`; ruten er kun forbindelsen til Desk.
    from apps.api.jarvis_api.routes.flade_revision_rute import router as flade_revision_router
    app.include_router(flade_revision_router)
    app.include_router(chat_router)
    from apps.api.jarvis_api.routes.desk_operations import router as desk_operations_router
    app.include_router(desk_operations_router)
    app.include_router(chat_run_streams_router)
    # Boy-scout split 3/10-2026: samme /chat-praefiks, egne tillids-ruter.
    app.include_router(chat_workspace_trust_router)
    app.include_router(chat_inbox_router)
    from apps.api.jarvis_api.routes.chat_turn_timeline import router as chat_turn_timeline_router  # TTFT-måling, klientens del
    app.include_router(chat_turn_timeline_router)
    app.include_router(review_router)
    app.include_router(mobile_memory_router)
    app.include_router(family_sharing_router)
    app.include_router(chat_stream_v2_router)
    app.include_router(flade_deferred_turn_router)
    from apps.api.jarvis_api.routes.routine_pause_approval import router as routine_pause_approval_router
    app.include_router(routine_pause_approval_router)
    from apps.api.jarvis_api.routes.push import router as push_router
    app.include_router(push_router)
    from apps.api.jarvis_api.routes.presence import router as presence_router
    app.include_router(presence_router)
    from apps.api.jarvis_api.routes.geo import router as geo_router
    app.include_router(geo_router)
    from apps.api.jarvis_api.routes.chat_flow_preferences import router as chat_flow_preferences_router
    app.include_router(chat_flow_preferences_router)
    from apps.api.jarvis_api.routes.mobile_update import router as mobile_update_router
    app.include_router(mobile_update_router)
    from apps.api.jarvis_api.routes.app_release import router as app_release_router
    app.include_router(app_release_router)
    app.include_router(cowork_router)
    app.include_router(plugins_router)
    from apps.api.jarvis_api.routes.notifikationer import router as notifikationer_router
    app.include_router(notifikationer_router)
    from apps.api.jarvis_api.routes.notifikations_valg import router as notifikations_valg_router
    app.include_router(notifikations_valg_router)
    from apps.api.jarvis_api.routes.central import router as central_router
    app.include_router(central_router)
    from apps.api.jarvis_api.routes.widgets_live import router as widgets_live_router
    app.include_router(widgets_live_router)
    from apps.api.jarvis_api.routes import central_governance as _central_governance
    app.include_router(_central_governance.router)
    # Fase 9: profil-forklaringen. MC findes ikke laengere — central_cli og desk
    # henter begge deres /central/*-overflader her.
    from apps.api.jarvis_api.routes import central_profiles as _central_profiles
    app.include_router(_central_profiles.router)
    from apps.api.jarvis_api.routes import central_healers as _central_healers
    app.include_router(_central_healers.router)
    from apps.api.jarvis_api.routes import central_breakers as _central_breakers
    app.include_router(_central_breakers.router)
    from apps.api.jarvis_api.routes import central_feel as _central_feel
    app.include_router(_central_feel.router)
    from apps.api.jarvis_api.routes import central_affect as _central_affect
    app.include_router(_central_affect.router)
    # DB-pool-attribution (15/10-2026): tællerne er proces-lokale, så routen giver
    # både api'ens (direkte) og runtime'ens (over 8011) pool i ét svar.
    from apps.api.jarvis_api.routes import central_db_pool as _central_db_pool
    app.include_router(_central_db_pool.router)
    from apps.api.jarvis_api.routes import central_autonomous as _central_autonomous
    app.include_router(_central_autonomous.router)
    from apps.api.jarvis_api.routes import central_connections as _central_connections
    app.include_router(_central_connections.router)
    from apps.api.jarvis_api.routes import central_docs_drift as _central_docs_drift
    app.include_router(_central_docs_drift.router)
    from apps.api.jarvis_api.routes import central_continuity_v1 as _central_continuity_v1
    app.include_router(_central_continuity_v1.router)
    from apps.api.jarvis_api.routes import central_flade as _central_flade
    app.include_router(_central_flade.router)
    from apps.api.jarvis_api.routes import central_proactivity as _central_proactivity
    app.include_router(_central_proactivity.router)
    from apps.api.jarvis_api.routes import central_agent_smith as _central_agent_smith
    app.include_router(_central_agent_smith.router)
    from apps.api.jarvis_api.routes import central_moltbook as _central_moltbook
    app.include_router(_central_moltbook.router)
    from apps.api.jarvis_api.routes import central_users as _central_users
    app.include_router(_central_users.router)
    from apps.api.jarvis_api.routes import central_excess as _central_excess
    app.include_router(_central_excess.router)
    from apps.api.jarvis_api.routes import central_decentralization as _central_decentral
    app.include_router(_central_decentral.router)
    from apps.api.jarvis_api.routes import central_keys as _central_keys
    app.include_router(_central_keys.router)
    from apps.api.jarvis_api.routes import central_matrix as _central_matrix
    app.include_router(_central_matrix.router)
    from apps.api.jarvis_api.routes import internal_runtime_surface as _irs
    app.include_router(_irs.router)
    from apps.api.jarvis_api.routes import central_self as _central_self
    app.include_router(_central_self.router)
    from apps.api.jarvis_api.routes import central_absorb_routes as _central_absorb_routes
    app.include_router(_central_absorb_routes.router)
    from apps.api.jarvis_api.routes.oauth import router as oauth_router
    app.include_router(oauth_router)
    from apps.api.jarvis_api.routes.connectors import router as connectors_router
    app.include_router(connectors_router)
    app.include_router(totp_router)
    app.include_router(account_router)
    from apps.api.jarvis_api.routes.billing import router as billing_router
    app.include_router(billing_router)
    app.include_router(transcribe_router)
    app.include_router(health_router)
    app.include_router(jarvisx_router)
    app.include_router(status_router)
    app.include_router(peak_router)
    app.include_router(sensory_router)
    app.include_router(mc_router)
    from apps.api.jarvis_api.routes.mission_control_dashboard import router as mc_dashboard_router
    app.include_router(mc_dashboard_router, prefix="/mc")
    app.include_router(interlanguage_blind_router)
    app.include_router(cheap_balancer_router)
    app.include_router(provider_registry_router)
    app.include_router(cheap_lane_control_router)
    app.include_router(agent_pool_router)
    app.include_router(agent_pool_control_router)
    app.include_router(agent_approvals_router)
    app.include_router(agent_contract_view_router)
    app.include_router(chat_projects_router)
    app.include_router(chat_documents_router)
    app.include_router(agentic_guards_router)
    app.include_router(tool_router_router)
    app.include_router(anthropic_compat_router)
    app.include_router(live_router)
    app.include_router(browser_stream_router)
    app.include_router(mermaid_diagram_router)
    app.include_router(desktop_stream_router)
    app.include_router(jarvisx_bridge_router)
    app.include_router(tts_router, prefix="/api/tts", tags=["tts"])
    app.include_router(voice_live_router)
    app.include_router(system_health_router, prefix="/mc")
    from apps.api.jarvis_api.routes.heap_profile import router as heap_profile_router
    app.include_router(heap_profile_router)
    app.include_router(openai_compat_router)
    app.include_router(openai_auth_router)
    from apps.api.jarvis_api.routes.auth import router as user_auth_router
    app.include_router(user_auth_router)
    from apps.api.jarvis_api.routes.users import router as users_admin_router
    app.include_router(users_admin_router)
    app.include_router(internal_discord_router)
    app.include_router(internal_errors_router)  # Fase 0: canonical error reporter (loopback)
    app.include_router(internal_run_stream_router)
    app.include_router(routines_router)
    # MCP Events (2/12-2026): the entry layer answers events/* and advertises `events` to a principal that holds the
    # mandate, and forwards everything else untouched. `mcp_app` itself (its lifespan) is still the wrapped app.
    from core.services.nexus_events.asgi import EventsLayer

    app.add_middleware(McpSlashRewrite)
    app.mount("/mcp", EventsLayer(mcp_app))
    # The narrow, principal-bound surface the private tunnel is pointed at (external Nexus principals only).
    app.mount("/nexus", nexus_app)

    # Last route: API endpoints keep precedence over the web renderer.
    _ui_dist = ui_build_dir(Path(__file__).resolve().parents[3])
    if _ui_dist is not None:
        app.mount("/", DeskUiFiles(directory=str(_ui_dist), html=True), name="ui")

    return app


app = create_app()
