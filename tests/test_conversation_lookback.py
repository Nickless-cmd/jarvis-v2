"""Tilbageblik efter stilhed: udtræk, trigger og tavshed som standard."""
from datetime import datetime, timedelta, timezone

from core.services.conversation_lookback import (
    Message,
    build_candidate_text,
    extract_open_loops,
    should_look_back,
    tick,
)

NOW = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)


def msg(role, text, minutes_ago=60, mid="m1", session="s1"):
    return Message(
        role=role, text=text, created_at=NOW - timedelta(minutes=minutes_ago),
        message_id=mid, session_id=session, user_id="bjorn",
    )


def test_loader_uses_session_owner_and_workspace_not_message_authors(isolated_runtime):
    from core.identity import users
    from core.runtime.db import connect
    from core.services import conversation_lookback as lookback

    users.add_user(discord_id='lookback-owner', name='Owner', role='owner', workspace='owner-ws')
    with connect() as conn:
        for sid, owner in [('chat-own', 'lookback-owner'), ('chat-member', 'member'),
                           ('chat-legacy', ''), ('auto-heartbeat-probe', 'lookback-owner')]:
            conn.execute('INSERT INTO chat_sessions(session_id,title,created_at,updated_at,owner_user_id) VALUES(?,?,?,?,?)',
                         (sid, 'test', NOW.isoformat(), NOW.isoformat(), owner))
        rows = [
            ('chat-own', 'user', 'OWN_QUESTION?', 'lookback-owner', 'owner-ws'),
            ('chat-own', 'assistant', 'Jeg vender tilbage med OWN_PROMISE.', 'runtime', 'owner-ws'),
            ('chat-own', 'tool', 'FOREIGN_TOOL', 'lookback-owner', 'owner-ws'),
            ('chat-own', 'user', 'FOREIGN_WORKSPACE?', 'lookback-owner', 'member-ws'),
            ('chat-member', 'user', 'FOREIGN_SESSION?', 'lookback-owner', 'owner-ws'),
            ('chat-legacy', 'user', 'OWNERLESS_SESSION?', 'lookback-owner', 'owner-ws'),
            ('auto-heartbeat-probe', 'user', 'AUTONOMOUS_PROMPT?', 'lookback-owner', 'owner-ws'),
        ]
        for i, (sid, role, content, uid, ws) in enumerate(rows):
            conn.execute('INSERT INTO chat_messages(message_id,session_id,role,content,user_id,workspace_name,created_at) VALUES(?,?,?,?,?,?,?)',
                         (f'scope-{i}', sid, role, content, uid, ws, NOW.isoformat()))
    sessions = lookback._load_recent_sessions()
    assert [[m.text for m in session] for session in sessions] == [
        ['OWN_QUESTION?', 'Jeg vender tilbage med OWN_PROMISE.']]
    assert all(m.user_id == 'lookback-owner' and m.workspace == 'owner-ws'
               for session in sessions for m in session)


def test_loader_without_authoritative_owner_reads_nothing(isolated_runtime):
    from core.runtime.db import connect
    from core.services import conversation_lookback as lookback

    with connect() as conn:
        conn.execute('INSERT INTO chat_sessions(session_id,title,created_at,updated_at,owner_user_id) VALUES(?,?,?,?,?)',
                     ('chat-unknown', 'test', NOW.isoformat(), NOW.isoformat(), 'unknown'))
        conn.execute('INSERT INTO chat_messages(message_id,session_id,role,content,user_id,workspace_name,created_at) VALUES(?,?,?,?,?,?,?)',
                     ('unknown-message', 'chat-unknown', 'user', 'Must not be read?', 'unknown', 'unknown-ws', NOW.isoformat()))
    assert lookback._load_recent_sessions() == []


def test_unanswered_question_is_open_loop():
    loops = extract_open_loops([msg("user", "Hvad blev der af PR #34?")])
    assert [loop.kind for loop in loops] == ["unanswered_question"]


def test_answered_question_is_not_open_loop():
    loops = extract_open_loops([
        msg("user", "Hvad blev der af PR #34?", mid="m1"),
        msg("assistant", "Den venter på merge.", mid="m2"),
    ])
    assert loops == []


def test_promise_and_deadline_and_deferred():
    loops = extract_open_loops([
        msg("assistant", "Jeg vender tilbage med svaret.", mid="m1"),
        msg("user", "Husk fristen er senest fredag.", mid="m2"),
        msg("assistant", "Beslutningen står stadig åben.", mid="m3"),
    ])
    kinds = {loop.kind for loop in loops}
    assert kinds == {"promise", "deadline", "deferred_decision"}


def test_no_loops_means_silence():
    assert build_candidate_text([]) == ""


def test_candidate_text_capped_at_three():
    loops = extract_open_loops([
        msg("assistant", f"Jeg vender tilbage med punkt {i}.", mid=f"m{i}")
        for i in range(5)
    ])
    text = build_candidate_text(loops)
    assert text.count("lovet opfølgning") == 3


def test_should_look_back_requires_quiet():
    fresh = [msg("user", "hej", minutes_ago=5)]
    quiet = [msg("user", "hej", minutes_ago=60)]
    assert not should_look_back(fresh, now=NOW)
    assert should_look_back(quiet, now=NOW)


def test_should_look_back_idempotent_on_last_message():
    quiet = [msg("user", "hej?", minutes_ago=60, mid="m9")]
    assert not should_look_back(quiet, now=NOW, last_seen_message_id="m9")


def test_tick_disabled_is_noop_without_loading():
    def loader():
        raise AssertionError("loader må ikke kaldes når flaget er slået fra")

    assert tick(now=NOW, loader=loader, enabled=False) == {"status": "disabled"}


def test_tick_enqueues_once_then_stays_silent():
    sent = []
    messages = [msg("user", "Hvad blev der af PR #34?", minutes_ago=90, mid="mx")]

    def enqueue(text, *, session_id, user_id):
        sent.append((text, session_id, user_id))
        return {"status": "added"}

    store = {}
    kw = dict(read_marker=lambda k: store.get(k, ""), write_marker=lambda k, v: store.__setitem__(k, v) or True, claim=lambda k, v: k not in store and (store.__setitem__(k, v) or True), release_claim=lambda k, v='': store.pop(k, None))
    first = tick(now=NOW, loader=lambda: [messages], enqueue=enqueue, enabled=True, **kw)
    second = tick(now=NOW, loader=lambda: [messages], enqueue=enqueue, enabled=True, **kw)
    assert first["status"] == "candidate"
    assert second["status"] == "not_quiet_or_seen"
    assert len(sent) == 1
    assert sent[0][1] == "s1" and sent[0][2] == "bjorn"


def test_tick_no_open_loops_no_candidate():
    messages = [
        msg("user", "tak", minutes_ago=90, mid="a"),
        msg("assistant", "selv tak", minutes_ago=89, mid="b"),
    ]
    result = tick(
        now=NOW, loader=lambda: [messages], enabled=True,
        enqueue=lambda *a, **k: (_ for _ in ()).throw(AssertionError("skal ikke kaldes")),
        read_marker=lambda k: "", write_marker=lambda k, v: True,
    )
    assert result == {"status": "not_quiet_or_seen"}


def test_fulfilled_promise_is_not_open_loop():
    loops = extract_open_loops([
        msg("assistant", "Jeg vender tilbage med svaret.", mid="m1"),
        msg("assistant", "Her er svaret: den venter på merge.", mid="m2"),
    ])
    assert loops == []


def test_tick_reaches_quiet_session_behind_newer_one():
    sent = []
    newer = [msg("user", "hej", minutes_ago=5, mid="n1", session="ny")]
    quiet = [msg("user", "Hvad blev der af PR #34?", minutes_ago=90, mid="q1", session="gammel")]

    def enqueue(text, *, session_id, user_id):
        sent.append(session_id)
        return {"status": "added"}

    store = {}
    result = tick(now=NOW, loader=lambda: [newer, quiet], enqueue=enqueue, enabled=True,
                  read_marker=lambda k: store.get(k, ""), write_marker=lambda k, v: store.__setitem__(k, v) or True)
    assert result["status"] == "candidate"
    assert sent == ["gammel"]


def test_negated_fulfillment_is_still_open():
    loops = extract_open_loops([
        msg("assistant", "Jeg vender tilbage med svaret.", mid="m1"),
        msg("assistant", "Det er ikke gjort endnu.", mid="m2"),
    ])
    assert [loop.kind for loop in loops] == ["promise"]


def test_rejected_enqueue_does_not_mark_seen():
    store = {}
    messages = [msg("user", "Hvad blev der af PR #34?", minutes_ago=90, mid="mr")]
    kw = dict(read_marker=lambda k: store.get(k, ""), write_marker=lambda k, v: store.__setitem__(k, v) or True, claim=lambda k, v: k not in store and (store.__setitem__(k, v) or True), release_claim=lambda k, v='': store.pop(k, None))
    tick(now=NOW, loader=lambda: [messages], enabled=True,
         enqueue=lambda text, **k: {"status": "skipped", "reason": "leak"}, **kw)
    assert store == {}


def test_lost_claim_means_no_enqueue():
    messages = [msg("user", "Hvad blev der af PR #34?", minutes_ago=90, mid="mc")]
    result = tick(now=NOW, loader=lambda: [messages], enabled=True,
                  read_marker=lambda k: "", write_marker=lambda k, v: True,
                  claim=lambda k, v: False,
                  enqueue=lambda *a, **k: (_ for _ in ()).throw(AssertionError("skal ikke kaldes")))
    assert result == {"status": "not_quiet_or_seen"}


def test_same_session_later_message_gets_new_lookback():
    store = {}
    kw = dict(read_marker=lambda k: store.get(k, ""), write_marker=lambda k, v: store.__setitem__(k, v) or True,
              claim=lambda k, v: k not in store and (store.__setitem__(k, v) or True),
              release_claim=lambda k, v="": store.pop(k, None))
    first = [msg("user", "tak", minutes_ago=90, mid="m1")]
    second = first + [msg("user", "Hvad blev der af PR #34?", minutes_ago=80, mid="m2")]
    r1 = tick(now=NOW, loader=lambda: [first], enabled=True,
              enqueue=lambda text, **k: {"status": "added"}, **kw)
    r2 = tick(now=NOW, loader=lambda: [second], enabled=True,
              enqueue=lambda text, **k: {"status": "added"}, **kw)
    assert r2["status"] == "candidate"


def test_enqueue_exception_releases_claim_for_retry():
    store = {}
    messages = [msg("user", "Hvad blev der af opgaven?", minutes_ago=90, mid="m-retry")]
    kw = dict(read_marker=lambda k: store.get(k, ""),
              claim=lambda k, v: k not in store and (store.__setitem__(k, v) or True),
              release_claim=lambda k, v: store.pop(k, None))
    def fail(_text, **_kwargs):
        raise RuntimeError("queue unavailable")
    options = dict(now=NOW, loader=lambda: [messages], enabled=True, **kw)
    assert tick(enqueue=fail, **options)["status"] == "error"
    assert store == {}
    assert tick(enqueue=lambda *_a, **_k: {"status": "added"}, **options)["status"] == "candidate"
