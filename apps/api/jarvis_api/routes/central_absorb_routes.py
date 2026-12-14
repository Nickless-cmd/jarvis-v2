"""Central-absorb routes — MC-kategorier PROJICERET som levende central-nerver.

Hver route her tager en eksisterende producent-service (den samme data som et
``/mc/*``-endpoint viser) og:

  1. **Projicerer** producentens surface uændret ud til owner (owner-gated).
  2. **Absorberer** en kompakt liveness-værdi som en levende central-nerve via
     ``central_absorb.absorb`` (fuld behandling: observe + trace + flag + notif
     + learning-hook).

Dette er første skridt i "Centralen absorberer ALT": hver MC-kategori flyttes
ind i Centralen som en nerve, før MC-delen afmonteres.

SELF-SAFE: en producent-fejl må aldrig vælte routen — den falder tilbage til en
tom liste og svarer 200. Owner-gaten håndhæves altid først.
"""
from __future__ import annotations

import asyncio

from fastapi import APIRouter

from apps.api.jarvis_api.routes.central_auth import require_central_owner
from core.services.central_absorb import absorb

router = APIRouter(prefix="/central", tags=["central-agents"])


@router.get("/agents")
def get_agents() -> dict:
    """Projicér agent-runtime-surfacen (samme som ``/mc/agents``) + absorbér den.

    Owner-gated. Self-safe: producent-fejl → tom roster, stadig 200.
    """
    require_central_owner()

    try:
        from core.services.agent_runtime import build_agent_runtime_surface
        surface = build_agent_runtime_surface()
    except Exception:
        surface = {}

    if isinstance(surface, dict):
        agents = surface.get("agents")
    else:
        agents = surface
    agents = agents or []

    # Absorbér som levende nerve — tæller + flag hvis der ingen agenter er.
    absorb(
        "agent",
        "roster",
        {"count": len(agents)},
        flag_if=lambda v: v["count"] == 0,
        flag_reason="ingen aktive agenter",
    )

    return {"agents": agents, "count": len(agents)}


_COSTS_DAILY_TTL_S = 15.0


@router.get("/costs-daily")
async def get_costs_daily() -> dict:
    """Projicér cost-timeserien (samme data som ``/mc/costs``) + absorbér den.

    Owner-gated. Self-safe: hver producent-fejl → tom/nul-fallback, stadig 200.
    Absorberer en kompakt dags-omkostnings-værdi som en levende central-nerve og
    flagger hvis i dag > 150% af i går.
    """
    require_central_owner()

    # Fire forespørgsler, hver med fuld SCAN over 480k costs-rækker, PLUS en
    # absorb()-skrivning — 343ms pr. kald, 192 kald/5min. Og funktionen er
    # async men kaldte ledger blokerende, så event-loopet stod stille imens.
    # Nu: cachet 15s og kørt i en tråd. absorb() sker ved miss, hvilket også
    # holder nerven fra at gentage samme værdi 192 gange (decision_signal_runaway).
    from core.services.central_projection_cache import cached

    def _build() -> dict:
        from core.costing import ledger

        degraded_err: str | None = None
        try:
            days = ledger.daily_cost_summary()
        except Exception as exc:
            days = []
            degraded_err = type(exc).__name__
        if not isinstance(days, list):
            days = []

        try:
            today = float(ledger.today_cost())
        except Exception:
            today = 0.0

        try:
            week = float(ledger.this_week_cost())
        except Exception:
            week = 0.0

        try:
            summary = ledger.telemetry_summary()
        except Exception:
            summary = {}
        if not isinstance(summary, dict):
            summary = {}

        # Dag-over-dag: aggregér total_cost pr. dag (sum over lanes). ──────────────
        per_day: dict[str, float] = {}
        order: list[str] = []
        for row in days:
            if not isinstance(row, dict):
                continue
            day = row.get("day")
            if not isinstance(day, str):
                continue
            try:
                cost = float(row.get("total_cost") or 0.0)
            except Exception:
                cost = 0.0
            if day not in per_day:
                per_day[day] = 0.0
                order.append(day)
            per_day[day] += cost

        today_total = per_day[order[0]] if len(order) >= 1 else 0.0
        prev_total = per_day[order[1]] if len(order) >= 2 else 0.0

        absorb(
            "cost",
            "daily",
            {"today": today_total, "prev": prev_total, "usd_today": today},
            flag_if=lambda v: v["prev"] > 0 and v["today"] > v["prev"] * 1.5,
            flag_reason="dags-omkostning >150% af går",
            learn_key="cost_daily",
        )

        return {
            "days": days,
            "today_cost": today,
            "week_cost": week,
            "summary": summary,
            "today_total": today_total,
            "prev_total": prev_total,
            **({"degraded": True, "error_type": degraded_err} if degraded_err else {}),
        }

    payload, age_s = await asyncio.to_thread(
        cached, "central:costs-daily", _COSTS_DAILY_TTL_S, _build)
    return {**payload, "cache_age_ms": int(age_s * 1000)}


@router.get("/council")
def get_council() -> dict:
    """Projicér råds-/swarm-surfacen (samme som ``/mc/council``) + absorbér den.

    Owner-gated. Self-safe: producent-fejl → tomt surface, stadig 200.
    Flagger hvis der ingen råds-sessioner er.
    """
    require_central_owner()

    try:
        from core.services.agent_runtime import build_council_surface
        surface = build_council_surface(limit=40)
    except Exception:
        surface = {}

    sessions = (
        (surface.get("sessions") or surface.get("councils") or [])
        if isinstance(surface, dict)
        else []
    )

    absorb(
        "council",
        "sessions",
        {"count": len(sessions)},
        flag_if=lambda v: v["count"] == 0,
        flag_reason="ingen aktive råd",
    )

    return {
        "council": surface if isinstance(surface, dict) else {},
        "sessions": sessions,
        "count": len(sessions),
    }


@router.get("/queues/scheduled")
def get_scheduled() -> dict:
    """Projicér ventende planlagte opgaver + absorbér antallet som nerve.

    Owner-gated. Self-safe: producent-fejl → tom liste, stadig 200.
    Flagger hvis der er mange (>20) ventende opgaver.
    """
    require_central_owner()

    degraded_err: str | None = None
    try:
        from core.services.scheduled_tasks import list_pending_for_current_user
        tasks = list_pending_for_current_user()
    except Exception as exc:
        tasks = []
        degraded_err = type(exc).__name__
    tasks = tasks or []

    absorb(
        "queue",
        "scheduled",
        {"count": len(tasks)},
        flag_if=lambda v: v["count"] > 20,
        flag_reason="mange ventende opgaver",
    )

    return {
        "tasks": tasks,
        "count": len(tasks),
        **({"degraded": True, "error_type": degraded_err} if degraded_err else {}),
    }


@router.get("/events")
def get_events(limit: int = 50, family: str | None = None) -> dict:
    """Projicér eventbus-feedet (recent / recent_by_family) + absorbér en tæller.

    Owner-gated. Self-safe: producent-fejl → tom liste, stadig 200. Kun en
    kompakt tæller absorberes — aldrig event-payloads i nerve-værdien.
    """
    require_central_owner()

    degraded_err: str | None = None
    try:
        from core.eventbus.bus import event_bus
        if family:
            items = event_bus.recent_by_family(family, limit=max(limit, 1))
        else:
            items = event_bus.recent(limit=max(limit, 1))
    except Exception as exc:
        items = []
        degraded_err = type(exc).__name__
    items = items or []

    absorb("events", "feed", {"count": len(items), "family": family or "all"})

    return {
        "items": items,
        "count": len(items),
        "family": family,
        **({"degraded": True, "error_type": degraded_err} if degraded_err else {}),
    }


@router.get("/memory-health")
def get_memory_health() -> dict:
    """Projicér memory-pipeline-surfacen (genbrug ``mc_memory_pipeline``) + absorbér.

    Owner-gated. Self-safe: producent-fejl → tomt surface, stadig 200. Flagger
    hvis dagens journal endnu mangler.
    """
    require_central_owner()

    try:
        from apps.api.jarvis_api.routes.mission_control import mc_memory_pipeline
        surface = mc_memory_pipeline(limit=10)
    except Exception:
        surface = {}
    if not isinstance(surface, dict):
        surface = {}

    brain = surface.get("jarvis_brain") or {}
    added_today = brain.get("added_today") or 0
    journal = surface.get("daily_journal") or {}
    journal_today = bool(journal.get("today_exists"))

    absorb(
        "memory",
        "pipeline",
        {"added_today": added_today, "journal_today": journal_today},
        flag_if=lambda v: not v["journal_today"],
        flag_reason="dagens journal mangler endnu",
    )

    return {"memory": surface, "added_today": added_today, "journal_today": journal_today}


@router.get("/runs")
def get_runs(limit: int = 20) -> dict:
    """Projicér de seneste visible runs (inkl. igangværende) + absorbér en liveness-tæller.

    Owner-gated. Self-safe: producent-fejl → tom liste med ``degraded=True``,
    stadig 200 så klienten kan skelne fejl fra ægte nul. Flagger hvis der er
    fejlede/afbrudte runs blandt de seneste.
    """
    require_central_owner()
    degraded_err: str | None = None
    try:
        from core.runtime.db import recent_visible_runs
        runs = recent_visible_runs(limit=max(limit, 1), include_running=True)
    except Exception as exc:
        runs = []
        degraded_err = type(exc).__name__
    runs = runs or []
    failed = [
        r for r in runs
        if isinstance(r, dict) and str(r.get("status") or "") in ("failed", "cancelled")
    ]
    absorb(
        "run",
        "list",
        {"count": len(runs), "failed": len(failed)},
        flag_if=lambda v: v["failed"] > 0,
        flag_reason="fejlede/afbrudte runs",
    )
    return {
        "runs": runs,
        "count": len(runs),
        "failed_count": len(failed),
        **({"degraded": True, "error_type": degraded_err} if degraded_err else {}),
    }


@router.get("/runs/{run_id}")
def get_run_detail(run_id: str) -> dict:
    """Projicér én run-detalje (opslag i de seneste 50 inkl. igangværende) + absorbér fund/status.

    Owner-gated. Self-safe: producent-fejl → ikke-fundet med ``degraded=True``, stadig 200.
    """
    require_central_owner()
    degraded_err: str | None = None
    try:
        from core.runtime.db import recent_visible_runs
        runs = recent_visible_runs(limit=50, include_running=True)
    except Exception as exc:
        runs = []
        degraded_err = type(exc).__name__
    match = next(
        (
            r for r in (runs or [])
            if isinstance(r, dict) and str(r.get("run_id") or "") == str(run_id)
        ),
        None,
    )
    absorb(
        "run",
        "detail",
        {"found": bool(match), "status": (match or {}).get("status") if match else None},
    )
    return {
        "run": match,
        "found": bool(match),
        **({"degraded": True, "error_type": degraded_err} if degraded_err else {}),
    }


@router.get("/autonomy")
def get_autonomy() -> dict:
    """Projicér autonomi-forslags-køen + absorbér den som nerve.

    Owner-gated. Self-safe: producent-fejl → tomt surface, stadig 200.
    Flagger hvis der er ventende forslag (afventer godkendelse).
    """
    require_central_owner()

    try:
        from core.services.autonomy_proposal_queue import build_autonomy_proposal_surface
        surface = build_autonomy_proposal_surface(limit=20)
    except Exception:
        surface = {}

    proposals = (
        (surface.get("proposals") or surface.get("items") or [])
        if isinstance(surface, dict)
        else []
    )
    pending = [
        p for p in proposals
        if isinstance(p, dict) and str(p.get("status") or "") == "pending"
    ]

    absorb(
        "autonomy",
        "proposal",
        {"count": len(proposals), "pending": len(pending)},
        flag_if=lambda v: v["pending"] > 0,
        flag_reason="ventende autonomi-forslag",
    )

    return {
        "autonomy": surface if isinstance(surface, dict) else {},
        "proposals": proposals,
        "pending_count": len(pending),
        "count": len(proposals),
    }


@router.get("/attention")
def get_attention() -> dict:
    """Projicér attention-budget-surfacen + absorbér liveness.

    Owner-gated. Self-safe: producent-fejl → tomt surface, stadig 200.
    """
    require_central_owner()
    try:
        from core.services.attention_budget import build_attention_budget_surface
        s = build_attention_budget_surface()
    except Exception:
        s = {}
    s = s if isinstance(s, dict) else {}
    absorb("attention", "budget", {"active": bool(s)}, learn_key="attention:budget")
    return {"attention": s}


@router.get("/skills")
def get_skills() -> dict:
    """Projicér skill-engine + skill-contract-registry + absorbér liveness.

    Owner-gated. Self-safe: hver producent-fejl → tomt surface, stadig 200.
    """
    require_central_owner()
    try:
        from core.services.skill_engine import build_skill_engine_surface
        eng = build_skill_engine_surface()
    except Exception:
        eng = {}
    try:
        from core.services.skill_contract_registry import (
            build_skill_contract_registry_surface,
        )
        reg = build_skill_contract_registry_surface()
    except Exception:
        reg = {}
    eng = eng if isinstance(eng, dict) else {}
    reg = reg if isinstance(reg, dict) else {}
    absorb("skill", "engine", {"active": bool(eng)}, learn_key="skill:engine")
    absorb("skill", "contracts", {"active": bool(reg)}, learn_key="skill:contracts")
    return {"engine": eng, "contracts": reg}


@router.get("/integrity")
def get_integrity() -> dict:
    """Projicér self-deception-guard-surfacen + absorbér liveness.

    Owner-gated. Self-safe: producent-fejl → tomt surface, stadig 200.
    """
    require_central_owner()
    try:
        from core.services.self_deception_guard import (
            build_self_deception_guard_surface,
        )
        s = build_self_deception_guard_surface()
    except Exception:
        s = {}
    s = s if isinstance(s, dict) else {}
    absorb(
        "integrity",
        "self_deception",
        {"active": bool(s)},
        learn_key="integrity:self_deception",
    )
    return {"integrity": s}


@router.get("/experiments")
def get_experiments() -> dict:
    """Projicér cognitive-core-experiments-surfacen + absorbér liveness.

    Owner-gated. Self-safe: producent-fejl → tomt surface, stadig 200.
    """
    require_central_owner()
    try:
        from core.services.cognitive_core_experiments import (
            build_cognitive_core_experiments_surface,
        )
        s = build_cognitive_core_experiments_surface()
    except Exception:
        s = {}
    s = s if isinstance(s, dict) else {}
    absorb("experiment", "runner", {"active": bool(s)}, learn_key="experiment:runner")
    return {"experiments": s}


# Kun visible-execution-relevante flags projiceres — aldrig hele settings-dict'en
# (undgå secrets/støj). Whitelist dækker både de nominelle execution-flags og de
# faktisk-eksisterende visible-lane-nøgler; ikke-eksisterende nøgler springes over.
_EXECUTION_KEYS = (
    "visible_execution_mode",
    "generative_autonomy_enabled",
    "cheap_lane_enabled",
    "agenda_authoritative",
    "gut_consumer_mode",
    "lag4_adaptation",
    "visible_model_provider",
    "visible_model_name",
    "visible_auth_profile",
    "cheap_model_lane",
    "primary_model_lane",
)


@router.get("/soul")
def get_soul() -> dict:
    """Projicér Jarvis' stadig-mørke sjæle-/tids-signaler som levende nerver.

    Længsel, identitets-drift, aktiv sansning, følelses-reparation, associativ
    genkaldelse, bruger-model, narrativ, kausal-inferens, signal-decay —
    daemons der PRODUCERER data men når hverken bevidstheden eller Centralen.
    Her får hver sit eget nerve-spor (sanses/læres/governes).

    Owner-gated. Self-safe: digestet kaster aldrig; hver signal-absorb i eget
    try/except. §24.4: KUN kompakt liveness+count pr. signal — aldrig rå tekst.
    """
    require_central_owner()

    from core.services.central_runtime_proxy import proxy_or_local
    from core.services.central_soul_digest import build_soul_digest

    try:
        digest = proxy_or_local("soul", build_soul_digest)
    except Exception:
        digest = {}
    if not isinstance(digest, dict):
        digest = {}

    signals = digest.get("signals") or {}
    if not isinstance(signals, dict):
        signals = {}
    live_count = digest.get("live_count") or 0
    total = digest.get("total") or 0

    # Absorbér HVER signal som sin egen levende nerve (trace+flag+læring), så
    # Centralen sporer + lærer af hvert enkelt mørkt signal. Self-safe pr. signal.
    for name, sig in signals.items():
        try:
            absorb("soul", name, sig, learn_key=f"soul:{name}")
        except Exception:
            pass

    # Aggregat-nerve: live_count/total + flag hvis ALLE signaler er mørke.
    try:
        absorb(
            "soul",
            "roster",
            {"live_count": live_count, "total": total},
            flag_if=lambda v: v["total"] > 0 and v["live_count"] == 0,
            flag_reason="ingen sjæle-signaler aktive",
        )
    except Exception:
        pass

    return {"signals": signals, "live_count": live_count, "total": total}


# Dark-products: mørkt daemon-PRODUKT → dets NATURLIGE cluster. Deres LLM-egress
# er allerede observeret (daemon_llm → central_llm_egress), men produktet selv
# har aldrig nået Centralen. (signal-navn → (cluster, nerve, learn_key)).
_DARK_ROUTES: dict[str, tuple[str, str, str]] = {
    "apophenia": ("integrity", "apophenia", "integrity:apophenia"),
    "dream_consolidation": ("cognition", "dream_consolidation", "cognition:dream_consolidation"),
    "deep_reflection": ("cognition", "deep_reflection", "cognition:deep_reflection"),
    "semantic_memory": ("memory", "semantic", "memory:semantic"),
    "rule_engine": ("governance", "rule_engine", "governance:rule_engine"),
    "voice_daemon": ("channel", "voice", "channel:voice"),
}


@router.get("/dark-products")
def get_dark_products() -> dict:
    """Projicér mørke daemon-PRODUKTER ind i Centralen som nerver.

    Mønster-skepsis (apophenia), drøm-konsolidering, dyb refleksion, semantisk
    hukommelse, regel-motor, stemme — daemons hvis LLM-egress allerede er
    observeret, men hvis faktiske produkt aldrig nåede Centralen. Hver absorbes
    i sin NATURLIGE cluster (integrity/cognition/memory/governance/channel).

    Owner-gated. Self-safe: digestet kaster aldrig; hver signal-absorb i eget
    try/except. §24.4: KUN kompakt liveness+count pr. signal — aldrig rå tekst.
    """
    require_central_owner()

    from core.services.central_runtime_proxy import proxy_or_local
    from core.services.central_dark_products_digest import build_dark_products_digest

    try:
        digest = proxy_or_local("dark_products", build_dark_products_digest)
    except Exception:
        digest = {}
    if not isinstance(digest, dict):
        digest = {}

    signals = digest.get("signals") or {}
    if not isinstance(signals, dict):
        signals = {}
    live_count = digest.get("live_count") or 0
    total = digest.get("total") or 0

    # Absorbér HVER signal i sin naturlige cluster (trace+flag+læring). Self-safe.
    for name, sig in signals.items():
        route = _DARK_ROUTES.get(name)
        if route is None:
            continue
        cluster, nerve, learn_key = route
        try:
            absorb(cluster, nerve, sig, learn_key=learn_key)
        except Exception:
            pass

    return {"signals": signals, "live_count": live_count, "total": total}


@router.get("/initiative")
def get_initiative() -> dict:
    """Projicér den gatede initiativ-stige + absorbér den som levende nerve.

    Rådets #3: initiativ stiger observe→propose→execute→learn med en gate før
    hvert løft. evaluate_ladder læser eksisterende tilstand (wants + forslag +
    seneste udfald) og afleder trin + gate — den UDFØRER intet.

    Owner-gated. Self-safe: producent-fejl → OBSERVE/lukket-gate-fallback,
    stadig 200. §24.4: KUN skalarer/labels returneres (aldrig rå want-tekst).
    """
    require_central_owner()
    try:
        from core.services.central_initiative_ladder import absorb_ladder
        result = absorb_ladder()
    except Exception:
        result = {
            "stage": "observe",
            "gate_open": False,
            "gate_reason": "utilgængelig",
            "top_initiative": "—",
            "counts": {"observe": 0, "propose": 0, "execute": 0, "learn": 0},
        }
    if not isinstance(result, dict):
        result = {}
    return {"initiative": result}


@router.get("/execution")
def get_execution() -> dict:
    """Projicér visible-execution-config (whitelisted flags) + absorbér liveness.

    Owner-gated. Self-safe: producent-fejl → tomt config, stadig 200. KUN
    whitelistede execution-flags returneres — aldrig hele settings-dict'en.
    """
    require_central_owner()
    try:
        from core.runtime.settings import load_settings
        st = load_settings()
        raw = st.to_dict() if hasattr(st, "to_dict") else st
    except Exception:
        raw = {}
    raw = raw if isinstance(raw, dict) else {}
    cfg = {k: raw.get(k) for k in _EXECUTION_KEYS if k in raw}
    absorb("execution", "config", cfg, learn_key="execution:config")
    return {"execution": cfg}


@router.get("/tone")
def get_tone() -> dict:
    """Projicér Centralens sproglige TONE-PROFIL (rådets #5) + absorbér den.

    J.A.R.V.I.S-kernen (præcis, køligt-varm, human, kortfattet) er konstant;
    system-/valens-tilstanden modulerer registeret (skarp ved uro/incidents,
    varm ved varme, vågen ved tryk). ``build_tone_profile`` absorb'er selv
    profilen som en levende nerve ("tone/profile").

    Owner-gated. Self-safe: producent-fejl → neutral profil, stadig 200.
    """
    require_central_owner()
    try:
        from core.services.central_tone import build_tone_profile
        profile = build_tone_profile()
    except Exception:
        profile = {}
    if not isinstance(profile, dict):
        profile = {}
    return {"tone": profile}


def _task_ref(task_id) -> str:
    """`task:<id>` — opgaven er sin egen rod.

    Selv-sikker: en manglende reference maa ikke kunne vaelte cockpittet.
    """
    try:
        from core.runtime.work_ref import lav
        return lav("task", str(task_id or ""))
    except Exception:
        return ""


@router.get("/work")
def get_work(limit: int = 12) -> dict:
    """Det aktive arbejde — opgave OG dens næste handling i samme række.

    ## Hvorfor denne rute findes

    `_runtime_work_surface()` i `mission_control_common.py` har siden den blev
    skrevet beregnet præcis det her: køede, kørende og **blokerede** opgaver,
    deres flows, et `current_focus` — og `flows.next_action`, altså feltet der
    svarer på «hvad venter den på?».

    Målt 13/9-2026: **ingen klient har nogensinde læst den.** Hver eneste
    forekomst af nøglen `runtime_work` er server-intern. Fladen var bygget,
    korrekt, og usynlig — husets hyppigste fejl i sin dyreste form.

    ## Hvorfor den ikke bare genbruges uændret

    Den gamle flade returnerer opgaver og flows som **to adskilte lister**. Et
    cockpit kan ikke bruge det: for at vise «denne opgave venter på dét» skal
    man selv sammenføje på `flow_id`, og gør hver klient det for sig, gør de
    det forskelligt.

    Her er de føjet sammen én gang, på serveren, hvor `flow_id`-relationen bor.

    ## Hvad den IKKE gør

    Den samler ikke de elleve andre arbejds-lagre. `claude_dispatch_audit`,
    `visible_runs`, `autonomy_proposals` og resten har hver deres id-rum, og
    `runtime_tasks.run_id` er i praksis fyldt med hjerteslags-tick-id'er, ikke
    kørsels-id'er. At lade som om de var samlet ville være værre end at vise ét
    ærligt udsnit.
    """
    require_central_owner()
    try:
        from core.runtime.db_runtime_flows import list_runtime_flows as list_flows
        from core.runtime.db_runtime_tasks import list_runtime_tasks as list_tasks
    except Exception as exc:
        return {"active": False, "arbejde": [], "antal": {}, "note": "lagrene kunne ikke laeses",
                "degraded": True, "source": "runtime_flows/runtime_tasks import",
                "error_type": type(exc).__name__}

    degraderet: list[dict] = []

    def _hent(f, status: str) -> list[dict]:
        try:
            return list(f(status=status, limit=max(1, limit)) or [])
        except Exception as exc:
            degraderet.append({"source": f"{getattr(f, '__name__', 'list')}({status})",
                               "error_type": type(exc).__name__})
            return []

    opgaver: list[dict] = []
    for status in ("running", "blocked", "queued"):
        opgaver.extend(_hent(list_tasks, status))

    flows: list[dict] = []
    for status in ("running", "blocked", "queued"):
        flows.extend(_hent(list_flows, status))
    pr_flow = {str(f.get("flow_id") or ""): f for f in flows if f.get("flow_id")}

    arbejde: list[dict] = []
    for t in opgaver:
        flow = pr_flow.get(str(t.get("flow_id") or "")) or {}
        # `next_action` er flowets; `blocked_reason` er opgavens. Et cockpit
        # skal kunne se BEGGE — de svarer paa hvert sit spoergsmaal: «hvad er
        # naeste skridt» og «hvorfor staar den stille».
        arbejde.append({
            "task_id": t.get("task_id"),
            # RODEN og OPHAVET — to felter, to spoergsmaal.
            #
            # `work_ref` siger HVILKET stykke arbejde det er (opgaven er sin
            # egen rod), `origin_ref` siger HVORFOR det findes (et tick, en
            # kartograf). Begge er praefiksede, saa de kan oploeses ét sted i
            # stedet for at hver flade gaetter paa id-rummet.
            "work_ref": _task_ref(t.get("task_id")),
            "origin_ref": t.get("origin_ref") or "",
            "kind": t.get("kind"),
            "origin": t.get("origin"),
            "status": t.get("status"),
            "goal": t.get("goal"),
            "priority": t.get("priority"),
            "owner": t.get("owner"),
            "blocked_reason": t.get("blocked_reason") or "",
            "flow_id": t.get("flow_id") or "",
            "current_step": flow.get("current_step") or "",
            "next_action": flow.get("next_action") or "",
            "attempt_count": flow.get("attempt_count") or 0,
            "last_error": flow.get("last_error") or "",
            "updated_at": t.get("updated_at"),
        })

    # Flows uden en opgave er ikke stoej — det er forældreloest arbejde, og det
    # er praecis den slags der ellers koerer videre uden at nogen ved det.
    kendte = {str(t.get("flow_id") or "") for t in opgaver}
    foraeldreloese = [f for f in flows if str(f.get("flow_id") or "") not in kendte]

    antal = {
        "running": sum(1 for a in arbejde if a["status"] == "running"),
        "blocked": sum(1 for a in arbejde if a["status"] == "blocked"),
        "queued": sum(1 for a in arbejde if a["status"] == "queued"),
        "foraeldreloese_flows": len(foraeldreloese),
    }
    blokerede = [a for a in arbejde if a["status"] == "blocked"]

    absorb(
        "runtime", "work",
        {"antal": antal, "blokerede": len(blokerede)},
        flag_if=lambda v: v["blokerede"] > 0,
        flag_reason="arbejde staar blokeret",
    )
    return {
        "active": bool(arbejde or foraeldreloese),
        "arbejde": arbejde,
        "foraeldreloese_flows": foraeldreloese,
        "antal": antal,
        **({"degraded": True, "source": "runtime_flows/runtime_tasks",
            "error_type": degraderet[0]["error_type"], "failures": degraderet}
           if degraderet else {}),
    }
