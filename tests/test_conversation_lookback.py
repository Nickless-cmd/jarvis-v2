"""Tilbageblik efter stilhed: udtræk, trigger, tavshed som standard —
og regressionstests for de aktiveringsblokerende review-fund 18/12-2026:
kronologi ≠ indfrielse, generiske fraser lukker ingenting, LIMIT før
eligibility (starvation), claim-recovery, stabil kandidat-identitet,
isolation og fejlrapportering. SQL-tests kører mod virkelig SQLite."""
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from core.services import conversation_lookback as CL
from core.services.conversation_lookback import (
    Message,
    build_candidate_text,
    candidate_id_for,
    extract_open_loops,
    should_look_back,
    tick,
)

NOW = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)


def msg(role, text, minutes_ago=60, mid="m1", session="s1", user="bjorn", workspace=""):
    return Message(
        role=role, text=text, created_at=NOW - timedelta(minutes=minutes_ago),
        message_id=mid, session_id=session, user_id=user, workspace=workspace,
    )


class FakeStore:
    """In-memory spejl af claim-tilstandsmaskinen (SQL-versionen testes
    separat mod virkelig SQLite nedenfor)."""

    def __init__(self):
        self.states = {}

    def read_state(self, key):
        return self.states.get(key)

    def claim(self, key, last_id, candidate_id, now):
        state = self.states.get(key)
        if state is not None:
            name = state.get("state")
            if name == "done":
                return False
            if name == "claimed" and state.get("expires_at", "") > now.isoformat():
                return False
            if name == "retry" and state.get("next_attempt_at", "") > now.isoformat():
                return False
        self.states[key] = {
            "state": "claimed", "candidate_id": candidate_id,
            "expires_at": (now + timedelta(seconds=900)).isoformat(),
        }
        return True

    def finish_claim(self, key, last_id, candidate_id, now, *, outcome=""):
        state = self.states.get(key) or {}
        if state.get("state") != "claimed" or state.get("candidate_id") != candidate_id:
            return False
        self.states[key] = {"state": "done", "candidate_id": candidate_id, "outcome": outcome}
        return True

    def release_claim(self, key, last_id, candidate_id, now):
        state = self.states.get(key) or {}
        if state.get("state") != "claimed" or state.get("candidate_id") != candidate_id:
            return False
        self.states[key] = {
            "state": "retry", "candidate_id": candidate_id,
            "next_attempt_at": (now + timedelta(hours=6)).isoformat(),
        }
        return True

    def write_done(self, key, last_id, now, *, outcome=""):
        if key in self.states and self.states[key].get("state") in ("done", "claimed"):
            return False
        self.states[key] = {"state": "done", "outcome": outcome}
        return True

    def kwargs(self):
        return dict(
            read_state=self.read_state, claim=self.claim,
            finish_claim=self.finish_claim, release_claim=self.release_claim,
            write_done=self.write_done,
            revalidate=lambda session_id, last_id: True,
            publish=lambda kind, payload: None,
        )


# ── Udtræk: grundlæggende ───────────────────────────────────────────────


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
    sessions, _stats = lookback._load_recent_sessions()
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
    assert lookback._load_recent_sessions()[0] == []


def test_unanswered_question_is_open_loop():
    loops = extract_open_loops([msg("user", "Hvad blev der af PR #34?")])
    assert [loop.kind for loop in loops] == ["unanswered_question"]


def test_immediately_answered_question_is_not_open_loop():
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


def test_candidate_text_capped_and_omitted_counted():
    loops = extract_open_loops([
        msg("assistant", f"Jeg vender tilbage med punkt {i}.", mid=f"m{i}")
        for i in range(5)
    ])
    text = build_candidate_text(loops)
    assert text.count("lovet opfølgning") == 3
    assert "+2 flere" in text
    assert len(text) <= 900


# ── Central fejl 1: kronologi er ikke indfrielse ────────────────────────

def test_later_unrelated_assistant_message_does_not_answer_question():
    loops = extract_open_loops([
        msg("user", "Hvad blev der af PR #34?", mid="m1"),
        msg("user", "Og vejret i morgen?", mid="m2"),
        msg("assistant", "Det bliver solskin over Svendborg.", mid="m3"),
    ])
    kinds = [loop.kind for loop in loops]
    assert kinds.count("unanswered_question") == 1
    assert "PR #34" in loops[0].text


def test_later_identity_bound_message_answers_question():
    loops = extract_open_loops([
        msg("user", "Hvad blev der af PR #34?", mid="m1"),
        msg("user", "Nå, men noget andet først.", mid="m2"),
        msg("assistant", "PR #34 venter på merge.", mid="m3"),
    ])
    assert loops == []


def test_promise_reply_does_not_answer_question():
    loops = extract_open_loops([
        msg("user", "Hvad blev der af PR #34?", mid="m1"),
        msg("assistant", "Jeg vender tilbage med svaret.", mid="m2"),
    ])
    assert {loop.kind for loop in loops} == {"unanswered_question", "promise"}


def test_counter_question_does_not_answer_question():
    loops = extract_open_loops([
        msg("user", "Hvad blev der af PR #34?", mid="m1"),
        msg("assistant", "Mener du den fra i går?", mid="m2"),
    ])
    assert [loop.kind for loop in loops] == ["unanswered_question"]


# Codex-review PR #39, fund 1: et umiddelbart ikke-svar (løfte,
# udskydelse, modspørgsmål) må kun afvises som svar-evidens for sig
# selv — et senere identitetsbundet svar skal stadig tælle, ellers
# erklæres et besvaret spørgsmål ubesvaret.
def test_promise_reply_then_identity_bound_answer_closes_question():
    loops = extract_open_loops([
        msg("user", "Hvad blev der af PR #34?", mid="m1"),
        msg("assistant", "Jeg vender tilbage med svaret om PR #34.", mid="m2"),
        msg("assistant", "Her er svaret om PR #34: den er merged.", mid="m3"),
    ])
    assert loops == []


def test_promise_reply_mentioning_identity_is_not_itself_the_answer():
    # Løftets egen nævnelse af PR #34 tæller ikke som svar; uden et
    # senere svar står både spørgsmål og løfte åbne.
    loops = extract_open_loops([
        msg("user", "Hvad blev der af PR #34?", mid="m1"),
        msg("assistant", "Jeg vender tilbage med svaret om PR #34.", mid="m2"),
    ])
    assert {loop.kind for loop in loops} == {"unanswered_question", "promise"}


def test_counter_question_then_identity_bound_answer_closes_question():
    loops = extract_open_loops([
        msg("user", "Hvad blev der af PR #34?", mid="m1"),
        msg("assistant", "Mener du PR #34 fra i går?", mid="m2"),
        msg("assistant", "PR #34 er merged.", mid="m3"),
    ])
    assert loops == []


def test_deferred_reply_then_identity_bound_answer_closes_question():
    loops = extract_open_loops([
        msg("user", "Hvad blev der af PR #34?", mid="m1"),
        msg("assistant", "Vi tager den senere.", mid="m2"),
        msg("assistant", "Her er svaret om PR #34: den er merged.", mid="m3"),
    ])
    # Spørgsmålet er besvaret; udskydelsen selv nævner ingen identitet,
    # så den kan ikke ses indfriet af svaret og står stadig åben.
    assert [loop.kind for loop in loops] == ["deferred_decision"]


# ── Central fejl 2: generiske fraser lukker ingenting ───────────────────

def test_generic_fulfilment_phrase_does_not_close_promise():
    loops = extract_open_loops([
        msg("assistant", "Jeg vender tilbage med svaret om PR #34.", mid="m1"),
        msg("assistant", "Det er gjort.", mid="m2"),
    ])
    assert [loop.kind for loop in loops] == ["promise"]


def test_one_generic_phrase_cannot_suppress_two_promises():
    loops = extract_open_loops([
        msg("assistant", "Jeg vender tilbage med svaret om PR #34.", mid="m1"),
        msg("assistant", "Jeg vender tilbage med svaret om PR #37.", mid="m2"),
        msg("assistant", "Her er svaret: det er klaret.", mid="m3"),
    ])
    assert [loop.kind for loop in loops] == ["promise", "promise"]


def test_identity_bound_fulfilment_closes_only_that_promise():
    loops = extract_open_loops([
        msg("assistant", "Jeg vender tilbage med svaret om PR #34.", mid="m1"),
        msg("assistant", "Jeg vender tilbage med svaret om PR #37.", mid="m2"),
        msg("assistant", "Her er svaret om PR #34: den er merget.", mid="m3"),
    ])
    assert len(loops) == 1
    assert "PR #37" in loops[0].text


def test_negated_fulfilment_is_still_open():
    loops = extract_open_loops([
        msg("assistant", "Jeg vender tilbage med svaret om databasen.", mid="m1"),
        msg("assistant", "Svaret er ikke fundet endnu om databasen.", mid="m2"),
    ])
    assert [loop.kind for loop in loops] == ["promise"]


def test_negation_in_other_clause_does_not_cancel_promise():
    loops = extract_open_loops([
        msg("assistant", "Jeg vender tilbage, ikke i morgen men fredag.", mid="m1"),
    ])
    assert [loop.kind for loop in loops] == ["promise"]


def test_negated_promise_is_not_a_promise():
    loops = extract_open_loops([
        msg("assistant", "Det er ikke sådan, at jeg vender tilbage med det.", mid="m1"),
    ])
    assert loops == []


# ── Identitet frem for tekst-deduplikering ──────────────────────────────

def test_identical_promise_texts_are_two_loops_with_distinct_identities():
    loops = extract_open_loops([
        msg("assistant", "Jeg vender tilbage med svaret.", mid="m1"),
        msg("assistant", "Jeg vender tilbage med svaret.", mid="m2"),
    ])
    assert len(loops) == 2
    assert loops[0].identity != loops[1].identity


def test_candidate_id_is_stable_and_owner_bound():
    loops = extract_open_loops([msg("user", "Hvad blev der af PR #34?", mid="m1")])
    a = candidate_id_for(loops, session_id="s1", user_id="bjorn", workspace="w1")
    b = candidate_id_for(loops, session_id="s1", user_id="bjorn", workspace="w1")
    c = candidate_id_for(loops, session_id="s1", user_id="michelle", workspace="w1")
    assert a == b and a != c


# ── Deadlines ───────────────────────────────────────────────────────────

def test_bare_historical_date_is_not_a_deadline():
    loops = extract_open_loops(
        [msg("user", "Mødet var den 1.12 og det gik fint.", mid="m1")], now=NOW,
    )
    assert loops == []


def test_deadline_date_resolved_and_rolled_to_next_year():
    loops = extract_open_loops(
        [msg("user", "Husk at sende rapporten senest 1.1.", mid="m1")], now=NOW,
    )
    assert [(loop.kind, loop.deadline) for loop in loops] == [("deadline", "2027-01-01")]


def test_stale_deadline_is_not_presented():
    old = NOW - timedelta(days=60)
    message = Message(
        role="user", text="Husk fristen er senest 20.10.",
        created_at=old, message_id="m1", session_id="s1", user_id="bjorn",
    )
    assert extract_open_loops([message], now=NOW) == []


def test_relative_day_without_obligation_is_not_deadline():
    loops = extract_open_loops(
        [msg("user", "Vi ses i morgen til kaffe.", mid="m1")], now=NOW,
    )
    assert loops == []


# ── Trigger ─────────────────────────────────────────────────────────────

def test_should_look_back_requires_quiet():
    fresh = [msg("user", "hej", minutes_ago=5)]
    quiet = [msg("user", "hej", minutes_ago=60)]
    assert not should_look_back(fresh, now=NOW)
    assert should_look_back(quiet, now=NOW)


def test_should_look_back_idempotent_on_last_message():
    quiet = [msg("user", "hej?", minutes_ago=60, mid="m9")]
    assert not should_look_back(quiet, now=NOW, last_seen_message_id="m9")


# ── Tick: grundlæggende + isolation + fejl ──────────────────────────────

def test_tick_disabled_is_noop_without_loading():
    def loader():
        raise AssertionError("loader må ikke kaldes når flaget er slået fra")

    assert tick(now=NOW, loader=loader, enabled=False) == {"status": "disabled"}


def test_tick_enqueues_once_then_stays_silent():
    sent = []
    messages = [msg("user", "Hvad blev der af PR #34?", minutes_ago=90, mid="mx")]

    def enqueue(text, *, session_id, user_id, candidate_id):
        sent.append((text, session_id, user_id, candidate_id))
        return {"status": "added", "candidate_id": candidate_id}

    store = FakeStore()
    first = tick(now=NOW, loader=lambda: [messages], enqueue=enqueue,
                 enabled=True, **store.kwargs())
    second = tick(now=NOW, loader=lambda: [messages], enqueue=enqueue,
                  enabled=True, **store.kwargs())
    assert first["status"] == "candidate"
    assert second["status"] == "not_quiet_or_seen"
    assert second["skipped"] == {"already_scanned": 1}
    assert len(sent) == 1
    assert sent[0][1] == "s1" and sent[0][2] == "bjorn"
    assert sent[0][3].startswith("cl-")


def test_tick_no_open_loops_no_candidate_but_marks_done():
    messages = [
        msg("user", "tak", minutes_ago=90, mid="a"),
        msg("assistant", "selv tak", minutes_ago=89, mid="b"),
    ]
    store = FakeStore()
    result = tick(
        now=NOW, loader=lambda: [messages], enabled=True,
        enqueue=lambda *a, **k: (_ for _ in ()).throw(AssertionError("skal ikke kaldes")),
        **store.kwargs(),
    )
    assert result["status"] == "not_quiet_or_seen"
    assert list(store.states.values())[0]["outcome"] == "no_loops"


def test_tick_reaches_quiet_session_behind_newer_one():
    sent = []
    newer = [msg("user", "hej", minutes_ago=5, mid="n1", session="ny")]
    quiet = [msg("user", "Hvad blev der af PR #34?", minutes_ago=90, mid="q1", session="gammel")]

    def enqueue(text, *, session_id, user_id, candidate_id):
        sent.append(session_id)
        return {"status": "added", "candidate_id": candidate_id}

    store = FakeStore()
    result = tick(now=NOW, loader=lambda: [newer, quiet], enqueue=enqueue,
                  enabled=True, **store.kwargs())
    assert result["status"] == "candidate"
    assert sent == ["gammel"]
    assert result["skipped"] == {"not_quiet": 1}


def test_tick_mixed_principals_never_enqueues_to_first_owner():
    messages = [
        msg("user", "Hvad blev der af PR #34?", minutes_ago=90, mid="a", user="bjorn"),
        msg("user", "Hvad med PR #37?", minutes_ago=89, mid="b", user="michelle"),
    ]
    store = FakeStore()
    result = tick(
        now=NOW, loader=lambda: [messages], enabled=True,
        enqueue=lambda *a, **k: (_ for _ in ()).throw(AssertionError("skal ikke kaldes")),
        **store.kwargs(),
    )
    assert result["skipped"] == {"isolation": 1}


def test_tick_mixed_workspaces_never_enqueues():
    messages = [
        msg("user", "Hvad blev der af PR #34?", minutes_ago=90, mid="a", workspace="w1"),
        msg("assistant", "Jeg vender tilbage.", minutes_ago=89, mid="b", workspace="w2"),
    ]
    store = FakeStore()
    result = tick(
        now=NOW, loader=lambda: [messages], enabled=True,
        enqueue=lambda *a, **k: (_ for _ in ()).throw(AssertionError("skal ikke kaldes")),
        **store.kwargs(),
    )
    assert result["skipped"] == {"isolation": 1}


def test_rejected_enqueue_goes_to_retry_backoff_not_loss():
    store = FakeStore()
    messages = [msg("user", "Hvad blev der af PR #34?", minutes_ago=90, mid="mr")]
    result = tick(now=NOW, loader=lambda: [messages], enabled=True,
                  enqueue=lambda text, **k: {"status": "skipped", "reason": "kind-cap"},
                  **store.kwargs())
    assert result["skipped"] == {"enqueue_skipped": 1}
    state = list(store.states.values())[0]
    assert state["state"] == "retry"
    # Inden for backoff: ingen ny enqueue. Efter backoff: prøves igen.
    again = tick(now=NOW + timedelta(hours=1), loader=lambda: [messages], enabled=True,
                 enqueue=lambda text, **k: {"status": "added", "candidate_id": k["candidate_id"]},
                 **store.kwargs())
    assert again["skipped"] == {"retry_backoff": 1}
    later = tick(now=NOW + timedelta(hours=7), loader=lambda: [messages], enabled=True,
                 enqueue=lambda text, **k: {"status": "added", "candidate_id": k["candidate_id"]},
                 **store.kwargs())
    assert later["status"] == "candidate"


def test_lost_claim_means_no_enqueue():
    messages = [msg("user", "Hvad blev der af PR #34?", minutes_ago=90, mid="mc")]
    store = FakeStore()
    kw = store.kwargs()
    kw["claim"] = lambda *a: False
    result = tick(now=NOW, loader=lambda: [messages], enabled=True,
                  enqueue=lambda *a, **k: (_ for _ in ()).throw(AssertionError("skal ikke kaldes")),
                  **kw)
    assert result["skipped"] == {"claim_lost": 1}


def test_same_session_later_message_gets_new_lookback():
    store = FakeStore()
    first = [msg("user", "tak", minutes_ago=90, mid="m1")]
    second = first + [msg("user", "Hvad blev der af PR #34?", minutes_ago=80, mid="m2")]
    tick(now=NOW, loader=lambda: [first], enabled=True,
         enqueue=lambda text, **k: {"status": "added", "candidate_id": k["candidate_id"]},
         **store.kwargs())
    r2 = tick(now=NOW, loader=lambda: [second], enabled=True,
              enqueue=lambda text, **k: {"status": "added", "candidate_id": k["candidate_id"]},
              **store.kwargs())
    assert r2["status"] == "candidate"


def test_enqueue_exception_is_reported_and_claim_released_for_retry():
    store = FakeStore()
    messages = [msg("user", "Hvad blev der af opgaven?", minutes_ago=90, mid="m-retry")]

    def fail(_text, **_kwargs):
        raise RuntimeError("queue unavailable")

    result = tick(now=NOW, loader=lambda: [messages], enabled=True,
                  enqueue=fail, **store.kwargs())
    assert result["errors"][0]["stage"] == "enqueue"
    assert result["errors"][0]["error_type"] == "RuntimeError"
    assert list(store.states.values())[0]["state"] == "retry"
    later = tick(now=NOW + timedelta(hours=7), loader=lambda: [messages], enabled=True,
                 enqueue=lambda *_a, **k: {"status": "added", "candidate_id": k["candidate_id"]},
                 **store.kwargs())
    assert later["status"] == "candidate"


def test_loader_error_is_not_reported_as_no_messages():
    def loader():
        raise sqlite3.OperationalError("database is locked")

    store = FakeStore()
    result = tick(now=NOW, loader=loader, enabled=True, **store.kwargs())
    assert result["status"] == "error"
    assert result["errors"][0]["stage"] == "load"


def test_session_error_does_not_stop_other_sessions():
    bad = [msg("user", "Hvad blev der af PR #34?", minutes_ago=90, mid="b1", session="bad")]
    good = [msg("user", "Hvad blev der af PR #37?", minutes_ago=90, mid="g1", session="good")]
    store = FakeStore()
    kw = store.kwargs()
    real_read = kw["read_state"]

    def read_state(key):
        if "|bad|" in key:
            raise sqlite3.OperationalError("locked")
        return real_read(key)

    kw["read_state"] = read_state
    result = tick(now=NOW, loader=lambda: [bad, good], enabled=True,
                  enqueue=lambda text, **k: {"status": "added", "candidate_id": k["candidate_id"]},
                  **kw)
    assert result["status"] == "candidate"
    assert result["errors"][0]["stage"] == "session"


def test_superseded_conversation_is_not_enqueued():
    messages = [msg("user", "Hvad blev der af PR #34?", minutes_ago=90, mid="m1")]
    store = FakeStore()
    kw = store.kwargs()
    kw["revalidate"] = lambda session_id, last_id: False
    result = tick(
        now=NOW, loader=lambda: [messages], enabled=True,
        enqueue=lambda *a, **k: (_ for _ in ()).throw(AssertionError("skal ikke kaldes")),
        **kw,
    )
    assert result["skipped"] == {"superseded": 1}
    assert list(store.states.values())[0]["outcome"] == "superseded"


def test_crash_recovery_duplicate_same_candidate_id_completes():
    messages = [msg("user", "Hvad blev der af PR #34?", minutes_ago=90, mid="m1")]
    store = FakeStore()
    result = tick(
        now=NOW, loader=lambda: [messages], enabled=True,
        enqueue=lambda text, **k: {"status": "duplicate", "candidate_id": k["candidate_id"]},
        **store.kwargs(),
    )
    assert result["status"] == "candidate"
    assert result["recovered"] is True
    assert list(store.states.values())[0]["outcome"] == "recovered"


# ── Virkelig SQLite: loader-eligibility, claim-lease, kø-identitet ─────

@pytest.fixture
def real_db(tmp_path, monkeypatch):
    path = tmp_path / "lookback.sqlite"

    def connect():
        conn = sqlite3.connect(path)
        conn.row_factory = sqlite3.Row
        return conn

    with connect() as conn:
        conn.execute(
            "CREATE TABLE chat_sessions (session_id TEXT PRIMARY KEY, title TEXT NOT NULL DEFAULT '', "
            "created_at TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL DEFAULT '', "
            "owner_user_id TEXT NOT NULL DEFAULT '')"
        )
        conn.execute(
            "CREATE TABLE chat_messages (id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "message_id TEXT NOT NULL UNIQUE, session_id TEXT NOT NULL, role TEXT NOT NULL, "
            "content TEXT NOT NULL, user_id TEXT NOT NULL DEFAULT '', "
            "workspace_name TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL)"
        )
        conn.execute(
            "CREATE TABLE runtime_state_kv (key TEXT PRIMARY KEY, "
            "value_json TEXT NOT NULL DEFAULT '{}', updated_at TEXT NOT NULL)"
        )
        conn.commit()
    monkeypatch.setattr(CL, "_connect", connect)
    monkeypatch.setattr(CL, "_owner_scope", lambda: ("bjorn", "w1"))
    return path, connect


def _insert(connect, mid, session, role, content, minutes_ago, user="bjorn", workspace="w1"):
    with connect() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO chat_sessions (session_id, title, created_at, updated_at, "
            "owner_user_id) VALUES (?, ?, ?, ?, ?)",
            (session, "test", NOW.isoformat(), NOW.isoformat(), "bjorn"),
        )
        conn.execute(
            "INSERT INTO chat_messages (message_id, session_id, role, content, user_id, "
            "workspace_name, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (mid, session, role, content, user, workspace,
             (NOW - timedelta(minutes=minutes_ago)).isoformat()),
        )
        conn.commit()


def test_loader_eligibility_before_limit_no_starvation(real_db):
    _path, connect = real_db
    # Fem nyere AKTIVE sessioner må ikke sulte den gamle stille.
    for i in range(5):
        _insert(connect, f"a{i}", f"chat-aktiv{i}", "user", "hej", minutes_ago=1)
    _insert(connect, "q1", "chat-stille", "user", "Hvad blev der af PR #34?", minutes_ago=300)
    sessions, stats = CL._load_recent_sessions(now=NOW, max_sessions=5)
    assert [s[-1].session_id for s in sessions] == ["chat-stille"]
    assert stats["eligible_total"] == 1


def test_loader_oldest_quiet_first_and_done_excluded(real_db):
    _path, connect = real_db
    _insert(connect, "n1", "chat-nyere-stille", "user", "Hvad med PR #37?", minutes_ago=120)
    _insert(connect, "o1", "chat-aeldste-stille", "user", "Hvad med PR #34?", minutes_ago=600)
    _insert(connect, "d1", "chat-faerdig", "user", "Hvad med PR #38?", minutes_ago=900)
    key = CL._marker_key("w1", "bjorn", "chat-faerdig", "d1")
    assert CL._write_done(key, "d1", NOW, outcome="no_loops")
    sessions, stats = CL._load_recent_sessions(now=NOW, max_sessions=1)
    assert [s[-1].session_id for s in sessions] == ["chat-aeldste-stille"]
    assert stats["eligible_total"] == 2


def test_loader_mixed_principal_session_not_eligible(real_db):
    _path, connect = real_db
    _insert(connect, "a", "chat-blandet", "user", "Hvad med PR #34?", 300, user="bjorn")
    _insert(connect, "b", "chat-blandet", "user", "Hvad med PR #37?", 299, user="michelle")
    sessions, stats = CL._load_recent_sessions(now=NOW)
    assert sessions == []
    assert stats["eligible_total"] == 0


def test_loader_preserves_open_promise_beyond_60_message_window(real_db):
    _path, connect = real_db
    _insert(connect, "p0", "chat-lang", "assistant",
            "Jeg vender tilbage med svaret om PR #34.", minutes_ago=600)
    for i in range(80):
        _insert(connect, f"f{i}", "chat-lang", "assistant", f"Statusopdatering nummer {i}.",
                minutes_ago=590 - i)
    _insert(connect, "last", "chat-lang", "user", "tak for i dag", minutes_ago=120)
    sessions, _stats = CL._load_recent_sessions(now=NOW)
    assert len(sessions) == 1
    loops = extract_open_loops(sessions[0], now=NOW)
    assert [loop.kind for loop in loops] == ["promise"]
    assert loops[0].source_message_id == "p0"


def test_loader_answered_old_question_stays_answered(real_db):
    _path, connect = real_db
    _insert(connect, "q0", "chat-lang", "user", "Hvad blev der af PR #34?", minutes_ago=600)
    _insert(connect, "a0", "chat-lang", "assistant", "Den venter på merge.", minutes_ago=599)
    for i in range(80):
        _insert(connect, f"f{i}", "chat-lang", "assistant", f"Statusopdatering nummer {i}.",
                minutes_ago=590 - i)
    _insert(connect, "last", "chat-lang", "user", "tak for i dag", minutes_ago=120)
    sessions, _stats = CL._load_recent_sessions(now=NOW)
    assert extract_open_loops(sessions[0], now=NOW) == []


# Codex-review PR #39, fund 2: SQL-prefilteren manglede indfrielses-
# frasen "her er det", så et indfriet løfte genopstod som åbent, så
# snart løfte+indfrielse faldt ud af det seneste 60-beskeders vindue.
def test_loader_fulfilled_promise_beyond_window_stays_fulfilled(real_db):
    _path, connect = real_db
    _insert(connect, "p0", "chat-lang", "assistant",
            "Jeg vender tilbage med svaret om PR #34.", minutes_ago=600)
    _insert(connect, "f0", "chat-lang", "assistant",
            "Her er det om PR #34: ændringen er merged.", minutes_ago=599)
    for i in range(80):
        _insert(connect, f"f{i + 1}", "chat-lang", "assistant",
                f"Statusopdatering nummer {i}.", minutes_ago=590 - i)
    _insert(connect, "last", "chat-lang", "user", "tak for i dag", minutes_ago=120)
    sessions, _stats = CL._load_recent_sessions(now=NOW)
    assert len(sessions) == 1
    assert extract_open_loops(sessions[0], now=NOW) == []


@pytest.mark.parametrize("text", [
    "Beslutningen står stadig åben om PR #34.",
    "Valget er stadig åben om PR #34.",
    "Vi tager den i morgen.",
    "Vi beslutter det i morgen.",
    "Vi afgør den i morgen.",
])
def test_loader_preserves_deferred_decision_beyond_window(real_db, text):
    # Samme synkroniseringshul som fund 2, fundet ved audit af alle
    # frase-mønstre mod prefilteren: disse udskydelser blev tabt
    # uden for vinduet i stedet for bevaret som åbne.
    _path, connect = real_db
    _insert(connect, "d0", "chat-lang", "assistant", text, minutes_ago=600)
    for i in range(80):
        _insert(connect, f"f{i}", "chat-lang", "assistant",
                f"Statusopdatering nummer {i}.", minutes_ago=590 - i)
    _insert(connect, "last", "chat-lang", "user", "tak for i dag", minutes_ago=120)
    sessions, _stats = CL._load_recent_sessions(now=NOW)
    loops = extract_open_loops(sessions[0], now=NOW)
    assert [loop.kind for loop in loops] == ["deferred_decision"]
    assert loops[0].source_message_id == "d0"


# Codex-review PR #39, fund 3: loaderen bevarede spørgsmålet og dets
# umiddelbare efterfølger uden for 60-beskeders vinduet, men kunne smide
# et senere identitetsbundet svar væk, når svaret hverken indeholdt en
# indfrielsesfrase eller et spørgsmålstegn. Et besvaret spørgsmål
# genopstod som åben løkke.
def test_loader_later_identity_answer_beyond_window_stays_answered(real_db):
    _path, connect = real_db
    _insert(connect, "q0", "chat-lang", "user", "Hvad blev der af PR #34?", minutes_ago=600)
    _insert(connect, "u0", "chat-lang", "user", "Jeg spørger lige igen senere.", minutes_ago=599)
    _insert(connect, "a0", "chat-lang", "assistant", "PR #34 er merged.", minutes_ago=598)
    for i in range(80):
        _insert(connect, f"f{i}", "chat-lang", "assistant",
                f"Statusopdatering nummer {i}.", minutes_ago=590 - i)
    _insert(connect, "last", "chat-lang", "user", "tak for i dag", minutes_ago=120)
    sessions, _stats = CL._load_recent_sessions(now=NOW)
    assert len(sessions) == 1
    assert extract_open_loops(sessions[0], now=NOW) == []


@pytest.mark.parametrize("question,answer", [
    ("Hvad blev der af PR34?", "PR34 er merged."),
    ("Hvad blev der af PR 34?", "PR 34 er merged."),
    ("Hvad blev der af #34?", "#34 er merged."),
    ("Hvad blev der af «rapporten om taget»?", "«rapporten om taget» er sendt."),
    ("Hvad blev der af ABC-123?", "ABC-123 er lukket."),
    ("Hvad blev der af ÆØ-42?", "ÆØ-42 er lukket."),
])
def test_loader_identity_answer_variants_beyond_window(real_db, question, answer):
    # Alle identitetsformer i _ID_PATTERNS skal bevares som svar-evidens
    # uden for vinduet, ikke kun "PR #34".
    _path, connect = real_db
    _insert(connect, "q0", "chat-lang", "user", question, minutes_ago=600)
    _insert(connect, "u0", "chat-lang", "user", "Jeg spørger lige igen senere.", minutes_ago=599)
    _insert(connect, "a0", "chat-lang", "assistant", answer, minutes_ago=598)
    for i in range(80):
        _insert(connect, f"f{i}", "chat-lang", "assistant",
                f"Statusopdatering nummer {i}.", minutes_ago=590 - i)
    _insert(connect, "last", "chat-lang", "user", "tak for i dag", minutes_ago=120)
    sessions, _stats = CL._load_recent_sessions(now=NOW)
    assert extract_open_loops(sessions[0], now=NOW) == []


def test_loader_filtered_adjacency_is_not_an_immediate_answer(real_db):
    # Filtreringen må ikke skabe falsk naboskab: en bevaret
    # identitetsbesked, der i den fulde historik ikke er den
    # umiddelbare efterfølger til et spørgsmål uden identitet, er ikke
    # svaret på det spørgsmål.
    _path, connect = real_db
    _insert(connect, "q0", "chat-lang", "user", "Hvad med vejret i morgen?", minutes_ago=600)
    _insert(connect, "u0", "chat-lang", "user", "Og noget helt andet.", minutes_ago=599)
    _insert(connect, "a0", "chat-lang", "assistant", "PR #34 er merged.", minutes_ago=598)
    for i in range(80):
        _insert(connect, f"f{i}", "chat-lang", "assistant",
                f"Statusopdatering nummer {i}.", minutes_ago=590 - i)
    _insert(connect, "last", "chat-lang", "user", "tak for i dag", minutes_ago=120)
    sessions, _stats = CL._load_recent_sessions(now=NOW)
    loops = extract_open_loops(sessions[0], now=NOW)
    assert [loop.kind for loop in loops] == ["unanswered_question"]
    assert loops[0].source_message_id == "q0"


def test_loader_interleaved_session_does_not_break_adjacency(real_db):
    # Codex-review PR #39, fund 4: naboskab blev tjekket på globale
    # række-id'er. Skriver en anden session en besked ind imellem et
    # spørgsmål og dets svar, er svaret stadig den umiddelbare
    # efterfølger INDEN FOR sessionen — ellers genopstår et besvaret
    # spørgsmål uden identitet som åben løkke.
    _path, connect = real_db
    _insert(connect, "q0", "chat-lang", "user", "Hvad med vejret i morgen?", minutes_ago=600)
    _insert(connect, "x0", "chat-anden", "user", "Noget fra en anden session.", minutes_ago=599)
    _insert(connect, "a0", "chat-lang", "assistant", "Det bliver solrigt og tørt.", minutes_ago=598)
    for i in range(80):
        _insert(connect, f"f{i}", "chat-lang", "assistant",
                f"Statusopdatering nummer {i}.", minutes_ago=590 - i)
    _insert(connect, "last", "chat-lang", "user", "tak for i dag", minutes_ago=120)
    sessions, _stats = CL._load_recent_sessions(now=NOW)
    lang = [s for s in sessions if s and s[0].session_id == "chat-lang"]
    assert len(lang) == 1
    assert extract_open_loops(lang[0], now=NOW) == []


@pytest.mark.parametrize("text", [
    "Husk at sende rapporten i morgen.",
    "Du skal sende rapporten på fredag.",
    "Husk at sende rapporten 20.12.",
])
def test_loader_preserves_deadline_beyond_window(real_db, text):
    # Samme loader-hul på deadline-stien: en frist med kontekstord og
    # relativ dag/dato, men uden senest/frist/deadline, blev tabt uden
    # for vinduet i stedet for bevaret som åben.
    _path, connect = real_db
    _insert(connect, "d0", "chat-lang", "assistant", text, minutes_ago=600)
    for i in range(80):
        _insert(connect, f"f{i}", "chat-lang", "assistant",
                f"Statusopdatering nummer {i}.", minutes_ago=590 - i)
    _insert(connect, "last", "chat-lang", "user", "tak for i dag", minutes_ago=120)
    sessions, _stats = CL._load_recent_sessions(now=NOW)
    loops = extract_open_loops(sessions[0], now=NOW)
    assert [loop.kind for loop in loops] == ["deadline"]
    assert loops[0].source_message_id == "d0"


def test_prefilter_covers_every_supported_phrase():
    # Hver alternation i løfte-/udskydelses-/indfrielsesmønstrene skal
    # have en prefilter-frase, der er substring af et eksempel på den,
    # ellers driver SQL-prefilteren og regexerne fra hinanden igen.
    examples = [
        # _PROMISE_PATTERNS
        "jeg vender tilbage", "jeg tjekker det", "jeg tjekker den",
        "jeg tjekker dette", "jeg undersøger det", "jeg undersøger den",
        "jeg undersøger dette", "jeg kigger på det", "jeg kigger på den",
        "jeg kigger på dette", "kommer tilbage med",
        # _DEFERRED_PATTERNS
        "vi tager det senere", "vi tager den senere",
        "vi tager det i morgen", "vi tager den i morgen",
        "vi beslutter det senere", "vi beslutter den senere",
        "vi beslutter det i morgen", "vi beslutter den i morgen",
        "vi afgør det senere", "vi afgør den senere",
        "vi afgør det i morgen", "vi afgør den i morgen",
        "beslutningen står åben", "beslutning står stadig åben",
        "valget er åben", "valg er stadig åben",
        "venter på dit svar", "venter på jeres ja", "venter på dit valg",
        # _FULFILLED_PATTERNS
        "her er svaret", "her er resultatet", "her er det", "svaret er",
        "det er gjort", "det er klaret", "det er færdigt", "det er fundet",
        "besluttet", "afgjort", "valgt",
    ]
    likes = [like.strip("%") for like in CL._PREFILTER_LIKES]
    missing = [ex for ex in examples if not any(like in ex for like in likes)]
    assert missing == []


def test_claim_lease_expiry_allows_recovery(real_db):
    key = CL._marker_key("w1", "bjorn", "s1", "m1")
    assert CL._claim(key, "m1", "cl-1", NOW)
    # Aktiv lease: ingen anden worker.
    assert not CL._claim(key, "m1", "cl-1", NOW + timedelta(minutes=5))
    # Udløbet lease (crash efter claim): kan overtages.
    later = NOW + timedelta(minutes=16)
    assert CL._claim(key, "m1", "cl-1", later)
    assert CL._finish_claim(key, "m1", "cl-1", later, outcome="added")
    # Done kan aldrig claim'es igen.
    assert not CL._claim(key, "m1", "cl-1", later + timedelta(days=1))


def test_claim_concurrent_workers_only_one_wins(real_db):
    key = CL._marker_key("w1", "bjorn", "s1", "m1")
    results = [CL._claim(key, "m1", "cl-1", NOW) for _ in range(2)]
    assert results == [True, False]


def test_release_to_retry_then_reclaim_after_backoff(real_db):
    key = CL._marker_key("w1", "bjorn", "s1", "m1")
    assert CL._claim(key, "m1", "cl-1", NOW)
    assert CL._release_claim(key, "m1", "cl-1", NOW)
    assert not CL._claim(key, "m1", "cl-1", NOW + timedelta(hours=1))
    assert CL._claim(key, "m1", "cl-1", NOW + timedelta(hours=7))


def test_legacy_marker_reads_as_done(real_db):
    _path, connect = real_db
    key = CL._marker_key("w1", "bjorn", "s1", "m1")
    with connect() as conn:
        conn.execute(
            "INSERT INTO runtime_state_kv (key, value_json, updated_at) VALUES (?, ?, ?)",
            (key, '{"last_message_id": "m1"}', NOW.isoformat()),
        )
        conn.commit()
    assert CL._read_state(key)["state"] == "done"
    assert not CL._claim(key, "m1", "cl-1", NOW)


def test_stable_candidate_id_dedupes_in_real_queue(real_db, monkeypatch):
    from core.services import proactive_candidates as PC

    _path, connect = real_db
    monkeypatch.setattr(PC, "connect", connect)
    first = PC.add_candidate(
        source="conversation_lookback", kind="open_loop",
        text="Fra vores sidste samtale står det her stadig åbent — lovet opfølgning: PR #34",
        user_id="bjorn", candidate_id="cl-stabil-1",
    )
    # Genforsøg efter crash, endda med anden ordlyd: samme identitet.
    second = PC.add_candidate(
        source="conversation_lookback", kind="open_loop",
        text="Helt anden ordlyd om samme åbne punkt her",
        user_id="bjorn", candidate_id="cl-stabil-1",
    )
    assert first["status"] == "added"
    assert second == {"status": "duplicate", "candidate_id": "cl-stabil-1"}
    assert len(PC.list_pending(user_id="bjorn")) == 1
    # Samme id under en anden bruger lækker ikke og opretter intet.
    conflict = PC.add_candidate(
        source="conversation_lookback", kind="open_loop",
        text="Forsøg på at overtage en andens kandidat-identitet",
        user_id="michelle", candidate_id="cl-stabil-1",
    )
    assert conflict["status"] == "skipped"
    assert PC.list_pending(user_id="michelle") == []


def test_tick_end_to_end_real_db_and_real_queue(real_db, monkeypatch):
    from core.services import proactive_candidates as PC

    _path, connect = real_db
    monkeypatch.setattr(PC, "connect", connect)
    _insert(connect, "q1", "chat-stille", "user", "Hvad blev der af PR #34?", minutes_ago=300)
    published = []
    result = tick(now=NOW, enabled=True,
                  publish=lambda kind, payload: published.append((kind, payload)))
    assert result["status"] == "candidate"
    pending = PC.list_pending(user_id="bjorn")
    assert len(pending) == 1
    assert pending[0]["candidate_id"] == result["candidate_id"]
    assert pending[0]["source"] == "conversation_lookback"
    assert published and published[0][0] == "conversation_lookback.candidate"
    assert "PR #34" not in str(published)  # metadata only, ingen tekst
    # Andet tik: sessionen er done-scannet, ingen dublet i køen.
    again = tick(now=NOW, enabled=True, publish=lambda kind, payload: None)
    assert again["status"] == "no_messages"
    assert len(PC.list_pending(user_id="bjorn")) == 1


def test_loader_matches_legacy_uid_hash_owner(real_db, monkeypatch):
    """Sessioner stemplet med den registrerede uid-hash (foer ~midten af
    december) skal matche den discord-id _owner_scope() returnerer."""
    _path, connect = real_db
    monkeypatch.setattr(CL, "_owner_aliases", lambda owner: (owner, "uid-hash-123"))
    _insert(connect, "q-old", "chat-gammel", "user", "Hvad blev der af PR #34?", minutes_ago=300)
    with connect() as conn:
        conn.execute("UPDATE chat_sessions SET owner_user_id = 'uid-hash-123' WHERE session_id = 'chat-gammel'")
        conn.commit()
    sessions, stats = CL._load_recent_sessions(now=NOW, max_sessions=5)
    assert [s[-1].session_id for s in sessions] == ["chat-gammel"]
    assert stats["eligible_total"] == 1


def test_flag_default_is_off():
    from core.runtime.settings import RuntimeSettings

    assert RuntimeSettings().conversation_lookback_enabled is False
