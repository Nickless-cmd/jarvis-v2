"""Tests for the Nexus operation contract — the type, not the registry.

WHY THIS FILE EXISTS
`Operation` moved out of `nexus_operations.py` so the domain modules
(`nexus_ops_repo`, `nexus_ops_inbox`) can declare their own contracts without
importing the registry. That move is only safe if the type keeps two
properties:

* the handler (`load`) is NOT part of what an external principal sees, and
* an operation with no handler stays honest — `status="declared"` and
  `load=None` — instead of a fabricated success.

Both are asserted here rather than in the registry, because a domain module
that fills in its own operations never touches the registry's `_build()`.
"""
from __future__ import annotations

import dataclasses

import pytest

from core.services.nexus_operation_contract import _EMPTY_INPUT, Operation


def _op(**overrides) -> Operation:
    base = dict(
        id="demo.read",
        version="1",
        domain="demo",
        summary="Read one demo record",
        capability="nexus.demo.read",
        mutation=False,
        approval="none",
        object_boundary="own records only",
        service="demo.read",
        evidence="record row",
    )
    base.update(overrides)
    return Operation(**base)


def test_en_operation_uden_handler_er_declared_og_har_ingen_load() -> None:
    """A contract without a handler must say so, never pretend to work."""
    op = _op()
    assert op.status == "declared"
    assert op.load is None


def test_public_eksponerer_aldrig_handleren() -> None:
    """`public()` is what leaves the house: the callable must not be in it."""
    op = _op(load=lambda mandate, params: {"ok": True}, status="tested")
    exposed = op.public()
    assert "load" not in exposed
    assert set(exposed) == {
        "id", "version", "domain", "summary", "capability", "mutation",
        "approval", "object_boundary", "principal_scope", "service", "evidence",
        "input_schema", "output_schema", "limits", "status",
    }
    assert exposed["status"] == "tested"


def test_public_er_json_serialiserbart() -> None:
    """Discovery answers are JSON; a non-serialisable value would break it."""
    import json

    op = _op(
        input_schema={"type": "object", "properties": {"id": {"type": "string"}}},
        limits={"max_rows": 50},
    )
    assert json.loads(json.dumps(op.public()))["limits"] == {"max_rows": 50}


def test_to_operationer_deler_ikke_muterbare_standardvaerdier() -> None:
    """Dataclass defaults must be per-instance, or one op's schema edits another."""
    a = _op()
    b = _op(id="demo.other")
    a.input_schema["injected"] = True
    a.limits["max_rows"] = 1
    assert b.input_schema == {} and b.limits == {}


def test_tom_input_schema_er_lukket_for_ukendte_felter() -> None:
    """A no-parameter operation must reject extra input, not ignore it."""
    assert _EMPTY_INPUT["additionalProperties"] is False
    assert _EMPTY_INPUT["properties"] == {}


def test_operationen_er_muterbar_men_kontrakten_er_eksplicit() -> None:
    """The type is a plain dataclass; every contract field is required."""
    required = {
        f.name for f in dataclasses.fields(Operation)
        if f.default is dataclasses.MISSING and f.default_factory is dataclasses.MISSING
    }
    assert required == {
        "id", "version", "domain", "summary", "capability", "mutation",
        "approval", "object_boundary", "service", "evidence",
    }


@pytest.mark.parametrize("mangler", ["capability", "object_boundary", "service", "evidence"])
def test_en_kontrakt_uden_graense_kan_ikke_bygges(mangler: str) -> None:
    """A contract that names no boundary or no service is not a contract."""
    kwargs = dict(
        id="demo.read", version="1", domain="demo", summary="s",
        capability="nexus.demo.read", mutation=False, approval="none",
        object_boundary="own records only", service="demo.read", evidence="row",
    )
    kwargs.pop(mangler)
    with pytest.raises(TypeError):
        Operation(**kwargs)
