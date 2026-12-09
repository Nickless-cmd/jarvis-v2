from datetime import UTC, datetime
from core.runtime.db import connect
from core.services import contextual_followups as cf
from core.services.chat_flow_preferences import set_chat_flow_state
from tests.test_message_feedback import _feedback_message


def _turn():
    with connect() as conn:
        conn.execute("INSERT INTO visible_runs(run_id,lane,provider,model,status,started_at,finished_at,user_id,session_id,tool_scope) VALUES ('r','visible','test','test','running',?,'','u','s','chat')", (datetime.now(UTC).isoformat(),))
        conn.commit()
    set_chat_flow_state('user:u',followups_enabled=True)


def test_followups_wait_for_bound_final_and_claim_once(isolated_runtime):
    _turn()
    result=cf.save_followups(session_id='s',user_id='u',run_id='r',suggestions=['Vis tests','Sammenlign ændringer'])
    assert result == {'status':'ok','count':2}
    assert cf.read_followups(session_id='s',user_id='u') == {'suggestions':[]}
    _feedback_message('answer','s','u')
    cf.bind_followups('answer','r')
    assert cf.read_followups(session_id='s',user_id='u') == {'suggestions':[]}
    with connect() as conn:
        conn.execute("UPDATE visible_runs SET status='completed',finished_at=? WHERE run_id='r'", (datetime.now(UTC).isoformat(),))
        conn.commit()
    row=cf.read_followups(session_id='s',user_id='u')
    assert row['message_id']=='answer'
    assert cf.read_followups(session_id='s',user_id='other') == {'suggestions':[]}
    assert cf.read_followups(session_id='other',user_id='u') == {'suggestions':[]}
    assert cf.claim_followup(session_id='s',user_id='u',suggestion_id=row['id'],index=1) == {'status':'ok','text':'Sammenlign ændringer'}
    assert cf.claim_followup(session_id='s',user_id='u',suggestion_id=row['id'],index=1) == {'status':'stale'}


def test_disabled_invalid_and_new_turn_suppress_choices(isolated_runtime):
    _turn()
    args=dict(session_id='s',user_id='u',run_id='r')
    assert cf.save_followups(**args,suggestions=['/compact'])['status']=='error'
    assert cf.save_followups(**args,suggestions=['x']*4)['status']=='error'
    assert cf.save_followups(**{**args,'user_id':'other'},suggestions=['x'])['status']=='disabled'
    assert cf.save_followups(**args,suggestions=['Vis tests'])['status']=='ok'
    _feedback_message('answer','s','u')
    cf.bind_followups('answer','r')
    with connect() as conn:
        conn.execute("UPDATE visible_runs SET status='completed',finished_at=? WHERE run_id='r'",(datetime.now(UTC).isoformat(),))
        conn.commit()
    assert cf.read_followups(session_id='s',user_id='u')['suggestions']
    _feedback_message('next-user','s','u',role='user')
    assert cf.read_followups(session_id='s',user_id='u') == {'suggestions':[]}
    set_chat_flow_state('user:u',followups_enabled=False)
    assert cf.save_followups(**args,suggestions=['x'])['status']=='disabled'
