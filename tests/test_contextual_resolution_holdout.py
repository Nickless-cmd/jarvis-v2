"""Vagt for det uafhængige holdout-corpus (L4).

Holdout'et er andre samtaler og andre relationer end det longitudinale corpus:
seks nye tråde (drivhus, Island, roman, cykel, feriehus, madplan) og otte
udvidede negative abstention-scenarier. Det er ikke udledt af det
longitudinale corpus og måler derfor generalisering, ikke intern konsistens.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
HOLDOUT = (
    REPO
    / "tests"
    / "fixtures"
    / "contextual_resolution"
    / "2026-12-25-contextual-resolution-holdout-corpus.json"
)
LONGITUDINAL = (
    REPO
    / "tests"
    / "fixtures"
    / "contextual_resolution"
    / "2026-12-24-contextual-resolution-longitudinal-corpus.json"
)


def test_holdout_er_frosset_og_har_36_beskeder_og_8_abstentioner():
    data = json.loads(HOLDOUT.read_text(encoding="utf-8"))
    assert data["frozen"] is True
    assert len(data["messages"]) == 36
    assert len(data["threads"]) == 6
    assert data["coverage"]["must_abstain"] == 8
    assert len(data["expected_results"]["genoptagelser"]) == 11


def test_holdout_sha256_matcher_indholdet():
    data = json.loads(HOLDOUT.read_text(encoding="utf-8"))
    for m in data["messages"]:
        assert hashlib.sha256(m["content"].encode()).hexdigest() == m["sha256"]
    assert data["corpus_sha256"] == "f020af7dcd572114"  # pragma: allowlist secret


def test_holdout_er_uafhaengigt_af_longitudinalt():
    ho = json.loads(HOLDOUT.read_text(encoding="utf-8"))
    lg = json.loads(LONGITUDINAL.read_text(encoding="utf-8"))
    assert {t["thread_id"] for t in ho["threads"]}.isdisjoint(
        {t["thread_id"] for t in lg["threads"]}
    )
    assert {m["id"] for m in ho["messages"]}.isdisjoint(
        {m["id"] for m in lg["messages"]}
    )
    assert {m["content"] for m in ho["messages"]}.isdisjoint(
        {m["content"] for m in lg["messages"]}
    )


def test_entiteter_fanger_koder_og_navne():
    from scripts.eval_relational_signals import _entiteter

    e = _entiteter("kør E-målingen nu og tjek owner_user_id i L1–L4")
    assert "e-måling" in e
    assert "owner_user_id" in e
    assert "l1–l4" in e
