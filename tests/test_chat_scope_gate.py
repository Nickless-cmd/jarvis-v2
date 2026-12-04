"""Eksekveringsporten for Chat-scope (Chat Mode B+).

Porten er den anden halvdel af B+: kataloget skjuler schemas, men ejeren har
en åben ``is_tool_allowed``-port, så et hentet eller injiceret værktøjsnavn
kunne stadig udføres. ``chat_scope_afvisning`` lukker det på selve
eksekveringsvejen — og kun når scope er ``chat``.

Testene her kører som den faktiske Chat-principal (rolle + scope sat i
ContextVars), ikke ved at kalde en intern hjælper uden kontekst.
"""
from __future__ import annotations

import pytest

from core.identity import workspace_context as wc
from core.tools import tool_scoping as ts

FORBUDT_I_CHAT = [
    "operator_bash", "operator_channel", "operator_edit_file", "bash",
    "bash_session_run", "write_file", "edit_file", "checkpoint",
    "Task", "integrate_agent_work", "commit_attributed", "activate_side_task",
]


@pytest.fixture()
def chat_principal():
    """Ejeren i en Chat-tur: rolle owner, scope chat."""
    tok = wc.set_context(workspace_name="bjorn", user_id="bjorn", role="owner", session_id="chat-gate")
    with ts.tool_scope("chat"):
        yield
    wc.reset_context(tok)


@pytest.mark.parametrize("navn", FORBUDT_I_CHAT)
def test_gate_denies_forbidden_tools_in_chat(chat_principal, navn):
    from core.tools.chat_scope_gate import chat_scope_afvisning

    afvist = chat_scope_afvisning(navn, {})
    assert afvist and afvist["status"] == "error"
    assert afvist["error"] == "tool_not_in_chat_scope"


def test_gate_is_noop_outside_chat():
    """Code Mode og intet-scope må ikke rammes: porten er en ren no-op."""
    from core.tools.chat_scope_gate import chat_scope_afvisning

    tok = wc.set_context(workspace_name="bjorn", user_id="bjorn", role="owner")
    try:
        with ts.tool_scope("code"):
            assert chat_scope_afvisning("operator_bash", {}) is None
            assert chat_scope_afvisning("mcp", {"action": "allow"}) is None
        assert chat_scope_afvisning("operator_bash", {}) is None
    finally:
        wc.reset_context(tok)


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


def test_gate_fails_closed_when_role_cannot_be_read(chat_principal, monkeypatch):
    """Kan rollen ikke læses, må porten AFVISE — ikke udvide kataloget.

    ``allowed_tool_names`` tæller en tom rolle som OWNER, så en slugt
    rolle-fejl ville give bredere adgang. Porten skal derfor falde lukket:
    ``_role()`` lader fejlen gå videre til katalog-try'et, der afviser.
    """
    from core.identity import workspace_context
    from core.tools import chat_scope_gate

    def _braek() -> str:
        raise RuntimeError("rolle kunne ikke læses")

    monkeypatch.setattr(workspace_context, "effective_role", _braek)
    # Værktøjet er et der ellers ER tilladt i owner-chat, så testen måler
    # fallback-retningen og ikke blot at et forbudt navn afvises.
    afvist = chat_scope_gate.chat_scope_afvisning("read_file", {})
    assert afvist and afvist["error"] == "tool_not_in_chat_scope"


def test_gate_allows_read_only_tool_in_chat(chat_principal):
    from core.tools.chat_scope_gate import chat_scope_afvisning

    assert chat_scope_afvisning("read_file", {"path": "/tmp/x"}) is None
    assert chat_scope_afvisning("search", {"pattern": "x"}) is None
