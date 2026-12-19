"""Tool-free classified model step: fails closed and only deepseek is allowed."""
from __future__ import annotations

import pytest

from core.services import routine_classified_model as rcm


def test_non_deepseek_provider_is_denied():
    with pytest.raises(PermissionError, match="classified response unavailable"):
        rcm.generate(object(), run_id="r1", session_id="s1", provider="openai", model="m")


def test_inner_failure_is_masked_as_permission_error(monkeypatch):
    from core.services import routine_classified_producer

    monkeypatch.setattr(
        routine_classified_producer,
        "claim_bound_source",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("nope")),
    )
    with pytest.raises(PermissionError, match="classified response unavailable"):
        rcm.generate(object(), run_id="r1", session_id="s1", provider="deepseek", model="m")


def test_provider_scope_flag_is_reset_after_failure(monkeypatch):
    from core.services import routine_classified_producer, routine_classified_provider_scope as scope

    monkeypatch.setattr(
        routine_classified_producer,
        "claim_bound_source",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("nope")),
    )
    with pytest.raises(PermissionError):
        rcm.generate(object(), run_id="r1", session_id="s1", provider="deepseek", model="m")
    assert scope.private_provider_call.get() is False
