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


def test_evaluate_kalder_ikke_en_model(monkeypatch):
    """Den rigtige resolver skal bruge rå ture, også med en varm kapitelcache."""
    from unittest.mock import Mock
    from core.context import compact_llm
    from core.services import recall, session_milestones as sm, shared_cache

    _isolér_setup(monkeypatch)
    compact = Mock(side_effect=AssertionError("modelkald"))
    embedding = Mock(side_effect=AssertionError("recall kan kalde en embedding-model"))
    monkeypatch.setattr(compact_llm, "call_compact_llm", compact)
    monkeypatch.setattr(recall, "recall", embedding)
    corpus = ev._load_corpus()
    cold = ev.evaluate(corpus)
    key = sm._CACHE_PREFIX + ev.EVAL_SESSION
    for count in (8, sum(m["sender"] == "bjorn" for m in corpus["messages"])):
        cache = {"turn_count": count, "milestones": [{"anchor_id": "ukendt", "title": "vejret"}]}
        shared_cache.set(key, cache, ttl_seconds=60)
        assert shared_cache.get(key) == cache
        assert ev.evaluate(corpus) == cold
    assert cold["retrieval_hits"] > 0
    compact.assert_not_called()
    embedding.assert_not_called()


def test_kronologisk_eval_genoptager_kun_tidligere_emner(monkeypatch):
    _isolér_setup(monkeypatch)
    corpus = ev._load_corpus()
    result = ev.evaluate(corpus)
    by_id = {r["id"]: r for r in result["per_message"]}
    assert by_id["m03"]["abstain"] and not by_id["m03"]["refs"]
    assert "m03" in by_id["m34"]["refs"] and not by_id["m34"]["abstain"]
    assert "m01" in by_id["m15"]["refs"]
    assert "m01" in by_id["m36"]["refs"] and "m34" not in by_id["m36"]["refs"]
    times = {m["id"]: m["ts"] for m in corpus["messages"]}
    for mid, row in by_id.items():
        assert all(times[ref] < times[mid] for ref in row["refs"])

    # Facit, rækkefølge i filen og senere resuméer må ikke påvirke valget.
    for msg in corpus["messages"]:
        for key in ("notes", "thread_refs", "expected"):
            msg.pop(key, None)
    corpus["threads"] = [{"navn": "vejret", "beskrivelse": "løbe", "start": "m01"}]
    corpus["messages"].reverse()
    replay = ev.evaluate(corpus)
    assert replay["retrieval_total"] == 0
    assert {r["id"]: r["refs"] for r in replay["per_message"]} == {
        mid: r["refs"] for mid, r in by_id.items()
    }


def test_samtidige_beskeder_kan_ikke_genfinde_hinanden(monkeypatch):
    _isolér_setup(monkeypatch)
    messages = [
        {"id": str(i), "sender": "bjorn", "content": "reservedele til guitaren",
         "ts": f"2026-12-01T10:0{minute}:00+01:00", "thread_refs": ["t1", "t2"],
         "expected": {"relevant_threads": ["t1"]}}
        for i, minute in enumerate((0, 0, 1))
    ]
    rows = ev.evaluate({"messages": messages})
    assert [r["refs"] for r in rows["per_message"]][:2] == [[], []]
    assert set(rows["per_message"][2]["refs"]) == {"0", "1"}
    assert rows["retrieval_hits"] == 1


def test_kun_tidligere_version_af_en_registreret_traad_er_synlig(monkeypatch):
    _isolér_setup(monkeypatch)
    times = [f"2026-12-01T10:0{i}:00+01:00" for i in range(5)]
    old = {"thread_id": "thr-abc123", "topic": "guitar", "status": "active",
           "created_at": times[1], "synopsis": "guitar"}
    updated = dict(old, last_pickup_at=times[3], synopsis="violin")
    corpus = {"messages": [
        {"id": str(i), "ts": ts, "sender": "jarvis",
         "content": "guitar" if i < 3 else "violin"}
        for i, ts in enumerate(times)
    ]}
    rows = ev.evaluate(corpus, thread_snapshots=[updated, old])["per_message"]
    assert [r["refs"] for r in rows] == [[], [], ["thr-abc123"], [], ["thr-abc123"]]


def test_katalog_er_en_saerskilt_maaling(monkeypatch):
    _isolér_setup(monkeypatch)
    corpus = {"messages": [
        {"id": "første", "ts": "2026-12-01T10:00:00+01:00", "sender": "bjorn",
         "content": "guitaren", "expected": {"relevant_threads": ["musik"]}}
    ], "threads": [{"thread_id": "musik", "navn": "guitar"}]}
    assert ev.evaluate(corpus)["retrieval_hits"] == 0
    catalog = ev.evaluate(corpus, catalog=True)
    assert catalog["mode"] == "catalog" and catalog["retrieval_hits"] == 1
    assert ev.evaluate(corpus)["retrieval_hits"] == 0


def test_genbrug_af_fremmed_session_afvises(monkeypatch):
    from core.runtime.db_core import connect

    _isolér_setup(monkeypatch)
    ev.evaluate({"messages": []})
    with connect() as conn:
        conn.execute("UPDATE chat_sessions SET owner_user_id='anden' WHERE session_id=?",
                     (ev.EVAL_SESSION,))
    with pytest.raises(ValueError, match="syntetisk session"):
        ev.evaluate({"messages": []})
    with connect() as conn:
        assert conn.execute("SELECT owner_user_id FROM chat_sessions WHERE session_id=?",
                            (ev.EVAL_SESSION,)).fetchone()[0] == "anden"


@pytest.mark.parametrize("word, stem", [("vejret", "vejr"), ("målingen", "måling")])
def test_danske_boejninger_bevarer_overlap(word, stem):
    from core.services import contextual_resolution as cr

    assert stem in cr._dansk_terms(word) & cr._dansk_terms(stem)
    assert word in cr._dansk_terms(word)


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

    from core.identity import workspace_context as wc
    from core.services import scoped_recall_policy as policy
    from contextvars import ContextVar

    monkeypatch.setattr(wc, "_current_state", ContextVar("p5", default=wc._current_state.get()))
    monkeypatch.setattr(policy, "require_private_scope", policy.require_private_scope)
    # Også kalibreringstestens separate _prepare skal være uden modelkald.
    monkeypatch.setattr("core.services.recall.recall", lambda *a, **kw: {})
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
