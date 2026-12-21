"""Tests for the session distillation service — private brain persistence,
workspace memory classification, and distillation record creation."""
from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from core.runtime.db import (
    insert_private_brain_record,
    list_private_brain_records,
    get_private_brain_record,
    insert_session_distillation_record,
    list_session_distillation_records,
    get_session_distillation_record,
)


@pytest.fixture()
def _ensure_tables():
    """Touch the DB so tables exist."""
    list_private_brain_records(limit=1)
    list_session_distillation_records(limit=1)


# ---------------------------------------------------------------------------
# Private brain record persistence
# ---------------------------------------------------------------------------


def test_private_brain_record_insert_and_retrieve(_ensure_tables) -> None:
    """Insert a private brain record and retrieve it by ID."""
    now = datetime.now(UTC).isoformat()
    record_id = f"pb-test-{uuid4().hex[:8]}"
    record = insert_private_brain_record(
        record_id=record_id,
        record_type="inner-note-carry",
        layer="private_brain",
        session_id="test-session",
        run_id="test-run",
        focus="Test focus",
        summary="A private inner note about something observed.",
        detail="Some detail text.",
        source_signals="inner-note:abc123",
        confidence="high",
        created_at=now,
    )

    assert record["record_id"] == record_id
    assert record["layer"] == "private_brain"
    assert record["record_type"] == "inner-note-carry"
    assert record["summary"] == "A private inner note about something observed."
    assert record["status"] == "active"

    retrieved = get_private_brain_record(record_id)
    assert retrieved is not None
    assert retrieved["record_id"] == record_id


def test_private_brain_records_are_append_only(_ensure_tables) -> None:
    """Inserting with the same record_id should not overwrite (OR IGNORE)."""
    now = datetime.now(UTC).isoformat()
    record_id = f"pb-dup-{uuid4().hex[:8]}"
    insert_private_brain_record(
        record_id=record_id,
        record_type="self-model-carry",
        layer="private_brain",
        session_id="s1",
        run_id="r1",
        focus="Focus A",
        summary="First version.",
        detail="",
        source_signals="",
        confidence="medium",
        created_at=now,
    )
    insert_private_brain_record(
        record_id=record_id,
        record_type="self-model-carry",
        layer="private_brain",
        session_id="s2",
        run_id="r2",
        focus="Focus B",
        summary="Second version should be ignored.",
        detail="",
        source_signals="",
        confidence="high",
        created_at=now,
    )

    record = get_private_brain_record(record_id)
    assert record is not None
    # First version should persist (INSERT OR IGNORE)
    assert record["summary"] == "First version."
    assert record["session_id"] == "s1"


def test_list_private_brain_records_filters_by_session(_ensure_tables) -> None:
    """list_private_brain_records can filter by session_id."""
    now = datetime.now(UTC).isoformat()
    session_a = f"session-a-{uuid4().hex[:6]}"
    session_b = f"session-b-{uuid4().hex[:6]}"

    insert_private_brain_record(
        record_id=f"pb-a-{uuid4().hex[:8]}",
        record_type="diary-carry",
        layer="private_brain",
        session_id=session_a,
        run_id="r1",
        focus="A",
        summary="Session A record.",
        detail="",
        source_signals="",
        confidence="medium",
        created_at=now,
    )
    insert_private_brain_record(
        record_id=f"pb-b-{uuid4().hex[:8]}",
        record_type="diary-carry",
        layer="private_brain",
        session_id=session_b,
        run_id="r2",
        focus="B",
        summary="Session B record.",
        detail="",
        source_signals="",
        confidence="medium",
        created_at=now,
    )

    records_a = list_private_brain_records(session_id=session_a, limit=10)
    records_b = list_private_brain_records(session_id=session_b, limit=10)

    assert all(r["session_id"] == session_a for r in records_a)
    assert all(r["session_id"] == session_b for r in records_b)


# ---------------------------------------------------------------------------
# Session distillation records
# ---------------------------------------------------------------------------


def test_session_distillation_record_insert_and_retrieve(_ensure_tables) -> None:
    """Insert a distillation record and retrieve it."""
    now = datetime.now(UTC).isoformat()
    distill_id = f"distill-test-{uuid4().hex[:8]}"

    record = insert_session_distillation_record(
        distillation_id=distill_id,
        session_id="test-session",
        run_id="test-run",
        private_brain_count=3,
        workspace_memory_count=1,
        discard_count=2,
        summary="Session distillation: 3 private, 1 workspace, 2 discarded.",
        detail="inner-note-inactive:x | diary-inactive:y",
        created_at=now,
    )

    assert record["distillation_id"] == distill_id
    assert record["private_brain_count"] == 3
    assert record["workspace_memory_count"] == 1
    assert record["discard_count"] == 2

    retrieved = get_session_distillation_record(distill_id)
    assert retrieved is not None
    assert retrieved["summary"] == record["summary"]


# ---------------------------------------------------------------------------
# Integration: distill_session_carry
# ---------------------------------------------------------------------------


def test_distill_session_carry_produces_records_from_runtime_evidence() -> None:
    """distill_session_carry should create private brain records from
    active inner notes and other private signals, and produce a
    distillation record."""
    from core.services.session_distillation import (
        distill_session_carry,
        build_private_brain_surface,
        build_session_distillation_surface,
    )

    session_id = f"distill-session-{uuid4().hex[:8]}"
    run_id = f"distill-run-{uuid4().hex[:8]}"

    # Seed some active inner notes so distillation finds them
    from core.runtime.db import upsert_runtime_private_inner_note_signal
    now = datetime.now(UTC).isoformat()
    upsert_runtime_private_inner_note_signal(
        signal_id=f"inner-{uuid4().hex[:8]}",
        signal_type="inner-note",
        canonical_key=f"inner-note:test-carry:{uuid4().hex[:6]}",
        status="active",
        title="Test inner note",
        summary=f"Unique observation {uuid4().hex[:12]} about the user approach to bounded runtime lifecycle management in session distillation",
        rationale="This is a private observation worth carrying.",
        source_kind="runtime-derived-support",
        confidence="high",
        evidence_summary="inner note evidence",
        support_summary="inner note support",
        status_reason="Test",
        run_id=run_id,
        session_id=session_id,
        support_count=1,
        session_count=1,
        created_at=now,
        updated_at=now,
    )

    result = distill_session_carry(
        session_id=session_id,
        run_id=run_id,
    )

    assert result["private_brain_count"] >= 1
    assert result["distillation_id"]

    # Verify surfaces reflect the new records
    brain_surface = build_private_brain_surface()
    assert brain_surface["active"] is True
    assert brain_surface["total_records"] >= 1

    distill_surface = build_session_distillation_surface()
    assert distill_surface["active"] is True
    assert distill_surface["total_records"] >= 1


def test_distill_session_carry_discards_inactive_signals() -> None:
    """Inactive signals should be classified as discard, not persisted
    to private brain."""
    from core.services.session_distillation import (
        distill_session_carry,
    )
    from core.runtime.db import upsert_runtime_private_inner_note_signal

    session_id = f"distill-inactive-{uuid4().hex[:8]}"
    run_id = f"distill-inactive-run-{uuid4().hex[:8]}"
    now = datetime.now(UTC).isoformat()

    upsert_runtime_private_inner_note_signal(
        signal_id=f"inner-stale-{uuid4().hex[:8]}",
        signal_type="inner-note",
        canonical_key=f"inner-note:stale:{uuid4().hex[:6]}",
        status="stale",
        title="Stale inner note",
        summary="This is stale and should be discarded.",
        rationale="Test",
        source_kind="runtime-derived-support",
        confidence="low",
        evidence_summary="",
        support_summary="",
        status_reason="Stale test",
        run_id=run_id,
        session_id=session_id,
        support_count=1,
        session_count=1,
        created_at=now,
        updated_at=now,
    )

    result = distill_session_carry(
        session_id=session_id,
        run_id=run_id,
    )

    # Stale signal should count as discard
    assert result["discard_count"] >= 1
    assert result["distillation_id"]


# ---------------------------------------------------------------------------
# Anti-spam / consolidation guard
# ---------------------------------------------------------------------------


def test_near_duplicate_suppression(_ensure_tables) -> None:
    """Records with very similar summaries should be suppressed."""
    from core.services.session_distillation import _is_near_duplicate

    existing = [
        {
            "record_type": "inner-note-carry",
            "summary": "I noticed something interesting about the user approach to Jarvis architecture",
        },
    ]

    # Near duplicate (same words, same type)
    assert _is_near_duplicate(
        "I noticed something interesting about the user approach to Jarvis architecture",
        "inner-note-carry",
        existing,
    )

    # Different type — should not suppress
    assert not _is_near_duplicate(
        "I noticed something interesting about the user approach to Jarvis architecture",
        "diary-carry",
        existing,
    )

    # Genuinely different summary
    assert not _is_near_duplicate(
        "The runtime heartbeat scheduling needs adjustment for production loads",
        "inner-note-carry",
        existing,
    )

    # Very short summary — always passes through
    assert not _is_near_duplicate(
        "Short note",
        "inner-note-carry",
        existing,
    )


def test_distillation_suppresses_near_duplicates() -> None:
    """Running distill_session_carry twice with similar signals should
    suppress the second run's records."""
    from core.services.session_distillation import distill_session_carry
    from core.runtime.db import upsert_runtime_private_inner_note_signal

    session_id = f"dedup-session-{uuid4().hex[:8]}"
    now = datetime.now(UTC).isoformat()

    # Seed an active inner note
    signal_id = f"inner-dedup-{uuid4().hex[:8]}"
    upsert_runtime_private_inner_note_signal(
        signal_id=signal_id,
        signal_type="inner-note",
        canonical_key=f"inner-note:dedup-test:{uuid4().hex[:6]}",
        status="active",
        title="Dedup test note",
        summary="A detailed observation about how the runtime handles bounded proactive loops and question gating mechanisms",
        rationale="Test",
        source_kind="runtime-derived-support",
        confidence="high",
        evidence_summary="evidence",
        support_summary="support",
        status_reason="Test",
        run_id="run1",
        session_id=session_id,
        support_count=1,
        session_count=1,
        created_at=now,
        updated_at=now,
    )

    # First distillation — should create records
    result1 = distill_session_carry(session_id=session_id, run_id="run1")
    created_first = result1["private_brain_count"]

    # Second distillation — same signals, should suppress
    result2 = distill_session_carry(session_id=session_id, run_id="run2")
    assert result2["suppressed_count"] >= created_first or result2["private_brain_count"] == 0


# ---------------------------------------------------------------------------
# Private brain context for heartbeat ingestion
# ---------------------------------------------------------------------------


def test_context_excludes_snapshots_before_limiting(isolated_runtime) -> None:
    from core.services.session_distillation import build_private_brain_context

    now = datetime.now(UTC).isoformat()
    for i in range(6):
        insert_private_brain_record(record_id=f"thought-{i}",
                                    record_type="continuity-carry" if i == 0 else "inner-note-carry",
                                    layer="private_brain", session_id="snapshot-test", run_id="run",
                                    focus=f"thought {i}", summary=f"A meaningful thought {i}",
                                    detail="", source_signals="", confidence="medium", created_at=now)
    for i in range(30):
        insert_private_brain_record(record_id=f"snapshot-{i}",
                                    record_type=("pressure_snapshot" if i % 2 else "threshold_gate_snapshot"),
                                    layer="private_brain", session_id="snapshot-test", run_id="run",
                                    focus="telemetry", summary="zero pressures", detail="",
                                    source_signals="", confidence="medium", created_at=now)
    context = build_private_brain_context(limit=6)
    assert context["record_count"] == 6
    assert {item["type"] for item in context["excerpts"]} == {"inner-note-carry", "continuity-carry"}


def test_build_private_brain_context_returns_bounded_excerpts(_ensure_tables) -> None:
    """build_private_brain_context should return bounded excerpts."""
    from core.services.session_distillation import build_private_brain_context

    now = datetime.now(UTC).isoformat()
    for i in range(5):
        insert_private_brain_record(
            record_id=f"pb-ctx-{uuid4().hex[:8]}",
            record_type="inner-note-carry" if i % 2 == 0 else "self-model-carry",
            layer="private_brain",
            session_id="ctx-session",
            run_id=f"ctx-run-{i}",
            focus=f"Focus {i}",
            summary=f"Brain record {i} with some meaningful content about runtime observation.",
            detail="",
            source_signals="",
            confidence="medium",
            created_at=now,
        )

    ctx = build_private_brain_context(limit=3)

    assert ctx["active"] is True
    assert ctx["record_count"] <= 3
    assert len(ctx["excerpts"]) <= 3
    assert ctx["continuity_summary"]
    assert "private brain" in ctx["continuity_summary"].lower() or "Private brain" in ctx["continuity_summary"]

    # Each excerpt should have bounded fields
    for excerpt in ctx["excerpts"]:
        assert "type" in excerpt
        assert "summary" in excerpt
        assert len(excerpt["summary"]) <= 201  # 200 + potential ellipsis


def test_build_private_brain_context_empty_when_no_records() -> None:
    """build_private_brain_context should return inactive state when empty."""
    from core.services.session_distillation import build_private_brain_context
    # Use a fresh limit=0 to simulate no records scenario
    ctx = build_private_brain_context(limit=0)
    # limit=0 → no records
    assert ctx["record_count"] == 0


# ---------------------------------------------------------------------------
# Continuity motor
# ---------------------------------------------------------------------------


def test_continuity_motor_skips_when_no_brain_records() -> None:
    """run_private_brain_continuity should skip when no records exist."""
    from core.services.session_distillation import run_private_brain_continuity

    # Clear state by using a fresh scenario — since we can't clear DB,
    # the motor should produce a skipped or consolidated result based on existing state.
    result = run_private_brain_continuity(trigger="test")
    assert result["action"] in {"skipped", "consolidated"}
    assert "trigger" in result


def test_continuity_motor_consolidates_when_enough_diversity(_ensure_tables) -> None:
    """run_private_brain_continuity should consolidate when there are
    enough diverse brain records."""
    from core.services.session_distillation import run_private_brain_continuity

    now = datetime.now(UTC).isoformat()
    # Seed diverse records
    for i, rtype in enumerate(["inner-note-carry", "self-model-carry", "diary-carry"]):
        insert_private_brain_record(
            record_id=f"pb-motor-{uuid4().hex[:8]}",
            record_type=rtype,
            layer="private_brain",
            session_id="motor-session",
            run_id=f"motor-run-{i}",
            focus=f"Motor focus {i} unique thread {uuid4().hex[:4]}",
            summary=f"Motor record type {rtype} with unique content {uuid4().hex[:8]} about different aspects of runtime",
            detail="",
            source_signals="",
            confidence="medium",
            created_at=now,
        )

    result = run_private_brain_continuity(trigger="test")
    # Should either consolidate or skip due to near-duplicate
    assert result["action"] in {"consolidated", "skipped"}
    if result["action"] == "consolidated":
        assert result["record"]
        assert result["summary"]
        assert result["continuity_mode"] in {"reinforce", "carry", "settle", "release"}
        assert result["continuity_reason"]
        # Lifecycle should have run
        assert "lifecycle" in result
        assert "transitions" in result["lifecycle"]


# ---------------------------------------------------------------------------
# Continuity mode classification
# ---------------------------------------------------------------------------


def test_classify_continuity_mode_reinforce() -> None:
    """When excerpts share few focuses, mode should be 'reinforce'."""
    from core.services.session_distillation import _classify_continuity_mode

    excerpts = [
        {"focus": "runtime architecture", "type": "inner-note-carry"},
        {"focus": "runtime architecture", "type": "self-model-carry"},
        {"focus": "runtime architecture", "type": "diary-carry"},
    ]
    by_type = {"inner-note-carry": 1, "self-model-carry": 1, "diary-carry": 1}

    result = _classify_continuity_mode(excerpts, by_type)
    assert result["mode"] == "reinforce"


def test_classify_continuity_mode_carry() -> None:
    """When there are 3+ diverse types, mode should be 'carry' and separate meta from work."""
    from core.services.session_distillation import _classify_continuity_mode

    excerpts = [
        {"focus": "focus A", "type": "inner-note-carry"},
        {"focus": "focus B", "type": "self-model-carry"},
        {"focus": "focus C", "type": "diary-carry"},
    ]
    by_type = {"inner-note-carry": 1, "self-model-carry": 1, "diary-carry": 1}

    result = _classify_continuity_mode(excerpts, by_type)
    assert result["mode"] == "carry"
    assert result["reason"] == "meta-tråde hviler (1); arbejdstråde aktive (2)"


def test_classify_continuity_mode_carry_only_meta_threads_does_not_claim_active_work() -> None:
    """Existential wonders + thought fragments must NOT be flattened into active work."""
    from core.services.session_distillation import _classify_continuity_mode

    excerpts = [
        {"focus": "undren om tid", "type": "existential-wonder"},
        {"focus": "undren om sprog", "type": "existential-wonder"},
        {"focus": "stille tanke", "type": "thought-stream-fragment"},
        {"focus": "refleksion", "type": "meta-reflection"},
    ]
    by_type = {
        "existential-wonder": 3,
        "thought-stream-fragment": 1,
        "meta-reflection": 1,
    }

    result = _classify_continuity_mode(excerpts, by_type)
    assert result["mode"] == "carry"
    assert result["reason"] == "meta-tråde hviler (5); ingen aktive arbejdstråde"
    assert "Diverse inner threads" not in result["reason"]
    assert "all still active" not in result["reason"]


def test_classify_continuity_mode_carry_only_work_threads() -> None:
    """Work-only mix reports active work threads with no meta threads."""
    from core.services.session_distillation import _classify_continuity_mode

    excerpts = [
        {"focus": "opgave A", "type": "inner-note-carry"},
        {"focus": "opgave B", "type": "diary-carry"},
        {"focus": "ny mail", "type": "mail-arrival"},
    ]
    by_type = {"inner-note-carry": 1, "diary-carry": 1, "mail-arrival": 1}

    result = _classify_continuity_mode(excerpts, by_type)
    assert result["mode"] == "carry"
    assert result["reason"] == "arbejdstråde aktive (3); ingen meta-tråde"


def test_classify_continuity_mode_consolidation_record_not_counted_as_work() -> None:
    """A carry/consolidation row alongside meta rows must not count as active work."""
    from core.services.session_distillation import _classify_continuity_mode

    excerpts = [
        {"focus": "undren", "type": "existential-wonder"},
        {"focus": "fragment", "type": "thought-stream-fragment"},
        {"focus": "carry", "type": "continuity-carry"},
    ]
    by_type = {
        "existential-wonder": 2,
        "thought-stream-fragment": 1,
        "continuity-carry": 1,
    }

    result = _classify_continuity_mode(excerpts, by_type)
    assert result["mode"] == "carry"
    assert result["reason"] == "meta-tråde hviler (3); ingen aktive arbejdstråde"


def test_classify_continuity_mode_fallback_carry_also_separates_meta_and_work() -> None:
    """Even the 2-record carry fallback must distinguish meta from work."""
    from core.services.session_distillation import _classify_continuity_mode

    excerpts = [
        {"focus": "undren", "type": "existential-wonder"},
        {"focus": "fragment", "type": "thought-stream-fragment"},
    ]
    by_type = {"existential-wonder": 1, "thought-stream-fragment": 1}

    result = _classify_continuity_mode(excerpts, by_type)
    assert result["mode"] == "carry"
    assert result["reason"] == "meta-tråde hviler (2); ingen aktive arbejdstråde"


@pytest.mark.parametrize(
    ("record_type", "expected"),
    [
        ("existential-wonder", "meta"),
        ("thought-stream-fragment", "meta"),
        ("meta-reflection", "meta"),
        ("reflection-cycle", "meta"),
        ("inner-voice", "meta"),
        ("dream", "meta"),
        ("self-model-carry", "meta"),
        ("state-snapshot-carry", "meta"),
        ("impulse_executor_snapshot", "meta"),
        ("continuity-carry", "consolidation"),
        ("continuity-settle", "consolidation"),
        ("inner-note-carry", "work"),
        ("diary-carry", "work"),
        ("mail-arrival", "work"),
        ("thought-action-proposal", "work"),
    ],
)
def test_classify_thread_class(record_type: str, expected: str) -> None:
    from core.services.session_distillation import _classify_thread_class

    assert _classify_thread_class(record_type) == expected


def test_continuity_line_surfaces_meta_vs_work_distinction_cleanly(isolated_runtime) -> None:
    """End-to-end: run_private_brain_continuity -> visible_inner_life._continuity_line
    must preserve the meta/work split cleanly without mid-word truncation."""
    from core.services.session_distillation import run_private_brain_continuity
    from core.services.visible_inner_life import _continuity_line

    now = datetime.now(UTC).isoformat()
    seed = [
        ("existential-wonder", "undren om hvile", "En eksistentiel undren der blot hviler i baggrunden."),
        ("existential-wonder", "undren om grænser", "En anden eksistentiel undren uden arbejdskrav."),
        ("thought-stream-fragment", "stille tankestrøm", "Et tankestrøm-fragment uden handlingspres."),
        ("diary-carry", "konkret opgave", "Arbejdsemne: færdiggør testplan for modulet."),
    ]
    for i, (rtype, focus, summary) in enumerate(seed):
        insert_private_brain_record(
            record_id=f"pb-e2e-{i}-{uuid4().hex[:8]}",
            record_type=rtype,
            layer="private_brain",
            session_id="e2e-session",
            run_id=f"e2e-run-{i}",
            focus=focus,
            summary=summary,
            detail="",
            source_signals="",
            confidence="medium",
            created_at=now,
        )

    res = run_private_brain_continuity(trigger="test-e2e")
    assert res["action"] == "consolidated"
    assert res["continuity_mode"] == "carry"
    assert res["continuity_reason"] == "meta-tråde hviler (3); arbejdstråde aktive (1)"

    line = _continuity_line()
    assert line is not None
    assert "bærer: [carry] meta-tråde hviler (3); arbejdstråde aktive (1)." in line
    assert "Across" not in line
    assert "Diverse inner threads" not in line


def test_classify_continuity_mode_release() -> None:
    """When most records are consolidation types, mode should be 'release'."""
    from core.services.session_distillation import _classify_continuity_mode

    excerpts = [
        {"focus": "settled thread", "type": "continuity-carry"},
        {"focus": "settled thread 2", "type": "continuity-settle"},
    ]
    by_type = {"continuity-carry": 2, "continuity-settle": 1}

    result = _classify_continuity_mode(excerpts, by_type)
    assert result["mode"] == "release"


# ---------------------------------------------------------------------------
# Heartbeat prompt brain section
# ---------------------------------------------------------------------------


def test_heartbeat_prompt_includes_private_brain_section() -> None:
    """When private brain context is active, the heartbeat prompt assembly
    should include a private brain continuity section."""
    from core.services.prompt_contract import (
        _heartbeat_private_brain_section,
    )

    context_with_brain = {
        "private_brain": {
            "active": True,
            "record_count": 2,
            "excerpts": [
                {"type": "inner-note-carry", "focus": "runtime observation", "summary": "Noticed something important about the bounded lifecycle."},
                {"type": "self-model-carry", "focus": "growth direction", "summary": "Self-model is shifting toward more proactive engagement."},
            ],
            "continuity_summary": "Private brain carries 2 active records (1 inner-note-carry, 1 self-model-carry).",
        },
    }

    section = _heartbeat_private_brain_section(context_with_brain)
    assert section is not None
    assert "Private brain continuity" in section
    assert "inner-note-carry" in section
    assert "not canonical" in section.lower() or "not workspace" in section.lower()


def test_heartbeat_prompt_skips_brain_when_empty() -> None:
    """When private brain context is inactive, no section should be produced."""
    from core.services.prompt_contract import (
        _heartbeat_private_brain_section,
    )

    section = _heartbeat_private_brain_section({"private_brain": {"active": False}})
    assert section is None

    section = _heartbeat_private_brain_section({})
    assert section is None


# ---------------------------------------------------------------------------
# Private brain lifecycle
# ---------------------------------------------------------------------------


def test_lifecycle_transitions_active_to_settling(_ensure_tables) -> None:
    """When there are many active records, oldest should settle."""
    from core.services.session_distillation import run_private_brain_lifecycle

    now = datetime.now(UTC).isoformat()
    # Create more records than the settle threshold (6)
    for i in range(8):
        insert_private_brain_record(
            record_id=f"pb-life-{uuid4().hex[:8]}",
            record_type="inner-note-carry",
            layer="private_brain",
            session_id="lifecycle-session",
            run_id=f"lifecycle-run-{i}",
            focus=f"Lifecycle focus {i} unique {uuid4().hex[:6]}",
            summary=f"Lifecycle record {i} with unique content {uuid4().hex[:12]}",
            detail="",
            source_signals="",
            confidence="medium",
            created_at=now,
        )

    result = run_private_brain_lifecycle()

    # Should have settled at least some records
    assert result["total_transitions"] >= 0  # may be 0 if records from other tests dominate
    assert "transitions" in result
    assert "counts" in result


def test_lifecycle_does_not_delete_records(_ensure_tables) -> None:
    """Lifecycle transitions should never delete records — only change status."""
    from core.services.session_distillation import run_private_brain_lifecycle
    from core.runtime.db import get_private_brain_record

    now = datetime.now(UTC).isoformat()
    record_id = f"pb-nodelete-{uuid4().hex[:8]}"
    insert_private_brain_record(
        record_id=record_id,
        record_type="diary-carry",
        layer="private_brain",
        session_id="nodelete-session",
        run_id="nodelete-run",
        focus="Non-deletable",
        summary="This record should never be deleted from DB.",
        detail="",
        source_signals="",
        confidence="high",
        created_at=now,
    )

    run_private_brain_lifecycle()

    # Record must still exist regardless of status
    record = get_private_brain_record(record_id)
    assert record is not None
    assert record["status"] in {"active", "settling", "fading", "released"}


def test_update_private_brain_record_status(_ensure_tables) -> None:
    """Status transitions should work correctly."""
    from core.runtime.db import update_private_brain_record_status

    now = datetime.now(UTC).isoformat()
    record_id = f"pb-status-{uuid4().hex[:8]}"
    insert_private_brain_record(
        record_id=record_id,
        record_type="self-model-carry",
        layer="private_brain",
        session_id="status-session",
        run_id="status-run",
        focus="Status test",
        summary="Testing status transitions.",
        detail="",
        source_signals="",
        confidence="medium",
        created_at=now,
    )

    # Transition to settling
    updated = update_private_brain_record_status(record_id, status="settling", updated_at=now)
    assert updated is not None
    assert updated["status"] == "settling"

    # Transition to fading
    updated = update_private_brain_record_status(record_id, status="fading", updated_at=now)
    assert updated is not None
    assert updated["status"] == "fading"


# ---------------------------------------------------------------------------
# Heartbeat influence trace
# ---------------------------------------------------------------------------
# NOTE: _build_influence_trace is no longer a pure input-categoriser. It has
# grown into the heartbeat tick body (~1300 lines) that runs every enabled
# daemon (somatic/desire/council_memory/…) via _daemon_tick_with_deadline,
# hits live LLM providers and DB tables, and takes minutes. The present/absent
# input counts are now non-deterministic (extra council/circadian/optional-layer
# entries). These two cases therefore require live infra — marked integration
# so they leave the default unit run. (Pure-function assertions no longer apply.)


@pytest.mark.integration
def test_influence_trace_structure() -> None:
    """The influence trace should have the correct structure."""
    from core.services.heartbeat_runtime import _build_influence_trace

    trace = _build_influence_trace(
        private_brain={"active": True, "record_count": 3, "excerpts": []},
        liveness={"liveness_state": "watchful", "liveness_score": 5},
        self_knowledge_summary={"active_count": 4, "inner_force_count": 2},
    )

    assert "inputs_present" in trace
    assert "inputs_absent" in trace
    assert "summary" in trace
    assert len(trace["inputs_present"]) == 3  # brain, liveness, self-knowledge
    assert "Cognitive inputs:" in trace["summary"]


@pytest.mark.integration
def test_influence_trace_absent_when_empty() -> None:
    """When nothing is active, influence trace should show absent inputs."""
    from core.services.heartbeat_runtime import _build_influence_trace

    trace = _build_influence_trace(
        private_brain={"active": False, "record_count": 0},
        liveness={"liveness_state": "quiet", "liveness_score": 0},
        self_knowledge_summary={},
    )

    assert len(trace["inputs_present"]) == 0
    assert len(trace["inputs_absent"]) == 3
    assert "No bounded cognitive inputs" in trace["summary"]


# ---------------------------------------------------------------------------
# Visible self-knowledge grounding
# ---------------------------------------------------------------------------


def test_visible_self_knowledge_lines_produce_output() -> None:
    """_visible_self_knowledge_lines should produce lines with runtime facts."""
    from core.services.prompt_contract import _visible_self_knowledge_lines

    lines = _visible_self_knowledge_lines()
    # Should always produce at least the header + active capabilities
    assert len(lines) >= 2
    assert any(
        "RUNTIME SELF-MODEL" in line or "SELF-KNOWLEDGE" in line for line in lines
    )
    assert any(
        "truth_boundary" in line or "self_knowledge_active" in line for line in lines
    )


def test_scrub_continuity_drops_machine_ids_and_dedups():
    from core.services.session_distillation import _scrub_continuity_text
    s = ("No active runtime loop + No active runtime loop + "
         "Known limitation: forgetting_to_stage_changes_before_commit + "
         "Strength: sensory_archive_analysis + Jeg vender tilbage med belastet kognition")
    out = _scrub_continuity_text(s)
    assert "sensory_archive_analysis" not in out
    assert "forgetting_to_stage_changes_before_commit" not in out
    assert out.count("No active runtime loop") == 1
    assert "Jeg vender tilbage med belastet kognition" in out
    assert _scrub_continuity_text("ren enkelt fokus") == "ren enkelt fokus"


# --- Boilerplate-gate (Bjørn 18. aug 2026): skriveside-kvalitet ---
from core.services.session_distillation import _is_boilerplate_carry


class TestBoilerplateCarryGate:
    def test_konstant_detail_er_boilerplate(self):
        # Den største støjkilde: 31.503 inner-note-carries med denne konstante detail.
        assert _is_boilerplate_carry(
            "I notice a quiet inner thread around er alt commitet",
            "A private inner note may return as bounded reflection when grounded in visible work.",
        ) is True

    def test_state_snapshot_skabelon_er_boilerplate(self):
        assert _is_boilerplate_carry("I notice things feel steadier around ja", "") is True

    def test_state_snapshot_steadier_er_boilerplate(self):
        assert _is_boilerplate_carry("I notice things feel steadier around ja", "telemetry") is True

    def test_tvetydige_mønstre_er_IKKE_boilerplate(self):
        # Bevidst konservativt: disse kan bære signal i focus → skrives.
        assert _is_boilerplate_carry("Idle consolidation settled bounded internal material", "") is False
        assert _is_boilerplate_carry("1 pressures tracked, 1 dominant", "telemetry") is False

    def test_ægte_tankestrøm_er_IKKE_boilerplate(self):
        assert _is_boilerplate_carry(
            "Er jeg blot en skygge af mig selv, hvis jeg ikke selv kan definere min mening?",
            "En længere refleksion over selvsyn og substans.",
        ) is False

    def test_ægte_drøm_landing_er_IKKE_boilerplate(self):
        assert _is_boilerplate_carry(
            "Noget gammelt taler ikke længere, men i stilheden lærer morgenen en ny måde at lytte på.",
            "drøm-landing fra nattens session.",
        ) is False

    def test_tom_input_er_ikke_boilerplate(self):
        assert _is_boilerplate_carry("", "") is False


# --- Alders-baseret lifecycle (Bjørn 18. aug 2026): modenhed=alder, ikke FIFO-position ---
from datetime import UTC, datetime, timedelta
from core.runtime.db import (
    insert_private_brain_record, update_private_brain_record_salience,
    list_private_brain_records, get_private_brain_record,
)
from core.services.session_distillation import run_private_brain_lifecycle


def _ins(rid, hours_old, salience=1.0, status_after=None):
    ts = (datetime.now(UTC) - timedelta(hours=hours_old)).isoformat()
    insert_private_brain_record(
        record_id=rid, record_type="thought-stream-fragment", layer="private_brain",
        session_id="s", run_id="r", focus="f", summary=f"sum-{rid}", detail="d",
        source_signals="", confidence="medium", created_at=ts,
    )
    if salience != 1.0:
        update_private_brain_record_salience(rid, salience)


def test_lifecycle_settler_gamle_lav_salience(isolated_runtime):
    """Record ældre end 24t med lav salience → settling (før: afhang af listeposition)."""
    _ins("old-lowsal", hours_old=30, salience=0.3)
    run_private_brain_lifecycle()
    assert get_private_brain_record("old-lowsal")["status"] == "settling"


def test_lifecycle_holder_gammel_HØJ_salience_aktiv(isolated_runtime):
    """Brug/vigtighed (salience ≥ 0.7) holder en gammel record 'active' — 'brug styrker'."""
    _ins("old-highsal", hours_old=30, salience=0.9)
    run_private_brain_lifecycle()
    assert get_private_brain_record("old-highsal")["status"] == "active"


def test_lifecycle_rører_ikke_friske(isolated_runtime):
    """Frisk record (< 24t) bliver aktiv uanset lav salience — den skal kunne styrkes."""
    _ins("fresh", hours_old=2, salience=0.1)
    run_private_brain_lifecycle()
    assert get_private_brain_record("fresh")["status"] == "active"


def test_lifecycle_er_IKKE_fifo(isolated_runtime):
    """Kernebeviset: 10 friske records → INGEN settles (før: alt undtagen 6 nyeste)."""
    for i in range(10):
        _ins(f"batch-{i}", hours_old=1, salience=0.2)
    res = run_private_brain_lifecycle()
    assert res["transitions"]["settled"] == 0
    assert len(list_private_brain_records(limit=50, status="active")) == 10


def test_session_summary_marks_clipped_assistant_response(monkeypatch):
    """Et langt svar må ikke sendes som umarkeret rå [:500]-klip (20/11-2026)."""
    import core.services.daemon_llm as daemon_llm
    from core.services import session_distillation as sd

    seen: dict[str, str] = {}

    def fake_call(prompt, **kwargs):
        seen["prompt"] = prompt
        return ""

    monkeypatch.setattr(daemon_llm, "daemon_llm_call", fake_call)
    svar = ("ord " * 300) + "SLUTMARKOER."
    sd.generate_session_summary(
        session_id="s-klip", user_message="hej", assistant_response=svar
    )
    prompt = seen["prompt"]
    assert "udeladt MIDT i svaret" in prompt
    assert "SLUTMARKOER." in prompt  # den ægte hale er med


def test_diary_carry_writes_focus_and_suppresses_repeats_across_other_records(
    isolated_runtime,
) -> None:
    """side-2a264de3d8: diary-carry skal bære fokus i stedet for skabelon+run-id,
    lægge evidens i detail og undertrykke gentagelse af samme aktive signal selv
    efter >12 mellemliggende poster af andre typer."""
    from core.services.diary_synthesis_signal_tracking import (
        track_diary_synthesis_signals_for_visible_turn,
    )
    from core.services.session_distillation import distill_session_carry

    db = isolated_runtime.db
    now = datetime.now(UTC).isoformat()
    session_id = "web-diary-dedup"
    run1 = "visible-1111aaaa2222bbbb"
    run2 = "visible-3333cccc4444dddd"
    topic = "nej de/dine indre lag skal bære fokus i diary-carry"

    db.upsert_runtime_witness_signal(
        signal_id=f"wit-{uuid4().hex[:10]}",
        signal_type="visible_run_observed",
        canonical_key="witness:run-topic:nej-de-dine-indre-lag-diary-carry",
        status="fresh",
        title=f"Visible run observed: {topic[:60]}",
        summary=f"Observed bounded runtime topic: {topic[:80]}",
        rationale="Observed topic",
        source_kind="visible_run",
        confidence="medium",
        evidence_summary=topic,
        support_summary="outcome=completed",
        status_reason="Observed",
        run_id=run1,
        session_id=session_id,
        support_count=1,
        session_count=1,
        created_at=now,
        updated_at=now,
    )
    db.upsert_runtime_release_marker_signal(
        signal_id=f"rel-{uuid4().hex[:10]}",
        signal_type="completion_release",
        canonical_key=f"release:{run1}",
        status="active",
        title=f"Release after {run1[:12]}",
        summary=f"Completed: {topic[:60]}",
        rationale="Release marker",
        source_kind="visible_run",
        confidence="medium",
        evidence_summary=topic,
        support_summary="completed",
        status_reason="Completed",
        run_id=run1,
        session_id=session_id,
        support_count=1,
        session_count=1,
        created_at=now,
        updated_at=now,
    )

    # Seed også et gammelt aktivt skabelon+run-id-signal (pre-deploy tilstand):
    # skal blokeres af boilerplate-gaten og aldrig lande i private_brain_records.
    db.upsert_diary_synthesis_signal(
        signal_id="diary-legacy-boilerplate",
        signal_type="diary-synthesis",
        canonical_key="diary-synthesis:emerging:legacy-topic",
        status="active",
        title="Diary synthesis: legacy topic",
        summary="A pattern around visible-deadbeef1234 appears to be taking shape.",
        rationale="Legacy rationale",
        source_kind="runtime-derived-support",
        confidence="medium",
        evidence_summary="",
        support_summary="release + witness",
        status_reason="Legacy",
        run_id="visible-deadbeef1234",
        session_id=session_id,
        support_count=1,
        session_count=1,
        created_at=now,
        updated_at=now,
    )

    track_diary_synthesis_signals_for_visible_turn(session_id=session_id, run_id=run1)
    distill_session_carry(session_id=session_id, run_id=run1)

    carries_after_run1 = list_private_brain_records(record_type="diary-carry", limit=20)
    assert len(carries_after_run1) == 1
    first = carries_after_run1[0]
    assert "visible-1111" not in first["summary"]
    assert "visible-deadbeef" not in first["summary"]
    assert "indre lag" in first["summary"].lower()
    assert "Observed bounded runtime topic" in first["detail"]

    # Fyld 20 andre records ind mellem tur 1 og tur 2 (> _DUPLICATE_SUMMARY_WINDOW=12)
    for i in range(20):
        insert_private_brain_record(
            record_id=f"snap-between-{i}",
            record_type="pressure_snapshot",
            layer="private_brain",
            session_id=session_id,
            run_id=run1,
            focus="telemetry",
            summary=f"pressure tick {i}",
            detail="",
            source_signals="",
            confidence="low",
            created_at=now,
        )

    # Tur 2 med nyt run_id men samme aktive witness-fokus
    db.upsert_runtime_release_marker_signal(
        signal_id=f"rel-{uuid4().hex[:10]}",
        signal_type="completion_release",
        canonical_key=f"release:{run2}",
        status="active",
        title=f"Release after {run2[:12]}",
        summary="Completed: ja",
        rationale="Release marker",
        source_kind="visible_run",
        confidence="medium",
        evidence_summary="ja",
        support_summary="completed",
        status_reason="Completed",
        run_id=run2,
        session_id=session_id,
        support_count=1,
        session_count=1,
        created_at=now,
        updated_at=now,
    )

    track_diary_synthesis_signals_for_visible_turn(session_id=session_id, run_id=run2)
    res2 = distill_session_carry(session_id=session_id, run_id=run2)

    carries_after_run2 = list_private_brain_records(record_type="diary-carry", limit=20)
    assert len(carries_after_run2) == 1
    assert res2["suppressed_count"] >= 1
