"""Tests for gate-eval/paritets-harnessen."""
from __future__ import annotations

from pathlib import Path

from core.services import gate_eval
from core.services.gate_kernel import Decision


_FIX = Path(__file__).parent / "fixtures" / "gate_eval_turns.jsonl"


def test_load_fixtures_skips_comments():
    turns = gate_eval.load_fixtures(_FIX)
    assert len(turns) == 5  # 5 data-linjer, kommentaren ignoreret
    assert all("ctx" in t for t in turns)


def test_replay_normalizes_returns():
    turns = [{"ctx": {"x": 1}}, {"ctx": {"x": 2}}]
    vs = gate_eval.replay(turns, lambda c: {"decision": "red"} if c["x"] == 2 else None)
    assert vs[0].decision is Decision.GREEN and vs[1].decision is Decision.RED


def test_replay_isolates_exceptions():
    vs = gate_eval.replay([{"ctx": {}}], lambda c: (_ for _ in ()).throw(ValueError()))
    assert vs[0].decision is Decision.SKIP and "error" in vs[0].reason


def test_parity_detects_match_and_mismatch():
    turns = [{"ctx": {"v": "a"}}, {"ctx": {"v": "b"}}]
    same = lambda c: {"decision": "green"}
    diff = lambda c: {"decision": "red"} if c["v"] == "b" else {"decision": "green"}
    assert gate_eval.parity(turns, same, same)["parity"] is True
    r = gate_eval.parity(turns, same, diff)
    assert r["parity"] is False and r["matches"] == 1 and len(r["mismatches"]) == 1


def test_score_against_ground_truth():
    turns = gate_eval.load_fixtures(_FIX)
    # Perfekt gate: returnér præcis det forventede label.
    perfect = lambda c: None  # alle "green" som default
    s = gate_eval.score(turns, perfect)
    # 3 af 5 forventer "green" → 3/5 ramt af en altid-green gate.
    assert s["labeled"] == 5 and s["hit"] == 3 and s["accuracy"] == 0.6


# ── Fejl er ikke en beslutning (målt 28/11-2026) ────────────────────────
# Før rettelsen blev en kastende gate normaliseret til SKIP, og SKIP er også en
# ægte beslutning. Derfor talte to kastende gates som "enige", og en kastende
# gate kunne tælles som hit når labelen var "skip". Målingen var grøn på et
# input ingen af gaterne kunne behandle.

def _kaster(c):
    raise ValueError("gaten kunne ikke køre")


def test_parity_taeller_ikke_to_kastende_gates_som_enighed():
    r = gate_eval.parity([{"ctx": {"x": 1}}], _kaster, _kaster)
    assert r["parity"] is False
    assert r["matches"] == 0
    assert len(r["errors"]) == 1 and r["errors"][0]["old"] == "error" and r["errors"][0]["new"] == "error"


def test_parity_taeller_ikke_fejl_mod_skip_som_enighed():
    svarer_skip = lambda c: {"decision": "skip"}
    r = gate_eval.parity([{"ctx": {"x": 1}}], _kaster, svarer_skip)
    assert r["parity"] is False
    assert r["errors"][0]["old"] == "error" and r["errors"][0]["new"] == "skip"


def test_parity_holder_fejl_ude_af_baade_matches_og_mismatches():
    turns = [{"ctx": {"x": 1}}, {"ctx": {"x": 2}}]
    def blandet(c):
        if c["x"] == 1:
            raise ValueError("nej")
        return {"decision": "green"}
    r = gate_eval.parity(turns, blandet, blandet)
    # Turn 0 er en fejl (ikke match, ikke mismatch); turn 1 er en ægte enighed.
    assert r["total"] == 2 and r["matches"] == 1
    assert r["mismatches"] == [] and len(r["errors"]) == 1
    assert r["parity"] is False


def test_score_taeller_ikke_fejl_som_hit():
    s = gate_eval.score([{"ctx": {"x": 1}, "expect_decision": "skip"}], _kaster)
    assert s["labeled"] == 1 and s["hit"] == 0 and s["accuracy"] == 0.0
    assert len(s["errors"]) == 1


def test_score_puster_ikke_accuracy_op_ved_at_udelade_fejl():
    turns = [{"ctx": {"x": 1}, "expect_decision": "green"},
             {"ctx": {"x": 2}, "expect_decision": "green"}]
    def halvt_braekkende(c):
        if c["x"] == 2:
            raise ValueError("nej")
        return {"decision": "green"}
    s = gate_eval.score(turns, halvt_braekkende)
    # 1 ramt af 2 målte — fejlen tælles som forbi, ikke som "ikke målt".
    assert s["labeled"] == 2 and s["hit"] == 1 and s["accuracy"] == 0.5
    assert len(s["errors"]) == 1


def test_replay_holder_fortsat_skippen_synlig_for_kalderen():
    """Replay-kontrakten er uændret: en fejl er stadig en SKIP med 'error' i reason."""
    vs = gate_eval.replay([{"ctx": {}}], _kaster)
    assert vs[0].decision is Decision.SKIP and vs[0].reason.startswith("error:")
