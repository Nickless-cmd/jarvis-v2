"""Kæden parse -> normaliser -> _laes_evidens/_test_udfald -> durabel evidens, for claude, codex og agy.

Fixturen ``SYNTHETIC_native_shape_read_evidence.json`` er KONSTRUERET i native
form og er ikke en capture. De ægte AGY-captures (``agy_stream_*.ndjson``) er
uændrede: deres ``echo TEST123`` giver med rette ``laes_evidens == 0`` og
``test_udfald == 0``.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

FIX = Path(__file__).parent / "fixtures"
DOC = json.loads((FIX / "SYNTHETIC_native_shape_read_evidence.json").read_text())
SCENARIOS = DOC["scenarios"]


def _kaede(sc):
    from core.services.agent_cli_backend import _laes_evidens, _spor_fra_stdout, _test_udfald
    from core.services.delivery_verdict import durabel_evidens, gather_delivery_evidence

    uses, results, parsed = _spor_fra_stdout(sc["provider"], "\n".join(sc["stdout_lines"]))
    assert parsed, "strømmen skal kunne parses"
    laest = _laes_evidens(uses, results)
    tests = _test_udfald(uses, results)
    ev = gather_delivery_evidence(
        mandate="m", provider=sc["provider"], model="x", delivery_text="d",
        test_results=tests, read_evidence=laest, stream_parsed=True,
    )
    return uses, results, laest, tests, durabel_evidens(ev)


def test_fixturen_er_tydeligt_syntetisk_og_dækker_alle_tre_cli():
    assert DOC["_SYNTHETIC"] is True and "IKKE EN CAPTURE" in DOC["_notice"]
    assert {s["provider"] for s in SCENARIOS} == {"claude-cli", "codex-cli", "agy-cli"}
    assert all(s["id"] for s in SCENARIOS)


@pytest.mark.parametrize("sc", SCENARIOS, ids=[s["id"] for s in SCENARIOS])
def test_kaeden_giver_forventet_evidens(sc):
    exp = sc["expect"]
    uses, _results, laest, tests, durabel = _kaede(sc)

    assert len(laest) == exp["read_evidence"]
    assert len(tests) == exp.get("tests", 0)
    assert sum(1 for a in laest if a["verified"]) == exp.get("verified", 0)
    # Den durable form bærer det samme antal og samme verified-antal.
    dur = durabel["read_evidence"]
    assert len(dur) == len(laest)
    assert sum(1 for a in dur if a["verified"]) == exp.get("verified", 0)

    if tests:
        assert tests[0]["outcome"] == exp["test_outcome"]
    for a in laest:
        # native navn/id, operation, status, provenance bevares hele vejen
        assert a["id"] == sc["native_id"] == uses[0]["id"]
        assert a["tool"] == uses[0]["name"] == exp["tool"]
        assert a["operation"] == exp["operation"]
        assert a["status"] == exp.get("status", "ok")
        assert a["provenance"] in {"native_tool", "shell_command"}
        assert exp["contains"] in a["excerpt"]
        d = dur[0]
        assert (d["tool"], d["id"], d["operation"], d["status"], d["provenance"]) == (
            a["tool"], a["id"], a["operation"], a["status"], a["provenance"])
        if "path" in exp:
            assert a["path"] == exp["path"]
        if "line_range" in exp:
            assert a["line_range"] == exp["line_range"] == d["line_range"]


def test_de_tre_negative_klasser_taelles_samlet():
    """Samlet tal: ingen af de negative scenarier giver ÉN verificeret læsning."""
    falske = 0
    negative = 0
    for sc in SCENARIOS:
        if sc["expect"]["read_evidence"] == 0:
            negative += 1
            _u, _r, laest, _t, _d = _kaede(sc)
            falske += sum(1 for a in laest if a["verified"])
    assert negative >= 12
    assert falske == 0


def test_aegte_captures_er_uaendrede_og_giver_nul_evidens():
    from core.services.agent_cli_backend import _laes_evidens, _spor_fra_stdout, _test_udfald

    for navn in ("agy_stream_command_ok.ndjson", "agy_stream_success.ndjson"):
        raw = (FIX / navn).read_text()
        assert "echo TEST123" in raw and "SYNTHETIC" not in raw
        uses, results, parsed = _spor_fra_stdout("agy-cli", raw)
        assert parsed and uses[0]["input"]["command"] == "echo TEST123"
        assert _laes_evidens(uses, results) == []
        assert _test_udfald(uses, results) == []


def test_unknown_forbliver_unknown():
    from core.services.agent_cli_evidence import classify_tool_call

    for navn in ("MysteryTool", "allocate_pulse_tools", "web_search", "search_web", "read_url_content", ""):
        assert classify_tool_call(navn, {"path": "x"})["operation"] == "unknown"
    # shell-værktøj med ukendt program er ``other``, ikke læsning
    assert classify_tool_call("run_command", {"command": "frobnicate x"})["operation"] == "other"
    assert classify_tool_call("run_command", {})["operation"] == "other"


@pytest.mark.parametrize("cmd,forventet", [
    ("cat a.py", "read"), ("grep -n x a.py", "read"), ("grep -i x a.py", "read"),
    ("sed -n '1,5p' a.py", "read"), ("pytest -q", "test"),
    ("python -m pytest tests/x.py", "test"), ("cd x && pytest -q", "test"),
    ("echo pytest", "other"), ("echo cat a.py", "other"), ("grep pytest a.py", "read"),
    ("cat a.py > b", "write"), ("cat a | tee b", "write"), ("sed -i s/a/b/ a.py", "write"),
    ("cat a.py && rm a.py", "write"), ("cat a.py; pytest -q", "mixed"),
    ("pytest -q > out.txt", "write"), ("", "other"),
])
def test_kommandoklassifikation_er_semantisk(cmd, forventet):
    from core.services.agent_cli_evidence import classify_command

    assert classify_command(cmd) == forventet


def test_testudfald_er_ikke_substring():
    from core.services.agent_cli_backend import _test_udfald

    def kald(cmd, navn="Bash"):
        return ([{"id": "t", "name": navn, "input": {"command": cmd}}],
                [{"tool_use_id": "t", "is_error": False, "content": "x"}])

    for cmd in ("echo pytest", "cat tests/test_pytest.py", "grep tox setup.cfg"):
        assert _test_udfald(*kald(cmd)) == [], cmd
    for cmd in ("pytest -q", "python3 -m pytest x", "cd a && cargo test", "npm run test"):
        assert len(_test_udfald(*kald(cmd))) == 1, cmd
    assert _test_udfald(*kald("pytest -q", navn="mystery")) == []


def test_cap_og_redaktion_bevares():
    from core.services.agent_cli_backend import _LAESE_MAKS, _LAESE_UDDRAG_CHARS, _laes_evidens
    from core.services.delivery_verdict import durabel_evidens, gather_delivery_evidence

    hemmelighed = "sk-ant-api03-" + "A1b2C3d4" * 6
    stor = f"ANTHROPIC_API_KEY={hemmelighed}\n" + "x" * 5000
    uses = [{"id": f"t{i}", "name": "Read", "input": {"file_path": f"f{i}.py"}} for i in range(9)]
    results = [{"tool_use_id": u["id"], "is_error": False, "content": stor} for u in uses]
    laest = _laes_evidens(uses, results)

    assert len(laest) == _LAESE_MAKS == 6
    assert all(len(a["excerpt"]) <= _LAESE_UDDRAG_CHARS and a["length"] == len(stor) for a in laest)
    ev = gather_delivery_evidence(mandate="m", provider="claude-cli", model="x",
                                  delivery_text="d", read_evidence=laest, stream_parsed=True)
    dur = json.dumps(durabel_evidens(ev), ensure_ascii=False)
    assert hemmelighed not in dur
    assert "Read" in dur and "t0" in dur
