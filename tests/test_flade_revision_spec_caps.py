"""Scenarie 77: maaler de spec-lofter der FAKTISK haandhaeves (kun revisions-snapshot)."""
import pytest

from core.services import flade_revision as fr


def test_spec_depth_cap_rejects():
    spec: dict = {}
    cur = spec
    for _ in range(fr._MAX_SPEC_DEPTH + 2):
        cur["k"] = {}
        cur = cur["k"]
    with pytest.raises(fr.RevisionFejl):
        fr._valider_spec(spec)


def test_spec_node_cap_rejects():
    with pytest.raises(fr.RevisionFejl):
        fr._valider_spec({"a": list(range(fr._MAX_SPEC_NODES + 1))})


def test_spec_byte_cap_rejects():
    with pytest.raises(fr.RevisionFejl):
        fr._valider_spec({"a": "x" * (fr._MAX_SPEC_BYTES + 1)})


def test_spec_within_caps_accepted():
    assert fr._valider_spec({"a": [1, 2, 3]}) == {"a": [1, 2, 3]}
