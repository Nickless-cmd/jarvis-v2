"""Private quarantine and migrated-source lookups."""
from __future__ import annotations

import hashlib

from core.runtime import db_routines as facade  # facade first: migration imports back through it
from core.runtime import db_routine_migration as mig


class _Res:
    def __init__(self, rows):
        self._rows = rows

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)


class _Conn:
    def __init__(self, handler):
        self._handler = handler
        self.queries = []

    def execute(self, sql, params=()):
        self.queries.append((sql, params))
        return _Res(self._handler(sql, params))

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _patch(monkeypatch, handler):
    monkeypatch.setattr(facade, "_ensure_tables", lambda conn: None)
    monkeypatch.setattr(facade, "connect", lambda: _Conn(handler))


def test_get_legacy_routine_id_returns_linked(monkeypatch):
    _patch(monkeypatch, lambda sql, p: [("routine-1",)])
    assert mig.get_legacy_routine_id(source_kind="discord", source_id="s1") == "routine-1"


def test_get_legacy_routine_id_missing_is_none(monkeypatch):
    _patch(monkeypatch, lambda sql, p: [])
    assert mig.get_legacy_routine_id(source_kind="discord", source_id="s1") is None


def test_hidden_migrated_source_ids_empty_short_circuits(monkeypatch):
    monkeypatch.setattr(facade, "connect", lambda: (_ for _ in ()).throw(AssertionError("no db")))
    assert mig.hidden_migrated_source_ids(source_kind="discord", source_ids=[]) == set()


def test_hidden_migrated_source_ids_includes_linked_and_quarantined(monkeypatch):
    source_kind = "discord"
    qhash = hashlib.sha256(f"{source_kind}:b".encode("utf-8")).hexdigest()

    def handler(sql, p):
        if "routine_legacy_links" in sql:
            return [("a",)]
        if "routine_migration_quarantine" in sql:
            return [(qhash,)]
        return []

    _patch(monkeypatch, handler)
    assert mig.hidden_migrated_source_ids(source_kind=source_kind, source_ids=["a", "b", "c"]) == {"a", "b"}


def test_put_quarantine_returns_existing_row(monkeypatch):
    existing = {"quarantine_id": "q1", "source_kind": "discord", "source_id_hash": "h"}
    _patch(monkeypatch, lambda sql, p: [existing] if "SELECT" in sql else [])
    out = mig.put_quarantine(
        source_kind="discord", source_id_hash="h",
        source_reference={}, classifier_evidence={}, reason_code="r",
    )
    assert out == existing
