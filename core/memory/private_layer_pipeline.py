from __future__ import annotations

from core.memory.private_growth_note import build_private_growth_note_payload
from core.memory.private_inner_note import build_private_inner_note_payload
from core.memory.private_development_state import build_private_development_state_payload
from core.memory.private_reflective_selection import (
    build_private_reflective_selection_payload,
)
from core.memory.private_state import build_private_state_payload
from core.memory.private_temporal_promotion_signal import (
    build_private_temporal_promotion_signal_payload,
)
from core.memory.private_promotion_decision import build_private_promotion_decision_payload
from core.memory.private_retained_memory_record import (
    build_private_retained_memory_record_payload,
)
from core.memory.protected_inner_voice import build_protected_inner_voice_payload
from core.memory.private_self_model import build_private_self_model_payload
from core.memory.inner_llm_enrichment import enrich_private_layers_async
# Erklæret batching-partition for denne producent: Jarvis' egne private
# terminal-lag (én principal, ét scope i dag). En fremtidig producent med
# et andet principal/workspace/privacy-scope skal erklære sin EGEN
# partition — partitioner blandes aldrig i samme batch-kald, og uden
# erklæret partition batches der slet ikke (fail-closed enkeltkald).
_ENRICHMENT_PARTITION = "private_terminal_layers"

from core.runtime.db import (
    record_private_state,
    record_private_development_state,
    record_private_growth_note,
    record_private_inner_note,
    record_private_reflective_selection,
    record_private_self_model,
    record_private_temporal_promotion_signal,
    record_private_promotion_decision,
    record_private_retained_memory_record,
    record_protected_inner_voice,
)


def write_private_terminal_layers(
    *,
    run_id: str,
    work_id: str,
    status: str,
    started_at: str | None,
    finished_at: str,
    user_message_preview: str | None,
    work_preview: str | None,
    capability_id: str | None,
) -> None:
    private_inner_note = build_private_inner_note_payload(
        run_id=run_id,
        work_id=work_id,
        status=status,
        user_message_preview=user_message_preview,
        work_preview=work_preview,
        capability_id=capability_id,
        created_at=started_at or finished_at,
    )
    private_growth_note = build_private_growth_note_payload(
        run_id=run_id,
        work_id=work_id,
        status=status,
        work_preview=work_preview,
        private_inner_note=private_inner_note,
        created_at=started_at or finished_at,
    )
    private_self_model = build_private_self_model_payload(
        run_id=run_id,
        private_inner_note=private_inner_note,
        private_growth_note=private_growth_note,
        created_at=started_at or finished_at,
        updated_at=finished_at,
    )
    private_reflective_selection = build_private_reflective_selection_payload(
        run_id=run_id,
        work_id=work_id,
        private_growth_note=private_growth_note,
        private_self_model=private_self_model,
        created_at=finished_at,
    )
    private_development_state = build_private_development_state_payload(
        private_growth_note=private_growth_note,
        private_self_model=private_self_model,
        private_reflective_selection=private_reflective_selection,
        created_at=started_at or finished_at,
        updated_at=finished_at,
    )
    private_state = build_private_state_payload(
        private_inner_note=private_inner_note,
        private_growth_note=private_growth_note,
        private_self_model=private_self_model,
        private_reflective_selection=private_reflective_selection,
        private_development_state=private_development_state,
        created_at=started_at or finished_at,
        updated_at=finished_at,
    )
    protected_inner_voice = build_protected_inner_voice_payload(
        run_id=run_id,
        work_id=work_id,
        private_state=private_state,
        private_self_model=private_self_model,
        private_development_state=private_development_state,
        private_reflective_selection=private_reflective_selection,
        created_at=finished_at,
    )
    private_temporal_promotion_signal = build_private_temporal_promotion_signal_payload(
        run_id=run_id,
        work_id=work_id,
        private_state=private_state,
        private_reflective_selection=private_reflective_selection,
        private_development_state=private_development_state,
        protected_inner_voice=protected_inner_voice,
        created_at=finished_at,
    )
    private_promotion_decision = build_private_promotion_decision_payload(
        run_id=run_id,
        work_id=work_id,
        private_temporal_promotion_signal=private_temporal_promotion_signal,
        private_development_state=private_development_state,
        private_growth_note=private_growth_note,
        created_at=finished_at,
    )
    private_retained_memory_record = build_private_retained_memory_record_payload(
        run_id=run_id,
        work_id=work_id,
        private_promotion_decision=private_promotion_decision,
        private_development_state=private_development_state,
        private_growth_note=private_growth_note,
        private_self_model=private_self_model,
        created_at=finished_at,
    )

    record_private_inner_note(**private_inner_note)
    record_private_growth_note(**private_growth_note)
    record_private_self_model(**private_self_model)
    record_private_reflective_selection(**private_reflective_selection)
    record_private_development_state(**private_development_state)
    record_private_state(**private_state)
    record_protected_inner_voice(**protected_inner_voice)
    record_private_temporal_promotion_signal(**private_temporal_promotion_signal)
    # 2026-09-04 (memory repair, R3): persistér KUN promotions med substans.
    # 16.497 "promote"-beslutninger var skabelonen "I should keep carrying what
    # helped around hmm" — og det var hvad prompten fik som retained memory.
    if _promotion_has_substance(private_promotion_decision, private_retained_memory_record):
        record_private_promotion_decision(**private_promotion_decision)
        record_private_retained_memory_record(**private_retained_memory_record)

    # --- async LLM enrichment (fire-and-forget) ---
    enrich_private_layers_async(
        run_id=run_id,
        inner_note_payload=private_inner_note,
        growth_note_payload=private_growth_note,
        inner_voice_payload=protected_inner_voice,
        recent_chat_context=_extract_recent_chat(user_message_preview, work_preview),
        partition=_ENRICHMENT_PARTITION,
    )


def _promotion_has_substance(
    private_promotion_decision: dict[str, object],
    private_retained_memory_record: dict[str, object],
) -> bool:
    from core.memory.promotion_substance import has_substance

    target = str(private_promotion_decision.get("promotion_target") or "")
    value = str(private_retained_memory_record.get("retained_value") or "")
    return has_substance(target) and has_substance(value)


def _extract_recent_chat(
    user_message_preview: str | None, work_preview: str | None
) -> str:
    """Build bounded chat context string from available previews."""
    parts: list[str] = []
    if user_message_preview:
        parts.append(f"User: {user_message_preview[:300]}")
    if work_preview:
        parts.append(f"Assistant: {work_preview[:300]}")
    return "\n".join(parts) if parts else ""
