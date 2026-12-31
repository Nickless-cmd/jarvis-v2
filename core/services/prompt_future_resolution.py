"""Bounded future resolution extracted from prompt_contract (same deadlines)."""
from __future__ import annotations

import concurrent.futures
import time

from core.services.frame_timing import wait_for_frame, wait_for_producer
from core.services.matrix_timing import wait as wait_for_matrix
from core.services.prompt_section_accounting import note


def resolve_future(future, name: str, *, started: float, phase_timeout,
                   default=None, max_s: float | None = None):
    if future is None:
        note(name, 'producer', 'not-built', reason='future absent')
        return default
    elapsed = time.monotonic() - started
    timeout = phase_timeout(elapsed, max_s=max_s)
    try:
        if name == "self_report":
            from core.services.prompt_sections import central_self_report
            result = central_self_report.resolve(future, timeout)
        elif name == "frame":
            result = wait_for_frame(future, timeout)
        elif name == "decision_current_recall":
            result = wait_for_producer(future, timeout, "prompt-decision-recall-wait")
        elif name == "matrix_observation":
            result = wait_for_matrix(future, timeout)
        else:
            result = future.result(timeout=timeout)
    except concurrent.futures.TimeoutError:
        note(name, 'producer', 'timed-out', default, reason='using existing fallback')
        try:
            from core.services.central_core import central
            central().observe({'cluster': 'prompt', 'nerve': 'phase_timeout',
                               'phase': name, 'timeout_s': round(timeout, 1),
                               'elapsed_s': round(elapsed, 1)})
        except Exception:  # Optional diagnostics must not interrupt inference or expose raw data.
            pass
        return default
    except Exception:  # Optional diagnostics must not interrupt inference or expose raw data.
        note(name, 'producer', 'error')
        raise
    try:
        note(name, 'producer', 'available' if result else 'empty', result)
    except Exception:  # Optional diagnostics must not interrupt inference or expose raw data.
        pass
    return result
