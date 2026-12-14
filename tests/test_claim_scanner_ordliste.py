"""Ordlisten i claim_scanner må kun navngive værktøjer der faktisk findes.

Målt 12/12-2026: fem af ti navne i `required_any_of` fandtes ikke i produktet
(`git_commit`, `edit`, `delete_file`, `pytest`, `run_tests`), mens den ægte
commit-vej (`commit_attributed`) manglede helt. Effekten var ikke teoretisk:
«jeg har committet» blev flagged som fabrikeret i 4 af 4 tilfælde hvor
commit'en faktisk var kørt — detektoren fyrede på præcis det den skulle
godkende.
"""

from __future__ import annotations

from core.services.claim_scanner import (
    _WORK_CLAIM_PATTERNS,
    detect_fabricated_work_claims,
)

#: Navne der stod i ordlisten men aldrig har været værktøjer i produktet.
DOEDE_NAVNE = {"git_commit", "edit", "delete_file", "pytest", "run_tests"}


def test_ordlisten_navngiver_ingen_ikke_eksisterende_vaerktoejer():
    for name, _pattern, required in _WORK_CLAIM_PATTERNS:
        doede = set(required) & DOEDE_NAVNE
        assert not doede, f"mønster {name!r} peger på ikke-eksisterende værktøjer: {doede}"


def test_committed_kender_den_aegte_commit_vej():
    """Uden `commit_attributed` fyrer mønstret på hver ægte commit."""
    committed = [req for name, _p, req in _WORK_CLAIM_PATTERNS if name == "committed"][0]
    assert "commit_attributed" in committed

    claims = detect_fabricated_work_claims(
        "Fixet er committet og pushet.", ["commit_attributed"]
    )
    assert claims == [], "en kørt commit må ikke flagges som fabrikeret"


def test_fyrer_stadig_naar_vaerktoejet_mangler():
    """Værnet må ikke blive tandløst: uden noget værktøj skal den stadig fyre."""
    claims = detect_fabricated_work_claims("Fixet er committet og pushet.", [])
    assert claims, "en commit-påstand uden commit-kald skal stadig fanges"
    assert claims[0].pattern_name == "committed"


def test_filskrivning_kendes_ogsaa_uden_bash():
    """memory_upsert_section og flag_side_task skriver — de skal tælle som evidens."""
    for tool in ("memory_upsert_section", "flag_side_task", "update_side_task"):
        claims = detect_fabricated_work_claims(
            "Målingen er skrevet ind i noten.", [tool]
        )
        assert claims == [], f"{tool} skriver, men blev ikke anerkendt som evidens"
