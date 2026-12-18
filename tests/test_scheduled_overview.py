"""Udvendigt overblik: vinduer, ændring som betingelse, tavshed som standard.

Stabilisering efter PR #38-reviewet (F01/F02/F05/F06/F10/F13 + P2):
atomisk claim+enqueue+snapshot, én verificeret owner, fuldt snapshot
adskilt fra visning, delvise fejl registreres ikke, tekstlig dublet er
ikke bevis for samme snapshot, accepteret er ikke leveret.
"""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import textwrap
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from core.services import scheduled_overview as so
from core.services.scheduled_overview import (
    OverviewItem,
    Snapshot,
    build_overview_text,
    current_window,
    prioritize,
    snapshot_hash,
    tick,
)

CPH = ZoneInfo("Europe/Copenhagen")
OWNER = "owner-1"
OTHER = "other-1"


def at(hour, minute=0, day=16):
    return datetime(2026, 12, day, hour, minute, tzinfo=CPH)


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "overview.sqlite"

    def factory():
        return sqlite3.connect(path)

    return path, factory


def item(title, **kw):
    kw.setdefault("item_id", f"id-{title}")
    return OverviewItem(kind=kw.pop("kind", "side_task"), title=title, **kw)


def run_tick(factory, items, *, hour=7, day=16, owner=OWNER, **kw):
    snapshot = items if isinstance(items, Snapshot) else Snapshot(items=tuple(items))
    return tick(now_local=at(hour, day=day), loader=lambda _owner: snapshot,
                enabled=True, owner_id=owner, connect_factory=factory, **kw)


def rows(path, sql, params=()):
    conn = sqlite3.connect(path)
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def candidates(path):
    return rows(path, "SELECT candidate_id, user_id, status, text FROM proactive_candidates")


def count_or_zero(path, table):
    # En rollbacket første transaktion efterlader ikke engang tabellen.
    found = rows(path, "SELECT count(*) FROM sqlite_master WHERE type='table' AND name=?",
                 (table,))
    if found == [(0,)]:
        return 0
    return rows(path, f"SELECT count(*) FROM {table}")[0][0]


# ── vinduer og tidszone ──────────────────────────────────────────────────


def test_windows_copenhagen_wall_time():
    assert current_window(at(7)) == "morgen"
    assert current_window(at(13)) == "eftermiddag"
    assert current_window(at(20)) == "aften"
    assert current_window(at(10)) is None
    assert current_window(at(23)) is None
    assert current_window(at(6, 29)) is None
    assert current_window(at(21, 30)) is None


def test_windows_convert_aware_timestamps_to_copenhagen():
    # 06:30 UTC = 07:30 CET (december) → morgen, ikke maskinens tid.
    assert current_window(datetime(2026, 12, 16, 6, 30, tzinfo=timezone.utc)) == "morgen"
    # Sommer: 04:30 UTC = 06:30 CEST → morgen-start (DST-bevidst).
    assert current_window(datetime(2026, 7, 16, 4, 30, tzinfo=timezone.utc)) == "morgen"
    assert current_window(datetime(2026, 7, 16, 4, 29, tzinfo=timezone.utc)) is None


def test_tick_disabled_is_noop_without_loading():
    def loader(_owner):
        raise AssertionError("loader må ikke kaldes når flaget er slået fra")

    assert tick(now_local=at(7), loader=loader, enabled=False) == {"status": "disabled"}


def test_tick_outside_window():
    assert tick(now_local=at(10), loader=lambda _o: Snapshot(), enabled=True,
                owner_id=OWNER) == {"status": "outside_window"}


# ── visning, prioritering, optælling (F02) ───────────────────────────────


def test_empty_items_means_silence():
    assert build_overview_text("morgen", []) == ""


def test_overview_text_capped_with_honest_remainder():
    items = [item(f"opgave {i}") for i in range(8)]
    text = build_overview_text("morgen", items)
    assert text.startswith("Morgensoverblik:")
    assert "og 3 mere" in text


def test_time_critical_scheduled_not_hidden_by_side_tasks():
    now = at(7).astimezone(timezone.utc)
    side = [item(f"almindelig opgave {i}") for i in range(5)]
    overdue = item("forfalden planlagt handling", kind="scheduled",
                   due_at="2026-12-16T05:00:00Z")
    ordered = prioritize(side + [overdue], now=now)
    assert ordered[0].title == "forfalden planlagt handling"
    text = build_overview_text("morgen", side + [overdue], now=now)
    assert "forfalden planlagt handling" in text
    assert "og 1 mere" in text


def test_prioritization_policy_order_is_deterministic():
    now = at(7).astimezone(timezone.utc)
    items = [
        item("udsat", due_at="2026-12-20T00:00:00Z"),
        item("almindelig"),
        item("langt ude", kind="scheduled", due_at="2026-12-25T00:00:00Z"),
        item("blokeret", status="blocked"),
        item("inden for et døgn", kind="scheduled", due_at="2026-12-16T20:00:00Z"),
        item("forfalden", kind="scheduled", due_at="2026-12-16T05:00:00Z"),
    ]
    assert [i.title for i in prioritize(items, now=now)] == [
        "forfalden", "inden for et døgn", "blokeret",
        "langt ude", "almindelig", "udsat",
    ]


# ── hash: kanonisk, uafkortet, stabil identitet ──────────────────────────


def test_snapshot_hash_canonical_and_untruncated():
    a = [item("titel|med|pipes", detail="x"), item("anden")]
    b = list(reversed(a))  # rækkefølge er ikke materiel
    assert snapshot_hash(a) == snapshot_hash(b)
    # Pipe-tvetydighed: felter kan ikke flyttes over grænsen uden ny hash.
    c = [item("titel", detail="med|pipes|x"), item("anden")]
    assert snapshot_hash(a) != snapshot_hash(c)
    # Afkortning før hashing ville skjule ændringen efter tegn 160.
    long_a = [item("a" * 200 + "X")]
    long_b = [item("a" * 200 + "Y")]
    assert snapshot_hash(long_a) != snapshot_hash(long_b)
    # Samme titel, anden stabil identitet/status → materielt anderledes.
    assert snapshot_hash([item("samme", item_id="1")]) != snapshot_hash(
        [item("samme", item_id="2")])
    assert snapshot_hash([item("samme", status="pending")]) != snapshot_hash(
        [item("samme", status="blocked")])
    # Tidsstempler normaliseres: +01:00 og Z er samme tidspunkt.
    assert snapshot_hash([item("t", due_at="2026-12-16T07:00:00+01:00")]) == \
        snapshot_hash([item("t", due_at="2026-12-16T06:00:00Z")])


# ── atomisk claim+enqueue+snapshot (F01/F13) ─────────────────────────────


def test_tick_accepts_once_per_window_even_when_changed(db):
    path, factory = db
    first = run_tick(factory, [item("PR-merge gennemgang")], hour=7)
    assert first["status"] == "candidate_accepted"
    assert first["delivery_state"] == "pending"  # accepteret ≠ leveret
    second = run_tick(factory, [item("helt anden opgave nu")], hour=8)
    assert second["status"] == "already_accepted_in_window"
    assert second["delivery_state"] == "pending"
    third = run_tick(factory, [item("helt anden opgave nu")], hour=13)
    assert third["status"] == "candidate_accepted"
    assert len(candidates(path)) == 2
    assert {c[1] for c in candidates(path)} == {OWNER}


def test_unchanged_across_windows_is_silent_while_pending(db):
    path, factory = db
    items = [item("PR-merge gennemgang")]
    assert run_tick(factory, items, hour=7)["status"] == "candidate_accepted"
    again = run_tick(factory, items, hour=13)
    assert again["status"] == "unchanged_across_windows"
    assert again["delivery_state"] == "pending"
    assert len(candidates(path)) == 1


def test_expired_undelivered_candidate_does_not_suppress_next_window(db):
    path, factory = db
    items = [item("PR-merge gennemgang")]
    first = run_tick(factory, items, hour=7)
    conn = sqlite3.connect(path)
    conn.execute("UPDATE proactive_candidates SET status='expired' WHERE candidate_id=?",
                 (first["candidate_id"],))
    conn.commit()
    conn.close()
    # Samme indhold, men den forrige blev aldrig vist → nyt forsøg.
    second = run_tick(factory, items, hour=13)
    assert second["status"] == "candidate_accepted"
    assert second["candidate_id"] != first["candidate_id"]
    assert len(candidates(path)) == 2


@pytest.mark.parametrize("history", [
    {"surfaced_at": "2026-12-16T07:05:00+00:00"},
    {"mentioned_run_id": "run-1"},
    {"mentioned_at": "2026-12-16T07:05:00+00:00"},
])
def test_expired_delivered_candidate_suppresses_unchanged(db, history):
    # Codex-fund på PR #40: expire_stale() udløber OGSÅ surfaced/mentioned
    # (efter 14 dage), så `expired` alene beviser ikke "aldrig vist".
    # Leveringshistorikken afgør: var overblikket vist, må uændret indhold
    # ikke køes igen, når kandidaten ældes ud.
    path, factory = db
    items = [item("PR-merge gennemgang")]
    first = run_tick(factory, items, hour=7)
    assignments = ", ".join(f"{col}=?" for col in history)
    conn = sqlite3.connect(path)
    conn.execute(
        f"UPDATE proactive_candidates SET status='expired', {assignments} "
        "WHERE candidate_id=?",
        (*history.values(), first["candidate_id"]),
    )
    conn.commit()
    conn.close()
    again = run_tick(factory, items, hour=13)
    assert again["status"] == "unchanged_across_windows"
    assert again["delivery_state"] == "expired_delivered"
    assert len(candidates(path)) == 1


def test_expired_delivered_candidate_keeps_window_closed(db):
    # Samme skelnen i samme vindue: et leveret-og-udløbet overblik åbner
    # ikke vinduet for et nyt forsøg med ændret indhold.
    path, factory = db
    first = run_tick(factory, [item("PR-merge gennemgang")], hour=7)
    conn = sqlite3.connect(path)
    conn.execute(
        "UPDATE proactive_candidates SET status='expired', "
        "surfaced_at='2026-12-16T07:05:00+00:00' WHERE candidate_id=?",
        (first["candidate_id"],),
    )
    conn.commit()
    conn.close()
    again = run_tick(factory, [item("helt anden opgave nu")], hour=8)
    assert again["status"] == "already_accepted_in_window"
    assert again["delivery_state"] == "expired_delivered"
    assert len(candidates(path)) == 1


def test_surfaced_candidate_suppresses_unchanged(db):
    path, factory = db
    items = [item("PR-merge gennemgang")]
    first = run_tick(factory, items, hour=7)
    conn = sqlite3.connect(path)
    conn.execute("UPDATE proactive_candidates SET status='surfaced' WHERE candidate_id=?",
                 (first["candidate_id"],))
    conn.commit()
    conn.close()
    again = run_tick(factory, items, hour=13)
    assert again["status"] == "unchanged_across_windows"
    assert again["delivery_state"] == "surfaced"


def test_enqueue_failure_rolls_back_claim_and_snapshot(db):
    path, factory = db

    def boom(conn, **kwargs):
        from core.services.proactive_candidates import add_candidate

        add_candidate(conn=conn, **kwargs)  # rækken skrives i transaktionen …
        raise RuntimeError("processtop simuleret efter insert, før commit")

    result = run_tick(factory, [item("vigtig opgave her")], add_candidate_fn=boom)
    assert result["status"] == "error"
    # … men intet er committet: ingen kandidat, ingen claim, intet snapshot.
    assert count_or_zero(path, "proactive_candidates") == 0
    assert count_or_zero(path, "runtime_state_kv") == 0
    # Vinduet er ikke tabt: næste tick accepterer præcis én kandidat.
    retry = run_tick(factory, [item("vigtig opgave her")])
    assert retry["status"] == "candidate_accepted"
    assert len(candidates(path)) == 1


def test_suppressed_snapshot_recorded_but_changed_content_retries(db):
    path, factory = db

    def reject(conn, **kwargs):
        return {"status": "skipped", "reason": "leak"}

    first = run_tick(factory, [item("afvist indhold her")], add_candidate_fn=reject)
    assert first["status"] == "suppressed"
    again = run_tick(factory, [item("afvist indhold her")], add_candidate_fn=reject)
    assert again["status"] == "suppressed_unchanged"
    changed = run_tick(factory, [item("ændret indhold her")])
    assert changed["status"] == "candidate_accepted"
    assert len(candidates(path)) == 1


def test_concurrent_ticks_accept_exactly_one(db):
    import threading

    path, factory = db
    results = []

    def worker():
        results.append(run_tick(factory, [item("samtidig opgave her")]))

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    statuses = sorted(r["status"] for r in results)
    assert statuses == ["already_accepted_in_window"] * 3 + ["candidate_accepted"]
    assert len(candidates(path)) == 1


# ── delvise fejl og tom tilstand (F10) ───────────────────────────────────


def test_partial_snapshot_registers_nothing(db):
    path, factory = db
    partial = Snapshot(items=(item("delvis viden her"),), complete=False,
                       errors=("scheduled_unreadable",))
    result = run_tick(factory, partial)
    assert result["status"] == "partial_snapshot"
    assert result["errors"] == ["scheduled_unreadable"]
    # Ingen claim, intet snapshot, ingen kandidat — næste tick prøver igen.
    assert run_tick(factory, [item("delvis viden her")])["status"] == "candidate_accepted"
    assert len(candidates(path)) == 1


def test_empty_state_is_registered_and_does_not_block_window(db):
    path, factory = db
    assert run_tick(factory, [], hour=7)["status"] == "nothing_open"
    state = rows(path, "SELECT value_json FROM runtime_state_kv WHERE key LIKE '%last_snapshot'")
    assert json.loads(state[0][0])["state"] == "observed_empty"
    # Noget åbner senere i samme vindue → overblikket må stadig komme.
    assert run_tick(factory, [item("nyåbnet opgave her")], hour=8)["status"] == "candidate_accepted"
    # Og tom igen næste vindue registreres som observeret tom, ikke fejl.
    assert run_tick(factory, [], hour=13)["status"] == "nothing_open"


# ── tekstlig lighed er ikke samme snapshot (F06) ─────────────────────────


def test_similar_text_changed_snapshot_not_suppressed_by_queue_dedupe(db):
    path, factory = db
    first = run_tick(factory, [item("gennemgå PR-merge og verificér deployment grundigt")], hour=7)
    assert first["status"] == "candidate_accepted"
    # Næsten samme tekst (høj Jaccard), men materielt ændret snapshot:
    # en ekstra forfalden planlagt handling.
    changed = [
        item("gennemgå PR-merge og verificér deployment grundigt"),
        item("forfalden planlagt handling", kind="scheduled",
             due_at="2026-12-16T05:00:00Z"),
    ]
    second = run_tick(factory, changed, hour=13)
    assert second["status"] == "candidate_accepted"
    assert len(candidates(path)) == 2


def test_exact_identity_duplicate_only_on_same_candidate_id(db):
    from core.services.proactive_candidates import add_candidate

    path, factory = db
    conn = factory()
    a = add_candidate(conn=conn, source="scheduled_overview", text="Morgensoverblik: åben opgave: x",
                      kind="overview", user_id=OWNER, candidate_id="so-test-1",
                      exact_identity=True)
    b = add_candidate(conn=conn, source="scheduled_overview", text="Morgensoverblik: åben opgave: x",
                      kind="overview", user_id=OWNER, candidate_id="so-test-1",
                      exact_identity=True)
    c = add_candidate(conn=conn, source="scheduled_overview", text="Morgensoverblik: åben opgave: x",
                      kind="overview", user_id=OWNER, candidate_id="so-test-2",
                      exact_identity=True)
    conn.commit()
    conn.close()
    assert a["status"] == "added" and b["status"] == "duplicate" and c["status"] == "added"


# ── owner: én verificeret, isolation end-to-end (F05) ────────────────────


def test_owner_isolation_end_to_end(db, monkeypatch):
    path, factory = db
    # Kildedata: ownerens + en andens åbne side-opgaver og planlagte.
    side_tasks = [
        {"side_task_id": "s1", "title": "ownerens opgave", "status": "pending",
         "owner_user_id": OWNER, "created_at": "2026-12-15T10:00:00Z"},
        {"side_task_id": "s2", "title": "andens hemmelige opgave", "status": "blocked",
         "owner_user_id": OTHER, "created_at": "2026-12-15T10:00:00Z"},
        {"side_task_id": "s3", "title": "ownerens blokerede", "status": "blocked",
         "owner_user_id": OWNER, "created_at": "2026-12-15T11:00:00Z"},
        {"side_task_id": "s4", "title": "ownerens færdige", "status": "completed",
         "owner_user_id": OWNER, "created_at": "2026-12-15T12:00:00Z"},
    ]
    monkeypatch.setattr("core.services.side_tasks.list_open",
                        lambda: [t for t in side_tasks if t["status"] != "completed"])
    conn = factory()
    conn.execute(
        "CREATE TABLE scheduled_tasks (id INTEGER PRIMARY KEY, task_id TEXT, focus TEXT,"
        " status TEXT, run_at TEXT, created_at TEXT, scheduled_for_user_id TEXT)")
    conn.executemany(
        "INSERT INTO scheduled_tasks (task_id, focus, status, run_at, created_at,"
        " scheduled_for_user_id) VALUES (?, ?, 'pending', ?, ?, ?)",
        [("t1", "ownerens planlagte", "2026-12-16T05:00:00Z", "2026-12-15T10:00:00Z", OWNER),
         ("t2", "andens planlagte", "2026-12-16T05:00:00Z", "2026-12-15T10:00:00Z", OTHER),
         ("t3", "legacy uden ejer", "2026-12-16T05:00:00Z", "2026-12-15T10:00:00Z", None)],
    )
    conn.commit()
    conn.close()

    result = tick(now_local=at(7), enabled=True, owner_id=OWNER, connect_factory=factory)
    assert result["status"] == "candidate_accepted"
    assert result["items"] == 3  # s1 + s3 (OPEN_STATUSES) + t1; ikke andens/legacy/færdig
    [(cid, uid, status, text)] = candidates(path)
    assert uid == OWNER and status == "pending"
    assert "andens" not in text and "legacy" not in text
    # Bridge-siden: kun owneren ser kandidaten; en anden bruger ser intet.
    from core.services import proactive_candidates as pc

    monkeypatch.setattr(pc, "connect", factory)
    assert [c["source_id"] for c in pc.bridge_candidates(OWNER)] == [cid]
    assert pc.bridge_candidates(OTHER) == []
    assert pc.bridge_candidates("") == []


def test_owner_conflict_fails_closed(monkeypatch):
    monkeypatch.setattr("core.services.discord_config.load_discord_config",
                        lambda: {"owner_discord_id": "owner-a"})
    from types import SimpleNamespace

    monkeypatch.setattr("core.identity.users.load_users",
                        lambda: [SimpleNamespace(role="owner", discord_id="owner-b")])
    assert so._resolve_owner() == ("", "owner_conflict")
    result = tick(now_local=at(7), loader=lambda _o: Snapshot(items=(item("x opgave"),)),
                  enabled=True)
    assert result == {"status": "owner_conflict"}


def test_no_owner_fails_closed(db):
    _path, factory = db
    result = tick(now_local=at(7), loader=lambda _o: Snapshot(items=(item("x opgave"),)),
                  enabled=True, owner_id="", connect_factory=factory)
    assert result == {"status": "no_owner"}


def test_overview_source_is_owner_bound():
    # Forsvar i dybden: uden eksplicit user_id lander kilden stadig hos owner.
    from core.services.proactive_candidates import _OWNER_KILDER

    assert "scheduled_overview" in _OWNER_KILDER


# ── markør-oprydning og overflade ────────────────────────────────────────


def test_old_window_markers_are_pruned(db):
    path, factory = db
    assert run_tick(factory, [item("gammel opgave her")], day=1)["status"] == "candidate_accepted"
    assert run_tick(factory, [item("ny opgave her nu")], day=16)["status"] == "candidate_accepted"
    keys = [k for (k,) in rows(path, "SELECT key FROM runtime_state_kv")]
    assert not any("|2026-12-01|" in k for k in keys)
    assert any("|2026-12-16|" in k for k in keys)
    assert any(k.endswith("last_snapshot") for k in keys)


def test_surface_is_read_only_projection(db, monkeypatch):
    path, factory = db
    run_tick(factory, [item("overflade opgave her")])
    monkeypatch.setattr(so, "_resolve_owner", lambda: (OWNER, ""))
    monkeypatch.setattr(so, "_default_connect", factory)
    monkeypatch.setattr(so, "_flag_enabled", lambda: False)
    surface = so.build_scheduled_overview_surface()
    assert surface["enabled"] is False
    assert surface["state"] == "accepted"
    assert surface["delivery_state"] == "pending"
    assert surface["item_count"] == 1


# ── processtop med rigtige subprocesses og holdbar SQLite (F01) ──────────

_CHILD = textwrap.dedent(
    """
    import os, sqlite3, sys
    sys.path.insert(0, {repo!r})
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from core.services.scheduled_overview import OverviewItem, Snapshot, tick

    path, mode = sys.argv[1], sys.argv[2]
    factory = lambda: sqlite3.connect(path)
    items = Snapshot(items=(OverviewItem(kind="side_task", title="crash-test opgave",
                                         item_id="crash-1"),))
    kwargs = dict(now_local=datetime(2026, 12, 16, 7, 0, tzinfo=ZoneInfo("Europe/Copenhagen")),
                  loader=lambda _o: items, enabled=True, owner_id="owner-1",
                  connect_factory=factory)
    if mode == "crash-before-commit":
        def killer(conn, **kw):
            from core.services.proactive_candidates import add_candidate
            add_candidate(conn=conn, **kw)   # insert i transaktionen …
            os._exit(3)                      # … processtop før commit
        tick(add_candidate_fn=killer, **kwargs)
    else:
        result = tick(**kwargs)
        print(result["status"], flush=True)
        os._exit(0)  # stop umiddelbart efter commit
    """
)


def _run_child(path, mode):
    repo = str(Path(__file__).resolve().parents[1])
    return subprocess.run(
        [sys.executable, "-c", _CHILD.format(repo=repo), str(path), mode],
        capture_output=True, text=True, timeout=60,
        env={**os.environ, "PYTHONPATH": repo},
    )


def test_process_crash_before_commit_loses_nothing(db):
    path, factory = db
    child = _run_child(path, "crash-before-commit")
    assert child.returncode == 3, child.stderr
    # Holdbar tilstand efter processtop: ingen kandidat, ingen claim.
    assert count_or_zero(path, "proactive_candidates") == 0
    assert count_or_zero(path, "runtime_state_kv") == 0
    # Recovery: samme vindue accepterer præcis én kandidat.
    retry = run_tick(factory, [item("crash-test opgave", item_id="crash-1")])
    assert retry["status"] == "candidate_accepted"
    assert len(candidates(path)) == 1


def test_process_crash_after_commit_no_duplicate(db):
    path, factory = db
    child = _run_child(path, "crash-after-commit")
    assert child.returncode == 0, child.stderr
    assert "candidate_accepted" in child.stdout
    again = run_tick(factory, [item("crash-test opgave", item_id="crash-1")])
    assert again["status"] == "already_accepted_in_window"
    assert len(candidates(path)) == 1
