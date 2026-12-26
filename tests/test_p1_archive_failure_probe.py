"""P1 negative controls: ordinary deletion requires a durable encrypted undo copy."""
from __future__ import annotations

import importlib.util
import asyncio
import sys
import sqlite3
from pathlib import Path
import pytest


def _helpers():
    name = "_codex_p1_archive_probe_helpers"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(
            name, Path(__file__).with_name("test_p1_deletion_verification_opus.py"))
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


two_owners = _helpers().two_owners


def _counts(owner):
    from core.runtime.db_core import connect
    with connect() as conn:
        return {
            "messages": conn.execute(
                "SELECT COUNT(*) FROM chat_messages WHERE session_id=? AND user_id=?",
                (owner.sid, owner.uid)).fetchone()[0],
            "senses": conn.execute(
                "SELECT COUNT(*) FROM sensory_memories WHERE user_id=?", (owner.uid,)).fetchone()[0],
            "brain": conn.execute(
                "SELECT COUNT(*) FROM private_brain_records WHERE user_id=?", (owner.uid,)).fetchone()[0],
        }


def _stopped(call):
    try:
        result = call()
    except Exception:
        return True
    return isinstance(result, dict) and result.get("status") == "error"


def test_missing_undo_key_stops_single_layer_before_data_loss(two_owners, monkeypatch):
    from core.services import account_data_controls as adc, deletion_undo
    victim, control, *_ = two_owners
    before_v, before_c = _counts(victim), _counts(control)
    assert before_v["senses"] > 0
    monkeypatch.setattr(deletion_undo, "encryption_key", lambda _uid: None)

    stopped = _stopped(lambda: adc.delete_layer(victim.uid, "senses"))
    assert _counts(victim) == before_v
    assert _counts(control) == before_c
    assert stopped


def test_missing_undo_key_stops_delete_all_without_partial_deletion(two_owners, monkeypatch):
    from core.services import account_data_controls as adc, deletion_undo
    victim, control, *_ = two_owners
    before_v, before_c = _counts(victim), _counts(control)
    assert all(before_v.values())
    monkeypatch.setattr(deletion_undo, "encryption_key", lambda _uid: None)

    stopped = _stopped(lambda: adc.delete_all(victim.uid))
    assert _counts(victim) == before_v
    assert _counts(control) == before_c
    assert stopped


def test_later_archive_failure_cannot_leave_earlier_layers_deleted(two_owners, monkeypatch):
    from core.services import account_data_controls as adc, deletion_undo
    victim, control, *_ = two_owners
    before_v, before_c = _counts(victim), _counts(control)
    original = deletion_undo.archive

    def fail_brain(conn, user_id, layer, **kwargs):
        if layer == "brain":
            raise RuntimeError("synthetic archive write failure")
        return original(conn, user_id, layer, **kwargs)

    monkeypatch.setattr(deletion_undo, "archive", fail_brain)
    stopped = _stopped(lambda: adc.delete_all(victim.uid))
    assert _counts(victim) == before_v
    assert _counts(control) == before_c
    assert stopped


def test_account_api_reports_stopped_deletion_and_keeps_data(two_owners, monkeypatch):
    from apps.api.jarvis_api.routes import account
    from core.services import deletion_undo
    victim, control, *_ = two_owners
    before_v, before_c = _counts(victim), _counts(control)
    monkeypatch.setattr(account, "current_context_snapshot", lambda: {"user_id": victim.uid})
    monkeypatch.setattr(deletion_undo, "encryption_key", lambda _uid: None)

    stopped = _stopped(lambda: asyncio.run(account.account_delete_layer("senses")))
    assert _counts(victim) == before_v
    assert _counts(control) == before_c
    assert stopped


def test_stopped_delete_all_can_retry_and_restore_with_key(two_owners, monkeypatch):
    from core.services import account_data_controls as adc, deletion_undo
    victim, control, *_ = two_owners
    before_v, before_c = _counts(victim), _counts(control)
    real_key = deletion_undo.encryption_key
    with monkeypatch.context() as patch:
        patch.setattr(deletion_undo, "encryption_key", lambda _uid: None)
        assert _stopped(lambda: adc.delete_all(victim.uid))
    assert _counts(victim) == before_v
    assert deletion_undo.encryption_key is real_key

    result = adc.delete_all(victim.uid)
    assert not any(row.get("failed") for row in result["results"])
    deleted = _counts(victim)
    assert all(value == 0 for value in deleted.values())
    restored = deletion_undo.restore_user(victim.uid)
    assert restored.get("status") != "error"
    assert _counts(victim) == before_v
    assert _counts(control) == before_c


def test_verified_empty_layer_needs_no_undo_key(two_owners, monkeypatch):
    from core.services import account_data_controls as adc, deletion_undo
    empty_owner = _helpers()._make_owner("empty")
    assert _counts(empty_owner)["senses"] == 0
    monkeypatch.setattr(deletion_undo, "encryption_key", lambda _uid: None)
    result = adc.delete_layer(empty_owner.uid, "senses")
    assert result["deleted"] == 0
    assert result.get("failed") in (0, None)


@pytest.mark.parametrize("layer", ["identity", "all"])
def test_unreadable_daily_file_stops_identity_before_loss(two_owners, monkeypatch, layer):
    from core.runtime.workspace_paths import workspace_dir
    from core.services import account_data_controls as adc, workspace_crypto
    victim, control, *_ = two_owners
    daily = Path(workspace_dir(victim.uid)) / "memory" / "daily" / "2026-12-26.md"
    control_daily = Path(workspace_dir(control.uid)) / "memory" / "daily" / "2026-12-26.md"
    before = daily.read_bytes()
    control_before = control_daily.read_bytes()
    before_counts, control_counts = _counts(victim), _counts(control)
    real_read = workspace_crypto.read_text_for_path

    def fail_daily(path):
        if Path(path) == daily:
            raise OSError("synthetic daily read failure")
        return real_read(path)

    monkeypatch.setattr(workspace_crypto, "read_text_for_path", fail_daily)
    stopped = _stopped(lambda: adc.delete_all(victim.uid) if layer == "all"
                       else adc.delete_layer(victim.uid, "identity"))
    remaining = daily.read_bytes() if daily.exists() else None
    assert stopped, f"{layer} continued despite daily read failure; daily remains={remaining is not None}"
    assert remaining == before
    assert control_daily.read_bytes() == control_before
    assert _counts(victim) == before_counts
    assert _counts(control) == control_counts


def test_delete_all_archive_commit_failure_preserves_data_and_prior_archive(two_owners, monkeypatch):
    from core.runtime import db
    from core.runtime.db_core import connect
    from core.services import account_data_controls as adc, deletion_undo
    victim, control, *_ = two_owners
    before_v, before_c = _counts(victim), _counts(control)
    with connect() as conn:
        prior = deletion_undo.archive(conn, victim.uid, "identity",
                                      files={"prior": "keep"},
                                      key=deletion_undo.encryption_key(victim.uid))
        conn.commit()
    with connect() as conn:
        archive_ids = [r[0] for r in conn.execute(
            "SELECT archive_id FROM deletion_undo_archive WHERE user_id=? ORDER BY archive_id",
            (victim.uid,))]
    assert archive_ids == [prior["archive_id"]]
    real_connect, real_archive = db.connect, adc._archive_all_undo

    class CommitFailure:
        def __init__(self):
            self.conn = real_connect()

        def __enter__(self):
            self.conn.__enter__()
            return self

        def __exit__(self, *args):
            return self.conn.__exit__(*args)

        def __getattr__(self, name):
            return getattr(self.conn, name)

        def commit(self):
            raise sqlite3.OperationalError("synthetic undo commit failure")

    def fail_archive_commit(uid, collected):
        with monkeypatch.context() as patch:
            patch.setattr(db, "connect", CommitFailure)
            return real_archive(uid, collected)

    monkeypatch.setattr(adc, "_archive_all_undo", fail_archive_commit)
    assert _stopped(lambda: adc.delete_all(victim.uid))
    assert _counts(victim) == before_v
    assert _counts(control) == before_c
    with connect() as conn:
        after_ids = [r[0] for r in conn.execute(
            "SELECT archive_id FROM deletion_undo_archive WHERE user_id=? ORDER BY archive_id",
            (victim.uid,))]
    assert after_ids == archive_ids


@pytest.mark.parametrize("layer", ["identity", "all"])
def test_existing_daily_file_read_as_missing_stops_before_loss(two_owners, monkeypatch, layer):
    from core.runtime.workspace_paths import workspace_dir
    from core.services import account_data_controls as adc, workspace_crypto
    victim, control, *_ = two_owners
    daily = Path(workspace_dir(victim.uid)) / "memory" / "daily" / "2026-12-26.md"
    before = daily.read_bytes()
    before_v, before_c = _counts(victim), _counts(control)
    real_read = workspace_crypto.read_text_for_path

    def missing_daily(path):
        return None if Path(path) == daily else real_read(path)

    monkeypatch.setattr(workspace_crypto, "read_text_for_path", missing_daily)
    stopped = _stopped(lambda: adc.delete_all(victim.uid) if layer == "all"
                       else adc.delete_layer(victim.uid, "identity"))
    remaining = daily.read_bytes() if daily.exists() else None
    assert stopped, f"{layer} treated an existing but unreadable file as empty; daily remains={remaining is not None}"
    assert remaining == before
    assert _counts(victim) == before_v
    assert _counts(control) == before_c
