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
def test_code_mode_regel_14_er_standard_test_og_undtagelse(compact):
    r = _regel14(_orientering("code", compact=compact))
    assert "samme runde" in r
    # Standarden: batch — og at ét kald pr. runde er undtagelsen der skal begrundes.
    assert "undtagelse" in r
    assert "begrund" in r.lower()
    # Testen man kan anvende FØR hver runde (konkret, ikke «overvej at …»):
    assert "Før hver runde" in r or "Før HVER runde" in r
    assert "argumenter" in r and "resultat" in r
    # Det der gør den skarp: at et enkelt kald er en fejl PÅ EN BETINGELSE, og at man
    # bestiller ALT man ved man skal bruge. Reglen bærer ingen historisk måling —
    # 9/12-2026 blev «Målt 7/12: kun 43 % …» flyttet ud af den, fordi et tal bliver
    # forældet uden at reglen gør. Vagten her er derfor: et procenttal i reglen ER
    # en måling, og den hører i telemetrien.
    assert "kun en fejl" in r
    assert "kende resultatet" in r
    assert "ALLE" in r
    assert "%" not in r
    # Undtagelsen er stadig præcis — muterende kald og samme fil batcher ikke:
    assert "to skrivninger på samme fil" in r
    assert "mellemregning" in r


def test_code_mode_regel_14_haandterer_opstart_som_en_bred_kortlaegning():
    """Første runde af en ny opgave er hvor sekventering koster mest: man læser ét ting og tænker."""
    r = _regel14(_orientering("code"))
    assert "første runde" in r.lower()


@pytest.mark.parametrize("compact", [False, True])
def test_chat_mode_har_nu_en_regel_om_flere_kald_i_samme_runde(compact):
    t = _orientering("chat", compact=compact)
    assert "samme runde" in t
    assert "afhænger" in t or "bruge det andets" in t


def test_chat_reglen_har_standard_og_undtagelse_i_fuld_form():
    t = _orientering("chat")
    afsnit = t[t.index("Flere kald i samme runde"):]
    afsnit = afsnit.split("\n")[0]
    assert "ÉN runde" in afsnit or "én runde" in afsnit
    assert "Sekventér kun" in afsnit
    assert "hvorfor" in afsnit


def test_chat_reglen_lækker_ikke_ind_i_code_mode_som_en_kopi():
    """Code mode har sit eget punkt 14; chat-bulletten må ikke stå dobbelt dér."""
    assert "Flere kald i samme runde" not in _orientering("code")


def test_tom_scope_faar_ingen_af_reglerne():
    t = _orientering("")
    assert "samme runde" not in t


@pytest.mark.parametrize("compact", [False, True])
def test_code_regel_14_har_intet_loft_og_peger_paa_bash_kaeden(compact):
    """7/12: «3-8 kald (op til 12)» blev et mål, ikke et loft — han landede på 2-3.
    Analysen viste at den hyppigste enkelt-runde-kæde er bash→bash (2.285 af ~23.500 kald)."""
    r = _regel14(_orientering("code", compact=compact))
    assert "3-8" not in r and "op til 12" not in r
    assert "INGEN øvre grænse" not in r            # 7/12 wording promised what the executor refuses (call 6+)
    assert "bash→bash" in r


def test_chat_reglen_har_intet_loft():
    t = _orientering("chat")
    afsnit = t[t.index("Flere kald i samme runde"):].split("\n")[0]
    assert "ingen øvre grænse" not in afsnit.lower()


def test_chat_kompakt_form_har_ogsaa_intet_loft():
    t = _orientering("chat", compact=True)
    afsnit = t[t.index("Flere værktøjer til ét svar"):].split("\n")[0]
    assert "ingen øvre grænse" not in afsnit.lower()


# ── the limit is DERIVED from the executor's configuration, never copied into a prompt ──────────────────

def _limit() -> int:
    from core.services import visible_runs
    return visible_runs._MAX_CAPABILITIES_PER_TURN


@pytest.mark.parametrize("scope, compact", [("code", False), ("code", True), ("chat", False), ("chat", True)])
def test_prompt_states_the_executors_real_limit(scope, compact):
    n = _limit()
    t = _orientering(scope, compact=compact)
    assert f"{n}" in (_regel14(t) if scope == "code" else t[t.index("samme runde"):].split("\n")[0])
    assert f"kald nr. {n + 1} og frem" in t or f"Højst {n} kald pr. runde" in t


@pytest.mark.parametrize("scope, compact", [("code", False), ("chat", False), ("chat", True)])
def test_changing_the_configured_limit_changes_the_prompt(monkeypatch, scope, compact):
    from core.services import visible_runs
    monkeypatch.setattr(visible_runs, "_MAX_CAPABILITIES_PER_TURN", 9)
    t = _orientering(scope, compact=compact)
    assert "kald nr. 10 og frem" in t or "Højst 9 kald pr. runde" in t
    assert "kald nr. 6 og frem" not in t and "Højst 5 kald" not in t


def test_unreadable_limit_never_invents_a_number(monkeypatch):
    from core.services import execution_limits
    monkeypatch.setattr(execution_limits, "max_calls_per_round", lambda: None)
    t = _orientering("code")
    assert "øvre grænse for antal kald" in _regel14(t)
    assert "højst" not in _regel14(t).lower().split("sekventér")[0].split("kortlægning")[1]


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
