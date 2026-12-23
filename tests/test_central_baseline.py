"""P0.5: Centralen-baseline — read-only aggregat af de 10 målepunkter.

Testene måler FUNKTIONEN: `baseline()` samler målepunkter fra eksisterende
kilder uden at skrive, melder de tre ikke-målbare punkter eksplicit (aldrig
som nul), og `gem_snapshot()` skriver kun værdier der faktisk findes.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from core.services import central_baseline as cb


def _nu(offset_timer: int = 0) -> str:
    return (datetime.now(timezone.utc) + timedelta(hours=offset_timer)).isoformat()


@pytest.fixture()
def temp_db(tmp_path, monkeypatch):
    """Isoleret temp-DB med de fem kildetabeller — ingen skrivning til drift."""
    db = tmp_path / "baseline.db"
    conn = sqlite3.connect(str(db))
    conn.execute(
        "CREATE TABLE visible_runs (id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT UNIQUE, "
        "lane TEXT, provider TEXT, model TEXT, status TEXT, started_at TEXT, finished_at TEXT, "
        "text_preview TEXT, error TEXT, capability_id TEXT, user_id TEXT, tool_scope TEXT, "
        "verified_delivery INTEGER, verification_basis TEXT)"
    )
    conn.execute(
        "CREATE TABLE execution_budget_calls (run_id TEXT, round_key TEXT, call_id TEXT, "
        "forsog INTEGER, settled INTEGER, dispatched INTEGER, operation_key TEXT, "
        "effect_class TEXT, outcome_state TEXT, operation_scope TEXT, receipt TEXT, "
        "reconciled INTEGER, idempotency_key TEXT, tool_name TEXT, "
        "PRIMARY KEY (run_id, round_key, call_id))"
    )
    conn.execute(
        "CREATE TABLE svar_tempo_maalinger (run_id TEXT PRIMARY KEY, ttft_ms REAL, "
        "tok_per_sek REAL, output_tokens INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL)"
    )
    conn.execute(
        "CREATE TABLE chat_messages (id INTEGER PRIMARY KEY AUTOINCREMENT, message_id TEXT, "
        "session_id TEXT, role TEXT, content TEXT, created_at TEXT, user_id TEXT, "
        "workspace_name TEXT, reasoning_content TEXT, git_sha TEXT, content_json TEXT, "
        "encrypted INTEGER, run_id TEXT)"
    )
    conn.commit()

    def _conn():
        c = sqlite3.connect(str(db))
        c.execute("PRAGMA busy_timeout = 5000")
        return c

    monkeypatch.setattr(cb, "_conn", _conn)
    monkeypatch.setattr(
        cb,
        "_revisioner",
        lambda start: {
            "measurable": True,
            "flader": 1,
            "revisioner_i_alt": 2,
            "revisioner_i_vindue": 1,
        },
    )
    from core.services import flade_projektion

    monkeypatch.setattr(
        flade_projektion,
        "projektion",
        lambda d: {
            "dage": d,
            "taelling": {
                "i_alt": 0,
                "fejl": {},
                "ack": {"ack_afvist": 1, "ack_ukendt": 2},
            },
            "daekning": {"dage": d},
            "adoption": {"dage": d},
            "ack_observation": {"status": "not_projected", "coverage": "none"},
        },
    )
    yield conn
    conn.close()


def _tilfoej_run(conn, run_id: str, *, started: str, finished: str | None, status: str = "completed",
                 verified: int | None = None, basis: str | None = None) -> None:
    conn.execute(
        "INSERT INTO visible_runs (run_id, status, started_at, finished_at, "
        "verified_delivery, verification_basis) VALUES (?,?,?,?,?,?)",
        (run_id, status, started, finished, verified, basis),
    )


def _tilfoej_besked(conn, content_json: str | None, *, created: str | None = None) -> None:
    conn.execute(
        "INSERT INTO chat_messages (role, content, content_json, created_at) VALUES ('assistant', '', ?, ?)",
        (content_json, created or _nu(-1)),
    )


def _blokke(*faser: str) -> str:
    return json.dumps(
        [{"type": "text", "text": "x", "phase": f} for f in faser], ensure_ascii=False
    )


def test_baseline_har_alle_maalepunkter_og_er_readonly(temp_db):
    foer = temp_db.execute("SELECT COUNT(*) FROM chat_messages").fetchone()[0]
    b = cb.baseline(1)
    assert b["mode"] == "central-baseline-v1"
    assert b["dage"] == 1
    assert {
        "synteser_pr_tur",
        "runder_pr_run",
        "tid_til_terminal",
        "ttft",
        "verificeret_leverance",
        "revisioner",
        "flade_brug",
        "ack_status",
        "tid_til_foerste_syntese",
        "revisionsdrift",
        "reconnect_konvergens",
    } <= set(b["points"])
    assert temp_db.execute("SELECT COUNT(*) FROM chat_messages").fetchone()[0] == foer


def test_ikke_maalbare_punkter_er_ikke_nul(temp_db):
    p = cb.baseline(1)["points"]
    for navn in ("tid_til_foerste_syntese", "revisionsdrift", "reconnect_konvergens"):
        assert p[navn]["measurable"] is False
        assert p[navn]["reason"]


def test_synteser_pr_tur_taeller_commentary_blokke(temp_db):
    _tilfoej_besked(temp_db, _blokke("commentary", "commentary", "final_answer"))
    _tilfoej_besked(temp_db, _blokke("final_answer"))
    _tilfoej_besked(temp_db, "ikke-json")
    temp_db.commit()
    s = cb.baseline(1)["points"]["synteser_pr_tur"]
    assert s["measurable"] is True
    assert s["ture"] == 2
    assert s["median"] == 1.0
    assert s["max"] == 2
    assert s["synteser_i_alt"] == 2
    assert s["uparsebare"] == 1


def test_runder_pr_run_og_tid_til_terminal(temp_db):
    _tilfoej_run(temp_db, "r1", started=_nu(-0.2), finished=_nu(-0.1))
    _tilfoej_run(temp_db, "r2", started=_nu(-0.2), finished=_nu(-0.18))
    for i in range(3):
        temp_db.execute(
            "INSERT INTO execution_budget_calls (run_id, round_key, call_id) VALUES (?,?,?)",
            ("r1", f"rk{i}", f"c{i}"),
        )
    temp_db.execute(
        "INSERT INTO execution_budget_calls (run_id, round_key, call_id) VALUES (?,?,?)",
        ("r2", "rk0", "c0"),
    )
    temp_db.commit()
    p = cb.baseline(1)["points"]
    assert p["runder_pr_run"]["measurable"] is True
    assert p["runder_pr_run"]["runs"] == 2
    assert p["runder_pr_run"]["median"] == 2.0
    assert p["runder_pr_run"]["max"] == 3
    assert p["tid_til_terminal"]["measurable"] is True
    assert p["tid_til_terminal"]["runs"] == 2
    assert p["tid_til_terminal"]["median_ms"] == pytest.approx(216000.0, abs=1000.0)


def test_verificeret_leverance_og_ttft(temp_db):
    _tilfoej_run(temp_db, "r1", started=_nu(-0.2), finished=_nu(-0.1), verified=1,
                 basis='{"completeness":"passed"}')
    _tilfoej_run(temp_db, "r2", started=_nu(-0.2), finished=_nu(-0.1), verified=0,
                 basis='{"completeness":"failed"}')
    temp_db.execute(
        "INSERT INTO svar_tempo_maalinger (run_id, ttft_ms, created_at) VALUES (?,?,?)",
        ("r1", 1200.0, _nu(-0.1)),
    )
    temp_db.execute(
        "INSERT INTO svar_tempo_maalinger (run_id, ttft_ms, created_at) VALUES (?,?,?)",
        ("r2", 1800.0, _nu(-0.1)),
    )
    temp_db.commit()
    p = cb.baseline(1)["points"]
    assert p["verificeret_leverance"]["runs_med_basis"] == 2
    assert p["verificeret_leverance"]["verificerede"] == 1
    assert p["verificeret_leverance"]["andel_pct"] == 50.0
    assert p["ttft"]["maalinger"] == 2
    assert p["ttft"]["median_ms"] == 1500.0


def test_flade_og_ack_genbruger_projektionen(temp_db):
    p = cb.baseline(1)["points"]
    assert p["flade_brug"]["measurable"] is True
    assert p["flade_brug"]["adoption"]["dage"] == 1
    assert p["ack_status"]["ack_observation"]["status"] == "not_projected"
    assert p["ack_status"]["ack_afvist"] == 1
    assert p["ack_status"]["ack_ukendt"] == 2


def test_gem_snapshot_skriver_kun_vaerdier_der_findes(temp_db, monkeypatch):
    _tilfoej_run(temp_db, "r1", started=_nu(-0.2), finished=_nu(-0.1), verified=1, basis="{}")
    temp_db.commit()
    kald: list[tuple] = []

    from core.services import central_timeseries

    monkeypatch.setattr(
        central_timeseries,
        "record",
        lambda cluster, nerve, value=None, **kw: kald.append((cluster, nerve, value)),
    )
    ud = cb.gem_snapshot(1)
    assert ud["skrevet"]
    assert all(k[0] == "central_baseline" for k in kald)
    assert "tid_til_foerste_syntese" not in ud["skrevet"]
    assert "synteser_median" not in ud["skrevet"]  # ingen synteser i temp-DB'en


def test_cli_printer_json_og_afviser_uvalidt_dage(temp_db, capsys, monkeypatch):
    from scripts.central_baseline import main

    assert main(["2"]) == 0
    assert json.loads(capsys.readouterr().out)["dage"] == 2
    assert main(["abc"]) == 2
