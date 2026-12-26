"""Vagt for acceptcorpus (26/12-2026) — frosset, versionsbundet og urørt.

Acceptcorpus er det nye, urørte målepunkt for relationel evidens på tværs af
kilder. Det må ikke evalueres eller kalibreres på før den endelige kandidat er
valgt (L4-reglen om facit-lækage). Denne fil binder hashen til indholdet, så en
senere redigering af en besked eller et forventet svar afsløres med det samme.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
FIXTURES = REPO / "tests" / "fixtures" / "contextual_resolution"
ACCEPTANCE = FIXTURES / "2026-12-26-acceptance-corpus.json"
HOLDOUT = FIXTURES / "2026-12-25-contextual-resolution-holdout-corpus.json"
LONGITUDINAL = FIXTURES / "2026-12-24-contextual-resolution-longitudinal-corpus.json"


def _data() -> dict:
    return json.loads(ACCEPTANCE.read_text(encoding="utf-8"))


def test_acceptcorpus_er_frosset_med_versionsbundet_hash():
    """corpus_sha256 er sha256 over beskederne (samme konvention som holdout)."""
    data = _data()
    assert data["frozen"] is True
    assert len(data["messages"]) == 30
    assert len(data["threads"]) == 7
    beregnet = hashlib.sha256(
        json.dumps(data["messages"], sort_keys=True).encode()
    ).hexdigest()[:16]
    assert data["corpus_sha256"] == beregnet


def test_hver_besked_har_korrekt_sha256():
    data = _data()
    for m in data["messages"]:
        assert hashlib.sha256(m["content"].encode()).hexdigest() == m["sha256"]
    assert len({m["sha256"] for m in data["messages"]}) == len(data["messages"])


def test_acceptcorpus_er_uafhaengigt_af_de_to_andre_corpora():
    ac = _data()
    ho = json.loads(HOLDOUT.read_text(encoding="utf-8"))
    lg = json.loads(LONGITUDINAL.read_text(encoding="utf-8"))
    assert {t["thread_id"] for t in ac["threads"]}.isdisjoint(
        {t["thread_id"] for t in ho["threads"]} | {t["thread_id"] for t in lg["threads"]}
    )
    assert {m["id"] for m in ac["messages"]}.isdisjoint(
        {m["id"] for m in ho["messages"]} | {m["id"] for m in lg["messages"]}
    )
    assert {m["content"] for m in ac["messages"]}.isdisjoint(
        {m["content"] for m in ho["messages"]} | {m["content"] for m in lg["messages"]}
    )


def test_daekningen_matcher_indholdet():
    data = _data()
    cov = data["coverage"]
    ms = data["messages"]
    assert cov["antal_beskeder"] == len(ms)
    assert cov["antal_spor"] == len(data["threads"])
    assert cov["must_abstain"] == sum(
        1 for m in ms if m["expected"].get("must_abstain")
    )
    assert cov["flere_relationer"] == sum(
        1 for m in ms if len(m["expected"].get("relevant_threads") or []) > 1
    )
    assert cov["sender_authority_none"] == sum(
        1 for m in ms if m.get("sender") != "bjorn"
    )
    # Egentlige modeskift (chat<->code) tælles adskilt fra overgange omkring
    # autonome runs, så begge tal er reproducerbare fra beskedlisten.
    assert cov["modeskift"] == sum(
        1
        for i, m in enumerate(ms)
        if i
        and ms[i - 1].get("mode") != "autonomous"
        and m.get("mode") != "autonomous"
        and m.get("mode") != ms[i - 1].get("mode")
    )
    assert cov["autonome_overgange"] == sum(
        1
        for i, m in enumerate(ms)
        if i
        and (m.get("mode") == "autonomous" or ms[i - 1].get("mode") == "autonomous")
        and m.get("mode") != ms[i - 1].get("mode")
    )
    assert cov["autonome_resultater"] == sum(
        1 for m in ms if m.get("mode") == "autonomous"
    )


def test_acceptcorpus_er_ikke_koblet_til_eval_harnessen_endnu():
    """Ingen facit-lækage: den isolerede eval-harness må ikke pege på acceptcorpus."""
    from scripts import eval_contextual_resolution as ev

    assert ev._load_corpus().get("corpus_id") != _data().get("corpus_id")


def test_acceptcorpus_indeholder_ingen_identiteter():
    import re

    tekst = ACCEPTANCE.read_text(encoding="utf-8")
    assert not re.search(r"\b\d{17,19}\b", tekst), "Discord-id-lignende identifikator"
