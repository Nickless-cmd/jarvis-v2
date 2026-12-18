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


# --- Fælles outcome/verify-model (acceptrækker 01, 03, 04, 12) ---
from core.services.tool_presentation_registry import (
    classify_outcome, project_outcome, unclassified_fields,
)


def test_row03_pending_partial_truthful():
    assert classify_outcome({"status": "ok", "outcome": "pending"})[0] == "pending"
    assert classify_outcome({"status": "ok", "outcome": "partial"})[0] == "partial"
    assert "Afventer" in project_outcome({"status": "ok", "outcome": "pending"})
    assert "Delvist" in project_outcome({"status": "ok", "outcome": "partial"})
    assert "Udført" not in project_outcome({"status": "ok", "outcome": "pending"})


def test_row03_unknown_or_error_is_failed():
    assert classify_outcome({"status": "ok", "outcome": "great!"})[0] == "failed"
    assert classify_outcome({"status": "error"})[0] == "failed"
    assert classify_outcome(None) == ("failed", "reported")
    assert "Udført" not in project_outcome({"status": "error"})


def test_row04_verified_vs_reported():
    assert classify_outcome({"status": "ok", "verified": True}) == ("ok", "verified")
    assert classify_outcome({"status": "ok"}) == ("ok", "reported")
    assert classify_outcome({"status": "ok", "verified": "yes"}) == ("ok", "reported")
    assert classify_outcome({"status": "ok", "outcome": "partial", "verified": True})[1] == "reported"
    assert "bekræftet ved aflæsning" in project_outcome({"status": "ok", "verified": True})
    assert "kun rapporteret" in project_outcome({"status": "ok"})


def test_row01_safe_success_line_has_no_raw_fields():
    out = project_outcome({"status": "ok", "verified": True, "token": "SECRET"}, subject="  Morgen\n rutine ")
    assert out.startswith("Morgen rutine — Udført") and "SECRET" not in out


def test_row12_unclassified_field_detected():
    assert unclassified_fields(ROUTINES, {"name": "x", "status": "active", "secret": 1}) == ("secret",)
    assert unclassified_fields(ROUTINES, {"name": "x", "status": "active"}) == ()
