"""The visible loop must retain every trust producer after extraction."""
import inspect
from core.services import visible_runs as vr


def test_run_trust_collector_is_created_and_recorded():
    src = inspect.getsource(vr)
    assert "_run_trust = RunTrustEvidence()" in src
    assert "_run_trust.record(" in src


def test_each_cause_and_followthrough_reach_the_collector():
    src = inspect.getsource(vr)
    for reason in ("hollow_pending", "hollow_exhausted", "pending_tool_intent", "no_progress"):
        assert f'_run_trust.mark("{reason}")' in src
    assert "_run_trust.hollow_outcome(tool_calls=len(_a_tool_calls or []))" in src
