from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4


def _insert_focus(
    db, *, canonical_key: str, status: str = "active", minutes_ago: int = 0
) -> None:
    ts = datetime.now(UTC) - timedelta(minutes=minutes_ago)
    db.upsert_runtime_development_focus(
        focus_id=f"focus-{uuid4().hex}",
        focus_type="communication-calibration",
        canonical_key=canonical_key,
        status=status,
        title="Development focus: Danish concise calibration",
        summary="Active focus for Danish concise calibration",
        rationale="Validation focus",
        source_kind="repeated-user-correction",
        confidence="high",
        evidence_summary="focus evidence",
        support_summary="focus support",
        support_count=2,
        session_count=1,
        created_at=ts.isoformat(),
        updated_at=ts.isoformat(),
        status_reason="Validation focus status",
        run_id="test-run",
        session_id="test-session",
    )


def _insert_critic(
    db, *, canonical_key: str, status: str, minutes_ago: int = 0
) -> None:
    ts = datetime.now(UTC) - timedelta(minutes=minutes_ago)
    db.upsert_runtime_reflective_critic(
        critic_id=f"critic-{uuid4().hex}",
        critic_type="development-focus-mismatch",
        canonical_key=canonical_key,
        status=status,
        title="Active focus is not landing yet: Danish concise calibration",
        summary="Repeated correction still conflicts with the active focus.",
        rationale="Validation critic",
        source_kind="focus-mismatch",
        confidence="high",
        evidence_summary="critic evidence",
        support_summary="critic support",
        support_count=2,
        session_count=1,
        created_at=ts.isoformat(),
        updated_at=ts.isoformat(),
        status_reason="Validation critic status",
        run_id="test-run",
        session_id="test-session",
    )


def _insert_goal(db, *, canonical_key: str, status: str, minutes_ago: int = 0) -> None:
    ts = datetime.now(UTC) - timedelta(minutes=minutes_ago)
    db.upsert_runtime_goal_signal(
        goal_id=f"goal-{uuid4().hex}",
        goal_type="development-direction",
        canonical_key=canonical_key,
        status=status,
        title="Current direction: Danish concise calibration",
        summary="Current direction: Danish concise calibration",
        rationale="Validation goal",
        source_kind="critic-backed" if status == "blocked" else "focus-derived",
        confidence="high",
        evidence_summary="goal evidence",
        support_summary="goal support",
        support_count=2,
        session_count=1,
        created_at=ts.isoformat(),
        updated_at=ts.isoformat(),
        status_reason="Validation goal status",
        run_id="test-run",
        session_id="test-session",
    )


def _insert_reflection(
    db, *, canonical_key: str, status: str, signal_type: str, minutes_ago: int = 0
) -> None:
    ts = datetime.now(UTC) - timedelta(minutes=minutes_ago)
    title = (
        "Persistent reflection tension: Danish concise calibration"
        if signal_type == "persistent-tension"
        else "Slow integration thread: Danish concise calibration"
        if signal_type == "slow-integration"
        else "Settled reflection thread: Danish concise calibration"
    )
    db.upsert_runtime_reflection_signal(
        signal_id=f"reflection-{uuid4().hex}",
        signal_type=signal_type,
        canonical_key=canonical_key,
        status=status,
        title=title,
        summary=title,
        rationale="Validation reflection",
        source_kind="multi-signal-runtime-derivation",
        confidence="high",
        evidence_summary="reflection evidence",
        support_summary="reflection support",
        support_count=3,
        session_count=2,
        created_at=ts.isoformat(),
        updated_at=ts.isoformat(),
        status_reason="Validation reflection status",
        run_id="test-run",
        session_id="test-session",
    )


def _insert_temporal_recurrence(
    db, *, canonical_key: str, status: str, signal_type: str, minutes_ago: int = 0
) -> None:
    ts = datetime.now(UTC) - timedelta(minutes=minutes_ago)
    title = (
        "Recurring tension: Danish concise calibration"
        if signal_type == "recurring-tension"
        else "Recurring direction: Danish concise calibration"
    )
    db.upsert_runtime_temporal_recurrence_signal(
        signal_id=f"recurrence-{uuid4().hex}",
        signal_type=signal_type,
        canonical_key=canonical_key,
        status=status,
        title=title,
        summary=title,
        rationale="Validation temporal recurrence",
        source_kind="multi-signal-runtime-derivation",
        confidence="high",
        evidence_summary="recurrence evidence",
        support_summary="recurrence support",
        support_count=3,
        session_count=1,
        created_at=ts.isoformat(),
        updated_at=ts.isoformat(),
        status_reason="Validation temporal recurrence status",
        run_id="test-run",
        session_id="test-session",
    )


def _insert_open_loop(db, *, status: str, signal_type: str, canonical_key: str) -> None:
    now = datetime.now(UTC).isoformat()
    db.upsert_runtime_open_loop_signal(
        signal_id=f"open-loop-{uuid4().hex}",
        signal_type=signal_type,
        canonical_key=canonical_key,
        status=status,
        title=f"Open loop row: {signal_type}",
        summary=f"Open loop summary: {signal_type}",
        rationale="Validation open loop",
        source_kind="derived-runtime-open-loop",
        confidence="medium",
        evidence_summary="open loop evidence",
        support_summary="open loop support",
        support_count=2,
        session_count=1,
        created_at=now,
        updated_at=now,
        status_reason="Validation open loop status",
        run_id="test-run",
        session_id="test-session",
    )


def test_summary_counts_the_table_not_the_truncated_page(isolated_runtime) -> None:
    tracking = isolated_runtime.open_loop_tracking
    db = isolated_runtime.db
    for i in range(12):
        _insert_open_loop(db, status="open", signal_type=f"open-{i}", canonical_key=f"open:{i}")
    for i in range(3):
        _insert_open_loop(db, status="closed", signal_type=f"closed-{i}", canonical_key=f"closed:{i}")
    _insert_open_loop(db, status="superseded", signal_type="old", canonical_key="old:1")

    surface = tracking._build_runtime_open_loop_signal_surface_uncached(limit=8)

    assert len(surface["items"]) == 8
    assert surface["summary"]["open_count"] == 12
    assert surface["summary"]["closed_count"] == 3
    assert surface["summary"]["superseded_count"] == 1


def test_refresh_reaches_old_rows_beyond_the_newest_forty(isolated_runtime) -> None:
    tracking = isolated_runtime.open_loop_tracking
    db = isolated_runtime.db
    old = datetime.now(UTC) - timedelta(days=6)
    db.upsert_runtime_open_loop_signal(
        signal_id="old-beyond-page", signal_type="old", canonical_key="old:beyond-page",
        status="open", title="Old beyond page", summary="old", rationale="test",
        source_kind="test", confidence="high", evidence_summary="", support_summary="",
        support_count=1, session_count=1, created_at=old.isoformat(), updated_at=old.isoformat(),
        status_reason="", run_id="old-run", session_id="old-session",
    )
    for i in range(45):
        _insert_open_loop(db, status="open", signal_type=f"fresh-{i}", canonical_key=f"fresh:{i}")

    result = tracking.refresh_runtime_open_loop_signal_statuses()
    row = next(x for x in db.list_runtime_open_loop_signals(limit=100)
               if x["signal_id"] == "old-beyond-page")

    assert result["stale_marked"] == 1
    assert row["status"] == "stale"


def test_completed_source_run_does_not_close_loop_born_after_it(
    isolated_runtime,
) -> None:
    """Målt 5/11-2026: 51/51 lukkede loops var oprettet EFTER deres kilde-kørsel
    fik terminal status. Betingelsen «kørslen er completed» var derfor opfyldt
    ved fødslen, og loopet lukkede sig selv uden at nogen havde svaret på det.
    Kørslens udfald siger intet om loopets indhold — derfor lukker den ikke.

    Testen holder begge retninger: en completed kilde-kørsel må IKKE lukke
    loopet, og et loop der ikke er berørt inden for inaktivitetsvinduet skal
    stadig blive stale (den ægte terminale vej).
    """
    tracking = isolated_runtime.open_loop_tracking
    db = isolated_runtime.db
    with db.connect() as conn:
        for run_id, status in (("visible-done", "completed"),
                               ("visible-interrupted", "interrupted")):
            conn.execute(
                "INSERT INTO visible_runs "
                "(run_id, lane, provider, model, status, finished_at) "
                "VALUES (?, 'visible', 'test', 'test', ?, ?)",
                (run_id, status, datetime.now(UTC).isoformat()),
            )
    # _insert_open_loop sætter created_at = now, altså EFTER kørslens finished_at.
    # Det er præcis det mønster der blev målt i produktion.
    _insert_open_loop(db, status="open", signal_type="done",
                      canonical_key="open-loop:open-loop:visible-done")
    _insert_open_loop(db, status="open", signal_type="interrupted",
                      canonical_key="open-loop:open-loop:visible-interrupted")

    result = tracking.refresh_runtime_open_loop_signal_statuses()
    rows = {row["canonical_key"]: row for row in db.list_runtime_open_loop_signals(limit=20)}

    assert result["auto_closed"] == 0
    assert rows["open-loop:open-loop:visible-done"]["status"] == "open"
    assert rows["open-loop:open-loop:visible-interrupted"]["status"] == "open"
    # Ingen falsk begrundelse må kunne skrives på rækken.
    assert "completed successfully" not in str(
        rows["open-loop:open-loop:visible-done"]["status_reason"] or ""
    )


def test_untouched_loop_still_decays_to_stale(isolated_runtime) -> None:
    """Den ægte terminale vej: fravær af berøring, ikke kørslens udfald."""
    tracking = isolated_runtime.open_loop_tracking
    db = isolated_runtime.db
    old = datetime.now(UTC) - timedelta(days=6)
    db.upsert_runtime_open_loop_signal(
        signal_id="loop-never-touched", signal_type="touched",
        canonical_key="open-loop:open-loop:visible-old",
        status="open", title="Never touched", summary="old", rationale="test",
        source_kind="test", confidence="high", evidence_summary="",
        support_summary="", support_count=1, session_count=1,
        created_at=old.isoformat(), updated_at=old.isoformat(),
        status_reason="", run_id="old-run", session_id="old-session",
    )
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO visible_runs "
            "(run_id, lane, provider, model, status, finished_at) "
            "VALUES ('visible-old', 'visible', 'test', 'test', 'completed', ?)",
            (old.isoformat(),),
        )

    result = tracking.refresh_runtime_open_loop_signal_statuses()
    row = next(x for x in db.list_runtime_open_loop_signals(limit=20)
               if x["signal_id"] == "loop-never-touched")

    assert result["stale_marked"] == 1
    assert row["status"] == "stale"


def test_closed_loop_never_decays_back_to_stale(isolated_runtime) -> None:
    tracking = isolated_runtime.open_loop_tracking
    db = isolated_runtime.db
    old = datetime.now(UTC) - timedelta(days=20)
    db.upsert_runtime_open_loop_signal(
        signal_id="closed-stays-closed", signal_type="closed",
        canonical_key="open-loop:closed:durable", status="closed", title="Closed",
        summary="closed", rationale="test", source_kind="test", confidence="high",
        evidence_summary="", support_summary="", support_count=1, session_count=1,
        created_at=old.isoformat(), updated_at=old.isoformat(), status_reason="done",
        run_id="old-run", session_id="old-session",
    )

    tracking.refresh_runtime_open_loop_signal_statuses()
    row = next(x for x in db.list_runtime_open_loop_signals(limit=20)
               if x["signal_id"] == "closed-stays-closed")

    assert row["status"] == "closed"


def _insert_initiative_tension(
    db,
    *,
    canonical_key: str = "private-initiative-tension:retention-pull:reinforce-retain",
    title: str = "Private initiative tension support: Stabilize visible-work",
    support_summary: str = (
        "Derived from visible work plus bounded runtime support layers. | "
        "Stabilize visible-work (development-focus:runtime:visible-work:reinforce-retain) | "
        "identity thread visible-work | Preferred direction reinforce:retain"
    ),
) -> None:
    now = datetime.now(UTC).isoformat()
    db.upsert_runtime_private_initiative_tension_signal(
        signal_id=f"initiative-{uuid4().hex}",
        signal_type="private-initiative-tension",
        canonical_key=canonical_key,
        status="active",
        title=title,
        summary="Bounded initiative tension is still carrying directional pressure.",
        rationale="Validation initiative tension",
        source_kind="runtime-derived-support",
        confidence="medium",
        evidence_summary="initiative tension evidence",
        support_summary=support_summary,
        support_count=2,
        session_count=1,
        created_at=now,
        updated_at=now,
        status_reason="Bounded initiative tension remains active.",
        run_id="test-run",
        session_id="test-session",
    )


def _insert_regulation(
    db,
    *,
    canonical_key: str = "regulation-homeostasis:steady-support:visible-work",
    title: str = "Regulation support: visible work",
    support_summary: str = (
        "Derived only from bounded private-state runtime support. | "
        "grounding-mode=private-state+inner-visible-sharpening | "
        "Private state snapshot: visible work [private-state-snapshot:steady-support:visible-work]"
    ),
) -> None:
    now = datetime.now(UTC).isoformat()
    db.upsert_runtime_regulation_homeostasis_signal(
        signal_id=f"regulation-{uuid4().hex}",
        signal_type="regulation-homeostasis",
        canonical_key=canonical_key,
        status="active",
        title=title,
        summary="Bounded regulation support is holding a small state around visible work.",
        rationale="Validation regulation",
        source_kind="runtime-derived-support",
        confidence="medium",
        evidence_summary="regulation evidence",
        support_summary=support_summary,
        support_count=2,
        session_count=1,
        created_at=now,
        updated_at=now,
        status_reason="Bounded regulation support remains active.",
        run_id="test-run",
        session_id="test-session",
    )


def test_open_loop_surface_stays_empty_without_relevant_pressure(
    isolated_runtime,
) -> None:
    db = isolated_runtime.db
    tracking = isolated_runtime.open_loop_tracking

    _insert_focus(
        db,
        canonical_key="development-focus:communication:danish-concise-calibration",
        minutes_ago=5,
    )

    tracking.track_runtime_open_loop_signals_for_visible_turn(
        session_id="test-session",
        run_id="test-run",
    )
    surface = tracking.build_runtime_open_loop_signal_surface(limit=8)

    assert surface["active"] is False
    assert surface["items"] == []
    assert surface["summary"]["open_count"] == 0
    assert surface["summary"]["softening_count"] == 0
    assert surface["summary"]["closed_count"] == 0


def test_open_loop_surface_forms_live_pressure_loop_for_focus_goal_tension_and_regulation(
    isolated_runtime,
) -> None:
    db = isolated_runtime.db
    tracking = isolated_runtime.open_loop_tracking

    _insert_focus(
        db,
        canonical_key="development-focus:runtime:visible-work:reinforce-retain",
        minutes_ago=20,
    )
    _insert_goal(
        db,
        canonical_key="goal-signal:runtime-visible-work-reinforce-retain",
        status="active",
        minutes_ago=15,
    )
    _insert_initiative_tension(db)
    _insert_regulation(db)

    tracking.track_runtime_open_loop_signals_for_visible_turn(
        session_id="test-session",
        run_id="test-run",
    )
    surface = tracking.build_runtime_open_loop_signal_surface(limit=8)

    assert surface["active"] is True
    assert surface["summary"]["open_count"] == 1
    item = surface["items"][0]
    assert item["signal_type"] == "open-loop"
    assert item["status"] == "open"
    assert item["source_kind"] == "derived-runtime-open-loop"
    assert "bounded" in item["summary"].lower()
    assert "initiative tension" in item["summary"].lower()
    assert "without becoming planner authority" in item["rationale"].lower()


def test_open_loop_surface_does_not_turn_active_goal_into_loop_without_tension_and_regulation(
    isolated_runtime,
) -> None:
    db = isolated_runtime.db
    tracking = isolated_runtime.open_loop_tracking

    _insert_focus(
        db,
        canonical_key="development-focus:runtime:visible-work:reinforce-retain",
        minutes_ago=20,
    )
    _insert_goal(
        db,
        canonical_key="goal-signal:runtime-visible-work-reinforce-retain",
        status="active",
        minutes_ago=15,
    )

    tracking.track_runtime_open_loop_signals_for_visible_turn(
        session_id="test-session",
        run_id="test-run",
    )
    surface = tracking.build_runtime_open_loop_signal_surface(limit=8)

    assert surface["active"] is False
    assert surface["items"] == []
    assert surface["summary"]["open_count"] == 0


def test_open_loop_surface_forms_persistent_open_loop_for_clear_repeated_pressure(
    isolated_runtime,
) -> None:
    db = isolated_runtime.db
    tracking = isolated_runtime.open_loop_tracking

    _insert_focus(
        db,
        canonical_key="development-focus:communication:danish-concise-calibration",
        minutes_ago=30,
    )
    _insert_critic(
        db,
        canonical_key="reflective-critic:mismatch:development-focus:communication:danish-concise-calibration",
        status="active",
        minutes_ago=20,
    )
    _insert_goal(
        db,
        canonical_key="goal-signal:danish-concise-calibration",
        status="blocked",
        minutes_ago=15,
    )
    _insert_temporal_recurrence(
        db,
        canonical_key="temporal-recurrence:recurring-tension:danish-concise-calibration",
        status="active",
        signal_type="recurring-tension",
        minutes_ago=10,
    )

    tracking.track_runtime_open_loop_signals_for_visible_turn(
        session_id="test-session",
        run_id="test-run",
    )
    surface = tracking.build_runtime_open_loop_signal_surface(limit=8)

    assert surface["active"] is True
    assert surface["summary"]["open_count"] == 1
    assert surface["summary"]["current_status"] == "open"
    assert surface["summary"]["current_closure_confidence"] == "low"
    assert surface["items"][0]["signal_type"] == "persistent-open-loop"
    assert surface["items"][0]["status"] == "open"
    assert surface["items"][0]["closure_readiness"] == "low"
    assert surface["items"][0]["closure_confidence"] == "low"
    assert "blocked-goal pressure" in surface["items"][0]["closure_reason"]
    assert (
        surface["items"][0]["canonical_key"]
        == "open-loop:persistent-open-loop:danish-concise-calibration"
    )


def test_same_topic_in_two_runs_gives_one_row(isolated_runtime) -> None:
    """Samme emne i to kørsler skal give ÉN række, ikke to.

    Målt 4/11-2026: ``canonical_key`` bærer kørslens run_id (``_run_domain``), så
    opslaget i ``_upsert_signal`` aldrig matchede en tidligere række. Samme loop
    blev derfor registreret på ny hver tur. I den levende base gav det 8
    dublet-familier med 20 rækker, og nul rækker var nogensinde lukket gennem
    supersede — fordi supersede-mønstret indeholdt kørslens eget run_id.
    """
    db = isolated_runtime.db
    tracking = isolated_runtime.open_loop_tracking

    base = {
        "signal_type": "open-loop",
        "status": "open",
        "title": "Open loop: Development focus: Danish concise calibration",
        "summary": "A bounded loop around danish concise calibration is still unresolved.",
        "rationale": "Live pressure in the same domain.",
        "status_reason": "The bounded thread is still visibly unresolved.",
        "source_kind": "derived-runtime-open-loop",
        "confidence": "high",
        "evidence_summary": "focus evidence | critic evidence",
        "support_summary": "focus support",
        "support_count": 2,
        "session_count": 1,
    }

    for run in ("visible-run-one", "visible-run-two"):
        tracking._persist_open_loop_signals(
            signals=[{**base, "canonical_key": f"open-loop:open-loop:{run}"}],
            session_id="test-session",
            run_id=run,
        )

    rows = [
        row
        for row in db.list_runtime_open_loop_signals(limit=20)
        if str(row.get("status") or "") == "open"
    ]
    assert len(rows) == 1, [row.get("canonical_key") for row in rows]
    # Nøglen beholder sin domæne-form: emnet er identitet ved SKRIVNING, ikke en
    # erstatning for mødestedet som closure-governance læser tilbage.
    assert rows[0]["canonical_key"] == "open-loop:open-loop:visible-run-one"
    # Rækken er set igen i den anden kørsel, ikke dubleret.
    assert rows[0]["run_id"] == "visible-run-two"


def test_different_topics_stay_separate_rows(isolated_runtime) -> None:
    """Emne-nøglen må ikke smelte to forskellige undersøgelser sammen."""
    db = isolated_runtime.db
    tracking = isolated_runtime.open_loop_tracking

    base = {
        "signal_type": "open-loop",
        "status": "open",
        "summary": "A bounded loop is still unresolved.",
        "rationale": "Live pressure in the same domain.",
        "status_reason": "The bounded thread is still visibly unresolved.",
        "source_kind": "derived-runtime-open-loop",
        "confidence": "high",
        "evidence_summary": "focus evidence",
        "support_summary": "focus support",
        "support_count": 2,
        "session_count": 1,
    }

    tracking._persist_open_loop_signals(
        signals=[
            {
                **base,
                "canonical_key": "open-loop:open-loop:visible-run-one",
                "title": "Open loop: Kortlægger hvor origin stadig forbruges",
            }
        ],
        session_id="test-session",
        run_id="visible-run-one",
    )
    tracking._persist_open_loop_signals(
        signals=[
            {
                **base,
                "canonical_key": "open-loop:open-loop:visible-run-two",
                "title": "Open loop: Kører kontrafaktisk eksperiment gennem gate-kæden",
            }
        ],
        session_id="test-session",
        run_id="visible-run-two",
    )

    rows = [
        row
        for row in db.list_runtime_open_loop_signals(limit=20)
        if str(row.get("status") or "") == "open"
    ]
    assert len(rows) == 2, [row.get("title") for row in rows]


def test_open_loop_surface_forms_softening_loop_for_easing_domain(
    isolated_runtime,
) -> None:
    db = isolated_runtime.db
    tracking = isolated_runtime.open_loop_tracking

    _insert_focus(
        db,
        canonical_key="development-focus:communication:danish-concise-calibration",
        minutes_ago=30,
    )
    _insert_goal(
        db,
        canonical_key="goal-signal:danish-concise-calibration",
        status="active",
        minutes_ago=20,
    )
    _insert_reflection(
        db,
        canonical_key="reflection-signal:slow-integration:danish-concise-calibration",
        status="integrating",
        signal_type="slow-integration",
        minutes_ago=10,
    )

    tracking.track_runtime_open_loop_signals_for_visible_turn(
        session_id="test-session",
        run_id="test-run",
    )
    surface = tracking.build_runtime_open_loop_signal_surface(limit=8)

    assert surface["active"] is True
    assert surface["summary"]["open_count"] == 0
    assert surface["summary"]["softening_count"] == 1
    assert surface["items"][0]["signal_type"] == "softening-loop"
    assert surface["items"][0]["status"] == "softening"


def test_open_loop_surface_forms_closed_status_only_in_conservative_case(
    isolated_runtime,
) -> None:
    db = isolated_runtime.db
    tracking = isolated_runtime.open_loop_tracking

    _insert_goal(
        db,
        canonical_key="goal-signal:danish-concise-calibration",
        status="completed",
        minutes_ago=20,
    )
    _insert_reflection(
        db,
        canonical_key="reflection-signal:settled-thread:danish-concise-calibration",
        status="settled",
        signal_type="settled-thread",
        minutes_ago=10,
    )
    _insert_temporal_recurrence(
        db,
        canonical_key="temporal-recurrence:recurring-direction:danish-concise-calibration",
        status="softening",
        signal_type="recurring-direction",
        minutes_ago=5,
    )

    tracking.track_runtime_open_loop_signals_for_visible_turn(
        session_id="test-session",
        run_id="test-run",
    )
    surface = tracking.build_runtime_open_loop_signal_surface(limit=8)

    assert surface["active"] is True
    assert surface["summary"]["closed_count"] == 1
    assert surface["items"][0]["status"] == "closed"
    assert surface["items"][0]["signal_type"] == "softening-loop"
    assert surface["summary"]["current_status"] == "closed"
    assert surface["summary"]["ready_count"] == 1
    assert surface["summary"]["current_closure_confidence"] == "high"
    assert surface["items"][0]["closure_readiness"] == "high"
    assert surface["items"][0]["closure_confidence"] == "high"
    assert "conservatively closed" in surface["items"][0]["closure_reason"]


def test_open_loop_surface_can_raise_closure_confidence_without_auto_closing_loop(
    isolated_runtime,
) -> None:
    db = isolated_runtime.db
    tracking = isolated_runtime.open_loop_tracking

    _insert_focus(
        db,
        canonical_key="development-focus:communication:danish-concise-calibration",
        minutes_ago=30,
    )
    _insert_goal(
        db,
        canonical_key="goal-signal:danish-concise-calibration",
        status="active",
        minutes_ago=20,
    )
    _insert_reflection(
        db,
        canonical_key="reflection-signal:settled-thread:danish-concise-calibration",
        status="settled",
        signal_type="settled-thread",
        minutes_ago=10,
    )
    _insert_temporal_recurrence(
        db,
        canonical_key="temporal-recurrence:recurring-direction:danish-concise-calibration",
        status="softening",
        signal_type="recurring-direction",
        minutes_ago=5,
    )

    tracking.track_runtime_open_loop_signals_for_visible_turn(
        session_id="test-session",
        run_id="test-run",
    )
    surface = tracking.build_runtime_open_loop_signal_surface(limit=8)

    assert surface["active"] is True
    assert surface["summary"]["softening_count"] == 1
    assert surface["summary"]["closed_count"] == 0
    assert surface["summary"]["ready_count"] == 1
    assert surface["summary"]["current_status"] == "softening"
    assert surface["summary"]["current_closure_confidence"] == "high"
    assert surface["items"][0]["status"] == "softening"
    assert surface["items"][0]["closure_readiness"] == "high"
    assert surface["items"][0]["closure_confidence"] == "high"
    assert "likely closure readiness" in surface["items"][0]["closure_reason"]


def test_open_loop_surface_and_mc_shapes_remain_bounded(isolated_runtime) -> None:
    db = isolated_runtime.db
    tracking = isolated_runtime.open_loop_tracking
    mission_control = isolated_runtime.mission_control

    _insert_open_loop(
        db,
        status="open",
        signal_type="persistent-open-loop",
        canonical_key="open-loop:persistent-open-loop:danish-concise-calibration",
    )
    _insert_open_loop(
        db,
        status="softening",
        signal_type="softening-loop",
        canonical_key="open-loop:softening-loop:workspace-boundary",
    )
    _insert_open_loop(
        db,
        status="closed",
        signal_type="softening-loop",
        canonical_key="open-loop:softening-loop:runtime-lane",
    )
    _insert_open_loop(
        db,
        status="stale",
        signal_type="open-loop",
        canonical_key="open-loop:open-loop:old-thread",
    )
    _insert_open_loop(
        db,
        status="superseded",
        signal_type="open-loop",
        canonical_key="open-loop:open-loop:older-thread",
    )

    surface = tracking.build_runtime_open_loop_signal_surface(limit=8)
    jarvis = mission_control.mc_jarvis()
    runtime = mission_control.mc_runtime()
    mc_shape = jarvis["development"]["open_loop_signals"]
    runtime_shape = runtime["runtime_open_loop_signals"]

    assert {
        "open_count",
        "softening_count",
        "closed_count",
        "stale_count",
        "superseded_count",
        "ready_count",
        "current_signal",
        "current_status",
        "current_closure_confidence",
    }.issubset(surface["summary"].keys())
    assert {
        "signal_id",
        "signal_type",
        "canonical_key",
        "status",
        "title",
        "summary",
        "confidence",
        "updated_at",
        "closure_readiness",
        "closure_confidence",
        "closure_reason",
    }.issubset(surface["items"][0].keys())
    assert surface["summary"]["open_count"] == 1
    assert surface["summary"]["softening_count"] == 1
    assert surface["summary"]["closed_count"] == 1
    assert surface["summary"]["stale_count"] == 1
    assert surface["summary"]["superseded_count"] == 1
    assert surface["summary"]["ready_count"] == 1
    assert mc_shape["summary"]["current_status"] in {"open", "softening", "closed"}
    assert runtime_shape["summary"]["current_status"] in {"open", "softening", "closed"}
    assert "current_closure_confidence" in mc_shape["summary"]
    assert "current_closure_confidence" in runtime_shape["summary"]


def test_open_loop_creation_readiness_none_when_no_signals(
    isolated_runtime,
) -> None:
    from core.services.open_loop_signal_tracking import (
        get_open_loop_creation_readiness,
    )

    readiness = get_open_loop_creation_readiness()

    assert readiness["readiness"] in {"none", "emerging", "partial", "ready"}
    assert readiness["confidence"] in {"none", "low", "medium", "high"}
    assert readiness["alignment_count"] >= 0
    assert readiness["threshold"] == 2
    assert readiness["authority"] == "non-authoritative"
    assert readiness["layer_role"] == "runtime-support"
    assert isinstance(readiness["aligned_signals"], list)


def test_open_loop_creation_readiness_surface_included(
    isolated_runtime,
) -> None:
    from core.services.open_loop_signal_tracking import (
        build_runtime_open_loop_signal_surface,
    )

    surface = build_runtime_open_loop_signal_surface(limit=8)

    assert "creation_readiness" in surface["summary"]
    readiness = surface["summary"]["creation_readiness"]
    assert "readiness" in readiness
    assert "confidence" in readiness
    assert "aligned_signals" in readiness
    assert "alignment_count" in readiness


def test_open_loop_materialization_only_at_ready_threshold(
    isolated_runtime,
) -> None:
    from core.services.open_loop_signal_tracking import (
        _materialize_from_creation_readiness,
    )

    readiness_none = {
        "readiness": "none",
        "aligned_signals": [],
        "alignment_count": 0,
    }
    result_none = _materialize_from_creation_readiness(
        readiness=readiness_none,
        existing_domain_keys=set(),
    )
    assert result_none is None

    readiness_partial = {
        "readiness": "partial",
        "aligned_signals": ["initiative-tension", "autonomy-pressure"],
        "alignment_count": 2,
    }
    result_partial = _materialize_from_creation_readiness(
        readiness=readiness_partial,
        existing_domain_keys=set(),
    )
    assert result_partial is None

    readiness_emerging = {
        "readiness": "emerging",
        "aligned_signals": ["initiative-tension"],
        "alignment_count": 1,
    }
    result_emerging = _materialize_from_creation_readiness(
        readiness=readiness_emerging,
        existing_domain_keys=set(),
    )
    assert result_emerging is None


def test_open_loop_materialization_guards_against_duplicates(
    isolated_runtime,
) -> None:
    from core.services.open_loop_signal_tracking import (
        _materialize_from_creation_readiness,
    )

    readiness_ready = {
        "readiness": "ready",
        "aligned_signals": [
            "initiative-tension",
            "autonomy-pressure",
            "proactive-loop",
        ],
        "alignment_count": 3,
    }

    result_first = _materialize_from_creation_readiness(
        readiness=readiness_ready,
        existing_domain_keys=set(),
    )
    assert result_first is not None

    result_duplicate = _materialize_from_creation_readiness(
        readiness=readiness_ready,
        existing_domain_keys={result_first.get("domain_key", "")},
    )
    assert result_duplicate is None


def test_open_loop_closure_maturation_candidates(
    isolated_runtime,
) -> None:
    from core.services.open_loop_signal_tracking import (
        _extract_closure_maturation_candidates,
    )

    candidates = _extract_closure_maturation_candidates(
        snapshots={},
        existing_domain_keys=set(),
    )
    assert isinstance(candidates, list)


def test_extract_open_loop_candidates_ready_readiness_does_not_raise(
    isolated_runtime, monkeypatch
) -> None:
    """Regression: line 520 built ``{snapshots.keys()}`` (a set wrapping an
    unhashable ``dict_keys``) instead of ``set(snapshots.keys())``. The existing
    materialization tests call ``_materialize_from_creation_readiness`` directly
    with a real set, so they never hit the call site. Drive it through
    ``_extract_open_loop_candidates`` with a ready readiness to guard the fix."""
    from core.services import open_loop_signal_tracking as mod

    monkeypatch.setattr(
        mod,
        "get_open_loop_creation_readiness",
        lambda: {
            "readiness": "ready",
            "aligned_signals": [
                "initiative-tension",
                "autonomy-pressure",
                "proactive-loop",
            ],
            "alignment_count": 3,
        },
    )

    # Must not raise TypeError: unhashable type: 'dict_keys'.
    candidates = mod._extract_open_loop_candidates()
    assert isinstance(candidates, list)


def test_per_turn_loop_keeps_run_id_as_source_run_id_not_as_identity(
    isolated_runtime,
) -> None:
    tracking = isolated_runtime.open_loop_tracking
    db = isolated_runtime.db
    signal = {
        "signal_type": "open-loop",
        "canonical_key": "open-loop:open-loop:visible-first",
        "title": "Open loop: something",
        "summary": "s",
    }

    tracking._persist_open_loop_signals(signals=[signal], session_id="s", run_id="visible-first")
    # Samme emne i en senere kørsel: samme række, source_run_id bliver.
    tracking._persist_open_loop_signals(
        signals=[{**signal, "canonical_key": "open-loop:open-loop:visible-second"}],
        session_id="s", run_id="visible-second",
    )

    rows = db.list_runtime_open_loop_signals(limit=10)
    assert len(rows) == 1
    assert rows[0]["thread_id"]
    assert rows[0]["run_id"] == "visible-second"
    assert rows[0]["source_run_id"] == "visible-first"


# ---------------------------------------------------------------------------
# Titel-formulering — maalt 3/12-2026 mod de levende data
# ---------------------------------------------------------------------------


def test_loop_title_strips_a_label_that_is_already_in_the_subject() -> None:
    """Traaden arvede sin titel fra en open-loop-raekke og fik praefikset ovenpaa.

    Maalt i `runtime_open_loop_signals`: én titel lød «Open loop: Open loop: Har
    maalt processtart …». Indpakkeren laeste ikke sit eget indhold.
    """
    from core.services.open_loop_signal_tracking import _loop_title

    title = _loop_title(
        label="Open loop", subject="Open loop: Har målt processtart og kadence"
    )
    assert title == "Open loop: Har målt processtart og kadence"
    assert title.count("Open loop:") == 1


def test_loop_title_strips_repeated_labels_from_every_kind() -> None:
    from core.services.open_loop_signal_tracking import _loop_title

    assert (
        _loop_title(
            label="Closed loop",
            subject="Open loop: Softening loop: Resthullet er delvist lukket",
        )
        == "Closed loop: Resthullet er delvist lukket"
    )


def test_loop_title_removes_truncation_mark_and_cuts_at_a_clause() -> None:
    """Kilden er en baerings-titel der allerede er klippet med «…»."""
    from core.services.open_loop_signal_tracking import _loop_title

    title = _loop_title(
        label="Open loop",
        subject=(
            "Resthullet er delvist lukket — referencen i commit-trailere og "
            "DB-record gør sletning sværere at skjule, men ikke umulig for en …"
        ),
    )
    assert "…" not in title
    assert not title.rstrip().endswith("—")
    assert len(title) <= len("Open loop: ") + 88


def test_loop_title_cuts_a_long_subject_at_a_word_boundary() -> None:
    from core.services.open_loop_signal_tracking import _loop_title

    title = _loop_title(
        label="Open loop",
        subject="ord " * 60,
    )
    assert len(title) <= len("Open loop: ") + 88
    assert not title.endswith(" ")
    assert "  " not in title


def test_loop_title_falls_back_to_the_domain_when_the_subject_is_empty() -> None:
    """Et tomt emne maa ikke give en titel der kun er et praefiks."""
    from core.services.open_loop_signal_tracking import _loop_title

    assert _loop_title(label="Open loop", subject="   ", domain_key="visible-run-abc") == (
        "Open loop: Visible run abc"
    )
    assert _loop_title(label="Open loop", subject="Open loop:") == "Open loop: Open loop"


def test_mid_sentence_lowercases_only_the_first_letter() -> None:
    """`str.lower()` paa hele emnet oedelagde egennavne i summary-feltet."""
    from core.services.open_loop_signal_tracking import _as_mid_sentence

    assert _as_mid_sentence("Resthullet er delvist lukket") == "resthullet er delvist lukket"
    assert _as_mid_sentence("DB-record og GPT-analyse") == "dB-record og GPT-analyse"


def test_loop_title_is_a_statement_not_a_question() -> None:
    """Titlen skal vaere et emne — ikke et spoergsmaal og ikke et handlingspaabud."""
    from core.services.open_loop_signal_tracking import _loop_title

    title = _loop_title(label="Open loop", subject="Skal hente Sonnets branch")
    assert not title.endswith("?")
