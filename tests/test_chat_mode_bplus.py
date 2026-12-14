"""Chat Mode B+ (Bjørn 4/12-2026): sand kapabilitet, proportional verifikation, ét spørgeregelsæt.

Negative tests køres som den faktiske Chat-principal: ejer-rolle + scope "chat"
(ContextVars sat som visible-run-setup gør det), ikke ved at kalde en intern
hjælper uden kontekst.
"""
from __future__ import annotations

import pytest

from core.identity import workspace_context as wc
from core.tools import tool_scoping as ts

FORBUDT_I_CHAT = [
    "operator_bash", "operator_channel", "operator_edit_file", "operator_multi_edit",
    "bash", "bash_session_run", "write_file", "edit_file", "checkpoint",
    "Task", "wait_agents", "integrate_agent_work", "review_agent_work",
    "followup_agent", "start_session", "activate_side_task", "commit_attributed",
]
BEVARET_I_CHAT = [
    "read_file", "search", "find_files", "git_log", "web_search", "web_fetch", "get_news",
    "recall", "search_memory", "mcp", "home_assistant", "vis_graf", "vaelg_flade",
    "load_more_tools", "get_weather", "calculate", "list_side_tasks",
]


@pytest.fixture()
def chat_principal():
    """Ejeren i en Chat-tur: rolle owner, scope chat."""
    tok = wc.set_context(workspace_name="bjorn", user_id="bjorn", role="owner", session_id="chat-bplus")
    with ts.tool_scope("chat"):
        yield
    wc.reset_context(tok)


def _alle_navne() -> list[str]:
    from core.tools.simple_tools import TOOL_DEFINITIONS

    return [d["function"]["name"] for d in TOOL_DEFINITIONS]


# ── 1. Katalog ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("bro", [False, True])
def test_owner_chat_catalog_is_b_plus_even_with_live_bridge(monkeypatch, bro):
    monkeypatch.setattr(ts, "_owner_has_live_bridge", lambda: bro)
    tilladt = ts.allowed_tool_names(role="owner", scope="chat", all_names=_alle_navne())
    assert not [n for n in FORBUDT_I_CHAT if n in tilladt]
    assert not [n for n in tilladt if n.startswith("operator_")]
    missing = [n for n in BEVARET_I_CHAT if n not in tilladt]
    assert not missing, f"B+ må ikke skære samtale-/read-only-værktøjer: {missing}"


def test_member_chat_catalog_has_no_shell_or_dispatch():
    tilladt = ts.allowed_tool_names(role="member", scope="chat", all_names=_alle_navne())
    assert not [n for n in FORBUDT_I_CHAT if n in tilladt]


def test_code_catalog_keeps_shell_and_dispatch():
    tilladt = ts.allowed_tool_names(role="owner", scope="code", all_names=_alle_navne())
    assert {"operator_bash", "Task", "integrate_agent_work", "activate_side_task"} <= tilladt


def test_load_more_tools_refuses_forbidden_names_as_chat_principal(chat_principal):
    from core.tools.load_more_tools import _tool_load_more_tools as exec_load_more_tools

    res = exec_load_more_tools({"names": ["operator_bash", "Task", "edit_file"]})
    assert res["status"] == "error"
    assert "not permitted in scope 'chat'" in res["error"]


# ── 2. Eksekveringsporten som Chat-principal ───────────────────────────────

@pytest.mark.parametrize("navn", FORBUDT_I_CHAT)
def test_execution_gate_denies_forbidden_tools_as_chat_principal(chat_principal, navn):
    from core.tools.chat_scope_gate import chat_scope_afvisning

    afvist = chat_scope_afvisning(navn, {})
    assert afvist and afvist["error"] == "tool_not_in_chat_scope"


def test_execute_tool_never_reaches_handler_for_operator_bash_in_chat(chat_principal, monkeypatch):
    from core.tools import simple_tools

    kaldt: list[str] = []
    monkeypatch.setitem(simple_tools._TOOL_HANDLERS, "operator_bash", lambda a: kaldt.append("KØRT") or {"status": "ok"})
    res = simple_tools.execute_tool("operator_bash", {"command": "id"})
    assert res["error"] == "tool_not_in_chat_scope"
    assert kaldt == []


def test_call_loaded_tool_cannot_smuggle_shell_into_chat(chat_principal):
    from core.services.simple_tool_executor import _prepare_call

    tc = {"function": {"name": "call_loaded_tool",
                       "arguments": {"navn": "operator_bash", "argumenter": {"command": "id"}}}}
    kind, payload = _prepare_call(tc, force=False, run_id="r", session_id="chat-bplus",
                                  user_message="x", controller=None, round_seen=set())
    assert kind == "result"
    assert payload["status"] == "gate_blocked" and payload["tool_name"] == "operator_bash"
    assert payload["result"]["gate_type"] == "chat_scope"


@pytest.mark.parametrize("args,tilladt", [
    ({"action": "status"}, True),
    ({"action": "tools", "server": "jarvis-nexus"}, True),
    ({"action": "call", "server": "jarvis-nexus", "tool": "nexus_proposals"}, True),
    ({"action": "call", "server": "home-assistant", "tool": "x"}, False),
    ({"action": "call", "server": "ukendt", "tool": "x"}, False),
    ({"action": "allow", "server": "jarvis-nexus"}, False),
    ({"action": "revoke", "server": "jarvis-nexus"}, False),
])
def test_generic_mcp_is_bounded_in_chat(chat_principal, args, tilladt):
    from core.tools.chat_scope_gate import chat_scope_afvisning

    assert (chat_scope_afvisning("mcp", args) is None) is tilladt


def test_gate_is_a_noop_outside_chat():
    from core.tools.chat_scope_gate import chat_scope_afvisning

    tok = wc.set_context(workspace_name="bjorn", user_id="bjorn", role="owner")
    try:
        with ts.tool_scope("code"):
            assert chat_scope_afvisning("operator_bash", {}) is None
            assert chat_scope_afvisning("mcp", {"action": "allow"}) is None
        assert chat_scope_afvisning("operator_bash", {}) is None  # intet scope = uændret
    finally:
        wc.reset_context(tok)


# ── 3. Sand kapabilitetssætning ────────────────────────────────────────────

def test_capability_sentence_is_derived_from_catalog(chat_principal, monkeypatch):
    from core.services.prompt_sections import chat_capability as cc

    sandt = cc.chat_capability_sentence_da()
    assert "Ingen shell" in sandt and "arbejdsdispatch" in sandt and "Nexus" in sandt

    # Kataloget får shell → sætningen må ikke længere benægte shell (genereret, ikke håndskrevet).
    monkeypatch.setattr(cc, "chat_catalog_names", lambda: frozenset({"web_search", "operator_bash"}))
    assert "shell" not in cc.chat_capability_sentence_da().split("Ingen")[-1] or "Ingen" not in cc.chat_capability_sentence_da()
    assert "generic shell" not in " ".join(cc.chat_capability_lines_en())


def test_chat_prompt_no_longer_claims_what_it_cannot_do(chat_principal):
    from core.services.prompt_sections.chat_mode import _visible_mode_orientation_instruction

    text = _visible_mode_orientation_instruction(compact=False) or ""
    assert "værktøjssættet er allerede skåret ned" not in text
    assert "afledt" not in text and "faktiske Chat-katalog" in text
    assert "operator_" not in text.lower()


# ── 4. Routing-hint: kildeorden + proportional verifikation ────────────────

@pytest.mark.parametrize("besked", [
    "hvad var det mit workspace sagde", "find seneste nyheder om pris på gpu", "hvordan har du det",
])
def test_chat_routing_hint_orders_sources_and_verifies_proportionally(besked):
    with ts.tool_scope("chat"):
        hint = ts.tool_routing_hint(besked)
    assert "kun ved eksplicit" not in hint and "kun når brugeren beder" not in hint
    assert "kildeorden" in hint or "Verifikation efter konsekvens" in hint
    for fund in ("nyheder", "priser", "versioner", "lov/regler", "personers roller"):
        assert fund in hint
    assert "loft" not in hint.lower()  # intet hårdt loft på antal opslag


# ── 5. Ét spørgeregelsæt ───────────────────────────────────────────────────

def test_one_question_policy_in_chat_rules_and_pragmatics():
    from core.services import chat_conversation_rules as rules
    from core.services.chat_question_policy import CHAT_QUESTION_POLICY
    from core.services.visible_chat_pragmatics import CHAT_MODE_HOW_I_TALK

    with ts.tool_scope("chat"):
        sektion = rules.section(compact=False) or ""
    assert sektion.count(CHAT_QUESTION_POLICY) == 1
    assert "højst ét spørgsmål" not in CHAT_MODE_HOW_I_TALK.lower()


def test_question_gate_frame_only_in_chat_when_approval_waits(monkeypatch):
    from core.services import chat_question_policy as qp

    ramme = (
        "Cognitive frame [clarify]: Question gate or approval gate is active — bounded inquiry mode\n"
        "- Time horizon: now — x\n- Continuity pressure: low"
    )
    with ts.tool_scope("chat"):
        monkeypatch.setattr(qp, "approval_waiting", lambda: False)
        ud = qp.filter_cognitive_frame(ramme)
        assert "Question gate" not in ud and "Time horizon" in ud
        monkeypatch.setattr(qp, "approval_waiting", lambda: True)
        assert qp.filter_cognitive_frame(ramme) == ramme
    with ts.tool_scope("code"):
        monkeypatch.setattr(qp, "approval_waiting", lambda: False)
        assert qp.filter_cognitive_frame(ramme) == ramme


# ── 6. Værkstedsregler ud af Chat-projektionen, Code uændret ───────────────

def test_workshop_rules_are_dropped_for_chat_only(monkeypatch):
    from core.services.prompt_mode_layout import filter_visible_rules

    monkeypatch.setenv("JARVIS_PROMPT_MODE_LAYOUT_V2", "1")
    tekst = "\n".join([
        "Visible chat guidance rules:",
        "- **Honesty of action:** behold",
        "- **Desk + PWA er én kilde, to leverancer:** byg begge",
        "- **Målefælder — verificér målingen, ikke tallet:** patch",
        "- **UI og frontend:** se det rendere",
        "- **I don't end the conversation:** chat only",
    ])
    chat = filter_visible_rules(tekst, scope="chat") or ""
    assert "Honesty of action" in chat and "I don't end" in chat
    assert "Desk + PWA" not in chat and "Målefælder" not in chat and "UI og frontend" not in chat
    code = filter_visible_rules(tekst, scope="code") or ""
    assert "Desk + PWA" in code and "Målefælder" in code and "UI og frontend" in code
    assert "I don't end" not in code
