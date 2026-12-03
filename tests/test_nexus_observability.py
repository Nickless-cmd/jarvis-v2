"""Tests for Nexus observability (`core/services/nexus_observability.py` and `nexus_observability` MCP tool).

Proves:
1. All 7 stages (produced / queued / delivered / accepted / woken / processed / answered) are explicitly distinguishable.
2. HTTP 200 NEVER sets ``woken`` (or ``processed`` / ``answered``) to True.
3. Missing or unreadable sources produce an honest ``"unknown"`` instead of guessing False or 0.
4. Strictly read-only: no files, locks, tables or mutations are created.
5. Zero secrets, tokens, callback paths or local body paths appear in output.
6. ``nexus_observability`` is strictly owner-only across every role and principal (contract + CapabilityGate).
7. Covers all 6 observability domains from the 3/12-2026 addendum.
"""
from __future__ import annotations

import asyncio
import json
import sqlite3
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from apps.api.jarvis_api import mcp_server, nexus_surface
from core.runtime import db_core, state_store
from core.services import (
    inbox_state,
    mcp_capabilities as caps,
    nexus_collaboration as nx,
    nexus_inbox,
    nexus_observability as nx_obs,
)
from core.services.nexus_events import control, emit, outbox, subscriptions

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nexus_events_support import PUBLIC, SECRET, T0, URL, Receiver, isolated_state, mandate, payload, subscribe  # noqa: E402,F401


def _init_test_db(db_path: Path) -> None:
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "CREATE TABLE events ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "kind TEXT NOT NULL, "
            "payload_json TEXT NOT NULL, "
            "created_at TEXT NOT NULL, "
            "actor_json TEXT)"
        )
        conn.execute(
            "CREATE TABLE inbox_items ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "bruger_id TEXT NOT NULL, "
            "kildetype TEXT NOT NULL, "
            "kilde_id TEXT NOT NULL, "
            "verificeret_ejer TEXT NOT NULL DEFAULT 'ukendt', "
            "kraever_handling INTEGER NOT NULL DEFAULT 0, "
            "status TEXT NOT NULL DEFAULT 'aaben', "
            "created_at TEXT NOT NULL, "
            "afgjort_at TEXT NOT NULL DEFAULT '')"
        )
        conn.commit()
    finally:
        conn.close()


def _insert_event(
    db_path: Path,
    kind: str,
    event_payload: dict,
    *,
    created_at: str = "2026-12-03T10:00:00Z",
    actor: dict | None = None,
) -> None:
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "INSERT INTO events (kind, payload_json, created_at, actor_json) VALUES (?, ?, ?, ?)",
            (kind, json.dumps(event_payload), created_at, json.dumps(actor) if actor is not None else None),
        )
        conn.commit()
    finally:
        conn.close()


def _insert_inbox_item(
    db_path: Path,
    kilde_id: str,
    *,
    status: str = "aaben",
    afgjort_at: str = "",
) -> None:
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "INSERT INTO inbox_items (bruger_id, kildetype, kilde_id, verificeret_ejer, kraever_handling, status, created_at, afgjort_at) "
            "VALUES ('bjorn', 'nexus', ?, 'ukendt', 0, ?, '2026-12-03T10:01:00Z', ?)",
            (kilde_id, status, afgjort_at),
        )
        conn.commit()
    finally:
        conn.close()


@pytest.fixture
def env(tmp_path, monkeypatch):
    """Isolated state dir + isolated SQLite DB + isolated nexus inbox dir."""
    db_path = tmp_path / "jarvis_obs.db"
    _init_test_db(db_path)
    monkeypatch.setattr(db_core, "DB_PATH", db_path)
    monkeypatch.setattr(nexus_inbox, "_root", lambda: tmp_path / "nexus_inbox")
    monkeypatch.setattr(inbox_state, "_ejer_id", lambda: "bjorn")

    def _register(**kw):
        _insert_inbox_item(db_path, kw["kilde_id"], status="aaben")
        return {"status": "ok"}

    monkeypatch.setattr(inbox_state, "registrer_kilde", _register)
    # Seed empty authoritative stores so "present & empty" is distinguishable from "missing"
    state_store.save_json_private(outbox.STORE, {})
    state_store.save_json_private(nexus_inbox.STORE, {})
    return SimpleNamespace(tmp=tmp_path, db=db_path)


def _stages(cid: str, *, now: float | None = None) -> dict[str, dict]:
    return nx_obs.trace_correlation(cid, now=now)["stages"]


# --------------------------------------------------------------------------- 1. All 7 stages distinguishable


def test_unknown_correlation_with_available_sources_reaches_nothing_and_woken_is_unknown(env):
    st = _stages("cid-never-existed", now=T0)
    assert list(st.keys()) == list(nx_obs.STAGE_ORDER)
    assert {k: st[k]["reached"] for k in nx_obs.STAGE_ORDER} == {
        "produced": False,
        "queued": False,
        "delivered": False,
        "accepted": False,
        "woken": "unknown",
        "processed": "unknown",
        "answered": False,
    }


def test_stage_produced_only_when_suppressed_or_no_subscription(env):
    _insert_event(
        env.db,
        "nexus.event_emitted",
        {"event_id": "evt_nosub", "event_name": "nexus.message.created", "principal_id": "external:chatgpt",
         "correlation_id": "cid-produced-only", "subscriptions_matched": 0, "queued": 0},
    )
    st = _stages("cid-produced-only", now=T0)
    assert st["produced"]["reached"] is True and st["produced"]["no_subscription"] is True
    assert st["queued"]["reached"] is False
    assert st["delivered"]["reached"] is False
    assert st["accepted"]["reached"] is False
    assert st["woken"]["reached"] == "unknown"
    assert st["processed"]["reached"] == "unknown"
    assert st["answered"]["reached"] is False


def test_stage_queued_only_before_delivery_and_on_network_error_without_http_response(env):
    subscribe(Receiver(), arguments={})
    emit.emit("nexus.message.created", "external:chatgpt", payload(correlation_id="cid-queued"), dedupe_key="cid-queued", now=T0)

    before = _stages("cid-queued", now=T0 + 1)
    assert (before["produced"]["reached"], before["queued"]["reached"], before["delivered"]["reached"], before["accepted"]["reached"]) == (
        True, True, False, False
    )
    assert before["woken"]["reached"] == "unknown" and before["processed"]["reached"] == "unknown" and before["answered"]["reached"] is False

    # Network timeout produces no HTTP status -> still queued, NOT delivered or accepted
    net_fail = Receiver(raises=TimeoutError("connect timed out"))
    outbox.dispatch_due(post=net_fail, resolver=PUBLIC, now=T0 + 2)
    after_net = _stages("cid-queued", now=T0 + 3)
    assert after_net["queued"]["reached"] is True
    assert after_net["delivered"]["reached"] is False
    assert after_net["accepted"]["reached"] is False
    assert "network:TimeoutError" in after_net["delivered"]["last_errors"]


def test_stage_delivered_without_accepted_when_callback_returns_non_2xx(env):
    rx = Receiver(status=503)
    subscribe(rx, arguments={})
    emit.emit("nexus.message.created", "external:chatgpt", payload(correlation_id="cid-503"), dedupe_key="cid-503", now=T0)
    assert outbox.dispatch_due(post=rx, resolver=PUBLIC, now=T0 + 1)["retry"] == 1

    st = _stages("cid-503", now=T0 + 2)
    assert st["produced"]["reached"] is True
    assert st["queued"]["reached"] is True
    assert st["delivered"]["reached"] is True and st["delivered"]["http_statuses"] == [503]
    assert st["accepted"]["reached"] is False
    assert st["woken"]["reached"] == "unknown"
    assert st["processed"]["reached"] == "unknown"
    assert st["answered"]["reached"] is False


def test_http_200_reaches_accepted_and_NEVER_sets_woken_processed_or_answered_to_true(env):
    rx = Receiver(status=200)
    subscribe(rx, arguments={})
    emit.emit("nexus.message.created", "external:chatgpt", payload(correlation_id="cid-200"), dedupe_key="cid-200", now=T0)
    assert outbox.dispatch_due(post=rx, resolver=PUBLIC, now=T0 + 2)["delivered"] == 1

    tr = nx_obs.trace_correlation("cid-200", now=T0 + 5)
    st = tr["stages"]
    assert st["produced"]["reached"] is True and st["produced"]["basis"] == "measured"
    assert st["queued"]["reached"] is True and st["queued"]["basis"] == "measured"
    assert st["delivered"]["reached"] is True and st["delivered"]["basis"] == "measured"
    assert st["accepted"]["reached"] is True and st["accepted"]["http_status"] == 200 and st["accepted"]["basis"] == "measured"
    # THE CORE INVARIANT: HTTP 200 is NEVER proof of wake
    assert st["woken"]["reached"] == "unknown" and st["woken"]["reached"] is not True
    assert st["woken"]["basis"] == "unproven" and st["woken"]["inferred_from_http_200"] is False
    assert st["processed"]["reached"] == "unknown" and st["processed"]["reached"] is not True
    assert st["answered"]["reached"] is False
    assert tr["latency_s"]["produced_to_accepted"] == 2.0
    assert tr["latency_s"]["accepted_to_answered"] is None
    assert tr["latency_s"]["wake_latency_direct"] is None


def test_stage_woken_vs_processed_vs_answered_are_explicitly_separated(env, monkeypatch):
    rx = Receiver(status=200)
    subscribe(rx, arguments={})

    # Case A: Peer initiated a correlated reply, but local inbox registration failed -> woken=True(inferred), processed=False, answered=False
    emit.emit("nexus.message.created", "external:chatgpt", payload(correlation_id="cid-unfinished"), dedupe_key="cid-unfinished", now=T0)
    outbox.dispatch_due(post=rx, resolver=PUBLIC, now=T0 + 1)
    monkeypatch.setattr(inbox_state, "registrer_kilde", lambda **kw: {"status": "error", "error": "db locked"})
    fail_post = nexus_inbox.post_to_jarvis(
        mandate(), message_type="answer", summary="Reply attempt", idempotency_key="k-unfin", correlation_id="cid-unfinished", now=T0 + 5
    )
    assert fail_post["status"] == "error" and fail_post["code"] == "delivery_failed"
    st_unfin = _stages("cid-unfinished", now=T0 + 6)
    assert st_unfin["accepted"]["reached"] is True
    assert st_unfin["woken"]["reached"] is True and st_unfin["woken"]["basis"] == "inferred"
    assert st_unfin["processed"]["reached"] is False and st_unfin["processed"]["nexus_inbox_registered"] is False
    assert st_unfin["answered"]["reached"] is False

    # Restore working inbox registration
    def _ok_reg(**kw):
        _insert_inbox_item(env.db, kw["kilde_id"], status="aaben")
        return {"status": "ok"}

    monkeypatch.setattr(inbox_state, "registrer_kilde", _ok_reg)

    # Case B: Peer sent a correlated followup (not an answer) -> woken=True(inferred), processed=True(inferred), answered=False
    emit.emit("nexus.message.created", "external:chatgpt", payload(correlation_id="cid-followup"), dedupe_key="cid-followup", now=T0)
    outbox.dispatch_due(post=rx, resolver=PUBLIC, now=T0 + 1)
    fu = nexus_inbox.post_to_jarvis(
        mandate(), message_type="followup", summary="Need clarification", idempotency_key="k-fu", correlation_id="cid-followup", now=T0 + 10
    )
    assert fu["status"] == "ok"
    st_fu = _stages("cid-followup", now=T0 + 11)
    assert st_fu["woken"]["reached"] is True and st_fu["woken"]["basis"] == "inferred"
    assert st_fu["processed"]["reached"] is True and st_fu["processed"]["basis"] == "inferred"
    assert st_fu["processed"]["jarvis_inbox_status"] == "aaben"
    assert st_fu["answered"]["reached"] is False and st_fu["answered"]["non_answer_message_ids"] == [fu["message_id"]]

    # Case C: Peer sent a completed correlated answer -> all 7 stages reached, with measured latency
    emit.emit("nexus.message.created", "external:chatgpt", payload(correlation_id="cid-done"), dedupe_key="cid-done", now=T0)
    outbox.dispatch_due(post=rx, resolver=PUBLIC, now=T0 + 2)
    ans = nexus_inbox.post_to_jarvis(
        mandate(), message_type="answer", summary="Correlated receipt", idempotency_key="k-ans", correlation_id="cid-done", now=T0 + 14
    )
    assert ans["status"] == "ok"
    # Mark Jarvis inbox row as done to verify inbox_items integration
    conn = sqlite3.connect(env.db)
    conn.execute("UPDATE inbox_items SET status='done', afgjort_at='2026-12-03T10:05:00Z' WHERE kilde_id=?", (ans["message_id"],))
    conn.commit()
    conn.close()

    tr_done = nx_obs.trace_correlation("cid-done", now=T0 + 15)
    st_done = tr_done["stages"]
    assert all(st_done[k]["reached"] is True for k in nx_obs.STAGE_ORDER)
    assert st_done["woken"]["basis"] == "inferred" and st_done["woken"]["inferred_from"] == "correlated_reply"
    assert st_done["processed"]["jarvis_inbox_status"] == "done"
    assert st_done["answered"]["basis"] == "measured" and st_done["answered"]["message_ids"] == [ans["message_id"]]
    assert tr_done["latency_s"]["produced_to_accepted"] == 2.0
    assert tr_done["latency_s"]["accepted_to_answered"] == 12.0
    assert tr_done["latency_s"]["produced_to_answered"] == 14.0
    assert tr_done["latency_s"]["wake_latency_direct"] is None


# --------------------------------------------------------------------------- 2. Missing / unreadable sources -> honest unknown


def test_missing_sources_produce_unknown_instead_of_guesses_and_never_create_files(tmp_path, monkeypatch):
    missing_db = tmp_path / "does_not_exist.db"
    monkeypatch.setattr(db_core, "DB_PATH", missing_db)
    # Empty tmp_path: no outbox, no subscriptions, no lifecycle, no nexus_inbox, no proposals, no DB
    snap = nx_obs.snapshot(correlation_id="cid-any", now=T0)

    assert not missing_db.exists(), "observability must never create a missing DB file"
    assert list(tmp_path.iterdir()) == [], "observability must never create files or locks in state_dir"

    assert snap["sources"]["outbox"]["status"] == "missing"
    assert snap["sources"]["subscriptions"]["status"] == "missing"
    assert snap["sources"]["lifecycle"]["status"] == "missing"
    assert snap["sources"]["nexus_inbox"]["status"] == "missing"
    assert snap["sources"]["eventbus"]["status"] == "missing"
    assert snap["sources"]["inbox_items"]["status"] == "missing"

    stages = snap["trace"]["stages"]
    for stage_name in nx_obs.STAGE_ORDER:
        assert stages[stage_name]["reached"] == "unknown", f"{stage_name} should be unknown when sources are missing"

    assert snap["subscriptions"]["counts"] == "unknown"
    assert snap["subscriptions"]["journal_counts"] == "unknown"
    assert snap["events"]["delivery"] == "unknown"
    assert snap["events"]["suppression"]["count"] == "unknown"
    assert snap["events"]["dead_letters"]["count"] == "unknown"
    assert snap["mandate_denials"]["count"] == "unknown"
    assert snap["delivery_errors"]["outbox_error_attempts"] == "unknown"
    assert snap["participants"]["external:chatgpt"]["connection_status"]["webhook_channel"] == "unknown"


def test_missing_inbox_after_http_200_makes_answered_unknown_not_false(tmp_path, monkeypatch):
    missing_db = tmp_path / "no.db"
    monkeypatch.setattr(db_core, "DB_PATH", missing_db)
    rx = Receiver(status=200)
    subscribe(rx, arguments={})
    emit.emit("nexus.message.created", "external:chatgpt", payload(correlation_id="cid-no-inbox"), dedupe_key="cid-no-inbox", now=T0)
    outbox.dispatch_due(post=rx, resolver=PUBLIC, now=T0 + 1)
    # nexus_messages.json was never created -> source is missing
    assert not state_store._path(nexus_inbox.STORE).exists()

    tr = nx_obs.trace_correlation("cid-no-inbox", now=T0 + 2)
    assert tr["stages"]["accepted"]["reached"] is True
    assert tr["stages"]["woken"]["reached"] == "unknown"
    assert tr["stages"]["processed"]["reached"] == "unknown"
    assert tr["stages"]["answered"]["reached"] == "unknown"


def test_corrupt_revocations_and_control_files_fail_honestly_to_unknown(env):
    nx._revocation_sti().write_text("{corrupt json", encoding="utf-8")
    state_store._path(control.STORE).write_text("{corrupt json", encoding="utf-8")
    state_store._path(subscriptions.STORE).write_text("[]", encoding="utf-8")

    snap = nx_obs.snapshot(now=T0)
    assert snap["sources"]["revocations"]["status"] == "unreadable"
    assert snap["sources"]["control"]["status"] == "unreadable"
    assert snap["sources"]["subscriptions"]["status"] == "unreadable"
    assert snap["participants"]["external:chatgpt"]["mandate_state"] == "unknown"
    assert snap["participants"]["external:chatgpt"]["fail_closed_refused"] is True
    assert snap["events"]["delivery_control"]["paused"] == "unknown"
    assert snap["subscriptions"]["counts"] == "unknown"


# --------------------------------------------------------------------------- 3. Full 6-domain coverage + no secrets + read-only


def test_full_snapshot_covers_all_domains_redacts_secrets_and_performs_zero_writes(env):
    # Active subscription + refresh + expired subscription + lifecycle history
    rx = Receiver(status=200)
    sid_active = subscribe(rx, arguments={"thread_id": "thr_1"}, ttlMs=3_600_000)["id"]
    subscribe(rx, arguments={"thread_id": "thr_1"}, ttlMs=3_600_000)  # refresh keeps id
    sid_exp = subscribe(rx, arguments={"thread_id": "thr_exp"}, ttlMs=60_000)["id"]
    # Manually push second subscription's refresh_before into the past to simulate expiry
    raw_subs = state_store.load_json_private(subscriptions.STORE, {})
    raw_subs[sid_exp]["refresh_before"] = "2020-01-01T00:00:00Z"
    state_store.save_json_private(subscriptions.STORE, raw_subs)
    subscriptions.record_expiries(now=datetime.now(UTC))

    # Event 1: retried 503 then accepted 200, then answered
    rx.status = 503
    emit.emit("nexus.message.created", "external:chatgpt", payload(correlation_id="cid-full-1", thread_id="thr_1"), dedupe_key="cid-full-1", now=T0)
    outbox.dispatch_due(post=rx, resolver=PUBLIC, now=T0 + 1)
    rx.status = 200
    outbox.dispatch_due(post=rx, resolver=PUBLIC, now=T0 + outbox.BACKOFF_SECONDS[0] + 2)
    nexus_inbox.post_to_jarvis(
        mandate(), message_type="answer", summary="Full reply", body="secret body text", idempotency_key="k-full-1", correlation_id="cid-full-1", now=T0 + 25
    )

    # Event 2: accepted 200 without reply (woken stays unknown)
    emit.emit("nexus.message.created", "external:chatgpt", payload(correlation_id="cid-full-2", thread_id="thr_1"), dedupe_key="cid-full-2", now=T0 + 30)
    outbox.dispatch_due(post=rx, resolver=PUBLIC, now=T0 + 31)

    # Event 3: dead letter (413 payload_too_large)
    rx_dead = Receiver(status=413)
    emit.emit("nexus.message.created", "external:chatgpt", payload(correlation_id="cid-dead", thread_id="thr_1"), dedupe_key="cid-dead", now=T0 + 32)
    outbox.dispatch_due(post=rx_dead, resolver=PUBLIC, now=T0 + 33)

    # Proposal by participant
    nx.submit_proposal(mandate(), title="Read check", prompt="Inspect status", rationale="test")

    # Audit events: suppression + mandate denials (including an embedded secret/URL that must be redacted)
    _insert_event(
        env.db,
        "nexus.event_suppressed",
        {"event_name": "nexus.priority.ping", "principal_id": "external:chatgpt", "reason": "rate_limit", "correlation_id": "cid-sup"},
    )
    _insert_event(
        env.db,
        "tool.mcp_denied",
        {"target": "nexus_observability", "kind": "tool", "stage": "capability",
         "grund": f"denied with Bearer tok_secret_123 and {URL} and {SECRET}"},
        actor={"principal_id": "external:chatgpt", "role": "external_peer"},
    )
    _insert_event(
        env.db,
        "nexus.events_call",
        {"method": "events/subscribe", "decision": "refused", "code": -32003, "reason": "capability_missing"},
        actor={"principal_id": "external:chatgpt", "role": "external_peer"},
    )
    _insert_event(env.db, "nexus.surface_denied", {"role": "owner"}, actor={"principal_id": "bjorn", "role": "owner"})
    control.set_paused(True, reason="maintenance", now=T0 + 40)

    # Snapshot filesystem state BEFORE observability call to prove zero writes / zero mutations
    before_files = {
        str(p.relative_to(env.tmp)): (p.stat().st_mtime_ns, p.read_bytes())
        for p in sorted(env.tmp.rglob("*"))
        if p.is_file()
    }

    raw_json = mcp_server.nexus_observability(correlation_id="cid-full-1", limit=20)
    snap = json.loads(raw_json)

    after_files = {
        str(p.relative_to(env.tmp)): (p.stat().st_mtime_ns, p.read_bytes())
        for p in sorted(env.tmp.rglob("*"))
        if p.is_file()
    }
    assert after_files == before_files, "nexus_observability must be strictly read-only"

    # Security: zero secrets, tokens, callback paths or local body paths
    assert SECRET not in raw_json
    assert "/mcp-events/cb_1" not in raw_json
    assert URL not in raw_json
    assert "tok_secret_123" not in raw_json
    assert "secret body text" not in raw_json
    assert str(env.tmp / "nexus_inbox") not in raw_json

    # Domain 1: participants & connection status
    p = snap["participants"]["external:chatgpt"]
    assert p["mandate_state"] == "active"
    assert p["connection_status"]["webhook_channel"] == "subscribed_active"
    assert p["connection_status"]["callback_hosts"] == ["hooks.example.com"]
    assert p["connection_status"]["transport_liveness"] == "unknown"
    assert p["connection_status"]["last_seen_at"] is not None

    # Domain 2: active, expired, revoked subscriptions + lifecycle journal
    assert snap["subscriptions"]["counts"] == {"active": 1, "expired": 1, "revoked": 0, "unknown": 0}
    assert snap["subscriptions"]["journal_counts"]["created"] == 2
    assert snap["subscriptions"]["journal_counts"]["refreshed"] == 1
    assert snap["subscriptions"]["journal_counts"]["expired"] == 1
    assert {item["id"] for item in snap["subscriptions"]["items"]} == {sid_active, sid_exp}

    # Domain 3: event production, delivery, retry, suppression, dead letters & pause
    assert snap["events"]["delivery_control"]["paused"] is True
    assert snap["events"]["production"]["outbox_unique_events"] == 3
    assert snap["events"]["delivery"]["by_state"] == {"pending": 0, "delivered": 2, "dead": 1}
    assert snap["events"]["retries"]["rows_retried"] >= 1
    assert snap["events"]["suppression"]["count"] == 1
    assert snap["events"]["dead_letters"]["count"] == 1
    assert snap["events"]["dead_letters"]["by_error"] == {"payload_too_large": 1}

    # Domain 4: wake latency & correlated answers
    corr = snap["correlations"]
    assert corr["accepted_count"] == 2
    assert corr["answered_count"] == 1
    assert corr["accepted_without_reply_woken_unknown"] == 1
    assert corr["latency_s"]["wake_latency_direct"] is None
    assert corr["latency_s"]["accepted_to_answered"]["count"] == 1
    assert snap["trace"]["correlation_id"] == "cid-full-1"
    assert snap["trace"]["stages"]["answered"]["reached"] is True

    # Domain 5: mandate denials & delivery errors
    assert snap["mandate_denials"]["count"] == 3
    assert snap["mandate_denials"]["by_kind"]["tool.mcp_denied"] == 1
    assert snap["mandate_denials"]["by_kind"]["nexus.events_call"] == 1
    assert snap["mandate_denials"]["by_kind"]["nexus.surface_denied"] == 1
    assert snap["delivery_errors"]["outbox_error_attempts"] >= 2
    assert snap["delivery_errors"]["by_http_status"]["503"] == 1
    assert snap["delivery_errors"]["by_http_status"]["413"] == 1

    # Domain 6: per-participant activity & resource usage
    per = snap["per_participant"]["external:chatgpt"]
    assert per["subscriptions"]["active"] == 1 and per["subscriptions"]["expired"] == 1
    assert per["outbox"]["rows"] == 3 and per["outbox"]["outbox_bytes"] > 0
    assert per["inbox"]["messages_total"] == 1 and per["inbox"]["answers"] == 1 and per["inbox"]["body_bytes_total"] > 0
    assert per["proposals"]["total"] == 1
    assert per["audit"]["mandate_denials"] == 2 and per["audit"]["events_suppressed"] == 1
    assert per["resource_usage"]["external_compute_cost"] == "unknown"


def test_revoked_principal_is_classified_as_revoked_in_participants_and_subscriptions(env):
    subscribe(Receiver(), arguments={})
    nx.revoke_principal("external:chatgpt", reason="incident")

    snap = nx_obs.snapshot(now=T0)
    assert snap["participants"]["external:chatgpt"]["mandate_state"] == "revoked"
    assert snap["participants"]["external:chatgpt"]["connection_status"]["webhook_channel"] == "mandate_inactive"
    assert snap["subscriptions"]["counts"]["revoked"] == 1
    assert snap["subscriptions"]["counts"]["active"] == 0


# --------------------------------------------------------------------------- 4. Owner-only enforcement across ALL roles


def test_nexus_observability_is_strictly_owner_only_across_every_role_and_principal():
    cap_name, mutates = caps.TOOL_CAPABILITIES["nexus_observability"]
    assert mutates is False
    assert cap_name == "nexus.observability.read"
    assert cap_name not in nx.EXTERNAL_CAPABILITIES

    # Only owner role holds this capability
    holders = [role for role, held in caps.ROLE_CAPABILITIES.items() if cap_name in held or "*" in held]
    assert holders == ["owner"], f"capability leaked to {holders}"

    # Verified owner is allowed
    assert caps.authorize_tool("owner", "nexus_observability", "bjorn")[0] is True

    # Owner WITHOUT verified uid is refused (fail-closed)
    for bad_uid in (None, "", "   "):
        assert caps.authorize_tool("owner", "nexus_observability", bad_uid)[0] is False

    # Every non-owner role is refused
    for role in ("partner", "member", "guest", "external_peer", "admin", "unknown", "", None):
        assert caps.authorize_tool(role, "nexus_observability", "someone")[0] is False, f"{role!r} allowed!"

    # External principal is refused even if token claims role='owner'
    for role in ("external_peer", "owner", "member", "partner", "guest"):
        assert caps.authorize_tool(role, "nexus_observability", "external:chatgpt")[0] is False

    # Never exposed on the external /nexus surface
    assert "nexus_observability" not in nexus_surface.NEXUS_TOOLS


def test_capability_gate_blocks_non_owners_and_allows_owner_on_nexus_observability(monkeypatch):
    gate = mcp_server.CapabilityGate()
    ctx = SimpleNamespace(message=SimpleNamespace(name="nexus_observability"))

    async def _run(uid, role):
        monkeypatch.setattr(mcp_server, "_principal_fra_request", lambda: (uid, role))
        called = []

        async def call_next(_ctx):
            called.append(True)
            return "ok"

        try:
            res = await gate.on_call_tool(ctx, call_next)
            return True, res, bool(called)
        except Exception:
            return False, None, bool(called)

    ok_owner, res_owner, ran_owner = asyncio.run(_run("bjorn", "owner"))
    assert (ok_owner, res_owner, ran_owner) == (True, "ok", True)

    for uid, role in (
        ("mikkel", "member"),
        ("partner-1", "partner"),
        ("guest-1", "guest"),
        ("external:chatgpt", "external_peer"),
        ("external:chatgpt", "owner"),
        ("", "owner"),
        (None, None),
    ):
        allowed, _res, ran = asyncio.run(_run(uid, role))
        assert allowed is False and ran is False, f"{uid!r}/{role!r} passed CapabilityGate"


# --------------------------------------------------------------------------- 8. reviews + quota (activity/quota/review tracker)


def _seed_reviews():
    from core.services import nexus_review_store as rs

    a = rs.create_review(principal_id="external:chatgpt", requested_by="jarvis", target_kind="commit", target_ref="abc123")
    rs.claim_review("external:chatgpt", a["review_id"])
    rs.decide_review("external:chatgpt", a["review_id"], "accepted", "ok")
    b = rs.create_review(principal_id="external:chatgpt", requested_by="jarvis", target_kind="artifact", target_ref="art-1")
    rs.claim_review("external:chatgpt", b["review_id"])
    rs.decide_review("external:chatgpt", b["review_id"], "insufficient_evidence", "SECRET-RATIONALE")
    rs.create_review(principal_id="external:chatgpt", requested_by="jarvis", target_kind="commit", target_ref="def456")
    rs.create_review(principal_id="external:other", requested_by="jarvis", target_kind="commit", target_ref="zzz")
    return a, b


def test_reviews_are_projected_from_real_review_store_and_insufficient_evidence_is_not_approval(env):
    _seed_reviews()
    snap = nx_obs.snapshot()
    rv = snap["reviews"]
    assert rv["source_status"] == "ok"
    t = rv["by_principal"]["external:chatgpt"]
    assert t["total"] == 3 and t["open"] == 1 and t["accepted"] == 1
    assert t["by_status"] == {"requested": 1, "claimed": 0, "decided": 2}
    assert t["by_decision"]["insufficient_evidence"] == 1 and t["not_decided_by_reviewer"] == 1
    assert rv["totals"]["total"] == 4
    assert rv["by_principal"]["external:other"]["open"] == 1
    assert "SECRET-RATIONALE" not in json.dumps(snap)  # rationale is never projected
    assert snap["per_participant"]["external:chatgpt"]["reviews"]["accepted"] == 1


def test_reviews_missing_table_is_missing_with_reason_not_zero_and_creates_no_table(env):
    snap = nx_obs.snapshot()  # env DB has no nexus_reviews table
    assert snap["reviews"]["source_status"] == "missing"
    assert snap["reviews"]["totals"] == "unknown" and snap["reviews"]["reason"] == "nexus_reviews_table_missing"
    conn = sqlite3.connect(env.db)
    try:
        names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    finally:
        conn.close()
    assert "nexus_reviews" not in names  # read-only: projection must not create the store's table


def test_reviews_missing_db_is_missing(tmp_path, monkeypatch):
    snap = nx_obs.snapshot(db_path=tmp_path / "nope.db")
    assert snap["reviews"]["source_status"] == "missing"


def test_quota_not_requested_by_default_and_no_probe_is_called(env, monkeypatch):
    from core.services import dispatch_quota

    def boom(*a, **k):
        raise AssertionError("quota probe must not run without include_quota")

    monkeypatch.setattr(dispatch_quota, "quota_advisory", boom)
    q = nx_obs.snapshot()["quota"]
    assert q["status"] == "not_requested" and q["backends"] == "unknown"


def test_quota_reuses_dispatch_quota_and_marks_unmeasurable_backends_missing(env, monkeypatch):
    from core.services import dispatch_quota as dq
    from core.services import ollama_usage

    monkeypatch.setattr(dq, "claude_quota", lambda: dq.QuotaReading(
        ok=True, backend="claude", observed_at="2026-12-04T00:00:00Z",
        values={"five_hour_pct": 42.0, "five_hour_resets_at": "r1", "seven_day_pct": 77.0, "seven_day_resets_at": "r2"}))
    monkeypatch.setattr(dq, "codex_quota", lambda: dq.QuotaReading(ok=False, backend="codex", error="ingen rollout-fil"))

    def agy_fail():
        raise RuntimeError("agy not installed")

    monkeypatch.setattr(dq, "agy_quota", agy_fail)
    monkeypatch.setattr(ollama_usage, "kvote_reference", lambda **k: None)

    q = nx_obs.snapshot(include_quota=True)["quota"]
    assert q["status"] == "ok"
    claude = q["backends"]["claude"]
    assert claude["status"] == "ok"
    assert [(w["pct"], w["resets_at"]) for w in claude["windows"]] == [(42.0, "r1"), (77.0, "r2")]
    assert q["backends"]["codex"] == {"status": "missing", "reason": "ingen rollout-fil", "windows": "unknown", "stale_hours": -1.0}
    assert q["backends"]["agy"]["status"] == "missing" and q["backends"]["agy"]["reason"] == "probe_error:RuntimeError"
    assert q["backends"]["ollama"]["status"] == "missing" and q["backends"]["ollama"]["usage"] == "unknown"


def test_quota_ollama_usage_has_no_invented_plan_percent(env, monkeypatch):
    from core.services import dispatch_quota as dq
    from core.services import ollama_usage

    for n in ("claude_quota", "codex_quota", "agy_quota"):
        monkeypatch.setattr(dq, n, lambda: dq.QuotaReading(ok=False, backend="x", error="e"))
    monkeypatch.setattr(ollama_usage, "kvote_reference", lambda **k: {"range": "30d", "kald": 5, "usage_usd": 1.5,
                                                                       "input_tokens": 10, "output_tokens": 2, "buckets": []})
    ol = nx_obs.snapshot(include_quota=True)["quota"]["backends"]["ollama"]
    assert ol["status"] == "ok" and ol["usage"]["kald"] == 5 and ol["plan_percent"] == "unknown"
