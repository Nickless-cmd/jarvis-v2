"""Dommer-persistering med tidslig proveniens (side-6dbd8ebe29).

Fælder den gamle adfærd: historisk `error` talt som regression, og `unknown`
behandlet som fejl (-> not_solved).
"""
from __future__ import annotations

import json

from core.services import delivery_verdict as dv
from core.services.agent_cli_backend import _test_udfald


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
