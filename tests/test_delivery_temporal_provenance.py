"""Dommer-persistering med tidslig proveniens (side-6dbd8ebe29).

Fælder den gamle adfærd: historisk `error` talt som regression, og `unknown`
behandlet som fejl (-> not_solved).
"""
from __future__ import annotations

import json

import pytest

from core.services import delivery_verdict as dv
from core.services.agent_cli_backend import _test_udfald


@pytest.fixture(autouse=True)
def _dommer_budget(monkeypatch):
    """Disse tests måler dommerens logik, ikke dens budgetgate.

    (7/12-2026) Gaten er fail-closed, så uden et loft ville hver dom her blive
    ``judge_budget_denied`` — og testene ville måle gaten i stedet for det de
    er skrevet til.
    """
    monkeypatch.setattr(dv, "_judge_cap_usd", lambda: 10.0)
    monkeypatch.setattr(dv, "_judge_spend_today", lambda: 0.0)


def _use(i, cmd, name="Bash"):
    return {"id": f"t{i}", "name": name, "input": {"command": cmd}}


def _res(i, is_error, content="out"):
    return {"tool_use_id": f"t{i}", "is_error": is_error, "content": content}


def _fake_judge(prompt: str, **_):
    """Dommer der læser prompten: en usvækket `→ error` er en regression."""
    for linje in prompt.splitlines():
        if "→ error" in linje and "afløst" not in linje:
            return '{"verdict": "not_solved", "reason": "regression"}'
    if "UAFKLARET MÅLING" in prompt:
        return '{"verdict": "not_solved", "reason": "intet svar"}'
    return '{"verdict": "solved", "reason": "grøn"}'


def _dom(monkeypatch, tests):
    monkeypatch.setattr(dv, "_call_judge_model", _fake_judge)
    ev = dv.gather_delivery_evidence(
        mandate="m", provider="p", model="x", delivery_text="d",
        changed_files=["a.py"], files_measured=True, test_results=tests,
        stream_parsed=True)
    return dv.judge_delivery(ev)


def test_proveniens_paa_testkald():
    uses = [_use(0, "pytest tests/a.py::t -x"), {"id": "e", "name": "Edit", "input": {}},
            _use(1, "pytest tests/a.py::t")]
    res = [_res(0, True, "FAILED"), _res(1, False, "1 passed")]
    t = _test_udfald(uses, res)
    assert [x["seq"] for x in t] == [0, 1]
    assert t[0]["identity"] == t[1]["identity"] == "tests/a.py::t"
    assert (t[0]["code_rev"], t[1]["code_rev"]) == (0, 1)
    assert t[0]["outcome"] == "error" and t[1]["outcome"] == "ok"
    assert "passed" in t[1]["output"]


def test_a_roed_foer_groen_giver_solved(monkeypatch):
    uses = [_use(0, "pytest tests/a.py"), {"id": "e", "name": "Edit", "input": {}},
            _use(1, "pytest tests/a.py")]
    tests = _test_udfald(uses, [_res(0, True), _res(1, False)])
    assert dv.assess_test_state(tests)["overall"] == "green"
    dom = _dom(monkeypatch, tests)
    assert dom["verdict"] == dv.SOLVED and dom["action"] == "integrate"


def test_b_unknown_giver_insufficient_evidence(monkeypatch):
    tests = _test_udfald([_use(0, "npm test")], [])  # aldrig svar
    assert tests[0]["outcome"] == "unknown"
    assert dv.assess_test_state(tests)["overall"] == dv.INSUFFICIENT_EVIDENCE
    dom = _dom(monkeypatch, tests)
    assert dom["verdict"] == dv.INSUFFICIENT_EVIDENCE != dv.NOT_SOLVED
    assert dom["action"] == "investigate"


def test_c_reel_regression_efter_groen_er_not_solved(monkeypatch):
    uses = [_use(0, "pytest a.py"), {"id": "e", "name": "Edit", "input": {}},
            _use(1, "pytest a.py")]
    tests = _test_udfald(uses, [_res(0, False), _res(1, True)])
    a = dv.assess_test_state(tests)
    assert a["overall"] == "failing" and a["tests"][0]["state"] == "regression"
    dom = _dom(monkeypatch, tests)
    assert dom["verdict"] == dv.NOT_SOLVED and dom["action"] == "reject"


def test_historiske_errors_bevares():
    tests = _test_udfald([_use(0, "pytest a.py"), _use(1, "pytest a.py")],
                         [_res(0, True), _res(1, False)])
    h = dv.assess_test_state(tests)["tests"][0]["history"]
    assert [x["outcome"] for x in h] == ["error", "ok"]
    ev = dv.durabel_evidens(dv.gather_delivery_evidence(
        mandate="m", provider="p", model="x", delivery_text="d", test_results=tests))
    assert ev["test_assessment"]["overall"] == "green"
    assert len(ev["test_results"]) == 2
    json.dumps(ev)


def _kald(seq, outcome, code_rev, ident="tests/a.py::t"):
    return {"seq": seq, "identity": ident, "outcome": outcome, "code_rev": code_rev}


def test_samme_kodetilstand_er_ikke_en_afloesning():
    """Fælder den gamle adfærd: `ok` på SAMME kode-rev som den røde blev
    skrevet som "afløst". Uden en kodeændring mellem de to kald er den grønne
    en ustabil måling, ikke bevis for at fejlen er løst."""
    a = dv.assess_test_state([_kald(0, "error", 3), _kald(1, "ok", 3)])
    t = a["tests"][0]
    assert t["state"] == "flaky_recovered", t
    assert "afløst" not in t["reason"]
    assert "ingen kodeændring" in t["reason"]
    assert a["overall"] == "green"
    # Historikken bevares uanset klassifikationen.
    assert [x["outcome"] for x in t["history"]] == ["error", "ok"]


def test_aendret_kodetilstand_er_en_afloesning():
    """Fix-mønstret skal stadig virke: rød, ret koden, grøn."""
    t = dv.assess_test_state([_kald(0, "error", 3), _kald(1, "ok", 4)])["tests"][0]
    assert t["state"] == "red_then_green"
    assert "afløst" in t["reason"]


def test_ukendt_kodetilstand_er_ikke_en_bevist_afloesning():
    """(7/12-2026) GPT's indvending: uden sammenlignelig kodetilstand kunne en
    grøn test stadig skrives som afløsning. Den kan være et fix, men kan lige
    så godt være en ustabil test — dommen må ikke påstå det ene eller det
    andet. Tilstanden er derfor hverken `red_then_green` eller `green`."""
    a = dv.assess_test_state([_kald(0, "error", None), _kald(1, "ok", None)])
    t = a["tests"][0]
    assert t["state"] == "red_then_green_unverified", t
    assert "ikke bevist" in t["reason"]
    assert "afløst" not in t["reason"]
    # En uverificeret afløsning tæller ikke som grøn evidens.
    assert a["overall"] == dv.INSUFFICIENT_EVIDENCE


def test_flaky_efter_roed_taeller_ikke_som_regression():
    """En ustabil måling er ikke en regression og ikke en rød, der står fast."""
    a = dv.assess_test_state([_kald(0, "ok", 1), _kald(1, "error", 2),
                              _kald(2, "ok", 2)])
    assert a["overall"] == "green"
    assert a["tests"][0]["state"] == "flaky_recovered"



def test_delvist_maalte_tests_skjules_ikke_af_en_groen():
    """(7/12-2026) GPT's anden indvending: den samlede dom gav `green` blot én
    identitet var grøn, så en uverificeret afløsning i en ANDEN test forsvandt.
    Hans eksempel: A = error(rev=None) → ok(rev=1), B = ok. A er korrekt
    `red_then_green_unverified`, men `overall` var `green`.

    `green` kræver nu at ALLE identiteter er fuldt grønne. Er blot én
    uafklaret, er dommen `green_partial` — observeret grønt, ikke bevist
    grønt for hele billedet.
    """
    a = dv.assess_test_state([
        _kald(0, "error", None, ident="tests/a.py::uafklaret"),
        _kald(1, "ok", 1, ident="tests/a.py::uafklaret"),
        _kald(2, "ok", 1, ident="tests/b.py::groen"),
    ])
    stater = {p["identity"]: p["state"] for p in a["tests"]}
    assert stater["tests/a.py::uafklaret"] == "red_then_green_unverified", stater
    assert stater["tests/b.py::groen"] == "green", stater
    assert a["overall"] == "green_partial", a["overall"]
    assert a["overall"] != "green"


def test_kun_fuldt_groenne_identiteter_giver_green():
    """Modstykket: er hver identitet fuldt grøn, skal dommen stadig være grøn."""
    a = dv.assess_test_state([
        _kald(0, "ok", 1, ident="tests/a.py::et"),
        _kald(1, "ok", 1, ident="tests/b.py::to"),
    ])
    assert a["overall"] == "green", a["overall"]


def test_umalt_test_skjules_ikke_af_en_groen():
    """En test der kun er `unknown` er heller ikke fuldt grøn — den må ikke
    forsvinde bag en anden tests grønne resultat."""
    a = dv.assess_test_state([
        _kald(0, "unknown", 1, ident="tests/a.py::umalt"),
        _kald(1, "ok", 1, ident="tests/b.py::groen"),
    ])
    assert a["overall"] == "green_partial", a["overall"]
