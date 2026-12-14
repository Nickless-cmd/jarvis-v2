from unittest.mock import patch
from core.services.memory_recall_provenance import source_label


def test_unknown_timestamp_and_author_are_not_invented():
    assert source_label({'source':'brain','ref':'entry-1'})=='brain; ref=entry-1'
    assert source_label({'source':'chat','ref':'message-1','source_at':'2026-12-09','source_role':'user'})=='chat; ref=message-1; at=2026-12-09; author=user'


def test_visible_same_turn_prompt_preserves_source_and_uncertainty():
    from core.services.prompt_sections.memory_recall import _visible_memory_recall_bundle_section
    results=[{'source':'chat','text':'Use short explanations','ref':'message-1','source_at':'2026-12-09','source_role':'user'},
             {'source':'brain','text':'Possible connection to the deployment','ref':'entry-1','score':0.9}]
    with patch('core.services.recall.recall', return_value={'delivery_status':'delivered','results':results}), patch('core.services.prompt_sections.memory_recall._recent_tool_recall_lines',return_value=[]):
        section=_visible_memory_recall_bundle_section(session_id='s',user_message='deployment',compact=False)
    assert 'ref=message-1' in section and 'author=user' in section
    assert 'ref=entry-1' in section
    assert 'inference, not quotes' in section
    assert 'forget/disable' in section
