"""Synthetic owner-epoch contract, including failure-safe cache behavior."""
from __future__ import annotations

import pytest


def test_epoch_bump_changes_only_target_owner(isolated_runtime):
    from core.services.prompt_owner_cache_epoch import (
        bump_owner_prompt_cache_epoch, owner_prompt_cache_epoch,
    )

    assert owner_prompt_cache_epoch("owner-a") == ""
    assert owner_prompt_cache_epoch("owner-b") == ""
    first_epoch = bump_owner_prompt_cache_epoch("owner-a")
    assert owner_prompt_cache_epoch("owner-a") == first_epoch
    assert owner_prompt_cache_epoch("owner-b") == ""
    second_epoch = bump_owner_prompt_cache_epoch("owner-a")
    assert second_epoch != first_epoch
    assert owner_prompt_cache_epoch("owner-a") == second_epoch
    with pytest.raises(ValueError, match="owner id required"):
        bump_owner_prompt_cache_epoch("")


def test_unreadable_epoch_disables_reuse_and_invalidation_fails(isolated_runtime, monkeypatch):
    from core.runtime import db
    from core.services.prompt_owner_cache_epoch import (
        bump_owner_prompt_cache_epoch, owner_prompt_cache_epoch,
    )

    def unavailable():
        raise OSError("synthetic database outage")

    monkeypatch.setattr(db, "connect", unavailable)
    assert owner_prompt_cache_epoch("owner-a") is None
    with pytest.raises(OSError, match="synthetic database outage"):
        bump_owner_prompt_cache_epoch("owner-a")
