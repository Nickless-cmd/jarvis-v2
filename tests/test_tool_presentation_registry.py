"""Tests for tool_presentation_registry — server-owned read-only descriptors."""
from __future__ import annotations

from core.services.tool_presentation_registry import (
    REGISTRY, ROUTINES, SIDE_TASKS, Descriptor, project_routines, project_side_tasks,
)


def test_registry_contains_both_descriptors():
    assert REGISTRY["list_side_tasks"] is SIDE_TASKS
    assert REGISTRY["list_my_routines"] is ROUTINES
    assert isinstance(SIDE_TASKS, Descriptor)
    assert SIDE_TASKS.audience == "owner"
    assert SIDE_TASKS.fields == ("title", "status")


def test_project_side_tasks_rejects_bad_principal():
    assert project_side_tasks({"status": "ok", "side_tasks": []}, principal="") == "Resultatet kan ikke vises sikkert."
    assert project_side_tasks({"status": "ok", "side_tasks": []}, principal=" x ") == "Resultatet kan ikke vises sikkert."


def test_project_side_tasks_rejects_bad_shape():
    assert project_side_tasks(None, principal="u1") == "Resultatet kan ikke vises sikkert."
    assert project_side_tasks({"status": "error"}, principal="u1") == "Resultatet kan ikke vises sikkert."
    assert project_side_tasks({"status": "ok", "side_tasks": "nope"}, principal="u1") == "Resultatet kan ikke vises sikkert."


def test_project_side_tasks_filters_by_owner_and_formats():
    raw = {"status": "ok", "side_tasks": [
        {"owner_user_id": "u1", "title": "  Fix   bug  ", "status": "pending"},
        {"owner_user_id": "u2", "title": "Not mine", "status": "pending"},
    ]}
    out = project_side_tasks(raw, principal="u1")
    assert out == "Fix bug — pending"


def test_project_side_tasks_unknown_status_and_empty():
    raw = {"status": "ok", "side_tasks": [{"owner_user_id": "u1", "title": "T", "status": "weird"}]}
    assert project_side_tasks(raw, principal="u1") == "T — ukendt"
    assert project_side_tasks({"status": "ok", "side_tasks": []}, principal="u1") == "Ingen af dine sideopgaver at vise."


def test_project_side_tasks_more_than_20():
    raw = {"status": "ok", "side_tasks": [
        {"owner_user_id": "u1", "title": f"T{i}", "status": "pending"} for i in range(21)
    ]}
    out = project_side_tasks(raw, principal="u1")
    assert out.endswith("Flere opgaver findes.")
    assert len(out.splitlines()) == 21


def test_project_routines_formats_and_more():
    raw = {"status": "ok", "items": [{"name": "Morgen", "status": "active"}], "more": True}
    assert project_routines(raw) == "Morgen — active\nFlere rutiner findes."
    assert project_routines({"status": "ok", "items": []}) == "Ingen rutiner at vise."
    assert project_routines({"status": "ok", "items": [{"name": "X", "status": "bogus"}]}) == "X — ukendt"
    assert project_routines({"status": "bad"}) == "Resultatet kan ikke vises sikkert."
