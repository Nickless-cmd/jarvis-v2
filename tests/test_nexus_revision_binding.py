"""Tests for den fælles revisions-binding (nexus_revision_binding)."""
from __future__ import annotations

import pytest

from core.services import nexus_revision_binding as binding


def test_parse_expected_tomme_params():
    out = binding.parse_expected({})
    assert out == {"expected_commit": None, "expected_tree": None, "require_clean_tree": False}


def test_parse_expected_ugyldig_commit_afvises():
    with pytest.raises(binding.BindingError) as exc:
        binding.parse_expected({"expected_commit": "xyz"})
    assert exc.value.code == "INVALID_PARAMS"


def test_parse_expected_ugyldig_tree_afvises():
    with pytest.raises(binding.BindingError) as exc:
        binding.parse_expected({"expected_tree": "ABC"})
    assert exc.value.code == "INVALID_PARAMS"


def test_parse_expected_require_clean_skal_vaere_bool():
    with pytest.raises(binding.BindingError) as exc:
        binding.parse_expected({"require_clean_tree": "ja"})
    assert exc.value.code == "INVALID_PARAMS"


def test_verify_accepterer_match_og_praefiks():
    exp = binding.parse_expected({"expected_commit": "abc1234"})
    binding.verify(exp, revision="abc1234" + "0" * 33, tree="b" * 40, dirty=False)


def test_verify_afviser_forkert_commit():
    exp = binding.parse_expected({"expected_commit": "a" * 40})
    with pytest.raises(binding.BindingError) as exc:
        binding.verify(exp, revision="b" * 40, tree="c" * 40, dirty=False)
    assert exc.value.code == "REVISION_MISMATCH"


def test_verify_afviser_forkert_tree():
    exp = binding.parse_expected({"expected_tree": "a" * 40})
    with pytest.raises(binding.BindingError) as exc:
        binding.verify(exp, revision="b" * 40, tree="c" * 40, dirty=False)
    assert exc.value.code == "TREE_MISMATCH"


def test_verify_afviser_dirty_naar_kraevet():
    exp = binding.parse_expected({"require_clean_tree": True})
    with pytest.raises(binding.BindingError) as exc:
        binding.verify(exp, revision="b" * 40, tree="c" * 40, dirty=True)
    assert exc.value.code == "DIRTY_TREE"


def test_verify_tom_expected_er_altid_ok():
    binding.verify(binding.parse_expected({}), revision=None, tree=None, dirty=True)
