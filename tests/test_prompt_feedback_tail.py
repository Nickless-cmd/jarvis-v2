"""Exercise the shared visible-prompt tail with live scoped feedback storage."""
import ast
import json
from pathlib import Path

from core.services import prompt_feedback_tail as tail, reaction_review as rr
from core.services import message_feedback as mf
from core.services.chat_flow_preferences import set_chat_flow_state
from tests.test_reaction_review import _evidence
from tests.test_message_feedback import _feedback_message


def test_live_tail_review_survives_next_turn_and_retracts(isolated_runtime, monkeypatch):
    evidence = _evidence()
    import core.services.daemon_llm as llm
    monkeypatch.setattr(llm, 'quality_daemon_llm_call', lambda *a, **kw: json.dumps({
        'interpretations': ['Could be laughing at the bug'], 'uncertainty': 'ambiguous'}))
    assert rr.run_review(evidence)['outcome'] == 'completed'
    _feedback_message('next-question', 's', 'u', role='user')
    assert rr.collect_evidence('u', 's')['digest'] == evidence['digest']
    # Prompt assembly must not ask the model to review again.
    monkeypatch.setattr(llm, 'quality_daemon_llm_call', lambda *a, **kw: (_ for _ in ()).throw(AssertionError('extra inference')))
    assembled, derived, errors = [], [], []
    tail.append_reaction_feedback(assembled, 's', derived, lambda *args: errors.append(args))
    assert not errors
    assert len(assembled) == 1 and len(derived) == 1
    assert 'Could be laughing at the bug' in assembled[0]
    assert 'ambiguous' in assembled[0] and 'Nyere beskeder' in assembled[0]
    assert '😂' in assembled[0] and 'next-question' not in assembled[0]
    mf.sæt_reaktion(message_id='answer', session_id='s', user_id='u', reaction='')
    assert rr.prompt_section('u', 's') == ''


def test_tail_optout_foreign_scope_and_assistant_reactions(isolated_runtime, monkeypatch):
    _evidence()
    import core.identity.workspace_context as wc
    monkeypatch.setattr(wc, 'current_user_id', lambda: 'other')
    assembled = []
    tail.append_reaction_feedback(assembled, 's', [], lambda *args: None)
    assert assembled == []
    assert rr.prompt_section('other', 's') == ''
    mf.registrer_jarvis_reaktion(message_id='question', session_id='s', scope_user_id='u', reaction='🤔')
    assert '🤔' not in rr.prompt_section('u', 's')
    set_chat_flow_state('user:u', reaction_learning_enabled=False)
    assert rr.prompt_section('u', 's') == ''


def test_memory_group_preserves_provenance(monkeypatch):
    import core.services.context_proveniens as provenance
    seen = []
    monkeypatch.setattr(provenance, 'marker_memory_i_kontekst', lambda *a: seen.append(a))
    assembled = []
    tail.append_memory_group(assembled, ['memory'], 's', lambda *args: None)
    assert assembled == [tail.MEMORY_GROUP_HEADER, 'memory']
    tail.append_memory_group([], [], 's', lambda *args: None)
    assert seen == [('s', 1), ('s', 0)]


def test_shared_prompt_builder_wires_feedback_only_to_dynamic_tail():
    tree = ast.parse(Path('core/services/prompt_contract.py').read_text())
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)
             and isinstance(node.func, ast.Name) and node.func.id == 'append_reaction_feedback']
    assert len(calls) == 1
    assert isinstance(calls[0].args[0], ast.Name) and calls[0].args[0].id == '_dyn_tail'
