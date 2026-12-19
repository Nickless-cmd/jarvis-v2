"""Gate i agentens vaerktoejsdispatch: en handling der kraever godkendelse STOPPER foer den udfoeres
(agent-contract-v1 F4b, spec 8.2).

Kun for kontrakt-bundne agenter (et aabent assignment); legacy-agenter er uaendrede. Hvilke vaerktoejer
kraever godkendelse afgoeres af runtime-politikken (``tool_definition_v2``: ``approval_requirement == ask``
plus en fast liste), aldrig af modeltekst. Gaten afgoer tre ting:

* ``None``           - udfoer kaldet (ikke godkendelseskraevende, eller en approval er netop BRUGT til det);
* en tekst           - giv denne tekst til modellen i stedet (afslag/udloeb/aendrede argumenter): barnet
                       faar et eksplicit afvist udfald og kan ikke proeve samme handling igen;
* ``ApprovalPending``- loekken parkeres; en varig approval er oprettet.
"""
from __future__ import annotations

import json
import logging
import os
from datetime import UTC, datetime
from typing import Any

from core.runtime import db_agent_approvals as appr
from core.runtime.db_agent_contract import ContractError, open_assignment_for_agent
from core.services.agent_loop_core import ApprovalPending

logger = logging.getLogger(__name__)

#: Altid godkendelseskraevende for en agent, selv hvis metadata skulle mangle.
#:
#: ``bash`` STOD her indtil 8/10-2026, og det var en fejl: listen klassificerer et
#: vaerktoejsNAVN, men risken i en shell ligger i KOMMANDOEN. Maalt den dag: en agent
#: der ville laese tre filer (`sed -n '50,100p' …`) blev sendt til Bjørn som en
#: skrivning, og han fik et godkendelses-kort for en `cat`. Speccen (8.2) siger at
#: kun den gaeldende policy afgoer om en handling «allerede er tilladt» - og den
#: policy findes allerede: ``classify_command``. Shell-vaerktoejerne ligger derfor i
#: ``_SHELL_TOOLS`` nedenfor og vurderes paa deres kommando.
ALWAYS_APPROVE = frozenset({
    "write_file", "edit_file", "multi_edit", "operator_write_file",
    "operator_edit_file", "operator_kill_process", "operator_launch_app", "operator_open_url",
    "gmail_send", "calendar_create_event", "docs_append", "sheets_write", "stripe_create_issuing_card",
})

#: De ti reelt farlige vaerktoejer uden approval-metadata (maalt 15/12-2026, bolge 11/12): eksterne
#: sends og irreversible handlinger. Gates VED NAVN som risikoklasse ``destructive`` - bevidst IKKE
#: fail-closed som ny default (det ville give ~400 kort/doegn og stoppe autonome loekker).
_DESTRUCTIVE_BY_NAME = frozenset({
    "send_mail", "send_discord_dm", "webhook_send", "github_create_pr",
    "delete_event", "gmail_modify", "phone_write_file", "override_gate", "skill_import_from_url",
})

#: Kommando-baerende vaerktoejer: de vurderes paa ``command``-argumentet gennem
#: ``classify_command`` (samme klassificering exec-gaten bruger), ikke paa navnet.
#:
#: ``wt_bash`` staar BEVIDST ikke her. Den koerer i bwrap med agentens worktree som
#: ``/work`` og kan ikke skrive udenfor sin egen kopi (``agent_worktree_exec``) - den
#: ER sandkassen. Maalt 8/10-2026: jeg lagde den her sammen med ``bash``, og en
#: uskyldig ``python3 -c "import ny"`` blev sendt til Bjoern som en skrivning, fordi
#: ``classify_command`` ikke kender den slags kommando og derfor kraever godkendelse.
#: En sandkasse der spoerger om lov til at skrive i sig selv er ikke en sandkasse.
_SHELL_TOOLS = frozenset({
    "bash", "operator_bash", "bash_session_run", "operator_bash_session_run",
})


#: home_assistant er kun skrivende for ``action == "call_service"``. Kun de eksplicit kendte
#: laese-actions slipper fri; manglende/ukendt/ny action -> kort (fail-closed, kun for dette vaerktoej).
_HOME_ASSISTANT_READ_ACTIONS = frozenset({"list_entities", "get_state"})


def _home_assistant_needs_approval(arguments: dict[str, Any] | None) -> tuple[bool, str]:
    action = (arguments or {}).get("action")
    if isinstance(action, str) and action in _HOME_ASSISTANT_READ_ACTIONS:
        return False, ""
    return True, "destructive"


def _shell_needs_approval(arguments: dict[str, Any] | None) -> tuple[bool, str]:
    """(kraever, risikoklasse) for et shell-kald, afgjort af KOMMANDOEN.

    ``auto`` (ren laesning) slipper fri - det er hele pointen med at flytte ``bash``
    ud af den faste liste. ``blocked`` slippes ogsaa fri HER, fordi exec-gaten
    (SECURITY, fail-closed) afviser den laengere nede; et approval-kort ville love
    brugeren en handling der alligevel ikke maa koere. Alt andet kraever et menneske.

    Fail-CLOSED: kan kommandoen ikke laeses eller klassificeres, kraeves godkendelse.
    """
    command = str((arguments or {}).get("command") or "")
    if not command.strip():
        return True, "write"
    try:
        from core.tools.simple_tools import classify_command
        cls = classify_command(command)
    except Exception:
        logger.warning("kunne ikke klassificere en shell-kommando - kraever godkendelse", exc_info=True)
        return True, "write"
    if cls in ("auto", "blocked"):
        return False, ""
    return True, "destructive" if cls == "destructive" else "write"


def requires_approval(tool_name: str, arguments: dict[str, Any] | None = None) -> tuple[bool, str]:
    """(kraever, risikoklasse). Fail-CLOSED for de faste navne; ukendt metadata -> ingen krav for resten."""
    name = str(tool_name or "")
    if name == "home_assistant":
        action = str((arguments or {}).get("action") or "").strip().lower()
        return (False, "") if action in {"list_entities", "get_state"} else (True, "destructive")
    if name in ALWAYS_APPROVE:
        return True, "write"
    if name in _DESTRUCTIVE_BY_NAME:
        return True, "destructive"
    if name in _SHELL_TOOLS:
        return _shell_needs_approval(arguments)
    if name == "home_assistant":
        return _home_assistant_needs_approval(arguments)
    try:
        from core.tools.tool_definition_v2 import APPROVAL_ASK, NON_IDEMPOTENT_WRITE, describe
        d = describe(name)
    except Exception:
        logger.warning("kunne ikke laese approval-metadata for %s", name, exc_info=True)
        return False, ""
    if d is not None and d.approval_requirement == APPROVAL_ASK:
        return True, "write" if d.effect_class == NON_IDEMPOTENT_WRITE else "unknown"
    return False, ""


def _denied(reason: str, approval_id: str = "") -> str:
    return json.dumps({"status": "denied", "code": "APPROVAL_DENIED", "approval_id": approval_id,
                       "error": f"Handlingen blev IKKE udfoert: {reason}. Proev ikke samme handling igen "
                                f"(hverken her eller via et andet vaerktoej); forklar hvad du ikke kunne goere."},
                      ensure_ascii=False)


def _mandate_denied(reason: str, *, name: str, assignment_id: str) -> str:
    logger.info("mandat afviste %s for %s: %s", name, assignment_id, reason)
    return json.dumps({
        "status": "denied", "code": "MANDATE_DENIED", "tool": name,
        "assignment_id": assignment_id,
        "error": "Handlingen blev mekanisk afvist af dit mandat: " + reason
                 + ". Den er ikke udført. Rapportér begrænsningen til Jarvis i dit resultat.",
    }, ensure_ascii=False)


_PATH_KEYS = frozenset({"path", "file_path", "directory", "root", "cwd", "repo_path", "workspace"})
_KNOWN_READ_TOOLS = frozenset({
    "read_file", "find_files", "search", "semantic_search_code", "find_symbol", "find_usages",
    "read_tool_result", "web_search", "web_fetch", "agent_note",
})
#: Vaerktoejer hvor ``/work/...`` er et worktree-alias (jf. agent_runtime_base._CONFINED_TOOL_NAMES).
_WORKTREE_ALIAS_TOOLS = frozenset({"read_file", "find_files", "search", "write_file", "edit_file"})
_FILE_WRITE_TOOLS = frozenset({"write_file", "edit_file"})
_EXTERNAL_WRITE_TOOLS = frozenset({"gmail_send", "calendar_create_event", "docs_append", "sheets_write"})
_DELEGATION_TOOLS = frozenset({"Task", "dispatch_agent", "spawn_agent_task"})
_WRITE_SUBAGENT_TYPES = frozenset({"executor", "builder", "coder", "code"})


def _delegation_effect_class(name: str, arguments: dict[str, Any]) -> str:
    if name == "Task":
        kind = str(arguments.get("subagent_type") or "").strip().lower()
        return "worktree-write" if kind in _WRITE_SUBAGENT_TYPES else "read"
    if name == "dispatch_agent":
        if bool(arguments.get("workspace")) or bool(arguments.get("writes")):
            return "worktree-write"
        return "read"
    if name == "spawn_agent_task":
        policy = str(arguments.get("tool_policy") or "").strip().lower()
        return "worktree-write" if policy == "worktree-write" else "read"
    return "read"


def _requested_children(name: str, arguments: dict[str, Any]) -> int:
    if name == "Task":
        team = arguments.get("team")
        if isinstance(team, dict) and isinstance(team.get("members"), list):
            return max(1, len(team["members"]))
    return 1


def _effect_class(name: str, arguments: dict[str, Any]) -> str:
    if name == "home_assistant" and not requires_approval(name, arguments)[0]:
        return "read"
    if name in {"wt_bash", "wt_write_file"}:
        return "worktree-write"
    if name in _KNOWN_READ_TOOLS:
        return "read"
    if name in _DELEGATION_TOOLS:
        return _delegation_effect_class(name, arguments)
    if name in _EXTERNAL_WRITE_TOOLS:
        return "external-write"
    needed, risk = requires_approval(name, arguments)
    if needed:
        return "destructive" if risk == "destructive" else "host-write"
    # An unknown name is never assumed harmless.
    return "destructive"


def _path_inside_roots(value: str, roots: list[str]) -> bool:
    if not value:
        return True
    if not os.path.isabs(value):
        return False
    real = os.path.realpath(value)
    return any(real == os.path.realpath(root) or real.startswith(os.path.realpath(root) + os.sep)
               for root in roots)


def _worktree_read_inside_mandate(value: str, assignment: dict[str, Any],
                                 mandate: dict[str, Any], roots: list[str]) -> bool:
    """Validate the sandbox alias against both the assignment and its repo scope."""
    if value != "/work" and not value.startswith("/work/"):
        return False
    if mandate.get("tool_policy") != "worktree-write":
        return False
    parts = value[len("/work"):].lstrip("/").split("/")
    if ".." in parts:
        return False
    try:
        from core.services import agent_worktrees
        wt = agent_worktrees.get_for_assignment(
            owner_user_id=str(assignment.get("owner_user_id") or ""),
            assignment_id=str(assignment.get("assignment_id") or ""),
        )
        if not wt or wt.get("status") != "active" or wt.get("agent_id") != assignment.get("agent_id"):
            return False
        worktree, repo = str(wt.get("path") or ""), str(wt.get("repo_path") or "")
        if not os.path.isabs(worktree) or not os.path.isdir(worktree) or not os.path.isabs(repo):
            return False
        suffix = os.path.join(*parts)
        # Check both physical worktree confinement and the corresponding repo
        # path: neither a symlink nor a narrower mandate may be bypassed.
        candidate = os.path.join(repo, suffix)
        return (_path_inside_roots(os.path.join(worktree, suffix), [worktree])
                and _path_inside_roots(candidate, [repo])
                and _path_inside_roots(candidate, roots))
    except Exception:
        logger.warning("kunne ikke verificere agentens worktree-rod", exc_info=True)
        return False


def _mandate_verdict(*, mandate: dict[str, Any], assignment: dict[str, Any],
                      name: str, arguments: dict[str, Any]) -> tuple[str, str]:
    """Return (inside|child_exceeded|original_exceeded, mechanical reason)."""
    from core.runtime import db_agent_mandate
    from core.runtime.db_agent_mandate import MandateDelegationError, side_effect_exceeds
    from core.services import recursion_guard

    if str(assignment.get("target") or "") != str(mandate.get("target") or ""):
        return "original_exceeded", "assignmentets target matcher ikke mandatet"
    if str(mandate.get("revoked_at") or "").strip():
        return "child_exceeded", "mandatet er tilbagekaldt"
    mandate_id = str(mandate.get("mandate_id") or "").strip()
    if mandate_id:
        try:
            db_agent_mandate.verify_chain(mandate_id=mandate_id)
        except MandateDelegationError as exc:
            # A claimed mandate must exist in the authoritative chain. Tests
            # requiring an in-memory chain must supply an explicit test double.
            return "child_exceeded", str(exc)
    if name in _DELEGATION_TOOLS:
        used_children = db_agent_mandate.count_children(mandate_id=mandate_id) if mandate_id else 0
        allowed, _code, reason = recursion_guard.delegation_hop_allowed(
            remaining_depth=int(mandate.get("max_depth") or 0),
            used_fanout=used_children,
            max_fanout=int(mandate.get("max_fanout") or 0),
            requested_children=_requested_children(name, arguments),
        )
        if not allowed:
            return "child_exceeded", reason
    try:
        deadline = datetime.fromisoformat(str(mandate["deadline_at"]).replace("Z", "+00:00"))
        if deadline.tzinfo is None or datetime.now(UTC) > deadline:
            return "child_exceeded", "deadline er overskredet"
    except (KeyError, ValueError):  # corrupt durable mandate must fail closed into the human gate
        return "original_exceeded", "deadline kan ikke verificeres"
    effect = _effect_class(name, arguments)
    exceeds_original = side_effect_exceeds(effect, str(mandate.get("original_side_effect") or ""))
    if name not in set(mandate.get("allowed_tools") or []):
        return ("original_exceeded" if exceeds_original else "child_exceeded",
                f"{name} er ikke i tool-whitelisten")
    if side_effect_exceeds(effect, str(mandate.get("granted_side_effect") or "")):
        return ("original_exceeded" if exceeds_original else "child_exceeded",
                f"side-effect {effect} overstiger {mandate.get('granted_side_effect')}")
    roots = [str(r) for r in mandate.get("workspace_roots") or []]
    for key, value in arguments.items():
        if effect != "worktree-write" and key in _PATH_KEYS and isinstance(value, str):
            is_alias = (name in _WORKTREE_ALIAS_TOOLS and key == "path" and
                        mandate.get("tool_policy") == "worktree-write" and
                        (value == "/work" or value.startswith("/work/")))
            inside = (_worktree_read_inside_mandate(value, assignment, mandate, roots)
                      if is_alias else _path_inside_roots(value, roots))
            if not inside:
                return "child_exceeded", f"stien i {key} ligger uden for workspace-roden"
    return "inside", ""


def _parse(tc: dict) -> tuple[str, dict[str, Any]]:
    fn = tc.get("function") if isinstance(tc.get("function"), dict) else {}
    name = str(fn.get("name") or tc.get("name") or "")
    raw = fn.get("arguments")
    if isinstance(raw, str):
        try:
            raw = json.loads(raw) if raw.strip() else {}
        except ValueError:
            raw = {}
    return name, (raw if isinstance(raw, dict) else {})


def gate(*, agent: dict[str, Any], run_id: str, tc: dict[str, Any], resume_approval_id: str = "") -> str | None:
    """Se modulbeskrivelsen. ``resume_approval_id`` er den approval det parkerede kald venter paa."""
    name, args = _parse(tc)
    agent_id = str(agent.get("agent_id") or "")
    a = open_assignment_for_agent(agent_id)
    # A worker holding a fenced lease must never authorise against another
    # assignment selected for the same agent. Legacy callers have no scope.
    try:
        from core.runtime.db_agent_lease import current_lease
        lease = current_lease()
    except Exception:
        logger.warning("kunne ikke verificere agentens lease", exc_info=True)
        return _denied("agentens lease kunne ikke verificeres")
    if lease is not None and (
        not lease.get("current") or not a
        or str(lease.get("assignment_id") or "") != str(a.get("assignment_id") or "")
    ):
        return _denied("agentens lease matcher ikke det aktive assignment")
    if lease is not None:
        try:
            from core.runtime.db_agent_runtime import get_agent_run
            run = get_agent_run(run_id)
        except Exception:
            logger.warning("kunne ikke verificere agentens run", exc_info=True)
            return _denied("agentens run kunne ikke verificeres")
        if (not run or str(run.get("agent_id") or "") != agent_id
                or str(run.get("assignment_id") or "") != str(lease.get("assignment_id") or "")):
            return _denied("agentens run matcher ikke lease og assignment")
    if a is None:
        needed, _ = requires_approval(name, args)
        if not needed:
            return None
        if str(agent.get("owner_user_id") or "") not in ("", "legacy_unscoped"):
            # En BUNDET agent hvis assignment er afsluttet (f.eks. annulleret mens tråden stadig koerer) maa
            # ALDRIG udfoere en godkendelseskraevende handling uden vagt.
            return _denied("assignmentet er afsluttet")
        return None                                         # legacy-agent: uaendret adfaerd
    from core.runtime import db_agent_mandate

    mandate = db_agent_mandate.get(assignment_id=a["assignment_id"])
    if mandate is None and lease is not None and name in _FILE_WRITE_TOOLS:
        # Fraværende mandat må ikke blive til «ingen grænse» for en fenced worker's filskrivning.
        return _mandate_denied("mandat mangler for assignmentet", name=name,
                               assignment_id=a["assignment_id"])
    if mandate is not None:
        verdict, reason = _mandate_verdict(mandate=mandate, assignment=a, name=name, arguments=args)
        if verdict == "inside":
            return None
        if verdict == "child_exceeded":
            return _mandate_denied(reason, name=name, assignment_id=a["assignment_id"])
        # Only an ORIGINAL-mandate exceedance is allowed to reach Bjørn below.
        needed, risk = True, _effect_class(name, args)
    else:
        needed, risk = requires_approval(name, args)
        if not needed:
            return None
    digest = appr.invocation_digest(tool_name=name, arguments=args, target=a["target"],
                                    assignment_id=a["assignment_id"])
    tc_id = str(tc.get("id") or "")
    if resume_approval_id:
        r = appr.get(approval_id=resume_approval_id)
        if r is None or r["assignment_id"] != a["assignment_id"]:
            return _denied("approvalen findes ikke for dette assignment", resume_approval_id)
        if r["status"] == appr.APPROVED:
            if r["args_digest"] != digest:
                return _denied("argumenterne er aendret siden godkendelsen", r["approval_id"])
            if appr.consume(approval_id=r["approval_id"], digest=digest):
                return None
            return _denied("approvalen er allerede brugt eller udloebet", r["approval_id"])
        reason = {"denied": "afvist af brugeren", "expired": "godkendelsen udloeb uden svar",
                  "cancelled": "godkendelsen blev annulleret",
                  "consumed": "approvalen er allerede brugt"}.get(r["status"], f"approvalen er {r['status']}")
        return _denied(reason, r["approval_id"])
    try:
        r = appr.request(owner_user_id=a["owner_user_id"], origin_session_id=a["origin_session_id"],
                         assignment_id=a["assignment_id"], tool_name=name, arguments=args, run_id=run_id,
                         risk_class=risk or "write", requested_by="agent")
    except ContractError as exc:
        logger.info("approval kunne ikke oprettes for %s: %s", name, exc)
        return _denied("samme handling er allerede afvist" if exc.code == "POLICY_DENIED"
                       else f"kunne ikke anmode om godkendelse ({exc.code})")
    if r["status"] == appr.APPROVED and appr.consume(approval_id=r["approval_id"], digest=digest):
        return None
    try:
        from core.services.agent_approval_notify import on_requested
        on_requested(r)
    except Exception:
        logger.warning("kunne ikke notificere om approval %s", r["approval_id"], exc_info=True)
    raise ApprovalPending(r["approval_id"], tc_id)


def build_agent_approval_gate_surface() -> dict[str, Any]:
    """Mission Control-surface: hvad har gaten stoppet, og hvorfor blev noget afvist?

    READ-ONLY: `appr.*` gaar gennem `_conn()` som ENSURER tabellerne, saa
    surface'en laeser `agent_approvals` direkte efter at have set at den findes.
    Afvisningsgrunde er brugerens `decision_note` — dem ingen ellers kan se
    samlet.
    """
    policy = {"always_approve_tools": len(ALWAYS_APPROVE), "shell_tools": len(_SHELL_TOOLS)}
    base = {"mode": "agent-approval-gate"}
    try:
        from core.runtime.db import connect
        with connect() as conn:
            if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='agent_approvals'").fetchone() is None:
                return {**base, "active": False, "reason": "tabellen agent_approvals findes ikke endnu",
                        "signals": {"policy": policy}, "summary": "gaten har aldrig anmodet om en godkendelse"}
            by_status = dict(conn.execute("SELECT status, COUNT(*) FROM agent_approvals GROUP BY status").fetchall())
            by_risk = dict(conn.execute(
                "SELECT risk_class, COUNT(*) FROM agent_approvals GROUP BY risk_class").fetchall())
            top_tools = conn.execute(
                "SELECT tool_name, COUNT(*) FROM agent_approvals GROUP BY tool_name "
                "ORDER BY COUNT(*) DESC, tool_name LIMIT 5").fetchall()
            denied = conn.execute(
                "SELECT COALESCE(NULLIF(decision_note,''),'(ingen begrundelse)'), COUNT(*) "
                "FROM agent_approvals WHERE status='denied' GROUP BY 1 ORDER BY COUNT(*) DESC LIMIT 5").fetchall()
            oldest_pending = conn.execute(
                "SELECT MIN(created_at) FROM agent_approvals WHERE status='pending'").fetchone()[0]
            newest = conn.execute("SELECT MAX(created_at) FROM agent_approvals").fetchone()[0]
    except Exception as exc:  # surface skal melde aarsagen, ikke kaste ind i MC
        return {**base, "active": False,
                "reason": f"agent_approvals kunne ikke laeses: {type(exc).__name__}: {exc}"[:300],
                "signals": {"policy": policy}, "summary": "approval-lager ulaeseligt"}
    total = sum(int(v) for v in by_status.values())
    return {
        **base, "active": total > 0,
        **({} if total else {"reason": "agent_approvals er tom"}),
        "signals": {"total": total, "by_status": {k: int(v) for k, v in by_status.items()},
                    "by_risk_class": {k: int(v) for k, v in by_risk.items()},
                    "top_tools": [{"tool": str(r[0]), "count": int(r[1])} for r in top_tools],
                    "denied_reasons": [{"reason": str(r[0]), "count": int(r[1])} for r in denied],
                    "oldest_pending_at": oldest_pending, "newest_request_at": newest,
                    "policy": policy},
        "summary": (f"{total} anmodninger; {int(by_status.get('pending', 0))} venter, "
                    f"{int(by_status.get('denied', 0))} afvist, {int(by_status.get('expired', 0))} udløbet"),
    }
