"""Vagt for Contextual Resolution-specifikationen og de frosne corpora.

Specifikationen ligger i docs/specs/ (autoritativt implementeringsgrundlag).
Corpora ligger i tests/fixtures/contextual_resolution/ med verificerede hashes.
Vagterne dokumenterer corpusintegritet og specifikationskrav — ikke funktionel
Contextual Resolution eller faktisk retrieval-isolation.
Retrieval-isolation er et eksplicit negativt testkrav (L4 §6) — eksisterende
scope-kontrol i kaldskæden er positiv evidens, men erstatter ikke isolationstests.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SPECS = REPO / "docs" / "specs"
FIXTURES = REPO / "tests" / "fixtures" / "contextual_resolution"

CORPUS = FIXTURES / "2026-12-24-contextual-resolution-corpus.json"
LONGITUDINAL = FIXTURES / "2026-12-24-contextual-resolution-longitudinal-corpus.json"

SPEC_FILES = [
    "2026-12-24-contextual-resolution.md",
    "2026-12-24-L1-contextual-resolution-kerne.md",
    "2026-12-24-L2-chat-mode.md",
    "2026-12-24-L3-code-mode.md",
    "2026-12-24-L4-maaleplan-og-corpus.md",
    "2026-12-24-contextual-resolution-self-review.md",
    "2026-12-24-regressionsscenarie-genstart-af-afsluttet-designfase.md",
]


def test_specifikationen_findes_i_docs_specs():
    for name in SPEC_FILES:
        assert (SPECS / name).is_file(), f"mangler docs/specs/{name}"


def test_corpus_sha256_matcher_indholdet():
    data = json.loads(CORPUS.read_text(encoding="utf-8"))
    assert data["antal"] == 32
    assert len(data["opgaver"]) == 32
    for opgave in data["opgaver"]:
        assert hashlib.sha256(opgave["prompt"].encode()).hexdigest() == opgave["sha256"]


def test_longitudinalt_corpus_sha256_matcher_indholdet():
    data = json.loads(LONGITUDINAL.read_text(encoding="utf-8"))
    assert data["frozen"] is True
    assert len(data["messages"]) == 65
    assert len(data["threads"]) == 9
    for besked in data["messages"]:
        assert hashlib.sha256(besked["content"].encode()).hexdigest() == besked["sha256"]
    assert data["corpus_sha256"] == "8359bc1af18cb3c8"  # pragma: allowlist secret


def test_corpora_er_anonymiserede_uden_identiteter():
    for path in (CORPUS, LONGITUDINAL):
        text = path.read_text(encoding="utf-8")
        assert "en dansk by" in text
        assert not re.search(r"\b\d{17,19}\b", text), "Discord-id-lignende identifikator i corpus"


def test_retrieval_isolation_er_eksplicit_negativt_krav():
    l4 = (SPECS / "2026-12-24-L4-maaleplan-og-corpus.md").read_text(encoding="utf-8")
    assert "Isolations-tests" in l4
    assert "Fremmed session-ID" in l4
    assert "Manglende scope" in l4
    assert "Både owner- og workspace-isolation" in l4


def test_regressionsscenariet_er_i_testgrundlaget():
    scenarie = (SPECS / "2026-12-24-regressionsscenarie-genstart-af-afsluttet-designfase.md").read_text(
        encoding="utf-8"
    )
    assert "genstart af en afsluttet designfase" in scenarie.lower()
    assert "P0–P5" in scenarie
    assert "regression" in scenarie.lower()


def test_p0_p5_raekkefoelgen_og_baseline_er_fastholdt():
    l4 = (SPECS / "2026-12-24-L4-maaleplan-og-corpus.md").read_text(encoding="utf-8")
    assert "P0" in l4 and "P5" in l4
    assert "Mål baseline før implementering" in l4
