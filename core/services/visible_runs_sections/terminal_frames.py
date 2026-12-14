"""Terminale SSE-frames for et synligt run: fejlet og annulleret.

Udskilt fra ``visible_runs.py`` (Boy Scout-reglen: filen er over 2000 linjer, og
R10-rettelsen roerer logik i samme omraade). Alle afhaengigheder slaas op paa
``visible_runs`` ved KALD (``vr.<navn>``), ikke ved import — saa en test der
patcher ``visible_runs._sse`` eller ``_set_orb_phase`` stadig rammer, og der ikke
opstaar en importcyklus. ``visible_runs`` re-eksporterer begge navne.
"""
from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, AsyncIterator

if TYPE_CHECKING:
    from core.services.visible_runs import VisibleRun


def _fail_visible_run(
    run: VisibleRun,
    error_message: str,
    *,
    partial_text: str = "",
) -> AsyncIterator[str]:
    from core.services import visible_runs as vr

    controller = vr.get_visible_run_controller(run.run_id)
    finished_at = datetime.now(UTC).isoformat()
    bounded_error = vr._bounded_error(error_message)
    interruption = vr._classify_visible_run_interruption(
        (
            (vr.get_last_visible_execution_trace() or {}).get("provider_error_summary")
            or bounded_error
        )
    )
    vr._update_visible_execution_trace(
        run,
        {
            "final_status": "failed",
            "provider_error_summary": (
                vr.get_last_visible_execution_trace() or {}
            ).get("provider_error_summary")
            or bounded_error,
        },
    )
    vr._set_orb_phase("idle")
    yield vr._sse("trace", vr._visible_trace_payload(run))
    # If we have accumulated partial text that the frontend hasn't seen
    # (e.g. because the provider stream was killed mid-token), send it
    # before the failed/done events so the user sees what was produced.
    partial = (partial_text or "").strip()
    if partial:
        yield vr._sse(
            "delta",
            {
                "type": "delta",
                "run_id": run.run_id,
                "delta": partial,
            },
        )
    vr.event_bus.publish(
        "runtime.visible_run_failed",
        {
            "run_id": run.run_id,
            "lane": run.lane,
            "provider": run.provider,
            "model": run.model,
            "status": "failed",
            "started_at": controller.started_at if controller else None,
            "finished_at": finished_at,
            "error": bounded_error,
            **interruption,
        },
    )
    yield vr._sse(
        "failed",
        {
            "type": "failed",
            "run_id": run.run_id,
            "status": "failed",
            "error": bounded_error,
        },
    )
    yield vr._sse(
        "done",
        {
            "type": "done",
            "run_id": run.run_id,
            "status": "failed",
            "error": bounded_error,
        },
    )


def _cancel_visible_run(run: VisibleRun) -> AsyncIterator[str]:
    from core.services import visible_runs as vr

    controller = vr.get_visible_run_controller(run.run_id)
    shared = vr._get_visible_run_control(run.run_id)
    finished_at = datetime.now(UTC).isoformat()
    interruption = vr._classify_visible_run_interruption(
        str(
            (vr.get_last_visible_execution_trace() or {}).get("provider_error_summary")
            or "cancelled"
        )
    )
    vr._update_visible_execution_trace(
        run,
        {
            "final_status": "cancelled",
            "provider_first_pass_status": (
                vr.get_last_visible_execution_trace() or {}
            ).get("provider_first_pass_status")
            or "cancelled",
        },
    )
    vr._set_orb_phase("idle")
    yield vr._sse("trace", vr._visible_trace_payload(run))
    vr.event_bus.publish(
        "runtime.visible_run_cancelled",
        {
            "run_id": run.run_id,
            "lane": run.lane,
            "provider": run.provider,
            "model": run.model,
            "status": "cancelled",
            "started_at": controller.started_at if controller else shared.get("started_at"),
            "finished_at": finished_at,
            **interruption,
        },
    )
    yield vr._sse(
        "cancelled",
        {
            "type": "cancelled",
            "run_id": run.run_id,
            "status": "cancelled",
        },
    )
    yield vr._sse(
        "done",
        {
            "type": "done",
            "run_id": run.run_id,
            "status": "cancelled",
        },
    )
