"""Regressions for session recall independent of the navigation rail."""
from __future__ import annotations

import pytest

from core.services import contextual_resolution as cr
from core.services import session_milestones as sm


@pytest.fixture
def history(isolated_runtime):
    from core.identity import users, workspace_context as wc
    from scripts import eval_contextual_resolution as ev

    users.add_user(discord_id=ev.EVAL_OWNER, name="history", role="owner", workspace="bjorn")
    token = wc.set_context(workspace_name="bjorn", user_id=ev.EVAL_OWNER, role="owner",
                           session_id=ev.EVAL_SESSION)

    def seed(texts):
        ev._seed_sources({"created_at": "2026-01-01", "messages": [
            {"id": f"m{i}", "content": text, "sender": "bjorn"}
            for i, text in enumerate(texts)
        ]})
        return ev.EVAL_SESSION

    try:
        yield seed
    finally:
        wc.reset_context(token)


def refs(query, session, current=None):
    res = cr.resolve_context(query, session_id=session, current_message_id=current)
    return [c.ref for c in res.candidates if c.kind == "samtalespor"]


def test_history_has_no_navigation_boundary(history, monkeypatch):
    labels = ["lavendel", "atlas", "klaver", "kanel"]
    sid = history(["fyrtårn"] + ["snevejr"] * 59 + labels + ["atlas"])
    assert len(sm.get_session_milestones(sid, tillad_llm=False)) == 12
    monkeypatch.setattr(sm, "_MAX_MILESTONES", 1)
    monkeypatch.setattr(sm, "get_session_milestones", lambda *a, **k: pytest.fail("rail"))
    assert refs("fyrtårn", sid) == ["m0"]
    for i, word in enumerate(labels, 60):
        assert refs(word, sid) == [f"m{i}"]
    assert set(refs("atlas og kanel", sid)) == {"m61", "m63"}


def test_current_and_later_turns_cannot_win(history):
    sid = history(["birk"] + ["snevejr"] * 23 + ["birk", "birk", "ahorn"])
    assert refs("birk", sid, "m24") == ["m0"]
    assert refs("ahorn", sid, "m24") == []


@pytest.mark.parametrize(("title", "query"), [
    ("Luk lågen nu", "Vand planterne nu"),
    ("Tænd ikke lyset", "Glem ikke bogen"),
    ("Skriv efter frokost", "Hent gæster efter teatret"),
    ("Husk at bestille billetter", "Husk at lufte hunden"),
    ("Cyklen er punkteret", "Hvad er 2+2?"),
    ("Plænen kræver vand", "Hvilket bevis kræver sagen?"),
])
def test_shared_function_words_are_insufficient(history, title, query):
    assert refs(query, history([title, query])) == []


def test_stronger_topic_does_not_hide_independent_second_topic(history):
    sid = history(["Spor månen", "Spor månen ved kysten", "Røde tulipaner", "andet"])
    # En stærkere titel kan selv vise sig at være den aktuelle besked.
    # Bevar svagere selvstændige kilder og prioritér det stærkeste match.
    found = refs("månen ved kysten og tulipaner", sid)
    assert found[0] == "m1"
    assert "m2" in found
    assert refs("månen ved kysten", sid, "m1") == ["m0"]


def test_session_access_still_required(history, monkeypatch):
    sid = history(["hoveddøren", "andet"])
    monkeypatch.setattr("core.identity.session_access.maa_laese_session", lambda s: False)
    assert refs("hoveddøren", sid) == []



def test_chat_keeps_the_original_turn_when_a_new_message_arrives(history, monkeypatch):
    from core.services import contextual_resolution_chat as chat
    from core.services import contextual_resolution_continuity as continuity

    sid = history(["fuglehus af eg", "hvad med fuglehus?", "fuglehus af ask"])
    monkeypatch.setattr(continuity, "current_message_id", lambda session_id: "m1")
    monkeypatch.setattr(chat, "contextual_resolution_enabled", lambda: True)
    block = chat.build_chat_mode_contract_section("hvad med fuglehus?", session_id=sid)
    assert "fuglehus af eg" in block
    assert "fuglehus af ask" not in block
    assert "hvad med fuglehus?" not in block
