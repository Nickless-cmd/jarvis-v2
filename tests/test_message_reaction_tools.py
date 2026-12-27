from core.runtime.db import connect
from core.services import message_feedback as mf
from core.services.chat_flow_preferences import set_chat_flow_state
from core.tools.message_reaction_tools import react_to_message
from tests.test_message_feedback import _feedback_message


def test_expression_uses_existing_turn_and_ignores_later_message(isolated_runtime):
    _feedback_message('before', 's', 'u', role='user')
    _feedback_message('later', 's', 'u', role='user')
    with connect() as conn:
        conn.execute("UPDATE chat_messages SET created_at='2026-12-09T10:00:00Z' WHERE message_id='before'")
        conn.execute("UPDATE chat_messages SET created_at='2026-12-09T10:02:00Z' WHERE message_id='later'")
        conn.execute("INSERT INTO visible_runs(run_id,lane,provider,model,status,started_at,finished_at,user_id,session_id,tool_scope) VALUES ('r','visible','test','test','running','2026-12-09T10:01:00Z','','u','s','chat')")
        conn.commit()
    args = {'_runtime_session_id': 's', '_runtime_user_id': 'u', '_runtime_turn_id': 'r', 'reaction': '😄'}
    assert react_to_message(args)['status'] == 'ok'
    assert mf.jarvis_reaktioner_for_session(session_id='s', user_id='u') == {'before': '😄'}
    assert mf.reaktionshistorik_for_session(session_id='s', user_id='u') == []
    assert react_to_message(args)['changed'] is False
    assert react_to_message({**args, '_runtime_user_id': 'other'})['status'] == 'error'
    set_chat_flow_state('user:u', message_reactions_enabled=False)
    assert react_to_message(args)['status'] == 'disabled'
    assert react_to_message({'reaction': '😄'})['status'] == 'error'


def test_expression_registered_in_chat_and_code():
    from core.tools.simple_tools import _TOOL_HANDLERS, TOOL_DEFINITIONS
    from core.tools.tool_scoping import CHAT_MODE_TOOLS_BASE, CODE_MODE_TOOLS_BASE
    assert _TOOL_HANDLERS['react_to_message'] is react_to_message
    assert sum(d['function']['name'] == 'react_to_message' for d in TOOL_DEFINITIONS) == 1
    assert 'react_to_message' in CHAT_MODE_TOOLS_BASE
    assert 'react_to_message' in CODE_MODE_TOOLS_BASE


def test_both_mode_prompts_guide_the_reaction():
    """Reaktionen var usynlig i prompten og blev derfor kun en afsluttende gestus.

    Målt 10/12-2026: værktøjet stod i både CHAT_MODE_TOOLS_BASE og
    CODE_MODE_TOOLS_BASE, men `react_to_message` var nævnt NUL steder i
    prompt-sektionerne. En capability ingen prompt beder om, bliver ikke brugt —
    samme fejlform som `vis_graf` (0,29 % af alle kald) og mermaid-rendereren.
    """
    from core.services.prompt_sections.chat_mode import _chat_tone_content
    from core.services.prompt_sections.code_mode import base_section
    from core.tools.tool_scoping import tool_scope

    chat = _chat_tone_content(compact=False)
    with tool_scope("code"):
        code = base_section(compact=False) or ""

    assert "react_to_message" in chat, "chat mode beder ikke om reaktionen"
    assert "react_to_message" in code, "code mode beder ikke om reaktionen"
    assert "første udtryk" in chat, "chat-reglen siger ikke at den hører tidligt"
    assert "tidligt" in code, "code-reglen siger ikke at den hører tidligt"


def test_reactions_remain_contextual_in_compact_and_full_prompts():
    from core.services.prompt_sections.chat_mode import _chat_tone_content
    from core.services.prompt_sections.code_mode import base_section
    from core.tools.message_reaction_tools import MESSAGE_REACTION_TOOL_DEFINITIONS
    from core.tools.tool_scoping import tool_scope

    for compact in (True, False):
        with tool_scope("code"):
            code = base_section(compact=compact) or ""
        for section in (code, _chat_tone_content(compact=compact)):
            rule = next(line for line in section.splitlines() if "react_to_message" in line)
            assert all(word in rule for word in ("tidligt", "små", "opgave", "rutinebeskeder"))

    description = MESSAGE_REACTION_TOOL_DEFINITIONS[0]["function"]["description"]
    assert "small wins" in description and "sparingly" not in description
    assert "carry out the task" in description and "Skip routine" in description
