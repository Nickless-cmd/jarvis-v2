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
    assert "svare på dansk" in (cr.build_consent_prompt_section("u1") or "")


def test_uncertain_is_recorded_but_not_injected():
    e = cr.register_from_message("Husk at læse loven og gør det klart", user_id="u1")
    assert e and e["scope"] == "uncertain" and e["confidence"] < 0.7
    assert e in cr.get_active_consents()
    assert cr.build_consent_prompt_section("u1") is None


def test_explicit_boundary_still_injected():
    e = cr.register_from_message("Du må aldrig sende mails uden at spørge mig.", user_id="u1")
    assert e["kind"] == "boundary"
    assert "sende mails" in cr.build_consent_prompt_section("u1")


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
    assert "modstrider" in cr.build_consent_prompt_section("u1")


def test_revocation_is_preserved_and_traceable():
    a = cr.register_from_message("Du skal altid bruge emojis i svar.", user_id="u1")
    r = cr.register_from_message("Det gælder ikke længere med emojis i svar.", user_id="u1")
    assert r["kind"] == "revoke" and r["revokes_consent_id"] == a["consent_id"]
    assert a["active"] is False and a["revoked_by"] == r["consent_id"]
    assert a in cr._ENTRIES and r in cr._ENTRIES  # nothing deleted
    assert cr.build_consent_prompt_section("u1") is None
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
        cr.register_consent(kind="avoid", statement=f"regel nummer {i}", confidence=0.85,
                            user_id="u1")
    out = cr.build_consent_prompt_section("u1")
    assert "regel nummer 6" in out and "regel nummer 0" not in out
    assert "+2 ældre ikke vist" in out


def test_prompt_is_owner_scoped_and_unattributed_entries_lose_authority(monkeypatch, caplog):
    """Ownerless legacy entries are preserved but never presented as a rule.

    Measured 2026-11-29: all 50 live entries carry an empty user_id, and
    visible_runs.user_id is empty for 22,477 of 22,977 rows, so ownership
    cannot be derived from origin. A strict equality filter would therefore
    black out every entry for everyone — including legitimate boundaries —
    which the task explicitly forbids. Ownership decides AUTHORITY: owned
    entries render as this user's rules, unattributed ones render under a
    header that states their provenance is unknown.
    """
    cr.register_consent(kind="boundary", statement="Alice-regel", user_id="alice")
    cr.register_consent(kind="boundary", statement="Bob-regel", user_id="bob")
    cr.register_consent(kind="boundary", statement="Ejerløs legacy-regel", user_id="")

    alice = cr.build_consent_prompt_section("alice") or ""
    assert "Alice-regel" in alice
    assert "Bob-regel" not in alice
    # An identified user's prompt carries only that user's rules. An ownerless
    # entry is not shown to them at all: a possible preference of an unknown
    # person is still information sharing, header or no header. Measured
    # 2026-11-29: the previous equality check made the same ownerless entry
    # appear twice in one prompt — once as "the user asked to avoid" and once
    # as unattributed — because "" == "" is true.
    assert "Ejerløs legacy-regel" not in alice

    bob = cr.build_consent_prompt_section("bob") or ""
    assert "Bob-regel" in bob and "Alice-regel" not in bob

    import core.identity.workspace_context as workspace_context
    monkeypatch.setattr(workspace_context, "current_user_id", lambda: None)
    with caplog.at_level("INFO"):
        anonymous = cr.build_consent_prompt_section() or ""
    # No owner in context: nothing may be presented as this turn's rules.
    assert "Alice-regel" not in anonymous and "Bob-regel" not in anonymous
    assert "Ejerløs legacy-regel" in anonymous
    assert any("owner identity" in record.message for record in caplog.records)


def test_cap_archives_instead_of_deleting(_isolated):
    for i in range(cr._MAX_ENTRIES + 3):
        cr.register_consent(kind="prefer", statement=f"unik regel {i}", scope="uncertain")
    assert len(cr._ENTRIES) == cr._MAX_ENTRIES
    archived = json.loads((_isolated / "CONSENT_REGISTRY_ARCHIVE.json").read_text())["entries"]
    assert len(archived) == 3


def test_cap_never_archives_active_injectable_constraints(_isolated, monkeypatch):
    monkeypatch.setattr(cr, "_MAX_ENTRIES", 1)
    cr.register_consent(kind="prefer", statement="Svar kort", user_id="u1")
    cr.register_consent(kind="boundary", statement="Slet aldrig filer", user_id="u1")

    assert len(cr._ENTRIES) == 2
    prompt = cr.build_consent_prompt_section("u1") or ""
    assert "Svar kort" in prompt
    assert "Slet aldrig filer" in prompt
    assert not (_isolated / "CONSENT_REGISTRY_ARCHIVE.json").exists()


def test_failed_archive_preserves_every_entry_across_reload(_isolated, monkeypatch):
    monkeypatch.setattr(cr, "_MAX_ENTRIES", 5)
    blocker = _isolated / "not-a-directory"
    blocker.write_text("file blocks archive parent", encoding="utf-8")
    monkeypatch.setattr(cr, "_archive_file", lambda: blocker / "archive.json")

    for i in range(7):
        cr.register_consent(kind="prefer", statement=f"unik regel {i}", user_id="u1")
    assert len(cr._ENTRIES) == 7

    cr._ENTRIES.clear()
    cr._load()
    assert [entry["statement"] for entry in cr._ENTRIES] == [
        f"unik regel {i}" for i in range(7)
    ]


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


def test_partial_overlap_never_lifts_a_legitimate_rule():
    """One shared adjective must not revoke a rule (measured 2026-11-29).

    ``_overlap`` divides by the smaller word set, so "praecist" alone scored
    1.0 against "svar altid kort og praecist" and deactivated it. A revocation
    now also needs an absolute number of shared content words.
    """
    rule = cr.register_consent(kind="prefer", statement="svar altid kort og praecist",
                               user_id="u1", confidence=0.9)
    r = cr.register_from_message("glem det med praecist", user_id="u1")
    assert rule["active"] is True
    assert not r.get("revokes_consent_id")
    assert "svar altid kort og praecist" in (cr.build_consent_prompt_section("u1") or "")


def test_ambiguous_revocation_mutates_nothing():
    """Two similar rules: an unclear revocation must pick neither."""
    a = cr.register_consent(kind="avoid", statement="brug aldrig metriske enheder i kode",
                            user_id="u1", confidence=0.9)
    b = cr.register_consent(kind="avoid", statement="brug aldrig metriske enheder i dokumentation",
                            user_id="u1", confidence=0.9)
    r = cr.register_from_message("glem det med metriske enheder", user_id="u1")
    assert a["active"] and b["active"]
    assert not r.get("revokes_consent_id")


def test_unambiguous_revocation_still_works():
    """The safety must not turn revocation into a no-op."""
    rule = cr.register_consent(kind="avoid", statement="brug aldrig metriske enheder i kode",
                               user_id="u1", confidence=0.9)
    r = cr.register_from_message("glem det med metriske enheder i kode", user_id="u1")
    assert r.get("revokes_consent_id") == rule["consent_id"]
    assert rule["active"] is False
    assert rule in cr._ENTRIES  # preserved, never deleted


def test_boundary_needs_more_than_one_shared_word_to_be_lifted():
    """A boundary is a safety väern: one shared word must not remove it.

    Measured 2026-11-29: `_overlap` divides by the smaller word set, so a
    revocation sharing a single content word scores 1.0. The absolute floor
    (_REVOKE_MIN_SHARED_WORDS) is what stops it.
    """
    boundary = cr.register_consent(
        kind="boundary", statement="du maa aldrig sende mails uden at spoerge mig foerst",
        user_id="u1", confidence=0.9,
    )
    # Shares only "mails" — a different instruction entirely.
    r = cr.register_from_message("glem det med mails", user_id="u1")
    assert boundary["active"] is True
    assert not r.get("revokes_consent_id")
    assert "spoerge mig foerst" in (cr.build_consent_prompt_section("u1") or "")


def test_near_identical_boundary_revocation_is_honoured():
    """The safety must not make a genuine boundary revocation impossible."""
    boundary = cr.register_consent(
        kind="boundary", statement="du maa aldrig sende mails uden at spoerge",
        user_id="u1", confidence=0.9,
    )
    r = cr.register_from_message("glem det med at sende mails uden at spoerge", user_id="u1")
    assert r.get("revokes_consent_id") == boundary["consent_id"]
    assert boundary["active"] is False
    assert boundary in cr._ENTRIES  # preserved, never deleted

