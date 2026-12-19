"""DM-binding: fail-closed flag, HMAC-tag og contextvar-binding."""
import pytest

from core.services import discord_dm_authority as dm


class _Row:
    def __init__(self, value):
        self.value = value

    def fetchone(self):
        return (self.value,)


class _Conn:
    def __init__(self, value):
        self.value = value

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, *a, **k):
        return _Row(self.value)


def test_pilot_enabled_reads_exact_true(monkeypatch):
    import core.runtime.db_core as db_core
    monkeypatch.setattr(db_core, "connect", lambda: _Conn("true"))
    assert dm.pilot_enabled() is True
    monkeypatch.setattr(db_core, "connect", lambda: _Conn("1"))
    assert dm.pilot_enabled() is False


def test_pilot_enabled_fails_closed_on_db_error(monkeypatch):
    import core.runtime.db_core as db_core
    monkeypatch.setattr(db_core, "connect", lambda: (_ for _ in ()).throw(RuntimeError("no db")))
    assert dm.pilot_enabled() is False


def test_tag_is_a_deterministic_hmac(monkeypatch):
    monkeypatch.setattr(dm, "_binding_secret", lambda: b"k" * 32)
    a = dm._tag("bot", "chan", "auth", "uid")
    assert a == dm._tag("bot", "chan", "auth", "uid")
    assert len(a) == 64
    assert a != dm._tag("bot", "chan", "auth", "other")


def test_tag_requires_all_fields(monkeypatch):
    monkeypatch.setattr(dm, "_binding_secret", lambda: b"k" * 32)
    with pytest.raises(ValueError, match="DM binding fields missing"):
        dm._tag("bot", "", "auth", "uid")


def test_binding_roundtrip_and_defaults():
    assert dm.bound_session() == ""
    assert dm.bound_identity() is None
    session = dm.DMSession("s1", "p1", "owner", "bjorn", "b", "c", "a", "tag")
    token = dm.bind(session)
    try:
        assert dm.bound_session() == "s1"
        assert dm.bound_identity() is session
    finally:
        dm.reset(token)
    assert dm.bound_session() == ""


def test_principal_requires_an_enabled_pilot(monkeypatch):
    assert dm.principal() is None
    session = dm.DMSession("s1", "p1", "owner", "bjorn", "b", "c", "a", "tag")
    token = dm.bind(session)
    try:
        monkeypatch.setattr(dm, "pilot_enabled", lambda: False)
        assert dm.principal() == ""
    finally:
        dm.reset(token)


def test_validate_fails_closed(monkeypatch):
    monkeypatch.setattr(dm, "_principal_for_author",
                        lambda *a, **k: (_ for _ in ()).throw(ValueError("x")))
    session = dm.DMSession("s1", "p1", "owner", "bjorn", "b", "c", "a", "tag")
    assert dm.validate(session) is False


def test_delete_owned_dm_session_rejects_blank_input():
    assert dm.delete_owned_dm_session("", "u") is False
    assert dm.delete_owned_dm_session("s", "") is False
