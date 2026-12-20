"""agent-contract-v1: den ene motor bag dispatch og styring af agenter (leverance F1).

Spec: docs/specs/2026-10-07-agentorkestrering-og-subagenter.md (5, 12.2, 12.3).

Modelvaerktoejer, Desk/API og planlagte aktiveringer kalder DISSE funktioner; ingen
af dem har sin egen livscyklus. Ejer, oprindelsessession og parent-run gives
udefra af adapteren (fra den autentificerede anmodningskontekst) og valideres her
- aldrig fra modeltekst. Ethvert muterende kald returnerer identitet og
accept-status: accept er ikke gennemfoerelse.

Baggrundstraaden koordinerer kun jobbet; kontraktagentens model-/vaerktoejsloekke
koerer i en isoleret workerproces. Mangler sandboxen, afvises nyt arbejde foer accept.
"""
from __future__ import annotations

import contextvars
import hashlib
import json
import logging
import threading
import time
from typing import Any, Callable

from core.runtime import db_agent_contract as c
from core.runtime.db_agent_contract import ASSIGNMENT_TERMINAL, CONTRACT_VERSION, ContractError

logger = logging.getLogger(__name__)

CAPABILITY_FLAG = "agent_contract.enabled"
PROMPT_VERSION = "orchestrator-v3"

# Startprofilen, §12.3.
MAX_ACTIVE_GLOBAL = 12
MAX_ACTIVE_PER_OWNER = 8
MAX_ACTIVE_PER_PARENT = 6
MAX_WAIT_SECONDS = 120.0
_POLL_SECONDS = 0.5

_SUPPORTED_TARGETS = ("runtime-container",)


# --- kapabilitet ---------------------------------------------------------------


def _authorize_base_ref(workspace: str, ref: str, owner_user_id: str) -> None:
    """Repoet skal ligge under en tilladt rod, og en andens agentarbejde maa ikke vaere grundlag."""
    from core.services import agent_worktree_git as g
    from core.services.agent_worktrees import allowed_workspace_roots

    try:
        g.validate_repo(workspace, allowed_workspace_roots())
        if not ref:
            return
        full = g.run_git(["rev-parse", "--symbolic-full-name", g.safe_ref(ref)], cwd=workspace,
                         check=False).stdout.decode().strip() or ref
    except g.GitError as exc:
        raise ContractError("INVALID_SCOPE", f"base_ref afvist: {exc.detail}") from exc
    for prefix in ("refs/agent-work/", "refs/agent-handoff/", "refs/heads/agent/"):
        if full.startswith(prefix):
            row = c._conn().execute("SELECT owner_user_id FROM agent_assignments WHERE assignment_id=?",
                                    (full[len(prefix):],)).fetchone()
            if row is None or row["owner_user_id"] != owner_user_id:
                raise ContractError("POLICY_DENIED", f"base_ref {ref!r} tilhoerer ikke denne ejer")


def _resolve_worktree_base(workspace: str, explicit: str = "", *, owner_user_id: str = "") -> str:
    """Den KONKRETE revision en agents worktree skal dannes fra.

    Returnerer en SHA, ikke en ref. En ref kan flytte sig mellem beslutning og
    oprettelse — og en global noegle kan pege paa en anden sessions aktive gren.
    Målt 8/12-2026: fire agenter fik et trae dannet fra `main` (7afc8f25c) mens
    arbejdet laa paa `retention/g2` (7b502f086); de afviste korrekt, men foerst
    EFTER modellen var startet, saa kvoten var braendt.

    Raekkefoelgen er bevidst: den eksplicitte base (opgavens eget grundlag) vinder
    over sessionens workspace-HEAD. Global agent_worktree_base_ref bruges ikke:
    to sessions maa ikke arve hinandens gren. Kan grundlaget ikke
    resolveres i repoet, kastes `ContractError` — opgaven afvises FOER dispatch
    frem for at give agenten et trae hvor modulerne ikke findes.
    """
    from core.services import agent_worktree_git as g

    _authorize_base_ref(workspace, (explicit or "").strip(), owner_user_id)
    kandidater = [(explicit or "").strip() or "HEAD"]

    fejl: list[str] = []
    for ref in kandidater:
        try:
            return g.resolve_commit(workspace, ref)
        except Exception as exc:  # noqa: BLE001 — vi proever den naeste kandidat
            fejl.append(f"{ref}: {type(exc).__name__}")
    raise ContractError(
        "INVALID_SCOPE",
        f"worktree-grundlaget kunne ikke etableres ({'; '.join(fejl)}) — "
        "opgaven afvises foer agenten starter")

def capability_enabled() -> bool:
    """Fail-CLOSED: enhver laesefejl er `False`. Starter slukket (§12.4)."""
    try:
        from core.runtime.db_core import get_runtime_state_bool
        return bool(get_runtime_state_bool(CAPABILITY_FLAG, False))
    except Exception:
        logger.warning("kunne ikke laese %s - behandles som slukket", CAPABILITY_FLAG,
                       exc_info=True)
        return False


def set_capability(enabled: bool, *, role: str = "") -> bool:
    """Taend/sluk. At TAENDE er en ejerbeslutning; at slukke (kill switch) er altid tilladt."""
    if enabled and role != "owner":
        return capability_enabled()
    from core.runtime.db_core import set_runtime_state_value
    set_runtime_state_value(CAPABILITY_FLAG, bool(enabled))
    return bool(enabled)


def capability_status() -> dict[str, Any]:
    """Faelles sandhed for admission, vaerktoejsudvalg, prompt og Desk."""
    on = capability_enabled()
    return {"enabled": on, "contract_version": CONTRACT_VERSION, "prompt_version": PROMPT_VERSION,
            "reason": "" if on else "agent-kontrakten er slukket (kill switch / ikke udrullet)",
            "targets": list(_SUPPORTED_TARGETS)}


# --- fejl og hjaelpere -----------------------------------------------------------

def _err(code: str, detail: str = "", phase: str = "admission") -> dict[str, Any]:
    return {"status": "error", "code": code, "phase": phase, "error": detail or code,
            "contract_version": CONTRACT_VERSION}


def _guard(owner: str, session: str, *, control: bool = False) -> dict[str, Any] | None:
    """``control=True`` er styring af ALLEREDE accepteret arbejde (stop, luk, besked, vent): kill switchen blokerer
    kun NYE dispatch/aktiveringer (spec 12.4), saa accepterede boern altid kan stoppes og laeses."""
    if not control and not capability_enabled():
        return _err("POLICY_DENIED", "agent-kontrakten er slukket", "admission")
    if not (owner or "").strip() or not (session or "").strip():
        return _err("INVALID_SCOPE", "ejer og session mangler")
    return None


#: Foraeldre-id som External Agent Pool bruger. Det er det ENESTE sted en
#: ekstern principals arbejde maa blive til en agent; en agent kan ikke vaelge det.
EXTERNAL_POOL_PARENT = "external-pool"


def _recursive_external_refusal(owner: str, parent_agent_id: str) -> dict[str, Any] | None:
    """En ekstern principals agent maa ikke selv delegere (ingen rekursion, fase 1).

    Modelvendte adaptere udleder ``parent_agent_id`` fra runtimens egen kontekst
    (``jarvis`` eller den koerende agent), aldrig ``external-pool``. En
    ekstern-ejet dispatch hvis forael ikke er puljen er derfor en agent der
    forsoeger at delegere videre — og afvises her, ved selve kontrakten.
    """
    from core.runtime.db_agent_capacity import is_external_owner
    if is_external_owner(owner) and parent_agent_id != EXTERNAL_POOL_PARENT:
        return _err("RECURSIVE_DELEGATION",
                    "en ekstern principals agent kan ikke delegere videre", "admission")
    return None


def _owned_agent(agent_id: str, owner: str) -> dict[str, Any] | None:
    """Agenten, men KUN hvis den tilhoerer ejeren. En andens agent er `None`."""
    row = c._conn().execute(
        "SELECT * FROM agent_registry WHERE agent_id=? AND owner_user_id=?",
        (agent_id, owner)).fetchone()
    return None if row is None else {k: row[k] for k in row.keys()}


def _run_in_background(fn: Callable[[], Any]) -> None:
    """Start agentens loekke uden at blokere kalderen. Kontekst foelger med."""
    ctx = contextvars.copy_context()

    def _target() -> None:
        try:
            ctx.run(fn)
        except Exception:
            logger.warning("baggrundskoersel af agent fejlede", exc_info=True)

    threading.Thread(target=_target, daemon=True, name="agent-contract-run").start()


def _start_execution(agent_id: str) -> bool:
    """Start only after the durable scheduler wins an active worker slot."""
    from core.runtime.db_agent_capacity import claim_worker_slot, release_unstarted_claim

    from core.runtime.db_agent_wait import run_is_stopped
    from core.services.agent_runtime_spawn import cancel_agent

    assignment = c.open_assignment_for_agent(agent_id)
    if assignment is None:
        return False
    if assignment["status"] == "queued" and run_is_stopped(assignment["parent_run_id"]):
        cancel_agent(agent_id, note="parent run is cancelled")
        return False
    if not claim_worker_slot(assignment_id=assignment["assignment_id"]):
        return False

    def _go() -> None:
        from core.services.agent_runtime_spawn import execute_agent_task
        if run_is_stopped(assignment["parent_run_id"]):
            current = c.open_assignment_for_agent(agent_id)
            if current is not None and current["assignment_id"] == assignment["assignment_id"]:
                cancel_agent(agent_id, note="parent run is cancelled")
            _drain_ready_queue()
            return
        try:
            execute_agent_task(agent_id=agent_id)
        except Exception:
            # Et crash foer foerste lease/run er sikkert at koe igen. Efter start
            # maa kun lease-/outcome_unknown-stien afgoere en mulig effekt.
            if release_unstarted_claim(assignment_id=assignment["assignment_id"]):
                logger.warning("agent %s fejlede foer start og er sat tilbage i koeen", agent_id)
            raise
        else:
            _drain_ready_queue()
    _run_in_background(_go)
    return True


def _registrer_ventekontrakt(*, owner_user_id: str, origin_session_id: str,
                             parent_run_id: str, assignment_id: str) -> None:
    """En dispatch skal VAEKKE foraelderen naar barnet er faerdigt (17/10-2026).

    Maalt: `dispatch_agent` og `followup_agent` registrerede ingen ventekontrakt
    — kun `wait_agents` og councils gjorde. `commit_terminal_outcome` fyrer
    udelukkende kontrakter der ALLEREDE findes, saa et terminalt udfald uden
    kontrakt blev tavst: det laa i `agent_result_outbox` indtil nogen
    tilfaeldigt kaldte `inbox`. Maalt i drift: en researcher kom hjem med nul,
    og resultatet blev ikke set fordi foraelderen var idle og intet vaekkede den.

    Kontrakten er husets EGEN vej — `agent_wait_contracts` -> `stage_wake` ->
    `visible_run_recovery_dispatcher` — saa den virker baade naar foraelderen er
    midt i en tur (dispatcheren har single-flight) og naar den er fri. Et
    manuelt brugerstop spaerrer den via `block_wakes_for_run`.

    Fejler registreringen, maa det ALDRIG vaelte dispatchen: udfaldet lander
    stadig i inbox'en, det er kun vaekningen der udebliver.
    """
    try:
        from core.runtime.db_agent_wait import register_wait
        register_wait(owner_user_id=owner_user_id, origin_session_id=origin_session_id,
                      parent_run_id=parent_run_id, assignment_ids=[assignment_id],
                      condition="all_terminal")
    except Exception:
        logger.warning("ventekontrakt kunne ikke registreres for %s; udfaldet lander "
                       "stadig i inbox", assignment_id, exc_info=True)


def _drain_ready_queue() -> int:
    """Reclaim worker slots after parked/completed jobs and after process restart."""
    from core.runtime.db_agent_capacity import ready_queue

    started = 0
    for _, agent_id in ready_queue():
        started += int(_start_execution(agent_id))
    return started


def resume_after_restart() -> list[dict[str, Any]]:
    """Resume durable contract work once during runtime startup.

    Parked work is claimed through ``resume_decided``; running work is only
    reclaimed after its lease expired. Both paths already use atomic DB claims,
    so the API and runtime processes may safely execute this sweep concurrently.
    """
    from core.runtime.db_agent_lease import reconcile_expired_leases
    from core.services.agent_parking import resume_decided

    resumed = resume_decided(_start_execution)
    recovered = reconcile_expired_leases()
    for item in recovered:
        if item.get("action") == "retry":
            _start_execution(item["agent_id"])
    return recovered + [{"action": "resumed_after_approval", **item} for item in resumed]


def _signal_feed() -> None:
    """Meld nye/aendrede agentreferencer til Desk. Best effort: supervisor-tikket gensender (G)."""
    try:
        from core.runtime.db_agent_feed import signal_changes
        signal_changes()
    except Exception:
        logger.warning("feed-signal kunne ikke udsendes nu", exc_info=True)


def _digest(**parts: Any) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()


def _accept_view(acc: dict[str, Any]) -> dict[str, Any]:
    """Accept-svaret. ``status`` er KONTRAKTENS svar (accepteret), ikke udfaldet.

    F02 (14/12-2026): et replay af et TERMINALT assignment svarede ``accepted`` med
    ``assignment_status='failed'`` og udelod run_id — en historisk accept laes som en
    aktiv koersel. Udfaldet baeres nu af ``execution_status`` (terminal/active),
    ``initial_run_id`` og ``last_run_id``, og ``error_code``/``review_verdict`` er
    med naar de findes. ``status`` og ``replayed`` er uaendrede for kompatibilitet.
    """
    st = acc.get("status", "queued")
    terminal = st in ASSIGNMENT_TERMINAL
    out = {"status": "accepted", "agent_id": acc["agent_id"], "assignment_id": acc["assignment_id"],
           "run_id": acc.get("run_id", ""), "assignment_status": st,
           "execution_status": "terminal" if terminal else "active",
           "replayed": bool(acc.get("replayed")), "contract_version": CONTRACT_VERSION}
    if acc.get("initial_run_id") is not None:
        out["initial_run_id"] = acc.get("initial_run_id") or ""
    if acc.get("last_run_id") is not None:
        out["last_run_id"] = acc.get("last_run_id") or ""
    if acc.get("error_code"):
        out["error_code"] = acc["error_code"]
    if terminal:
        out["review_verdict"] = acc.get("review_verdict")
    return out


def _replay_view(prior: dict[str, Any]) -> dict[str, Any]:
    """Replay af et EKSISTERENDE assignment — laes udfaldet fra raekken, ikke antag det.

    F02: baade foerste og afsluttende run returneres separat, saa en terminal
    assignment ikke kan forveksles med en aktiv execution.
    """
    aid = prior["assignment_id"]
    runs = c._conn().execute(
        "SELECT run_id FROM agent_runs WHERE assignment_id=? ORDER BY attempt_no", (aid,)).fetchall()
    ids = [r["run_id"] for r in runs]
    try:
        outcome = json.loads(prior.get("outcome_json") or "{}")
    except ValueError:
        outcome = {}
    return _accept_view({
        "agent_id": prior["agent_id"], "assignment_id": aid, "status": prior["status"],
        "run_id": ids[0] if ids else "", "initial_run_id": ids[0] if ids else "",
        "last_run_id": str(outcome.get("last_run_id") or (ids[-1] if ids else "")),
        "error_code": str(outcome.get("error_code") or ""),
        "review_verdict": outcome.get("delivery_verdict") or outcome.get("review_verdict"),
        "replayed": True})


def _capacity_error(owner: str, parent: str) -> dict[str, Any] | None:
    # Kun et billigt forhåndstjek før spawn. Den autoritative admission ligger i
    # accept_assignment's BEGIN IMMEDIATE og kan derfor ikke races af en anden dispatch.
    from core.runtime.db_agent_capacity import MAX_QUEUED_GLOBAL, MAX_QUEUED_PER_PARENT, queue_status
    q = queue_status(c._conn(), parent_agent_id=parent)
    if q["queued_global"] >= MAX_QUEUED_GLOBAL:
        return _err("CAPACITY", f"global koeloft {MAX_QUEUED_GLOBAL}")
    if q["queued_parent"] >= MAX_QUEUED_PER_PARENT:
        return _err("CAPACITY", f"koeloft {MAX_QUEUED_PER_PARENT} pr. parent")
    return None


def _worker_unavailable() -> dict[str, Any] | None:
    """Ny kontraktopgave maa ikke accepteres uden en isoleret worker."""
    from core.services.agent_sandbox import sandbox_usable
    try:
        ready, reason = sandbox_usable()
    except Exception as exc:
        logger.warning("agent-sandboxens klarhed kunne ikke kontrolleres", exc_info=True)
        ready, reason = False, type(exc).__name__
    if not ready:
        return _err("WORKER_UNAVAILABLE", str(reason or "agent-sandboxen er utilgaengelig"))
    return None


def _record_refusal(**kw: Any) -> str:
    """Gem afvist dispatch-beslutning i ``agent_route_decisions`` uden at maskere afslaget."""
    try:
        from core.runtime import db_agent_route
        row = db_agent_route.record_refusal(**kw)
        return str(row.get("decision_id") or "")
    except Exception:
        logger.warning("afvisningsbeslutning kunne ikke gemmes i agent_route_decisions", exc_info=True)
        return ""


def _with_decision_id(err: dict[str, Any], decision_id: str) -> dict[str, Any]:
    return {**err, "route_decision_id": decision_id} if decision_id else err


# --- operationer -----------------------------------------------------------------

def dispatch_agent(
    *, owner_user_id: str, origin_session_id: str, goal: str, parent_run_id: str = "",
    parent_agent_id: str = "jarvis", role: str = "researcher", description: str = "",
    tool_policy: str = "", allowed_tools: list[str] | None = None,
    target: str = "runtime-container", budget_tokens: int = 0, max_turns: int = 0,
    expected_result: str = "", model: str = "", idempotency_key: str = "",
    writes: bool = False, workspace: str = "", model_required: bool = False,
    context_mode: str = "fresh", context_excerpt: str = "", accept_fork_switch: bool = False,
    reasoning_effort: str = "",
    wake_parent: bool = True,
    requested_budget_tokens: int | None = None,
    deadline_at: str = "", mandate: dict[str, Any] | None = None,
    budget_decision: dict[str, Any] | None = None,
    base_commit: str = "",
) -> dict[str, Any]:
    """Accepter en afgraenset opgave til en ny agent og returner id'er STRAKS.

    ``model`` er en praeference, ``model_required=True`` et haardt krav (D, spec 7.1). Ruten fastlaegges
    FOER agenten oprettes; findes ingen tilladt rute, svares ``MODEL_UNAVAILABLE`` og intet er oprettet.

    ``context_mode='fork'`` kopierer parentens afsluttede ture (tidspunktssnapshot). Er agentens rute en anden
    model end parentens, beregner runtime den ekstra kontekstomkostning og vaelger: samme model inden for
    laget, eksplicit ``context_excerpt``, eller - kun med ``accept_fork_switch=True`` - en betalt fork. Ellers
    ``FORK_COST_UNACCEPTED`` og intet er oprettet (``agent_fork_policy``). Parentens ``reasoning_effort`` arves
    kun ved samme rute.

    ``writes=True`` + ``workspace`` giver en kodeagent: den faar sit eget git-worktree (reserveret FOER
    den er accepteret) og kan kun skrive dér, gennem en sandbox (C5). Faar worktree'et ikke plads, er
    intet oprettet."""
    if budget_decision:
        # Facaden (agent_task_facade) har allerede klemt `budget_tokens` til den
        # effektive graense; beslutningen er BEGRUNDELSEN for hvad der blev klemt.
        # Den gaar nu med i `contract` -> `bind_new_agent` -> assignmentets
        # `budget_json`, saa den er synlig i observability og lineage.
        logger.info("dispatch: budget-beslutning %s", budget_decision)
    if (bad := _guard(owner_user_id, origin_session_id)):
        return bad
    if (bad := _recursive_external_refusal(owner_user_id, parent_agent_id)):
        return bad
    # Multi-hop delegation admission gate: if a mandate-governed agent attempts
    # to delegate onward (or a mandate carries parent_mandate_id / grant_id),
    # validate depth, fanout, ancestor chain, revocation and narrowing BEFORE
    # spawning any agent or allocating a worktree.
    from core.runtime import db_agent_mandate
    if parent_agent_id not in ("", "jarvis", EXTERNAL_POOL_PARENT):
        parent_mandate = db_agent_mandate.get_for_agent(agent_id=parent_agent_id)
        if parent_mandate is not None:
            if mandate is None:
                return _err(
                    "MANDATE_DENIED",
                    "delegation fra mandat-bundet agent kraever et child-mandat",
                    "admission",
                )
            if str(mandate.get("parent_mandate_id") or "") != parent_mandate["mandate_id"]:
                return _err(
                    "INVALID_CHAIN",
                    "child-mandatets parent_mandate_id matcher ikke parent-agentens mandat",
                    "admission",
                )
            try:
                db_agent_mandate.check_delegation(
                    parent_mandate_id=parent_mandate["mandate_id"],
                    child_mandate=mandate,
                    requested_children=1,
                )
            except db_agent_mandate.MandateDelegationError as exc:
                logger.info("dispatch afvist af parent-mandat (%s): %s", exc.code, exc)
                return _err(exc.code, str(exc), "admission")
    elif mandate is not None:
        explicit_parent = str(mandate.get("parent_mandate_id") or "").strip()
        explicit_grant = str(mandate.get("grant_id") or "").strip()
        if explicit_parent:
            try:
                db_agent_mandate.check_delegation(
                    parent_mandate_id=explicit_parent,
                    child_mandate=mandate,
                    requested_children=1,
                )
            except db_agent_mandate.MandateDelegationError as exc:
                logger.info("dispatch afvist af mandat-kaede (%s): %s", exc.code, exc)
                return _err(exc.code, str(exc), "admission")
        elif explicit_grant:
            from core.services import nexus_delegated_authority as nexus_auth
            try:
                nexus_auth.verify_grant(
                    grant_id=explicit_grant,
                    side_effect=str(mandate.get("granted_side_effect") or ""),
                )
            except nexus_auth.DelegationError as exc:
                logger.info("dispatch afvist af Nexus-grant (%s): %s", exc.code, exc)
                return _err(exc.code, str(exc), "admission")
    goal = (goal or "").strip()
    if not goal:
        return _err("INVALID_SCOPE", "goal mangler")
    if mandate is not None:
        if str(mandate.get("owner_user_id") or "") != owner_user_id \
                or str(mandate.get("origin_session_id") or "") != origin_session_id:
            return _err("INVALID_SCOPE", "mandatets ejer/session matcher ikke den autentificerede principal")
        if str(mandate.get("target") or "") != target:
            return _err("INVALID_SCOPE", "mandatets target matcher ikke dispatch")
        if sorted(mandate.get("allowed_tools") or []) != sorted(allowed_tools or []):
            return _err("INVALID_SCOPE", "mandatets tool-whitelist matcher ikke dispatch")
        if int(mandate.get("budget_tokens") or -1) != int(budget_tokens) \
                or int(mandate.get("max_turns") or -1) != int(max_turns):
            return _err("INVALID_SCOPE", "mandatets budget matcher ikke dispatch")
        if str(mandate.get("deadline_at") or "") != str(deadline_at or ""):
            return _err("INVALID_SCOPE", "mandatets deadline matcher ikke dispatch")
    # Grundlaget bestemmes FOER agenten oprettes: kan det ikke etableres, afvises
    # opgaven mens den er gratis. En agent der foerst opdager det i sit worktree
    # har allerede brugt modelressourcer paa at naa dertil.
    resolved_base = ""
    base_commit = (base_commit or "").strip()
    if base_commit and not writes:
        return _err("INVALID_SCOPE", "base_ref gaelder kun skrivende agenter")
    if writes:
        try:
            resolved_base = _resolve_worktree_base(workspace, base_commit, owner_user_id=owner_user_id)
        except ContractError as exc:
            did = _record_refusal(
                owner_user_id=owner_user_id, code=exc.code, detail=exc.detail,
                stage="worktree_base",
                reasons=[{"stage": "worktree_base", "provider": "", "model": "",
                          "reason": exc.detail}],
                requested_model=model, model_required=model_required, role=role,
                context_mode=context_mode, parent_agent_id=parent_agent_id,
                parent_run_id=parent_run_id,
            )
            return _with_decision_id(_err(exc.code, exc.detail), did)
    wt_tools = tool_policy == "worktree-write" or any(str(t).startswith("wt_") for t in (allowed_tools or []))
    if writes:
        if not (workspace or "").strip():
            return _err("INVALID_SCOPE", "writes kraever et workspace (repo-sti)")
        if (allowed_tools and mandate is None) or (tool_policy and tool_policy != "worktree-write"):
            return _err("INVALID_SCOPE", "en kodeagent har den faste politik worktree-write")
        # 10/11-2026: her stod en HAANDHOLDT tre-liste, mens `tools_for_policy("worktree-write")`
        # giver elleve - saa hver executor med et mandate blev afvist, og Task-doeren var
        # laast for alle. Reglen er nu en delmaengde af policyens FAKTISKE saet: stadig
        # ingen `bash` (containeren) og intet der skriver uden for worktree'et, men listen
        # kan ikke laengere drive fra beslutningen den skal bevoegte.
        if mandate is not None:
            from core.services.agent_runtime_base import tools_for_policy
            # `agent_note` er agent-kun og ikke politik-styret; derfor uden for saettet.
            tilladte = set(tools_for_policy("worktree-write")) | {"agent_note"}
            if int(mandate.get("max_depth") or 0) > 0 and int(mandate.get("max_fanout") or 0) > 0:
                tilladte.add("Task")
            ugyldige = [t for t in (allowed_tools or []) if t not in tilladte]
            if ugyldige:
                return _err("INVALID_SCOPE",
                            "Task-executoren maa kun bruge worktree-vaerktoejer "
                            f"(afvist: {', '.join(ugyldige)})")
        tool_policy = "worktree-write"
    elif wt_tools or (workspace or "").strip():
        return _err("INVALID_SCOPE", "worktree-vaerktoejer og workspace kraever writes=true")
    if target not in _SUPPORTED_TARGETS:
        if not target.startswith("client:"):
            return _err("INVALID_SCOPE", f"target {target!r} understoettes ikke ({_SUPPORTED_TARGETS} eller client:<id>)")
        from core.services import agent_bridge
        refusal = agent_bridge.check_client_target(owner_user_id=owner_user_id, target=target, writes=writes)
        if refusal is not None:
            return _err(refusal["code"], refusal["detail"])
        # Paa et klient-target kan agenten KUN bruge de operator_*-vaerktoejer klienten annoncerer; ingen
        # container-vaerktoejer. Uden eksplicit liste faar den de laesende (skrivende kraever bevidst valg
        # og gaar stadig gennem approval-gaten).
        allowed_tools = agent_bridge.allowed_tools_for_client(owner_user_id, target, allowed_tools)
        if not allowed_tools:
            return _err("INVALID_SCOPE", "klienten annoncerer ingen af de oensede operator-vaerktoejer")
        tool_policy = tool_policy or ("client-operator" if any(t not in agent_bridge.READ_TOOLS for t in allowed_tools)
                                      else "read-only-client")
    from core.services.agent_admission_metadata import budget_view, route_view, replay_route, budget_enforcement
    budget_info = budget_view(budget_tokens, requested_budget_tokens)
    digest = _digest(goal=goal, role=role, description=description, tool_policy=tool_policy,
                     allowed_tools=allowed_tools or [], target=target, budget=budget_tokens,
                     turns=max_turns, expected=expected_result, model=model, model_required=model_required,
                     **({"requested_budget": requested_budget_tokens} if budget_info["adjusted"] else {}),
                     parent=parent_agent_id, parent_run=parent_run_id, writes=writes, workspace=workspace,
                     # kun naar de afviger fra standarden: en gammel noegle skal stadig matche efter opgradering
                     **({"context": [context_mode, context_excerpt, accept_fork_switch, reasoning_effort]}
                        if (context_mode, context_excerpt, accept_fork_switch, reasoning_effort)
                        != ("fresh", "", False, "") else {}))
    prior = c.find_assignment_by_key(owner_user_id=owner_user_id, origin_session_id=origin_session_id,
                                     operation="dispatch", idempotency_key=idempotency_key)
    if prior is not None:
        if prior["request_digest"] != digest:
            return _err("IDEMPOTENCY_CONFLICT", idempotency_key)
        return {**_replay_view(prior), "route": replay_route(prior["assignment_id"])}
    from core.runtime.db_agent_wait import run_is_stopped
    if run_is_stopped(parent_run_id):
        return _err("POLICY_DENIED", "parent run is cancelled")
    if (unavailable := _worker_unavailable()):
        did = _record_refusal(
            owner_user_id=owner_user_id, code=unavailable["code"], detail=unavailable["error"],
            stage="worker_unavailable",
            reasons=[{"stage": "worker_unavailable", "provider": "", "model": "", "reason": unavailable["error"]}],
            requested_model=model, model_required=model_required, role=role,
            context_mode=context_mode, parent_agent_id=parent_agent_id, parent_run_id=parent_run_id,
        )
        return _with_decision_id(unavailable, did)
    if (full := _capacity_error(owner_user_id, parent_agent_id)):
        did = _record_refusal(
            owner_user_id=owner_user_id, code=full["code"], detail=full["error"],
            stage="capacity",
            reasons=[{"stage": "capacity", "provider": "", "model": "", "reason": full["error"]}],
            requested_model=model, model_required=model_required, role=role,
            context_mode=context_mode, parent_agent_id=parent_agent_id, parent_run_id=parent_run_id,
        )
        return _with_decision_id(full, did)
    from core.services.agent_model_policy import ModelUnavailable, decide_route
    try:
        route = decide_route(owner_user_id=owner_user_id, requested_model=model, hard=model_required,
                             role=role, budget_tokens=budget_tokens)
    except ModelUnavailable as exc:
        logger.info("dispatch afvist: ingen tilladt model (%s)", exc.detail)
        did = _record_refusal(
            owner_user_id=owner_user_id, code="MODEL_UNAVAILABLE", detail=exc.detail,
            stage="model_policy", reasons=exc.reasons,
            requested_model=model, model_required=model_required, role=role,
            context_mode=context_mode, parent_agent_id=parent_agent_id, parent_run_id=parent_run_id,
        )
        return _with_decision_id({**_err("MODEL_UNAVAILABLE", exc.detail, "admission"), "reasons": exc.reasons}, did)
    from core.services import agent_fork_policy as fork
    try:
        plan, route = fork.plan_context(
            owner_user_id=owner_user_id, session_id=origin_session_id, parent_run_id=parent_run_id,
            route=route, context_mode=context_mode, context_excerpt=context_excerpt,
            accept_fork_switch=accept_fork_switch, reasoning_effort=reasoning_effort)
    except fork.ForkRefused as exc:
        logger.info("dispatch afvist: fork-skift ikke accepteret (%s)", exc.detail)
        did = _record_refusal(
            owner_user_id=owner_user_id, code=exc.code, detail=exc.detail,
            stage="fork_policy",
            reasons=[{"stage": "fork_policy", "provider": str(route.get("provider") or ""),
                      "model": str(route.get("model") or ""), "reason": exc.code, "detail": exc.detail}],
            requested_model=model, model_required=model_required, role=role,
            context_mode=context_mode, parent_agent_id=parent_agent_id, parent_run_id=parent_run_id,
            route=route, extra={"options": exc.options},
        )
        return _with_decision_id({**_err(exc.code, exc.detail, "admission"), **exc.options}, did)
    except fork.InvalidContext as exc:
        logger.info("dispatch afvist: ugyldigt kontekstvalg (%s)", exc)
        did = _record_refusal(
            owner_user_id=owner_user_id, code=exc.code, detail=str(exc),
            stage="fork_policy",
            reasons=[{"stage": "fork_policy", "provider": str(route.get("provider") or ""),
                      "model": str(route.get("model") or ""), "reason": exc.code, "detail": str(exc)}],
            requested_model=model, model_required=model_required, role=role,
            context_mode=context_mode, parent_agent_id=parent_agent_id, parent_run_id=parent_run_id,
            route=route, extra={"reasoning_effort": reasoning_effort},
        )
        return _with_decision_id(_err(exc.code, str(exc), "admission"), did)
    route = dict(route, budget=budget_info, budget_enforcement=budget_enforcement(route["provider"]),
                 context_mode=plan["context_mode"], context_path=plan["plan_path"],
                 reasoning_effort=plan["reasoning_effort"], effort_source=plan["effort_source"],
                 parent_provider=plan["parent_provider"], parent_model=plan["parent_model"],
                 parent_effort=plan["parent_effort"])
    from core.services.agent_runtime_spawn import spawn_agent_task
    try:
        spawned = spawn_agent_task(
            role=role, goal=goal if not description else f"{description}\n\n{goal}",
            tool_policy=tool_policy, allowed_tools=allowed_tools or None,
            parent_agent_id=parent_agent_id, budget_tokens=budget_tokens, max_turns=max_turns,
            auto_execute=False, provider=route["provider"], model=route["model"], respekter_model=True,
            context={"user_id": owner_user_id, "parent_session_id": origin_session_id,
                     "parent_run_id": parent_run_id},
            contract={"idempotency_key": idempotency_key, "request_digest": digest,
                       "target": target, "expected_result": expected_result,
                       "deadline_at": deadline_at,
                       # Beslutningen foelger med hele vejen til assignmentets
                       # `budget_json` — ellers er den kun en log-linje, og en
                       # nedjustering er usynlig for observability og lineage.
                       "budget_decision": budget_decision},
        )
    except Exception as exc:
        logger.warning("dispatch_agent: spawn fejlede", exc_info=True)
        return _err("INVALID_SCOPE", str(exc)[:200], "admission")
    agent_id = str(spawned.get("agent_id") or "")
    a = c.open_assignment_for_agent(agent_id)
    if a is None:
        from core.runtime.db_agent_capacity import discard_unbound_agent
        discard_unbound_agent(agent_id=agent_id)
        # F09 (14/12-2026): to kaldere kan passere opslaget foer spawn. Taberen
        # fik sin egen agent, men dens accept_assignment replayede vinderens
        # raekke — saa agenten har intet assignment. Er noeglen nu besat, er
        # svaret vinderens replay, ikke en fejl.
        if idempotency_key:
            hit = c.find_assignment_by_key(owner_user_id=owner_user_id,
                                           origin_session_id=origin_session_id,
                                           operation="dispatch", idempotency_key=idempotency_key)
            if hit is not None:
                if hit["request_digest"] != digest:
                    return _err("IDEMPOTENCY_CONFLICT", idempotency_key)
                return {**_replay_view(hit), "route": replay_route(hit["assignment_id"])}
        if run_is_stopped(parent_run_id):
            return _err("POLICY_DENIED", "parent run is cancelled")
        err = (_capacity_error(owner_user_id, parent_agent_id)
               or _err("INVALID_SCOPE", "agenten blev ikke bundet til kontrakten", "admission"))
        stage = "capacity" if err["code"] == "CAPACITY" else "admission"
        did = _record_refusal(
            owner_user_id=owner_user_id, code=err["code"], detail=err["error"],
            stage=stage,
            reasons=[{"stage": stage, "provider": str(route.get("provider") or ""),
                      "model": str(route.get("model") or ""), "reason": err["error"]}],
            requested_model=model, model_required=model_required, role=role,
            context_mode=context_mode, parent_agent_id=parent_agent_id, parent_run_id=parent_run_id,
            route=route,
        )
        return _with_decision_id(err, did)
    try:
        from core.runtime import db_agent_route
        db_agent_route.record_decision(assignment_id=a["assignment_id"], agent_id=agent_id,
                                       owner_user_id=owner_user_id, decision=route, attempt=1)
    except Exception as exc:
        logger.warning("rute-proveniens kunne ikke gemmes - agenten afvises", exc_info=True)
        c.discard_unstarted_assignment(agent_id=agent_id, owner_user_id=owner_user_id)
        return _err("INVALID_SCOPE", f"rute kunne ikke gemmes: {type(exc).__name__}"[:120])
    try:
        from core.runtime import db_agent_fork
        db_agent_fork.record_fork(assignment_id=a["assignment_id"], agent_id=agent_id,
                                  owner_user_id=owner_user_id, origin_session_id=origin_session_id, plan=plan)
    except Exception as exc:
        logger.warning("kontekstvalget kunne ikke gemmes - agenten afvises", exc_info=True)
        c.discard_unstarted_assignment(agent_id=agent_id, owner_user_id=owner_user_id)
        return _err("INVALID_SCOPE", f"kontekstvalg kunne ikke gemmes: {type(exc).__name__}"[:120])
    worktree: dict[str, Any] | None = None
    if writes:
        from core.services.agent_worktrees import provision
        # Grundlaget skrives paa assignmentet FOER worktree'et oprettes: det er
        # den vaerdi materialize verificerer HEAD imod, og det spor en senere
        # maaling kan efterproeve. Fejler skrivningen, afvises opgaven — et
        # worktree uden et dokumenteret grundlag er praecis den tilstand der
        # gav fire afviste agenter 8/12-2026.
        if not c.set_base_commit(assignment_id=a["assignment_id"], base_commit=resolved_base,
                                 base_ref=base_commit or "HEAD", repo=workspace,
                                 branch=f"agent/{a['assignment_id']}"):
            c.discard_unstarted_assignment(agent_id=agent_id, owner_user_id=owner_user_id)
            return _err("INVALID_SCOPE", "worktree-grundlaget kunne ikke fastlaegges")
        try:
            # `resolved_base` er en SHA, ikke en ref: den kan ikke flytte sig
            # mellem beslutningen og oprettelsen, og den er upaavirket af hvilken
            # gren en anden session tilfaeldigt har tjekket ud.
            worktree = provision(owner_user_id=owner_user_id, assignment_id=a["assignment_id"],
                                 repo_path=workspace, base_ref=resolved_base or "HEAD")
        except ContractError as exc:
            c.discard_unstarted_assignment(agent_id=agent_id, owner_user_id=owner_user_id)
            return _err(exc.code, exc.detail)
        except Exception as exc:
            logger.warning("worktree kunne ikke reserveres", exc_info=True)
            c.discard_unstarted_assignment(agent_id=agent_id, owner_user_id=owner_user_id)
            return _err("INVALID_SCOPE", f"worktree: {type(exc).__name__}"[:120])
    if mandate is not None:
        try:
            from core.runtime import db_agent_mandate

            db_agent_mandate.record(assignment_id=a["assignment_id"], mandate=mandate)
        except db_agent_mandate.MandateDelegationError as exc:
            logger.info("mandat-delegation afvist ved persist: %s (%s)", exc.code, exc)
            c.discard_unstarted_assignment(agent_id=agent_id, owner_user_id=owner_user_id)
            return _err(exc.code, str(exc), "admission")
        except Exception as exc:
            logger.warning("mandatet kunne ikke gemmes - agenten afvises", exc_info=True)
            c.discard_unstarted_assignment(agent_id=agent_id, owner_user_id=owner_user_id)
            return _err("INVALID_SCOPE", f"mandat kunne ikke gemmes: {type(exc).__name__}"[:120])
    from core.runtime.db_agent_capacity import mark_ready
    if not mark_ready(assignment_id=a["assignment_id"]):
        return _err("INVALID_TRANSITION", "assignmentet kunne ikke frigives til koeen")
    _start_execution(agent_id)
    _signal_feed()
    if wake_parent:
        _registrer_ventekontrakt(owner_user_id=owner_user_id,
                                 origin_session_id=origin_session_id,
                                 parent_run_id=parent_run_id,
                                 assignment_id=a["assignment_id"])
    run = c._conn().execute("SELECT run_id FROM agent_runs WHERE assignment_id=? "
                            "ORDER BY attempt_no LIMIT 1", (a["assignment_id"],)).fetchone()
    view = _accept_view({"agent_id": agent_id, "assignment_id": a["assignment_id"],
                         "run_id": run["run_id"] if run else "", "status": a["status"]})
    view["route"] = route_view(route)
    view["context"] = fork.plan_view(plan)
    if worktree is not None:
        view["worktree"] = {"worktree_id": worktree["worktree_id"], "branch": worktree["branch"],
                            "base_commit": worktree["base_commit"]}
    return view


def followup_agent(
    *, owner_user_id: str, origin_session_id: str, agent_id: str, goal: str,
    parent_run_id: str = "", budget_tokens: int = 0, expected_result: str = "",
    idempotency_key: str = "", operation: str = "followup", wake_parent: bool = True,
    base_ref: str = "",
) -> dict[str, Any]:
    """Ny opgave til SAMME agent-id: nyt assignment, nyt run. Ikke til en lukket agent."""
    if (bad := _guard(owner_user_id, origin_session_id)):
        return bad
    # Fase 1: ingen opfoelgning paa en ekstern principals agent gennem kontrakten —
    # pool-servicen er den eneste vej, og den bruger ikke followup.
    if (bad := _recursive_external_refusal(owner_user_id, "")):
        return bad
    goal = (goal or "").strip()
    if not goal:
        return _err("INVALID_SCOPE", "goal mangler")
    agent = _owned_agent(agent_id, owner_user_id)
    if agent is None:
        return _err("INVALID_SCOPE", "ukendt agent")
    if agent["lifecycle_status"] in ("closing", "closed"):
        return _err("POLICY_DENIED", f"agenten er {agent['lifecycle_status']}")
    digest = _digest(agent=agent_id, goal=goal, budget=budget_tokens, expected=expected_result,
                     parent_run=parent_run_id, **({"base_ref": base_ref} if base_ref else {}))
    prior = c.find_assignment_by_key(owner_user_id=owner_user_id, origin_session_id=origin_session_id,
                                     operation=operation, idempotency_key=idempotency_key)
    if prior is not None:
        if prior["request_digest"] != digest:
            return _err("IDEMPOTENCY_CONFLICT", idempotency_key)
        return _replay_view(prior)
    from core.runtime.db_agent_wait import run_is_stopped
    if run_is_stopped(parent_run_id):
        return _err("POLICY_DENIED", "parent run is cancelled")
    if (unavailable := _worker_unavailable()):
        return unavailable
    if (full := _capacity_error(owner_user_id, agent["parent_agent_id"] or "jarvis")):
        did = _record_refusal(
            owner_user_id=owner_user_id, agent_id=agent_id, code=full["code"], detail=full["error"],
            stage="capacity",
            reasons=[{"stage": "capacity", "provider": "", "model": "", "reason": full["error"]}],
            role=str(agent.get("role") or ""), parent_agent_id=str(agent.get("parent_agent_id") or "jarvis"),
            parent_run_id=parent_run_id, extra={"operation": operation},
        )
        return _with_decision_id(full, did)
    try:
        acc = c.accept_assignment(
            agent_id=agent_id, owner_user_id=owner_user_id, origin_session_id=origin_session_id,
            goal=goal, parent_agent_id=agent["parent_agent_id"] or "jarvis",
            parent_run_id=parent_run_id, expected_result=expected_result,
            budget={"tokens": budget_tokens}, created_by="jarvis", operation=operation,
            idempotency_key=idempotency_key, request_digest=digest)
    except ContractError as exc:
        logger.info("followup_agent afvist for %s: %s", agent_id, exc)
        err = _err(exc.code, exc.detail)
        if exc.code == "CAPACITY":
            did = _record_refusal(
                owner_user_id=owner_user_id, agent_id=agent_id, code=exc.code, detail=exc.detail,
                stage="capacity",
                reasons=[{"stage": "capacity", "provider": "", "model": "", "reason": exc.detail or exc.code}],
                role=str(agent.get("role") or ""), parent_agent_id=str(agent.get("parent_agent_id") or "jarvis"),
                parent_run_id=parent_run_id, extra={"operation": operation},
            )
            return _with_decision_id(err, did)
        return err
    if str(agent.get("tool_policy") or "") == "worktree-write":
        # Et followup faar et NYT assignment-id, men worktree'et er knyttet til
        # assignment-id'et. Uden dette skridt doer koerslen i model-fasen med
        # «Task-worktree mangler eller er ikke aktivt» — maalt 12/11-2026: to
        # followups dode 5 ms efter start, mens den foerste koersel fuldfoerte.
        # Dispatch-stien provisionerer (se `writes`-blokken ovenfor); followup
        # gjorde ikke, saa ruten fejlede kun paa anden koersel.
        from core.services.agent_worktrees import base_for_agent, provision, repo_path_for_agent

        repo = repo_path_for_agent(owner_user_id=owner_user_id, agent_id=agent_id)
        if not repo:
            c.discard_unstarted_assignment(agent_id=agent_id, owner_user_id=owner_user_id)
            return _err("INVALID_SCOPE", "agenten har intet worktree at arve repo-stien fra")
        try:
            # Genbrug den AFTALTE SHA; kun en eksplicit ``base_ref`` er en ny, godkendt baseline.
            if base_ref:
                base = _resolve_worktree_base(repo, base_ref, owner_user_id=owner_user_id)
            else:
                base = base_for_agent(owner_user_id=owner_user_id, agent_id=agent_id)
            if not base or not c.set_base_commit(assignment_id=acc["assignment_id"], base_commit=base,
                                                 base_ref=base_ref, repo=repo):
                raise ContractError("INVALID_SCOPE", "den aftalte baseline kunne ikke genbruges")
            provision(owner_user_id=owner_user_id, assignment_id=acc["assignment_id"], repo_path=repo,
                      base_ref=base)
        except Exception as exc:
            logger.warning("worktree kunne ikke reserveres til followup", exc_info=True)
            c.discard_unstarted_assignment(agent_id=agent_id, owner_user_id=owner_user_id)
            return _err("INVALID_SCOPE", f"worktree: {type(exc).__name__}"[:120])
    from core.runtime.db_agent_runtime import create_agent_message, update_agent_registry_entry
    from uuid import uuid4
    create_agent_message(message_id=f"agent-msg-{uuid4().hex}", thread_id=f"agent-thread-{agent_id}",
                         agent_id=agent_id, direction="jarvis->agent", role="system",
                         kind="task-brief", content=goal)
    update_agent_registry_entry(agent_id, status="queued", last_error="")
    from core.runtime.db_agent_capacity import mark_ready
    if not mark_ready(assignment_id=acc["assignment_id"]):
        return _err("INVALID_TRANSITION", "assignmentet kunne ikke frigives til koeen")
    _start_execution(agent_id)
    _signal_feed()
    if wake_parent:
        _registrer_ventekontrakt(owner_user_id=owner_user_id,
                                 origin_session_id=origin_session_id,
                                 parent_run_id=parent_run_id,
                                 assignment_id=acc["assignment_id"])
    return _accept_view(acc)


def send_message(
    *, owner_user_id: str, origin_session_id: str, agent_id: str, content: str,
    sender: str = "jarvis", parent_run_id: str = "", idempotency_key: str = "",
) -> dict[str, Any]:
    """Information/styring til barnets aktuelle opgave, eller - er barnet ledigt - en
    beskedudloest ny opgave. Returnerer et besked-id; levering er IKKE bevist (§6)."""
    if (bad := _guard(owner_user_id, origin_session_id, control=True)):
        return bad
    content = (content or "").strip()
    if not content:
        return _err("INVALID_SCOPE", "content mangler")
    agent = _owned_agent(agent_id, owner_user_id)
    if agent is None:
        return _err("INVALID_SCOPE", "ukendt agent")
    if agent["lifecycle_status"] == "closed":
        return _err("POLICY_DENIED", "agenten er lukket")
    open_a = c.open_assignment_for_agent(agent_id)
    if open_a is None:
        out = followup_agent(owner_user_id=owner_user_id, origin_session_id=origin_session_id,
                             agent_id=agent_id, goal=content, parent_run_id=parent_run_id,
                             idempotency_key=idempotency_key, operation="message")
        return {**out, "triggered_assignment": out.get("status") == "accepted"}
    from uuid import uuid4
    from core.runtime.db_agent_runtime import create_agent_message
    mid = f"agent-msg-{uuid4().hex}"
    create_agent_message(message_id=mid, thread_id=f"agent-thread-{agent_id}", agent_id=agent_id,
                         direction="jarvis->agent", role="user", kind="parent-message",
                         content=f"[{sender}]\n{content}")
    return {"status": "accepted", "message_id": mid, "agent_id": agent_id,
            "assignment_id": open_a["assignment_id"], "delivery": "accepted",
            "note": "gemt til agentens naeste tur; levering til en igangvaerende tur er ikke bevist",
            "contract_version": CONTRACT_VERSION}


def peer_agent_ids(agent_id: str, owner: str) -> list[str]:
    """De ANDRE agenter i samme assignment-træ som `agent_id`: samme ejer og enten samme
    `parent_run_id` (søskende - et team er netop søskende fra ét `Task`-kald) eller samme
    `parent_agent_id`. Kun ÅBNE assignments: en færdig agent kan ikke læse noget længere.
    Tom parent-værdi og roden "jarvis" matcher aldrig (to uafhængige rødder er ikke i samme træ)."""
    mine = c._conn().execute(
        "SELECT parent_run_id, parent_agent_id FROM agent_assignments WHERE agent_id=? "
        "AND owner_user_id=? AND status IN ('queued','active','waiting')",
        (agent_id, owner)).fetchall()
    runs = {r["parent_run_id"] for r in mine if r["parent_run_id"]}
    # "jarvis" er roden for ALLE Jarvis-dispatches - at matche på den ville gøre alle agenter til
    # peers. Kun en ægte agent-forælder (en agent der selv har dispatchet) definerer et træ.
    parents = {r["parent_agent_id"] for r in mine if r["parent_agent_id"] not in ("", "jarvis")}
    if not runs and not parents:
        return []
    out: list[str] = []
    for row in c._conn().execute(
            "SELECT DISTINCT agent_id, parent_run_id, parent_agent_id FROM agent_assignments "
            "WHERE owner_user_id=? AND agent_id!=? AND status IN ('queued','active','waiting') "
            "ORDER BY agent_id", (owner, agent_id)).fetchall():
        if ((row["parent_run_id"] and row["parent_run_id"] in runs)
                or (row["parent_agent_id"] in parents)):
            out.append(str(row["agent_id"]))
    return out


def send_agent_to_agent(*, owner_user_id: str, origin_session_id: str, sender_agent_id: str,
                        agent_id: str, content: str) -> dict[str, Any]:
    """En AGENT skriver til en anden agent i SAMME træ (`direction='agent->agent'`).

    Afvises med `INVALID_SCOPE` hvis modtageren er ukendt/uden for træet, og med
    `INVALID_TRANSITION` hvis modtageren ikke har et åbent run (beskeden ville aldrig blive læst).
    Leverance er `accepted`: modtageren læser den ved sin NÆSTE runde, ikke midt i et værktøjskald."""
    if (bad := _guard(owner_user_id, origin_session_id, control=True)):
        return bad
    content = (content or "").strip()
    if not content:
        return _err("INVALID_SCOPE", "content mangler")
    if not sender_agent_id or sender_agent_id == agent_id:
        return _err("INVALID_SCOPE", "en agent kan ikke skrive til sig selv")
    if _owned_agent(agent_id, owner_user_id) is None or _owned_agent(sender_agent_id, owner_user_id) is None:
        return _err("INVALID_SCOPE", "ukendt agent")
    if agent_id not in peer_agent_ids(sender_agent_id, owner_user_id):
        return _err("POLICY_DENIED", "modtageren er uden for dit assignment-træ (andet parent_run_id/team)")
    open_a = c.open_assignment_for_agent(agent_id)
    if open_a is None:
        return _err("INVALID_TRANSITION", "modtageren har intet aabent run - beskeden ville ikke blive laest")
    from uuid import uuid4
    from core.runtime.db_agent_runtime import create_agent_message
    mid = f"agent-msg-{uuid4().hex}"
    create_agent_message(message_id=mid, thread_id=f"agent-thread-{agent_id}", agent_id=agent_id,
                         peer_agent_id=sender_agent_id, direction="agent->agent", role="user",
                         kind="agent-message", content=content)
    return {"status": "accepted", "message_id": mid, "agent_id": agent_id,
            "peer_agent_id": sender_agent_id, "assignment_id": open_a["assignment_id"],
            "delivery": "accepted", "note": "laeses ved modtagerens naeste runde",
            "contract_version": CONTRACT_VERSION}


#: Beskedtyper en kørende agent læser fra sin indbakke midt i et run. `task-brief` er
#: spawn-opgaven (allerede i prompten) og hører ikke herind.
INBOX_KINDS = ("parent-message", "agent-message")


def _inbox_text(row: dict[str, Any]) -> str:
    """`[fra <afsender>] <indhold>` - agenten skal kunne se hvem der skrev."""
    content = str(row.get("content") or "").strip()
    if str(row.get("direction") or "") == "agent->agent":
        sender = str(row.get("peer_agent_id") or "ukendt agent")
    else:
        sender = "jarvis"
        # send_message skriver `[afsender]\n<indhold>`; mærket sættes her, så det ikke står to gange
        if content.startswith("[") and "\n" in content:
            content = content.split("\n", 1)[1].strip()
    return f"[fra {sender}] {content}"


def make_inbox_drain(agent_id: str, *, since: str = "") -> Callable[[], list[str]]:
    """En `drain_inbox` til `run_tool_loop`: ny post til `agent_id` siden sidst, ellers [].

    Cursoren er `since` (default: nu) plus de message_id'er der allerede er leveret.
    Sammenligningen i basen er `>=`, så to beskeder i samme tidsstempel ikke tabes;
    `seen` sørger for at ingen gentages. Kaster ved læsefejl - loekken fanger og logger."""
    from core.runtime.db_agent_runtime import list_agent_messages
    from core.runtime.db_core import _now_iso
    state = {"since": since or _now_iso()}
    seen: set[str] = set()

    def drain() -> list[str]:
        rows = list_agent_messages(agent_id=agent_id, since=state["since"], kinds=INBOX_KINDS)
        out: list[str] = []
        for row in rows:
            mid = str(row.get("message_id") or "")
            if mid in seen:
                continue
            if str(row.get("direction") or "") not in ("jarvis->agent", "agent->agent"):
                continue
            seen.add(mid)
            state["since"] = max(state["since"], str(row.get("created_at") or ""))
            out.append(_inbox_text(row))
        return out

    return drain


def interrupt_agent(*, owner_user_id: str, origin_session_id: str, agent_id: str,
                    note: str = "") -> dict[str, Any]:
    """Anmod om stop af den aktuelle tur. `stop_requested`, aldrig et lovet `cancelled`."""
    if (bad := _guard(owner_user_id, origin_session_id, control=True)):
        return bad
    if _owned_agent(agent_id, owner_user_id) is None:
        return _err("INVALID_SCOPE", "ukendt agent")
    open_a = c.open_assignment_for_agent(agent_id)
    if open_a is None:
        return {"status": "noop", "agent_id": agent_id, "detail": "ingen aktiv opgave",
                "contract_version": CONTRACT_VERSION}
    from core.services.agent_runtime_spawn import cancel_agent
    cancel_agent(agent_id, note=note or "interrupt_agent")
    return {"status": "stop_requested", "agent_id": agent_id,
            "assignment_id": open_a["assignment_id"], "contract_version": CONTRACT_VERSION}


def cancel_active_descendants(run_id: str, *, note: str = "workflow cancelled") -> list[str]:
    """Workflow-cancel: stop every open descendant (queued/active/waiting, any depth).

    The stop marker already bars new children; this settles the ones already admitted.
    ``cancel_agent`` flips the registry status, which every worker route polls (sandbox
    worker, CLI backend, in-process tool loop) and settles the assignment as cancelled.
    Effects already started stay reconciled by the lease/receipt path.
    """
    from core.runtime.db_agent_wait import run_is_stopped
    from core.services.agent_runtime_spawn import cancel_agent

    if not run_id:
        return []
    rows = c._conn().execute(
        "SELECT DISTINCT agent_id, parent_run_id FROM agent_assignments "
        "WHERE status IN ('queued','active','waiting') AND parent_run_id!=''").fetchall()
    stopped: list[str] = []
    for row in rows:
        if not run_is_stopped(row["parent_run_id"]):
            continue
        try:
            cancel_agent(row["agent_id"], note=note)
            stopped.append(row["agent_id"])
        except Exception:
            logger.warning("descendant %s kunne ikke stoppes", row["agent_id"], exc_info=True)
    return stopped


def _acknowledge_terminal(*, agent_id: str, owner_user_id: str) -> list[str]:
    """Kvitter agentens TERMINALE assignments. Returnerer dem der faktisk blev kvitteret."""
    from core.runtime.db_agent_feed import acknowledge as feed_acknowledge

    marks = ",".join("?" * len(ASSIGNMENT_TERMINAL))
    rows = c._conn().execute(
        f"SELECT assignment_id FROM agent_assignments WHERE agent_id=? AND owner_user_id=? "
        f"AND status IN ({marks})",
        (agent_id, owner_user_id, *ASSIGNMENT_TERMINAL)).fetchall()
    kvitteret: list[str] = []
    for row in rows:
        if feed_acknowledge(owner_user_id=owner_user_id, ref_kind="agent",
                            ref_id=row["assignment_id"]):
            kvitteret.append(row["assignment_id"])
    return kvitteret


def close_agent(*, owner_user_id: str, origin_session_id: str, agent_id: str) -> dict[str, Any]:
    """Graceful lukning: `closing` straks (afviser nye opgaver); `closed` naar eget run og
    boern er terminale. Accepterede runs afbrydes ikke.

    En FAERDIG lukning kvitterer ogsaa agentens terminale fejl. Uden det blev en lukket fejl
    haengende i opmaerksomhedslisten for evigt: `attention` regnes som «terminal OG ikke
    kvitteret», mens lukningen kun satte `lifecycle_status` - som projektionen sender med til
    skaermen men aldrig filtrerer paa. Maalt 12/11-2026: fire fejlede agenter stod
    `failed|closed` og blev ved med at staa i Miljoe-feltet indtil de blev kvitteret i haanden.
    """
    if (bad := _guard(owner_user_id, origin_session_id, control=True)):
        return bad
    if _owned_agent(agent_id, owner_user_id) is None:
        return _err("INVALID_SCOPE", "ukendt agent")
    c.set_lifecycle(agent_id=agent_id, owner_user_id=owner_user_id, lifecycle_status="closing")
    lifecycle = settle_closing(agent_id, owner_user_id)
    # Staar agenten stadig `closing`, er dens fejl ikke afgjort endnu - den skal blive i listen.
    acknowledged = (_acknowledge_terminal(agent_id=agent_id, owner_user_id=owner_user_id)
                    if lifecycle == "closed" else [])
    return {"status": "accepted", "agent_id": agent_id, "lifecycle_status": lifecycle,
            "acknowledged": acknowledged, "contract_version": CONTRACT_VERSION}


def settle_closing(agent_id: str, owner_user_id: str) -> str:
    """`closing` -> `closed`, naar agentens eget assignment og alle boerns er terminale."""
    conn = c._conn()
    row = conn.execute("SELECT lifecycle_status FROM agent_registry WHERE agent_id=? "
                       "AND owner_user_id=?", (agent_id, owner_user_id)).fetchone()
    if row is None:
        return ""
    if row["lifecycle_status"] != "closing":
        return str(row["lifecycle_status"])
    busy = conn.execute(
        "SELECT 1 FROM agent_assignments WHERE status IN ('queued','active','waiting') AND "
        "(agent_id=? OR parent_agent_id=?) LIMIT 1", (agent_id, agent_id)).fetchone()
    if busy is None:
        c.set_lifecycle(agent_id=agent_id, owner_user_id=owner_user_id, lifecycle_status="closed")
        return "closed"
    return "closing"


def list_agents(*, owner_user_id: str, origin_session_id: str = "", status: str = "",
                limit: int = 50) -> dict[str, Any]:
    """Ejerens agenter (aldrig en andens): status, rolle, target, ubehandlede resultater."""
    owner = (owner_user_id or "").strip()
    if not owner:
        return _err("INVALID_SCOPE", "ejer mangler")
    q = ("SELECT r.agent_id, r.role, r.status AS agent_status, r.lifecycle_status, "
         "r.parent_agent_id, a.assignment_id, a.status AS assignment_status, a.target, "
         "a.goal, a.updated_at, "
         "(SELECT COUNT(*) FROM agent_result_outbox o WHERE o.assignment_id=a.assignment_id "
         " AND o.delivery_status != 'acknowledged') AS unprocessed "
         "FROM agent_registry r LEFT JOIN agent_assignments a ON a.assignment_id = "
         "(SELECT assignment_id FROM agent_assignments WHERE agent_id=r.agent_id "
         " ORDER BY created_at DESC LIMIT 1) WHERE r.owner_user_id=?")
    args: list[Any] = [owner]
    if origin_session_id:
        q += " AND r.owner_session_id=?"
        args.append(origin_session_id)
    if status:
        q += " AND a.status=?"
        args.append(status)
    q += " ORDER BY a.updated_at DESC LIMIT ?"
    args.append(max(1, min(int(limit), 200)))
    rows = [{k: r[k] for k in r.keys()} for r in c._conn().execute(q, args).fetchall()]
    for r in rows:
        r["goal"] = str(r.get("goal") or "")[:160]
    return {"status": "ok", "agents": rows, "count": len(rows), "contract_version": CONTRACT_VERSION}


def wait_agents(
    *, owner_user_id: str, origin_session_id: str, assignment_ids: list[str],
    condition: str = "all_terminal", timeout_seconds: float = 0.0,
    wake_if_run_ends: bool = False, parent_run_id: str = "",
    include_output: bool = False, output_offset: int = 0,
) -> dict[str, Any]:
    """Vent paa assignments. `timeout_seconds` blokerer kortvarigt (max 120 s); er betingelsen
    stadig ikke opfyldt og `wake_if_run_ends` er sat, registreres en ventekontrakt (B2), saa et
    naeste run vaekkes naar den er opfyldt - uden at parenten skal polle."""
    if (bad := _guard(owner_user_id, origin_session_id, control=True)):
        return bad
    ids = sorted({str(a).strip() for a in (assignment_ids or []) if str(a).strip()})
    if not ids or condition not in ("first_terminal", "all_terminal"):
        return _err("INVALID_SCOPE", "assignment_ids/condition ugyldig")
    deadline = time.monotonic() + max(0.0, min(float(timeout_seconds or 0), MAX_WAIT_SECONDS))

    def snapshot() -> tuple[list[dict[str, Any]], bool]:
        marks = ",".join("?" * len(ids))
        rows = c._conn().execute(
            f"SELECT assignment_id, agent_id, status, outcome_json FROM agent_assignments "
            f"WHERE assignment_id IN ({marks}) AND owner_user_id=? AND origin_session_id=?",
            [*ids, owner_user_id, origin_session_id]).fetchall()
        view = [{"assignment_id": r["assignment_id"], "agent_id": r["agent_id"],
                 "status": r["status"],
                 "terminal": r["status"] in ASSIGNMENT_TERMINAL} for r in rows]
        done = sum(1 for v in view if v["terminal"])
        ok = done >= 1 if condition == "first_terminal" else (len(view) == len(ids) and done == len(ids))
        return view, ok

    view, ok = snapshot()
    if len(view) != len(ids):
        return _err("INVALID_SCOPE", "assignment tilhoerer ikke ejer/session")
    while not ok and time.monotonic() < deadline:
        time.sleep(_POLL_SECONDS)
        view, ok = snapshot()
    if include_output:
        _attach_outputs(view, owner_user_id, int(output_offset or 0))
    out: dict[str, Any] = {"status": "ok", "satisfied": ok, "condition": condition,
                           "assignments": view, "contract_version": CONTRACT_VERSION}
    if not ok and wake_if_run_ends:
        try:
            from core.runtime.db_agent_wait import register_wait
            ct = register_wait(owner_user_id=owner_user_id, origin_session_id=origin_session_id,
                               parent_run_id=parent_run_id, assignment_ids=ids, condition=condition)
            out["wait_contract"] = {"contract_id": ct["contract_id"], "status": ct["status"]}
        except ContractError as exc:
            out["wait_contract_error"] = {"code": exc.code, "detail": exc.detail}
    return out


def _attach_outputs(view: list[dict[str, Any]], owner_user_id: str, offset: int) -> None:
    """Fuldt output (``final.txt``) for terminale assignments, via den ejer-kontrollerede
    artefaktreference. En manglende/korrupt/udloebet artefakt faar en praecis status."""
    from core.runtime import db_agent_artifacts as art

    for v in view:
        if not v["terminal"]:
            continue
        row = c._conn().execute("SELECT outcome_json FROM agent_assignments WHERE assignment_id=?",
                                (v["assignment_id"],)).fetchone()
        try:
            payload = json.loads(row["outcome_json"] or "{}") if row else {}
        except ValueError:
            payload = {}
        ref = str(payload.get("artifact_ref") or "")
        v["summary"] = str(payload.get("summary") or "")
        if not ref:
            v["output"] = {"status": "NO_ARTIFACT", "detail": str(payload.get("artifact_error") or "")}
            continue
        run_id = ref.partition("/")[0]
        v["output"] = art.read_artifact(owner_user_id=owner_user_id, ref=f"{run_id}/final.txt",
                                        offset=offset)
        v["result_ref"] = ref


def _surface_worktree_decisions() -> dict[str, int]:
    """Gør bevarede worktrees UDEN beslutning synlige som en post i indbakken.

    ## Hvorfor den findes (målt 10/11-2026)

    21 af 26 worktree-poster stod i ``retained`` uden beslutning; de ældste fra 5/11.
    ``sweep`` rydder først efter ``ARCHIVE_AFTER`` (30 dage), så «ingen beslutning»
    betød i praksis «behold i en måned og arkivér» — ikke et valg, men fraværet af et.
    Bjørn bad om det modsatte: dispatch skal KRAEVE at opgaven markeres som merged,
    afvist eller gemt, og først derefter ryddes worktree'et.

    Posten er idempotent (``kilde_id`` = assignment) og lukkes af sig selv når
    assignmentet ikke længere venter — også når ``sweep`` har fjernet det. En post
    der bliver stående efter sin grund er væk, er samme fejlklasse som den dækker.
    """
    from core.runtime import db_inbox
    from core.services import agent_worktrees as wtm
    from core.services.inbox_state import registrer_kilde

    out = {"oprettet": 0, "lukket": 0, "fejl": 0}
    try:
        rows = wtm.pending_decisions()
    except Exception:
        logger.warning("kunne ikke laese ventende worktree-beslutninger", exc_info=True)
        return out
    venter = {w["assignment_id"]: w for w in rows}
    for aid, w in venter.items():
        owner = str(w.get("owner_user_id") or "")
        if not owner:
            continue
        mb = int(w.get("size_bytes") or 0) // (1024 * 1024)
        try:
            registrer_kilde(
                bruger_id=owner, kildetype="worktree_decision", kilde_id=aid,
                beskrivelse=(f"Worktree venter på beslutning: {aid} — branch {w.get('branch', '')}, "
                             f"{w.get('age_days', 0):.1f} dage, {mb} MB. "
                             f"Beslut: merged / afvist / gem."),
                importance="normal")
            out["oprettet"] += 1
        except Exception:
            logger.warning("kunne ikke oprette beslutnings-post for %s", aid, exc_info=True)
            out["fejl"] += 1
    # Luk poster hvis worktree ikke længere venter (afgjort, fjernet eller arkiveret).
    ejere = {str(r["owner_user_id"]) for r in c._conn().execute(
        "SELECT DISTINCT owner_user_id FROM agent_worktrees WHERE owner_user_id != ''").fetchall()}
    for owner in ejere:
        try:
            aabne = db_inbox.liste(bruger_id=owner, kun_aabne=True)
        except Exception:
            logger.warning("kunne ikke laese aabne poster for %s", owner, exc_info=True)
            continue
        for post in aabne:
            if str(post.get("kildetype") or "") != "worktree_decision":
                continue
            if str(post.get("kilde_id") or "") in venter:
                continue
            try:
                db_inbox.meld_kilde_faerdig(bruger_id=owner, kilde_id=str(post.get("kilde_id") or ""),
                                            exit_kode=0)
                out["lukket"] += 1
            except Exception:
                logger.warning("kunne ikke lukke beslutnings-post %s", post.get("kilde_id"), exc_info=True)
    return out


def supervise() -> list[dict[str, Any]]:
    """Supervisor-taek: udloeb approvals, genoptag parkerede agenter hvis approval er afgjort, overtag udloebne
    leases og genstart sikre forsoeg. Kan koeres fra begge processer; atomiske DB-claims afgoer hvem der handler."""
    from core.runtime import db_agent_approvals as appr
    from core.runtime.db_agent_lease import reconcile_expired_leases
    from core.services.agent_parking import resume_decided
    from core.runtime.db_agent_deadlines import expire_due_queues

    queue_expired = expire_due_queues()
    appr.expire_due()
    try:
        from core.services.agent_approval_notify import ensure_wakes, eskaler
        ensure_wakes()
        eskaler()
    except Exception:
        logger.warning("ensure_wakes fejlede", exc_info=True)
    resumed = resume_decided(_start_execution)
    try:
        from core.services.agent_integration import reconcile_unterminated, run_pending
        run_pending()
        reconcile_unterminated()
    except Exception:
        logger.warning("godkendte integrationer kunne ikke udfoeres", exc_info=True)
    try:
        from core.services.agent_council import advance as advance_councils
        advance_councils()
    except Exception:
        logger.warning("raad kunne ikke avanceres", exc_info=True)
    try:  # retention (12.1): artefakter, hukommelse og worktrees - højst hver time, idempotent
        from core.services.agent_retention import run_if_due
        run_if_due()
    except Exception:
        logger.warning("retention-runden fejlede", exc_info=True)
    try:  # kravet: et bevaret worktree UDEN beslutning skal vaere synligt, ikke bare ligge
        _surface_worktree_decisions()
    except Exception:
        logger.warning("worktree-beslutningsposter kunne ikke opdateres", exc_info=True)
    done = reconcile_expired_leases()
    try:
        from core.runtime.db_agent_feed import signal_changes
        signal_changes()      # G: crash mellem commit og push taber ikke notifikationen
    except Exception:
        logger.warning("feed-signaler kunne ikke udsendes", exc_info=True)
    for d in done:
        if d.get("action") == "retry":
            _start_execution(d["agent_id"])
    _drain_ready_queue()
    return queue_expired + done + [{"action": "resumed_after_approval", **r} for r in resumed]


# --- approvals (F4) -----------------------------------------------------------------------------------

def approval_view(r: dict[str, Any]) -> dict[str, Any]:
    """Det en klient/en model maa se: sikker visning + digest, ALDRIG de raa argumenter."""
    keys = ("approval_id", "kind", "status", "agent_id", "assignment_id", "run_id", "parent_run_id",
            "origin_session_id", "target", "tool_name", "safe_view", "args_digest", "risk_class",
            "requested_by", "created_at", "expires_at", "decided_at", "decided_by", "decision_note")
    return {k: r.get(k) for k in keys}


def list_approvals(*, owner_user_id: str, status: str = "", origin_session_id: str = "") -> dict[str, Any]:
    from core.runtime import db_agent_approvals as appr

    if not (owner_user_id or "").strip():
        return _err("INVALID_SCOPE", "ejer mangler")
    rows = appr.list_for_owner(owner_user_id=owner_user_id, status=status, origin_session_id=origin_session_id)
    return {"status": "ok", "approvals": [approval_view(r) for r in rows], "count": len(rows),
            "contract_version": CONTRACT_VERSION}


def decide_approval(*, approval_id: str, decision: str, actor_user_id: str, actor_kind: str, digest: str,
                    note: str = "", actor_session_id: str = "") -> dict[str, Any]:
    """Afgoer en approval (kun et menneske, jf. db_agent_approvals.decide) og genoptager straks det parkerede
    barn. Virker ogsaa naar motoren er slukket: accepteret arbejde og dets approvals kan altid afgoeres.

    ``actor_session_id`` er den session anmodningen kom fra. Er den oplyst og ikke den approvalen blev
    foedt i, afvises afgoerelsen i lageret (se ``db_agent_approvals.decide``).
    """
    from core.runtime import db_agent_approvals as appr
    from core.services.agent_parking import resume_decided

    try:
        r = appr.decide(approval_id=approval_id, decision=decision, actor_user_id=actor_user_id,
                        actor_kind=actor_kind, digest=digest, note=note,
                        actor_session_id=actor_session_id)
    except ContractError as exc:
        logger.info("approval %s: afgoerelsen blev afvist (%s)", approval_id, exc.code)
        return _err(exc.code, exc.detail, "approval")
    from core.services.agent_contract_projection import invalidate_feed_cache
    invalidate_feed_cache(r.get("owner_user_id"))     # et afgjort kort er ikke laengere 'venter'
    try:
        from core.services.agent_approval_notify import cancel_wake
        cancel_wake(r, f"approvalen er {r['status']}")
    except Exception:
        logger.warning("kunne ikke aflyse vaekning for %s", approval_id, exc_info=True)
    resume_decided(_start_execution)
    integration = None
    if r.get("kind") == "integration" and r["status"] == "approved":
        from core.services.agent_integration import execute_approved
        integration = execute_approved(r)
    out = {"status": "ok", "approval": approval_view(r), "contract_version": CONTRACT_VERSION}
    if integration is not None:
        out["integration"] = {k: integration.get(k) for k in ("status", "integrate_branch", "commit", "summary",
                                                              "error_code", "conflicts")}
    return out


def decide_approval_as_parent(*, approval_id: str, decision: str, digest: str, note: str = "") -> dict[str, Any]:
    """Jarvis afgoer en af SINE EGNE agenters vaerktoejskald - uden et menneske imellem (14/10-2026).

    Graensen ligger i lageret (``db_agent_approvals.decide_as_parent``): kun en agent hvis
    ``parent_agent_id`` er ``jarvis``, og kun ``kind == "tool_call"``. En integration - en aendring
    af husets kode - kan IKKE afgoeres her og lander stadig hos Bjorn.

    Genoptager det parkerede barn med det samme, praecis som menneskets vej goer.
    """
    from core.runtime import db_agent_approvals as appr
    from core.services.agent_parking import resume_decided

    try:
        r = appr.decide_as_parent(approval_id=approval_id, decision=decision, digest=digest, note=note)
    except ContractError as exc:
        logger.info("approval %s: Jarvis' afgoerelse blev afvist (%s)", approval_id, exc.code)
        return _err(exc.code, exc.detail, "approval")
    from core.services.agent_contract_projection import invalidate_feed_cache
    invalidate_feed_cache(r.get("owner_user_id"))     # et afgjort kort er ikke laengere 'venter'
    try:
        from core.services.agent_approval_notify import cancel_wake
        cancel_wake(r, f"approvalen er {r['status']}")
    except Exception:
        logger.warning("kunne ikke aflyse vaekning for %s", approval_id, exc_info=True)
    resume_decided(_start_execution)
    return {"status": "ok", "approval": approval_view(r), "contract_version": CONTRACT_VERSION}


def request_integration(*, owner_user_id: str, origin_session_id: str, assignment_id: str) -> dict[str, Any]:
    """Jarvis beder om integration af et kodeassignments arbejde. Opretter KUN en approval - han kan ikke
    godkende den. Virker ikke naar motoren er slukket (en ny handling); afgoerelsen virker altid."""
    if (bad := _guard(owner_user_id, origin_session_id)):
        return bad
    from core.services.agent_integration import request_integration as _request
    try:
        r = _request(owner_user_id=owner_user_id, origin_session_id=origin_session_id,
                     assignment_id=(assignment_id or "").strip())
    except ContractError as exc:
        logger.info("integration kunne ikke anmodes for %s: %s", assignment_id, exc)
        return _err(exc.code, exc.detail)
    try:
        from core.services.agent_approval_notify import on_requested
        on_requested(r)
    except Exception:
        logger.warning("kunne ikke notificere om integrations-approval %s", r["approval_id"], exc_info=True)
    return {"status": "approval_requested", "approval": approval_view(r),
            "note": "Venter paa brugerens godkendelse i Desk. Du kan ikke godkende den selv.",
            "contract_version": CONTRACT_VERSION}
