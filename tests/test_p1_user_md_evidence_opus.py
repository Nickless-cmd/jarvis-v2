"""Opus (26/12-2026, side-a16492167e H1/H2): hvem skriver USER.md, og kontrolleres modellens eksplicit/bekræftet/udledt-etiket mod brugerens ord?

Isoleret runtime, ingen modelkald: `_persist_memory_candidates` kaldes med syntetiske model-svar. Kun karakterisering af dagens adfærd.
"""
from __future__ import annotations

import pytest

from core.identity import candidate_workflow as cw
from core.runtime.db import list_runtime_contract_candidates
from core.services import end_of_run_memory_consolidation as eorm

LINE = "- Bjørn foretrækker altid korte svar uden tabeller (SYNTETISK-MARKØR-7)"


def _item(evidence: str, line: str = LINE) -> dict[str, str]:
    return {"target": "USER.md", "kind": "preference", "confidence": "high", "evidence": evidence, "request": "",
            "summary": "Foretrækker korte svar", "reason": "Syntetisk", "line": line}


def _cands(marker: str):
    return [c for c in list_runtime_contract_candidates(candidate_type="preference_update", target_file="USER.md", limit=50)
            if marker in str(c.get("proposed_value") or "")]


def test_model_label_explicit_is_not_checked_against_the_users_words(isolated_runtime):
    """H1: brugerens besked i turen indeholder INTET om korte svar; modellen etiketterer alligevel «explicit». Etiketten bliver `user-explicit` / `explicit_user_statement`."""
    persisted = eorm._persist_memory_candidates(items=[_item("explicit")], session_id="s-opus-1", run_id="r-opus-1")
    assert len(persisted) == 1
    c = _cands("SYNTETISK-MARKØR-7")[0]
    print("H1", c.get("source_kind"), c.get("evidence_class"), c.get("status"), c.get("canonical_key"))
    assert (c["source_kind"], c["evidence_class"], c["status"]) == ("user-explicit", "explicit_user_statement", "proposed")
    # den eneste kontrol i skriveren er etiketten selv: `_persist_memory_candidates` tager slet ikke brugerens tekst som argument
    import inspect
    assert "user_message" not in inspect.signature(eorm._persist_memory_candidates).parameters


@pytest.mark.parametrize("evidence", ["explicit", "confirmed", "inferred"])
def test_auto_apply_eligibility_by_label_alone(isolated_runtime, evidence):
    eorm._persist_memory_candidates(items=[_item(evidence, LINE + f" [{evidence}]")], session_id="s-opus-2", run_id="r-opus-2")
    c = [x for x in _cands("SYNTETISK-MARKØR-7") if evidence in x["proposed_value"]][0]
    eligible = cw._candidate_eligible_for_auto_apply(c)
    print("H1-eligibility", evidence, "->", eligible, "|", c["evidence_class"], c["source_kind"])
    # målt: kun «explicit» er egnet efter prædikatet; «confirmed» fanges af readiness-trinnet, «inferred» er udenfor (talt, ikke skrevet)
    assert eligible is (evidence == "explicit")


def test_inferred_line_is_promoted_when_the_same_line_appears_in_another_session(isolated_runtime):
    """H2: «udledt» skrives først når samme konklusion (samme linje-hash) optræder i en ANDEN session. Der kontrolleres ikke at session 2 er uafhængig (kun at session_id er forskelligt)."""
    line = LINE + " [rep]"
    eorm._persist_memory_candidates(items=[_item("inferred", line)], session_id="s-A", run_id="r-A")
    first = [c for c in _cands("SYNTETISK-MARKØR-7") if "[rep]" in c["proposed_value"]]
    assert [cw._candidate_eligible_for_auto_apply(c) for c in first] == [False]
    eorm._persist_memory_candidates(items=[_item("inferred", line)], session_id="s-B", run_id="r-B")
    second = [c for c in _cands("SYNTETISK-MARKØR-7") if "[rep]" in c["proposed_value"] and c["session_id"] == "s-B"][0]
    print("H2", second["source_kind"], second["evidence_class"], cw._candidate_eligible_for_auto_apply(second))
    assert (second["source_kind"], second["evidence_class"]) == ("runtime-inference", "repeated_cross_session")
    assert cw._candidate_eligible_for_auto_apply(second) is True


@pytest.mark.parametrize("evidence", ["explicit", "confirmed", "inferred"])
def test_central_memory_promotion_gate_verdict_by_label(isolated_runtime, evidence):
    """Kører HELE `_should_auto_apply` (Centralens memory_promotion_gate) på en kandidat uden støtte i turen. Karakteriserer dagens afgørelse; ændrer ingen adfærd."""
    eorm._persist_memory_candidates(items=[_item(evidence, LINE + f" [g-{evidence}]")], session_id="s-gate", run_id="r-gate")
    c = [x for x in _cands("SYNTETISK-MARKØR-7") if f"[g-{evidence}]" in x["proposed_value"]][0]
    verdict = cw._should_auto_apply(c, "user_md")
    print("GATE", evidence, "->", verdict)
    assert verdict is (evidence == "explicit")
