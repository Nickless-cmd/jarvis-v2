"""External Agent Pool — fase 1: ekstern delegering med mandat-loft og lineage.

HVAD DET ER
En DOER ind til husets ene agentmotor, ikke en ny motor. Alt arbejde gaar
gennem ``agent_contract_service.dispatch_agent`` (rute: ``agent_model_policy.
decide_route``; kapacitet: ``db_agent_capacity``; mandat: ``db_agent_mandate``).
Dette modul tilfoejer kun det en EKSTERN principal ikke har i forvejen:

  1. et LOFT: agentens effektive mandat maa aldrig overstige principalens
     autoritet (``enforce_mandate_ceiling`` — kode, ikke kommentar),
  2. EJERSKAB: en kørsel kan kun foelges, hentes og annulleres af den
     principal den er bundet til (``db_external_pool.get_for_principal``),
  3. LINEAGE: principal → agent → mandat → model → vaerktoejskald → resultat →
     evidens → ressourceforbrug, append-only i ``external_pool_lineage``,
  4. RESSOURCEMYNDIGHED: admission tjekker PULJENS eget dagsforbrug mod puljens
     eget loft FOER noget oprettes (``house_budget_state``). Husets
     ``cost_daily_budget_usd`` er en alarmerings-taerskel for hele huset —
     inkl. Bjørns egne betalte ture — og gater derfor ikke her;
     selve slot-prioriteten ligger i ``db_agent_capacity.claim_worker_slot``.

FASE 1-GRAENSER (haandhaevet, ikke lovet)
  * kun laeserroller — ``PHASE1_SIDE_EFFECTS`` afviser alt over «read» uanset
    hvor hoejt en principals loft er sat (to uafhaengige tjek),
  * ingen rekursion — agentmandatet har ``max_depth=0``/``max_fanout=0``, og
    ``dispatch_agent`` afviser en ekstern-ejet dispatch der ikke kommer herfra,
  * ingen vaerktoejer ud over ``POOL_TOOLS`` (ingen ``bash``, ingen skrivning).
"""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from core.runtime import db_external_pool as store

logger = logging.getLogger(__name__)

POOL_PARENT = "external-pool"
REF_PREFIX = "pool-run:"

#: Rolle → hvad den KRAEVER af side-effect. `executor` er med fordi den findes i
#: huset; den er ikke delegerbar i fase 1, og at afvisningen er mekanisk er pointen.
ROLE_SIDE_EFFECT: dict[str, str] = {
    "researcher": "read",
    "critic": "read",
    "planner": "read",
    "watcher": "read",
    "executor": "worktree-write",
}

#: Det eneste side-effect-niveau fase 1 overhovedet kan give.
PHASE1_SIDE_EFFECTS = frozenset({"none", "read"})

#: Laese-vaerktoejer, ingen `bash` (containerens shell), ingen `web_fetch`
#: (udgaaende hentning), ingen skrivning. Delmaengde af ``read-only-runtime``.
POOL_TOOLS: tuple[str, ...] = (
    "read_file", "find_files", "search", "semantic_search_code",
    "find_symbol", "find_usages", "read_tool_result", "web_search",
)

DEFAULT_BUDGET_TOKENS = 8000
MAX_BUDGET_TOKENS = 20000
MAX_TURNS = 8
DEADLINE_MINUTES = 30
MAX_ACTIVE_PER_PRINCIPAL = 2
DAILY_TOKENS_PER_PRINCIPAL = 200_000
MAX_GOAL_LEN = 4000
MAX_RESULT_LEN = 4000
#: Andel af PULJENS eget dagsloft hvorefter nye eksterne delegationer pauseres.
BUDGET_PAUSE_RATIO = 0.8

#: Puljens eget dagsloft i USD. Bevidst lavt: en ekstern laese-opgave skal ikke
#: kunne traekke penge ud af huset. ``cost_daily_budget_usd`` er husets
#: ALARM-taerskel for HELE huset (inkl. Bjørns egne betalte ture) og gater ikke
#: her — maalt 3/12-2026 blev puljen afvist som «exhausted» med nul egne
#: koersler, fordi huset havde brugt $7,34 mod en taerskel paa $1,00.
DEFAULT_POOL_DAILY_BUDGET_USD = 0.50

CAP_READ = "nexus.pool.read"
CAP_DELEGATE = "nexus.pool.delegate"


class PoolError(Exception):
    """En afvisning. ``code`` bliver til gatewayens fejlkode."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


# ── identitet og loft ─────────────────────────────────────────────────────
def _principal(mandate: dict[str, Any] | None, capability: str) -> str:
    """Den verificerede principal — eller en afvisning. Aldrig fra et argument."""
    from core.runtime.db_agent_capacity import is_external_owner

    if not isinstance(mandate, dict):
        raise PoolError("DENIED", "no active mandate")
    if str(mandate.get("state") or "active").strip().lower() != "active":
        raise PoolError("DENIED", "mandate is not active")
    pid = str(mandate.get("principal_id") or "").strip()
    if not pid:
        raise PoolError("DENIED", "missing verified principal_id")
    if not is_external_owner(pid):
        # Puljen er for EKSTERNE principaler; husets egne gaar ikke gennem den.
        raise PoolError("NOT_EXTERNAL", "the agent pool is for external principals")
    caps = frozenset(str(c) for c in (mandate.get("capabilities") or ()))
    if "*" not in caps and capability not in caps:
        raise PoolError("DENIED", f"missing capability {capability}")
    return pid


def principal_ceiling(mandate: dict[str, Any]) -> dict[str, str]:
    pool = mandate.get("agent_pool") if isinstance(mandate.get("agent_pool"), dict) else {}
    return {"delegation": str(pool.get("delegation") or "none"),
            "max_side_effect": str(pool.get("max_side_effect") or "none")}


def enforce_mandate_ceiling(principal_mandate: dict[str, Any],
                            agent_mandate: dict[str, Any]) -> None:
    """Agentens mandat maa ALDRIG overstige principalens autoritet. Raiser ``PoolError``.

    Tjekkene er uafhaengige; ét fald afviser:
      1. mandatet er bundet til DENNE principal,
      2. side-effect/delegation under principalens loft (husets egen
         ``principal_mandate.may_delegate_to`` — samme skala som motoren),
      3. fase 1: intet over «read» uanset loft,
      4. kun puljens vaerktoejer, og ingen videre delegering (dybde/fan-out 0).
    """
    from core.services.principal_mandate import may_delegate_to

    pid = str(principal_mandate.get("principal_id") or "")
    if not pid or str(agent_mandate.get("owner_user_id") or "") != pid:
        raise PoolError("MANDATE_CEILING", "agent-mandatet er ikke bundet til principalen")
    ok, why = may_delegate_to(principal_ceiling(principal_mandate), agent_mandate)
    if not ok:
        raise PoolError("MANDATE_CEILING", why)
    granted = str(agent_mandate.get("granted_side_effect") or "")
    if granted not in PHASE1_SIDE_EFFECTS:
        raise PoolError("PHASE1_NO_MUTATION",
                        f"fase 1 tillader kun læsning; «{granted}» er afvist")
    extra = sorted(set(agent_mandate.get("allowed_tools") or ()) - set(POOL_TOOLS))
    if extra:
        raise PoolError("MANDATE_CEILING", f"værktøjer uden for puljen: {', '.join(extra)}")
    if int(agent_mandate.get("max_depth", 1)) != 0 or int(agent_mandate.get("max_fanout", 1)) != 0:
        raise PoolError("RECURSIVE_DELEGATION", "en ekstern agent kan ikke delegere videre")


# ── ressourcemyndighed ────────────────────────────────────────────────────
def _pool_cap_usd() -> float:
    """Puljens eget dagsloft i USD. Kastes en fejl her, fejler kalderen lukket."""
    from core.runtime.config import SETTINGS_FILE

    data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    extra = data.get("extra") or {}
    return float(extra.get("agent_pool_daily_budget_usd", DEFAULT_POOL_DAILY_BUDGET_USD) or 0)


def _pool_spend_today() -> float:
    """Puljens EGEN bogfoerte cost_usd i dag — maalt i ``agent_runs``, ikke i husets ledger.

    Det er den eneste maaling der svarer paa spoergsmaalet «har PULJEN brugt for
    meget?». Husets ledger indeholder ogsaa Bjørns egne betalte ture og lokal
    ollama bogfoert til cloud-pris (se ``house_budget_state``).
    """
    from core.runtime.db_agent_capacity import EXTERNAL_OWNER_PREFIX
    from core.runtime.db_core import connect

    with connect() as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(cost_usd), 0) AS total FROM agent_runs "
            "WHERE owner_user_id LIKE ? AND DATE(created_at) = DATE('now')",
            (EXTERNAL_OWNER_PREFIX + "%",),
        ).fetchone()
    return float((row["total"] if row is not None else 0.0) or 0.0)


def house_budget_state() -> dict[str, Any]:
    """Puljens ressourcemyndighed: eget dagsforbrug mod eget loft.

    Navnet er historisk. Maalt 3/12-2026 (external:claude fandt det, jeg maalte
    det i drift): funktionen brugte ``cost_daily_budget_usd`` — som
    ``cost_optimization_daemon`` selv beskriver som en ALARM-tærskel for hele
    huset — som haard stopklods. Den dag stod huset bogfoert til $7,34 mod
    $1,00 (heraf $5,92 skyggepris paa lokal ollama, som ikke koster penge),
    mens puljen havde koert NUL koersler. En funktion der ikke har brugt en
    oere blev altsaa afvist fordi nogen ANDRE havde brugt penge.

    Graensen gaar nu hvor den hoerer: puljens eget forbrug mod puljens eget
    loft (``agent_pool_daily_budget_usd``, default 0,50). Husets tal rapporteres
    som kontekst i ``house_spent_usd`` — det oplyser, det gater ikke.

    Fail-closed: kan loftet eller forbruget ikke laeses, er tilstanden
    ``unknown``, og saa er der ingen delegation.
    """
    try:
        cap = float(_pool_cap_usd() or 0)
        spent = float(_pool_spend_today() or 0.0)
    except Exception:
        logger.warning("external pool: puljens budget kunne ikke læses", exc_info=True)
        return {"state": "unknown", "spent_usd": None, "cap_usd": None,
                "scope": "pool", "house_spent_usd": None}
    house_spent: float | None
    try:
        from core.costing.ledger import today_cost

        house_spent = round(float(today_cost() or 0.0), 4)
    except Exception:
        house_spent = None       # kun kontekst — en manglende kontekst gater ikke
    if cap <= 0:
        return {"state": "unknown", "spent_usd": round(spent, 4), "cap_usd": cap,
                "scope": "pool", "house_spent_usd": house_spent}
    ratio = spent / cap
    state = "ok" if ratio < BUDGET_PAUSE_RATIO else ("tight" if ratio < 1 else "exhausted")
    return {"state": state, "spent_usd": round(spent, 4), "cap_usd": cap,
            "ratio": round(ratio, 3), "scope": "pool", "house_spent_usd": house_spent}


def _slots() -> dict[str, int]:
    from core.runtime import db_agent_capacity as cap
    from core.runtime.db_agent_contract import _conn

    conn = _conn()

    def n(sql: str, *a: Any) -> int:
        return int(conn.execute(sql, a).fetchone()[0])

    ext = cap.EXTERNAL_OWNER_PREFIX + "%"
    g_active = n("SELECT COUNT(*) FROM agent_assignments WHERE status='active'")
    e_active = n("SELECT COUNT(*) FROM agent_assignments WHERE status='active' AND owner_user_id LIKE ?", ext)
    e_queued = n("SELECT COUNT(*) FROM agent_assignments WHERE status='queued' AND owner_user_id LIKE ?", ext)
    free = max(0, min(cap.MAX_ACTIVE_EXTERNAL - e_active,
                      cap.MAX_ACTIVE_GLOBAL - cap.HOUSE_RESERVED_SLOTS - g_active))
    return {"global_active": g_active, "global_max": cap.MAX_ACTIVE_GLOBAL,
            "house_reserved": cap.HOUSE_RESERVED_SLOTS,
            "external_active": e_active, "external_max": cap.MAX_ACTIVE_EXTERNAL,
            "external_queued": e_queued, "external_queue_max": cap.MAX_QUEUED_EXTERNAL,
            "external_free_slots": free}


def _principal_active(pid: str) -> int:
    from core.runtime.db_agent_contract import _conn

    return int(_conn().execute(
        "SELECT COUNT(*) FROM agent_assignments WHERE owner_user_id=? "
        "AND status IN ('queued','active','waiting')", (pid,)).fetchone()[0])


def _day_ago() -> str:
    return (datetime.now(UTC) - timedelta(hours=24)).isoformat()


def capacity(mandate: dict[str, Any] | None, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Ledig/optaget og budget-tilstand — det en principal har brug for at se."""
    pid = _principal(mandate, CAP_READ)
    budget = house_budget_state()
    slots = _slots()
    mine = _principal_active(pid)
    used = store.usage_since(pid, _day_ago())
    reason = ""
    if budget["state"] != "ok":
        reason = f"husets budget er «{budget['state']}» — eksterne delegationer er pauseret"
    elif mine >= MAX_ACTIVE_PER_PRINCIPAL:
        reason = f"du har allerede {mine} aktive kørsler (loft {MAX_ACTIVE_PER_PRINCIPAL})"
    elif used >= DAILY_TOKENS_PER_PRINCIPAL:
        reason = "dit døgnbudget er brugt"
    elif slots["external_free_slots"] <= 0 and slots["external_queued"] >= slots["external_queue_max"]:
        reason = "puljen er optaget — køen er fuld"
    return {
        "state": "available" if not reason else "unavailable",
        "reason": reason,
        "house_budget": budget,
        "slots": slots,
        "you": {"active": mine, "max_active": MAX_ACTIVE_PER_PRINCIPAL,
                "tokens_reserved_24h": used, "tokens_cap_24h": DAILY_TOKENS_PER_PRINCIPAL},
        "authority": "Centralen bevarer ressourcemyndigheden; ekstern kapacitet er underordnet husets.",
    }


def roles(mandate: dict[str, Any] | None, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Agentroller, om DU kan delegere til dem, og om der er plads nu."""
    pid = _principal(mandate, CAP_READ)
    cap = capacity(mandate)
    titles: dict[str, str] = {}
    try:
        from core.services.agent_runtime_base import AGENT_ROLE_TEMPLATES
        titles = {k: str(v.get("title") or k) for k, v in AGENT_ROLE_TEMPLATES.items()}
    except Exception:
        logger.debug("rolle-titler kunne ikke læses", exc_info=True)
    out = []
    for role, need in ROLE_SIDE_EFFECT.items():
        try:
            enforce_mandate_ceiling(mandate, _agent_mandate(pid, "x", need, 1, "x", role))
            why = ""
        except PoolError as exc:
            why = str(exc)
        delegable = not why
        out.append({
            "role": role, "title": titles.get(role, role), "requires_side_effect": need,
            "delegable": delegable, "reason": why,
            "status": ("free" if delegable and cap["state"] == "available"
                       else "busy" if delegable else "not_delegable"),
        })
    return {"roles": out, "capacity_state": cap["state"], "tools": list(POOL_TOOLS)}


# ── mandat ────────────────────────────────────────────────────────────────
def _session(pid: str) -> str:
    return f"{POOL_PARENT}:{pid}"


def _agent_mandate(pid: str, delegation_id: str, side_effect: str, budget: int,
                   expected: str, role: str) -> dict[str, Any]:
    deadline = (datetime.now(UTC) + timedelta(minutes=DEADLINE_MINUTES)).isoformat()
    return {
        "mandate_id": "mnd-" + hashlib.sha256(f"{pid}|{delegation_id}".encode()).hexdigest()[:16],
        "owner_user_id": pid, "origin_session_id": _session(pid), "parent_run_id": "",
        "original_mandate_id": f"external:{pid}", "target": "runtime-container",
        "workspace_roots": [], "allowed_tools": list(POOL_TOOLS),
        "tool_policy": "read-only-runtime",
        "granted_side_effect": side_effect, "original_side_effect": side_effect,
        "budget_tokens": int(budget), "max_turns": MAX_TURNS, "max_depth": 0, "max_fanout": 0,
        "deadline_at": deadline, "expected_result": expected or f"{role}-resultat",
        "return_address": f"{REF_PREFIX}{delegation_id}",
    }


def _dispatch(**kw: Any) -> dict[str, Any]:
    """Sømmen til motoren. Én funktion, så den kan udskiftes i test uden en worker."""
    from core.services import agent_contract_service

    return agent_contract_service.dispatch_agent(**kw)


def _interrupt(**kw: Any) -> dict[str, Any]:
    from core.services import agent_contract_service

    return agent_contract_service.interrupt_agent(**kw)


# ── delegering ────────────────────────────────────────────────────────────
def delegate(mandate: dict[str, Any] | None, params: dict[str, Any] | None) -> dict[str, Any]:
    pid = _principal(mandate, CAP_DELEGATE)
    p = params if isinstance(params, dict) else {}
    role = str(p.get("role") or "").strip().lower()
    goal = str(p.get("goal") or "").strip()
    if role not in ROLE_SIDE_EFFECT:
        raise PoolError("INVALID_PARAMS", f"role must be one of {sorted(ROLE_SIDE_EFFECT)}")
    if not goal or len(goal) > MAX_GOAL_LEN:
        raise PoolError("INVALID_PARAMS", f"goal is required (max {MAX_GOAL_LEN} characters)")
    try:
        budget = int(p.get("budget_tokens") or DEFAULT_BUDGET_TOKENS)
    except (TypeError, ValueError):
        raise PoolError("INVALID_PARAMS", "budget_tokens must be an integer") from None
    if not 1 <= budget <= MAX_BUDGET_TOKENS:
        raise PoolError("INVALID_PARAMS", f"budget_tokens must be 1..{MAX_BUDGET_TOKENS}")
    key = str(p.get("idempotency_key") or "").strip()[:120]
    if key:
        prior = store.find_by_key(pid, key)
        if prior is not None:
            return {**_view(prior), "replayed": True}

    # Effektivt side-effect = HOEJESTE af rollens krav og det kaldaren beder om.
    # Man kan hverken skrue det ned under rollens behov eller op over loftet.
    from core.runtime.db_agent_mandate import SIDE_EFFECT_LEVELS
    asked = str(p.get("side_effect") or "").strip().lower()
    if asked and asked not in SIDE_EFFECT_LEVELS:
        raise PoolError("INVALID_PARAMS", f"unknown side_effect «{asked}»")
    need = ROLE_SIDE_EFFECT[role]
    side_effect = max((need, asked or need), key=lambda k: SIDE_EFFECT_LEVELS[k])

    delegation_id = store.new_delegation_id()
    agent_mandate = _agent_mandate(pid, delegation_id, side_effect, budget, goal[:200], role)
    enforce_mandate_ceiling(mandate, agent_mandate)          # ← loftet, i kode

    cap = capacity(mandate)
    if cap["state"] != "available":
        code = "HOUSE_BUDGET" if cap["house_budget"]["state"] != "ok" else "POOL_BUSY"
        raise PoolError(code, cap["reason"])
    if store.usage_since(pid, _day_ago()) + budget > DAILY_TOKENS_PER_PRINCIPAL:
        raise PoolError("PRINCIPAL_BUDGET", "dit døgnbudget ville blive overskredet")

    result = _dispatch(
        owner_user_id=pid, origin_session_id=_session(pid), parent_run_id="",
        parent_agent_id=POOL_PARENT, goal=goal, role=role,
        description=f"Ekstern delegering fra {pid}",
        tool_policy="read-only-runtime", allowed_tools=list(POOL_TOOLS),
        target="runtime-container", budget_tokens=budget, max_turns=MAX_TURNS,
        expected_result=agent_mandate["expected_result"], model=str(p.get("model") or ""),
        idempotency_key=f"xpool-{delegation_id}", writes=False, wake_parent=False,
        deadline_at=agent_mandate["deadline_at"], mandate=agent_mandate)
    if result.get("status") != "accepted":
        code = str(result.get("code") or "DISPATCH_REFUSED")
        code = "POOL_BUSY" if code == "CAPACITY" else code
        raise PoolError(code, str(result.get("error") or code)[:200])

    row = store.insert_delegation({
        "delegation_id": delegation_id, "principal_id": pid, "role": role,
        "agent_id": result["agent_id"], "assignment_id": result["assignment_id"],
        "run_id": result.get("run_id") or "", "mandate_id": agent_mandate["mandate_id"],
        "granted_side_effect": side_effect,
        "principal_ceiling": principal_ceiling(mandate)["max_side_effect"],
        "budget_tokens": budget, "idempotency_key": key,
        "status": str(result.get("assignment_status") or "accepted")})
    route = result.get("route") or {}
    store.add_lineage(delegation_id, pid, "principal", ref=pid, data={
        "client": str(mandate.get("display_name") or ""), "ceiling": principal_ceiling(mandate)})
    store.add_lineage(delegation_id, pid, "agent", ref=result["agent_id"], data={
        "role": role, "assignment_id": result["assignment_id"], "run_id": result.get("run_id")})
    store.add_lineage(delegation_id, pid, "mandate", ref=agent_mandate["mandate_id"], data={
        k: agent_mandate[k] for k in ("granted_side_effect", "allowed_tools", "budget_tokens",
                                       "max_turns", "max_depth", "max_fanout", "deadline_at")})
    store.add_lineage(delegation_id, pid, "model",
                      ref=f"{route.get('provider', '')}/{route.get('model', '')}",
                      data={"route_source": route.get("route_source", ""),
                            "provider": route.get("provider", ""), "model": route.get("model", "")})
    return {**_view(row), "replayed": False}


# ── livscyklus ────────────────────────────────────────────────────────────
_TERMINAL = frozenset({"completed", "failed", "cancelled", "timed_out", "declined"})


def _own(pid: str, delegation_id: str) -> dict[str, Any]:
    """Principalens EGEN delegation. En andens og en ukendt giver SAMME svar."""
    did = str(delegation_id or "").strip()
    if did.startswith(REF_PREFIX):
        did = did[len(REF_PREFIX):]
    row = store.get_for_principal(did, pid) if did else None
    if row is None:
        raise PoolError("not_found", "no such run")
    return row


def _view(d: dict[str, Any]) -> dict[str, Any]:
    return {
        "run": d["delegation_id"], "ref": f"{REF_PREFIX}{d['delegation_id']}",
        "role": d["role"], "status": d["status"],
        "granted_side_effect": d["granted_side_effect"], "budget_tokens": d["budget_tokens"],
        "tokens_used": d["tokens_used"], "cost_usd": d["cost_usd"],
        "terminal": d["status"] in _TERMINAL, "created_at": d["created_at"],
        "updated_at": d["updated_at"],
    }


def refresh(d: dict[str, Any]) -> dict[str, Any]:
    """Saml motorens tilstand ind i delegationen; ved terminal: fastfroes resultat + lineage."""
    from core.runtime.db_agent_contract import _conn

    if d["settled"]:
        return d
    conn = _conn()
    a = conn.execute("SELECT status, outcome_json FROM agent_assignments WHERE assignment_id=?",
                     (d["assignment_id"],)).fetchone()
    if a is None:
        return d
    run = conn.execute(
        "SELECT run_id, status, provider, model, input_tokens, output_tokens, cost_usd, "
        "output_summary FROM agent_runs WHERE assignment_id=? "
        "ORDER BY attempt_no DESC, created_at DESC LIMIT 1", (d["assignment_id"],)).fetchone()
    status = str(a["status"])
    if status == "waiting":
        status = "active"
    if d["status"] == "cancel_requested" and status not in _TERMINAL:
        status = "cancel_requested"
    fields: dict[str, Any] = {"status": status}
    if run is not None:
        fields.update(run_id=str(run["run_id"]),
                      tokens_used=int(run["input_tokens"] or 0) + int(run["output_tokens"] or 0),
                      cost_usd=float(run["cost_usd"] or 0.0))
    if status in _TERMINAL:
        try:
            outcome = json.loads(a["outcome_json"] or "{}")
        except ValueError:
            outcome = {}
        text = str(outcome.get("summary") or (run["output_summary"] if run is not None else "") or "")
        fields.update(result_text=text[:MAX_RESULT_LEN], result_status=status, settled=1)
    store.update(d["delegation_id"], **fields)
    if status in _TERMINAL:
        _settle_lineage(d, run, outcome, fields)
    return store.get(d["delegation_id"]) or d


def _settle_lineage(d: dict[str, Any], run: Any, outcome: dict[str, Any], f: dict[str, Any]) -> None:
    did, pid = d["delegation_id"], d["principal_id"]
    if run is not None:
        store.add_lineage(did, pid, "model", ref=f"{run['provider']}/{run['model']}",
                          data={"provider": run["provider"], "model": run["model"], "observed": True})
        try:
            from core.runtime.db_agent_contract import _conn
            calls = _conn().execute(
                "SELECT tool_name, status FROM agent_tool_calls WHERE run_id=? ORDER BY rowid",
                (run["run_id"],)).fetchall()
        except Exception:
            calls = []
        # Navn og status — ALDRIG argumenter: de kan bære husets indhold.
        store.add_lineage(did, pid, "tool_call", ref=str(run["run_id"]), data={
            "count": len(calls), "calls": [{"tool": c["tool_name"], "status": c["status"]} for c in calls[:50]]})
    store.add_lineage(did, pid, "result", ref=f"{REF_PREFIX}{did}", data={
        "status": f.get("result_status"), "chars": len(str(f.get("result_text") or ""))})
    store.add_lineage(did, pid, "evidence", ref=str(outcome.get("artifact_ref") or ""), data={
        "artifact_ref": str(outcome.get("artifact_ref") or ""),
        "artifact_error": str(outcome.get("artifact_error") or "")})
    store.add_lineage(did, pid, "resource", ref=str(f.get("run_id") or d.get("run_id") or ""), data={
        "tokens": f.get("tokens_used", 0), "cost_usd": f.get("cost_usd", 0.0),
        "budget_tokens": d["budget_tokens"]})


def list_runs(mandate: dict[str, Any] | None, params: dict[str, Any] | None) -> dict[str, Any]:
    pid = _principal(mandate, CAP_READ)
    try:
        limit = int((params or {}).get("limit") or 20)
    except (TypeError, ValueError):
        raise PoolError("INVALID_PARAMS", "limit must be an integer") from None
    rows = [refresh(r) for r in store.list_for_principal(pid, limit=limit)]
    return {"runs": [_view(r) for r in rows]}


def get_run(mandate: dict[str, Any] | None, params: dict[str, Any] | None, *,
            with_result: bool = True) -> dict[str, Any]:
    pid = _principal(mandate, CAP_READ)
    d = refresh(_own(pid, str((params or {}).get("run") or "")))
    out = _view(d)
    if with_result and d["status"] in _TERMINAL:
        out["result"] = {"status": d["result_status"], "text": d["result_text"],
                         "ref": f"{REF_PREFIX}{d['delegation_id']}"}
    return out


def get_lineage(mandate: dict[str, Any] | None, params: dict[str, Any] | None) -> dict[str, Any]:
    pid = _principal(mandate, CAP_READ)
    d = refresh(_own(pid, str((params or {}).get("run") or "")))
    return {"run": d["delegation_id"], "stages": list(store.LINEAGE_STAGES),
            "lineage": store.lineage(d["delegation_id"])}


def resolve_ref(mandate: dict[str, Any] | None, params: dict[str, Any] | None) -> dict[str, Any]:
    """Slå en ``pool-run:<id>``-reference op — den man har skrevet i en kommentar, review eller besked."""
    ref = str((params or {}).get("ref") or "").strip()
    if not ref.startswith(REF_PREFIX):
        raise PoolError("INVALID_PARAMS", f"ref must start with «{REF_PREFIX}»")
    return get_run(mandate, {"run": ref})


def cancel(mandate: dict[str, Any] | None, params: dict[str, Any] | None) -> dict[str, Any]:
    """Annullér EGEN kørsel. En andens afvises — som om den ikke fandtes."""
    pid = _principal(mandate, CAP_DELEGATE)
    d = refresh(_own(pid, str((params or {}).get("run") or "")))
    if d["status"] in _TERMINAL:
        return {**_view(d), "cancel": "noop", "detail": "kørslen er allerede afsluttet"}
    res = _interrupt(owner_user_id=pid, origin_session_id=_session(pid), agent_id=d["agent_id"],
                     note=f"annulleret af {pid}")
    if res.get("status") not in ("stop_requested", "noop"):
        raise PoolError(str(res.get("code") or "CANCEL_REFUSED"), str(res.get("error") or "cancel refused")[:200])
    store.update(d["delegation_id"], status="cancel_requested",
                 cancel_requested_at=datetime.now(UTC).isoformat())
    # Ærligt: «stop er anmodet», ikke «annulleret» — motoren stopper ved næste tur.
    return {**_view(store.get(d["delegation_id"]) or d), "cancel": "stop_requested"}
