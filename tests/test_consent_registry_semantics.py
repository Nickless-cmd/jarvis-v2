"""Semantic integrity of the consent registry: rules vs. talk, traceability."""
from __future__ import annotations

import json

import pytest

from core.services import consent_registry as cr


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(cr, "_persist_file", lambda: tmp_path / "CONSENT_REGISTRY.json")
    monkeypatch.setattr(cr, "_ENTRIES", [])
    monkeypatch.setattr(cr, "_LOADED", True)
    monkeypatch.setattr(cr.event_bus, "publish", lambda *a, **k: None)
    yield tmp_path


def test_weather_question_is_not_a_preference():
    msg = "Hvad siger vejret idag? Husk at bruge dit google tools 😉"
    assert cr.classify_user_message(msg)["kind"] is None
    assert cr.register_from_message(msg, user_id="u1") is None
    assert cr.get_active_consents() == []


def test_descriptive_altid_and_data_are_not_preferences():
    for msg in (
        "skill gaten rammer altid efter din slut besked",
        "Nyt login på iPhone 14.42 · Danmark · 12:01",
        '{"altid": true, "husk at": 1}',
        'Han skrev "du skal altid sige tak" i mailen, det var sjovt',
    ):
        assert cr.register_from_message(msg) is None, msg


def test_explicit_rule_becomes_persistent_preference():
    e = cr.register_from_message(
        "Tak for hjælpen. Du skal altid svare på dansk.", user_id="u1", session_id="s1",
        run_id="r1", message_id="m1",
    )
    assert e and e["kind"] == "prefer" and e["scope"] == "persistent"
    assert e["statement"] == "Du skal altid svare på dansk."  # the rule, not the whole message
    assert (e["user_id"], e["session_id"], e["message_id"], e["source_session_id"]) == ("u1", "s1", "m1", "r1")
    assert "Tak for hjælpen" in e["context"]
    assert "svare på dansk" in (cr.build_consent_prompt_section() or "")


def test_uncertain_is_recorded_but_not_injected():
    e = cr.register_from_message("Husk at læse loven og gør det klart", user_id="u1")
    assert e and e["scope"] == "uncertain" and e["confidence"] < 0.7
    assert e in cr.get_active_consents()
    assert cr.build_consent_prompt_section() is None


def test_explicit_boundary_still_injected():
    e = cr.register_from_message("Du må aldrig sende mails uden at spørge mig.", user_id="u1")
    assert e["kind"] == "boundary"
    assert "sende mails" in cr.build_consent_prompt_section()


def test_identical_repeat_collapses_but_change_is_new():
    a = cr.register_from_message("Du skal altid svare på dansk.", user_id="u1")
    b = cr.register_from_message("Du skal altid svare på dansk.", user_id="u1")
    assert a is b and b["repeat_count"] == 2
    c = cr.register_from_message("Du skal altid svare på engelsk.", user_id="u1")
    assert c["consent_id"] != a["consent_id"]
    assert len(cr._ENTRIES) == 2
    assert a["statement"].endswith("dansk.")  # old one untouched


def test_contradiction_is_kept_and_linked_both_ways():
    a = cr.register_from_message("Du skal altid bruge emojis i svar.", user_id="u1")
    b = cr.register_from_message("Gør aldrig brug af emojis i svar.", user_id="u1")
    assert b["conflicts_with"] == [a["consent_id"]]
    assert a["conflicts_with"] == [b["consent_id"]]
    assert a["active"] and b["active"]
    assert "modstrider" in cr.build_consent_prompt_section()


def test_revocation_is_preserved_and_traceable():
    a = cr.register_from_message("Du skal altid bruge emojis i svar.", user_id="u1")
    r = cr.register_from_message("Det gælder ikke længere med emojis i svar.", user_id="u1")
    assert r["kind"] == "revoke" and r["revokes_consent_id"] == a["consent_id"]
    assert a["active"] is False and a["revoked_by"] == r["consent_id"]
    assert a in cr._ENTRIES and r in cr._ENTRIES  # nothing deleted
    assert cr.build_consent_prompt_section() is None
    # same rule stated again later is a NEW entry, not a revived one
    again = cr.register_from_message("Du skal altid bruge emojis i svar.", user_id="u1")
    assert again["consent_id"] != a["consent_id"] and again["active"]


def test_revocation_without_target_is_still_recorded():
    r = cr.register_from_message("Det gælder ikke længere.", user_id="u1")
    assert r["kind"] == "revoke" and not r.get("revokes_consent_id")


def test_truncation_is_word_bounded_and_marked():
    long = "Du skal altid " + "svare grundigt og venligt " * 20 + "medmindre det haster."
    e = cr.register_consent(kind="prefer", statement=long)
    assert e["truncated"] is True
    assert len(e["statement"]) <= 200 and e["statement"].endswith("[…afkortet]")
    body = e["statement"][: -len(cr._TRUNC_MARK)]
    assert body.split()[-1] in long.split()  # ends on a whole word
    short = cr.register_consent(kind="prefer", statement="kort")
    assert short["truncated"] is False


def test_prompt_prefers_newest_and_reports_omitted():
    for i in range(7):
        cr.register_consent(kind="avoid", statement=f"regel nummer {i}", confidence=0.85)
    out = cr.build_consent_prompt_section()
    assert "regel nummer 6" in out and "regel nummer 0" not in out
    assert "+2 ældre ikke vist" in out


def test_legacy_entries_without_scope_keep_being_injected():
    cr._ENTRIES.append({"consent_id": "cns-old", "kind": "boundary", "statement": "Aldrig slet filer",
                        "confidence": 0.8, "active": True, "registered_at": "2026-01-01T00:00:00Z"})
    assert "Aldrig slet filer" in cr.build_consent_prompt_section()


def test_cap_archives_instead_of_deleting(_isolated):
    for i in range(cr._MAX_ENTRIES + 3):
        cr.register_consent(kind="prefer", statement=f"unik regel {i}")
    assert len(cr._ENTRIES) == cr._MAX_ENTRIES
    archived = json.loads((_isolated / "CONSENT_REGISTRY_ARCHIVE.json").read_text())["entries"]
    assert len(archived) == 3


def test_review_is_read_only_and_flags_noise():
    legacy = [
        {"consent_id": "a", "kind": "prefer", "statement": "Hvad siger vejret idag? Husk at bruge dit google tools"},
        {"consent_id": "b", "kind": "prefer", "statement": "Du skal altid svare på dansk."},
        {"consent_id": "c", "kind": "prefer", "statement": "Du skal altid svare på dansk."},
    ]
    before = json.dumps(legacy)
    rows = cr.review_existing_entries(legacy)
    assert [r["proposed_status"] for r in rows] == ["propose_deactivate", "keep", "keep"]
    assert rows[2]["duplicate_of"] == "b"
    assert json.dumps(legacy) == before
