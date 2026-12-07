"""Inferens-identiteten skal overleve trådskiftet — ellers er den teater.

MÅLT 7/12-2026 (fase 2): ``costs.run_id`` var tom i 27.522 cheap-, 13.091
cheap-balanced- og 650 daemon-rækker. Konklusionen «kørselsløse kald» var
forkert. Målt direkte i en ContextVar: hovedtråden havde 'visible-abc123',
barnetråden havde ''. Identiteten blev ikke aldrig etableret — den gik tabt i
trådgrænsen, fordi ``threading.Thread`` starter med en TOM kontekst.

Testene her går den vej der faktisk fejlede: en ContextVar sat i én tråd, læst
i en anden, og til sidst skrevet i ``costs`` gennem ``record_cost``.
"""
from __future__ import annotations

import sqlite3
import threading


def _conn_factory(db):
    class _Conn:
        def __enter__(self):
            return db

        def __exit__(self, *a):
            return False

    return lambda: _Conn()


def _costs_db():
    """Produktionens kolonner — ikke et subset. Ellers måler testen sin egen stub."""
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.execute(
        """CREATE TABLE costs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            lane TEXT NOT NULL, provider TEXT NOT NULL, model TEXT NOT NULL,
            input_tokens INTEGER NOT NULL DEFAULT 0,
            output_tokens INTEGER NOT NULL DEFAULT 0,
            cost_usd REAL NOT NULL DEFAULT 0,
            cache_hit_tokens INTEGER NOT NULL DEFAULT 0,
            cache_miss_tokens INTEGER NOT NULL DEFAULT 0,
            reasoning_tokens INTEGER NOT NULL DEFAULT 0,
            user_id TEXT NOT NULL DEFAULT '',
            run_id TEXT NOT NULL DEFAULT '',
            request_id TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            attempt_id TEXT NOT NULL DEFAULT '',
            producer TEXT NOT NULL DEFAULT '',
            purpose TEXT NOT NULL DEFAULT '',
            provider_request_id TEXT NOT NULL DEFAULT '')"""
    )
    db.execute(
        """CREATE TABLE visible_runs (
            run_id TEXT PRIMARY KEY, user_id TEXT NOT NULL DEFAULT '')"""
    )
    db.execute(
        """CREATE TABLE agent_runs (
            run_id TEXT PRIMARY KEY, owner_user_id TEXT NOT NULL DEFAULT '')"""
    )
    return db


def test_identiteten_tabes_ikke_ved_traadskift(monkeypatch):
    """Kernen i fejlen: en rå Thread mister konteksten, spawn() bevarer den."""
    from core.services import inference_identity as ident

    set_ident = {}
    raw_ident = {}

    def barn():
        set_ident.update(ident.current_identity())

    with ident.attempt("cheap_balancer", "background_balance"):
        # Rå tråd: konteksten arves IKKE — det var den målte fejl.
        t = threading.Thread(target=barn)
        t.start()
        t.join()

        def barn_propageret():
            raw_ident.update(ident.current_identity())

        t2 = ident.spawn(barn_propageret)
        t2.start()
        t2.join()

    assert set_ident["attempt_id"] == "", "rå tråd skal tabe konteksten (den målte fejl)"
    assert raw_ident["producer"] == "cheap_balancer", "spawn() skal bære identiteten"
    assert raw_ident["purpose"] == "background_balance"
    assert raw_ident["attempt_id"].startswith("att-")


def test_record_cost_skriver_identiteten_fra_konteksten(monkeypatch):
    """Et kald uden run_id men MED kontekst skal stadig kunne spores."""
    from core.costing import ledger
    from core.services import inference_identity as ident

    db = _costs_db()
    monkeypatch.setattr(ledger, "connect", _conn_factory(db))

    with ident.attempt("daemon:brain", "consolidation") as aid:
        ident.note_provider_request_id("req-from-provider")
        ledger.record_cost(
            lane="brain_daemon", provider="ollama", model="m",
            input_tokens=10, output_tokens=5,
        )

    row = db.execute("SELECT * FROM costs").fetchone()
    assert row["run_id"] == "", "et daemon-kald har intet run — det skal stå ærligt"
    assert row["attempt_id"] == aid
    assert row["producer"] == "daemon:brain"
    assert row["purpose"] == "consolidation"
    assert row["provider_request_id"] == "req-from-provider"


def test_kalderens_egne_vaerdier_vinder_over_konteksten(monkeypatch):
    """En kalder der ved bedre må ikke overskrives af ContextVar'en."""
    from core.costing import ledger
    from core.services import inference_identity as ident

    db = _costs_db()
    monkeypatch.setattr(ledger, "connect", _conn_factory(db))

    with ident.attempt("cheap_balancer", "balance"):
        ledger.record_cost(
            lane="cheap", provider="p", model="m",
            attempt_id="att-eksplicit", producer="eksplicit-producent",
        )

    row = db.execute("SELECT * FROM costs").fetchone()
    assert row["attempt_id"] == "att-eksplicit"
    assert row["producer"] == "eksplicit-producent"


def test_uden_kontekst_er_felterne_aerligt_tomme(monkeypatch):
    """Ingen kontekst = tomme felter. Ikke et opdigtet id."""
    from core.costing import ledger

    db = _costs_db()
    monkeypatch.setattr(ledger, "connect", _conn_factory(db))

    ledger.record_cost(lane="legacy", provider="p", model="m")

    row = db.execute("SELECT * FROM costs").fetchone()
    assert row["attempt_id"] == ""
    assert row["producer"] == ""
    assert row["purpose"] == ""


def test_attempt_nulstilles_efter_brug():
    """En genbrugt worker-tråd må ikke bære en fremmed identitet videre."""
    from core.services import inference_identity as ident

    with ident.attempt("a", "b"):
        assert ident.current_identity()["producer"] == "a"
    assert ident.current_identity()["producer"] == ""
    assert ident.current_identity()["attempt_id"] == ""
