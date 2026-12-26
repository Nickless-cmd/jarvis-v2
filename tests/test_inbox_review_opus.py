"""Opus (26/12-2026): uafhængigt review af Unified Inbox-kandidat 991f8b293 — negative kontroller og karakteriseringer. Isoleret, ingen produktionsdata."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import pytest

from core.runtime import db_inbox
from core.services import inbox_binding as ib

BRUGER = "bjorn"


@pytest.fixture
def db(monkeypatch, tmp_path):
    sti = tmp_path / "inbox.db"

    @contextmanager
    def _connect():
        k = sqlite3.connect(sti, timeout=5.0)
        k.row_factory = sqlite3.Row
        try:
            yield k
            k.commit()
        finally:
            k.close()

    monkeypatch.setattr(db_inbox, "connect", _connect)
    monkeypatch.setattr(db_inbox, "_skema_klar", False)
    return sti


def _gate(kilde_id, expires_at):
    db_inbox.opret_eller_hent(bruger_id=BRUGER, kildetype="job", kilde_id=kilde_id, kraever_handling=True)
    db_inbox.saet_udloeb(bruger_id=BRUGER, kilde_id=kilde_id, expires_at=expires_at)


def _row(kilde_id):
    with db_inbox.connect() as c:
        return dict(c.execute("SELECT status, kraever_handling, bloker, afgjort_at, gate_frigivet_at FROM inbox_items WHERE kilde_id=?", (kilde_id,)).fetchone())


def test_expired_gate_preserves_registered_requirement_and_releases_gate(db):
    """Udløb stopper gaten, men efterlader et præcist historisk handlingskrav."""
    past = (datetime.now(UTC) - timedelta(minutes=5)).isoformat()
    _gate("g-1", past)
    assert _row("g-1")["kraever_handling"] == 1
    assert db_inbox.fej_udloebne()["gate_frigivet"] == 1
    r = _row("g-1")
    assert (r["status"], r["kraever_handling"], r["bloker"], r["afgjort_at"]) == ("aaben", 1, 0, "")
    assert r["gate_frigivet_at"]
    post = db_inbox.hent(bruger_id=BRUGER, kilde_id="g-1")
    assert post["kraever_handling"] is False
    assert post["handlingskrav_registreret"] is True
    assert db_inbox.fej_udloebne()["gate_frigivet"] == 0          # idempotent
    # A later edit to the deadline cannot silently resurrect the released gate.
    future = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    db_inbox.saet_udloeb(bruger_id=BRUGER, kilde_id="g-1", expires_at=future)
    assert db_inbox.hent(bruger_id=BRUGER, kilde_id="g-1")["kraever_handling"] is False


def test_sweep_compares_instants_not_text_for_offset_stamps(db):
    """NEGATIV KONTROL for julianday-ændringen: `09:30-02:00` er 11:30 UTC (fremtid) men sorterer FØR en UTC-tekst på 10:00 — må ikke frigives.
    `11:30+02:00` er 09:30 UTC (fortid) — skal frigives."""
    nu = datetime.now(UTC).replace(microsecond=0)
    future_local = (nu + timedelta(hours=1)).astimezone(__import__("datetime").timezone(timedelta(hours=-2))).isoformat()
    past_local = (nu - timedelta(hours=1)).astimezone(__import__("datetime").timezone(timedelta(hours=2))).isoformat()
    _gate("g-future", future_local)
    _gate("g-past", past_local)
    assert db_inbox.fej_udloebne()["gate_frigivet"] == 1
    assert _row("g-future")["gate_frigivet_at"] == ""
    assert _row("g-past")["gate_frigivet_at"]


def test_old_informing_sweeper_is_a_noop_so_nothing_else_closes_rows(db):
    """KARAKTERISERING: efter kandidaten lukker INTET i produktionskoden en åben post automatisk (undtagen eksplicitte kvitteringer); kun planlæggeren (ikke en overgang) kan foreslå."""
    db_inbox.opret_eller_hent(bruger_id=BRUGER, kildetype="run_closure", kilde_id="i-1", kraever_handling=False)
    with db_inbox.connect() as c:
        old = (datetime.now(UTC) - timedelta(days=30)).isoformat()
        c.execute("UPDATE inbox_items SET created_at=?, vist_at=? WHERE kilde_id='i-1'", (old, old))
    assert db_inbox.luk_forældede_informerende(dage=1) == {"status": "ok", "opryddet": 0}
    assert _row("i-1")["status"] == "aaben"


@pytest.mark.parametrize("action", ["wake", "read", "register"])
def test_expired_source_authority_per_action(monkeypatch, action):
    """Hvad en udløbet kilde-autoritet tillader pr. handling. Kandidaten fjernede `reason == 'expired'` for read OG register; kun wake afvises.
    `register` bruges af routine_dispatch (booking af forekomst) og inbox_legacy_repair (genbinding)."""
    scope = ib.InboxScope(owner_id="u1", domain="chat", session_id="s1", workspace="w")
    past = (datetime.now(UTC) - timedelta(minutes=5)).isoformat()
    auth = ib.SourceAuthority(scope=scope, source_kind="routine", source_id="r1", occurrence_id="o1", authority_ref="ref", revision=1,
                              wake_allowed=True, active=True, expires_at=past)
    monkeypatch.setattr(ib, "_resolvers", {"routine": lambda s, o: auth})
    monkeypatch.setattr(ib, "_validate_scope", lambda s: True)   # scope-validering kræver rigtige sessioner; irrelevant for fristen
    d = ib.evaluate_authority("routine", "r1", "o1", action=action)
    print("EXPIRED-AUTH", action, d.allowed, d.reason)
    assert (d.allowed, d.reason) == ((True, "authorized") if action == "read" else (False, "expired"))


def test_rollback_preflight_exit_code_is_nonzero_for_unsafe_and_unknown(tmp_path):
    """En shell-gate maa ikke fortolke unsafe eller unknown som sikker rollback."""
    import json
    import subprocess
    import sys
    from pathlib import Path

    p = tmp_path / "s.db"
    c = sqlite3.connect(p)
    c.execute("create table inbox_items(id integer primary key, bruger_id text, session_id text, status text)")
    c.execute("insert into inbox_items(bruger_id,session_id,status) values('K','s1','aaben')")
    c.commit()
    c.close()
    script = str(Path(__file__).resolve().parents[1] / "scripts" / "inbox_rollback_reachability.py")

    def run(canonical):
        r = subprocess.run([sys.executable, script, "--db", str(p), "--canonical-owner", canonical, "--legacy-owner", "L"], capture_output=True, text=True)
        return r.returncode, json.loads(r.stdout)

    rc, out = run("K")
    assert (rc, out["verdict"], out["automatic_rollback_safe"]) == (1, "unsafe", False)
    rc, out = run("Z")
    assert (rc, out["verdict"], out["automatic_rollback_safe"]) == (2, "unknown", False)
