"""Only warnings emitted by a real producer can be credited."""
import pytest

from core.services import verification_gate_telemetry as telemetry
from core.services.verification_surface_attribution import (
    _resolve_surface_attribution,
    surface_producer,
)


@pytest.mark.parametrize("marker", [
    {"actor": "prewarm"}, {"session_id": "__prewarm__"}, {"origin": "prewarm"},
])
def test_prewarm_never_inherits_a_producer(marker):
    record = dict(actor="visible_jarvis", session_id="s", origin="visible", run_id="visible-1")
    record.update(marker)
    assert not surface_producer(record)
    assert record["run_id"] == "visible-1"


def test_no_producer_is_inferred_from_the_heeder():
    assert not surface_producer({"heeded_run_id": "visible-2", "run_id": "  "})


def test_explicit_run_survives_telemetry_compatibility_import():
    assert telemetry._resolve_surface_attribution is _resolve_surface_attribution
    record = telemetry._resolve_surface_attribution(
        actor="visible_jarvis", session_id="s", origin="visible", run_id=" visible-1 ",
    )
    assert surface_producer(record) == "visible-1"
