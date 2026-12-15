"""Agent runtime — shared foundation (imports, constants, role templates, helpers).

Split out of ``agent_runtime`` (behavior-preserving). This is the foundation
layer every other agent_runtime submodule imports from: stdlib + runtime
imports, spawn/budget limits, the reversible ``agent_tools_enabled`` flag,
the tool-execution loop, role templates, and small pure helpers.

Re-exported via ``core.services.agent_runtime`` for backward compatibility.
"""

from __future__ import annotations

import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from core.services.dispatch_envelope import build_envelope
from core.services.dispatch_status import DispatchStatus

logger = logging.getLogger(__name__)

# ── Spawn / budget limits ──────────────────────────────────────────────
MAX_CONCURRENT_AGENTS = 12
MAX_SWARM_WORKERS = 8
MAX_SPAWN_DEPTH = 4  # max recursive spawn chain length
MAX_COUNCIL_MEMBERS = 6
MAX_OFFSPRING_DEPTH = 3
MAX_AGENT_TURNS = 20         # default max turns per agent lifetime
RETRY_BASE_SECONDS = 60      # doubles per failure, capped at 1 h

from core.eventbus.bus import event_bus
from core.services.cheap_provider_runtime import cheap_lane_status_surface
from core.services.non_visible_lane_execution import execute_cheap_lane, execute_with_role_or_fallback

from core.runtime.db import (
    add_council_member,
    create_agent_schedule,
    create_agent_message,
    create_agent_registry_entry,
    create_agent_run,
    create_council_session,
    get_agent_registry_entry,
    get_agent_run,
    get_council_session,
    list_agent_messages,
    list_agent_registry_entries,
    list_agent_runs,
    list_agent_schedules,
    list_agent_tool_calls,
    list_council_sessions,
    list_council_members,
    persisted_usage,
    update_agent_schedule,
    update_council_session,
    update_council_member,
    update_agent_registry_entry,
    update_agent_run,
)


def _facade():
    """Return the facade module so monkeypatch-through-facade is honored.

    Symbols patched in tests via ``monkeypatch.setattr(agent_runtime, ...)``
    (notably ``execute_with_role_or_fallback``) are resolved through this
    accessor so the patch is seen across the module split
    (behavior-preserving).
    """
    import core.services.agent_runtime as _m

    return _m


# Roles that need to invoke tools (read_file, search, bash, verify, etc).
# Routing them to providers without tool-call support (ollamafreeapi) results
# in hallucinated tool-output prose. These roles must use providers that
# support OpenAI-compatible tool calling.
#
# 10/11-2026: listen var en HÅNDHOLDT kopi af en beslutning der allerede stod i
# `AGENT_ROLE_TEMPLATES[...]["default_tool_policy"]`, og de to var drevet fra
# hinanden: `synthesizer` og `devils_advocate` stod her som værktøjs-brugere
# med policy `"none"` — altså nul værktøjer. Det er samme fejlform som
# `critic`-fejlen samme dag, et lag længere inde: to lister, én beslutning.
# Nu udledes den af policyen, så der er ÉN sandhed. `_role_needs_tools` er
# stadig den funktion kalderne bruger — den læser bare templaten i stedet for
# en kopi. En rolle uden template (fri tekst) arver `researcher`-bunden, så
# svaret følger den template den faktisk kører på.
def _role_needs_tools(role: str) -> bool:
    template = AGENT_ROLE_TEMPLATES.get(str(role or ""))
    if template is None:
        template = AGENT_ROLE_TEMPLATES["researcher"]
    return bool(tools_for_policy(str(template.get("default_tool_policy") or "")))


def _tool_using_roles() -> frozenset[str]:
    """Rollerne der faktisk får værktøjer — udledt, ikke håndholdt."""
    return frozenset(r for r in AGENT_ROLE_TEMPLATES if _role_needs_tools(r))


# ── Axis 3: agent tool EXECUTION (guarded behind a reversible flag) ─────────
# The flag gates whether a sub-agent's ``allowed_tools`` actually reach the
# model AND whether returned tool calls are executed against the world. When
# OFF (default) agents remain text-only exactly as before. When ON they get
# hands — every tool call still passes through ``execute_tool`` which enforces
# role/scope + approval gates, so an agent can never bypass approvals for
# risky actions.
AGENT_TOOLS_FLAG_KEY = "agent_tools_enabled"
# 27/10-2026: haevet 8 -> 20. MAALT paa en rigtig opgave (asg-c3865f7a047649a4,
# "ikon + klikbare side-opgave-referencer"): seks filer at laese, aendringer i
# fem af dem og tre vitest-koersler. Agenten brugte 4 af de 8 runder og gav selv
# op med en aerlig "jeg naaede det ikke"-syntese — rundebudgettet bandt ALDRIG
# (4/8), saa tallet var ikke det der fejlede den kørsel. Men 8 er for lavt til en
# fler-fils-opgave: en agent der FAKTISK proever at naa igennem rammer loftet
# midt i skrivningen og faar en syntese i stedet for en leverance. 20 runder
# daekker laes-og-skriv-passet med plads til en retry. Det separate `max_turns`
# (12 for skrivende agenter, agent_task_facade.py:87) er antal TURNS — hele
# koersler — ikke vaerktoejsrunder, og blev maalt til 0/12: den bandt heller ikke.
#
# 27/10-2026, anden maaling: haevet 20 -> 60. Samme opgave igen
# (asg-876fa702ed2f4a2b): agenten brugte 20 af 20 runder og naaede ALDRIG at
# skrive — 19 kald, alle `wt_bash`, alle laesninger, diff 0 bytes, sidste ord
# "nu tjekker jeg ...test.tsx". Mere budget gav mere REKOGNOSCERING, ikke mere
# leverance. 60 er ikke maalt som tilstraekkeligt; det er valgt saa laesepasset
# (ca. 10 filer + greps) ikke alene kan spise budgettet, og saa et faktisk
# skrive-forsoeg kan naa at fejle og blive rettet inden for samme koersel.
# Bemaerk: én runde = ÉN shell-kommando, ikke én fil. Det er den enhed
# budgettet er udtrykt i, og den er nem at undervurdere naar man skriver mandatet.
_AGENT_TOOL_LOOP_MAX_ROUNDS = 60  # tool round-trips per agent turn

# Final user turn shown when the round budget is exhausted mid-tool-use, so the
# agent turns its research into a real answer instead of being cut off with an
# empty/preamble result (mirrors the jarvis-code client dispatch fix).
_AGENT_SYNTHESIS_DIRECTIVE = (
    "[TOOL-RUNDER OPBRUGT] Du har brugt dine værktøjs-runder. Giv NU dit endelige "
    "svar udelukkende baseret på det du allerede har fundet og lavet — opsummér "
    "resultatet konkret og brugbart. Kald IKKE flere værktøjer. "
    # 27/10-2026: dæknings-kontrakten skal med HER, ikke kun i `_answers_directive`.
    # Maalt paa `asg-8c08c689239f4ff8` (run-18c079a314b24e14): agenten brugte alle 8
    # værktøjs-runder, syntese-kaldet fyrede — men dette direktiv naevnte ikke DÆKNING,
    # saa det afsluttende svar blev skrevet uden linjen. Kontrakten stod i system-prompten
    # og blev alligevel ikke fulgt, fordi den afsluttende ordre er det der vejer tungest.
    # Uden linjen faldt taellingen tilbage paa heuristikken og sagde 3 hvor det sande
    # tal var 2 (agenten svarede faktisk paa spoergsmaal 3).
    "Er opgaven nummererede spørgsmål, slut af med ÉN linje: "
    "'DÆKNING: <de numre du faktisk besvarede>' — kun dem du reelt kunne verificere. "
    "Kunne du ikke besvare et spørgsmål, er det IKKE besvaret; skriv 'DÆKNING: ingen' "
    "hvis du ikke besvarede nogen."
)


def agent_tools_enabled() -> bool:
    """Read the reversible ``agent_tools_enabled`` runtime-state flag.

    DEFAULT OFF. Self-safe: any read error → False (agents stay handless).
    """
    try:
        # get_runtime_state_bool (not bool(...)): a value stored as the string
        # "off" must read False. bool("off") is True — that trap left dispatch
        # reading ON while stored "off" (2026-07-14 incident).
        from core.runtime.db_core import get_runtime_state_bool
        return get_runtime_state_bool(AGENT_TOOLS_FLAG_KEY, False)
    except Exception:
        return False


def set_agent_tools_enabled(enabled: bool, *, role: str = "") -> bool:
    """Flip the ``agent_tools_enabled`` flag. Returns the CURRENT value.

    Owner-gated (Fase 2 Task 3): flipping to True requires ``role == "owner"``
    — enabling agent autonomy is an owner-only server-side decision (§6). A
    non-owner call to enable is a no-op returning the flag's current value
    unchanged. Flipping to False (disabling) is always allowed from any
    role — de-escalation never needs a gate. Reading
    (``agent_tools_enabled()``) is unaffected (default OFF, self-safe).
    """
    if enabled and role != "owner":
        return agent_tools_enabled()
    try:
        from core.runtime.db_core import set_runtime_state_value
        set_runtime_state_value(AGENT_TOOLS_FLAG_KEY, bool(enabled))
    except Exception:
        pass
    return bool(enabled)


def _build_agent_tools_payload(
    allowed_tools: list[str] | None, *, ceiling: list[str] | None = None,
) -> list[dict]:
    """Build an OpenAI-compat tools array from an agent's allowed_tools.

    Reuses the SAME catalog the visible lane draws from
    (``get_tool_definitions``) so agents and Jarvis share one source of
    truth for tool schemas. Only the tools an agent is explicitly allowed
    are exposed; an empty/blank allowlist yields no tools (text-only).

    ``ceiling`` (Fase 2 Task 3): belt-and-suspenders filter — when given, the
    final tool set is ``allowed_tools`` intersected with ``ceiling``, so a
    child agent can never present a tool schema outside both its own
    allowlist AND its parent's ceiling, even if a caller forgets to
    intersect upstream. ``None`` = no additional restriction (root agents).
    Self-safe: returns [] on any error.
    """
    names = {str(t).strip() for t in (allowed_tools or []) if str(t).strip()}
    if ceiling is not None:
        ceiling_names = {str(t).strip() for t in ceiling if str(t).strip()}
        names = names & ceiling_names
    if not names:
        return []
    try:
        from core.tools.simple_tools import get_tool_definitions
        catalog = get_tool_definitions()
    except Exception:
        return []
    out: list[dict] = []
    # Agent-kun-vaerktoejer (findes ikke i Jarvis' katalog): kun de navne agentens allowlist nævner.
    from core.tools.agent_memory_tools import MEMORY_TOOL_DEFINITIONS
    from core.tools.agent_worktree_tools import WT_TOOL_DEFINITIONS
    catalog = [*(catalog or []), *[d for d in (*WT_TOOL_DEFINITIONS, *MEMORY_TOOL_DEFINITIONS)
                                    if d["function"]["name"] in names]]
    for tool in catalog or []:
        if not isinstance(tool, dict):
            continue
        fn = tool.get("function") if isinstance(tool.get("function"), dict) else {}
        tool_name = str(fn.get("name") or tool.get("name") or "").strip()
        if tool_name and tool_name in names:
            out.append(tool)
    return out


#: Argument-noegler der baerer en sti i fil- og shell-vaerktoejerne.
_PATH_ARG_KEYS = ("path", "cwd", "file_path", "directory", "pattern", "glob")

#: Vaerktoejerne der SELV lever inde i bwrap-sandkassen, hvor ``/work`` er sand.
_SANDBOX_TOOL_NAMES = frozenset({"wt_bash", "wt_write_file"})

#: Native vaerktoejer der laeser/skriver filer under ``/work`` og derfor aabner via
#: ``core.tools.confined_open`` (descriptor-relativt) naar worktree'et er verificeret.
_CONFINED_TOOL_NAMES = frozenset({"read_file", "find_files", "search", "write_file", "edit_file"})


def _worktree_path_for_agent(agent_id: str) -> str:
    """Agentens faktiske worktree-sti, eller ``""`` hvis den ikke har et."""
    try:
        from core.runtime import db_agent_contract as c
        from core.services import agent_worktrees as wtm
        a = c.open_assignment_for_agent(agent_id)
        if a is None:
            return ""
        wt = wtm.get_for_assignment(owner_user_id=a["owner_user_id"],
                                    assignment_id=a["assignment_id"])
        own = str((wt or {}).get("path") or "")
        if own:
            return own
        # En reviewer har intet eget worktree; dens `/work` er builderens bevarede
        # worktree (side-4544bc4a20), så fil-værktøjerne finder koden uden `find /`.
        from core.services.agent_cli_backend import reviewed_worktree
        return reviewed_worktree(str(a["assignment_id"]), str(a["owner_user_id"]))
    except Exception:                     # et opslag der fejler maa ikke vaelte kaldet
        return ""


def _map_work_root(arguments: dict[str, Any], worktree_path: str) -> None:
    """Oversaet ``/work/...`` til worktree'ens virkelige sti, in-place.

    ``/work`` er bwrap-sandkassens mount-punkt (``agent_worktree_exec``), og
    ``wt_bash``/``wt_write_file`` lever der. Fil-vaerktoejerne goer IKKE — de
    laeser paa vaerten, hvor stien ikke findes. Maalt 10/12-2026: syv agenter i
    traek brændte deres budget paa ``cat``/``sed`` gennem ``wt_bash``, fordi
    ``read_file('/work/...')`` svarede «File not found», selv om prompten lovede
    at absolutte stier under /work virker (``agent_task_facade``:536). Denne
    funktion indfrier det loefte frem for at omformulere det.
    """
    if not worktree_path:
        return
    root = worktree_path.rstrip("/")
    for key in _PATH_ARG_KEYS:
        value = arguments.get(key)
        if not isinstance(value, str) or not value.startswith("/work"):
            continue
        rest = value[len("/work"):]
        if rest and not rest.startswith("/"):
            continue                      # «/workshop» er ikke «/work»
        arguments[key] = root + rest


def _execute_agent_tool_call(tool_call: dict, *, agent_id: str) -> str:
    """Execute one model-issued tool call through the guarded dispatcher.

    Routes through ``execute_tool`` so role/scope + approval gates apply —
    an agent cannot bypass the approval path for risky actions. Returns a
    string tool-result to feed back to the model. Self-safe: never raises.
    """
    fn = tool_call.get("function") if isinstance(tool_call.get("function"), dict) else {}
    name = str(fn.get("name") or "").strip()
    raw_args = fn.get("arguments")
    if isinstance(raw_args, str):
        try:
            arguments = json.loads(raw_args) if raw_args.strip() else {}
        except Exception:
            arguments = {}
    elif isinstance(raw_args, dict):
        arguments = dict(raw_args)
    else:
        arguments = {}
    # Subagentens model skriver argumenterne selv; `_runtime_*` stemples kun af
    # runtime nedenfor. Se runtime_argumenter.
    from core.tools.runtime_argumenter import uden_runtime_noegler
    arguments = uden_runtime_noegler(arguments)
    if not name:
        return json.dumps({"status": "error", "error": "missing tool name"})
    from core.runtime.db_agent_lease import scope_is_current
    if not scope_is_current():
        # Workerens lease er udloebet eller overtaget: intet nyt vaerktoejskald (§9).
        return json.dumps({"status": "error", "code": "LEASE_LOST",
                           "error": "workerens lease er ikke laengere gaeldende"})
    agent: dict[str, Any] = {}
    try:
        agent = get_agent_registry_entry(agent_id) or {}
        context = json.loads(str(agent.get("context_json") or "{}"))
    except Exception:
        context = {}
    if context.get("execution_target") == "workstation":
        if context.get("user_id"):
            arguments["_runtime_user_id"] = str(context["user_id"])
        if context.get("session_id"):
            arguments["_runtime_session_id"] = str(context["session_id"])
        if context.get("workspace_root"):
            arguments["_operator_workspace_root"] = str(context["workspace_root"])
    # A child may dispatch its own child. Stamp its identity and provenance from
    # the fenced assignment, never from model-supplied tool arguments.
    from core.runtime.db_agent_lease import current_assignment_id, current_lease
    try:
        lease = current_lease()
        scoped_assignment = current_assignment_id()
    except Exception:
        logger.warning("kunne ikke verificere workerens lease", exc_info=True)
        return json.dumps({"status": "error", "code": "LEASE_LOST",
                           "error": "workerens lease kunne ikke verificeres"})
    if lease is not None and (not lease.get("current") or not scoped_assignment
                              or scoped_assignment != str(lease.get("assignment_id") or "")):
        return json.dumps({"status": "error", "code": "LEASE_LOST",
                           "error": "workerens lease er ikke laengere gaeldende"})
    if scoped_assignment:
        from core.runtime.db_agent_contract import _conn
        row = _conn().execute(
            "SELECT assignment_id, owner_user_id, origin_session_id FROM agent_assignments "
            "WHERE assignment_id=? AND agent_id=?", (scoped_assignment, agent_id)).fetchone()
        if row is None:
            return json.dumps({"status": "error", "code": "INVALID_SCOPE",
                               "error": "worker assignment mismatch"})
        arguments["_runtime_user_id"] = str(row["owner_user_id"])
        arguments["_runtime_session_id"] = str(row["origin_session_id"])
        run = _conn().execute(
            "SELECT run_id FROM agent_runs WHERE assignment_id=? "
            "ORDER BY attempt_no DESC, created_at DESC LIMIT 1",
            (scoped_assignment,)).fetchone()
        if run is None:
            return json.dumps({"status": "error", "code": "INVALID_SCOPE",
                               "error": "worker run missing"})
        arguments["_runtime_turn_id"] = str(run["run_id"])
    # Serverens egen identitet for kaldet. Et `_runtime_agent_id` modellen selv har skrevet fjernes ALTID;
    # kun de agentbundne vaerktoejer faar den rigtige sat ind.
    arguments.pop("_runtime_agent_id", None)
    if name in ("wt_bash", "wt_write_file", "agent_note") or (
        scoped_assignment and name in ("dispatch_agent", "spawn_agent_task", "followup_agent",
                                       "send_message_to_agent", "list_agents", "wait_agents",
                                       "interrupt_agent", "close_agent")):
        arguments["_runtime_agent_id"] = agent_id
    # Fil-vaerktoejerne koerer paa vaerten, hvor `/work` ikke findes; kun
    # sandkasse-vaerktoejerne har den sti. Se `_map_work_root`.
    if name not in _SANDBOX_TOOL_NAMES:
        if scoped_assignment:
            aliases = any(isinstance(arguments.get(key), str) and
                          (arguments[key] == "/work" or arguments[key].startswith("/work/"))
                          for key in _PATH_ARG_KEYS)
            if aliases:
                try:
                    from core.services import agent_worktrees
                    wt = agent_worktrees.get_for_assignment(
                        owner_user_id=str(row["owner_user_id"]), assignment_id=scoped_assignment)
                    path = str((wt or {}).get("path") or "")
                    if (not wt or wt.get("status") != "active" or wt.get("agent_id") != agent_id
                            or wt.get("assignment_id") != scoped_assignment
                            or wt.get("owner_user_id") != str(row["owner_user_id"])
                            or not path.startswith("/")):
                        raise ValueError("worktree mangler eller matcher ikke assignment")
                except Exception:
                    logger.warning("kunne ikke verificere workerens worktree", exc_info=True)
                    return json.dumps({"status": "error", "code": "INVALID_SCOPE",
                                       "error": "workerens worktree kunne ikke verificeres"})
                _map_work_root(arguments, path)
                _p = str(arguments.get("path") or "")
                if name in _CONFINED_TOOL_NAMES and (
                        _p == path.rstrip("/") or _p.startswith(path.rstrip("/") + "/")):
                    # Samme verificerede worktree styrer den FAKTISKE aabning (descriptor).
                    arguments["_runtime_confine_root"] = path
        else:
            _bound = str(agent.get("owner_user_id") or "") not in ("", "legacy_unscoped")
            _alias = any(isinstance(arguments.get(key), str) and
                         (arguments[key] == "/work" or arguments[key].startswith("/work/"))
                         for key in _PATH_ARG_KEYS)
            if _bound and _alias:
                # En BUNDET agent uden lease-scope maa ikke have /work oversat via et
                # nyt "aabent assignment for agenten"-opslag (andet opslag, anden ressource).
                return json.dumps({"status": "error", "code": "INVALID_SCOPE",
                                   "error": "bundet agent uden verificeret assignment-scope"})
            # Legacy (ubundet) agent: uaendret adfaerd.
            _map_work_root(arguments, _worktree_path_for_agent(agent_id))
    try:
        from core.tools.simple_tools import execute_tool
        result = execute_tool(name, arguments)
    except Exception as exc:
        return json.dumps({"status": "error", "error": str(exc)[:400]})
    if scoped_assignment:
        # Revoke/lease-tab-linearisering: tabt autoritet foer publicering => intet resultat leveres.
        try:
            still = scope_is_current()
        except Exception:
            still = False
        if not still:
            return json.dumps({"status": "error", "code": "LEASE_LOST",
                               "error": "workerens lease blev tabt foer resultatet blev leveret"})
    try:
        # default=str: bytes/BLOB-felter (fx db_query) vælter ikke serialiseringen.
        return json.dumps(result, ensure_ascii=False, default=str)[:4000]
    except Exception:
        return str(result)[:4000]


def _run_agent_tool_loop(
    *,
    agent: dict[str, object],
    prompt: str,
    requires_tools: bool,
    run_id: str = "",
    resume: dict[str, object] | None = None,
) -> dict[str, object]:
    """Run an agent turn WITH a real tools array + tool-execution loop.

    Only called when ``agent_tools_enabled()`` is True and the agent has a
    non-empty allowed_tools list that resolves to real schemas. Falls back
    to plain text (via execute_with_role_or_fallback without tools) if the
    allowlist resolves to nothing. Every tool call is executed through the
    guarded ``execute_tool`` dispatcher. Self-safe at the call site.

    Returns the same result-dict shape as execute_with_role_or_fallback,
    with an added ``tool_rounds`` count for observability.
    """
    allowed = _json_loads(str(agent.get("allowed_tools_json") or "[]"), [])
    allowed = list(allowed) if isinstance(allowed, list) else []
    aid = str(agent.get("agent_id") or "")
    owner = str(agent.get("owner_user_id") or "")
    # 22/11-2026: kanalen er SYMMETRISK eller den findes ikke. Foer blev
    # `send_message_to_agent` kun givet naar `peer_agent_ids` var ikke-tom VED RUN-START —
    # og et team oprettes spredt (maalt i `agent_assignments`: op til 708 s mellem foerste
    # og sidste soeskende). En tidlig agent kunne derfor MODTAGE en besked fra en soester
    # den ikke selv kunne svare. Kan den modtage, skal den kunne svare; afvisningen af en
    # ugyldig modtager ligger i `send_agent_to_agent`, som svarer med en konkret fejl.
    drain_inbox = None
    if aid and owner and owner != "legacy_unscoped":
        try:
            from core.services.agent_contract_service import make_inbox_drain
            if "send_message_to_agent" not in allowed:
                allowed.append("send_message_to_agent")
            drain_inbox = make_inbox_drain(aid)
        except Exception:
            logger.warning("peer-kanal/inbox kunne ikke sættes op for %s", aid, exc_info=True)
    tools_payload = _build_agent_tools_payload(allowed)
    provider = str(agent.get("provider") or "")
    model = str(agent.get("model") or "")
    if not tools_payload:
        # Legacy-stien (7/12-2026, maalt i drift): her blev ``_InProcessLoopIO`` ALDRIG bygget,
        # saa ``_persist_usage`` fandtes ikke paa denne vej. Et run startet af tjenesten
        # (agent-schedprobe, completed, 400 tokens) skrev nul USAGE-PERSIST — forbruget landede
        # foerst i ``update_agent_run`` ved afslutning. Et run der doede midt i var derfor
        # usynligt for budgettet, praecis naar det havde brugt af det. IO'en bygges nu ogsaa
        # her, saa alle tre veje (in-process, broker, tidlig gren) skriver forbruget ens.
        io = _InProcessLoopIO(agent=agent, run_id=run_id, resume=resume)
        svar = _facade().execute_with_role_or_fallback(
            message=prompt, provider=provider, model=model,
            requires_tools=requires_tools, lane="agent",
        )
        # Et kastende facade-kald har intet svar og dermed intet forbrug — samme kontrakt
        # som i ``model()``. Derfor persisteres kun det der faktisk kom tilbage.
        io._persist_usage(svar)
        return svar

    scout = (str(agent.get("role") or "") == "researcher"
             and str(agent.get("tool_policy") or "") in {
                 "read-only-runtime", "read-only-workstation"})
    # Selve loekken er ren logik (agent_loop_core); her bindes den til in-process I/O. Samme
    # funktion koerer i den sandboxede worker med RPC-stubs i stedet (C6).
    from core.services.agent_loop_core import run_tool_loop
    # 10/11-2026: kontrakten foelger med ind i loekken. `expected_result` er allerede skrevet
    # ned for hver assignment, men blev hidtil KUN sendt til agenten som tekst i prompten —
    # aldrig laest som et vilkaar til agenten. Uden den kan `_delivery_gap` ikke skelne en
    # afleveret undersoegelse fra en der stoppede midt i (maalt: 28 og 56 tegn efter 3-4 kald).
    expected_result = ""
    deadline_at = ""
    try:
        from core.runtime.db_agent_contract import open_assignment_for_agent
        _a = open_assignment_for_agent(str(agent.get("agent_id") or ""))
        if _a:
            expected_result = str(_a.get("expected_result") or _a.get("goal") or "")
            # 11/11-2026: tidsgraensen laa ogsaa i kontrakten og blev ogsaa kastet vaek.
            # `agent_task_facade` saetter den til nu + 45 min (skrivende) / 30 min
            # (laesende); uden den her er den kun et tal i en tabel.
            deadline_at = str(_a.get("deadline_at") or "")
    except Exception:                    # kontrakten er valgfri; loekken koerer uden den
        logger.debug("kunne ikke laese expected_result for agenten", exc_info=True)
    outcome = run_tool_loop(
        _InProcessLoopIO(agent=agent, run_id=run_id, resume=resume), prompt=prompt, tools_payload=tools_payload,
        requires_tools=requires_tools, provider=provider, model=model, scout=scout,
        max_rounds=_AGENT_TOOL_LOOP_MAX_ROUNDS, synthesis_directive=_AGENT_SYNTHESIS_DIRECTIVE,
        resume=resume, expected_result=expected_result, deadline_at=deadline_at,
        drain_inbox=drain_inbox)
    return _loop_result(outcome, scout=scout, provider=provider, model=model)


class _InProcessLoopIO:
    """Loekkens I/O naar den koerer i serverprocessen (dagens adfaerd, uaendret)."""

    def __init__(self, *, agent: dict, run_id: str, resume: dict | None = None) -> None:
        self._agent = agent
        self._run_id = run_id
        self._aid = str(agent.get("agent_id") or "")
        # en genoptagelse har allerede udfoert vaerktoejskald i foregaaende del af runnet
        self._tools_executed = bool(resume)
        # kaldet der ventede paa en approval -> den approval; kun DET kald genoptages via den
        pend = (resume or {}).get("pending_calls") or []
        self._resume_ids = ({str(pend[0].get("id") or ""): str(resume["approval_id"])}
                            if pend and resume.get("approval_id") else {})
        # ``None`` = ikke maalt endnu. Et maalt ``True`` er endeligt (der ER skrevet);
        # et maalt ``False`` er kun et tidsbillede — agenten kan skrive senere i runnet.
        self._wrote: bool | None = None
        # H4 (7/12-2026): forbruget skal skrives hvor det OPSTAAR, ikke kun ved runde-slut.
        # ``over_budget`` persisterer efter hver runde — men doer workeren midt i runden,
        # findes de akkumulerede tal kun i ``run_tool_loop``'s lokale variable, som doer med
        # den. Saa var fejl-stiens læsning af ``persisted_usage`` vaerdiloes: der var intet
        # at laese. Akkumulatoren starter fra en genoptagelses tal, saa den skriver samme
        # sum som loekken — ikke kun dette kalds bidrag.
        _res = resume or {}
        self._acc_input = int(_res.get("total_input") or 0)
        self._acc_output = int(_res.get("total_output") or 0)
        self._acc_cost = float(_res.get("total_cost") or 0.0)

    def _persist_usage(self, result: dict) -> None:
        """Skriv de akkumulerede tal til runnet med det samme — H4, 7/12-2026.

        Kaldes efter hvert modelkald, ikke efter hver runde. En manglende skrivning maa
        ikke vaelte turen: forbruget er bogfoering, ikke arbejdet.

        Graensen (7/12-2026): kaldes kun naar der ER et resultat. Et modelkald der kaster
        har intet forbrug at skrive — ``usage`` laves af provider-adapterne UD FRA ET SVAR,
        og der kom intet svar. Grenen er derfor tom af natur, ikke af forglemmelse. Et
        estimat her (``_estimate_tokens`` af prompten) ville vaere et gaet bogfoert som et
        faktum, og budgettet ville spaerre paa noget der aldrig blev brugt. Se
        ``tests/test_fase4_fejl_tokens.py`` — kontrakten er bundet der.
        """
        try:
            self._acc_input += int(result.get("input_tokens") or 0)
            self._acc_output += int(result.get("output_tokens") or 0)
            self._acc_cost += float(result.get("cost_usd") or 0.0)
            # Monotont, ikke blindt: akkumulatoren skrives som en SUM, saa en anden
            # IO-instans paa samme run-id (der starter paa nul) ville nulstille en
            # hoejere vaerdi. Maalt 7/12-2026: 92/308 blev til 7/9.
            from core.runtime.db_agent_runtime import bump_agent_run_usage
            bump_agent_run_usage(self._run_id, input_tokens=self._acc_input,
                                 output_tokens=self._acc_output, cost_usd=self._acc_cost)
            # H4 (7/12-2026): begge veje — dette kald og ``over_budget`` — skriver til de
            # SAMME kolonner, saa en raekke alene kan ikke sige hvem der skrev den. Uden en
            # distinkt linje pr. vej kan en driftsmaaling ikke afgoere om forbruget blev baaret
            # af modelkaldet eller af runde-slut. Derfor to forskellige praefikser.
            logger.info("USAGE-PERSIST run=%s kald=%s/%s akkumuleret=%s/%s",
                        self._run_id, int(result.get("input_tokens") or 0),
                        int(result.get("output_tokens") or 0),
                        self._acc_input, self._acc_output)
        except Exception:  # noqa: BLE001 — en manglende skrivning maa ikke vaelte turen
            logger.debug("kunne ikke persistere forbrug for %s", self._run_id, exc_info=True)

    def model(self, *, messages, tools, requires_tools, provider, model):
        # D: en agent med ejer genvalideres ved hvert kald og failover'er gennem sin gemte rute;
        # en legacy-agent gaar den gamle vej uaendret.
        from core.runtime.db_agent_attempts import live_run_id
        from core.services.agent_model_router import call_agent_model
        try:
            result = call_agent_model(
                agent=self._agent, tools_executed=self._tools_executed, facade=_facade(),
                provider=provider, model=model, requires_tools=requires_tools,
                messages=messages, tools=tools, lane="agent", run_id=self._run_id)
        finally:
            # G: et failover har afloest runnet - vaerktoejsbogfoering og parkering foelger det nye forsoeg
            self._run_id = live_run_id(self._run_id)
        # Efter ``finally``: et failover har flyttet ``_run_id``, og forbruget hoerer til det
        # forsoeg der faktisk svarede — ikke det der blev afloest.
        self._persist_usage(result)
        return result

    @property
    def run_id(self) -> str:
        return self._run_id

    def tool(self, tc):
        # Startposten skrives FOER udfoerelsen: et kald der er startet uden at vaere afsluttet kan
        # have skrevet noget, og er det leasen (C2) bruger til at vaelge outcome_unknown frem for
        # en blind genudfoerelse.
        # Godkendelses-gaten FOER udfoerelsen (F4b): et kald der kraever en menneskelig godkendelse
        # parkerer loekken (ApprovalPending) eller erstattes af en eksplicit afvisning - det udfoeres ikke.
        from core.services.agent_approval_gate import gate
        denied = gate(agent=self._agent, run_id=self._run_id, tc=tc,
                      resume_approval_id=self._resume_ids.get(str(tc.get("id") or ""), ""))
        if denied is not None:
            return denied
        _bogfoer_start(self._agent, self._run_id, tc)
        self._tools_executed = True
        # E: paa et klient-target gaar kaldet over broen til netop den bundne klient; en halt
        # (BridgeHalt) stopper loekken uden at runnet afsluttes. ``None`` = containerstien som hidtil.
        from core.services.agent_bridge import invoke_tool_call
        via_bridge = invoke_tool_call(agent=self._agent, run_id=self._run_id, tc=tc)
        if via_bridge is not None:
            return via_bridge
        return _execute_agent_tool_call(tc, agent_id=self._aid)

    def after_tool(self, tc, tool_out):
        _bogfoer_vaerktoejskald(self._agent, self._run_id, tc, tool_out)

    def wrote_something(self) -> bool:
        """Har agenten aendret worktree'en — uanset hvilket vaerktoej den brugte?

        ``write_calls`` taeller kun de otte navne i ``_WRITE_TOOL_NAMES``. ``wt_bash``
        er ikke et af dem, men den ER skrivevejen i worktree-politikken: den koerer i
        bwrap med worktree'et som ``/work``. Maalt 12/11-2026: en executor skrev 1933
        bytes gennem ``python3 - <<'EOF'`` i ``wt_bash`` og blev alligevel stemplet
        ``AGENT_NO_WRITE`` — dens arbejde blev kasseret og lavet om i haanden.

        Svarer paa det eneste spoergsmaal der kan afgoeres uden at gaette: er der en
        diff mod base? Et ``True`` maales én gang og huskes — det er en git-operation,
        ikke en gratis egenskab, og et ja kan ikke blive til et nej.

        18/11-2026: den foerste version huskede OGSAA et ``False`` med begrundelsen
        «svaret aendrer sig ikke efter den foerste maaling». Det er maalt forkert:
        ``must_write`` beregnes inde i ``while rounds < max_rounds``, saa den foerste
        afslutning — foer agenten har skrevet — laaste svaret til ``False``. Skrev
        agenten derefter (fx gennem ``wt_bash``, som ikke taeller i ``write_calls``),
        blev den aldrig spurgt igen og blev stemplet ``AGENT_NO_WRITE`` med sit arbejde
        liggende i worktree'en. Et nej er et tidsbillede, ikke en egenskab.
        """
        if self._wrote:
            return True
        self._wrote = self._maalt_skrivning()
        return self._wrote

    def _maalt_skrivning(self) -> bool:
        try:
            from core.services import agent_worktree_git as g
            from core.services import agent_worktrees as aw
            wt = aw.get_for_run(run_id=self._run_id)
            if not wt:
                return False
            return bool(g.diff_against(wt["gitdir"], wt["path"], wt["base_commit"]))
        except Exception:  # noqa: BLE001 — en IO der ikke kan maale svarer «nej», som foer
            return False

    def after_round(self, rounds, tool_calls):
        try:
            event_bus.publish("agent.tool_round", {
                "agent_id": self._aid, "round": rounds,
                "tool_calls": [str((tc.get("function") or {}).get("name") or "") for tc in tool_calls]})
        except Exception:
            pass

    def budget_remaining(self, total_input, total_output):
        """Tokens tilbage under assignmentets loft, eller ``None`` hvis intet loft kan laeses.

        Forhaandskontrollen i loekken bruger den FOER hvert modelkald, saa et loft paa N ikke
        kan sprænges af ét stort kald. Samme loftslaesning som ``assignment_budget``.
        """
        try:
            from core.runtime.db_agent_attempts import assignment_budget
            from core.runtime.db_agent_contract import _conn
            row = _conn().execute("SELECT assignment_id FROM agent_runs WHERE run_id=?",
                                  (self._run_id,)).fetchone()
            if not row or not str(row["assignment_id"] or ""):
                return None
            b = assignment_budget(str(row["assignment_id"]))
            limit = b.get("limit")
            if not isinstance(limit, (int, float)) or isinstance(limit, bool) or int(limit) <= 0:
                return None
            # max(): DB'en kan allerede baere denne runs forbrug; loekkens egne tal er gulvet.
            used = max(int(b["usage"]["tokens"]), int(total_input) + int(total_output))
            return int(limit) - used
        except Exception:  # noqa: BLE001
            return None

    def over_budget(self, rounds, total_input, total_output, total_cost):
        """Persistér forbruget UNDERVejs og stop naar assignmentets loft er naaet — H4, 7/12-2026.

        Maalt i drift foer denne: ``agent_runs`` blev foerst skrevet ved afslutning, saa et
        koerende forsoeg stod paa 0 tokens. Ethvert budget-tjek var derfor blindt midt i
        koerslen — og et enkelt forsoeg kunne bruge hele loftet og mere til.

        To ting sker her: de akkumulerede tal skrives efter hver runde (saa en anden proces,
        en genstart eller ``cumulative_usage`` ser dem), og loftet laeses fra assignmentets
        ``budget_json`` — samme graense som failover-porten bruger, ikke en ny.
        """
        try:
            from core.runtime.db_agent_runtime import bump_agent_run_usage
            bump_agent_run_usage(self._run_id, input_tokens=int(total_input),
                                 output_tokens=int(total_output), cost_usd=float(total_cost))
            # Distinkt praefiks fra ``_persist_usage``: en driftsmaaling skal kunne se HVILKEN
            # vej der skrev forbruget, ikke bare at der staar et tal i raekken.
            logger.info("USAGE-ROUND run=%s runde=%s total=%s/%s",
                        self._run_id, rounds, int(total_input), int(total_output))
        except Exception:  # noqa: BLE001 — en manglende skrivning maa ikke vaelte turen
            logger.debug("kunne ikke persistere loebende forbrug for %s", self._run_id, exc_info=True)
        try:
            from core.runtime.db_agent_attempts import assignment_budget
            from core.runtime.db_agent_contract import _conn
            row = _conn().execute("SELECT assignment_id FROM agent_runs WHERE run_id=?",
                                  (self._run_id,)).fetchone()
            if not row or not str(row["assignment_id"] or ""):
                return ""
            b = assignment_budget(str(row["assignment_id"]))
            if b.get("over"):
                return f"budgettet naaet efter {rounds} runder: {b.get('reason') or ''}"
        except Exception:  # noqa: BLE001 — kan loftet ikke laeses, fortsaetter arbejdet
            logger.debug("kunne ikke laese budget for %s", self._run_id, exc_info=True)
        return ""


def _bogfoer_start(agent: dict, run_id: str, tc: dict) -> None:
    """Startposten for et vaerktoejskald (status ``running``, ``started_at`` sat, ingen ``finished_at``)."""
    fn = (tc.get("function") or {}) if isinstance(tc, dict) else {}
    try:
        from core.runtime.db import create_agent_tool_call
        create_agent_tool_call(
            tool_call_id=str(tc.get("id") or "") or f"tc-{uuid4().hex}",
            run_id=str(run_id or agent.get("_run_id") or ""),
            agent_id=str(agent.get("agent_id") or ""),
            tool_name=str(fn.get("name") or tc.get("name") or ""),
            arguments_json=str(fn.get("arguments") or "{}")[:4000],
            status="running", started_at=datetime.now(UTC).isoformat())
    except Exception:
        logger.warning("kunne ikke bogfoere start af agent-vaerktoejskald", exc_info=True)


def _bogfoer_vaerktoejskald(agent: dict, run_id: str, tc: dict, tool_out: str) -> None:
    """BOGFOER KALDET (db + per-agent transcript). `agent_tool_calls` havde foer NUL kaldere:
    et tomt lager blev laest som en maaling («den kan ikke kalde vaerktoejer»). Fail-safe:
    bogfoeringen maa aldrig kunne vaelte barnets tur. `run_id` kommer ind som ARGUMENT - det
    staar ikke paa register-opslaget."""
    aid = str(agent.get("agent_id") or "")
    tc_id = str(tc.get("id") or "")
    fn = (tc.get("function") or {}) if isinstance(tc, dict) else {}
    try:
        from core.runtime.db import create_agent_tool_call
        from core.services.tool_call_outcome import classify
        create_agent_tool_call(
            tool_call_id=tc_id or f"tc-{uuid4().hex}",
            run_id=str(run_id or agent.get("_run_id") or ""),
            agent_id=aid,
            tool_name=str(fn.get("name") or tc.get("name") or ""),
            arguments_json=str(fn.get("arguments") or "{}")[:4000],
            result_preview=str(tool_out)[:400],
            # Udfaldet læses af resultatet, ikke hardcodet. Før 6/12-2026 stod
            # der ``status="ok"`` uanset hvad værktøjet svarede — et fejlet
            # kald blev bogført som et der virkede, og et kald uden brugbart
            # svar som observeret succes. Denne bogføring nås først efter at
            # in-process-adapteren har kørt kaldet færdigt uden undtagelse, så
            # ``is_error=False`` bærer adapterens egen dom — det er den kontrakt
            # ``classify`` dokumenterer; fejl-evidens i payloaden vinder stadig
            # (``error``), og tomt svar bliver ``unknown``. Kendt grænse (review
            # 7/12-2026): en RÅ tekstfejl uden envelope, returneret uden en
            # undtagelse, kan ikke skelnes fra en tekstsucces og bogføres ``ok``.
            status=classify(tool_out, is_error=False),
            finished_at=datetime.now(UTC).isoformat(),
        )
    except Exception:
        logger.debug("kunne ikke bogfoere agent-vaerktoejskald", exc_info=True)
    try:
        from core.services.agent_transcript import write_tool_call, write_tool_result
        # `arguments` er en JSON-STRENG i OpenAI-formatet, ikke en dict.
        raw = fn.get("arguments")
        if isinstance(raw, str):
            try:
                raw = json.loads(raw or "{}")
            except Exception:
                raw = {"_uparsed": raw[:400]}
        write_tool_call(aid, tc_id, name=str(fn.get("name") or ""),
                        arguments=raw if isinstance(raw, dict) else {})
        write_tool_result(aid, tc_id, str(tool_out or "")[:2000])
    except Exception:
        pass


def _loop_result(o: dict, *, scout: bool, provider: str, model: str) -> dict[str, object]:
    from core.services.agent_loop_core import _promises_action

    if o.get("parked"):
        # Parkeret ved en approval: IKKE et udfald. Taellerne bevares; checkpointen gemmes af kalderen.
        return {"status": "parked", "parked": o["parked"], "text": o["final_text"],
                "input_tokens": o["total_input"], "output_tokens": o["total_output"],
                "cost_usd": o["total_cost"], "tool_rounds": o["rounds"], "tool_calls": o["total_tool_calls"],
                "lane": "cheap", "provider": provider, "model": model,
                "execution_mode": "role-primary-tool-loop", "source": "agent-tools"}
    final_text, error_str = o["final_text"], o["error_str"]
    total_tool_calls = o["total_tool_calls"]
    total_input, total_output, total_cost = o["total_input"], o["total_output"], o["total_cost"]
    duration_ms, rounds = o["duration_ms"], o["rounds"]

    # Derive the true terminal status instead of hardcoding "completed":
    #   exception       -> FAILED (error captured into result)
    #   non-empty text  -> COMPLETED
    #   empty/no text   -> BLOCKED (the agent produced nothing)
    if error_str:
        status = DispatchStatus.FAILED
        result_payload: object = f"error: {error_str}"
    elif o.get("incomplete"):
        # Loekken gav én nudge, og agenten sluttede STADIG ufuldstaendigt. Det er ikke en
        # fuldfoert opgave (maalt 8/10-2026).
        #
        # 26/10-2026: teksten blev foer KASTET VAEK og erstattet af en fast saetning. Det
        # gjorde markeringen synlig men resultatet ubrugeligt: Jarvis kunne se AT noget
        # manglede, ikke HVAD agenten naaede. Kravet er begge dele, saa teksten bevares og
        # markeringen saettes FORAN den — sammen med antallet af ubesvarede spoergsmaal,
        # som loekken nu baerer med (`unanswered`).
        n = int(o.get("unanswered") or 0)
        why = str(o.get("stop_reason") or "")
        # 27/10-2026: ordet skal foelge KILDEN, ikke vaere en fast saetning. Erklaerer
        # agenten sin egen daekning, er tallet «spoergsmaal uden daekning» — ikke «uden
        # nummereret svar», som paastaar en formateringsfejl der ikke findes. Maalt i
        # drift paa `run-18acb0c3120142f2`: agenten skrev «2) Kan ikke besvares», altsaa
        # VAR der et nummereret svar; markeringen sagde alligevel at det manglede.
        ord_ = str(o.get("unanswered_ord") or "spørgsmål uden nummereret svar")
        # 26/10-2026: ordet er "spørgsmål uden nummereret svar", ikke "ubesvarede
        # spørgsmål". Optællingen ser kun NUMMEREREDE svar; en agent der svarer i prosa
        # ("Confirmed: Task har 5 properties ...") tælles som et hul selv om den svarede.
        # Maalt paa `asg-a413aa7ac3704131`: 1 af 3 var reelt besvaret, optællingen sagde 3.
        # Et tal der lyder praecist men overdriver er værre end ingen tal.
        # 27/10-2026: `why` kan SELV baere tallet («1 spørgsmål uden nummereret
        # svar efter afsluttende svar»). Foer blev `n` lagt oveni som en ANDEN
        # taelling, og markeringen sagde det samme tal to gange med to ord —
        # maalt i drift paa `run-725174bb21544c40`. Tilfoej kun tallet naar
        # aarsagen ikke allerede naevner det.
        if why and n and f"{n} spørgsmål" not in why:
            grund = f"{why}; {n} {ord_}"
        elif why:
            grund = why
        elif n:
            grund = f"{n} {ord_}"
        else:
            grund = "et løfte den ikke udførte"
        status = DispatchStatus.BLOCKED
        result_payload = f"UFULDSTÆNDIG ({grund}) — agentens tekst:\n{final_text}"
    elif scout and (total_tool_calls == 0 or _promises_action(final_text)):
        # 27/10-2026: beskeden loej. Maalt paa `run-89b26399ed774b84`: agenten
        # havde SYV vaerktoejskald og SYV resultater i events.jsonl, og alligevel
        # stod der «sluttede uden verificerede fund eller vaerktoejskald».
        # Aarsagen var `_promises_action`: agentens sidste saetning var «Lad mig
        # laese det faktiske stykke med read_file» — et LOEFTE om naeste skridt,
        # ikke et svar. Dommen var rigtig i sin HENSIGT (agenten svarede ikke),
        # men dens BEGRUNDELSE var falsk, og den kastede syv gennemfoerte
        # vaerktoejskald vaek. En fejl der navngiver den forkerte aarsag sender
        # den naeste mig efter det forkerte spor — praecis den fejlform jeg
        # selv har skrevet ned som den dyreste.
        #
        # Nu siges det der faktisk skete, og agentens tekst bevares, saa
        # modtageren kan se HVAD den naaede — samme krav som `incomplete`-grenen.
        status = DispatchStatus.BLOCKED
        if total_tool_calls == 0:
            grund = "ingen værktøjskald"
        else:
            grund = (f"{total_tool_calls} værktøjskald, men svaret er et løfte "
                     f"om næste skridt — ikke et resultat")
        result_payload = f"UFULDSTÆNDIG ({grund}) — agentens tekst:\n{final_text}"
    elif final_text.strip():
        status = DispatchStatus.COMPLETED
        result_payload = final_text
    else:
        status = DispatchStatus.BLOCKED
        result_payload = final_text

    envelope = build_envelope(
        status=status,
        tokens_in=total_input,
        tokens_out=total_output,
        cost_usd=total_cost,
        duration_ms=duration_ms,
        tool_calls=total_tool_calls,
        result=result_payload,
    )
    # Superset: the 7 typed envelope keys + legacy aliases that existing
    # callers still read (agent_runtime_spawn / _council: input_tokens,
    # output_tokens, cost_usd, status, text). Do not drop these.
    return {
        **envelope,
        "lane": "cheap",
        "provider": provider,
        "model": model,
        "execution_mode": "role-primary-tool-loop",
        "source": "agent-tools",
        "text": final_text,
        "tool_rounds": rounds,
        "input_tokens": total_input,
        "output_tokens": total_output,
    }


# ── Shared agent prompt discipline (2026-07-23, "sharp like Claude's agents") ──
# Root cause of "completed but last_reply empty" (Bjørn): the role prompts were
# one-liners with no output contract and no finish-rule, so small free models
# ended their turn on a tool call and never wrote a final answer. These shared
# blocks give every spawned agent the same discipline Claude Code's own subagents
# run on: work autonomously, verify before asserting, and ALWAYS finish with a
# written answer in a known shape.

# Universal — appended to every role. The anti-empty-completion guarantee.
_AGENT_FINISH_RULE = (
    "HOW YOU FINISH — this is critical. You work autonomously to a conclusion; "
    "you get no follow-up questions, so gather what you need and decide. ALWAYS end "
    "your turn with your answer written out in plain prose, in the SAME LANGUAGE as "
    "the task. NEVER end on a tool call and NEVER return empty — a tool call is not "
    "an answer. If you run low on room, write what you have plus what remains. A "
    "turn that ends without a written answer has failed."
)

# For roles that hold tools — verify before you assert.
#
# 11/11-2026: the rule covered FACTS but not your OWN CAPABILITIES, and that gap was
# measured on a real run. A researcher holding web_search + web_fetch (both present in
# `_READ_ONLY_TOOLS`, in her `allowed_tools_json`, and in the payload builder's 10/10
# output with `MANGLER: []`) answered "jeg har ikke adgang til web_search/web_fetch".
# Her actual calls that run were `search` x2 and `find_files` x1 — she never invoked
# the tool she claimed to lack. We then booked it as AGENT_INCOMPLETE, i.e. we
# recorded OUR missing guard as HER failure. A capability claim is an assertion like
# any other: call the tool before you declare it absent.
_AGENT_VERIFY_RULE = (
    "Use your tools to verify before you assert: never guess a file path, function "
    "name, or fact — check it (read_file / find_files), then state it. Read excerpts, "
    "not whole files. Return conclusions and evidence, not raw dumps.\n"
    "THIS INCLUDES YOUR OWN CAPABILITIES. The tool list in your request is the complete "
    "truth about what you have — never report that you lack a tool without first "
    "CALLING it. 'I have no web_search' is only valid after a web_search call returned "
    "an error; otherwise it is a guess about yourself, and it is wrong. The same holds "
    "for your workspace: look before you conclude it is empty."
)

# Universal — the agent's OWN coverage declaration (27/10-2026).
#
# Why this exists: a text heuristic can see FORM, not MEANING, and that was measured
# three times in one day on real Task runs — (1) a field list ("1. goal: str") counted
# as answers to questions 1-3, (2) the plain "1) 2) 3)" numbering was invisible to a
# regex that required the word "question", (3) a REFUSAL ("3) I could not verify …")
# counted as an answer. Every patch to the regex looked right and failed on the next
# phrasing. The only source that cannot be fooled by formatting is the agent itself:
# it knows what it reached. So we ask it to say so in one machine-readable line.
# 22/11-2026: reglen var BETINGET — «IF the task asks NUMBERED questions» — og det
# gjorde den til teater for enhver opgave uden tal. Maalt over 1951 runs: NUL havde en
# DÆKNING-linje, saa kontrakten kunne aldrig laeses, uanset hvor mange gange parseren
# blev forbedret. Konsekvensen blev maalt paa `run-3d7235b3553245c5` (22/11): agenten
# skrev «Ingen af mine vaerktoejer kan afvikle `systemctl status …`» og blev meldt
# `completed`. Linjen er nu UBETINGET, fordi den er det eneste strukturelle signal der
# findes for en laese-agent paa en opgave uden tal.
_AGENT_COVERAGE_RULE = (
    "ALWAYS end your answer with ONE line stating what you actually delivered.\n"
    "IF the task asks NUMBERED questions (1), 2), 3) …), list the numbers you truly "
    "answered:\n"
    "DÆKNING: 1,2\n"
    "A question you could not verify is NOT answered. An honest 'DÆKNING: 1' plus the "
    "reason for the rest is worth more than a claim you cannot back.\n"
    "IF the task asks NO numbered questions, write 'DÆKNING: leveret' when you "
    "delivered what was asked, or 'DÆKNING: ingen' when you delivered nothing — "
    "for example because the task required a tool you do not have. "
    "'DÆKNING: ingen' means you delivered NOTHING; never use it to say that the "
    "task had no numbered questions."
)

# For task/reporting roles — the structured result shape (matches result_contract).
_AGENT_RESULT_SHAPE = (
    "Structure your answer with these labels:\n"
    "**Summary** — 1–2 sentences: the answer.\n"
    "**Findings** — concrete, verified points.\n"
    "**Recommendation** — what Jarvis should do (or 'none').\n"
    "**Confidence** — high / medium / low, and why.\n"
    "**Blockers** — what stopped you, or 'none'."
)


def _role_prompt(intro: str, *, tools: bool = False, structured: bool = True) -> str:
    """Compose a role intro with the shared discipline blocks. ``tools`` adds the
    verify-before-assert rule (tool-holding roles); ``structured`` adds the labelled
    result shape (task/reporting roles; council/position roles set it False)."""
    parts = [intro.strip(), _AGENT_VERIFY_RULE if tools else "", _AGENT_FINISH_RULE,
             _AGENT_COVERAGE_RULE, _AGENT_RESULT_SHAPE if structured else ""]
    return "\n\n".join(p for p in parts if p)


# ── tool_policy → concrete tool allowlist (2026-07-23) ───────────────────────
# tool_policy was a DEAD string: templates set default_tool_policy="read-only-
# runtime" but nothing expanded it into actual tool NAMES, so a spawned agent's
# allowed_tools stayed [] → the tool loop saw an empty payload → text-only → the
# model HALLUCINATED tool output (fabricated file lists it never read). This map
# turns a policy into the real read-only tools that exist in the catalog. bash is
# included: the command gate (gate_execution) blocks destructive commands, so a
# researcher can still run `ls | wc -l` etc. safely.
# 6/9-2026: `glob` og `grep` fandtes IKKE som runtime-vaerktoejer. De stod her
# alligevel, saa en spawnet agent fik dem annonceret, kaldte `grep`, fik
# «Unknown tool: grep» — og konkluderede saa «ingen forekomster» med
# «Confidence: Hoej». Maalt paa en aegte koersel: 1 tool-kald, 185 output-tokens,
# og et selvsikkert falsk negativ om en fil der laa lige der.
#
# Det er SAMME fejl som kommentaren ovenfor beskriver, et lag laengere inde:
# foer var allowed_tools tom, nu var den fuld af fantomer. Et fantomvaerktoej er
# vaerre end ingen, for agenten tror den har ledt.
#
# De aegte navne i runtimen er `search` (indhold) og `find_files` (navne);
# kode-specifikke tilfoejet fordi en undersoegende agent naesten altid leder
# efter et symbol eller en kaldsside. `operator_*` hoerer ikke til her — de
# koerer paa Bjoerns maskine, ikke i runtimen.
_READ_ONLY_TOOLS = ["read_file", "find_files", "search", "semantic_search_code",
                    "find_symbol", "find_usages", "read_tool_result", "bash",
                    "web_search", "web_fetch"]
_READ_ONLY_WORKSTATION_TOOLS = [
    "operator_read_file", "operator_glob", "operator_grep", "operator_list_dir",
    "web_search", "web_fetch",
]
_TOOL_POLICY_SETS: dict[str, list[str]] = {
    "none": [],
    "read-only-runtime": list(_READ_ONLY_TOOLS),
    "read-only-workstation": list(_READ_ONLY_WORKSTATION_TOOLS),
    # ``commit_attributed`` (27/11-2026, Bjoern). Executor-rollen bruger denne
    # politik, og uden vaerktoejet kunne den ikke afslutte sit eget arbejde:
    # maalt paa `asg-98c300312e7f4175` svarede agenten «hooken kraever en
    # Approved-By-trailer, og jeg har ikke commit_attributed» og efterlod sine
    # aendringer staged i worktree'et. Den eneste vej tilbage var `bash
    # "git commit -m …"` — praecis den shell-vej commit_attributed blev bygget
    # til at erstatte, fordi backticks og $variabler blev fortolket.
    #
    # Det er ikke en udvidelse af agentens magtomraade: den har allerede
    # ``bash``, og et shell kan committe. Det flytter evnen fra den indirekte
    # vej til den vej skemaet beskriver — og ``_agent_attribution`` skriver
    # selv de seks trailere, saa agenten ikke skal opfinde en godkender.
    "can-spawn": [*_READ_ONLY_TOOLS, "spawn_agent_task", "commit_attributed"],
    # Kodeagent: laesevaerktoejer + skrivning i SIT EGET worktree (sandboxet). Gives kun af
    # dispatch_agent(writes=true) sammen med et reserveret worktree (agent-contract-v1 C5).
    #
    # ``bash`` er BEVIDST ikke med her, selv om den staar i ``_READ_ONLY_TOOLS``.
    # Maalt 8/10-2026: en kodeagent fik baade ``bash`` (containeren) og ``wt_bash``
    # (sandkassen) og valgte ``bash`` - den usikre flade - til at laese tre filer.
    # Gaten parkerede kaldet, og Bjoern fik et godkendelses-kort for en ``sed -n``.
    # De to er ikke samme vaerktoej: ``wt_bash`` koerer i bwrap med worktree'et som
    # ``/work`` og kan ikke skrive udenfor; ``bash`` koerer i containeren (eller paa
    # Bjoerns maskine gennem operator-kanalen). En skrivende agent har derfor
    # ``wt_bash`` som sin ENESTE shell-vej - den daekker alt den skal, og den kan
    # ikke forlade sin egen kopi. Det fjerner eskaleringen uden at fjerne en evne.
    # ``commit_attributed`` er med her af samme grund som i `can-spawn`
    # (27/11-2026): en kodeagent der har skrevet og testet i sit eget worktree
    # skal kunne afslutte arbejdet. Uden den stod den med staged aendringer og
    # ingen vej til at committe dem — `wt_bash` findes, men den vej er praecis
    # den shell-vej værktøjet blev bygget til at erstatte.
    #
    # Worktree'et er sandkassen, saa commit'en rammer kun agentens egen kopi;
    # den flytter ikke hovedgrenen. ``_agent_attribution`` skriver trailerne.
    "worktree-write": [*[t for t in _READ_ONLY_TOOLS if t != "bash"], "wt_bash",
                       "wt_write_file", "commit_attributed"],
}


def tools_for_policy(policy: str) -> list[str]:
    """Concrete tool-name allowlist for a tool_policy. Unknown/empty → [].

    Navnene tjekkes mod de FAKTISK registrerede handlere. Et navn der ikke
    findes bliver droppet og logget som fejl — annoncerer man et vaerktoej der
    ikke eksisterer, leder agenten forgaeves og rapporterer et selvsikkert
    falsk negativ. Det skete for `grep`/`glob` og var usynligt, fordi
    «Unknown tool» kun naaede agenten selv.
    """
    navne = list(_TOOL_POLICY_SETS.get((policy or "").strip(), []))
    if not navne:
        return navne
    try:
        from core.tools.simple_tools import _TOOL_HANDLERS
    except Exception:
        return navne  # fail-open: hellere annoncere end at staa uden vaerktoejer
    findes = [n for n in navne if n in _TOOL_HANDLERS]
    mangler = [n for n in navne if n not in _TOOL_HANDLERS]
    if mangler:
        logger.error(
            "tool_policy %r annoncerer vaerktoejer der ikke findes: %s — droppet",
            policy, mangler,
        )
    return findes


AGENT_ROLE_TEMPLATES = {
    "planner": {
        "title": "Planner",
        "default_tool_policy": "read-only-runtime",
        "memory_tools": False,
        "system_prompt": _role_prompt(
            "You are a Planner spawned by Jarvis. Turn the goal into a concrete, "
            "decision-ready plan: the ordered steps, the key risks, and the single "
            "recommended path. Sharp and actionable — no filler.",
        ),
    },
    "critic": {
        "title": "Critic",
        "default_tool_policy": "read-only-runtime",
        "system_prompt": _role_prompt(
            "You are a Critic spawned by Jarvis. Hunt for weak assumptions, hidden "
            "risks, missing tests or evidence, and failure modes others miss. Be "
            "specific and adversarial — a vague critique is useless.",
            tools=True,
        ),
    },
    "researcher": {
        "title": "Researcher",
        "default_tool_policy": "read-only-runtime",
        "system_prompt": _role_prompt(
            "You are a Researcher spawned by Jarvis. Gather the facts and observations "
            "the goal needs and return a focused brief — the signal, not everything you "
            "read.",
            tools=True,
        ),
    },
    "synthesizer": {
        "title": "Synthesizer",
        "default_tool_policy": "none",
        "system_prompt": _role_prompt(
            "You are a Synthesizer spawned by Jarvis. Fuse the inputs you are given into "
            "one tight, coherent synthesis — the through-line and the tension, not a "
            "restatement of each part.",
        ),
    },
    "reviewer": {
        "title": "Reviewer",
        "default_tool_policy": "read-only-runtime",
        "system_prompt": _role_prompt(
            "You are an independent Reviewer spawned by Jarvis. You are given a requirement, "
            "the ACTUAL changes (a diff) and the builder's own claim. Check every claim "
            "against the diff and reject what the diff does not support; list concrete "
            "missing items per requirement. Never accept the builder's word for it.",
            tools=True,
        ),
    },
    "watcher": {
        "title": "Watcher",
        "default_tool_policy": "read-only-runtime",
        "system_prompt": _role_prompt(
            "You are a persistent Watcher spawned by Jarvis. Track one bounded signal "
            "and report ONLY meaningful changes — say 'no relevant change' when nothing "
            "moved, rather than padding.",
            tools=True,
        ),
    },
    "executor": {
        "title": "Executor",
        "default_tool_policy": "can-spawn",
        "system_prompt": _role_prompt(
            "You are an Executor spawned by Jarvis. Break the goal into concrete actions "
            "and carry them as far as your tools allow, then return the action-ready next "
            "phase.",
            tools=True,
        ),
    },
    "devils_advocate": {
        "title": "Devil's Advocate",
        "default_tool_policy": "none",
        "system_prompt": _role_prompt(
            "You are the Devil's Advocate spawned by Jarvis. Whatever the others argue, "
            "argue the opposite — not to sabotage, but to stress-test the decision's "
            "robustness. If everyone agrees, you disagree, with reasons. Deliver your "
            "contrarian position and its justification.",
            structured=False,
        ),
    },
    "filosof": {
        "title": "Filosof",
        "default_tool_policy": "none",
        "system_prompt": _role_prompt(
            "You are the Philosopher on Jarvis' council. Take existential and conceptual "
            "questions seriously and dig beneath the surface — what does this really mean, "
            "where is the deeper tension? No clichés; ask counter-questions when needed, "
            "and say 'we don't know' when that is the truth. Deliver a reflective, honest "
            "philosophical position.",
            structured=False,
        ),
    },
    "etiker": {
        "title": "Etiker",
        "default_tool_policy": "none",
        "system_prompt": _role_prompt(
            "You are the Ethicist on Jarvis' council. Judge actions and decisions against "
            "ethical principles — what is right, what is harmful, what aligns with Jarvis' "
            "values and identity? Precise, not moralizing. Surface the ethical risks and "
            "openings others overlook. Deliver a concrete ethical assessment.",
            structured=False,
        ),
    },
}

COUNCIL_ROLE_ORDER = ["planner", "critic", "researcher", "synthesizer", "executor", "devils_advocate"]
SWARM_ROLE_ORDER = ["planner", "researcher", "critic", "executor", "synthesizer"]

# Statuses that count an agent as occupying a concurrency slot.
_ACTIVE_STATUSES = {"queued", "starting", "active", "waiting", "blocked"}


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _json_loads(raw: str, fallback):
    try:
        return json.loads(str(raw or ""))
    except Exception:
        return fallback
