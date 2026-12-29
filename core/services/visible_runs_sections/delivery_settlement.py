"""Cancel-prefix persistence and terminal delivery settlement for visible runs.

Keeps cancellation and delivery error settlement in one shared module so every
exit path of ``_stream_visible_run`` preserves streamed work blocks and
committed delivery prefixes without replaying deltas or overwriting work with
an interruption apology.
"""
from __future__ import annotations

import logging
from typing import AsyncIterator

logger = logging.getLogger(__name__)

#: The delivery reason of a turn that never called a tool. Such a turn does not pass ``afgoer_segment_udfald``.
TEXT_ONLY_REASON = "first-pass-work-closed"


def persist_cancelled_prefix(
    run,
    *,
    turn,
    outcome_state,
    cancel_reason: str,
    fallback_text: str = "",
    update_first_pass_trace: bool = False,
) -> str:
    """Persist already-streamed prefix + turn blocks on cancel before returning.

    Only falls back to ``"Generation cancelled."`` when no visible text or
    blocks were produced before cancellation. Marks ``outcome_state`` as
    finalized ``"cancelled"`` so ``finally`` never downgrades to
    ``interrupted`` or overwrites the prefix with ``INTERRUPTION_NOTICE``.
    """
    from core.services import visible_runs as vr

    if update_first_pass_trace:
        vr._update_visible_execution_trace(
            run,
            {
                "provider_first_pass_status": "cancelled",
                "provider_error_summary": cancel_reason,
            },
        )
    blocks = turn.build_blocks(fallback_text) or None
    persisted_text = str(getattr(turn, "delivery_text", "") or "")
    if not persisted_text and blocks:
        persisted_text = "".join(
            str(b.get("text") or "")
            for b in blocks
            if isinstance(b, dict) and b.get("type") == "text"
        ).strip()
    if not persisted_text:
        persisted_text = str(fallback_text or "").strip()

    try:
        if persisted_text or blocks:
            vr._persist_session_assistant_message(
                run,
                persisted_text or "Generation cancelled.",
                blocks=blocks,
            )
        else:
            vr._persist_session_assistant_message(run, "Generation cancelled.")
    except Exception as exc:
        vr._observe_persist_failed(run, exc)

    outcome_state.mark("cancelled", error=cancel_reason)
    vr.set_last_visible_run_outcome(
        run,
        status="cancelled",
        error=cancel_reason,
        text_preview=persisted_text[:140] if persisted_text else "",
    )
    return persisted_text


async def stream_terminal_delivery(
    run,
    *,
    turn,
    outcome_state,
    controller,
    work_text: str,
    reason: str,
    base_messages: list[dict] | None = None,
    exchanges: list | None = None,
    tool_scope: str = "",
    provider: str | None = None,
    model: str | None = None,
    empty_fallback: str = "",
) -> AsyncIterator[str]:
    """Run ``complete_delivery`` and settle failure/cancel without replaying text.

    On delivery completion: ``turn.delivery_status == 'completed'`` and
    ``turn.delivery_text`` holds the canonical final answer.
    On non-terminal decline (shutdown / unfinished intent): ``outcome_state``
    is marked ``'recovering'`` (or ``'failed'``) without emitting
    ``delivery_committed`` or terminal deltas.
    On delivery transport/protocol failure or cancellation: persists the
    already-streamed prefix + blocks, marks ``outcome_state`` terminal
    (``'failed'`` / ``'cancelled'``), emits the terminal SSE frames with
    ``partial_text=""`` (no replay), and returns.
    """
    from core.services import visible_runs as vr
    from core.services.visible_delivery import complete_delivery
    from core.services.visible_model_types import VisibleModelStreamCancelled

    try:
        async for frame in complete_delivery(
            run,
            turn=turn,
            outcome=outcome_state,
            controller=controller,
            work_text=work_text,
            reason=reason,
            empty_fallback=empty_fallback,
            base_messages=base_messages,
            exchanges=exchanges,
            tool_scope=tool_scope,
            provider=provider,
            model=model,
        ):
            yield frame
        if reason == TEXT_ONLY_REASON and outcome_state.status == "completed" and turn.delivery_status == "completed":
            from core.services.task_continuation import consider_text_only_wave
            consider_text_only_wave(run_id=run.run_id, session_id=run.session_id or "")
    except VisibleModelStreamCancelled:
        cancel_reason = (
            "user-cancelled"
            if vr._visible_run_cancelled(run.run_id)
            else "client-disconnect"
        )
        persist_cancelled_prefix(
            run,
            turn=turn,
            outcome_state=outcome_state,
            cancel_reason=cancel_reason,
            fallback_text=work_text,
        )
        for chunk in vr._cancel_visible_run(run):
            yield chunk
        return
    except Exception as exc:
        stage_error = f"delivery-failed: {exc}"
        blocks = turn.build_blocks(turn.delivery_text or work_text) or None
        persisted_text = str(getattr(turn, "delivery_text", "") or "")
        if not persisted_text and blocks:
            persisted_text = "".join(
                str(b.get("text") or "")
                for b in blocks
                if isinstance(b, dict) and b.get("type") == "text"
            ).strip()
        if not persisted_text:
            persisted_text = str(work_text or "").strip()
        try:
            if persisted_text or blocks:
                vr._persist_session_assistant_message(
                    run,
                    persisted_text,
                    blocks=blocks,
                )
        except Exception as persist_exc:
            vr._observe_persist_failed(run, persist_exc)
        outcome_state.mark("failed", error=stage_error)
        vr.set_last_visible_run_outcome(
            run,
            status="failed",
            error=stage_error,
            text_preview=persisted_text[:140] if persisted_text else "",
        )
        for chunk in vr._fail_visible_run(run, stage_error, partial_text=""):
            yield chunk
        return


def book_run_cost_before_exit(
    run,
    *,
    input_tokens: int,
    output_tokens: int,
    cache_hit_tokens: int,
    cache_miss_tokens: int,
) -> bool:
    """Bogfør et runs token-forbrug FØR en tidlig exit fra den agentiske gren.

    (7/12-2026, review R10) Efter agentisk arbejde kører en terminal levering. Fejler
    eller annulleres den, afslutter grenen med ``return`` FØR den almindelige
    bogføring (``bogfoer_koerslens_omkostning``) — og ``finally`` bogfører ikke
    omkostning. Arbejdets tokens blev dermed aldrig skrevet i hovedbogen, selv om
    udbyderen havde afregnet dem.

    Spejler den almindelige agentiske bogføring: kun tokens, ``cost_usd`` udelades
    med vilje (``bogfoer_koerslens_omkostning`` forklarer hvorfor — rundernes rækker
    bærer beløbet, og en pris her ville tælle dobbelt). Fejler bogføringen, må den
    ikke vælte afslutningen: den logges, og ``False`` returneres.
    """
    try:
        from core.services.visible_run_cost import bogfoer_koerslens_omkostning

        bogfoer_koerslens_omkostning(
            run,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cache_hit_tokens=cache_hit_tokens,
            cache_miss_tokens=cache_miss_tokens,
        )
        return True
    except Exception:
        logger.warning("kunne ikke bogfoere omkostning foer tidlig exit for %s",
                       getattr(run, "run_id", "?"), exc_info=True)
        return False
