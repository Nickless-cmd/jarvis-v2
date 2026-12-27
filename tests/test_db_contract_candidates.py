"""Owner and lifecycle boundaries for ordinary chat sessions and inferred preferences."""

from contextlib import contextmanager
from datetime import datetime, UTC
from pathlib import Path
import os
from uuid import uuid4

import pytest

MARK = "synthblue"
LINE = "- Sammenligninger foretrækkes som tabeller med synthblue"
NOW = datetime.now(UTC).isoformat()


@pytest.fixture
def world(isolated_runtime, tmp_path):
    from core.runtime import db_core, db_users
    from core.identity.workspace_bootstrap import ensure_default_workspace

    assert tmp_path in Path(db_core.DB_PATH).resolve().parents
    assert tmp_path in Path.home().resolve().parents
    assert tmp_path in Path(os.environ["JARVIS_WORKSPACES_DIR"]).resolve().parents
    for who in ("a", "b"):
        user = "fixture" + who
        ws = "work" + who
        db_users.insert_user_row(
            user_id=user,
            email_hash=user,
            email_enc=b"",
            name=user,
            role="owner",
            workspace=ws,
            password_hash="",
            discord_id_enc=b"",
            totp_seed_enc=b"",
            created_at=NOW,
            updated_at=NOW,
        )
        assert tmp_path in ensure_default_workspace(ws).resolve().parents
    return isolated_runtime.db


@contextmanager
def account(who, sid=""):
    from core.identity import workspace_context as wc

    t = wc.set_context(
        workspace_name="work" + who,
        user_id="fixture" + who,
        role="owner",
        session_id=sid,
    )
    try:
        yield
    finally:
        wc.reset_context(t)


def session(who, text="Sammenlign de to priser"):
    from core.services.chat_sessions import create_chat_session, get_session_owner
    from core.runtime.db_core import connect
    from core.services.candidate_tracking import _owner_workspace_for_session

    with account(who):
        row = create_chat_session(title="fixture", ejer="fixture" + who)
        sid = row.get("session_id") or row["id"]
        with connect() as c:
            c.execute(
                "INSERT INTO chat_messages(message_id,session_id,role,content,user_id,workspace_name,created_at) VALUES (?,?,?,?,?,?,?)",
                (uuid4().hex, sid, "user", text, "fixture" + who, "work" + who, NOW),
            )
            c.commit()
        assert get_session_owner(sid) == "fixture" + who
        assert _owner_workspace_for_session(sid) == "work" + who
        return sid


def save(who, sid, label="inferred", line=LINE, confidence="high"):
    from core.services import end_of_run_memory_consolidation as e

    with account(who, sid):
        items = e._normalize_memory_items(
            [
                dict(
                    target="USER.md",
                    kind="preference",
                    confidence=confidence,
                    line=line,
                    evidence=label,
                    summary="Sammenligninger",
                    reason="synthetic",
                )
            ]
        )
        assert len(items) == 1
        rows = e._persist_memory_candidates(
            items=items, session_id=sid, run_id=uuid4().hex
        )
        assert len(rows) == 1 and rows[0]["owner_workspace"] == "work" + who
        return rows[0]


def apply(who):
    from core.identity.candidate_workflow import auto_apply_safe_user_md_candidates

    with account(who):
        return auto_apply_safe_user_md_candidates()["auto_applied"]


def read(who):
    from core.identity.workspace_bootstrap import ensure_default_workspace
    from core.services.prompt_sections.learned_about_user import build_learned_section

    with account(who):
        root = ensure_default_workspace("work" + who)
        file = root / "USER.md"
        text = file.read_text() if file.exists() else ""
        section = build_learned_section(
            "Sammenligninger som tabeller", workspace_dir=root
        )
        return (MARK in text, MARK in section)


@pytest.mark.parametrize("first,second", [("a", "b"), ("b", "a")])
def test_different_owners(world, first, second):
    a, b = session(first), session(second)
    one = save(first, a)
    assert one["evidence_class"] == "runtime_inference" and apply(first) == 0
    two = save(second, b)
    n = apply(second)
    rows = {
        r["owner_workspace"]: r["status"]
        for r in world.list_runtime_contract_candidates(target_file="USER.md")
    }
    assert one["candidate_id"] != two["candidate_id"]
    assert two["evidence_class"] == "runtime_inference" and n == 0
    assert rows == {"work" + first: "proposed", "work" + second: "proposed"}
    assert read(first) == (False, False) and read(second) == (False, False)


@pytest.mark.parametrize("first_label", ["inferred", "explicit"])
def test_withdrawn(world, first_label):
    from core.runtime.db_core import connect

    one = session("a")
    before = save("a", one, label=first_label)
    assert read("a") == (False, False)
    from core.services.chat_sessions import delete_chat_session

    with account("a"):
        assert delete_chat_session(one)
    with connect() as c:
        assert not c.execute(
            "SELECT id FROM chat_messages WHERE session_id=?", (one,)
        ).fetchall()
        assert not c.execute(
            "SELECT id FROM chat_sessions WHERE session_id=?", (one,)
        ).fetchall()
    row = world.list_runtime_contract_candidates(target_file="USER.md")[0]
    assert (
        row["status"],
        row["proposed_value"],
        row["summary"],
        row["status_reason"],
    ) == ("withdrawn", "", "", "user_deleted")
    assert read("a") == (False, False)
    two = session("a")
    after = save("a", two)
    n = apply("a")
    final = world.list_runtime_contract_candidates(target_file="USER.md")[0]
    assert after["candidate_id"] != before["candidate_id"]
    assert (
        after["evidence_class"] == "runtime_inference"
        and after["source_kind"] == "runtime-inference"
    )
    assert n == 0 and final["status"] == "proposed"
    assert read("a") == (False, False) and read("b") == (False, False)
    assert (
        world.get_runtime_contract_candidate(before["candidate_id"])["status"]
        == "withdrawn"
    )


@pytest.mark.parametrize("first,second", [("a", "b"), ("b", "a")])
def test_summary_section(world, first, second):
    from core.services.chat_sessions import delete_chat_session
    from core.services.session_distillation import build_previous_session_summaries
    from core.runtime.db_core import connect

    a, b = session(first), session(second)

    def presence(who, sid):
        with account(who, sid):
            section = build_previous_session_summaries(limit=3) or ""
            return ("fixturemarkerone" in section, "fixturemarkertwo" in section)

    world.session_summary_insert(
        session_id=a, run_id="synthetic-r-a", summary="fixturemarkerone"
    )
    world.session_summary_insert(
        session_id=b, run_id="synthetic-r-b", summary="fixturemarkertwo"
    )
    assert presence(first, a) == (True, False) and presence(second, b) == (False, True)
    with account(first, a):
        assert delete_chat_session(a)
    with connect() as c:
        assert not c.execute(
            "SELECT id FROM chat_messages WHERE session_id=?", (a,)
        ).fetchall()
        assert not c.execute(
            "SELECT id FROM chat_sessions WHERE session_id=?", (a,)
        ).fetchall()
        assert not c.execute(
            "SELECT id FROM session_summaries WHERE session_id=?", (a,)
        ).fetchall()
    anew = session(first)
    bnew = session(second)
    after_a, after_b = presence(first, anew), presence(second, bnew)
    assert a != anew and b != bnew
    assert after_a == (False, False) and after_b == (False, True)


@pytest.mark.parametrize("first,second", [("a", "b"), ("b", "a")])
def test_approval_is_workspace_scoped(world, first, second):
    from core.identity.candidate_workflow import approve_runtime_contract_candidate

    one = save(first, session(first))
    two = save(second, session(second))
    with account(second):
        approve_runtime_contract_candidate(two["candidate_id"])
    assert (
        world.get_runtime_contract_candidate(one["candidate_id"])["status"]
        == "proposed"
    )
    assert (
        world.get_runtime_contract_candidate(two["candidate_id"])["status"]
        == "approved"
    )


def test_same_owner_live_repeat(world):
    one = save("a", session("a"))
    two = save("a", session("a"))
    assert one["candidate_id"] == two["candidate_id"]
    assert two["evidence_class"] == "repeated_cross_session"
    assert apply("a") == 1
    assert read("a") == (True, True) and read("b") == (False, False)


def test_late_or_foreign_summary_cannot_enter_recent_section(world):
    from core.services.chat_sessions import delete_chat_session

    a, b = session("a"), session("b")
    with account("a"):
        assert delete_chat_session(a)
    world.session_summary_insert(session_id=a, summary="late")
    world.session_summary_insert(session_id=b, summary="positive")
    with account("b", b):
        assert [x["summary"] for x in world.session_summary_recent()] == ["positive"]


def test_deletion_rolls_back_summary_and_candidate_together(world):
    import sqlite3
    from core.services.chat_sessions import delete_chat_session

    sid = session("a")
    row = save("a", sid)
    world.session_summary_insert(session_id=sid, summary="rollback-cue")
    with world.connect() as conn:
        conn.execute(
            "CREATE TRIGGER synthetic_abort BEFORE DELETE ON chat_sessions "
            "BEGIN SELECT RAISE(ABORT, 'fixture failure'); END"
        )
    with account("a", sid):
        with pytest.raises(sqlite3.IntegrityError, match="fixture failure"):
            delete_chat_session(sid)
        assert [x["summary"] for x in world.session_summary_recent()] == [
            "rollback-cue"
        ]
    after = world.get_runtime_contract_candidate(row["candidate_id"])
    assert (after["status"], after["proposed_value"]) == (
        "proposed",
        row["proposed_value"],
    )


@pytest.mark.parametrize(
    "status", ["withdrawn", "superseded", "rejected", "applied", "unknown"]
)
def test_non_active_status_does_not_count_as_repeat(world, status):
    from core.services.end_of_run_memory_consolidation import _seen_in_another_session

    row = save("a", session("a"))
    world.update_runtime_contract_candidate_status(
        row["candidate_id"], status=status, updated_at=NOW
    )
    other = session("a")
    with account("a", other):
        assert not _seen_in_another_session(
            canonical_key=row["canonical_key"],
            target="USER.md",
            candidate_type="preference_update",
            session_id=other,
        )


def test_lookup_uses_workspace_even_if_latest_row_has_a_different_owner(world):
    from core.services.candidate_tracking import _candidate_already_applied

    one = save("a", session("a"))
    world.update_runtime_contract_candidate_status(
        one["candidate_id"], status="rejected", updated_at=NOW
    )
    two = save("b", session("b"))
    assert one["canonical_key"] == two["canonical_key"]
    key = {k: one[k] for k in ("candidate_type", "target_file", "canonical_key")}
    with account("a"):
        assert _candidate_already_applied(key)
    with account("b"):
        assert not _candidate_already_applied(key)
        assert _candidate_already_applied(one)


def test_summary_missing_principal_or_conflicting_stamps(world):
    from core.identity.workspace_context import reset_context, set_context

    sid = session("a")
    world.session_summary_insert(session_id=sid, summary="initial")
    token = set_context(workspace_name="worka", user_id="", session_id="")
    try:
        assert world.session_summary_recent() == []
    finally:
        reset_context(token)
    with account("a", sid):
        assert [x["summary"] for x in world.session_summary_recent()] == ["initial"]
        with world.connect() as conn:
            conn.execute(
                "UPDATE chat_sessions SET owner_user_id='fixtureb' WHERE session_id=?",
                (sid,),
            )
        assert world.session_summary_recent() == []
        with world.connect() as conn:
            conn.execute(
                "UPDATE chat_sessions SET owner_user_id='fixturea' WHERE session_id=?",
                (sid,),
            )
            conn.execute(
                "UPDATE chat_messages SET workspace_name='workb' WHERE session_id=?",
                (sid,),
            )
        assert world.session_summary_recent() == []


def test_other_workspace_does_not_block_safe_memory_fact(world):
    from core.identity.candidate_workflow import (
        _memory_candidate_eligible_for_auto_apply,
    )
    from core.services import end_of_run_memory_consolidation as e

    items = e._normalize_memory_items(
        [
            dict(
                target="MEMORY.md",
                kind="fact",
                confidence="high",
                line="- Projektets syntetiske testfarve er synthblue",
                evidence="explicit",
                summary="Testfarve",
                reason="fixture",
            )
        ]
    )
    for owner in ("a", "b"):
        sid = session(owner)
        with account(owner, sid):
            row = e._persist_memory_candidates(
                items=items, session_id=sid, run_id=uuid4().hex
            )[0]
            assert _memory_candidate_eligible_for_auto_apply(row)


def test_discord_generation_and_owner_guard_precede_cleanup(
    world, monkeypatch, tmp_path
):
    from core.services import discord_dm_attachments as dm

    monkeypatch.setattr(dm, "_root", lambda: tmp_path / "discord-not-live")
    sid = session("a")
    row = save("a", sid)
    world.session_summary_insert(session_id=sid, summary="discordcue")
    with world.connect() as conn:
        if "discord_dm_binding" not in {
            r[1] for r in conn.execute("PRAGMA table_info(chat_sessions)")
        }:
            conn.execute("ALTER TABLE chat_sessions ADD COLUMN discord_dm_binding TEXT")
        conn.execute(
            "UPDATE chat_sessions SET discord_dm_binding='fixture' WHERE session_id=?",
            (sid,),
        )
        gen = conn.execute(
            "SELECT id FROM chat_sessions WHERE session_id=?", (sid,)
        ).fetchone()[0]
    assert not dm.delete_session(sid, "fixtureb", expected_generation=gen)
    assert not dm.delete_session(sid, "fixturea", expected_generation=gen + 1)
    assert (
        world.get_runtime_contract_candidate(row["candidate_id"])["status"]
        == "proposed"
    )
    assert world.session_summary_for_session(sid)["summary"] == "discordcue"
    assert dm.delete_session(sid, "fixturea", expected_generation=gen)
    assert (
        world.get_runtime_contract_candidate(row["candidate_id"])["status"]
        == "withdrawn"
    )
    assert world.session_summary_for_session(sid) is None


def test_withdrawal_between_lookup_and_write_cancels_repeat(world, monkeypatch):
    from core.services import end_of_run_memory_consolidation as e
    from core.services.chat_sessions import delete_chat_session

    a, b = session("a"), session("a")
    original = save("a", a)
    persist = e.upsert_runtime_contract_candidate

    def race(**kwargs):
        assert kwargs["evidence_class"] == "repeated_cross_session"
        assert delete_chat_session(a)
        return persist(**kwargs)

    monkeypatch.setattr(e, "upsert_runtime_contract_candidate", race)
    row = save("a", b)
    assert (
        world.get_runtime_contract_candidate(original["candidate_id"])["status"]
        == "withdrawn"
    )
    assert (
        row["evidence_class"] == "runtime_inference"
        and "evidence=inferred" in row["support_summary"]
    )
    assert apply("a") == 0 and read("a") == (False, False)


def test_candidate_history_never_uses_another_users_text(world):
    from core.services.candidate_tracking import _candidate_history

    sid = session("a", "Jeg foretrækker dansk testblå")
    session("b", "Jeg foretrækker dansk testgul")
    with account("a", sid):
        history = _candidate_history(
            {"canonical_key": "user-preference:language:danish"}, session_id=sid
        )
    assert history["distinct_sessions"] == history["total_occurrences"] == 1
    assert "testblå" in str(history["samples"]) and "testgul" not in str(
        history["samples"]
    )
