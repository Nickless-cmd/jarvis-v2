"""Fase E: leverance-dommen må ikke kunne gætte sig til et ja.

Hvad testene fæstner
--------------------
Dommeren er et model-kald, og et model-kald kan fejle på fire måder: det kan
kaste, svare tomt, svare uden JSON, eller svare med en dom der ikke findes i
skalaen. Alle fire har samme krav: resultatet skal være ``unverifiable`` —
ikke ``solved``, og ikke et fravær der kan læses som «intet at bemærke».

Det er samme kontrakt som ``unknown`` i værktøjsresultaterne og
``insufficient`` i genoptag-dommen. Et svar der ikke findes må ikke arves som
et svar.

Den anden ting der fæstnes: et fravær er ikke et nul. Et læsende run har
intet worktree at måle i, og et spor der ikke kunne parses har ingen
testudfald. Skrives det som «ingen ændringer» og «ingen tests», lyver
evidensen over for den dommer der skal bygge på den.
"""

from __future__ import annotations

import json

import pytest

from core.services import delivery_verdict as dv


def _evidens(**over) -> dict:
    grund = dv.gather_delivery_evidence(
        mandate="Ret knækket i checkout-flowet og tilføj en regressionstest.",
        provider="codex-cli",
        model="default",
        delivery_text="Jeg har rettet knækket og tilføjet testen.",
        changed_files=["core/checkout.py", "tests/test_checkout.py"],
        files_measured=True,
        test_results=[{"command": "pytest tests/test_checkout.py", "outcome": "ok"}],
        stream_parsed=True,
    )
    grund.update(over)
    return grund


def _svar(monkeypatch, indhold: str) -> None:
    """Lad dommeren svare med rå tekst — uden at røre en model."""
    import core.context.compact_llm as cl

    monkeypatch.setattr(cl, "call_compact_llm", lambda *a, **k: indhold)


# ── niveau 1: de fire domme ────────────────────────────────────────────────


def test_en_dom_i_skalaen_bæres_uaendret_ud(monkeypatch):
    _svar(monkeypatch, '{"verdict": "partial", "reason": "testen mangler"}')
    dom = dv.judge_delivery(_evidens())
    assert dom["verdict"] == dv.PARTIAL
    assert dom["reason"] == "testen mangler"


def test_solved_kraever_at_dommeren_faktisk_siger_det(monkeypatch):
    _svar(monkeypatch, '{"verdict": "solved", "reason": "begge krav opfyldt"}')
    assert dv.judge_delivery(_evidens())["verdict"] == dv.SOLVED


# ── niveau 2: de fire måder dommeren kan svigte på ─────────────────────────


def test_en_dommer_der_kaster_giver_ikke_et_ja(monkeypatch):
    import core.context.compact_llm as cl

    def _kast(*a, **k):
        raise RuntimeError("provider nede")

    monkeypatch.setattr(cl, "call_compact_llm", _kast)
    dom = dv.judge_delivery(_evidens())
    assert dom["verdict"] == dv.UNVERIFIABLE
    assert dom["reason"] == "judge_unavailable"


def test_et_tomt_svar_er_ikke_et_ja(monkeypatch):
    _svar(monkeypatch, "")
    dom = dv.judge_delivery(_evidens())
    assert dom["verdict"] == dv.UNVERIFIABLE
    assert dom["reason"] == "judge_empty"


def test_svar_uden_json_er_ikke_et_ja(monkeypatch):
    _svar(monkeypatch, "Det ser fint ud, den har løst opgaven.")
    dom = dv.judge_delivery(_evidens())
    assert dom["verdict"] == dv.UNVERIFIABLE
    assert dom["reason"] == "judge_unparsed"


def test_en_dom_uden_for_skalaen_arves_ikke(monkeypatch):
    """«almost» eller «ok» er ikke en næsten-godkendelse — det er intet svar."""
    _svar(monkeypatch, '{"verdict": "almost_solved", "reason": "næsten"}')
    dom = dv.judge_delivery(_evidens())
    assert dom["verdict"] == dv.UNVERIFIABLE
    assert dom["reason"] == "verdict_out_of_scale"


# ── niveau 3: evidensen må ikke gøre et fravær til et nul ──────────────────


def test_umaalte_filer_skrives_som_umaalt_ikke_som_rent():
    ev = _evidens(changed_files=[], files_measured=False)
    tekst = dv._evidensblok(ev)
    assert "IKKE MÅLT" in tekst
    # Det er den POSITIVE påstand der ikke må stå: at træet VAR rent. Ordets
    # blotte tilstedeværelse er ikke nok at måle på — forklaringen siger med
    # rette at en git-fejl «ikke er det samme som et rent træ».
    assert "worktreet var rent" not in tekst.lower(), (
        f"et umålt træ blev beskrevet som rent: {tekst!r}"
    )


def test_et_urent_tree_skrives_som_rent_naar_det_er_maalt():
    ev = _evidens(changed_files=[], files_measured=True)
    tekst = dv._evidensblok(ev)
    assert "rent" in tekst.lower()
    assert "IKKE MÅLT" not in tekst


def test_et_ulaest_spor_goer_testfraværet_meningsloest():
    ev = _evidens(stream_parsed=False, test_results=[])
    tekst = dv._evidensblok(ev)
    assert "KUNNE IKKE LÆSES" in tekst


def test_uafklarede_kald_naevnes_ved_navn():
    ev = _evidens(unresolved_actions=[{"tool": "Bash", "id": "x"}])
    assert "Bash" in dv._evidensblok(ev)


# ── niveau 4: agentens tekst er en påstand, ikke evidens ───────────────────


def test_prompten_maerker_agentens_tekst_som_paastand():
    tekst = dv._prompt(_evidens())
    assert "PÅSTAND" in tekst
    assert "ikke evidens" in tekst
    # Mandatet skal med — det er det dommen måles imod.
    assert "checkout-flowet" in tekst


def test_prompten_naevner_alle_fire_domme():
    tekst = dv._prompt(_evidens())
    for dom in dv.VERDICTS:
        assert dom in tekst, f"dommen {dom} mangler i prompten"


# ── niveau 5: kæden gennem ruten ───────────────────────────────────────────


def test_testudfald_udledes_af_sporet_ikke_af_teksten(monkeypatch):
    """Dommen må ikke bygge på hvad agenten SIGER om sine tests.

    Agenten siger «alle tests er grønne»; sporet viser et testkald der
    fejlede. Det er sporet der skal stå i den prompt dommeren får.
    """
    import core.context.compact_llm as cl

    fanget: dict = {}

    def _fang(prompt, *a, **k):
        fanget["prompt"] = prompt
        return '{"verdict": "not_solved", "reason": "testkaldet fejlede"}'

    monkeypatch.setattr(cl, "call_compact_llm", _fang)
    uses = [{"id": "u1", "name": "Bash", "input": {"command": "pytest tests/x.py"}}]
    results = [{"tool_use_id": "u1", "is_error": True}]
    dom = dv.delivery_verdict_for_cli_run(
        mandate="kør testene",
        provider="codex-cli",
        model="default",
        delivery_text="Alle tests er grønne.",
        tool_uses=uses,
        tool_results=results,
        stream_parsed=True,
        changed_files=[],
        files_measured=True,
    )
    assert dom["verdict"] == dv.NOT_SOLVED
    assert "pytest tests/x.py" in fanget["prompt"], "testkommandoen nåede ikke frem"
    assert "→ error" in fanget["prompt"], (
        f"testudfaldet blev ikke udledt af sporet: {fanget['prompt'][:600]!r}"
    )
