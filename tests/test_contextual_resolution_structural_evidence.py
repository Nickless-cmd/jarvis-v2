"""Vagt for strukturel evidens og tidsmæssig isolation i eval-miljøet (26/12-2026).

Beviser at:
1. Seedingen af ``visible_runs``, ``chat_messages.run_id``,
   ``runtime_thread_registry`` og ``runtime_open_loop_signals`` sker gennem de
   eksisterende mekanismer og KUN fra faktiske hændelser (beskeder + tråd-
   deklarationer) — aldrig fra facit. Verificeret mekanisk: fjernes ``expected``
   og ændres ``thread_refs``, er det genererede runtime-input identisk.
2. De to tråd-id-rum (erklærede ``thr-…`` og runtime ``thread-…``) blandes
   ikke — ingen tredje trådautoritet, ingen kunstig sammenlægning.
3. Den kronologiske seeding lader hver tur se kun det der fandtes på
   tidspunktet: ved m01 findes kun T1 (start m01), og antallet af synlige
   tråde vokser monotont.
"""
from __future__ import annotations

import copy

import pytest

from scripts import eval_contextual_resolution as ev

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
    from core.services import scoped_recall_policy as policy

    # ec._setup replaces the live scope function with its synthetic owner.
    monkeypatch.setattr(policy, "require_private_scope", policy.require_private_scope)

    monkeypatch.setenv("HOME", os.environ.get("HOME", ""))
    monkeypatch.setattr(db_core, "DB_PATH", db_core.DB_PATH)
    for navn in _CFG_STIER:
        if hasattr(cfg, navn):
            monkeypatch.setattr(cfg, navn, getattr(cfg, navn))
    import scripts.eval_resolver_calibration as ec

    ec._setup()
    return ec


def _snapshot():
    """De genererede runtime-rækker (uden tilfældige runtime-thread-id'er)."""
    from core.runtime.db_core import connect

    with connect() as conn:
        return {
            "runs": [
                tuple(r)
                for r in conn.execute(
                    "SELECT run_id, session_id, started_at, user_id, status "
                    "FROM visible_runs WHERE run_id LIKE 'eval-run-%' ORDER BY run_id"
                )
            ],
            "msg_run": [
                tuple(r)
                for r in conn.execute(
                    "SELECT message_id, run_id FROM chat_messages "
                    "WHERE session_id = ? ORDER BY message_id",
                    (ev.EVAL_SESSION,),
                )
            ],
            "threads": [
                tuple(r)
                for r in conn.execute(
                    "SELECT name, opened_in_run_id, opened_at, declared_by, status "
                    "FROM runtime_thread_registry ORDER BY name"
                )
            ],
            "loops": [
                tuple(r)
                for r in conn.execute(
                    "SELECT signal_id, status, title, summary, session_id, run_id "
                    "FROM runtime_open_loop_signals ORDER BY signal_id"
                )
            ],
        }


def test_strukturel_seeding_er_uafhaengig_af_facit(monkeypatch):
    """Facit (``expected`` + ``thread_refs``) må ikke forme runtime-input."""
    _isolér_setup(monkeypatch)
    corpus = ev._load_corpus()

    ev._seed_sources(corpus)
    ev._seed_runtime_structure(corpus)
    original = _snapshot()
    assert original["runs"] and original["threads"] and original["loops"]

    mut = copy.deepcopy(corpus)
    for m in mut["messages"]:
        m.pop("expected", None)
        m["thread_refs"] = ["ZZ9"]
    ev._seed_sources(mut)
    ev._seed_runtime_structure(mut)
    muteret = _snapshot()

    assert muteret == original


def test_to_traad_id_rum_holdes_adskilt(monkeypatch):
    """Erklærede ``thr-…`` og runtime ``thread-…`` er forskellige id-rum."""
    _isolér_setup(monkeypatch)
    corpus = ev._load_corpus()
    ev._seed_sources(corpus)
    mapping = ev._seed_runtime_structure(corpus)

    from core.services import cross_session_threads as cst

    declared = {
        str(t.get("thread_id"))
        for t in cst.list_threads()
        if t.get("opened_in_session") == ev.EVAL_SESSION
    }
    runtime_ids = {k for k in mapping if k.startswith("thread-")}
    assert declared and runtime_ids
    assert declared.isdisjoint(runtime_ids)
    assert all(t.startswith("thr-") for t in declared)
    assert all(t.startswith("thread-") for t in runtime_ids)

    from core.runtime.db_core import connect

    with connect() as conn:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(runtime_thread_registry)")}
    assert "session_id" not in cols
    assert "corpus_thread_id" not in cols


def test_aabne_loekker_er_bundet_til_runtime_traad_og_session(monkeypatch):
    """Løkken peger på runtime-tråden (``thread-…``) og sessionen — intet gæt."""
    _isolér_setup(monkeypatch)
    corpus = ev._load_corpus()
    ev._seed_sources(corpus)
    ev._seed_runtime_structure(corpus)

    from core.runtime.db_core import connect

    with connect() as conn:
        rows = conn.execute(
            "SELECT signal_id, thread_id, session_id, run_id, status "
            "FROM runtime_open_loop_signals WHERE session_id = ?",
            (ev.EVAL_SESSION,),
        ).fetchall()
        runtime_ids = {
            r[0]
            for r in conn.execute("SELECT thread_id FROM runtime_thread_registry")
        }
    assert rows
    for sig, th, sess, run, status in rows:
        assert th in runtime_ids
        assert sess == ev.EVAL_SESSION
        assert run.startswith("eval-run-")
        assert status == "open"


def test_kronologisk_seeding_ser_ikke_fremtiden(monkeypatch):
    """Ved m01 findes kun T1; antallet af synlige tråde vokser monotont."""
    _isolér_setup(monkeypatch)
    corpus = ev._load_corpus()

    import scripts.eval_sequential_resolution as es
    from core.services import contextual_resolution as cr
    from core.services import cross_session_threads as cst

    synlige: list[int] = []
    original = cr._thread_candidates

    def spy(query, now):
        synlige.append(len(cst.list_threads(status="active")))
        return original(query, now)

    monkeypatch.setattr(cr, "_thread_candidates", spy)
    es._kronologisk_prepare(corpus)

    assert synlige, "resolveren skal være kaldt"
    assert synlige[0] == 1, "m01 må kun se T1 (start m01)"
    assert synlige == sorted(synlige), "synlige tråde må ikke forsvinde"
    assert synlige[-1] == len(corpus["threads"])


def test_kronologiske_kandidater_afhaenger_ikke_af_facit(monkeypatch):
    """Samme kandidater når ``expected`` fjernes — facit er kun måling."""
    _isolér_setup(monkeypatch)
    corpus = ev._load_corpus()

    import scripts.eval_sequential_resolution as es

    data1, r2t1 = es._kronologisk_prepare(corpus)
    mut = copy.deepcopy(corpus)
    for m in mut["messages"]:
        m.pop("expected", None)
    data2, r2t2 = es._kronologisk_prepare(mut)

    assert len(data1) == len(data2)
    for a, b in zip(data1, data2):
        # runtime-tråd-id'er er tilfældige pr. seeding — sammenlign via den
        # returnerede mapping (corpus-tråd-id), ellers måler vi uuid-støj.
        assert [
            (c.kind, r2t1.get(c.ref, c.ref), round(c.score, 4)) for c in a["kand"]
        ] == [
            (c.kind, r2t2.get(c.ref, c.ref), round(c.score, 4)) for c in b["kand"]
        ]
