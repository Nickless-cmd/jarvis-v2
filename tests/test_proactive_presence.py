from datetime import UTC, datetime, timedelta
from core.services.proactive_presence import claim_opening
from core.services.chat_flow_preferences import set_chat_flow_state


def test_opening_opt_in_quiet_hours_and_cross_device_claim(isolated_runtime, monkeypatch):
    from core.services import notifikationer_hydrering as notifications
    called=[]
    monkeypatch.setattr(notifications,'feed',lambda uid,**kw: called.append((uid,kw)) or [{'slags':'approval'}])
    now=datetime(2026,12,9,10,tzinfo=UTC)
    assert claim_opening(user_id='u',now=now)['reason']=='disabled'
    set_chat_flow_state('user:u',presence_enabled=True,presence_timezone='Europe/Copenhagen')
    assert claim_opening(user_id='u',now=now,composing=True)['reason']=='attention'
    assert claim_opening(user_id='u',now=now)['pending']==1
    assert called==[('u',{'er_owner':False})]
    assert claim_opening(user_id='u',now=now)['reason']=='deduplicated'
    assert claim_opening(user_id='u',now=now+timedelta(hours=5))['shown']
    assert claim_opening(user_id='u',now=datetime(2026,12,9,23,tzinfo=UTC))['reason']=='quiet_hours'
    assert claim_opening(user_id='other',now=now)['reason']=='disabled'
    assert claim_opening(user_id='u',now=now+timedelta(days=1))['greeting']=='Godmorgen'


def test_active_turn_suppresses_opening(isolated_runtime):
    from core.runtime.db import connect
    set_chat_flow_state('user:u',presence_enabled=True,quiet_start=0,quiet_end=0)
    with connect() as conn:
        conn.execute("INSERT INTO visible_runs(run_id,lane,provider,model,status,finished_at,user_id) VALUES ('r','visible','test','test','running','','u')")
        conn.commit()
    assert claim_opening(user_id='u')['reason']=='active_turn'


def test_continuous_presence_is_not_a_return_after_four_hours(isolated_runtime, monkeypatch):
    from core.services.proactive_presence import note_foreground_presence
    from core.services import notifikationer_hydrering as notifications
    monkeypatch.setattr(notifications,'feed',lambda *a,**kw: [])
    now=datetime(2026,12,9,10,tzinfo=UTC)
    set_chat_flow_state('user:u',presence_enabled=True,quiet_start=0,quiet_end=0)
    assert claim_opening(user_id='u',now=now)['shown']
    for minutes in range(10,301,10):
        note_foreground_presence('u',now=now+timedelta(minutes=minutes))
    assert claim_opening(user_id='u',now=now+timedelta(hours=5))['reason']=='deduplicated'
    note_foreground_presence('u',now=now+timedelta(hours=6))
    assert claim_opening(user_id='u',now=now+timedelta(hours=6))['greeting']=='Velkommen tilbage'
    assert claim_opening(user_id='u',now=now+timedelta(hours=6))['reason']=='deduplicated'
