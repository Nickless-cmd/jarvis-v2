import json
from core.services import reaction_review as rr, message_feedback as mf
from core.services import self_review_unified as sr
from core.services.chat_flow_preferences import set_chat_flow_state
from core.runtime.db import connect
from tests.test_message_feedback import _feedback_message


def _evidence():
    _feedback_message('question','s','u',role='user')
    _feedback_message('answer','s','u')
    set_chat_flow_state('user:u',reaction_learning_enabled=True)
    mf.sæt_reaktion(message_id='answer',session_id='s',user_id='u',reaction='😂')
    return rr.collect_evidence('u','s')


def test_scope_ambiguity_absence_assistant_and_retraction(isolated_runtime):
    evidence = _evidence()
    assert evidence['observations'][0]['reaction']=='😂'
    assert rr.collect_evidence('other','s') == {}
    assert rr.collect_evidence('u','other') == {}
    prompt=rr.review_prompt(evidence)
    assert 'Absence is unknown' in prompt
    assert 'single event cannot support' in prompt
    assert evidence['objective_outcome']=='unknown'
    mf.registrer_jarvis_reaktion(message_id='question',session_id='s',scope_user_id='u',reaction='🤔')
    assert rr.collect_evidence('u','s')['digest']==evidence['digest']
    mf.sæt_reaktion(message_id='answer',session_id='s',user_id='u',reaction='')
    assert rr.collect_evidence('u','s')=={}


def test_scheduled_review_private_encrypted_and_reversible(isolated_runtime,monkeypatch):
    evidence=_evidence()
    import core.services.daemon_llm as llm
    calls=[]
    def respond(prompt,**kwargs):
        calls.append(kwargs)
        return json.dumps({'interpretations':['Maybe laughing at the bug'],'hypotheses':['unsupported single-event suggestion'],
                           'counterevidence':['No explicit preference'],'uncertainty':'ambiguous'})
    monkeypatch.setattr(llm,'quality_daemon_llm_call',respond)
    result=sr.maybe_run_self_review(min_hours_between=24)
    assert result['outcome']=='completed'
    assert len(calls)==1
    assert calls[0]['daemon_name']=='self_review_unified'
    assert sr.list_self_reviews()==[]
    stored=rr.read_reviews('u','s')
    assert len(stored)==1 and stored[0]['applied'] is False
    assert stored[0]['hypotheses']==[]
    assert rr.read_reviews('other','s')==[]
    with connect() as conn:
        row=conn.execute('SELECT lessons_json,input_summary FROM cognitive_self_reviews').fetchone()
    assert json.loads(row['lessons_json'])[0].startswith('enc:v1:')
    assert 'Maybe laughing' not in row['lessons_json']+row['input_summary']
    assert sr.maybe_run_self_review()['reason']=='cadence_not_met'
    assert len(calls)==1
    mf.sæt_reaktion(message_id='answer',session_id='s',user_id='u',reaction='🤔')
    assert rr.read_reviews('u','s')==[]
    assert rr.collect_evidence('u','s')['digest'] != evidence['digest']


def test_disable_source_edit_and_during_inference_retract(isolated_runtime,monkeypatch):
    evidence=_evidence()
    sr._ensure_table()
    import core.services.daemon_llm as llm
    def respond(*args,**kwargs):
        mf.sæt_reaktion(message_id='answer',session_id='s',user_id='u',reaction='')
        return '{"interpretations":["uncertain"]}'
    monkeypatch.setattr(llm,'quality_daemon_llm_call',respond)
    assert rr.run_review(evidence)['reason']=='evidence_changed'
    with connect() as conn:
        assert conn.execute('SELECT COUNT(*) FROM cognitive_self_reviews').fetchone()[0]==1
    assert rr.read_reviews('u','s') == []
    mf.sæt_reaktion(message_id='answer',session_id='s',user_id='u',reaction='😂')
    before=rr.collect_evidence('u','s')['digest']
    with connect() as conn:
        conn.execute("UPDATE chat_messages SET content='Actually that is incorrect' WHERE message_id='question'")
        conn.commit()
    assert rr.collect_evidence('u','s')['digest']!=before
    set_chat_flow_state('user:u',reaction_learning_enabled=False)
    assert rr.collect_evidence('u','s')=={}


def test_failed_review_still_consumes_shared_cadence(isolated_runtime,monkeypatch):
    evidence=_evidence()
    import core.services.daemon_llm as llm
    calls=[]
    monkeypatch.setattr(llm,'quality_daemon_llm_call',lambda *a,**kw: calls.append(kw) or '')
    assert rr.run_review(evidence)['reason']=='no_valid_review'
    assert rr.run_review(evidence)['reason']=='cadence_not_met'
    assert len(calls)==1
    assert rr.read_reviews('u','s')==[]

