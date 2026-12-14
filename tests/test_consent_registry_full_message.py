"""Full message reaches the classifier; five categories stay apart; A/B/C regressions."""
from __future__ import annotations

import pytest

from core.services import consent_registry as cr


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(cr, "_persist_file", lambda: tmp_path / "CONSENT_REGISTRY.json")
    monkeypatch.setattr(cr, "_ENTRIES", [])
    monkeypatch.setattr(cr, "_LOADED", True)
    monkeypatch.setattr(cr.event_bus, "publish", lambda *a, **k: None)


def _run_cognitive(monkeypatch, user_message, full_user_message=None, user_id=""):
    from core.services import visible_runs as vr

    vr._register_consent_from_run(
        preview=user_message, full=full_user_message, user_id=user_id, session_id="s1", run_id="r1"
    )


def test_classifier_receives_full_message_not_preview(monkeypatch):
    seen: list[str] = []
    monkeypatch.setattr(cr, "register_from_message", lambda msg, **k: seen.append(msg))
    full = "x" * 80 + " fra nu af skal du altid spørge før du skriver"
    _run_cognitive(monkeypatch, full[:64] + "…", full, "u1")
    assert seen == [full]


def test_without_full_message_falls_back_to_user_message(monkeypatch):
    seen: list[str] = []
    monkeypatch.setattr(cr, "register_from_message", lambda msg, **k: seen.append(msg))
    _run_cognitive(monkeypatch, "hej", user_id="u1")
    assert seen == ["hej"]


def test_cognitive_update_wires_full_message_into_consent():
    import inspect

    from core.services import visible_runs as vr

    assert "full=full_user_message" in inspect.getsource(vr._update_cognitive_systems_async)


def test_outcomes_passes_run_user_message():
    import inspect

    from core.services import visible_runs_outcomes as vo

    src = inspect.getsource(vo._persist_visible_run_outcome)
    assert "full_user_message=" in src and 'getattr(run, "user_message"' in src


@pytest.mark.parametrize("msg,kind,scope", [
    ("Du må aldrig sende mails uden at spørge mig.", "boundary", "persistent"),      # 1 consent
    ("Det gælder ikke længere med emojis.", "revoke", "revoke"),                      # 2 revoke
    ("Svar kort i den her tråd, husk at tjekke loven lige nu.", None, "temporary"),  # 3 task-bound
    ("Jeg har prøvet at bruge gpt, det sker aldrig igen.", None, "own_action"),       # 4 own past
    ("Hvad er klokken? Han sagde \"du skal altid smile\".", None, "none"),            # 5 talk/quote
])
def test_five_categories(msg, kind, scope):
    c = cr.classify_user_message(msg)
    assert (c["kind"], c["scope"]) == (kind, scope), c


def test_A_reverse_word_order_is_a_persistent_preference():
    c = cr.classify_user_message("fra nu af skal du altid spørge før du skriver")
    assert (c["kind"], c["scope"]) == ("prefer", "persistent")


def test_B_direct_instruction_is_injected():
    e = cr.register_from_message("stop med at spørge om det", user_id="u1")
    assert e["kind"] == "avoid" and e["scope"] == "persistent"
    assert "spørge om det" in (cr.build_consent_prompt_section("u1") or "")


def test_B_task_bound_stop_is_not_permanent():
    c = cr.classify_user_message("stop med at skrive i det her dokument")
    assert c["kind"] is None and c["scope"] == "temporary"


def test_C_users_own_past_is_not_a_rule():
    msg = "Jeg har en gang forsøgt at bruge gpt til din stemme det sker aldrig igen"
    assert cr.register_from_message(msg, user_id="u1") is None
    assert cr.classify_user_message(msg)["scope"] == "own_action"


def test_revoke_beats_original_rule_in_prompt():
    cr.register_from_message("Du skal altid bruge emojis i svar.", user_id="u1")
    cr.register_from_message("Det gælder ikke længere med emojis i svar.", user_id="u1")
    assert cr.build_consent_prompt_section("u1") is None


def test_uncertain_candidate_registered_never_injected():
    e = cr.register_from_message("husk at bruge google tools", user_id="u1")
    assert e and e["scope"] == "uncertain"
    assert cr.build_consent_prompt_section("u1") is None


def test_low_confidence_persistent_entry_not_injected():
    cr.register_consent(kind="avoid", statement="undgå x", scope="persistent", confidence=0.5, user_id="u1")
    assert cr.build_consent_prompt_section("u1") is None


def test_injection_scoped_to_owner():
    cr.register_from_message("Du skal altid svare på dansk.", user_id="u1")
    assert "dansk" in (cr.build_consent_prompt_section(user_id="u1") or "")
    assert cr.build_consent_prompt_section(user_id="u2") is None


def test_origin_fields_kept():
    e = cr.register_from_message("stop med at spørge om det", user_id="u1", session_id="s1",
                                 run_id="r1", message_id="m1")
    assert (e["user_id"], e["session_id"], e["source_session_id"], e["message_id"]) == ("u1", "s1", "r1", "m1")


def test_dedup_keeps_change_and_revocation():
    a = cr.register_from_message("Du skal altid svare på dansk.", user_id="u1")
    cr.register_from_message("Du skal altid svare på dansk.", user_id="u1")
    b = cr.register_from_message("Du skal altid svare på engelsk.", user_id="u1")
    assert a["repeat_count"] == 2 and b["consent_id"] != a["consent_id"] and len(cr._ENTRIES) == 2


# --- Indsat tredjepartstekst er aldrig en regel om Jarvis --------------------
PASTED = "Du skal aldrig bruge emojis i dine svar, og stop med at spørge om lov."


def test_own_text_without_pastes_strips_marker_and_flags_paste():
    from core.services.paste_store import own_text_without_pastes

    assert own_text_without_pastes("stop med at spørge om det") is None  # ingen paste
    assert own_text_without_pastes("[paste:deadbeefdeadbeef +4 linjer]") == ""
    assert own_text_without_pastes("læs [paste:abc123 +4 linjer] tak") == "læs  tak"


def test_pure_paste_is_not_registered(monkeypatch):
    """Maalt: indsat ChatGPT-besked blev cns-…, kind=avoid. Ren paste → intet af hans eget."""
    from core.services.paste_store import own_text_without_pastes

    own = own_text_without_pastes("[paste:deadbeefdeadbeef +1 linjer]")
    # ekspanderet user_message (preview) indeholder den indsatte tekst
    _run_cognitive(monkeypatch, PASTED[:64], own, "u1")
    assert cr._ENTRIES == []


def test_direct_instruction_still_registered_without_paste(monkeypatch):
    from core.services.paste_store import own_text_without_pastes

    msg = "stop med at spørge om det"
    assert own_text_without_pastes(msg) is None  # → consent_text ikke sat
    _run_cognitive(monkeypatch, msg, msg, "u1")
    assert [e["kind"] for e in cr._ENTRIES] == ["avoid"]


def test_own_instruction_next_to_paste_registers_but_paste_does_not(monkeypatch):
    from core.services.paste_store import own_text_without_pastes

    own = own_text_without_pastes("Du skal altid svare på dansk. [paste:abc123 +9 linjer]")
    _run_cognitive(monkeypatch, "x", own, "u1")
    stmts = " ".join(e.get("statement", "") for e in cr._ENTRIES)
    assert len(cr._ENTRIES) == 1 and "dansk" in stmts and "emojis" not in stmts


def test_outcomes_prefers_consent_text_over_expanded_user_message():
    import inspect

    from core.services import visible_runs_outcomes as vo

    assert "consent_text" in inspect.getsource(vo._persist_visible_run_outcome)
