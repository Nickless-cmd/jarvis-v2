"""Modelvendte agent-vaerktoejer over agent-contract-v1 (leverance F2).

Spec: docs/specs/2026-10-07-agentorkestrering-og-subagenter.md (5, 5.1, 7.3).

Tynde adaptere: ingen egen livscyklus, ingen skjult semantisk beslutning. Ejeren
tages fra den AUTENTIFICEREDE kontekst (`current_user_id`), aldrig fra et argument
modellen selv kan skrive; session og parent-run kommer fra runtimens injicerede
`_runtime_*`-felter. Vaerktoejerne annonceres kun naar kapabiliteten er taendt
(`approval_rollout_gate.may_advertise`), og er da fast i Jarvis' vaerktoejsflade.

`send_message_to_agent` og `list_agents` findes i forvejen med aeldre semantik:
her er kontrakt-bevidste udgaver, der falder tilbage til den gamle for agenter der ikke
er bundet til kontrakten (legacy_unscoped) eller naar kapabiliteten er slukket.
"""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

#: De navne der er fast i Jarvis' standardflade naar motoren er aktiv (spec'ens syv + integration, F4d).
CONTRACT_TOOL_NAMES: tuple[str, ...] = (
    "Task", "send_message_to_agent", "followup_agent", "list_agents",
    "wait_agents", "interrupt_agent", "close_agent", "integrate_agent_work",
    "review_agent_work", "decide_agent_approval",
)
#: Dem der KUN findes med kontrakten (de to andre har en aeldre udgave).
#:
#: Reglen er UDLEDT, ikke talt: et navn i den fastgjorte flade skjules hvis det ikke har
#: sin egen definition uden for ``AGENT_CONTRACT_TOOL_DEFINITIONS``.
#: ``decide_agent_approval`` manglede her indtil 16/10-2026. Den er kontrakt-KUN — ingen
#: legacy-udgave — men stod synlig naar motoren var slukket, altsaa i den tilstand flaget
#: selv starter i (§12.4, fail-closed). Det er den ENE kontrakt-vaerktoej hvis formaal er
#: at fjerne et menneske fra godkendelses-loopet; den hoerer ikke i den tilstand.
#: ``test_contract_only_tools_are_the_hidden_set`` udleder reglen og fanger naeste.
_NEW_ONLY: frozenset[str] = frozenset(
    {"Task", "followup_agent", "wait_agents", "interrupt_agent", "close_agent",
     "integrate_agent_work", "review_agent_work",
     "decide_agent_approval"})


def _fn(name: str, description: str, properties: dict[str, Any], required: list[str],
        *, additional_properties: bool | None = None) -> dict[str, Any]:
    """Byg én vaerktoejsdefinition.

    ``additional_properties=False`` saetter ``additionalProperties: false`` paa parameterobjektet,
    saa et ukendt felt AFVISES i stedet for at forsvinde. Det er kun sat hvor et stille tab goer
    skade: en model der skriver ``team_name`` i stedet for ``team`` fik ingen fejl og troede den
    havde bestilt et team. De oevrige vaerktoejer beholder deres skema uaendret.
    """
    params: dict[str, Any] = {"type": "object", "properties": properties, "required": required}
    if additional_properties is not None:
        params["additionalProperties"] = additional_properties
    return {"type": "function", "function": {
        "name": name, "description": description, "parameters": params}}


_ID = {"type": "string", "description": "agent_id returned by Task."}
_KEY = {"type": "string", "description": "Optional idempotency key: the same key with the same "
                                          "arguments returns the same accepted result."}

AGENT_CONTRACT_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    _fn("Task",
        "Delegate one bounded task. Runtime derives owner, parent, mandate, tools, target, "
        "workspace/sandbox, limits, idempotency, delivery contract and return address. The "
        "agent works freely inside that mechanical mandate. Use a writing subagent_type only "
        "for repository work; owner chat sessions use Jarvis' server repository when no "
        "explicit workspace is selected.",
        {"description": {"type": "string",
                         "description": "Short description of the usable deliverable."},
         "prompt": {"type": "string", "description": "Complete task instructions."},
         "subagent_type": {"type": "string",
                           "enum": ["researcher", "critic", "planner", "watcher", "executor"]},
         "model": {"type": "string",
                   "description": "Optional model preference; runtime validates allowed routes. "
                                  "For the owner's installed agent CLIs use claude-cli, codex-cli or agy-cli (Antigravity)."},
         "run_in_background": {"type": "boolean",
                               "description": "True returns after acceptance; false waits up to 120 seconds."},
         "budget_tokens": {"type": "integer",
                           "description": "Requested token budget; runtime atomically grants it from "
                                          "the parent's authoritative pool. 0 or omitted requests the "
                                          "role's MEASURED default "
                                          "(researcher 60k, executor 32k, critic/planner/watcher 16k). "
                                          "A budget that runs out wastes the whole run: the agent is "
                                          "killed mid-work and its tokens are spent for nothing."},
         "team": {"type": "object",
                  "description": "Optional team instead of one agent: 2-6 members sharing the same "
                                 "facts, each with its own role and task. The team id is derived from "
                                 "the request, so a retry reaches the same rows instead of starting N "
                                 "new agents. Members never get write access. A synthesis is created "
                                 "only when every member is terminal.",
                  "properties": {
                      "name": {"type": "string",
                               "description": "Team handle. Required and must not be blank; it is a "
                                              "label, not the key."},
                      "members": {"type": "array", "items": {
                          "type": "object",
                          "properties": {"role": {"type": "string"},
                                         "task": {"type": "string",
                                                  "description": "This member's own question. Must be "
                                                                 "unique within the team."}},
                          "required": ["role", "task"]}}}},
         "side_task_id": {"type": "string",
                          "description": "Optional. The id of an OPEN side task this agent is "
                                         "solving. Runtime binds the two: the task goes 'running' "
                                         "when the assignment is accepted and returns to the open "
                                         "pool when the agent finishes. The agent does NOT close it "
                                         "- closing needs evidence and stays with Jarvis."}},
        ["description", "prompt"],
        additional_properties=False),
    _fn("followup_agent",
        "Give an existing agent a NEW task (new assignment and run, same agent_id). Not allowed "
        "while it still has an active task or after close_agent.",
        {"agent_id": _ID, "goal": {"type": "string"},
         "expected_result": {"type": "string"}, "budget_tokens": {"type": "integer"},
         "idempotency_key": _KEY},
        ["agent_id", "goal"]),
    _fn("wait_agents",
        "Wait for agent assignments. With timeout_seconds (max 120) it blocks briefly. If still "
        "unmet and wake_if_run_ends is true, a wait contract is registered so a new run is "
        "started in this session when the condition is met. Use only when your NEXT step "
        "depends on the result; results otherwise arrive in your inbox on their own.",
        {"assignment_ids": {"type": "array", "items": {"type": "string"}},
         "condition": {"type": "string", "enum": ["first_terminal", "all_terminal"]},
         "timeout_seconds": {"type": "number"}, "wake_if_run_ends": {"type": "boolean"},
         "include_output": {"type": "boolean",
                            "description": "Include each finished agent's full output (paged, 20000 chars)."},
         "output_offset": {"type": "integer", "description": "Character offset for paged output."}},
        ["assignment_ids"]),
    _fn("interrupt_agent",
        "Request a stop of an agent's current task. Returns stop_requested; it is cancelled "
        "only once confirmed.",
        {"agent_id": _ID, "note": {"type": "string"}}, ["agent_id"]),
    _fn("close_agent",
        "Gracefully close an agent identity: no new tasks; accepted work finishes.",
        {"agent_id": _ID}, ["agent_id"]),
    _fn("integrate_agent_work",
        "Ask for a code agent's finished work to be integrated. This ONLY creates an approval request bound to the "
        "exact diff; you can NOT approve it - a human decides in Desk. On approval the work is merged onto a NEW "
        "branch (integrate/<assignment>); no one's working tree is touched and the main branch is never moved.",
        {"assignment_id": {"type": "string", "description": "The assignment_id of the finished code agent."},
         "target_ref": {"type": "string", "description": "Optional. The branch ref the work must be integrated "
                        "into. Must contain the delivery's authorized baseline in its history; default is "
                        "refs/heads/main."},
         "mandate_id": {"type": "string", "description": "Optional. An owner mandate covering agent_integration:<repo>. "
                        "With it, a positive independent review of this exact diff, and test_argv, the standing policy "
                        "may approve NORMAL integration; otherwise the human decides."},
         "test_argv": {"type": "array", "items": {"type": "string"},
                       "description": "Test command the RUNTIME runs in the worktree; must exit 0 for policy approval."}},
        ["assignment_id"]),
    _fn("review_agent_work",
        "Start an independent, read-only reviewer for a FINISHED builder assignment. The reviewer gets your "
        "requirements, the builder's actual changes (diff, changed files) and artifacts - the builder's own "
        "conclusion is included only as a claim to verify. Do not treat the builder's word as the review.",
        {"builder_assignment_id": {"type": "string", "description": "The finished builder's assignment_id."},
         "requirements": {"type": "string", "description": "What the work must satisfy, verifiably."},
         "budget_tokens": {"type": "integer", "description": "Token budget; 0 = role default."},
         "idempotency_key": _KEY,
         "model": {"type": "string", "description": "Optional route for the reviewer, e.g. 'codex-cli' or "
                   "'agy-cli'. Empty = the platform owner's review route (claude-cli/sonnet)."},
         "reviewer_assignment_id": {"type": "string", "description": "Optional. With verdict: record a FINISHED "
                                    "independent reviewer's verdict, bound to the builder's current diff hash."},
         "verdict": {"type": "string", "enum": ["approved", "changes_requested", "rejected", "blocked",
                                                "insufficient_evidence"]}},
        ["builder_assignment_id", "requirements"]),
    _fn("decide_agent_approval",
        "Decide a tool-approval for an agent YOU started - no human in the loop. This is your own "
        "delegation, not your own action: you may approve an agent's OWN tool call, but NEVER an "
        "integration (a change to the house's code) and never an agent someone else started. Those "
        "still go to the human. The human's gate for YOUR OWN actions is unchanged.",
        {"approval_id": {"type": "string", "description": "The approval_id from your inbox."},
         "decision": {"type": "string", "enum": ["approve", "deny"]},
         "digest": {"type": "string",
                    "description": "The args_digest from the approval card - it binds the decision to "
                    "exactly this call; if the arguments changed, a new approval is required."},
         "note": {"type": "string", "description": "Optional reason, recorded in the audit trail."}},
        ["approval_id", "decision", "digest"]),
]


def contract_tool_names_advertised() -> tuple[str, ...]:
    """De navne der skal fastnaeles i Jarvis' flade - tom naar kapabiliteten er slukket."""
    try:
        from core.services.agent_contract_service import capability_enabled
        return CONTRACT_TOOL_NAMES if capability_enabled() else ()
    except Exception:
        logger.warning("kunne ikke afgoere agent-kapabilitet - ingen faste agent-vaerktoejer",
                       exc_info=True)
        return ()


def hidden_contract_tools() -> frozenset[str]:
    """De rene kontrakt-vaerktoejer der SKAL skjules lige nu: alle naar motoren er slukket
    (fail-closed - kan kapabiliteten ikke laeses, er de skjult). Bruges af tool_scoping."""
    return frozenset() if contract_tool_names_advertised() else _NEW_ONLY


# --- adaptere ----------------------------------------------------------------------

def _ejer_fra_session(session: str) -> str:
    """Sessionens registrerede ejer — naar ContextVar'en er tom.

    27/10-2026: `current_user_id()` saettes i API'ets middleware, ikke i
    runtime-turen. En agent-vaekning koerer i runtime-processen og har derfor
    ingen brugerkontekst: maalt paa vaeknings-turen var `session_id` kendt
    (`chat-8225d047...`) mens `user_id` var `UKENDT` i `tool.invoked`. `_guard`
    kraever BEGGE ikke-tomme, saa hvert agent-vaerktoej — ogsaa `Task` — svarede
    `INVALID_SCOPE: ejer og session mangler`, og en vaekning kunne ikke
    fortsaette det arbejde den blev vakt for.

    Sessionens ejer er den autentificerede sandhed: praecis samme praecedens som
    `agent_task_facade._session_scope` (26/10-2026) og `_scoped_parent` her i
    filen. Et model-suppleret argument kan ikke udpege en ejer — `session` kommer
    fra `_runtime_session_id`, som runtime stamper.
    """
    if not session:
        return ""
    try:
        from core.runtime.db import connect
        from core.services.chat_sessions import _sikr_flag_kolonner

        with connect() as conn:
            # `owner_user_id` oprettes af `_sikr_flag_kolonner` — IKKE af
            # `_ensure_chat_session_workspace_columns`, som kun kender de to
            # workspace-kolonner. Uden det rigtige ensure-kald fejler SELECT'en
            # paa en frisk DB, og saa faldt vi TAVST tilbage til tom ejer.
            _sikr_flag_kolonner(conn)
            row = conn.execute(
                "SELECT owner_user_id FROM chat_sessions WHERE session_id=?",
                (session,),
            ).fetchone()
    except Exception:  # DB utilgaengelig maa ikke goere vaerktoejet ubrugeligt
        return ""
    ejer = str(row["owner_user_id"] or "").strip() if row else ""
    if ejer:
        # Assignments gemmes med den EKSTERNE identitet (Discord-id'et) — det
        # `current_user_id()` giver i en interaktiv tur — mens chat_sessions
        # bærer det kanoniske bruger-id. Uden denne mapping slog opslaget i
        # `dispatch_review` tomt op fra en vækning: «ukendt builder-assignment»
        # (målt 24/12-2026). Tvetydige aliaser giver det kanoniske id.
        try:
            from core.services.routine_migration import canonical_identity_aliases

            eksterne = [a for a in canonical_identity_aliases(ejer) if a != ejer]
            if len(eksterne) == 1:
                return eksterne[0]
        except Exception:  # kan identiteten ikke laeses, er det kanoniske id det sikre svar
            pass
        return ejer
    # System-silo uden ejer-stempel (11/12-2026).
    #
    # Maalt i drift: 392 af 392 `auto-*`-sessioner havde tom `owner_user_id`,
    # fordi `get_or_create_named_session` indsaetter UDEN ejer. Guarden fik
    # derfor tom ejer i hver eneste vaekning, og alle fire agent-vaerktoejer
    # (Task, review_agent_work, integrate_agent_work, wait_agents) svarede
    # `INVALID_SCOPE: ejer og session mangler`. Guarden havde ret — vaerdien
    # den slog op fandtes ikke.
    #
    # En system-silo er pr. definition ikke et sted et menneske sidder
    # (`is_system_session`), saa der findes ingen anden ejer at hente: den
    # kanoniske ejer er den eneste sande. Samme praecedens som
    # `start_autonomous_run` bruger naar den binder konteksten.
    #
    # For en ALMINDELIG session gaelder fald-tilbage-reglen ikke. Der er en
    # tom ejer et aegte svar («ingen ejer»), ikke en manglende vaerdi — og et
    # ukendt id maa aldrig arve ejerens autoritet.
    return _system_silo_ejer(session)


def _system_silo_ejer(session: str) -> str:
    """Kanonisk ejer for en system-silo — '' for alle andre sessioner.

    Skoenhedsregel: kun siloer uden et menneske (`is_system_session`) maa
    arve ejeren. En vilkaarlig session med tomt stempel skal blive tom.
    """
    try:
        from core.services.autonomous_sessions import is_system_session
    except Exception:  # importfejl maa ikke vaelte vaerktoejet — tom ejer er sikker
        return ""
    if not is_system_session(session):
        return ""
    try:
        from core.identity.owner_resolver import owner_user_id
    except Exception:  # samme regel: en manglende resolver er tom, ikke en gaet
        return ""
    try:
        return str(owner_user_id() or "").strip()
    except Exception:  # uloeselig ejer er tom — et ukendt id maa aldrig arve autoritet
        return ""


def _principal(args: dict[str, Any]) -> tuple[str, str, str]:
    """(ejer, session, parent-run). Ejeren er den autentificerede kontekst - IKKE et argument."""
    try:
        from core.identity.workspace_context import current_user_id
        owner = str(current_user_id() or "").strip()
    except Exception:
        owner = ""
    # In a child worker there is no HTTP user context. The lease scope proves
    # which assignment is executing; model-supplied _runtime_* fields alone do
    # not. The worker stamps these values from the DB before executing a tool.
    scoped = _scoped_parent(args)
    if scoped:
        owner = scoped[1]
        return (owner, scoped[2], scoped[3])
    session = str(args.get("_runtime_session_id") or "").strip()
    if not owner:
        owner = _ejer_fra_session(session)
    return (owner, session, str(args.get("_runtime_turn_id") or "").strip())


def _scoped_parent(args: dict[str, Any]) -> tuple[str, str, str, str] | None:
    """Return (agent, owner, session, run) for the current fenced child run."""
    from core.runtime.db_agent_lease import current_assignment_id
    assignment_id = current_assignment_id()
    agent_id = str(args.get("_runtime_agent_id") or "").strip()
    if not assignment_id or not agent_id:
        return None
    from core.runtime.db_agent_contract import _conn
    row = _conn().execute(
        "SELECT agent_id, owner_user_id, origin_session_id FROM agent_assignments "
        "WHERE assignment_id=? AND agent_id=?", (assignment_id, agent_id)).fetchone()
    if row is None:
        return None
    run = _conn().execute(
        "SELECT run_id FROM agent_runs WHERE assignment_id=? "
        "ORDER BY attempt_no DESC, created_at DESC LIMIT 1", (assignment_id,)).fetchone()
    if run is None:
        return None
    return (str(row["agent_id"]), str(row["owner_user_id"]),
            str(row["origin_session_id"]), str(run["run_id"]))


def _svc():
    from core.services import agent_contract_service
    return agent_contract_service


def _exec_dispatch_agent(args: dict[str, Any]) -> dict[str, Any]:
    owner, session, run = _principal(args)
    scoped = _scoped_parent(args)
    # 26/10-2026: `writes` og `tool_policy` er ikke laengere felter i skemaet.
    # En repo-sti ER en kodeagent — det er den ene beslutning, ikke to.
    workspace = str(args.get("workspace") or "")
    writes = bool(workspace)
    # Skemaet tilbyder ikke tool_policy laengere, men legacy-adapteren kan sende
    # den — og en repo-sti vinder altid, fordi det ER en kodeagent.
    tool_policy = "worktree-write" if writes else str(args.get("tool_policy") or "")
    # Legacy-adapteren (spawn_agent_task) sender ikke expected_result. Uden et
    # resultatkrav rapporterer agenten sin proces i stedet for sit fund — maalt
    # 26/10-2026: "Mange kandidater. Laes kerne." Falder vi tilbage til goal,
    # har agenten altid et krav om at LEVERE, ikke om at proeve.
    expected_result = str(args.get("expected_result") or "") or str(args.get("goal") or "")
    return _svc().dispatch_agent(
        owner_user_id=owner, origin_session_id=session, parent_run_id=run,
        parent_agent_id=scoped[0] if scoped else "jarvis",
        goal=str(args.get("goal") or ""), description=str(args.get("description") or ""),
        role=str(args.get("role") or "researcher") or "researcher",
        expected_result=expected_result,
        tool_policy=tool_policy,
        target=str(args.get("target") or "runtime-container"),
        budget_tokens=max(0, int(args.get("budget_tokens") or 0)),
        max_turns=max(0, int(args.get("max_turns") or 0)),
        model=str(args.get("model") or ""), idempotency_key=str(args.get("idempotency_key") or ""),
        writes=writes, workspace=workspace,
        model_required=bool(args.get("model_required")),
        context_mode=str(args.get("context_mode") or "fresh"),
        context_excerpt=str(args.get("context_excerpt") or ""),
        accept_fork_switch=bool(args.get("accept_fork_switch")),
        reasoning_effort=str(args.get("reasoning_effort") or ""))


def _autoriser_owner_rootbudget(owner: str, run: str) -> None:
    """Den autentificerede owner-principal er runtime-autoriteten for sit eget run.

    Skriv kun ubegrænset ved UKENDT; en endelig/opbrugt tildeling overskrives aldrig.
    Baade Task og review reserverer gennem facadens budgetgate og skal derfor
    autorisere den samme root-run.
    """
    run = str(run or "").strip()
    if not run:
        return
    from core.services.agent_budget import BudgetState, authorize_run_budget, budget_snapshot
    if budget_snapshot("jarvis", run).state is BudgetState.UNKNOWN:
        try:
            authorize_run_budget(run, unlimited=True, authorized_by=f"owner:{owner}")
        except PermissionError:
            # En samtidig runtime-autorisation vandt racet. Dens endelige
            # værdi er autoriteten; adapteren må ikke overskrive den.
            pass


def _exec_task(args: dict[str, Any]) -> dict[str, Any]:
    """Five model fields in; all authority-bearing fields come from runtime state."""
    owner, session, run = _principal(args)
    scoped = _scoped_parent(args)
    if scoped is None:
        _autoriser_owner_rootbudget(owner, run)
    from core.services.agent_task_facade import execute, execute_team

    fields = dict(
        owner_user_id=owner, origin_session_id=session, parent_run_id=run,
        parent_agent_id=scoped[0] if scoped else "jarvis",
        description=str(args.get("description") or ""), prompt=str(args.get("prompt") or ""),
        subagent_type=str(args.get("subagent_type") or ""), model=str(args.get("model") or ""),
        run_in_background=bool(args.get("run_in_background", True)),
        budget_tokens=max(0, int(args.get("budget_tokens") or 0)),
        side_task_id=str(args.get("side_task_id") or ""),
    )
    team = args.get("team")
    if isinstance(team, dict) and team:
        # Et team er en anden bestilling end én agent. Spaerringen paa skriveret ligger i
        # derive_team(), ikke i skemaet — et skema kan ikke haandhaeve noget.
        # Koblingen til en side-opgave gaelder ÉN opgave; et team er flere, og
        # en syntese kan ikke vaere «den» loesning paa en enkelt post.
        fields.pop("side_task_id", None)
        return execute_team(**fields, team=team)
    return execute(**fields)


def _exec_followup_agent(args: dict[str, Any]) -> dict[str, Any]:
    owner, session, run = _principal(args)
    return _svc().followup_agent(
        owner_user_id=owner, origin_session_id=session, parent_run_id=run,
        agent_id=str(args.get("agent_id") or "").strip(), goal=str(args.get("goal") or ""),
        expected_result=str(args.get("expected_result") or ""),
        budget_tokens=max(0, int(args.get("budget_tokens") or 0)),
        idempotency_key=str(args.get("idempotency_key") or ""))


def _exec_wait_agents(args: dict[str, Any]) -> dict[str, Any]:
    owner, session, run = _principal(args)
    ids = args.get("assignment_ids")
    return _svc().wait_agents(
        owner_user_id=owner, origin_session_id=session, parent_run_id=run,
        assignment_ids=[str(x) for x in ids] if isinstance(ids, list) else [],
        condition=str(args.get("condition") or "all_terminal"),
        timeout_seconds=float(args.get("timeout_seconds") or 0),
        wake_if_run_ends=bool(args.get("wake_if_run_ends")),
        include_output=bool(args.get("include_output")),
        output_offset=max(0, int(args.get("output_offset") or 0)))


def _exec_interrupt_agent(args: dict[str, Any]) -> dict[str, Any]:
    owner, session, _ = _principal(args)
    return _svc().interrupt_agent(owner_user_id=owner, origin_session_id=session,
                                  agent_id=str(args.get("agent_id") or "").strip(),
                                  note=str(args.get("note") or ""))


def _exec_close_agent(args: dict[str, Any]) -> dict[str, Any]:
    owner, session, _ = _principal(args)
    return _svc().close_agent(owner_user_id=owner, origin_session_id=session,
                              agent_id=str(args.get("agent_id") or "").strip())


def _is_contract_bound(agent_id: str, owner: str) -> bool:
    try:
        return bool(owner) and _svc()._owned_agent(agent_id, owner) is not None
    except Exception:
        logger.warning("kunne ikke afgoere om %s er kontrakt-bundet", agent_id, exc_info=True)
        return False


def _exec_send_message_to_agent(args: dict[str, Any]) -> dict[str, Any]:
    """Kontrakt-udgaven for bundne agenter; den gamle (inline) for resten."""
    from core.tools.simple_tools_native import _exec_send_message_to_agent as legacy
    owner, session, run = _principal(args)
    agent_id = str(args.get("agent_id") or "").strip()
    # En AGENT (serverstemplet `_runtime_agent_id` i en fenced child-run) skriver til en PEER.
    scoped = _scoped_parent(args)
    if scoped:
        return _svc().send_agent_to_agent(
            owner_user_id=owner, origin_session_id=session, sender_agent_id=scoped[0],
            agent_id=agent_id, content=str(args.get("content") or ""))
    if not (_svc().capability_enabled() and _is_contract_bound(agent_id, owner)):
        return legacy(args)
    return _svc().send_message(owner_user_id=owner, origin_session_id=session,
                               agent_id=agent_id, content=str(args.get("content") or ""),
                               parent_run_id=run)


def _exec_list_agents(args: dict[str, Any]) -> dict[str, Any]:
    """Naar motoren er taendt: ejerens kontrakt-agenter (+ de gamle under `legacy`)."""
    from core.tools.simple_tools_native import _exec_list_agents as legacy
    owner, session, _ = _principal(args)
    if not (_svc().capability_enabled() and owner):
        return legacy(args)
    out = _svc().list_agents(owner_user_id=owner, status=str(args.get("status_filter") or ""))
    old = legacy(args)
    if isinstance(old, dict) and old.get("status") == "ok":
        out["legacy_agents"] = old.get("agents", [])
    return out


def _exec_integrate_agent_work(args: dict[str, Any]) -> dict[str, Any]:
    owner, session, _ = _principal(args)
    out = _svc().request_integration(owner_user_id=owner, origin_session_id=session,
                                     assignment_id=str(args.get("assignment_id") or "").strip(),
                                     target_ref=str(args.get("target_ref") or "").strip())
    mandate_id = str(args.get("mandate_id") or "").strip()
    approval = out.get("approval") if isinstance(out, dict) else None
    if mandate_id and out.get("status") == "approval_requested" and approval:
        # Standing policy (side-4818f75209): decided by policy, never as the owner. Any unmet
        # condition leaves the approval pending for the human.
        from core.services import agent_integration_policy as pol
        out["policy"] = pol.decide_integration(
            approval_id=approval["approval_id"], mandate_id=mandate_id,
            test_argv=list(args.get("test_argv") or []), session_id=session)
    return out


def _exec_decide_agent_approval(args: dict[str, Any]) -> dict[str, Any]:
    """Jarvis afgoer en af SINE EGNE agenters vaerktoejskald (14/10-2026).

    Graensen haandhaeves i LAGERET, ikke her: kun ``parent_agent_id == "jarvis"`` og
    ``kind == "tool_call"``. En integration - en aendring af husets kode - afvises der og lander
    stadig hos Bjorn. Ingen ``_principal``: denne afgoerelse er ikke bundet til et assignment,
    den er bundet til hvem der STARTEDE agenten.
    """
    return _svc().decide_approval_as_parent(
        approval_id=str(args.get("approval_id") or "").strip(),
        decision=str(args.get("decision") or "").strip(),
        digest=str(args.get("digest") or "").strip(),
        note=str(args.get("note") or ""))


def _exec_review_agent_work(args: dict[str, Any]) -> dict[str, Any]:
    owner, session, run = _principal(args)
    if str(args.get("verdict") or "").strip():
        from core.services import agent_integration_policy as pol
        return pol.record_review(
            owner_user_id=owner, builder_assignment_id=str(args.get("builder_assignment_id") or ""),
            reviewer_assignment_id=str(args.get("reviewer_assignment_id") or ""),
            verdict=str(args.get("verdict") or ""), notes=str(args.get("requirements") or ""))
    from core.services import agent_council
    scoped = _scoped_parent(args)
    if scoped is None:
        # Maalt 14/12-2026: review-vejen reserverer gennem samme budgetgate som
        # Task, men manglede autorisationen og blev afvist med BUDGET_UNKNOWN.
        _autoriser_owner_rootbudget(owner, run)
    return agent_council.dispatch_review(
        owner_user_id=owner, origin_session_id=session, parent_run_id=run,
        # F07 (14/12-2026): parent-run blev sendt videre men ikke den faktiske parent-agent,
        # saa en mandatbundet child der naaede vaerktoejet fik "jarvis" som ophav.
        parent_agent_id=scoped[0] if scoped else "jarvis",
        builder_assignment_id=str(args.get("builder_assignment_id") or ""),
        requirements=str(args.get("requirements") or ""),
        budget_tokens=max(0, int(args.get("budget_tokens") or 0)),
        idempotency_key=str(args.get("idempotency_key") or ""),
        model=str(args.get("model") or ""))
