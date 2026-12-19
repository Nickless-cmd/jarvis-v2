"""Muse producers through the real queue, spam gate and chat persistence."""
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest


@pytest.mark.parametrize('producer', ['conversation_lookback', 'scheduled_overview'])
@pytest.mark.parametrize('chat_available', [True, False])
def test_producer_delivery_keeps_candidate_until_a_surface_accepts(
    isolated_runtime, monkeypatch, tmp_path, producer, chat_available,
):
    from core.identity import users
    from core.runtime.db import connect
    from core.runtime.runtime_json_io import write_runtime_merged
    from core.services import conversation_lookback, scheduled_overview, proactivity_bridge as bridge
    from core.services import notification_router, notification_bridge, proactive_candidates
    from core.services import action_router

    owner, sid = 'muse-owner', f'chat-muse-{producer}-{chat_available}'
    users.add_user(discord_id=owner, name='Owner', role='owner', workspace='owner-ws')
    monkeypatch.setattr('core.services.discord_config.load_discord_config',
                        lambda: {'owner_discord_id': 'different-discord-owner'})
    monkeypatch.setattr(action_router, '_storage_path', lambda: tmp_path / 'actions.json')
    write_runtime_merged({f'{producer}_enabled': True})
    now = datetime.now(UTC)
    with connect() as conn:
        conn.execute('INSERT INTO chat_sessions(session_id,title,created_at,updated_at,owner_user_id) VALUES(?,?,?,?,?)',
                     (sid, 'test', now.isoformat(), now.isoformat(), owner))
        conn.execute('INSERT INTO chat_messages(message_id,session_id,role,content,user_id,workspace_name,created_at) VALUES(?,?,?,?,?,?,?)',
                     ('muse-question', sid, 'user', 'Hvad blev der af MUSE_DELIVERY_PROBE?', owner,
                      'owner-ws', (now - timedelta(hours=2)).isoformat()))
        if producer == 'scheduled_overview':
            conn.execute('INSERT INTO scheduled_tasks(task_id,focus,source,status,run_at,created_at,updated_at,scheduled_for_user_id) VALUES(?,?,?,?,?,?,?,?)',
                         ('muse-overview', 'MUSE_DELIVERY_PROBE', 'test', 'pending', now.isoformat(),
                          now.isoformat(), now.isoformat(), owner))

    if producer == 'conversation_lookback':
        result = conversation_lookback.tick()
    else:
        morning = now.astimezone(ZoneInfo('Europe/Copenhagen')).replace(hour=7, minute=0)
        result = scheduled_overview.tick(now_local=morning)
    assert result['status'] == 'candidate', result
    assert result['result']['status'] == 'added', result
    candidate_id = result['result']['candidate_id']
    assert proactive_candidates.list_pending(user_id=owner)[0]['candidate_id'] == candidate_id
    assert bridge._owner_uid() == owner

    # Environment only: the owner is away, outside quiet hours, external push
    # is unavailable. The real spam gate, queue and chat path stay in place.
    monkeypatch.setattr(bridge, '_owner_presence', lambda _: (False, 7200))
    monkeypatch.setattr(notification_router, 'is_quiet_hours', lambda *_: False)
    monkeypatch.setattr(notification_router, 'route_proactive_notification',
                        lambda *_: {'delivered': False, 'channel': 'failed'})
    if not chat_available:
        monkeypatch.setattr(notification_bridge, 'send_session_notification',
                            lambda *_, **__: {'status': 'blocked'})
    outcome = bridge.run_proactivity_bridge_tick()
    with connect() as conn:
        status = conn.execute('SELECT status FROM proactive_candidates WHERE candidate_id=?',
                              (candidate_id,)).fetchone()[0]
        delivered = conn.execute('SELECT content FROM chat_messages WHERE session_id=? AND role=?',
                                 (sid, 'assistant')).fetchall()
    if chat_available:
        assert outcome['action'] == 'surfaced_digest', outcome
        assert status == 'surfaced'
        assert len(delivered) == 1 and 'MUSE_DELIVERY_PROBE' in delivered[0][0]
    else:
        assert outcome['action'] == 'delivery_failed', outcome
        assert status == 'pending'
        assert delivered == []


def test_chat_delivery_rejects_recipient_different_from_session_owner(isolated_runtime, monkeypatch):
    from core.identity import users
    from core.services import notification_bridge, proactivity_bridge as bridge

    users.add_user(discord_id='source-owner', name='Owner', role='owner', workspace='owner-ws')
    attempts = []
    monkeypatch.setattr(bridge, '_sidst_aktive_samtale', lambda *_: 'chat-owned-by-source-owner')
    monkeypatch.setattr(notification_bridge, 'send_session_notification',
                        lambda *a, **kw: attempts.append(kw) or {'status': 'ok'})
    assert bridge._persist_as_chat('different-discord-owner', 'PRIVATE_SOURCE_SENTINEL') == ''
    assert attempts == []
