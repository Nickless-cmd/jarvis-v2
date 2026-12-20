"""General preferences are fresh prompt instructions, not compliance verdicts."""
import pytest
from core.services import visible_chat_pragmatics as vp
from core.tools.tool_scoping import tool_scope

@pytest.fixture
def preferences(monkeypatch):
    from core.context import output_style as os
    from core.runtime import db_users
    state = {'a': 'concise', 'b': 'technical'}
    monkeypatch.setattr(os, 'rum_for_tur', lambda sid: sid or 'a')
    monkeypatch.setattr(os, 'hent_chat_style', lambda room: {**os.CHAT_STYLE_DEFAULTS, 'tone': 'direct' if room == 'a' else 'warm'})
    monkeypatch.setattr(os, 'hint_for_bruger', lambda room: 'STYLE:' + state[room])
    monkeypatch.setattr(db_users, 'get_user_row_by_workspace', lambda room: {'language': 'en' if room == 'a' else 'da'})
    return state

@pytest.mark.parametrize('mode', ['chat', 'code'])
@pytest.mark.parametrize('layout', [True, False])
def test_fresh_shared_preferences_without_chat_persona_in_code(preferences, monkeypatch, mode, layout):
    from core.services import prompt_mode_layout
    monkeypatch.setattr(prompt_mode_layout, 'mode_layout_v2_enabled', lambda: layout)
    with tool_scope(mode):
        a = vp.build_chat_mode_dynamic_tail('', message='Continue', session_id='a')
        b = vp.build_chat_mode_dynamic_tail('', message='Continue', session_id='b')
        preferences['a'] = 'adhd'
        changed = vp.build_chat_mode_dynamic_tail('', message='Continue', session_id='a')
    assert 'STYLE:concise' in a and 'STYLE:technical' not in a
    assert 'STYLE:technical' in b and 'STYLE:concise' not in b
    assert 'STYLE:adhd' in changed and 'STYLE:concise' not in changed
    assert 'English' in a and 'Dansk' in b
    assert 'Svar ligefremt' in a and 'Svar varmt' in b
    if mode == 'code':
        assert vp.CHAT_MODE_HOW_I_TALK not in a

@pytest.mark.parametrize('mode', ['chat', 'code'])
def test_actual_lean_and_compact_reconstruction(preferences, mode):
    from core.services.visible_followup_lean import build_lean_base_messages
    from core.context.kompaktering import mekanisk_opsummering
    with tool_scope(mode):
        tail = vp.build_chat_mode_dynamic_tail('base\n[SELF-MONITOR]\n' + 'noise ' * 100, message='Continue', session_id='a')
        compact = mekanisk_opsummering([{'role':'user','content':'old topic'}, {'role':'assistant','content':'old answer'}])
        rebuilt = vp.build_chat_mode_dynamic_tail(compact, message='Continue', session_id='a')
    messages = [{'role':'system','content':'identity'}, {'role':'system','content':tail}, {'role':'user','content':'Continue'}]
    lean, _ = build_lean_base_messages(messages)
    assert 'STYLE:concise' in lean[1]['content']
    assert 'English' in lean[1]['content']
    assert 'noise noise' not in lean[1]['content']
    assert 'STYLE:concise' in rebuilt and 'English' in rebuilt


def test_non_conversation_scope_unchanged(preferences):
    with tool_scope('unbound'):
        text = vp.build_chat_mode_dynamic_tail('base', message='Continue', session_id='a')
    assert 'STYLE:' not in text

@pytest.mark.parametrize('language, expected', [('auto', 'brugerens aktuelle sprog'), ('en', 'English'), ('da', 'Dansk'), ('invalid', 'Dansk')])
def test_actual_adhd_hint_and_language_precedence(monkeypatch, language, expected):
    from core.context import output_style as os
    from core.runtime import db_users
    monkeypatch.setattr(os, 'rum_for_tur', lambda sid: 'a')
    monkeypatch.setattr(os, 'hent_stil', lambda room: 'adhd')
    monkeypatch.setattr(os, 'hent_chat_style', lambda room: dict(os.CHAT_STYLE_DEFAULTS))
    monkeypatch.setattr(db_users, 'get_user_row_by_workspace', lambda room: {'language': language})
    with tool_scope('code'):
        text = vp.build_chat_mode_dynamic_tail('', message='Continue', session_id='a')
    assert 'Lead with the next action' in text
    assert 'gælder også ADHD-stilens generiske sprogadapter' in text
    assert expected in text.split('Sprog fra kontoindstillingen')[1]


def test_missing_language_row_defaults_without_cross_workspace_lookup(preferences, monkeypatch):
    from core.runtime import db_users
    seen = []
    def lookup(room):
        seen.append(room)
        return None
    monkeypatch.setattr(db_users, 'get_user_row_by_workspace', lookup)
    with tool_scope('code'):
        text = vp.build_chat_mode_dynamic_tail('', message='Continue', session_id='b')
    assert seen == ['b'] and 'Svar på Dansk' in text


def test_budgeted_assembly_readds_complete_preferences_in_protected_tail(isolated_runtime, monkeypatch, preferences):
    from core.context import output_style as os
    from core.services.visible_followup_lean import build_lean_base_messages
    hint = 'OUTPUT_STYLE_TEST ' * 2500
    monkeypatch.setattr(os, 'hint_for_bruger', lambda room: hint)
    pc = isolated_runtime.prompt_contract
    assembly = pc.build_visible_chat_prompt_assembly(provider='ollama', model='fixture', user_message='Continue', session_id='a')
    base = assembly.text.split(pc.DYNAMIC_TAIL_SENTINEL, 1)[1]
    with tool_scope('code'):
        tail = vp.build_chat_mode_dynamic_tail(base, message='Continue', session_id='a')
    messages = [{'role':'system','content':'identity'}, {'role':'system','content':tail}, {'role':'user','content':'Continue'}]
    lean, _ = build_lean_base_messages(messages)
    assert hint in tail and hint in lean[1]['content']

@pytest.mark.parametrize('existing', ['complete', 'absent', 'truncated'])
def test_exact_existing_hint_reused_and_survives_lean(preferences, monkeypatch, existing):
    from core.context import output_style as os
    from core.services.visible_followup_lean import build_lean_base_messages
    hint = 'CURRENT_OUTPUT_STYLE\n\n' + 'bounded action ' * 500
    monkeypatch.setattr(os, 'hint_for_bruger', lambda room: hint)
    prefix = {'complete':hint, 'absent':'', 'truncated':hint[:100]}[existing]
    with tool_scope('code'):
        tail = vp.build_chat_mode_dynamic_tail('base\n[SELF-MONITOR]\nnoise\n' + prefix, message='Continue', session_id='a')
    messages = [{'role':'system','content':'identity'}, {'role':'system','content':tail}, {'role':'user','content':'Continue'}]
    lean, _ = build_lean_base_messages(messages)
    assert tail.count(hint.strip()) == 1
    assert lean[1]['content'].count(hint.strip()) == 1
    assert 'noise' not in lean[1]['content']


@pytest.mark.parametrize('mode', ['chat', 'code'])
def test_explicit_preferences_override_mimicry_and_generic_defaults(preferences, mode):
    from core.services.chat_response_policy import CHAT_PREFERENCE_PRECEDENCE
    with tool_scope(mode):
        text = vp.build_chat_mode_dynamic_tail('', message='Haha 😂 fuck 😂', session_id='a')
    assert CHAT_PREFERENCE_PRECEDENCE in text
    assert 'Niveau 5 i hierarkiet ovenfor' not in text
    assert 'går foran generelle stilstandarder' in text
    assert 'signaler kan udfylde adaptive valg og udtrykkelige betingelser i et fast valg' in text
    assert 'kode, citater, kilder og data' in text


def test_preference_precedence_survives_lean_and_compaction(preferences):
    from core.services.chat_response_policy import CHAT_PREFERENCE_PRECEDENCE
    from core.services.visible_followup_lean import build_lean_base_messages
    from core.context.kompaktering import mekanisk_opsummering
    for mode in ('chat', 'code'):
        history = mekanisk_opsummering([{'role':'user','content':'old'}, {'role':'assistant','content':'old'}])
        with tool_scope(mode):
            tail = vp.build_chat_mode_dynamic_tail(history, message='Continue', session_id='a')
        lean, _ = build_lean_base_messages([{'role':'system','content':'identity'}, {'role':'system','content':tail}])
        assert CHAT_PREFERENCE_PRECEDENCE in lean[1]['content']


@pytest.mark.parametrize('user_prompt', ['Ret fejlen i denne kode', 'Oversæt dette citat', 'Gengiv kilden ordret'])
def test_style_preservation_does_not_forbid_requested_transformation(preferences, user_prompt):
    with tool_scope('code'):
        text = vp.build_chat_mode_dynamic_tail('', message=user_prompt, session_id='a')
    assert 'Stiltilpasning må ikke omskrive kode, citater, kilder og data' in text
    assert 'udfør dog de ændringer, oversættelser og transformationer, brugeren beder om' in text


@pytest.mark.parametrize('choice, expected', [('comfortable', 'Spejl gerne ét naturligt bandeord'), ('avoid', 'Undgå bandeord og kraftsprog')])
def test_turn_signal_respects_conditions_of_fixed_choice(preferences, monkeypatch, choice, expected):
    from core.context import output_style as os
    monkeypatch.setattr(os, 'hent_chat_style', lambda room: {**os.CHAT_STYLE_DEFAULTS, 'profanity':choice})
    with tool_scope('chat'):
        text = vp.build_chat_mode_dynamic_tail('', message='Det er fandeme træls', session_id='a')
    assert expected in text
    assert 'signaler kan udfylde adaptive valg og udtrykkelige betingelser i et fast valg' in text
    assert 'må ikke tilsidesætte et eksplicit valg' in text
