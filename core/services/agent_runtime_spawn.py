"""Agent runtime — spawn, execution, messaging, scheduling & lifecycle.

Split out of ``agent_runtime`` (behavior-preserving). Owns the single-agent
lifecycle: spawning, prompt-building, execution (including the guarded tool
loop hand-off), Jarvis<->agent and peer messaging, scheduling, stale-cleanup,
budget/retry enforcement, and terminal lifecycle transitions
(cancel/suspend/resume/expire/promote/recover).

Re-exported via ``core.services.agent_runtime`` for backward compatibility.
"""

from __future__ import annotations

import json
import time
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from core.services.agent_runtime_base import (
    AGENT_ROLE_TEMPLATES,
    MAX_AGENT_TURNS,
    MAX_CONCURRENT_AGENTS,
    MAX_SPAWN_DEPTH,
    RETRY_BASE_SECONDS,
    _ACTIVE_STATUSES,
    _facade,
    _json_loads,
    _now_iso,
    _role_needs_tools,
    _run_agent_tool_loop,
    _tool_using_roles,
    agent_tools_enabled,
    cheap_lane_status_surface,
    create_agent_message,
    create_agent_registry_entry,
    create_agent_run,
    create_agent_schedule,
    event_bus,
    get_agent_registry_entry,
    list_agent_messages,
    list_agent_registry_entries,
    list_agent_schedules,
    logger,
    update_agent_registry_entry,
    update_agent_run,
    update_agent_schedule,
)
from core.services.agent_runtime_surfaces import (
    build_agent_detail_surface,
    build_council_detail_surface,  # re-export convenience (council callers)
)


def _maybe_relay_watcher_signal(*, agent_id: str, name: str, text: str) -> None:
    """Emit watcher.signal event when output contains notable content."""
    words = set(text.lower().split())
    if not words.intersection(_WATCHER_RELAY_KEYWORDS):
        return
    try:
        event_bus.publish(
            "watcher.signal",
            {
                "agent_id": agent_id,
                "name": name,
                "excerpt": text[:300],
                "timestamp": datetime.now(UTC).isoformat(),
            },
        )
    except Exception:
        pass


_WATCHER_RELAY_KEYWORDS = frozenset({
    "found", "changed", "alert", "detected", "important", "critical",
    "urgent", "noticed", "update", "warning", "significant", "new",
})


def _spawn_depth_for(parent_agent_id: str) -> int:
    """Return depth for a new child agent (parent_depth + 1)."""
    if not parent_agent_id or parent_agent_id == "jarvis":
        return 0
    parent = get_agent_registry_entry(parent_agent_id)
    if parent is None:
        return 0
    try:
        ctx = json.loads(str(parent.get("context_json") or "{}"))
        return int(ctx.get("spawn_depth") or 0) + 1
    except Exception:
        return 1


#: En scout er en `researcher` med en LÆSENDE værktøjs-politik. Samme to
#: navne som `background_jobs._SCOUT_POLICIES` bruger til at vise dem i
#: baggrundsjob-panelet — en agent der kan skrive er ikke en scout.
_SCOUT_POLICIES = frozenset({"read-only-runtime", "read-only-workstation"})

#: HVAD ROUTEREN SO VÆLGER, målt på CT105 26/9-2026 med samme router:
#:
#:     i dag (gratis)     chatanywhere / gpt-4.1-mini
#:     med betalt         copilot-premium / claude-sonnet-5
#:     uden copilot       chinaapi-premium / claude-opus-5
#:
#: Første udgave af denne ændring udelukkede `copilot-premium`, fordi jeg
#: antog at Bjørns eget abonnement ikke måtte bruges på agent-arbejde. Han
#: rettede mig: «det er meningen copilot premium er til hans agenter, og nu
#: chinaapi». Begge er altså kandidater, og routeren vælger på kapabilitet.
#: Der er ingen udelukkelses-mængde — den ville have holdt den bedste model
#: ude af netop den pulje den var tiltænkt.


def _scout_maa_betale(role: str, tool_policy: str) -> bool:
    """Må denne agent vælge blandt de BETALTE udbydere?

    Bjørn 26/9-2026: «de skal i hans scout pulje» — om frontiermodellerne på
    chinaapi-kontoen (claude-opus-5, gpt-5.5, kimi-k3, gemini-3.8).

    HVORFOR DET KRÆVEDE EN ÆNDRING OG IKKE BARE EN KATALOG-POST: mekanismen
    fandtes i forvejen. `cost_class: "paid"` holder en udbyder ude af cheap
    lane, og `central_route` lukker den ind i agent-puljen når `allow_paid`
    er sat — `freetheai`s egen kommentar beskriver netop den vej. Men
    **`allow_paid=True` blev aldrig sendt af nogen.** Begge kaldsteder i denne
    fil stod hårdkodet på `False`, så porten har været bygget og lukket hele
    tiden.

    Kun scouten får nøglen. De øvrige tool-roller (critic, planner, executor …)
    er uændret på gratis, for de kører i løkker hvor et betalt kald pr. runde
    ville løbe fra os uden at nogen så det.

    I agent-banen vægtes kapabilitet FØRST (`central_route`: `-cap` før rank),
    så en stærk betalt model vinder over en svag gratis — hvilket er hele
    formålet her.
    """
    return str(role or "") == "researcher" and str(tool_policy or "") in _SCOUT_POLICIES


def spawn_agent_task(
    *,
    role: str,
    goal: str,
    system_prompt: str = "",
    tool_policy: str = "",
    allowed_tools: list[str] | None = None,
    parent_agent_id: str = "jarvis",
    persistent: bool = False,
    ttl_seconds: int = 0,
    budget_tokens: int = 0,
    max_turns: int = 0,
    context: dict[str, object] | None = None,
    result_contract: dict[str, object] | None = None,
    execution_mode: str = "solo-task",
    auto_execute: bool = True,
    council_id: str = "",
    provider: str = "",
    respekter_model: bool = False,
    model: str = "",
    contract: dict[str, object] | None = None,
) -> dict[str, object]:
    _check_spawn_limits()
    if max_turns <= 0:
        max_turns = MAX_AGENT_TURNS
    spawn_depth = _spawn_depth_for(str(parent_agent_id or ""))
    # recursion_guard (2026-07-24): route the depth bound through the durable guard
    # so it becomes live + runtime-tunable. Semantics preserved exactly: the old
    # check raised on spawn_depth > MAX_SPAWN_DEPTH (inclusive bound), and
    # can_spawn returns depth < max_depth, so max_depth=MAX_SPAWN_DEPTH+1 keeps the
    # same allowed set. Concurrency stays on _check_spawn_limits (above) — the guard's
    # durable counter is intentionally NOT wired here to avoid double-gating.
    from core.services import recursion_guard as _rg
    if not _rg.can_spawn(spawn_depth, max_depth=MAX_SPAWN_DEPTH + 1):
        raise ValueError(
            f"spawn depth limit reached: {spawn_depth}/{MAX_SPAWN_DEPTH} — recursion chain too deep"
        )
    allowed_tools = allowed_tools or []
    # Fri tekst er TILLADT (rollen er en label, ikke en enum — se skemaet for
    # spawn_agent_task). Men foer 2/10-2026 skete faldet TAVST: maalt i
    # agent_registry stod 13 koersler med et rollenavn der ikke findes i
    # templaten — fire af dem med opgaveteksten klaebet paa («navn — spoergsmaal»).
    # Ingen kunne se at de alle sammen koerte researcher-templaten. Faldet
    # bevares; kun tavsheden fjernes.
    template = AGENT_ROLE_TEMPLATES.get(role)
    if template is None:
        logger.warning(
            "ukendt agent-rolle %r — bruger researcher-templaten som bund "
            "(fri tekst er tilladt; send system_prompt for en egen persona)",
            role,
        )
        template = AGENT_ROLE_TEMPLATES["researcher"]
    system_prompt = str(system_prompt or template["system_prompt"])
    tool_policy = str(tool_policy or template["default_tool_policy"])
    # Expand tool_policy → concrete tools when the caller gave no explicit allowlist
    # (2026-07-23). Without this a tool-using role (read-only-runtime / can-spawn)
    # spawned with allowed_tools=[] got ZERO tools → the model fabricated tool output
    # (hallucinated file lists). Done BEFORE the parent-ceiling so the expansion is
    # still bounded by never-escalate. See agent_runtime_base.tools_for_policy.
    if not allowed_tools:
        from core.services.agent_runtime_base import tools_for_policy
        allowed_tools = tools_for_policy(tool_policy)
        if (contract is not None and allowed_tools and "agent_note" not in allowed_tools
                and bool(template.get("memory_tools", True))):
            # Kontrakt-bundne agenter med vaerktoejer faar deres egen hukommelse (spec 7.2). Navnet er en
            # funktion af politikken og at agenten er kontrakt-bundet - ikke af opgaveteksten - saa
            # agentens vaerktoejsarray er fast for dens levetid.
            allowed_tools = [*allowed_tools, "agent_note"]
    # Fase 2 Task 3: strictest-mode inheritance — never-escalate ceiling. A
    # child agent's effective tool allowlist is the requested tools
    # intersected with the parent's own allowlist, so a child can never gain
    # a tool its parent lacks. The root parent ("jarvis") has no ceiling
    # (full catalog) — everything else spawns FROM some existing agent whose
    # own allowlist already bounds it.
    if str(parent_agent_id or "jarvis") != "jarvis":
        parent_entry = get_agent_registry_entry(str(parent_agent_id))
        parent_allowed = None
        if parent_entry is not None:
            parent_allowed = _json_loads(str(parent_entry.get("allowed_tools_json") or "[]"), [])
        if isinstance(parent_allowed, list) and parent_allowed:
            allowed_tools = [t for t in allowed_tools if t in set(parent_allowed)]
    context = context or {}
    context["spawn_depth"] = spawn_depth
    if _scout_maa_betale(role, tool_policy) and not context.get("user_id"):
        # Capture the principal before a background scout loses its request
        # context. Never infer an owner later while delivering its result.
        try:
            from core.identity.workspace_context import current_user_id
            user_id = str(current_user_id() or "").strip()
            if user_id:
                context["user_id"] = user_id
        except Exception:
            logger.warning("kunne ikke knytte scout til bruger ved oprettelse",
                           exc_info=True)
    result_contract = result_contract or {
        "summary": True,
        "findings": True,
        "recommendation": True,
        "confidence": True,
        "blockers": True,
    }
    # De kollektive lag (skills.md pr. rollenavn, tvaer-agent-observationer) har INGEN ejer- eller
    # sessionsfilter; de maa derfor ikke ind i en ANDEN brugers agent (spec 7.2). Uden en kendt
    # bruger i konteksten (legacy) er adfaerden uaendret.
    _anden_bruger = False
    try:
        from core.identity.owner_resolver import owner_user_id as _platform_owner
        _cu = str((context or {}).get("user_id") or "").strip()
        _anden_bruger = bool(_cu) and _cu != str(_platform_owner() or "").strip()
    except Exception:
        logger.warning("kunne ikke afgoere om agentens ejer er platformens ejer", exc_info=True)
    # Layer 2 (Scout Memory): inject role's learned skills.md if present
    try:
        if _anden_bruger:
            raise LookupError("kollektivt lag springes over for en anden brugers agent")
        from core.services.agent_skill_library import get_skills
        skills_info = get_skills(role)
        if skills_info.get("exists") and skills_info.get("content"):
            skills_text = str(skills_info["content"])[:3000]
            system_prompt = (
                f"{system_prompt}\n\n"
                "## Lærte mønstre (cross-session skills.md)\n"
                f"{skills_text}\n"
                "Brug `append_skill_observation` ved completion hvis du opdager "
                "et nyt mønster der er værd at huske."
            )
    except Exception:
        pass

    # Layer 3 (Scout Memory): inject relevant cross-agent observations
    try:
        if _anden_bruger:
            raise LookupError("kollektivt lag springes over for en anden brugers agent")
        from core.services.cross_agent_memory import cross_agent_recall_section
        cross_agent_text = cross_agent_recall_section(role=role, query=goal)
        if cross_agent_text:
            system_prompt = (
                f"{system_prompt}\n\n{cross_agent_text}\n"
                "Disse observationer kommer fra andre agenter der har arbejdet med "
                "lignende emner. Brug dem som baggrund — verificér selv før du regner med dem."
            )
    except Exception:
        pass
    if not provider or not model:
        # Task-aware routing: classify goal → tier, look up role's tier-specific
        # provider/model from council_models.json. Falls through to flat
        # role-default if config has no tiers, or to cheap_lane defaults
        # below if no role match.
        try:
            from core.services.role_model_resolver import resolve_role_model
            resolved = resolve_role_model(role=role, goal=goal)
            provider = str(provider or resolved.get("provider") or "")
            model = str(model or resolved.get("model") or "")
        except Exception:
            pass
    # Capability floor for TOOL-USING roles (2026-07-23): council_models.json pins
    # some roles' "fast" tier to nvidia-nim/llama-3.1-8b — an 8B that HALLUCINATES
    # tool output (fabricates file lists instead of reading find_files; the config's
    # own note warns tool roles need capable providers). If a tool-using role
    # resolved BELOW the capability floor, upgrade it via the capability-ranked agent
    # router (deepseek/70B/qwen3-32b/nemotron-120B). Reflection roles (filosof/etiker)
    # and already-capable configs are untouched. Se central_route._model_capability.
    #
    # 10/11-2026: listen er nu UDLEDT af `default_tool_policy` (se
    # `_tool_using_roles` i base). Foer var den en literal der ogsaa indeholdt
    # `synthesizer` og `devils_advocate` — to roller med policy `"none"`, altsaa
    # nul vaerktoejer. Listen paastod altsaa noget andet end den besluttede.
    # Nu spoerger vi den samme funktion som resten af systemet: har rollen
    # faktisk vaerktoejer? Det er den ene sandhed, ikke en kopi af den.
    _TOOL_ROLES = _tool_using_roles()
    # Scouten må bruge de BETALTE modeller (Bjørn 26/9-2026: «de skal i hans
    # scout pulje»). Se `_scout_maa_betale` nedenfor for hvorfor det kræver
    # et flag der aldrig har været brugt.
    _betal = _scout_maa_betale(role, tool_policy)
    # Denne blok fyrer KUN naar kalderen har valgt eksplicit — og den kasserer
    # netop det valg. MAALT 10/9-2026: explores rotation valgte
    # `mistral/ministral-3b-latest` (capability 0,28), vagten kasserede det, og
    # routeren svarede `nemotron-3-ultra` — praecis den model der er MAALT til
    # aldrig at kalde vaerktoejer (0 kald paa 87 koersler). Tre runder i traek,
    # samme model. Rotationen var koblet paa og uden virkning.
    #
    # To vaern derfor:
    #   * `respekter_model` — har kalderen ALLEREDE anvendt sin egen egnetheds-
    #     port, er valget hans. En anden vagt ovenpaa er ikke ekstra sikkerhed,
    #     den er en tilsidesaettelse.
    #   * Og selv naar vi omruter: erstatningen skal kunne kalde vaerktoejer.
    #     En vagt der bytter en svag model for en der FABRIKERER, goer det
    #     vaerre.
    if role in _TOOL_ROLES and provider and model and not respekter_model:
        try:
            from core.services.central_route import _model_capability
            if _model_capability(provider, model) < 0.6:
                from core.services.agent_pool_router import route_agent_task
                _rr = route_agent_task(kind=role, allow_paid=_betal)
                _rp, _rm = str(_rr.get("provider") or ""), str(_rr.get("model") or "")
                _duer = True
                try:
                    from core.services.tool_calling_evidence import (
                        kan_kalde_vaerktoejer,
                    )
                    _duer = kan_kalde_vaerktoejer(_rp, _rm)
                except Exception:
                    pass
                if _rp and _rm and _duer:
                    provider, model = _rp, _rm
                elif _rp and not _duer:
                    logger.info("beholder %s/%s — routerens %s/%s er maalt til "
                                "aldrig at kalde vaerktoejer", provider, model,
                                _rp, _rm)
        except Exception:
            pass
    if not provider or not model:
        # Capability-ranked agent router: pick a STRONG free model for the sub-agent's
        # own reasoning instead of whatever priority-first default the cheap lane held.
        # Same router the jc task-lane uses; free-first (backend spawns = Jarvis' gratis
        # arbejdskraft). Only reached when config gave no provider/model at all.
        try:
            from core.services.agent_pool_router import route_agent_task
            _rr = route_agent_task(kind=role, allow_paid=_betal)
            provider = str(provider or _rr.get("provider") or "")
            model = str(model or _rr.get("model") or "")
        except Exception:
            pass
    if not provider or not model:
        # Fallback: cheap_lane current default.
        selected = cheap_lane_status_surface().get("selected_target") or {}
        provider = str(provider or selected.get("provider") or "")
        model = str(model or selected.get("model") or "")
    agent_id = f"agent-{uuid4().hex}"
    thread_id = f"agent-thread-{uuid4().hex}"
    # Agents-cluster: agent-spawn synligt i Centralen (pool/swarm/council). Self-safe.
    try:
        from core.services.agents import note_agent_spawn
        note_agent_spawn(agent_id, role, parent=str(parent_agent_id or ""),
                         council_id=str(council_id or ""), mode=str(execution_mode or ""))
    except Exception:
        pass
    next_wake_at = ""
    if persistent and ttl_seconds > 0:
        next_wake_at = (datetime.now(UTC) + timedelta(seconds=int(ttl_seconds))).isoformat()
    agent = create_agent_registry_entry(
        agent_id=agent_id,
        parent_agent_id=parent_agent_id,
        owner_agent_id="jarvis",
        council_id=council_id,
        kind="persistent-watcher" if persistent else "subagent",
        role=role,
        goal=goal,
        status="queued" if auto_execute else "planned",
        lane="cheap",
        provider=provider,
        model=model,
        system_prompt=system_prompt,
        tool_policy=tool_policy,
        allowed_tools_json=json.dumps(allowed_tools),
        persistent=persistent,
        ttl_seconds=ttl_seconds,
        next_wake_at=next_wake_at,
        budget_tokens=budget_tokens,
        max_turns=max_turns,
        context_json=json.dumps(context),
        result_contract_json=json.dumps(result_contract),
    )
    # agent-contract-v1 (A2): ejer + oprindelsessession fra den autentificerede kontekst.
    from core.services.agent_contract_bridge import bind_new_agent
    bind_new_agent(agent_id=agent_id, parent_agent_id=str(parent_agent_id or ""), goal=goal,
                   persistent=persistent, context=context, budget_tokens=budget_tokens,
                   max_turns=max_turns, result_contract=result_contract, **(contract or {}))
    # Per-agent transcript: metadata sidecar + lifecycle event + sidechain
    try:
        from core.services.agent_transcript import write_meta, write_lifecycle, write_sidechain
        write_meta(agent_id, {
            "agent_id": agent_id,
            "role": role,
            "goal": goal,
            "parent_agent_id": parent_agent_id,
            "provider": provider,
            "model": model,
            "tool_policy": tool_policy,
            "allowed_tools": allowed_tools,
            "persistent": persistent,
            "ttl_seconds": ttl_seconds,
            "max_turns": max_turns,
            "execution_mode": execution_mode,
        })
        write_lifecycle(agent_id, "spawned", note=f"role={role}")
        write_sidechain(agent_id, role, goal)
    except Exception:
        pass  # transcript er non-critical
    create_agent_message(
        message_id=f"agent-msg-{uuid4().hex}",
        thread_id=thread_id,
        agent_id=agent_id,
        direction="jarvis->agent",
        role="system",
        kind="task-brief",
        content=goal,
    )
    create_agent_message(
        message_id=f"agent-msg-{uuid4().hex}",
        thread_id=thread_id,
        agent_id=agent_id,
        direction="jarvis->agent",
        role="system",
        kind="system-prompt",
        content=system_prompt,
    )
    if persistent and ttl_seconds > 0:
        schedule_agent_task(
            agent_id=agent_id,
            schedule_kind="interval-seconds",
            delay_seconds=ttl_seconds,
            activate=True,
        )

    if not auto_execute:
        return build_agent_detail_surface(agent_id) or agent

    return execute_agent_task(agent_id=agent_id, thread_id=thread_id, execution_mode=execution_mode)


def _agent_thread_id(agent_id: str) -> str:
    messages = list_agent_messages(agent_id=agent_id, limit=1)
    if messages:
        thread_id = str(messages[0].get("thread_id") or "")
        if thread_id:
            return thread_id
    return f"agent-thread-{agent_id}"


def _format_messages(messages: list[dict[str, object]], *, limit: int = 14) -> str:
    selected = messages[-limit:]
    lines: list[str] = []
    for message in selected:
        direction = str(message.get("direction") or "message")
        kind = str(message.get("kind") or "message")
        content = str(message.get("content") or "").strip()
        if not content:
            continue
        lines.append(f"[{direction} | {kind}] {content}")
    return "\n\n".join(lines)


def _result_contract_text(contract: dict[str, object]) -> str:
    keys = [key for key, enabled in contract.items() if enabled]
    if not keys:
        return "summary, findings, recommendation, confidence, blockers"
    return ", ".join(keys)


def _build_agent_prompt(
    *,
    agent: dict[str, object],
    messages: list[dict[str, object]],
    execution_mode: str,
    extra_instruction: str = "",
) -> str:
    result_contract = _json_loads(str(agent.get("result_contract_json") or "{}"), {})
    context = _json_loads(str(agent.get("context_json") or "{}"), {})
    return (
        f"System prompt:\n{agent.get('system_prompt') or ''}\n\n"
        f"Role: {agent.get('role') or 'agent'}\n"
        f"Goal: {agent.get('goal') or ''}\n"
        f"Execution mode: {execution_mode}\n"
        f"Context package: {json.dumps(context, ensure_ascii=True)}\n"
        f"Expected sections: {_result_contract_text(result_contract)}\n\n"
        "Conversation so far:\n"
        f"{_format_messages(messages)}\n\n"
        f"{extra_instruction}".strip()
    )


def _snapshot_tools(agent: dict[str, object]) -> list[dict]:
    """Det vaerktoejsskema agenten faktisk faar (tomt naar den koerer uden haender)."""
    from core.runtime.db_agent_contract import open_assignment_for_agent
    # En DB-fejl her maa ikke nedgradere en kontraktagent til en tekst-agent.
    contract_agent = bool(open_assignment_for_agent(str(agent.get("agent_id") or "")))
    try:
        if not contract_agent and not agent_tools_enabled():
            return []
        from core.services.agent_runtime_base import _build_agent_tools_payload
        allowed = _json_loads(str(agent.get("allowed_tools_json") or "[]"), [])
        allowed = allowed if isinstance(allowed, list) else []
        # Samme symmetri-regel som in-process-stien (`agent_runtime_base`): en
        # kontraktagent der KAN modtage en besked midt i runnet skal ogsaa kunne svare.
        # Uden dette fryses skemaet her og giver workeren en ensrettet kanal.
        if contract_agent and "send_message_to_agent" not in allowed:
            allowed = [*allowed, "send_message_to_agent"]
        return _build_agent_tools_payload(allowed)
    except Exception:
        logger.warning("kunne ikke bygge vaerktoejsskema til promptsnapshot", exc_info=True)
        if contract_agent:
            raise
        return []


def _live_run(run_id: str) -> str:
    """Det runforsoeg der koerer nu (G): foelger en failover-kaede; aldrig en undtagelse."""
    try:
        from core.runtime.db_agent_attempts import live_run_id
        return live_run_id(run_id)
    except Exception:
        logger.warning("kunne ikke afgoere det levende runforsoeg for %s", run_id, exc_info=True)
        return run_id


#: Hvor mange gange en ``partial``-dom må sende den samme agent tilbage.
#: Loftet findes fordi dommeren er et model-kald: svarer den ``partial`` på
#: hvert forsøg, ville fortsættelsen ellers køre i ring på Jarvis' kvote.
_MAX_DELIVERY_CONTINUATIONS = 2


def _delivery_continue(agent_id: str, result: dict[str, object]) -> tuple[str, str, str]:
    """Send agenten tilbage med dommerens feedback som ny opgave.

    Genbruger ``followup_agent``: den opretter et nyt assignment og et nyt run
    på samme agent-id, provisionerer worktreen og bærer idempotency-nøglen.
    En egen gen-dispatch ville være endnu et system ved siden af det der
    allerede ejer spørgsmålet — samme fejl som den lokale lease.

    Returnerer tomme strenge når fortsættelsen blev sat i gang: runnet er
    afsluttet korrekt, og det nye run bærer arbejdet videre. Er loftet nået
    eller kunne fortsættelsen ikke oprettes, lukkes runnet som ``declined``
    — et arbejde der ikke bliver færdigt er ikke en succes.
    """
    feedback = str(result.get("delivery_reason") or "").strip()
    try:
        from core.runtime.db_agent_contract import open_assignment_for_agent
        from core.runtime.db_agent_runtime import get_agent_registry_entry
        from core.services import agent_contract_service as _svc

        asg = open_assignment_for_agent(agent_id)
        if not asg:
            return "declined", "DELIVERY_NOT_SOLVED", "delivery"
        # Tællingen læses af assignment-sporet, ikke af en tæller vi selv
        # holder: `agent_registry` har ingen kolonne til den, og et genstartet
        # run skal se de forsøg der allerede er brugt. `operation` er den
        # kolonne fortsættelsen selv skriver i, så sporet er selvbeskrivende.
        agent = get_agent_registry_entry(agent_id) or {}
        forsøgt = _fortsaettelser_brugt(
            owner_user_id=str(asg.get("owner_user_id") or ""),
            origin_session_id=str(asg.get("origin_session_id") or ""),
            agent_id=agent_id,
        )
        if forsøgt >= _MAX_DELIVERY_CONTINUATIONS:
            logger.info(
                "leverance-dommen bad om fortsaettelse for %s, men loftet er "
                "naaet (%s/%s) — runnet lukkes som ikke loest",
                agent_id, forsøgt, _MAX_DELIVERY_CONTINUATIONS)
            return "declined", "DELIVERY_NOT_SOLVED", "delivery"

        # RESTERENDE budget, ikke loftet. (6/12-2026) Foerste version sendte
        # agentens `budget_tokens` videre, saa to fortsaettelser gav tre gange
        # den kvote opgaven var tildelt — og en `partial`-dom kunne dermed
        # fordyre en koersel uden at nogen havde besluttet det. Et opbrugt
        # budget lukker som ikke-loest: en fortsaettelse uden kvote ville
        # starte et run der ikke kan fuldfoere.
        loft = int(agent.get("budget_tokens") or 0)
        brugt = int(agent.get("tokens_burned") or 0)
        resterende = max(0, loft - brugt) if loft > 0 else 0
        if loft > 0 and resterende <= 0:
            logger.info(
                "leverance-dommen bad om fortsaettelse for %s, men budgettet er "
                "opbrugt (%s/%s) — runnet lukkes som ikke loest",
                agent_id, brugt, loft)
            return "declined", "DELIVERY_NOT_SOLVED", "delivery"

        oprindeligt = str(asg.get("goal") or "").strip()
        maal = oprindeligt
        if feedback:
            maal = (
                f"{oprindeligt}\n\n"
                f"En tidligere leverance paa denne opgave blev vurderet som "
                f"mangelfuld: {feedback}\n"
                f"Færdiggør de krav der mangler. Byg paa det arbejde der "
                f"allerede ligger i worktreen frem for at starte forfra."
            ).strip()
        svar = _svc.followup_agent(
            owner_user_id=str(asg.get("owner_user_id") or ""),
            origin_session_id=str(asg.get("origin_session_id") or ""),
            parent_run_id=str(asg.get("parent_run_id") or ""),
            agent_id=agent_id,
            goal=maal,
            expected_result=str(asg.get("expected_result") or ""),
            budget_tokens=resterende,
            # Nøglen gør et gentaget kald idempotent: samme dom må ikke give
            # to fortsættelser af samme run.
            idempotency_key=f"delivery-continue:{asg.get('assignment_id')}:{forsøgt + 1}",
            operation="delivery_continue",
        )
        if str(svar.get("status") or "") == "error":
            logger.warning(
                "leverance-dommen bad om fortsaettelse for %s, men followup "
                "blev afvist: %s", agent_id, svar.get("error_code"))
            return "declined", "DELIVERY_NOT_SOLVED", "delivery"
        return "", "", ""
    except Exception:
        logger.warning(
            "leverance-dommen bad om fortsaettelse for %s, men den kunne ikke "
            "oprettes — runnet lukkes som ikke loest", agent_id, exc_info=True)
        return "declined", "DELIVERY_NOT_SOLVED", "delivery"


def _fortsaettelser_brugt(*, owner_user_id: str, origin_session_id: str, agent_id: str) -> int:
    """Hvor mange fortsættelser dommen allerede har udløst for denne agent.

    Læses fra ``agent_assignments``: hver fortsættelse er et assignment med
    ``operation='delivery_continue'``. Sporet er dermed det samme som
    fortsættelsen selv skriver, og et genstartet run ser de brugte forsøg.
    En fejl her giver 0 — loftet må ikke kunne omgås ved at læse fejlagtigt,
    men et læse-fejl må heller ikke blokere en ellers gyldig fortsættelse.
    """
    try:
        from core.runtime.db_core import connect
        with connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM agent_assignments WHERE owner_user_id=? "
                "AND origin_session_id=? AND agent_id=? AND operation=?",
                (owner_user_id, origin_session_id, agent_id, "delivery_continue"),
            ).fetchone()
        return int(row[0]) if row else 0
    except Exception:
        logger.warning("kunne ikke laese fortsaettelses-tal for %s", agent_id, exc_info=True)
        return 0


def _delivery_verdict_outcome(agent_id: str, result: dict[str, object]) -> tuple[str, str, str]:
    """Omsæt leverance-dommen til et run-udfald — og udfør dens handling.

    (6/12-2026) Fase E's ``delivery_action`` blev sat på resultatet, men havde
    ingen produktionsforbruger: dommen var ren information på et run der gik
    videre uanset hvad. Det er præcis fejlformen ved ``resume_deferred``.

      reject      -> runnet lukkes som ``declined`` (leverancen er ikke løst)
      integrate   -> den EKSISTERENDE integrationskontrol anmodes
      investigate -> Centralen får et signal Jarvis kan se
      continue    -> agenten sendes tilbage med feedbacken som ny opgave

    ``continue`` var indtil 6/12-2026 kun et felt i payloaden: feedbacken
    fandtes, men agenten blev aldrig sendt tilbage, så en mangelfuld leverance
    var i praksis en fejlet agent. Den genbruger ``followup_agent`` — nyt
    assignment, nyt run, samme agent-id — frem for at opfinde en gen-dispatch.

    Loftet er ikke kosmetik: en dommer der svarer ``partial`` på hvert forsøg
    ville ellers sende den samme agent i ring på Jarvis' kvote. Efter
    ``_MAX_DELIVERY_CONTINUATIONS`` forsøg lukkes runnet som ``declined`` med
    ``DELIVERY_NOT_SOLVED`` — samme udfald som ``reject``, for et arbejde der
    ikke bliver færdigt er ikke en succes uanset hvor mange gange det prøves.

    Kaster aldrig: en dom der fejler må ikke vælte et run der ellers sluttede.
    Returnerer ``(status, error_code, error_phase)`` — tomme strenge betyder
    «dommen ændrer ikke udfaldet».
    """
    action = str(result.get("delivery_action") or "")
    if action == "reject":
        return "declined", "DELIVERY_NOT_SOLVED", "delivery"
    if action == "continue":
        return _delivery_continue(agent_id, result)
    if action == "integrate":
        try:
            from core.runtime.db_agent_contract import open_assignment_for_agent
            from core.services import agent_integration as _ai
            asg = open_assignment_for_agent(agent_id)
            if asg:
                _ai.request_integration(
                    owner_user_id=str(asg.get("owner_user_id") or ""),
                    origin_session_id=str(asg.get("origin_session_id") or ""),
                    assignment_id=str(asg.get("assignment_id") or ""),
                )
        except Exception:
            logger.warning(
                "leverance-dommen bad om integration for %s, men anmodningen "
                "kunne ikke oprettes — dommen er stadig baaret ud", agent_id, exc_info=True)
    elif action == "investigate":
        try:
            from core.services.central_core import central as _central
            _central().observe({
                "cluster": "agent", "nerve": "delivery_unverifiable",
                "agent_id": str(agent_id or ""),
                "verdict": str(result.get("delivery_verdict") or ""),
                "reason": str(result.get("delivery_reason") or "")[:160],
            })
        except Exception:
            logger.debug("kunne ikke sende leverance-signal til Centralen", exc_info=True)
    return "", "", ""


def execute_agent_task(*, agent_id: str, thread_id: str = "",
                       execution_mode: str = "solo-task") -> dict[str, object]:
    """Koer et barns arbejde.

    Fase 5: barnet koerer INLINE i foraeldrens kontekst — ingen traad, ingen
    `copy_context()` — og saa arver det foraeldrens ambiente ContextVars.
    Ejer-godkendelsen ryddes derfor ved graensen: ET MENNESKE sagde ja til DEN
    handling, ikke til alt hvad den maatte finde paa at starte. Se
    `child_authority` for hvad der bevares og hvorfor.
    """
    from core.runtime.db_agent_lease import agent_koersel_marker, agent_lease_scope
    from core.services.child_authority import (
        uden_foraeldrens_godkendelse,
        uden_foraeldrens_vaerktoejsscope,
    )
    # agent-contract-v1 (G): et uafklaret udfald (outcome_unknown) kan have udfoert en skrivning - ingen
    # automatisk genkoersel, hverken planlagt, besked-udloest eller supervisor-genstart, foer det er afgjort.
    from core.runtime.db_agent_outcome_unknown import is_blocked
    if is_blocked(agent_id):
        surface = build_agent_detail_surface(agent_id) or {"agent_id": agent_id}
        surface["blocked"] = {"code": "OUTCOME_UNKNOWN",
                              "detail": "uafklaret udfald - kraever verificering eller menneskelig afgoerelse"}
        logger.info("agent %s koeres ikke: uafklaret udfald", agent_id)
        return surface
    # agent-contract-v1 (G): en persistent agent faar ét assignment + én rute pr. aktivering, FOER leasen.
    from core.services.agent_activation import ensure_activation
    activation = ensure_activation(agent_id, execution_mode=execution_mode)
    if activation["status"] == "refused":
        surface = build_agent_detail_surface(agent_id) or {"agent_id": agent_id}
        surface["activation"] = {k: activation[k] for k in ("status", "code", "detail")}
        return surface
    # agent-contract-v1 (C2): leasen holdes mens barnet koerer; en gammel worker kan ikke skrive.
    # `agent_koersel_marker` saettes UBETINGET — ogsaa naar leasen er en no-op
    # (legacy-agent uden assignment). Operator-kanalen spoerger det maerke for
    # at afgoere om kalderen er en agent; uden det stod skellet paa
    # `current_assignment_id()`, som falder til "" naar leasen mister sin
    # gyldighed — og saa slap agentens bash ud paa Bjørns skrivebord
    # (16/10-2026).
    with agent_lease_scope(agent_id), uden_foraeldrens_godkendelse(), \
            uden_foraeldrens_vaerktoejsscope(), agent_koersel_marker():
        surface = _execute_agent_task_impl(agent_id=agent_id, thread_id=thread_id,
                                           execution_mode=execution_mode)
    # Kontraktbundne Task-agenter leverer gennem agent_result_outbox i den
    # terminale transaktion. Den gamle scout-indbakke er kun en kompatibilitets-
    # vej for legacy_unscoped runs; at kalde begge gav to leveringssandheder og
    # kunne skabe dubletter. Modelvendte legacy-spawnere er nu pensioneret.
    if str(surface.get("owner_user_id") or "legacy_unscoped") == "legacy_unscoped":
        try:
            from core.services.scout_inbox_delivery import record_scout_completion
            record_scout_completion(surface)
        except Exception:
            logger.warning("kunne ikke levere legacy-scout-resultat til indbakken (%s)",
                           agent_id, exc_info=True)
    return surface


def _execute_agent_task_impl(*, agent_id: str, thread_id: str = "",
                             execution_mode: str = "solo-task") -> dict[str, object]:
    agent = get_agent_registry_entry(agent_id)
    if agent is None:
        raise RuntimeError(f"unknown agent: {agent_id}")
    # EN TERMINAL STATUS ER ENDELIG (fase 6). `cancel_agent` satte foer blot en
    # etiket: intet sted i udfoerelsen laeste status igen, saa en afbrudt agent
    # i koe blev alligevel sat i gang. `completed` staar bevidst IKKE her —
    # vedvarende agenter vaekkes fra terminale tilstande, og den sti er ikke
    # maalt.
    _slut = str(agent.get("status") or "")
    if _slut in {"cancelled", "expired"}:
        raise RuntimeError(f"agent already terminal: {_slut}")
    # maxTurns check: skip execution if agent has exhausted its turn budget
    max_turns = int(agent.get("max_turns") or 0)
    turns_completed = int(agent.get("turns_completed") or 0)
    if max_turns > 0 and turns_completed >= max_turns:
        update_agent_registry_entry(
            agent_id,
            status="completed",
            completed_at=_now_iso(),
        )
        surface = build_agent_detail_surface(agent_id) or {"agent_id": agent_id}
        surface["status"] = "completed"
        surface["note"] = f"max_turns exhausted: {turns_completed}/{max_turns}"
        # ── SubagentStop-hook ────────────────────────────────────────────
        # OBSERVATIONEL: agenten ER faerdig naar vi naar hertil, saa der er
        # intet at blokere. Doemmer en hook alligevel, siger `fire` det hoejt i
        # loggen — bedre end at forfatteren tror at hans «block» stoppede noget.
        try:
            from core.services import lifecycle_hooks as _lh_sa
            if "SubagentStop" in _lh_sa.WIRED_EVENTS and _lh_sa.hooks_for("SubagentStop"):
                _lh_sa.fire("SubagentStop", {
                    "agent_id": str(agent_id or ""), "status": "completed",
                    "turns": turns_completed})
        except Exception:
            pass
        return surface
    resolved_thread_id = thread_id or _agent_thread_id(agent_id)
    # `tail=True`: de NYESTE 40. Uden det fik en lang traad de 40 AELDSTE, og
    # barnet svarede paa forgangen kontekst uden at nogen kunne se det.
    # (Loftet bider ikke i dag — travleste aegte agent har 12 beskeder.)
    messages = list_agent_messages(agent_id=agent_id, thread_id=resolved_thread_id,
                                   limit=40, tail=True)
    # F4b: er agenten parkeret ved en afgjort approval, genoptages loekken fra sin checkpoint.
    from core.services.agent_parking import take_resume
    _resume = take_resume(agent_id)
    prompt = _build_agent_prompt(
        agent=agent,
        messages=messages,
        execution_mode=execution_mode,
        extra_instruction="Respond to Jarvis directly. Keep the answer compact and action-oriented.",
    )
    # agent-contract-v1 (C3): kontrakt-bundne agenter faar de tre versionsmaerkede lag.
    from core.services.agent_prompt_layers import build_layered_prompt
    _layers = build_layered_prompt(
        agent=agent, messages_text=_format_messages(messages), execution_mode=execution_mode,
        extra_instruction="Respond to Jarvis directly. Keep the answer compact and action-oriented.")
    if _layers is not None:
        prompt = _layers["text"]
    from core.runtime.db_agent_contract import queued_contract_run
    run_id = queued_contract_run(agent_id) or f"agent-run-{uuid4().hex}"
    update_agent_registry_entry(agent_id, status="starting", last_error="")
    create_agent_run(
        run_id=run_id,
        agent_id=agent_id,
        status="starting",
        execution_mode=execution_mode,
        provider=str(agent.get("provider") or ""),
        model=str(agent.get("model") or ""),
        input_summary=str(agent.get("goal") or ""),
        input_payload_json=json.dumps({"prompt": prompt}),
        started_at=_now_iso(),
    )
    if _layers is not None:  # gemmes FOER det foerste modelkald (§7)
        from core.services.agent_prompt_layers import snapshot_prompt
        snapshot_prompt(run_id=run_id, agent=agent, layers=_layers,
                        tools_payload=_snapshot_tools(agent))
    # Per-agent transcript: log prompt before model call
    try:
        from core.services.agent_transcript import write_prompt, write_lifecycle
        write_prompt(agent_id, prompt, run_id=run_id)
        write_lifecycle(agent_id, "started", note=f"run_id={run_id}")
    except Exception:
        pass
    result: dict[str, object] = {}  # A4: readable on the failure seam too
    _t0 = time.monotonic()
    _result_noted = False  # agent_result skal fyre PRÆCIS én gang pr. dispatch
    try:
        update_agent_registry_entry(agent_id, status="active")
        # To tabeller, to sandheder (18/11-2026). `create_agent_run` skrev
        # 'starting', men den ENESTE efterfoelgende statusaendring gik til
        # `agent_registry` — saa en koersel der arbejdede stod som 'starting' i
        # `agent_runs` indtil den blev terminal. Maalt 18/11: to raekker stod
        # 64 minutter efter oprettelsen med `updated_at` lig oprettelsestiden,
        # mens agenterne koerte. `close_stale_runs` fanger kun en DOED proces
        # (terminalt assignment eller >6 timer), saa den daekker ikke dette hul.
        update_agent_run(run_id, status="active")
        _needs_tools = _role_needs_tools(str(agent.get("role") or ""))
        # Kontraktagenter bruger altid en isoleret worker. Kun agenter uden
        # assignment bruger de gamle reversible worker-/toolflags.
        from core.services.agent_worker_runner import run_agent_in_worker, worker_mode_enabled
        from core.services.agent_cli_backend import is_cli_provider, run_task_cli
        if _layers is not None and is_cli_provider(str(agent.get("provider") or "")):
            # Claude Code/Codex er komplette agent-backends, ikke chatmodeller.
            # De koerer én afgraenset session i Taskens worktree/read-only rod;
            # den almindelige worker-/tool-loop ville ellers bede en agent-CLI
            # om at udstede Jarvis-tool_calls, som den ikke kan levere.
            result = run_task_cli(agent=agent, prompt=prompt, run_id=run_id)
        elif _layers is not None:
            # agent-contract-v1 (C6): loekken koerer i en sandboxet workerproces; serveren er broker.
            # Kan sandboxen ikke etableres, fejler turen (ingen stille tilbagegang til in-process).
            result = run_agent_in_worker(
                agent=agent, prompt=prompt, requires_tools=_needs_tools, run_id=run_id,
                tools_payload=_snapshot_tools(agent), resume=_resume)
        elif agent_tools_enabled():
            try:
                result = _run_agent_tool_loop(
                    agent=agent, prompt=prompt, requires_tools=_needs_tools,
                    run_id=run_id, resume=_resume,
                )
            except Exception:
                from core.services.agent_bridge import run_is_halted
                if _resume is not None or run_is_halted(run_id):
                    raise    # en genoptagelse (tabt approval) eller en halt (uafgjort bro-kald) maa aldrig falde til en tekst-tur
                from core.services.agent_model_router import call_agent_model
                result = call_agent_model(
                    agent=agent, facade=_facade(), message=prompt,
                    provider=str(agent.get("provider") or ""),
                    model=str(agent.get("model") or ""),
                    requires_tools=_needs_tools,
                    lane="agent", run_id=run_id,
                )
        else:
            if _resume is not None:
                raise RuntimeError("en parkeret agent kan ikke genoptages uden vaerktoejer")
            from core.services.agent_model_router import call_agent_model
            result = call_agent_model(
                agent=agent, facade=_facade(), message=prompt,
                provider=str(agent.get("provider") or ""),
                model=str(agent.get("model") or ""),
                requires_tools=_needs_tools,
                lane="agent", run_id=run_id,
            )
        run_id = _live_run(run_id)      # G: et failover har muligvis afloest runnet - alt herunder foelger det
        if result.get("status") == "parked" and result.get("parked"):
            # F4b: loekken er stoppet foer et godkendelseskraevende kald - ikke et udfald.
            from core.services.agent_parking import park_run
            return park_run(agent=agent, run_id=run_id, result=result, thread_id=resolved_thread_id)
        text = str(result.get("text") or "").strip()
        output_tokens = int(result.get("output_tokens") or 0)
        input_tokens = int(result.get("input_tokens") or 0)

        # ── EN UDBYDER-FEJL ER IKKE ET SVAR (Bjørn 7/9-2026) ────────────────
        # `explore` gav «lægeerklæringsskabelon», «Hi! How can I assist you
        # today?» og — målt her — dette, ordret, som agentens fund:
        #
        #   «Sorry, to prevent abuse of free resources, accounts that have not
        #    been recharged can only try 10 times … console.aihubmix.com/topup»
        #
        # Det er en kvote-besked leveret som modellens indhold med HTTP 200.
        # Uden det her bliver den gemt som `result`, run'et markeres
        # `completed`, og Jarvis får den tilbage som «fund». Det ligner en
        # agent der hallucinerer; det er en udbyder der svarer i stedet for
        # modellen.
        #
        # `looks_like_provider_error` fandtes ALLEREDE og fanger strengen — den
        # var bare aldrig koblet på agent-vejen. Nul agent-værktøjskald er
        # logget siden 5/9, hvilket passer: disse svar kalder aldrig noget.
        _udbyder_fejl = ""
        try:
            from core.services.provider_error_guard import describe, looks_like_provider_error
            if text and looks_like_provider_error(text):
                _udbyder_fejl = describe(text)
        except Exception:
            pass
        if _udbyder_fejl:
            create_agent_message(
                message_id=f"agent-msg-{uuid4().hex}",
                thread_id=resolved_thread_id,
                run_id=run_id,
                agent_id=agent_id,
                direction="agent->jarvis",
                # IKKE `result`: kalderen leder efter et resultat, og det her
                # er ikke ét. Kinden er selve pointen.
                kind="provider-error",
                role="assistant",
                content=_udbyder_fejl,
            )
            update_agent_run(run_id, status="failed", finished_at=_now_iso(),
                             failure_reason=_udbyder_fejl, provider_status="failed",
                             output_summary=_udbyder_fejl[:400],
                             input_tokens=input_tokens, output_tokens=output_tokens)
            update_agent_registry_entry(agent_id, status="failed",
                                        last_error=_udbyder_fejl)
            # Fase 5: gjort SYNLIG. Nerven nedenfor er specifik for
            # udbyder-fejl og bor i en flygtig ring-buffer; denne er den
            # generelle «barnet endte uden at levere» OG en durabel incident.
            from core.services.child_failure_signal import note_child_ended
            note_child_ended(agent_id, status="failed", error=_udbyder_fejl)
            try:
                from core.services.central_core import central as _c_pe
                _c_pe().observe({
                    "cluster": "agent", "nerve": "provider_error_as_agent_result",
                    "agent_id": str(agent_id or ""),
                    "provider": str(result.get("provider") or agent.get("provider") or ""),
                    "model": str(result.get("model") or agent.get("model") or ""),
                })
            except Exception:
                pass
            surface = build_agent_detail_surface(agent_id) or {}
            surface["status"] = "failed"
            surface["error"] = _udbyder_fejl
            return surface

        _uden_resultat = str(result.get("status") or "completed")
        if _uden_resultat in {"blocked", "failed", "needs_context"}:
            # Nerven FOER raisen. `11f8d77cd` (5/10-2026, Actor: codex) indfoerte
            # raisen her, og den ligger foer `note_agent_blocked` nedenfor — saa
            # den typede blocked-nerve fra `6b8e6e646` (13/7) blev uopnaaelig
            # for praecis den status den blev bygget til. Raisen er rigtig: en
            # agent der ikke leverede noget brugbart skal fejle hoejt. Men
            # HVORFOR den ikke leverede er hele nervens formaal, og «blocked»
            # er ikke det samme som «failed» for den der ser paa Centralen.
            if _uden_resultat in ("blocked", "needs_context"):
                try:
                    from core.services.agents import note_agent_blocked
                    note_agent_blocked(
                        agent_id, _uden_resultat,
                        reason=str(result.get("text") or result.get("result") or "")[:160],
                        role=str(agent.get("role") or ""),
                    )
                except Exception as exc:  # nerven maa aldrig staa i vejen for raisen nedenfor
                    logger.warning(
                        "agent_runtime_spawn: blocked-nerven fejlede for %s: %s",
                        agent_id, exc)
            # 26/10-2026: en DELVIS leverance maa ikke kastes vaek.
            #
            # Maalt paa `asg-4a79ab1ca3094db2`: agenten laeste 6 vaerktoejskald og
            # svarede KORREKT paa 1 af 3 spoergsmaal. Loekken bar markeringen
            # "UFULDSTÆNDIG (N ubesvarede spoergsmaal) — agentens tekst: ..." hele
            # vejen hertil — og raisen nedenfor gjorde den til en fejl UDEN tekst:
            # `create_agent_message` blev aldrig naaet, saa `agent_messages` var tom,
            # `has_final_text` var False og `final.txt` fandtes ikke. Jarvis kunne se
            # AT noget manglede, men ikke HVAD agenten naaede. Det er praecis den
            # halve leverance vaernet skulle fjerne.
            #
            # Teksten bevares derfor FOER raisen. Udfaldet er stadig ikke-verificeret:
            # en delvis leverance er ikke en fuldfoert opgave.
            if str(text or "").strip():
                try:
                    create_agent_message(
                        message_id=f"agent-msg-{uuid4().hex}",
                        thread_id=resolved_thread_id,
                        run_id=run_id,
                        agent_id=agent_id,
                        direction="agent->jarvis",
                        role="assistant",
                        kind="result",
                        content=text,
                    )
                except Exception:
                    logger.warning(
                        "kunne ikke bevare delvis leverance for %s", agent_id, exc_info=True)
            raise RuntimeError(
                "Agent afsluttede uden et brugbart resultat: "
                + str(result.get("result") or text or result.get("status"))[:350]
            )

        create_agent_message(
            message_id=f"agent-msg-{uuid4().hex}",
            thread_id=resolved_thread_id,
            run_id=run_id,
            agent_id=agent_id,
            direction="agent->jarvis",
            role="assistant",
            kind="result",
            content=text,
        )
        # Per-agent transcript: log result
        try:
            from core.services.agent_transcript import write_result
            write_result(agent_id, text, run_id=run_id,
                         input_tokens=input_tokens, output_tokens=output_tokens,
                         cost_usd=float(result.get("cost_usd") or 0.0))
        except Exception:
            pass
        # EFTERPROEVNING (Fase 6). Raadet foreslog det selv: subagent-runtime'en
        # kan kraeve at en rapport citerer hvad den bygger paa. Mekanismen
        # fandtes — `explore_claim_check` slaar filstier og linjenumre op — men
        # var kun koblet paa `explore`. Ethvert ANDET barn kunne levere
        # opdigtede stier uden at nogen saa det.
        #
        # Den RAPPORTERER, den afviser ikke: uden efterproevelige paastande er
        # dommen «holder», og at afvise paa FRAVAER ville ramme enhver ren
        # prosa-rapport. Det farlige er en paastand der KAN efterproeves og er
        # falsk.
        # BEGGE importer er pakket ind. Jarvis fandt at de stod BARE — de eneste
        # i blokken uden vagt — og saa praecis hvad det betyder: rejser én af
        # dem, springer `update_agent_run(status="completed")` over, og barnets
        # run staar evigt som koerende. Guarden er selv fail-open; dens
        # IMPORTSTED var det ikke. En observatoer maa ikke kunne vaelte det den
        # observerer, og det gaelder ogsaa ét lag ude.
        _nyttelast = dict(result)
        try:
            from core.services.report_claim_guard import tjek_rapport
            # KONTEKSTEN MED: uden den opløste guarden mod CONTAINEREN, ogsaa
            # naar barnet havde laest filerne paa Bjoerns maskine over broen.
            # Begge har `/media/projects/jarvis-v2`, saa den fandt en fil der
            # LIGNEDE den rigtige og gemte `holder: True` som var det en
            # bestaaet kontrol. (Jarvis' fund, 10/9-2026.)
            _nyttelast["claim_check"] = tjek_rapport(
                text, agent_id=agent_id, role=str(agent.get("role") or ""),
                run_id=run_id, context=agent.get("context_json"))
        except Exception:
            logger.warning("kunne ikke efterproeve barnets paastande (%s) — "
                           "runnet lukkes alligevel", agent_id, exc_info=True)

        # Samme forkortelses-fejl som raadet havde: `text[:400]` klippede hvert
        # eneste barne-svar midt i et ord uden at sige det. Reglen bor i
        # `text_clip` og IKKE i raadet — en import DEN vej ville lukke en
        # cirkel, for raadet importerer allerede herfra.
        try:
            from core.services.text_clip import forkort_synligt
            _resume = forkort_synligt(text, limit=400)
        except Exception:
            logger.warning("kunne ikke forkorte barnets svar — bruger raat klip",
                           exc_info=True)
            _resume = str(text or "")[:400]

        # 4/11-2026: en agent der SELV melder at opgaven ikke kunne loeses er
        # ikke en succes. Maalt i `agent_runs` (7 dage, status='completed', n=4):
        # alle fire havde netop det svar, og alle fire stod uden fejlkode.
        # Skarpest: `agent-71b2452a7d0e42e79395f4a38d3109e7` svarede «Jeg kan
        # ikke loese opgaven: …» og blev stemplet completed med tool_calls=1.
        #
        # Status er `declined` og ikke `failed`, fordi agenten LEVEREDE et svar:
        # leverancen (output_summary, payload, artifact) skal blive staaende.
        # En `failed`-status ville kaste arbejdet vaek for at faa signalet.
        _decl_kode, _decl_fase = "", ""
        try:
            from core.runtime.db_agent_contract import decline_error
            _decl_kode, _decl_fase = decline_error(text=text)
        except Exception:
            logger.warning("decline_error fejlede for %s — runnet lukkes som foer",
                           run_id, exc_info=True)
        _run_status = "declined" if _decl_kode else "completed"
        # (6/12-2026) Fase E: dommen styrer nu UDFALDET, ikke bare et felt.
        # `reject` lukker runnet som `declined`; `integrate` anmoder den
        # eksisterende integrationskontrol; `investigate` sender et signal
        # Jarvis kan se. En dom uden virkning var hele indvendingen.
        _dom_status, _dom_kode, _dom_fase = _delivery_verdict_outcome(agent_id, result)
        if _dom_status:
            _run_status = _dom_status
            _decl_kode, _decl_fase = _dom_kode, _dom_fase

        update_agent_run(
            run_id,
            status=_run_status,
            output_summary=_resume,
            output_payload_json=json.dumps(_nyttelast),
            finished_at=_now_iso(),
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_usd=float(result.get("cost_usd") or 0.0),
            provider_status=str(result.get("status") or "completed"),
            error_code=_decl_kode,
            error_phase=_decl_fase,
        )
        # Agents-cluster: dispatch-udfald SYNLIGT i Centralen (robusthedskonvolut +
        # envelope-tidsserier). Self-safe — kaster aldrig ind i dispatch-stien.
        _dispatch_status = str(result.get("status") or "completed")
        try:
            from core.services.agents import note_agent_blocked, note_agent_result
            note_agent_result(
                agent_id, _dispatch_status,
                tokens_in=input_tokens, tokens_out=output_tokens,
                cost_usd=float(result.get("cost_usd") or 0.0),
                duration_ms=int((time.monotonic() - _t0) * 1000),
                tool_calls=int(result.get("tool_calls") or 0),
                role=str(agent.get("role") or ""), run_id=str(run_id or ""),
                provider=str(agent.get("provider") or ""),
                model=str(agent.get("model") or ""),
            )
            _result_noted = True
            if _dispatch_status in ("blocked", "needs_context"):
                note_agent_blocked(
                    agent_id, _dispatch_status,
                    reason=str(result.get("text") or "")[:160],
                    role=str(agent.get("role") or ""),
                )
        except Exception:
            pass
        tokens_used = input_tokens + output_tokens
        # A4b: cost is now logged at the execution chokepoint
        # (execute_with_role_or_fallback / execute_cheap_lane_via_pool) with
        # lane="agent" threaded through — NOT here at the dispatch seam. Logging
        # here as well double-counted every dispatch that fell back to the pool
        # (lane="agent" + lane="cheap" for the same tokens). Seam log removed.
        # Blev agenten afbrudt MENS den koerte? Udfoerelsen skrev foer
        # `completed` ubetinget, saa afbrydelsen forsvandt sporloest: agenten
        # meldte sig faerdig, og intet viste at nogen havde sagt stop.
        # Arbejdet ER sket — `agent_run` ovenfor staar uroert — men den
        # terminale status bevares, og barnet KVITTERER for afbrydelsen.
        _nu = get_agent_registry_entry(agent_id) or {}
        _afbrudt = str(_nu.get("status") or "") in {"cancelled", "expired"}
        if _afbrudt:
            update_agent_registry_entry(agent_id,
                                        tokens_burned_delta=tokens_used,
                                        turns_completed_delta=1)
            try:
                create_agent_message(
                    message_id=f"agent-msg-{uuid4().hex}",
                    thread_id=_agent_thread_id(agent_id),
                    agent_id=agent_id,
                    direction="agent->runtime",
                    role="system",
                    kind="lifecycle",
                    content=("Afbrudt undervejs. Runden naaede at blive faerdig "
                             f"({tokens_used} tokens brugt); status "
                             f"'{_nu.get('status')}' bevares."),
                )
            except Exception:
                logger.warning("kunne ikke kvittere for afbrydelse af %s",
                               agent_id, exc_info=True)
        else:
            update_agent_registry_entry(
                agent_id,
                status="scheduled" if bool(agent.get("persistent")) and str(agent.get("next_wake_at") or "") else "completed",
                tokens_burned_delta=tokens_used,
                turns_completed_delta=1,
                completed_at=_now_iso(),
            )
        # Budget enforcement: expire if over token budget
        _check_budget_and_expire(agent_id, tokens_used=tokens_used)
        # maxTurns enforcement: expire if turn limit reached
        _check_max_turns_and_expire(agent_id)
        # Persist outcome to AGENT_OUTCOMES.md for self-model continuity
        try:
            from core.services.agent_outcomes_log import append_agent_outcome
            append_agent_outcome(
                agent_id=agent_id,
                name=str(agent.get("name") or agent_id),
                goal=str(agent.get("goal") or ""),
                outcome=text,
                execution_mode=execution_mode,
            )
        except Exception:
            pass
        # Relay watcher signals to event bus when notable content found
        if bool(agent.get("persistent")) and text:
            _maybe_relay_watcher_signal(
                agent_id=agent_id,
                name=str(agent.get("name") or agent_id),
                text=text,
            )
        # Per-agent transcript: log completion
        try:
            from core.services.agent_transcript import write_lifecycle
            write_lifecycle(agent_id, "completed", note=f"tokens={input_tokens + output_tokens}")
        except Exception:
            pass
    except Exception as exc:
        from core.services.agent_bridge import run_is_halted
        if run_is_halted(run_id):
            logger.info("run %s staar i outcome_unknown (uafgjort bro-kald) - afsluttes ikke", run_id)
            return build_agent_detail_surface(agent_id) or {"agent_id": agent_id, "status": "outcome_unknown"}
        message = str(exc)
        run_id = _live_run(run_id)      # G: fejlen rammer det forsoeg der koerte til sidst, ikke et afloest
        create_agent_message(
            message_id=f"agent-msg-{uuid4().hex}",
            thread_id=resolved_thread_id,
            run_id=run_id,
            agent_id=agent_id,
            direction="agent->jarvis",
            role="assistant",
            kind="failure",
            content=message,
        )
        # Per-agent transcript: log failure
        try:
            from core.services.agent_transcript import write_failure, write_lifecycle
            write_failure(agent_id, message, run_id=run_id)
            write_lifecycle(agent_id, "failed", note=message[:200])
        except Exception:
            pass
        # 26/10-2026: raekken skal baere samme udfald som outbox'en.
        #
        # Maalt paa `asg-b0e20bf925564962`: `settle_agent_status` skrev
        # `AGENT_INCOMPLETE`/`delivery` til outbox'en, men DENNE handler skrev
        # `agent_runs`-raekken uden de to felter. Samme koersel stod derfor med to
        # sandheder — og den raekke jeg selv slaar op i foerst, sagde ingenting.
        # En delvis leverance er ikke en model-fejl; fasen skal sige det den ved.
        # 18/11-2026: WorkerError baerer `.code`, ikke `.error_code`.
        #
        # Maalt i den levende DB: 5 af 5 runs hvis fejltekst var
        # `CANCELLED: agenten blev annulleret` stod som `AGENT_FAILED`/`model` —
        # og de 5 var 5 af de 8 `AGENT_FAILED` der findes. `getattr(exc,
        # "error_code", "")` er altid tom for en WorkerError
        # (`agent_worker_runner.py:50` gemmer koden i `.code`), saa hver
        # worker-fejl faldt til tabellen og paastod at MODELLEN fejlede.
        # En annullering er ikke en modelfejl; koden skal med.
        _err_code = str(getattr(exc, "error_code", "") or "")
        _err_phase = str(getattr(exc, "error_phase", "") or "")
        try:
            from core.runtime.db_agent_contract import error_fra_exception
            _err_code, _err_phase = error_fra_exception(
                exc, registry_status="failed", full=message)
        except Exception:
            logger.warning("fejlkode-udledning fejlede for %s — bruger raa felter",
                           run_id, exc_info=True)
        # 27/10-2026: `output_summary` blev KUN sat paa SUCCES-stien (linje ~899).
        # Maalt i den levende DB: 6 af 6 fejlede koersler havde en TOM summary, mens
        # 0 af 9 `completed` havde det. `scout_inbox_delivery` laeser praecis det felt
        # (`run.get("output_summary") or surface.get("last_error")`), saa modtageren
        # fik fejlmarkeringen i stedet for leverancen — Bjoerns klage var netop det:
        # «der er ingen steder at se hvad den session leverede». `message` BAERER
        # agentens tekst (den er bygget som "<markering> — agentens tekst:\n<final_text>"),
        # saa naar arbejdet fejler er den eneste kopi af leverancen i den raekke.
        # Uden den forsvinder arbejdet praecis naar det fejler — det er bagvendt.
        try:
            from core.services.text_clip import forkort_synligt
            _fejl_summary = forkort_synligt(message, limit=400)
        except Exception:
            logger.warning("kunne ikke forkorte fejlbeskeden — bruger raat klip",
                           exc_info=True)
            _fejl_summary = str(message or "")[:400]
        update_agent_run(
            run_id,
            status="failed",
            finished_at=_now_iso(),
            failure_reason=message,
            output_summary=_fejl_summary,
            provider_status=str(getattr(exc, "provider_status", "") or "failed"),
            error_code=_err_code,
            error_phase=_err_phase,
        )
        # A4b: no cost log at the dispatch seam — the execution chokepoint owns
        # cost logging now (lane threaded). On a failure that reached a provider,
        # the pool/primary-direct site already logged; a failure before any model
        # call has no usage to log. Removed to kill the agent→pool double-count.
        update_agent_registry_entry(
            agent_id,
            status="failed",
            failure_increment=1,
            last_error=message,
        )
        # Agents-cluster: agent-fejl SYNLIG i Centralen (var blind — note_agent_error
        # var defineret men aldrig kaldt, så ALLE spawn/exec-fejl smuttede forbi). Self-safe.
        try:
            from core.services.agents import note_agent_error
            note_agent_error(agent_id, exc, run_id=str(run_id or ""))
        except Exception:
            pass
        # Agents-cluster: dispatch-udfald (fejl-stien) — agent_result skal fyre PRÆCIS
        # én gang pr. dispatch. _result_noted-vagten forhindrer dobbelt-fyring hvis
        # succes-stien nåede at note men senere efterbehandling kastede. Self-safe.
        if not _result_noted:
            try:
                from core.services.agents import note_agent_result
                note_agent_result(
                    agent_id, "failed",
                    tokens_in=int(result.get("input_tokens") or 0),
                    tokens_out=int(result.get("output_tokens") or 0),
                    cost_usd=float(result.get("cost_usd") or 0.0),
                    duration_ms=int((time.monotonic() - _t0) * 1000),
                    tool_calls=int(result.get("tool_calls") or 0),
                    role=str(agent.get("role") or ""), run_id=str(run_id or ""),
                    provider=str(agent.get("provider") or ""),
                    model=str(agent.get("model") or ""),
                    error=message[:160],
                )
                _result_noted = True
            except Exception:
                pass
        # Retry backoff for persistent agents
        refreshed = get_agent_registry_entry(agent_id)
        if refreshed and bool(refreshed.get("persistent")):
            _schedule_retry_backoff(agent_id, failure_count=int(refreshed.get("failure_count") or 1))
    return build_agent_detail_surface(agent_id) or {}


def send_message_to_agent(
    *,
    agent_id: str,
    content: str,
    role: str = "user",
    kind: str = "jarvis-message",
    execution_mode: str = "solo-task",
    auto_execute: bool = True,
) -> dict[str, object]:
    agent = get_agent_registry_entry(agent_id)
    if agent is None:
        raise RuntimeError(f"unknown agent: {agent_id}")
    resolved_thread_id = _agent_thread_id(agent_id)
    create_agent_message(
        message_id=f"agent-msg-{uuid4().hex}",
        thread_id=resolved_thread_id,
        agent_id=agent_id,
        direction="jarvis->agent",
        role=role,
        kind=kind,
        content=str(content or "").strip(),
    )
    update_agent_registry_entry(agent_id, status="queued", last_error="")
    if not auto_execute:
        return build_agent_detail_surface(agent_id) or agent
    return execute_agent_task(agent_id=agent_id, thread_id=resolved_thread_id, execution_mode=execution_mode)


def send_peer_message(
    *,
    from_agent_id: str,
    to_agent_id: str,
    content: str,
    kind: str = "peer-message",
) -> dict[str, object]:
    source_agent = get_agent_registry_entry(from_agent_id)
    target_agent = get_agent_registry_entry(to_agent_id)
    if source_agent is None or target_agent is None:
        raise RuntimeError("unknown-agent")
    if str(source_agent.get("council_id") or "") != str(target_agent.get("council_id") or ""):
        raise RuntimeError("peer-scope-mismatch")
    council_id = str(source_agent.get("council_id") or "")
    thread_id = _council_thread_id(council_id) if council_id else _agent_thread_id(to_agent_id)
    return create_agent_message(
        message_id=f"agent-msg-{uuid4().hex}",
        thread_id=thread_id,
        council_id=council_id,
        agent_id=from_agent_id,
        peer_agent_id=to_agent_id,
        direction="agent->agent",
        role="assistant",
        kind=kind,
        content=str(content or "").strip(),
    )


def _council_thread_id(council_id: str) -> str:
    return f"council-thread-{council_id}"


def schedule_agent_task(
    *,
    agent_id: str,
    schedule_kind: str = "interval-seconds",
    delay_seconds: int = 900,
    schedule_expr: str = "",
    activate: bool = True,
) -> dict[str, object]:
    agent = get_agent_registry_entry(agent_id)
    if agent is None:
        raise RuntimeError(f"unknown agent: {agent_id}")
    effective_delay = max(30, int(delay_seconds or 0))
    next_fire_at = (datetime.now(UTC) + timedelta(seconds=effective_delay)).isoformat()
    effective_expr = str(schedule_expr or effective_delay)
    create_agent_schedule(
        schedule_id=f"agent-schedule-{agent_id}",
        agent_id=agent_id,
        schedule_kind=schedule_kind,
        schedule_expr=effective_expr,
        next_fire_at=next_fire_at,
        missed_run_policy="fire-once" if schedule_kind == "once" else "shift-forward",
        active=activate,
    )
    update_agent_registry_entry(
        agent_id,
        status="scheduled" if activate else str(agent.get("status") or "planned"),
        next_wake_at=next_fire_at if activate else "",
        schedule_json=json.dumps(
            {
                "schedule_kind": schedule_kind,
                "schedule_expr": effective_expr,
                "active": bool(activate),
            }
        ),
    )
    return build_agent_detail_surface(agent_id) or {}


def cleanup_stale_agents(
    *,
    waiting_timeout_minutes: int = 120,
    failed_timeout_minutes: int = 30,
    active_timeout_minutes: int = 90,
    starting_timeout_minutes: int = 15,
    blocked_timeout_minutes: int = 120,
    max_per_run: int = 20,
) -> dict[str, object]:
    """Auto-cancel agents hanging in non-terminal states for too long.

    Rules:
    - status='waiting'  + updated_at < now - waiting_timeout_minutes  → cancelled
    - status='failed'   + updated_at < now - failed_timeout_minutes   → cancelled
    - status='active'   + updated_at < now - active_timeout_minutes   → cancelled
    - status='starting' + updated_at < now - starting_timeout_minutes → cancelled
    - status='blocked'  + updated_at < now - blocked_timeout_minutes  → cancelled

    The original implementation only handled waiting/failed; an agent that
    crashed silently mid-execution (LLM hang, thread death, etc.) would
    sit in 'active' forever and count toward MAX_CONCURRENT_AGENTS, eating
    a slot until process restart. 2026-04-29: extended to cover the three
    other non-terminal states with conservative timeouts so genuinely
    long-running work isn't killed.

    Defaults:
        active=90min   — long enough for legit multi-step work, short
                         enough to free slots when an agent has truly hung
        starting=15min — a real agent should leave 'starting' fast; if
                         it's stuck here it's almost certainly broken
        blocked=120min — same as waiting; might be holding for human
                         approval or external resource

    Cancelled agents get last_error='auto_cleanup_stale_{state}' +
    status='cancelled'. Fire-and-forget safe.

    Returns dict with cancelled counts + lists of cancelled agent_ids.
    """
    now = datetime.now(UTC)
    waiting_cutoff = now - timedelta(minutes=max(1, int(waiting_timeout_minutes)))
    failed_cutoff = now - timedelta(minutes=max(1, int(failed_timeout_minutes)))
    active_cutoff = now - timedelta(minutes=max(1, int(active_timeout_minutes)))
    starting_cutoff = now - timedelta(minutes=max(1, int(starting_timeout_minutes)))
    blocked_cutoff = now - timedelta(minutes=max(1, int(blocked_timeout_minutes)))
    now_iso = _now_iso()

    cancelled_waiting: list[str] = []
    cancelled_failed: list[str] = []
    cancelled_active: list[str] = []
    cancelled_starting: list[str] = []
    cancelled_blocked: list[str] = []
    errors: list[str] = []

    def _parse_ts(value: object) -> datetime | None:
        raw = str(value or "").strip()
        if not raw:
            return None
        try:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=UTC)
            return parsed.astimezone(UTC)
        except Exception:
            return None

    # Process waiting agents
    try:
        waiting_agents = list_agent_registry_entries(
            status="waiting", limit=int(max_per_run),
        )
    except Exception as exc:
        errors.append(f"list_waiting_failed: {exc}")
        waiting_agents = []

    for agent in waiting_agents:
        agent_id = str(agent.get("agent_id") or "")
        if not agent_id:
            continue
        updated = _parse_ts(agent.get("updated_at"))
        if updated is None or updated > waiting_cutoff:
            continue
        age_minutes = int((now - updated).total_seconds() / 60)
        try:
            # Fase 5: en oprydning er ogsaa et barn der aldrig leverede.
            # Tre explore-boern blev ryddet op efter ~47 timer uden at nogen
            # saa det.
            from core.services.child_failure_signal import note_child_ended
            note_child_ended(agent_id, status="cancelled",
                             role=str(agent.get("role") or ""),
                             error=f"stale efter {age_minutes} min")
            update_agent_registry_entry(
                agent_id,
                status="cancelled",
                last_error=f"auto_cleanup_stale_waiting_after_{age_minutes}min",
                completed_at=now_iso,
            )
            cancelled_waiting.append(agent_id)
            try:
                event_bus.publish("runtime.agent_auto_cancelled", {
                    "agent_id": agent_id,
                    "reason": "stale_waiting",
                    "age_minutes": age_minutes,
                })
            except Exception:
                pass
        except Exception as exc:
            errors.append(f"{agent_id}:{exc}")

    # Process failed agents
    try:
        failed_agents = list_agent_registry_entries(
            status="failed", limit=int(max_per_run),
        )
    except Exception as exc:
        errors.append(f"list_failed_failed: {exc}")
        failed_agents = []

    for agent in failed_agents:
        agent_id = str(agent.get("agent_id") or "")
        if not agent_id:
            continue
        updated = _parse_ts(agent.get("updated_at"))
        if updated is None or updated > failed_cutoff:
            continue
        age_minutes = int((now - updated).total_seconds() / 60)
        try:
            update_agent_registry_entry(
                agent_id,
                status="cancelled",
                last_error=f"auto_cleanup_stale_failed_after_{age_minutes}min",
                completed_at=now_iso,
            )
            cancelled_failed.append(agent_id)
            try:
                event_bus.publish("runtime.agent_auto_cancelled", {
                    "agent_id": agent_id,
                    "reason": "stale_failed",
                    "age_minutes": age_minutes,
                })
            except Exception:
                pass
        except Exception as exc:
            errors.append(f"{agent_id}:{exc}")

    # Process active/starting/blocked agents — silent-crash recovery
    for state, cutoff, sink in (
        ("active", active_cutoff, cancelled_active),
        ("starting", starting_cutoff, cancelled_starting),
        ("blocked", blocked_cutoff, cancelled_blocked),
    ):
        try:
            agents = list_agent_registry_entries(status=state, limit=int(max_per_run))
        except Exception as exc:
            errors.append(f"list_{state}_failed: {exc}")
            continue
        for agent in agents:
            agent_id = str(agent.get("agent_id") or "")
            if not agent_id:
                continue
            updated = _parse_ts(agent.get("updated_at"))
            if updated is None or updated > cutoff:
                continue
            age_minutes = int((now - updated).total_seconds() / 60)
            try:
                update_agent_registry_entry(
                    agent_id,
                    status="cancelled",
                    last_error=f"auto_cleanup_stale_{state}_after_{age_minutes}min",
                    completed_at=now_iso,
                )
                sink.append(agent_id)
                try:
                    event_bus.publish("runtime.agent_auto_cancelled", {
                        "agent_id": agent_id,
                        "reason": f"stale_{state}",
                        "age_minutes": age_minutes,
                    })
                except Exception:
                    pass
            except Exception as exc:
                errors.append(f"{agent_id}:{exc}")

    # Run-raekker (10/11-2026). ``agent_registry`` blev ryddet her, men ``agent_runs``
    # havde ingen reaper: en proces der doer midt i en koersel — fx en genstart under
    # en CLI-session — efterlader raekken paa ``starting`` for evigt. Maalt 10/11-2026:
    # fire raekker, tre af dem fra september, to maaneder efter de blev forladt.
    # Graensen er 6 timer og ikke ``active_timeout_minutes``: ``update_agent_run``
    # skriver kun ved tilstandsskift, saa en levende koersel kan staa urørt laenge.
    try:
        from core.runtime.db_agent_lease import close_stale_runs
        closed_runs = close_stale_runs()
    except Exception as exc:
        errors.append(f"stale_runs_failed: {exc}")
        closed_runs = []

    return {
        "cancelled_waiting_count": len(cancelled_waiting),
        "cancelled_failed_count": len(cancelled_failed),
        "cancelled_active_count": len(cancelled_active),
        "cancelled_starting_count": len(cancelled_starting),
        "cancelled_blocked_count": len(cancelled_blocked),
        "closed_stale_runs_count": len(closed_runs),
        "closed_stale_runs_ids": closed_runs,
        "cancelled_waiting_ids": cancelled_waiting,
        "cancelled_failed_ids": cancelled_failed,
        "cancelled_active_ids": cancelled_active,
        "cancelled_starting_ids": cancelled_starting,
        "cancelled_blocked_ids": cancelled_blocked,
        "errors": errors,
        "thresholds": {
            "waiting_timeout_minutes": int(waiting_timeout_minutes),
            "failed_timeout_minutes": int(failed_timeout_minutes),
            "active_timeout_minutes": int(active_timeout_minutes),
            "starting_timeout_minutes": int(starting_timeout_minutes),
            "blocked_timeout_minutes": int(blocked_timeout_minutes),
        },
        "ran_at": now_iso,
    }


def run_due_agent_schedules(*, limit: int = 10) -> dict[str, object]:
    now = _now_iso()
    due = list_agent_schedules(active_only=True, due_before=now, limit=limit)
    triggered: list[dict[str, object]] = []
    for schedule in due:
        agent_id = str(schedule.get("agent_id") or "")
        if not agent_id:
            continue
        create_agent_message(
            message_id=f"agent-msg-{uuid4().hex}",
            thread_id=_agent_thread_id(agent_id),
            agent_id=agent_id,
            direction="runtime->agent",
            role="system",
            kind="schedule-fire",
            content=f"Scheduled wake fired at {now}",
        )
        triggered.append(
            execute_agent_task(
                agent_id=agent_id,
                thread_id=_agent_thread_id(agent_id),
                execution_mode="scheduled-worker",
            )
        )
        schedule_kind = str(schedule.get("schedule_kind") or "interval-seconds")
        schedule_expr = str(schedule.get("schedule_expr") or "900")
        if schedule_kind == "once":
            update_agent_schedule(str(schedule.get("schedule_id") or ""), last_fire_at=now, next_fire_at="", active=False)
            update_agent_registry_entry(agent_id, next_wake_at="")
        else:
            delay_seconds = max(30, int(schedule_expr or 900))
            next_fire_at = (datetime.now(UTC) + timedelta(seconds=delay_seconds)).isoformat()
            update_agent_schedule(str(schedule.get("schedule_id") or ""), last_fire_at=now, next_fire_at=next_fire_at, active=True)
            update_agent_registry_entry(agent_id, status="scheduled", next_wake_at=next_fire_at)
    return {
        "fired_at": now,
        "triggered_count": len(triggered),
        "agents": triggered,
    }


# ── Phase 4+5: lifecycle, limits, budget, retry, promotion, recovery ──


def _check_spawn_limits() -> None:
    all_agents = list_agent_registry_entries(include_completed=False, limit=200)
    active_count = sum(1 for a in all_agents if a.get("status") in _ACTIVE_STATUSES)
    if active_count >= MAX_CONCURRENT_AGENTS:
        raise ValueError(
            f"spawn limit reached: {active_count}/{MAX_CONCURRENT_AGENTS} concurrent agents active"
        )


def _check_budget_and_expire(agent_id: str, *, tokens_used: int) -> bool:
    """Expire agent if it has exceeded its token budget. Returns True if expired."""
    agent = get_agent_registry_entry(agent_id)
    if agent is None:
        return False
    budget = int(agent.get("budget_tokens") or 0)
    if budget <= 0:
        return False
    burned = int(agent.get("tokens_burned") or 0)
    if burned >= budget:
        update_agent_registry_entry(
            agent_id,
            status="expired",
            expired_at=_now_iso(),
            last_error=f"budget exhausted: {burned}/{budget} tokens",
        )
        # Fase 5: et opbrugt budget var registreret men usynligt. Bemaerk at
        # tjekket sker EFTER forbruget — maalt braender de groveste 10.749
        # tokens mod et budget paa 4.000 — saa raten er vaerd at kunne se.
        from core.services.child_failure_signal import note_child_ended
        note_child_ended(agent_id, status="expired",
                         role=str(agent.get("role") or ""),
                         provider=str(agent.get("provider") or ""),
                         model=str(agent.get("model") or ""),
                         error=f"budget exhausted: {burned}/{budget} tokens")
        create_agent_message(
            message_id=f"agent-msg-{uuid4().hex}",
            thread_id=_agent_thread_id(agent_id),
            agent_id=agent_id,
            direction="runtime->agent",
            role="system",
            kind="budget-expired",
            content=f"Agent expired: token budget exhausted ({burned}/{budget})",
        )
        logger.info("agent %s expired: budget exhausted %d/%d", agent_id, burned, budget)
        return True
    return False


def _check_max_turns_and_expire(agent_id: str) -> bool:
    """Expire agent if it has reached its max_turns limit. Returns True if expired."""
    agent = get_agent_registry_entry(agent_id)
    if agent is None:
        return False
    max_turns = int(agent.get("max_turns") or 0)
    if max_turns <= 0:
        return False
    completed = int(agent.get("turns_completed") or 0)
    if completed >= max_turns:
        update_agent_registry_entry(
            agent_id,
            status="expired",
            expired_at=_now_iso(),
            last_error=f"max_turns reached: {completed}/{max_turns}",
        )
        create_agent_message(
            message_id=f"agent-msg-{uuid4().hex}",
            thread_id=_agent_thread_id(agent_id),
            agent_id=agent_id,
            direction="runtime->agent",
            role="system",
            kind="max-turns-reached",
            content=f"Agent expired: max turns reached ({completed}/{max_turns})",
        )
        logger.info("agent %s expired: max_turns %d/%d", agent_id, completed, max_turns)
        return True
    return False


def _schedule_retry_backoff(agent_id: str, failure_count: int) -> int:
    """Schedule a retry with exponential backoff. Returns delay seconds."""
    delay = min(RETRY_BASE_SECONDS * (2 ** min(failure_count - 1, 6)), 3600)
    next_fire = (datetime.now(UTC) + timedelta(seconds=delay)).isoformat()
    update_agent_registry_entry(agent_id, status="scheduled", next_wake_at=next_fire)
    update_agent_schedule(
        f"agent-schedule-{agent_id}",
        last_fire_at=_now_iso(),
        next_fire_at=next_fire,
        active=True,
    )
    logger.info("agent %s retry backoff: %ds (failure #%d)", agent_id, delay, failure_count)
    return delay


def cancel_agent(agent_id: str, *, note: str = "") -> dict:
    agent = get_agent_registry_entry(agent_id)
    if agent is None:
        raise RuntimeError(f"unknown agent: {agent_id}")
    if str(agent.get("status") or "") in {"completed", "cancelled", "expired"}:
        raise RuntimeError(f"agent already terminal: {agent.get('status')}")
    create_agent_message(
        message_id=f"agent-msg-{uuid4().hex}",
        thread_id=_agent_thread_id(agent_id),
        agent_id=agent_id,
        direction="runtime->agent",
        role="system",
        kind="lifecycle",
        content=f"Cancelled by Jarvis. {note}".strip(),
    )
    update_agent_registry_entry(agent_id, status="cancelled", completed_at=_now_iso(), last_error=note or "")
    return build_agent_detail_surface(agent_id) or {}


def suspend_agent(agent_id: str, *, note: str = "") -> dict:
    agent = get_agent_registry_entry(agent_id)
    if agent is None:
        raise RuntimeError(f"unknown agent: {agent_id}")
    create_agent_message(
        message_id=f"agent-msg-{uuid4().hex}",
        thread_id=_agent_thread_id(agent_id),
        agent_id=agent_id,
        direction="runtime->agent",
        role="system",
        kind="lifecycle",
        content=f"Suspended. {note}".strip(),
    )
    update_agent_registry_entry(agent_id, status="suspended", last_error=note or "")
    return build_agent_detail_surface(agent_id) or {}


def resume_agent(agent_id: str) -> dict:
    agent = get_agent_registry_entry(agent_id)
    if agent is None:
        raise RuntimeError(f"unknown agent: {agent_id}")
    if str(agent.get("status") or "") not in {"suspended", "failed", "waiting", "scheduled"}:
        raise RuntimeError(f"agent not resumable from status: {agent.get('status')}")
    create_agent_message(
        message_id=f"agent-msg-{uuid4().hex}",
        thread_id=_agent_thread_id(agent_id),
        agent_id=agent_id,
        direction="runtime->agent",
        role="system",
        kind="lifecycle",
        content="Resumed by Jarvis.",
    )
    update_agent_registry_entry(agent_id, status="queued", last_error="")
    return execute_agent_task(agent_id=agent_id)


def expire_agent(agent_id: str, *, reason: str = "") -> dict:
    agent = get_agent_registry_entry(agent_id)
    if agent is None:
        raise RuntimeError(f"unknown agent: {agent_id}")
    create_agent_message(
        message_id=f"agent-msg-{uuid4().hex}",
        thread_id=_agent_thread_id(agent_id),
        agent_id=agent_id,
        direction="runtime->agent",
        role="system",
        kind="lifecycle",
        content=f"Expired. {reason}".strip(),
    )
    update_agent_registry_entry(
        agent_id,
        status="expired",
        expired_at=_now_iso(),
        last_error=reason or "expired by runtime",
    )
    return build_agent_detail_surface(agent_id) or {}


def promote_agent_result(agent_id: str, *, note: str = "") -> dict:
    """File an autonomy proposal to promote the agent's latest result to Jarvis memory."""
    from core.services.autonomy_proposal_queue import file_proposal

    agent = get_agent_registry_entry(agent_id)
    if agent is None:
        raise RuntimeError(f"unknown agent: {agent_id}")
    # `tail=True`: nedenfor tages `results[-1]` som barnets NYESTE fund, og
    # det bliver filet som memory-proposal. Uden halen ville en lang traad
    # forfremme et forgangent resultat ind i hukommelsen.
    messages = list_agent_messages(agent_id=agent_id, limit=20, tail=True)
    results = [m for m in messages if m.get("kind") in {"result", "swarm-synthesis", "council-synthesis"}]
    if not results:
        raise RuntimeError("no result message found for this agent")
    content = str(results[-1].get("content") or "").strip()
    if not content:
        raise RuntimeError("agent result is empty")
    title = f"Promote agent finding: {agent.get('role', 'agent')} / {str(agent.get('goal') or '')[:60]}"
    proposal = file_proposal(
        kind="memory-rewrite",
        title=title,
        rationale=(
            f"Agent {agent_id} ({agent.get('role')}) completed with finding:\n"
            f"{content[:600]}\n\n{note}".strip()
        ),
        payload={
            "agent_id": agent_id,
            "role": agent.get("role"),
            "goal": agent.get("goal"),
            "content": content,
            "target": "MEMORY.md",
        },
        created_by=agent_id,
    )
    return {"status": "filed", "proposal_id": proposal.get("proposal_id"), "agent_id": agent_id}


_FRISK_MINUTTER = 30


def _frisk(agent: dict, *, minutter: int = _FRISK_MINUTTER) -> bool:
    """Er raekken roert for nylig? Bruges KUN til at afgoere om et tomt
    ejerskabs-maerke stammer fra foer migreringen (stille, gammel) eller fra en
    levende agent hvis proces ikke kunne stemple sig (roert lige nu)."""
    from datetime import datetime, timedelta, timezone
    raa = str(agent.get("updated_at") or "").strip()
    if not raa:
        return False
    try:
        t = datetime.fromisoformat(raa.replace("Z", "+00:00"))
        if t.tzinfo is None:
            t = t.replace(tzinfo=timezone.utc)
    except Exception:
        return False
    return t > datetime.now(timezone.utc) - timedelta(minutes=minutter)


def recover_crashed_agents() -> dict:
    """Called on API startup: reset agents that were mid-execution when the process died."""
    all_agents = list_agent_registry_entries(limit=500)
    kandidater = [a for a in all_agents
                  if str(a.get("status") or "") in {"starting", "active", "blocked"}]

    # BEGGE units koerer samme app (`uvicorn apps.api.jarvis_api.app:app`), saa
    # denne hook eksekveres ogsaa naar den ANDEN proces genstarter. Uden et
    # ejerskabs-maerke doemte den agenter der levede i naboprocessen.
    #
    # `lever()` svarer None naar den ikke kan afgoere det (tomt maerke fra foer
    # migreringen, en anden maskine, ulaesbar form). Da lader vi agenten vaere:
    # en aegte foraeldreloes bliver samlet op af TTL-udloebet, mens en fejet
    # LEVENDE agent mister sit arbejde uden spor. Tvivl falder ud til agentens
    # fordel.
    crashed, sprunget_over = [], 0
    for _a in kandidater:
        from core.runtime.db_agent_lease import agent_has_live_lease
        if agent_has_live_lease(str(_a.get("agent_id") or "")):
            sprunget_over += 1          # leasen ejer recovery indtil den udloeber
            continue
        try:
            from core.services.process_identity import lever
            _liv = lever(str(_a.get("runtime_owner") or ""))
        except Exception:
            _liv = None
        _maerke = str(_a.get("runtime_owner") or "").strip()
        if _liv is None and _maerke:
            sprunget_over += 1          # maerket findes, men kan ikke afgoeres
            continue
        if not _maerke and _frisk(_a):
            # TOMT maerke betyder normalt «raekke fra foer migreringen», og
            # den fejes som hidtil. Men en LEVENDE agent kan ogsaa staa uden
            # maerke hvis dens proces ikke kunne danne et — og saa ville
            # vaernet volde praecis den skade det er bygget mod. En gammel
            # raekke er stille; en levende bliver roert. Friskhed skiller dem.
            sprunget_over += 1
            continue
        if _liv is True:
            sprunget_over += 1          # koerer lige nu i en levende proces
            continue
        crashed.append(_a)
    if sprunget_over:
        logger.info("recover_crashed_agents: %d agent(er) sprunget over "
                    "(lever i en anden proces, eller kan ikke afgoeres)",
                    sprunget_over)
    recovered_ids: list[str] = []
    requeued_ids: list[str] = []
    for agent in crashed:
        aid = str(agent.get("agent_id") or "")
        if not aid:
            continue
        create_agent_message(
            message_id=f"agent-msg-{uuid4().hex}",
            thread_id=_agent_thread_id(aid),
            agent_id=aid,
            direction="runtime->agent",
            role="system",
            kind="recovery",
            content=f"Runtime restarted while agent was in status '{agent.get('status')}'. Recovering.",
        )
        if bool(agent.get("persistent")):
            update_agent_registry_entry(aid, status="queued", last_error="recovered after restart")
            requeued_ids.append(aid)
        else:
            update_agent_registry_entry(
                aid,
                status="failed",
                last_error="process restarted while agent was active",
                completed_at=_now_iso(),
            )
            recovered_ids.append(aid)
    logger.info(
        "recover_crashed_agents: %d failed, %d requeued",
        len(recovered_ids), len(requeued_ids),
    )
    return {
        "recovered": len(recovered_ids) + len(requeued_ids),
        "failed": recovered_ids,
        "requeued": requeued_ids,
    }
