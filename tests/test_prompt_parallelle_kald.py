"""Flere kald pr. runde — reglen skal stå i BEGGE rum, og den skal være skarp.

Målt 7/12-2026 på CT105 (eventbussen: `runtime.agentic_round_start` + `tool.completed` pr. run,
ikke `content_json`, som er par-ordnet og viser «præcis ét» uanset hvad): i code mode havde kun
43 % af de runder der kaldte værktøjer mere end ét kald (1,50 kald pr. runde). Punkt 14 i
code-kontrakten fandtes allerede (16/11-2026) — og alligevel blev over halvdelen af rundene
sekventeret. Chat mode havde slet ingen regel (24 runder målt; tallet er for tyndt til en
dom, men reglen manglede).

9/12-2026 blev målingerne flyttet UD af selve reglen: en permanent promptregel skal sige
hvad der gælder nu, ikke hvad der blev målt engang. Genmålingen 9/12 viste hvorfor —
51,9 % af runderne var enkeltkald, men kun 3,3 % af dem blev fulgt af endnu et læsekald,
så det oprindelige tal beskrev en fejlrate der ikke fandtes i den form. Testen vogter nu
betingelsen («et enkelt kald er kun en fejl når …») og forbyder et procenttal i reglen.

Testen vogter at reglen står i den PRODUCEREDE orientering (ikke blot i en kildefil), i fuld
OG kompakt form, og at den indeholder de tre dele der gør den til en regel frem for et ønske:
standarden, en test man kan anvende før hver runde, og undtagelsen med dens begrundelse.
"""
from __future__ import annotations

import pytest

from core.services.prompt_contract import _visible_mode_orientation_instruction
from core.tools.tool_scoping import reset_tool_scope, set_tool_scope


def _orientering(scope: str, *, compact: bool = False) -> str:
    token = set_tool_scope(scope)
    try:
        text = _visible_mode_orientation_instruction(compact=compact)
    finally:
        reset_tool_scope(token)
    assert text
    return text


def _regel14(tekst: str) -> str:
    """Selve punkt 14 i code-kontrakten, til næste punkt."""
    start = tekst.index("**14.")
    slut = tekst.index("**15.", start)
    return tekst[start:slut]


@pytest.mark.parametrize("compact", [False, True])
def test_code_collects_independent_checks_without_combining_writes(compact):
    rule = _regel14(_orientering("code", compact=compact))
    assert "ALL the calls you can already write" in rule
    assert "Before EVERY round" in rule and "B needs A's result" in rule
    assert "first round with a broad survey" in rule and "%" not in rule
    assert "one `run_code` script by default" in rule
    assert "tools.search" in rule and "tools.read_file" in rule
    assert "may overlap" in rule and "Stateful shell calls stay serial" in rule
    assert "Never batch a mutation" in rule and "two writes to the same file" in rule
    assert "read ALL results" in rule and "failures" in rule
    assert "Several calls in the same round" not in rule


@pytest.mark.parametrize("compact", [False, True])
def test_chat_batches_independent_lookups_and_keeps_dependencies(compact):
    text = _orientering("chat", compact=compact)
    assert "`run_code`" in text
    if compact:
        assert "samme runde" in text and "bruge det andets svar" in text
    else:
        assert "Several calls in the same round" in text
        assert "in ONE round" in text and "Sequence only" in text and "why" in text


def test_tom_scope_faar_ingen_af_reglerne():
    text = _orientering("")
    assert "samme runde" not in text and "WORKFLOW batching rules" not in text


@pytest.mark.parametrize("scope", ["chat", "code"])
@pytest.mark.parametrize("compact", [False, True])
def test_wave_budget_is_not_a_round_limit(monkeypatch, scope, compact):
    from core.services import execution_budget as budget
    monkeypatch.setattr(budget, "haarde_graenser", lambda: budget.Graenser(max_concurrent=9))
    text = _orientering(scope, compact=compact)
    assert "9 native calls per wave" in text or "9 kald pr. bølge" in text
    assert "multiple waves" in text or "flere bølger" in text
    assert "kald nr. 6 og frem" not in text and "Højst 5 kald" not in text


def test_no_prompt_source_hardcodes_the_limit():
    """The constant lives in the executor; prompt sources may not carry a copy of the number."""
    import pathlib, re
    root = pathlib.Path(__file__).resolve().parents[1] / "core" / "services" / "prompt_sections"
    for f in ("code_mode.py", "chat_mode.py"):
        src = (root / f).read_text(encoding="utf-8")
        assert not re.search(r"højst\s+\d+\s+kald", src, re.IGNORECASE), f


def test_nexus_rule_does_not_fire_on_pure_lookup_turns():
    """S3-lite (7/12): 'Kald nexus_post ved turens start' made the model post in 10 of 15 read-only runs."""
    t = _orientering("code")
    r17 = t[t.index("**17."):]
    assert "ved turens start" not in r17.split("**18.")[0]
    assert "læse- eller opslagsspørgsmål" in r17 and "svar direkte" in r17
    assert "når runtime melder ny post" in r17          # the owner's intent (6/12) is kept
