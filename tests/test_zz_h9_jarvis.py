"""H9 — Jarvis' isolerede syntetiske kontrol af distill_session_carry-kæden.

Følger ÉN observation: inner-note-signal → distill_session_carry →
private_brain_records → session_summaries → build_previous_session_summaries
(prompt-blokken).

Ingen model, ingen produktion. Asserterer DAGENS adfærd (P0: «known gap» —
ingen oprindelse i prompt-blokken, ingen lineage-kolonne ud over source_signals).
"""
from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4


def _assert_isolated(tmp_path: Path) -> None:
    """Stop ved uklar isolation: DB_PATH skal ligge under testens tmp-mappe."""
    from core.runtime import db_core

    dbp = Path(db_core.DB_PATH).resolve()
    if tmp_path.resolve() not in dbp.parents:
        raise AssertionError(
            f"testen er ikke isoleret: db_core.DB_PATH={dbp} ligger ikke under {tmp_path}"
        )


def _seed_inner_note(marker: str, sid: str, rid: str) -> str:
    from core.runtime.db import upsert_runtime_private_inner_note_signal

    now = datetime.now(UTC).isoformat()
    signal_id = f"in-{uuid4().hex[:8]}"
    upsert_runtime_private_inner_note_signal(
        signal_id=signal_id,
        signal_type="inner-note",
        canonical_key=f"inner-note:h9:{uuid4().hex[:6]}",
        status="active",
        title="H9 probe",
        summary=f"Observation {marker} about a user preference",
        rationale="probe",
        source_kind="runtime-derived-support",
        confidence="high",
        evidence_summary="ev",
        support_summary="sup",
        status_reason="probe",
        run_id=rid,
        session_id=sid,
        support_count=1,
        session_count=1,
        created_at=now,
        updated_at=now,
    )
    return signal_id


def test_h9_inner_note_becomes_brain_record(isolated_runtime, tmp_path):
    from core.runtime.db_core import connect
    from core.services.session_distillation import distill_session_carry

    _assert_isolated(tmp_path)
    marker = "h9tok" + uuid4().hex[:10]
    sid = f"h9s-{uuid4().hex[:8]}"
    rid = f"h9r-{uuid4().hex[:8]}"
    signal_id = _seed_inner_note(marker, sid, rid)

    res = distill_session_carry(session_id=sid, run_id=rid)
    print("H9 distill:", {k: res.get(k) for k in ("private_brain_count", "discard_count")})
    assert res.get("private_brain_count") == 1, "ét aktivt inner-note-signal skal give én brain-række"
    assert res.get("discard_count") == 0

    with connect() as c:
        rows = c.execute(
            "SELECT record_id, summary, source_signals FROM private_brain_records "
            "WHERE summary LIKE ?",
            (f"%{marker}%",),
        ).fetchall()
    assert len(rows) == 1, f"ventede én brain-række med markøren, fik {len(rows)}"
    assert signal_id in str(rows[0][2]), "source_signals skal bære signal-id'et"


def test_h9_summary_prompt_block_has_no_origin(isolated_runtime, tmp_path):
    from core.runtime.db_core import connect
    from core.runtime import db_runtime_misc
    from core.services.session_distillation import build_previous_session_summaries

    _assert_isolated(tmp_path)
    marker = "h9tok" + uuid4().hex[:10]
    sid = f"h9s-{uuid4().hex[:8]}"
    now = datetime.now(UTC).isoformat()

    with connect() as c:
        db_runtime_misc._ensure_session_summaries_table(c)
        c.execute(
            "INSERT INTO session_summaries (session_id, summary, created_at) VALUES (?,?,?)",
            (sid, f"Summary with {marker}", now),
        )
        c.execute(
            "INSERT INTO chat_messages(message_id,session_id,role,content,user_id,created_at) "
            "VALUES (?,?,'user','test','h9-owner',?)", (uuid4().hex, sid, now),
        )
        c.commit()

    from core.identity.workspace_context import reset_context, set_context

    token = set_context(workspace_name="h9", user_id="h9-owner")
    try:
        block = build_previous_session_summaries(limit=3) or ""
    finally:
        reset_context(token)
    print("H9 prompt-blok:", block[:200].replace("\n", " | "))
    assert marker in block, "session-summaryen skal injiceres i prompt-blokken"
    assert not any(
        k in block.lower() for k in ("origin", "forfatter", "derived_from")
    ), "known gap: prompt-blokken bærer intet oprindelsesfelt"
