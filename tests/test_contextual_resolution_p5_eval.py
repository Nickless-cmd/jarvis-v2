"""Tests for P5 — den isolerede eval-harness (L4).

Harnessen måler resolveren mod det frosne corpus uden modelkald. Testene
beviser at den (a) læser corpus og tæller rigtigt, (b) nægter at køre mod
produktionens database, og (c) ikke kalder en model.
"""
from __future__ import annotations

import pytest

from scripts import eval_contextual_resolution as ev


def test_corpus_indlaeses_og_har_65_beskeder():
    corpus = ev._load_corpus()
    assert len(corpus["messages"]) == 65
    assert corpus["frozen"] is True


def test_resolve_db_path_naegter_produktionens_database():
    prod = ev.production_db_path()
    with pytest.raises(RuntimeError):
        ev.resolve_db_path(str(prod))


def test_resolve_db_path_giver_throwaway_sti(tmp_path):
    p = ev.resolve_db_path(str(tmp_path / "x.db"))
    assert p == (tmp_path / "x.db").resolve()


def test_evaluate_taeller_abstain_og_retrieval(monkeypatch):
    """Med en stub-resolver der abstenérer på alt: abstain-kravet opfyldes,
    men retrieval-recall er 0 — harnessen skelner de to."""
    from core.services import contextual_resolution as cr

    class _Res:
        abstain = True
        uncertain = False
        candidates: list = []

    monkeypatch.setattr(cr, "resolve_context", lambda *a, **k: _Res())
    corpus = ev._load_corpus()
    out = ev.evaluate(corpus)
    assert out["total"] == 65
    assert out["abstain_expected"] == 1
    assert out["abstain_correct"] == 1
    assert out["retrieval_total"] > 0
    assert out["retrieval_hits"] == 0
    assert out["retrieval_recall"] == 0.0


def test_eval_scopes_time_sender_and_all_thread_links(isolated_runtime, monkeypatch):
    from unittest.mock import Mock

    from core.context import compact_llm
    from core.identity import users, workspace_context as wc
    from core.services import conversation_history as history
    from core.services import session_milestones as sm

    users.add_user(discord_id=ev.EVAL_OWNER, name="p5-eval", role="owner", workspace="bjorn")
    token = wc.set_context(
        workspace_name="bjorn", user_id=ev.EVAL_OWNER, role="owner", session_id=ev.EVAL_SESSION,
    )
    spy = Mock(side_effect=AssertionError("P5 must not call the chapter model"))
    monkeypatch.setattr(compact_llm, "call_compact_llm", spy)
    actual_turns = history.get_context_turns
    seen = []

    def observe(session_id, **kwargs):
        turns = actual_turns(session_id, **kwargs)
        seen.append([row["anchor_id"] for row in turns])
        return turns

    monkeypatch.setattr(history, "get_context_turns", observe)

    def msg(key, minute, text, *, sender="bjorn", labels=(), targets=()):
        return {
            "id": key, "sender": sender, "content": text,
            "ts": f"2026-03-01T10:{minute:02d}:00+01:00",
            "thread_refs": list(labels), "expected": {"relevant_threads": list(targets)},
        }

    corpus = {
        "threads": [{"thread_id": "unopened", "navn": "kystmåling", "start": "x"}],
        "messages": [
            msg("a", 1, "kystmåling", labels=("shore", "weather"), targets=("shore",)),
            msg("x", 5, "vindretning"),
            msg("r", 2, "kvitteret", sender="jarvis"),
            msg("b", 3, "kystmålingen", targets=("shore", "weather")),
            msg("c", 3, "vindretning"),
            *[msg(f"p{minute}", minute, "belysning") for minute in range(6, 14)],
        ],
    }
    try:
        result = ev.evaluate(corpus)
    finally:
        wc.reset_context(token)
    spy.assert_not_called()
    assert seen[:5] == [[], ["a"], ["a"], ["a"], ["a"]]
    assert len(seen[-1]) > sm._PER_TURN_MAX
    rows = {r["id"]: r for r in result["per_message"]}
    assert rows["a"]["refs"] == []
    assert rows["c"]["refs"] == []
    assert rows["b"]["refs"] == ["a"]
    assert rows["b"]["retrieved_threads"] == ["shore", "weather"]
    assert rows["r"]["sender"] == "jarvis"
    assert result["retrieval_hits"] == 1
    assert result["retrieval_total"] == 2
    assert result["owner_with_prior_target"] == 1
    assert result["owner_prior_hits"] == 1


def test_rejects_external_recall_and_other_sessions_before_seeding(isolated_runtime):
    from core.services.scoped_recall_policy import set_recall_enabled

    with pytest.raises(ValueError, match="eval-session"):
        ev.evaluate({}, session_id="unrelated")
    set_recall_enabled(True)
    with pytest.raises(RuntimeError, match="hukommelsessøgning"):
        ev.evaluate({})


def test_expected_felter_er_laesbare():
    corpus = ev._load_corpus()
    msgs = corpus["messages"]
    assert sum(1 for m in msgs if m["expected"].get("must_abstain")) == 1
    assert sum(1 for m in msgs if m["expected"].get("ask_question")) == 1
    assert sum(1 for m in msgs if m["expected"].get("relevant_threads")) > 0


#: Config-stier som ``eval_contextual_resolution.isoler_home`` muterer direkte
#: paa modulet (ikke via monkeypatch). Uden gendannelse staar de tilbage paa en
#: cal-home-sti, og ``_guard_prod_db_path`` sammenligner derefter mod den
#: forkerte produktionssti — saa naeste tests ``connect()`` rammer den ægte DB.
_CFG_STIER = (
    "JARVIS_HOME", "CONFIG_DIR", "SETTINGS_FILE", "PROVIDER_ROUTER_FILE",
    "STATE_DIR", "DB_PATH", "LOG_DIR", "CACHE_DIR", "SESSIONS_DIR",
    "TOOL_RESULTS_DIR", "PASTE_STORE_DIR", "AUTH_DIR", "AUTH_PROFILES_DIR",
    "WORKSPACES_DIR",
)


def _isolér_setup(monkeypatch):
    """Kør ec._setup med gendannede process-globale stier bagefter."""
    import os

    from core.runtime import config as cfg, db_core

    monkeypatch.setenv("HOME", os.environ.get("HOME", ""))
    monkeypatch.setattr(db_core, "DB_PATH", db_core.DB_PATH)
    for navn in _CFG_STIER:
        if hasattr(cfg, navn):
            monkeypatch.setattr(cfg, navn, getattr(cfg, navn))
    import scripts.eval_resolver_calibration as ec
    from core.services import scoped_recall_policy as policy

    # Calibreringens _setup erstatter også scope-funktionen på modulet.
    monkeypatch.setattr(policy, "require_private_scope", policy.require_private_scope)
    ec._setup()
    return ec


def test_importraekkefoelge_afgoer_ikke_eval_principalen(monkeypatch):
    """Regression: importrækkefølgen må ikke afgøre om eval-principalen findes.

    Fejlen (målt 25/12-2026): ``core.runtime.config`` udleder CONFIG_DIR ved
    importtid. Blev modulet importeret før HOME blev skiftet, læste add_user
    produktions users.json, afviste «workspace 'bjorn' already used», og
    tråd-kilden kunne ikke slå p5-eval-owner op (780 mod 1365 kandidater).
    Her er core.runtime.config allerede importeret (via conftest/import),
    så testen rammer netop den rækkefølge der fejlede.
    """
    import core.runtime.config as cfg
    from core.identity import users as users_mod

    _isolér_setup(monkeypatch)
    bruger = users_mod.find_user_by_discord_id(ev.EVAL_OWNER)
    assert bruger is not None, "eval-principalen skal registreres uanset importrækkefølge"
    assert bruger.workspace == "bjorn"
    assert "jarvis-cal-home" in str(cfg.CONFIG_DIR), (
        "CONFIG_DIR skal pege på den isolerede home, ikke produktion")
    assert "jarvis-cal-home" in str(users_mod._users_file())


def test_seed_sources_er_idempotent(monkeypatch):
    """Regression: to seed-kald må give samme trådantal og samme kandidattal.

    Fejlen (målt 25/12-2026): hvert kald oprettede 9 NYE tråde oveni de gamle
    (18 efter to kald → 1365 mod 780 kandidater).
    """
    from core.services import cross_session_threads as cst

    ec = _isolér_setup(monkeypatch)
    corpus = ev._load_corpus()

    r1 = ev._seed_sources(corpus)
    n1 = len(cst.list_threads(status="active"))
    r2 = ev._seed_sources(corpus)
    n2 = len(cst.list_threads(status="active"))

    assert n1 == n2 == len(corpus["threads"])
    assert len(r1) == len(r2)
    assert set(r1.values()) == set(r2.values())

    data1, _ = ec._prepare(corpus)
    data2, _ = ec._prepare(corpus)
    assert sum(len(d["kand"]) for d in data1) == sum(len(d["kand"]) for d in data2)
