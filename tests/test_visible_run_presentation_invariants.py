import pytest


def test_extracted_invariant_keeps_class_and_callable_identity():
    from core.services import visible_runs as runs
    from core.services.visible_run_presentation_invariants import (
        PresentationInvariantError, _assert_presentation_invariant,
    )
    assert runs.PresentationInvariantError is PresentationInvariantError
    assert runs._assert_presentation_invariant is _assert_presentation_invariant
    with pytest.raises(PresentationInvariantError):
        _assert_presentation_invariant('[Completed: internal]')
    _assert_presentation_invariant('A normal answer.')
