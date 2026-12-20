import pytest
from core.services.chat_response_constraints import constrain_response, constrain_current_response

@pytest.mark.parametrize('text', ['Hej 😀 igen 😃', 'Resultat 👍🏽 næste 👨‍👩‍👧‍👦', '# Hej 🚀\n\nSvar ✅'])
def test_rare_is_active_without_reminders_across_output_shapes(text):
    result = constrain_response(text, {'emoji': 'rare'})
    assert result.report['objective']['emoji_rare']['after'] == 1
    assert result.text != text
    assert constrain_response(result.text, {'emoji': 'rare'}).text == result.text

def test_protected_content_is_byte_exact():
    protected = ['```python\nprint("😀 😃 fuck")\n---\n---\n```', '`😀 😃`', '$😀 😃$', '> 😀 😃 fuck', '[😀 😃](https://example.test)', '“😀 😃 fuck”']
    for value in protected:
        result = constrain_response(value, {'emoji': 'rare', 'profanity': 'avoid'})
        assert result.text == value

def test_inline_code_does_not_exempt_surrounding_prose():
    result = constrain_response('😀 `😃 😂` 😁', {'emoji': 'rare'})
    assert result.text == '😀 `😃 😂` '

def test_hr_limit_preserves_setext_and_fences():
    text = 'Title\n---\n\nA\n\n---\n\nB\n\n***\n\nC'
    result = constrain_response(text, {})
    assert result.text == 'Title\n---\n\nA\n\n---\n\nB\n\n\n\nC'
    assert result.report['objective']['horizontal_rules']['after'] == 1

def test_semantic_requirements_are_not_regex_success():
    result = constrain_response('# Heading\n\nA serious technical result.', {'emoji': 'expressive', 'profanity': 'avoid', 'tone': 'warm'})
    assert result.text.startswith('# Heading')
    assert result.report['semantic']['expressive_suitability'] == 'unmeasured'
    assert result.report['semantic']['tone'] == 'unmeasured'
    assert result.report['objective']['heading_emoji']['missing'] == 1
    assert result.report['version']

def test_profanity_is_measured_without_corrupting_factual_discussion():
    result = constrain_response('The term fuck is discussed here.', {'profanity': 'avoid'})
    assert result.text == 'The term fuck is discussed here.'
    assert result.report['objective']['profanity_lexicon']['matches'] == 1
    assert result.report['semantic']['profanity_context'] == 'unmeasured'

def test_bounded_input_is_not_claimed_compliant():
    result = constrain_response('x' * 100001, {'emoji': 'rare'})
    assert result.report['status'] == 'unmeasured_size_limit'

def test_current_settings_refresh_and_principal_isolation(monkeypatch):
    from core.context import output_style
    from core.identity.workspace_context import set_context, reset_context
    from core.tools.tool_scoping import tool_scope
    profiles = {'alice': {'emoji': 'rare'}, 'bob': {'emoji': 'adaptive'}}
    monkeypatch.setattr(output_style, 'hent_chat_style', lambda workspace: dict(profiles[workspace]))
    monkeypatch.setattr(output_style, 'rum_for_tur', lambda session: session or 'alice')
    with tool_scope('chat'):
        for principal in ('alice', 'bob', 'alice'):
            token = set_context(workspace_name=principal, user_id=principal, session_id=principal)
            try:
                expected = '😀 ' if principal == 'alice' else '😀 😃'
                assert constrain_current_response('😀 😃').text == expected
            finally:
                reset_context(token)
        profiles['alice']['emoji'] = 'adaptive'
        assert constrain_current_response('😀 😃', session_id='alice').text == '😀 😃'
    with tool_scope('code'):
        assert constrain_current_response('😀 😃', session_id='alice').report['status'] == 'inactive_scope'

def test_multiline_math_quotes_and_source_references_are_immutable():
    text = "😀\n\n$$\n😃 😂\n$$\n\n'😃 😂'\n\n[reference]: https://example.test/😃😂"
    assert constrain_response(text, {'emoji': 'rare'}).text == text

def test_unrelated_prior_calls_do_not_change_next_turn():
    profile = {'emoji': 'rare'}
    expected = constrain_response('😀 😃', profile)
    for _ in range(120):
        constrain_response('Long earlier discussion. ' * 100 + '😃', {'emoji': 'adaptive'})
    assert constrain_response('😀 😃', profile) == expected

def test_multiline_source_quote_and_math_starting_on_same_line_are_protected():
    text = '😀\n\n“a source\n😃 😂\nends here”\n\n$$x=\n😃 😂\n$$'
    assert constrain_response(text, {'emoji': 'rare'}).text == text

def test_delivery_normalizer_enforces_current_settings_before_no_bold_early_return(monkeypatch):
    from core.context import output_style
    from core.identity.workspace_context import set_context, reset_context
    from core.services.prosa_struktur_guard import ret_pseudo_overskrift
    from core.tools.tool_scoping import tool_scope
    profiles = {'alice': {'emoji': 'rare'}, 'bob': {'emoji': 'adaptive'}}
    monkeypatch.setattr(output_style, 'hent_chat_style', lambda workspace: dict(profiles[workspace]))
    with tool_scope('chat'):
        for principal in ('alice', 'bob', 'alice'):
            token = set_context(workspace_name=principal, user_id=principal)
            try:
                expected = '😀 ' if principal == 'alice' else '😀 😃'
                assert ret_pseudo_overskrift('😀 😃') == expected
            finally:
                reset_context(token)
        profiles['alice']['emoji'] = 'adaptive'
        token = set_context(workspace_name='alice', user_id='alice')
        try:
            assert ret_pseudo_overskrift('😀 😃') == '😀 😃'
        finally:
            reset_context(token)
    with tool_scope('code'):
        assert ret_pseudo_overskrift('😀 😃') == '😀 😃'


def test_delivery_normalizer_keeps_existing_spacing_when_settings_lookup_fails(monkeypatch):
    from core.context import output_style
    from core.services.prosa_struktur_guard import ret_pseudo_overskrift
    from core.tools.tool_scoping import tool_scope
    def unavailable(_workspace):
        raise RuntimeError('settings unavailable')
    monkeypatch.setattr(output_style, 'hent_chat_style', unavailable)
    with tool_scope('chat'):
        assert ret_pseudo_overskrift('**Note!** Read this.') == '**Note!**\n\nRead this.'


def test_report_discloses_partial_prose_coverage_and_never_full_compliance():
    result = constrain_response("Don't erase quoted source 😃 😂", {'emoji': 'rare'})
    assert result.report['status'] == 'partial_protected_content'
    assert result.report['coverage']['scope'] == 'unprotected_prose_only'
    assert result.report['coverage']['inspected_characters'] == 0
    assert result.report['coverage']['excluded_characters'] == len(result.text)
    assert result.report['objective']['emoji_rare']['scope'] == 'unprotected_prose_only'
