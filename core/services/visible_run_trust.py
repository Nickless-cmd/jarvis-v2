"""Per-run model-trust evidence, independent of loop control and presentation."""
from __future__ import annotations


class RunTrustEvidence:
    """Keep distinct degeneration reasons so one recovery cannot erase another."""

    def __init__(self) -> None:
        self.reasons: set[str] = set()

    def mark(self, reason: str) -> None:
        self.reasons.add(reason)

    def hollow_outcome(self, *, tool_calls: int) -> None:
        """A subsequent tool call resolves only the pending hollow-promise nudge."""
        if tool_calls > 0:
            self.reasons.discard("hollow_pending")

    def degenerated(self, status: str) -> bool:
        return bool(self.reasons) or status in ("failed", "interrupted", "cancelled")

    def record(self, model: str, *, status: str) -> None:
        """Record earned trust using the existing store and owner-pin contract."""
        from core.services.model_trust import record_run_outcome
        record_run_outcome(model, degenerated=self.degenerated(status))
