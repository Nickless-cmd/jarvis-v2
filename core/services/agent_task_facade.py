"""The five-field model-facing Task facade over agent-contract-v1.

Everything that carries authority is derived from authenticated runtime state
and fixed profiles.  Prompt text never decides paths, tools, budget, target or
side-effect class.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
from datetime import UTC, datetime, timedelta
from typing import Any

from core.runtime.config import PROJECT_ROOT
from core.services import agent_budget
from core.services.agent_task_requirements import ufuldstaendige_vaerktoejer

logger = logging.getLogger(__name__)


_AGENT_ONLY_TOOLS = ("agent_note",)
# ``bash`` fjernes bevidst: den kører i containeren (eller på Bjørns maskine gennem
# operator-kanalen), ikke i agentens sandkasse. Målt 8/10-2026 valgte en kodeagent
# den usikre flade til at læse tre filer og udløste et godkendelses-kort for en `sed -n`.
_UDELADTE_TOOLS = frozenset({"bash"})
_READ_TYPES = frozenset({"researcher", "scout", "critic", "reviewer", "planner", "watcher"})
_WRITE_TYPES = frozenset({"executor", "builder", "coder", "code"})
_ROLE = {"scout": "researcher", "reviewer": "critic", "builder": "executor", "coder": "executor",
         "code": "executor"}

# Budgettet var en literal (12_000/8_000), og den passede ikke til virkeligheden.
# Maalt 10/11-2026 paa hele registret: 8 af 30 agenter siden 1/11 doede af
# `budget exhausted` — og en laesende agent der DOEDE brugte 32.962 tokens hvor en
# der LYKKEDES brugte 19.302. De doede var altsaa ikke daarligere; de var midt i
# mere arbejde, og hele koerslen var spildt. Median-forbruget for den laesende
# rolle er 12.961 — 62 % over det gamle loft paa 8.000, som aldrig har passet.
#
# Defaulten er nu p90 af det MAALTE forbrug pr. rolle, saa ni af ti koersler kan
# fuldfoere. Et loft der ikke rammes koster nul; et loft der rammes koster hele
# koerslen. Turn-loftet er uroert: nul fuldfoerte koersler har nogensinde ramt det.
_BUDGET_DEFAULT: dict[str, int] = {
    "researcher": 60_000,   # p90 maalt 57.403
    "critic": 16_000,       # p90 maalt 14.273
    # reviewer deler profil med critic (_ROLE), men ikke budget. Maalt 15/12-2026 paa
    # agent_registry.role='reviewer': 25 fuldfoerte assignments, p90 61.352 tokens
    # (alle forsoeg summeret); median over alle 76 med forbrug 67.859. En dom dede paa
    # 45.000 efter 59.008 tokens. 120.000 = det loft en kalder ellers maatte gaette.
    "reviewer": 120_000,
    "planner": 16_000,      # p90 maalt 12.792
    "watcher": 16_000,      # ingen maalinger — samme niveau som critic/planner
    "executor": 32_000,     # p90 maalt 27.745
}
#: Ukendt rolle: critic/planner-niveau — ikke det gamle 8.000, som ingen rolle passer i.
_BUDGET_FALLBACK = 16_000
#: Rollens default er et UDGANGSPUNKT, ikke et loft. En opgave maa tildeles mere
#: naar den kraever det — men kun af en kalder der selv har mandat og budget til
#: det, og aldrig af modellen selv (se `_budget_decision`).
_BUDGET_CEILING: dict[str, int] = {
    "researcher": 200_000,
    "critic": 120_000,
    "reviewer": 120_000,
    "planner": 120_000,
    "watcher": 120_000,
    "executor": 200_000,
}
#: Ukendt rolle: samme loft som critic/planner.
_BUDGET_CEILING_FALLBACK = 120_000


def _budget_decision(
    role: str, requested: int, *, parent_budget: agent_budget.BudgetSnapshot | None = None,
) -> dict[str, Any]:
    """De adskilte budgetlag — og det EFFEKTIVE budget, synligt foer dispatch.

    Maalt 8/12-2026: et oenske paa 90.000 blev klemt til rollens default uden
    spor, og en opgave der kunne vaere fuldfoert dode paa loftet. Rollens default
    er et UDGANGSPUNKT, ikke det autoritative maksimum — ellers kan en omfattende
    opgave aldrig bestilles, uanset hvor mange ressourcer der er tilbage.

    Lagene, i den raekkefoelge de klemmer:

    ``role_default``   rollens maalte p90 — udgangspunktet
    ``requested``      hvad opgaven bad om (0 = intet oenske)
    ``granted``        rolle-godkendt kandidat: oensket, klemt af rollens LOFT
    ``parent_budget``  typet, autoritativ kilde; aldrig en tvetydig nul-sentinel
    ``effective``      preview; reservationen fastlaegger den autoritative tildeling

    Et model-suppleret tal er kun en ANMODNING. Det kan ligge over defaulten,
    men bliver aldrig autoritet af den grund: kun den atomiske reservation fra
    parentens målte pulje gør kandidaten til en tildeling, og role_ceiling er
    det eneste rollelag der må klemme ønsket.
    """
    rolle = str(role or "").strip().lower()
    default = _BUDGET_DEFAULT.get(rolle, _BUDGET_FALLBACK)
    ceiling = _BUDGET_CEILING.get(rolle, _BUDGET_CEILING_FALLBACK)
    try:
        wanted = int(requested or 0)
    except (TypeError, ValueError):
        wanted = 0
    if wanted <= 0:
        granted = default
        lowered_by = None
    elif wanted < default:
        granted = wanted
        lowered_by = "caller"
    elif wanted > ceiling:
        granted = ceiling
        lowered_by = "role_ceiling"
    else:
        granted = wanted
        lowered_by = None

    effective = granted
    parent_data = parent_budget.as_dict() if parent_budget is not None else {
        "state": agent_budget.BudgetState.UNKNOWN.value,
        "allocated_tokens": None,
        "consumed_tokens": None,
        "reserved_tokens": 0,
        "remaining_tokens": None,
        "unlimited_authorized": False,
        "source": "none",
        "reason": "budgetkilden er endnu ikke læst",
    }
    if parent_budget is not None:
        if parent_budget.state is agent_budget.BudgetState.EXHAUSTED:
            effective = 0
            lowered_by = "parent_exhausted"
        elif (parent_budget.state is agent_budget.BudgetState.ALLOCATED
              and int(parent_budget.remaining_tokens or 0) < granted):
            effective = int(parent_budget.remaining_tokens or 0)
            lowered_by = "parent_remaining"

    return {
        "role": role,
        "role_default": default,
        "role_ceiling": ceiling,
        "requested": wanted,
        "granted": granted,
        "parent_budget": parent_data,
        "effective": effective,
        "authoritative_granted": None,
        "reservation_id": "",
        "lowered_by": lowered_by,
    }

def _kendte_vaerktoejer() -> frozenset[str]:
    """Runtime-registerets værktøjsnavne. Tomt sæt hvis det ikke kan læses: vagten
    tilføjer kun en afvisning, så et manglende register må ikke afvise noget nyt."""
    try:
        from core.tools.simple_tools import _TOOL_HANDLERS
        return frozenset(_TOOL_HANDLERS)
    except Exception:  # noqa: BLE001 — vagten er additiv; uden register afviser den intet
        logger.warning("agent_task_facade: værktøjsregisteret kunne ikke læses", exc_info=True)
        return frozenset()


def _vaerktoejer_for(policy: str) -> list[str]:
    """Agentens værktøjer = policyens sæt + agent-kun-værktøjerne.

    Sættet UDLEDES af ``tool_policy``; det er ikke en literal her. Målt 10/11-2026:
    facaden gav en executor tre værktøjer (wt_bash, wt_write_file, agent_note) mens
    dens egen ``tool_policy: "worktree-write"`` lovede elleve — den kunne ikke engang
    ``read_file`` og måtte catte gennem wt_bash. Samme fejlform som
    ``_TOOL_USING_ROLES``: en håndholdt kopi der påstår noget andet end beslutningen.

    En tom liste er farligere end en bred: en agent uden værktøjer finder på sit
    output (målt 23/7-2026). Kan policyen ikke læses, annoncerer vi intet nyt.
    """
    try:
        from core.services.agent_runtime_base import tools_for_policy
        navne = [n for n in tools_for_policy(policy) if n not in _UDELADTE_TOOLS]
    except Exception:  # noqa: BLE001 — en agent uden værktøjer hallucinerer
        logger.warning("agent_task_facade: kunne ikke læse policy %r", policy, exc_info=True)
        navne = []
    if not navne:
        return []
    return [*navne, *[t for t in _AGENT_ONLY_TOOLS if t not in navne]]


def _cli_providers() -> frozenset[str]:
    """De ruter der kører en ekstern CLI frem for Jarvis' egen værktøjsflade.

    Importeres lazy: ``agent_cli_backend`` rækker ind i worktree- og
    kontrakt-lagene, og facaden skal ikke trække hele den kæde ind ved import.
    """
    from core.services.agent_cli_backend import CLI_PROVIDERS

    return CLI_PROVIDERS


def _cli_rute(model: str) -> tuple[str, str] | None:
    """Ruten en modelstreng faktisk peger paa — gennem den autoritative resolver.

    (6/12-2026) Her stod foer ``str(model or "").strip() in _cli_providers()`` to
    steder. Den raa sammenligning afviste ``claude``, ``agy``, ``antigravity``,
    ``claude-cli/sonnet`` og ``codex-cli/gpt-5``, som ``parse_preference`` alle
    accepterer — saa facaden annoncerede ``wt_*`` for agenter der koerer i en
    ekstern CLI uden dem. Det er samme funktion som dispatch bruger, saa der ikke
    findes to svar paa hvad ruten er.
    """
    from core.services.agent_cli_backend import cli_route

    return cli_route(model)


def _annoncerede_vaerktoejer(policy: str, model: str, har_workspace: bool) -> list[str]:
    """Hvilke værktøjer facaden må LOVe agenten — på den rute den faktisk kører.

    ## Hvorfor listen ikke kan være policyen alene (målt 14/11-2026)

    ``_vaerktoejer_for("worktree-write")`` giver ``wt_bash`` og ``wt_write_file``,
    fordi det er hvad Jarvis' egen worker-rute monterer. Men CLI-ruterne har deres
    EGEN værktøjsflade: ``claude-cli`` kører med ``--tools Read,Glob,Grep,Edit,Write``
    og ``codex-cli`` med sin egen sandbox. Ingen af dem har ``wt_*``.

    To agenter blev sendt af sted med ``wt_bash`` på listen, ledte efter den, fandt
    den ikke — og afleverede kode uden at have kørt én test:
    ``asg-dc669ecaebd54825`` (claude-cli: «wt_bash findes ikke her») og
    ``asg-f32b7d7f86a940fc`` (codex-cli: nul testkald). Prisen var 40 minutters
    arbejde og en diff ingen havde prøvet.

    Listen her afgør både hvad der ANNONCERES for agenten og hvad der AFVISES ved
    dispatch, så et værktøj der ikke findes er en løgn med en målt pris. En kortere
    liste der taler sandt er hele pointen: opgaven skal afvises ved bestilling, ikke
    efter kørslen.
    """
    tools = _vaerktoejer_for(policy)
    if not har_workspace:
        tools = [t for t in tools if t in {"web_search", "web_fetch", "read_tool_result", "agent_note"}]
    if _cli_rute(model):
        tools = [t for t in tools if not t.startswith("wt_")]
        # CLI-ruten har sin EGEN værktøjsflade: `_cli_tools_for_policy` giver
        # Read,Glob,Grep,Bash (ingen WebSearch/WebFetch), og codex-cli kører
        # uden --search. At annoncere web_search/web_fetch er et løfte agenten
        # ikke kan indfri (målt 21/12-2026: to research-agenter afleverede
        # «ingen web-adgang»).
        tools = [t for t in tools if t not in {"web_search", "web_fetch"}]
    return tools


def _session_scope(owner: str, session: str) -> tuple[str, str]:
    from core.runtime.db import _ensure_chat_session_workspace_columns, connect

    sid = str(session or "").strip()
    if not sid:
        return "", ""
    with connect() as conn:
        _ensure_chat_session_workspace_columns(conn)
        row = conn.execute(
            "SELECT owner_user_id, workspace_kind, workspace_root FROM chat_sessions WHERE session_id=?",
            (sid,),
        ).fetchone()
    if row is None:
        # 21/12-2026 (side-885e46ef01): et wake-/initiativ-run kan baere en
        # logisk session-etiket (fx «chat») eller en ikke-persisteret silo uden
        # raekke i `chat_sessions`. Foer returnerede vi ('', ''), saa `derive()`
        # afviste hver executor med «executor kraever et lokalt repo-workspace
        # paa origin-sessionen».
        #
        # Samme begrundelse som tom-owner-fallbacken nedenfor: en
        # ikke-eksisterende session kan ikke paastaa et ejerskab. Det lemper
        # ikke skriveporten: en ukendt session maa aldrig give skriveret til en
        # fremmed maskine eller en anden brugers workspace, men server-repoet
        # (`PROJECT_ROOT`) er en runtime-kapabilitet (samme fallback som en
        # ejer-chat uden klient-workspace), og en executor skriver stadig kun i
        # sit eget isolerede git-worktree bag `has_repo`-tjekket og `_guard()`.
        logger.warning(
            "agent_task_facade: session %r har ingen raekke i chat_sessions "
            "(owner=%r) — falder tilbage til server-repo (%s)",
            sid, owner, PROJECT_ROOT,
        )
        return "repo", str(PROJECT_ROOT)
    session_owner = str(row["owner_user_id"] or "")
    # 26/10-2026: en TOM owner er ikke "en anden ejer". Maalt efter genstart:
    # `current_user_id()` er tom i runtime-processen (ContextVar saettes i API'ets
    # middleware, ikke i runtime-turen), saa `Task` afviste HVERT kald med
    # "sessionen tilhoerer en anden ejer" — ogsaa fra ejerens egen session.
    # En tom owner kan ikke paaSTAA et ejerskab, men den kan heller ikke goere
    # vaerktoejet ubrugeligt: sessionens ejer er den autentificerede sandhed.
    # En IKKE-tom owner der afviger fra sessionen afvises stadig — det er den
    # eneste vej vaernet skal lukke.
    # 24/12-2026: samme person bærer to former for sit ejerskab. Tool-konteksten
    # stempler Discord-id'et (1246415163603816499), mens chat_sessions-raekken
    # bærer den kanoniske principal (cec46ec0...). `inbox_binding` kanoniserer
    # allerede; facaden sammenlignede raat og afviste derfor HVERT Task-kald med
    # "sessionen tilhoerer en anden ejer" — maalt: tool.completed bar Discord-id'et
    # mens sessionens raekke bar principalen. Kanoniseringen er ikke en lempelse:
    # resolve_canonical_identity er fail-closed (None ved tvetydighed), og en
    # fremmed ejer kanoniserer til sig selv og afvises fortsat.
    if owner and session_owner:
        from core.services.routine_migration import resolve_canonical_identity

        if ((resolve_canonical_identity(owner) or owner)
                != (resolve_canonical_identity(session_owner) or session_owner)):
            raise ValueError("sessionen tilhoerer en anden ejer")
    kind, root = str(row["workspace_kind"] or ""), str(row["workspace_root"] or "")
    # Task er med vilje den samme dispatch-flade i chat og code. En almindelig
    # ejer-chat har intet klient-workspace, men Jarvis' eget server-repo er en
    # runtime-kapabilitet og maa ikke derfor blive til et tomt mandat: det gav
    # researcheren nul filvaerktoejer og afviste executoren. Et eksplicit
    # session-workspace vinder stadig; fallbacken gaetter aldrig ud fra prompten.
    if not kind and not root:
        return "repo", str(PROJECT_ROOT)
    # Desk may store the server root by its stable UI name. Resolve only the
    # repository name here; runtime-state/user-workspace roots are not code repos.
    if root == "repo":
        root = str(PROJECT_ROOT)
    return kind, root


def _narrow_side_effect(a: str, b: str) -> str:
    from core.runtime.db_agent_mandate import SIDE_EFFECT_LEVELS

    return a if SIDE_EFFECT_LEVELS.get(a, 99) <= SIDE_EFFECT_LEVELS.get(b, 99) else b


def _earlier_iso(a: str, b: str) -> str:
    da = datetime.fromisoformat(str(a).replace("Z", "+00:00"))
    db = datetime.fromisoformat(str(b).replace("Z", "+00:00"))
    return a if da <= db else b


def _resolve_parent_mandate(parent_agent_id: str, parent_mandate_id: str) -> dict[str, Any] | None:
    from core.runtime import db_agent_mandate

    explicit = str(parent_mandate_id or "").strip()
    if explicit:
        found = db_agent_mandate.get_by_mandate_id(mandate_id=explicit)
        if found is None:
            raise db_agent_mandate.MandateDelegationError(
                "MISSING_ANCESTOR", f"parent-mandat {explicit!r} findes ikke"
            )
        return found
    pid = str(parent_agent_id or "").strip()
    if not pid or pid == "jarvis":
        return None
    return db_agent_mandate.get_for_agent(agent_id=pid)


def derive(*, owner_user_id: str, origin_session_id: str, parent_run_id: str,
           parent_agent_id: str, description: str, prompt: str, subagent_type: str,
           model: str, run_in_background: bool, budget_tokens: int = 0,
           team_id: str = "", member_index: int = 0,
           guard_text: str | None = None,
           side_task_id: str = "",
           max_depth: int | None = None,
           max_fanout: int | None = None,
           parent_mandate_id: str = "",
           grant_id: str = "") -> dict[str, Any]:
    description, prompt = description.strip(), prompt.strip()
    kind = subagent_type.strip().lower()
    if not description or not prompt:
        raise ValueError("description og prompt er obligatoriske")
    if not kind:
        # Udledning maa kun NEDGRADERE. En udeladt type bliver den sikre side —
        # laeseretten — aldrig skrivning: skrivning kraever et bevidst valg,
        # praecis som never-escalate-kontrakten kraever. Anthropic loeser det
        # modsatte: deres udeladte type faar hele kataloget. Vi vaelger den anden
        # side af samme moent, fordi en agent der ikke kan skrive er harmloes.
        kind = "researcher"
    # 10/11-2026: typen er et NAVN, ikke en port. Foer kastede en ukendt type
    # ValueError, saa en opgave der hed «explore» eller «verification-cost» blev
    # afvist for sit navn — maalt: `explore`/`explorer` findes i agent_registry
    # men i ingen af listerne her. Navnet gaar nu videre som rollenavn; kun
    # laese/skrive-afgoerelsen er mekanisk, og den falder ALTID mod laeseret.
    # Et ukendt navn kan derfor aldrig give skriveret — kun et bevidst valg af
    # en skrivende type kan, praecis som never-escalate kraever.
    workspace_kind, workspace = _session_scope(owner_user_id, origin_session_id)
    workspace = os.path.realpath(workspace) if workspace else ""
    has_repo = bool(workspace and os.path.exists(os.path.join(workspace, ".git")))
    writes = kind in _WRITE_TYPES
    # 10/11-2026: `workstation` manglede i saettet, og det blokerede HVER executor startet
    # fra en Desk-session — maalt: sessionens workspace_kind er "workstation" med
    # workspace_root = serverens eget repo, saa `derive()` afviste med "executor kraever et
    # lokalt repo-workspace" selv om stien ER et git-repo. Rettelsen er ikke en lempelse:
    # `has_repo`-tjekket lige nedenfor er det der afgoer, og en member-workspace der peger
    # paa en anden maskine findes ikke paa serveren og afvises derfor stadig.
    if writes and (not workspace or workspace_kind.lower() not in
                   {"container", "local", "code", "repo", "git", "workstation"}):
        raise ValueError("executor kraever et lokalt repo-workspace paa origin-sessionen")
    if writes and not has_repo:
        # Worktrees have a .git file, but the facade starts from the session's source repository.
        raise ValueError("executorens workspace er ikke et git-repository")

    # Fixed, countable limits. Default (None, None) stays (0, 0) for full
    # backwards compatibility with existing mandates; explicit multi-hop
    # delegation is validated fail-closed via db_agent_mandate + recursion_guard.
    from core.runtime import db_agent_mandate
    from core.services.agent_runtime_base import MAX_SPAWN_DEPTH

    parent_mandate = _resolve_parent_mandate(parent_agent_id, parent_mandate_id)
    verified_grant: dict[str, Any] | None = None
    eff_grant_id = str(grant_id or (parent_mandate.get("grant_id") if parent_mandate else "") or "").strip()
    if parent_mandate is not None:
        db_agent_mandate.check_delegation(
            parent_mandate_id=parent_mandate["mandate_id"],
            requested_children=1,
            requested_max_depth=max_depth,
            requested_max_fanout=max_fanout,
        )
        eff_max_depth = 0 if max_depth is None else int(max_depth)
        eff_max_fanout = 0 if max_fanout is None else int(max_fanout)
        if (eff_max_depth > 0) != (eff_max_fanout > 0):
            raise db_agent_mandate.MandateDelegationError(
                "INVALID_DELEGATION_BOUNDS",
                "max_depth og max_fanout skal begge vaere 0 eller begge > 0",
            )
    else:
        eff_max_depth = 0 if max_depth is None else int(max_depth)
        eff_max_fanout = 0 if max_fanout is None else int(max_fanout)
        if eff_max_depth < 0 or eff_max_fanout < 0:
            raise db_agent_mandate.MandateDelegationError(
                "INVALID_DELEGATION_BOUNDS", "max_depth og max_fanout maa ikke vaere negative"
            )
        if (eff_max_depth > 0) != (eff_max_fanout > 0):
            raise db_agent_mandate.MandateDelegationError(
                "INVALID_DELEGATION_BOUNDS",
                "max_depth og max_fanout skal begge vaere 0 eller begge > 0",
            )
        if eff_max_depth > MAX_SPAWN_DEPTH:
            raise db_agent_mandate.MandateDelegationError(
                "MAX_DEPTH_EXCEEDED",
                f"max_depth ({eff_max_depth}) overstiger systemloftet ({MAX_SPAWN_DEPTH})",
            )

    if eff_grant_id:
        from core.services import nexus_delegated_authority as nexus_auth

        try:
            verified_grant = nexus_auth.verify_grant(
                grant_id=eff_grant_id,
                side_effect="worktree-write" if writes else "read",
            )
        except nexus_auth.DelegationError as exc:
            raise db_agent_mandate.MandateDelegationError(exc.code, str(exc)) from exc
        if eff_max_depth > 0 and not verified_grant["can_delegate"]:
            raise db_agent_mandate.MandateDelegationError(
                "DELEGATION_NOT_PERMITTED",
                "det tilknyttede Nexus-grant tillader ikke videre delegering",
            )
        if eff_max_depth > int(verified_grant["max_depth"]):
            raise db_agent_mandate.MandateDelegationError(
                "MAX_DEPTH_EXCEEDED",
                f"max_depth ({eff_max_depth}) overstiger Nexus-grantets loft ({verified_grant['max_depth']})",
            )
        if eff_max_fanout > int(verified_grant["max_fanout"]):
            raise db_agent_mandate.MandateDelegationError(
                "MAX_FANOUT_EXCEEDED",
                f"max_fanout ({eff_max_fanout}) overstiger Nexus-grantets loft ({verified_grant['max_fanout']})",
            )

    role = _ROLE.get(kind, kind)
    try:
        requested_budget_tokens = max(0, int(budget_tokens or 0))
    except (TypeError, ValueError):
        requested_budget_tokens = 0
    parent_budget = agent_budget.budget_snapshot(parent_agent_id, parent_run_id)
    # reviewer mappes til critic-profilen, men har sit eget budget (maalt behov ~4 runder).
    budget_rolle = kind if kind in _BUDGET_DEFAULT else role
    budget_beslutning = _budget_decision(budget_rolle, budget_tokens, parent_budget=parent_budget)
    budget_tokens = int(budget_beslutning["effective"])
    if parent_mandate is not None and budget_tokens > int(parent_mandate["budget_tokens"]):
        budget_tokens = int(parent_mandate["budget_tokens"])
        budget_beslutning["granted"] = min(int(budget_beslutning["granted"]), budget_tokens)
        budget_beslutning["effective"] = budget_tokens
        budget_beslutning["lowered_by"] = "parent_mandate"
    if (
        verified_grant is not None
        and int(verified_grant["effective_scope"]["budget_tokens"]) > 0
        and budget_tokens > int(verified_grant["effective_scope"]["budget_tokens"])
    ):
        budget_tokens = int(verified_grant["effective_scope"]["budget_tokens"])
        budget_beslutning["granted"] = min(int(budget_beslutning["granted"]), budget_tokens)
        budget_beslutning["effective"] = budget_tokens
        budget_beslutning["lowered_by"] = "delegated_grant"
    max_turns = 12 if writes else 8
    deadline = (datetime.now(UTC) + timedelta(minutes=45 if writes else 30)).isoformat()
    if parent_mandate is not None:
        deadline = _earlier_iso(deadline, str(parent_mandate["deadline_at"]))
    if verified_grant is not None:
        deadline = _earlier_iso(deadline, str(verified_grant["effective_scope"]["expires_at"]))
    tools = _annoncerede_vaerktoejer(
        "worktree-write" if writes else "read-only-runtime", model, bool(workspace))
    if eff_max_depth > 0 and eff_max_fanout > 0 and "Task" not in tools:
        tools = [*tools, "Task"]
    if parent_mandate is not None:
        parent_tool_set = set(parent_mandate.get("allowed_tools") or [])
        tools = [t for t in tools if t in parent_tool_set]
        if eff_max_depth == 0:
            tools = [t for t in tools if t != "Task"]
    if verified_grant is not None and verified_grant["effective_scope"]["allowed_tools"]:
        grant_tool_set = set(verified_grant["effective_scope"]["allowed_tools"])
        tools = [t for t in tools if t in grant_tool_set]
    mangler = ufuldstaendige_vaerktoejer(
        prompt if guard_text is None else guard_text, tools, _kendte_vaerktoejer())
    if mangler:
        # Afvis ved dispatch, ikke efter en kørsel: en agent kan ikke få et værktøj ud over sit
        # faste sæt, så opgaven ville blive accepteret, brænde tokens og fejle (4/11-2026).
        cli_note = (
            " CLI-ruten har sine egne værktøjer og ingen shell — bed den ikke køre kommandoer."
            if _cli_rute(model) else ""
        )
        raise ValueError(
            f"opgaven kraever {', '.join('`' + n + '`' for n in mangler)}, som en {kind} ikke har "
            f"(den faar kun: {', '.join(tools)}). Udfoer det selv i stedet for at delegere det"
            + cli_note
        )
    granted = "worktree-write" if writes else "read"
    original = "worktree-write" if has_repo else "read"
    workspace_roots = [workspace] if workspace else []
    if parent_mandate is not None:
        if db_agent_mandate.side_effect_exceeds(granted, str(parent_mandate["granted_side_effect"])):
            raise db_agent_mandate.MandateDelegationError(
                "MANDATE_SCOPE_EXCEEDED",
                f"kan ikke delegere {granted} under et parent-mandat med {parent_mandate['granted_side_effect']}",
            )
        original = _narrow_side_effect(original, str(parent_mandate["original_side_effect"]))
        parent_roots = list(parent_mandate.get("workspace_roots") or [])
        if parent_roots:
            if not workspace_roots:
                workspace_roots = parent_roots
            elif not db_agent_mandate._roots_are_subset(workspace_roots, parent_roots):
                raise db_agent_mandate.MandateDelegationError(
                    "MANDATE_SCOPE_EXCEEDED",
                    "workspace ligger uden for parent-mandatets workspace_roots",
                )
    if verified_grant is not None:
        grant_roots = list(verified_grant["effective_scope"]["workspace_roots"] or [])
        if grant_roots:
            if not workspace_roots:
                workspace_roots = grant_roots
            elif not db_agent_mandate._roots_are_subset(workspace_roots, grant_roots):
                raise db_agent_mandate.MandateDelegationError(
                    "MANDATE_SCOPE_EXCEEDED",
                    "workspace ligger uden for Nexus-grantets workspace_roots",
                )
        original = _narrow_side_effect(original, str(verified_grant["effective_scope"]["max_side_effect"]))
    canonical = {
        "owner": owner_user_id, "session": origin_session_id, "parent_run": parent_run_id,
        "parent_agent": parent_agent_id, "description": description, "prompt": prompt,
        "subagent_type": kind, "model": model.strip(), "background": bool(run_in_background),
    }
    # Team-felterne tilfoejes KUN naar de er sat. Laa de der ubetinget, fik hver
    # enkelt-agent en ny ``idem`` og dermed et nyt ``mandate_id`` — og enhver replay af
    # allerede accepteret arbejde ville braekke. Er ``team_id`` tom, er ``canonical``
    # byte-identisk med foer; det er bevist af en test der holder hashen som literal.
    if str(team_id or "").strip():
        canonical["team_id"] = str(team_id).strip()
        canonical["member_index"] = int(member_index)
    # Samme regel for side-opgaven: en gentagen dispatch paa samme post skal
    # ramme samme raekke i stedet for at starte en ny agent. Kun naar den er
    # sat — ellers er canonical byte-identisk med foer.
    if str(side_task_id or "").strip():
        canonical["side_task_id"] = str(side_task_id).strip()
    if eff_max_depth > 0 or eff_max_fanout > 0:
        canonical["max_depth"] = eff_max_depth
        canonical["max_fanout"] = eff_max_fanout
    if parent_mandate is not None:
        canonical["parent_mandate_id"] = parent_mandate["mandate_id"]
    if eff_grant_id:
        canonical["grant_id"] = eff_grant_id
    idem = "task-" + hashlib.sha256(json.dumps(canonical, sort_keys=True).encode()).hexdigest()[:32]
    mandate_id = "mnd-" + hashlib.sha256(idem.encode()).hexdigest()[:16]
    scoped_prompt = prompt
    # (2/12-2026) Mandatet baeres fra LAGERET, ikke fra kalderen. `prompt` indgaar
    # i `canonical` ovenfor, saa idempotens-noeglen er allerede beregnet — dette
    # beriger kun det der SENDES til agenten og flytter derfor ingen hash. En
    # gentagen dispatch paa samme post rammer samme raekke som foer.
    _sid = str(side_task_id or "").strip()
    if _sid:
        try:
            from core.services.side_tasks import fuldt_mandat
            _m = fuldt_mandat(_sid, sendt=prompt)
            scoped_prompt = str(_m.get("prompt") or prompt)
            if _m.get("note"):
                scoped_prompt += "\n\n" + str(_m["note"])
        except Exception:
            # En fejlet laesning maa ikke fjerne kalderens instruks.
            logger.warning("fuldt mandat kunne ikke hentes for %s", _sid, exc_info=True)
    if workspace:
        visible_root = "/work" if writes else workspace
        scoped_prompt += (f"\n\nRuntime boundary: your workspace root is {visible_root}. "
                          "Use absolute paths inside that root; paths outside it are mechanically rejected.")
    mandate_dict: dict[str, Any] = {
        "mandate_id": mandate_id, "owner_user_id": owner_user_id,
        "origin_session_id": origin_session_id, "parent_run_id": parent_run_id,
        "original_mandate_id": (
            str(parent_mandate["original_mandate_id"])
            if parent_mandate is not None else f"origin:{origin_session_id}"
        ),
        "target": "runtime-container",
        "workspace_roots": workspace_roots, "allowed_tools": tools,
        "tool_policy": "worktree-write" if writes else "read-only-runtime",
        "granted_side_effect": granted, "original_side_effect": original,
        "budget_tokens": budget_tokens, "max_turns": max_turns,
        "max_depth": eff_max_depth, "max_fanout": eff_max_fanout,
        "deadline_at": deadline, "expected_result": description,
        "return_address": f"agent-inbox:{owner_user_id}:{origin_session_id}:{parent_run_id}",
    }
    if parent_mandate is not None:
        mandate_dict.update({
            "parent_mandate_id": parent_mandate["mandate_id"],
            "root_mandate_id": str(parent_mandate.get("root_mandate_id") or parent_mandate["mandate_id"]),
            "depth": int(parent_mandate.get("depth") or 0) + 1,
            "authority_kind": "verified_delegated" if eff_grant_id else "delegated",
            "issuer_principal": str(parent_mandate.get("owner_user_id") or owner_user_id),
            "grant_id": eff_grant_id,
        })
    elif verified_grant is not None:
        mandate_dict.update({
            "parent_mandate_id": "",
            "root_mandate_id": mandate_id,
            "depth": 0,
            "authority_kind": str(verified_grant["authority_kind"]),
            "issuer_principal": str(verified_grant["issuer_principal"]),
            "grant_id": eff_grant_id,
        })
    return {
        "goal": scoped_prompt, "description": description, "role": role,
        "expected_result": description, "model": model.strip(), "writes": writes,
        # (6/12-2026) En modelstreng der peger paa en CLI-rute er et KRAV, ikke en
        # praeference. Uden dette faldt `claude-cli/sonnet` stille tilbage til
        # agent-puljen naar ruten blev afvist — maalt: det gemte valg viste
        # `hard: False` og `rejected: quota:tokenet blev afvist (HTTP 401)`, mens
        # kørslen landede paa copilot-premium/claude-sonnet-5. En E2E-test der tror
        # den maaler CLI'en maalte dermed en anden backend. Med kravet svarer
        # dispatch MODEL_UNAVAILABLE med aarsagen i stedet for at bytte ruten ud.
        "model_required": bool(_cli_rute(model)),
        "workspace": workspace if writes else "", "target": "runtime-container",
        "tool_policy": "worktree-write" if writes else "read-only-runtime",
        "allowed_tools": tools, "budget_tokens": budget_tokens, "max_turns": max_turns,
        "requested_budget_tokens": requested_budget_tokens,
        # Den effektive graense OG hvad der klemte den — synligt i assignmentet
        # foer execution, saa en nedjustering eller et loft ikke er usynligt.
        "budget_decision": budget_beslutning,
        "deadline_at": deadline, "idempotency_key": idem,
        "run_in_background": bool(run_in_background),
        "mandate": mandate_dict,
    }


def derive_team_id(*, owner_user_id: str, origin_session_id: str, parent_run_id: str,
                   description: str, prompt: str, team_name: str,
                   members: list[dict[str, Any]]) -> str:
    """Deterministisk ``team_id``, saa et gentaget ``Task(team=...)`` rammer den samme raekke.

    Ren funktion: ingen DB, ingen I/O — kan kaldes foer noget er dispatchet.
    """
    # Medlemmerne hashes i den bestilte raekkefoelge, ikke sorteret: ombyttede medlemmer er
    # en anden bestilling (et andet team), ikke en retry af den foerste.
    # Kun role+task indgaar, saa et senere tilfoejet felt ikke aendrer eksisterende id'er.
    canonical = {
        "owner_user_id": owner_user_id, "origin_session_id": origin_session_id,
        "parent_run_id": parent_run_id, "description": description, "prompt": prompt,
        "team_name": team_name,
        "members": [{"role": m.get("role"), "task": m.get("task")} for m in members],
    }
    return "team-" + hashlib.sha256(json.dumps(canonical, sort_keys=True).encode()).hexdigest()[:16]


def _member_type(team_type: str) -> str:
    """Et teammedlems type — spaerringen ligger paa KIND, ikke paa rollenavnet.

    Et medlem laeser det samme grundlag som de andre og skal vurdere det selvstaendigt.
    Skriveret er derfor ikke noget et medlem kan vaelge ved at kalde sig noget: de
    skrivende navne OG deres aliaser afvises, og et ukendt navn falder tilbage paa
    ``derive()``s egen regel — kun et bevidst valg af en skrivende type giver skriveret,
    og det valg findes ikke her.
    """
    kind = str(team_type or "").strip().lower() or "researcher"
    kind = _ROLE.get(kind, kind)
    if kind in _WRITE_TYPES:
        raise ValueError(f"et teammedlem maa ikke have skriveret (fik {kind!r})")
    return kind


def derive_team(*, owner_user_id: str, origin_session_id: str, parent_run_id: str,
                parent_agent_id: str, description: str, prompt: str, team: dict[str, Any],
                subagent_type: str = "", model: str = "", run_in_background: bool = True,
                budget_tokens: int = 0) -> list[dict[str, Any]]:
    """Udled en plan pr. teammedlem — al validering sker FOER den foerste dispatch.

    Et halvt team er vaerre end intet: naar medlemmerne er sendt afsted, kan de ikke
    traekkes tilbage uden at brænde deres budget. Derfor valideres hele bestillingen her,
    og ``derive_team_id`` kaldes foerst derefter.
    """
    # §7.2: en skrivende type paa HELE teamet er et forsoeg paa at give medlemmerne
    # skriveret ad bagdoeren. Den afvises her, ikke i adapteren.
    if str(subagent_type or "").strip():
        _member_type(subagent_type)
    spec = team if isinstance(team, dict) else {}
    name = str(spec.get("name") or "").strip()
    if not name:
        raise ValueError("team.name er obligatorisk og maa ikke vaere tomt")
    raw = spec.get("members")
    if not isinstance(raw, list):
        raise ValueError("team.members skal vaere en liste")
    if not 2 <= len(raw) <= 6:
        raise ValueError(f"et team skal have 2-6 medlemmer (fik {len(raw)})")
    members: list[dict[str, str]] = []
    for i, m in enumerate(raw):
        if not isinstance(m, dict):
            raise ValueError(f"team.members[{i}] skal vaere et objekt med role og task")
        role = str(m.get("role") or "").strip()
        task = str(m.get("task") or "").strip()
        # ``derive_team_id`` hasher role+task raat. Et manglende felt blev ``None``, og to
        # FORSKELLIGE bestillinger med huller kunne dermed kollidere til samme team_id — et
        # retry ville ramme den forkerte raekke. Derfor afvises hullet her, foer hashen.
        if not role or not task:
            raise ValueError(f"team.members[{i}] mangler role eller task")
        members.append({"role": role, "task": task})
    if len({m["task"] for m in members}) != len(members):
        raise ValueError("to medlemmer har samme task — det er ét svar talt flere gange")
    parent_mandate = _resolve_parent_mandate(parent_agent_id, "")
    if parent_mandate is not None:
        from core.runtime import db_agent_mandate

        db_agent_mandate.check_delegation(
            parent_mandate_id=parent_mandate["mandate_id"],
            requested_children=len(members),
        )
    team_id = derive_team_id(
        owner_user_id=owner_user_id, origin_session_id=origin_session_id,
        parent_run_id=parent_run_id, description=description, prompt=prompt,
        team_name=name, members=members)
    plans: list[dict[str, Any]] = []
    for index, m in enumerate(members):
        plan = derive(
            owner_user_id=owner_user_id, origin_session_id=origin_session_id,
            parent_run_id=parent_run_id, parent_agent_id=parent_agent_id,
            description=description, prompt=f"{prompt}\n\nDin opgave i teamet: {m['task']}",
            subagent_type=_member_type(m["role"]), model=model,
            run_in_background=run_in_background, budget_tokens=budget_tokens,
            team_id=team_id, member_index=index)
        plan["team_id"] = team_id          # baeres til execute_team og fjernes foer dispatch
        plans.append(plan)
    return plans


def _reserve_plan(
    plan: dict[str, Any], *, parent_agent_id: str, parent_run_id: str,
) -> dict[str, Any] | None:
    """Turn a role-bounded request into an authoritative atomic allocation."""
    decision = dict(plan.get("budget_decision") or {})
    reserved = agent_budget.reserve(
        parent_agent_id=parent_agent_id,
        parent_run_id=parent_run_id,
        reservation_id=str(plan["idempotency_key"]),
        requested_tokens=int(decision.get("granted") or plan.get("budget_tokens") or 0),
        decision=decision,
    )
    if not reserved.get("accepted"):
        budget = dict(reserved.get("budget") or {})
        state = str(budget.get("state") or agent_budget.BudgetState.UNKNOWN.value)
        logger.info(
            "agentbudget afvist FOER dispatch: reservation=%s state=%s reason=%s",
            plan.get("idempotency_key"), state, reserved.get("reason"),
        )
        return {
            "status": "error",
            "code": "BUDGET_EXHAUSTED" if state == "exhausted" else "BUDGET_UNKNOWN",
            "error": str(reserved.get("reason") or "agentbudget kunne ikke reserveres"),
            "error_phase": "admission",
            "budget": budget,
        }

    granted = int(reserved["granted_tokens"])
    if granted < int(decision.get("granted") or granted):
        decision["lowered_by"] = "parent_remaining"
    decision.update({
        "effective": granted,
        "authoritative_granted": granted,
        "reservation_id": str(reserved["reservation_id"]),
        "reservation_reason": str(reserved.get("reason") or ""),
        "reservation_replayed": bool(reserved.get("replayed")),
        "parent_budget": dict(reserved.get("budget_before") or decision.get("parent_budget") or {}),
    })
    plan["budget_tokens"] = granted
    plan["budget_decision"] = decision
    plan["mandate"]["budget_tokens"] = granted
    logger.info(
        "agentbudget besluttet FOER dispatch: reservation=%s requested=%s granted=%s reason=%s",
        decision["reservation_id"], decision.get("requested"), granted,
        decision["reservation_reason"],
    )
    return None


def _release_plans(plans: list[dict[str, Any]]) -> None:
    for plan in plans:
        reservation_id = str((plan.get("budget_decision") or {}).get("reservation_id") or "")
        if reservation_id and not bool((plan.get("budget_decision") or {}).get("reservation_replayed")):
            agent_budget.release(reservation_id)


def execute_team(**fields: Any) -> dict[str, Any]:
    """Dispatch et helt team — eller intet.

    Samme regel som ``convene()``: er der ikke plads til alle, afbrydes de der allerede
    er sendt afsted. Ellers ville et halvt team fortsætte uden ejer, og de svar der kom
    tilbage ville se ud som et helt teams.
    """
    from core.services import agent_contract_service as service
    from core.services import agent_council

    try:
        plans = derive_team(**fields)
    except ValueError as exc:  # valideringen FOER dispatch er svaret, ikke en fejl at logge
        code = str(getattr(exc, "code", "") or "INVALID_SCOPE")
        return service._err(code, str(exc))
    reserved_plans: list[dict[str, Any]] = []
    try:
        for plan in plans:
            refusal = _reserve_plan(
                plan,
                parent_agent_id=fields["parent_agent_id"],
                parent_run_id=fields["parent_run_id"],
            )
            if refusal is not None:
                _release_plans(reserved_plans)
                return refusal
            reserved_plans.append(plan)
        team_id = str(plans[0].get("team_id") or "") if plans else ""
        spec = fields["team"]
        out = agent_council.convene(
            owner_user_id=fields["owner_user_id"], origin_session_id=fields["origin_session_id"],
            parent_run_id=fields["parent_run_id"], parent_agent_id=fields["parent_agent_id"],
            topic=fields["description"], facts=fields["prompt"], members=spec["members"],
            budget_tokens=fields.get("budget_tokens", 0), idempotency_key=team_id,
            derived_plans=plans)
    except BaseException:
        _release_plans(reserved_plans)
        raise
    if out.get("status") != "accepted" or out.get("replayed"):
        _release_plans(plans)
    return {**out, "team_id": team_id}


def execute(**fields: Any) -> dict[str, Any]:
    from core.services import agent_contract_service as service

    # Side-opgaven laeses fra bestillingen, ikke fra planen: den er ikke en
    # autoritet dispatch skal kende, kun en kobling der skal sættes bagefter.
    side_task_id = str(fields.get("side_task_id") or "").strip()
    try:
        plan = derive(**fields)
    except ValueError as exc:  # facade validation is translated to the contract's stable error shape
        code = str(getattr(exc, "code", "") or "INVALID_SCOPE")
        return service._err(code, str(exc))
    refusal = _reserve_plan(
        plan,
        parent_agent_id=fields["parent_agent_id"],
        parent_run_id=fields["parent_run_id"],
    )
    if refusal is not None:
        return refusal
    mandate = plan.pop("mandate")
    background = bool(plan.pop("run_in_background"))
    try:
        result = service.dispatch_agent(
            owner_user_id=fields["owner_user_id"], origin_session_id=fields["origin_session_id"],
            parent_run_id=fields["parent_run_id"], parent_agent_id=fields["parent_agent_id"],
            mandate=mandate, **plan,
        )
    except BaseException:
        _release_plans([plan])
        raise
    if result.get("status") != "accepted":
        _release_plans([plan])
    else:
        reservation = str((plan.get("budget_decision") or {}).get("reservation_id") or "")
        if reservation:
            agent_budget.bind(reservation, str(result.get("assignment_id") or ""))
    # Koblingen sættes FØR den tidlige retur, så også baggrundskørsler binder
    # opgaven. Fejler den, er det en log-linje — ikke en grund til at afvise et
    # allerede accepteret assignment.
    if side_task_id and result.get("status") == "accepted":
        try:
            from core.services.side_tasks import kobl_agent
            kobl_agent(
                side_task_id,
                agent_id=str(result.get("agent_id") or ""),
                assignment_id=str(result.get("assignment_id") or ""),
                run_id=str(result.get("run_id") or ""),
            )
        except Exception:
            logger.warning("side-opgaven %s kunne ikke kobles til assignmentet",
                           side_task_id, exc_info=True)
    if background or result.get("status") != "accepted":
        return result
    waited = service.wait_agents(
        owner_user_id=fields["owner_user_id"], origin_session_id=fields["origin_session_id"],
        assignment_ids=[result["assignment_id"]], timeout_seconds=120, include_output=True,
        parent_run_id=fields["parent_run_id"], wake_if_run_ends=True,
    )
    return {**result, "foreground": waited}
