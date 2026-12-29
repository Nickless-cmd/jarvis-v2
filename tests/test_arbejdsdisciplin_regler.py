"""Arbejdsdisciplin, konsolideret 10/12-2026 — de regler der blev besluttet efter live-forsøget.

Docs: docs/analysis/2026-12-10-arbejdsdisciplin-foer-efter.md. Hver assertion er valgt så den fejler hvis
rettelsen slås fra; se mutationerne i commit-beskeden.
"""
from __future__ import annotations

from core.services.prompt_workflow_contract import (
    SYNTHESIS_MAX_CHARS,
    SYNTHESIS_TARGET_CHARS,
    synthesis_limits,
    workflow_narration_contract,
)
from core.tools.tool_scoping import tool_scope


def _nudge() -> str:
    from core.services.visible_followup_results import _nudge as n

    return n()


def _od(scope: str) -> str:
    from core.services.prompt_sections.output_discipline import _output_discipline_instruction

    return _output_discipline_instruction(strength="strong", scope=scope)


def _code_section() -> str:
    from core.services.prompt_sections.code_mode import base_section

    with tool_scope("code"):
        return base_section(compact=False) or ""


# ---- én kilde til syntese-reglen ------------------------------------------------------------

def test_kontrakt_nudge_og_discipline_siger_det_samme_tal():
    lo, hi = SYNTHESIS_TARGET_CHARS
    assert (lo, hi, SYNTHESIS_MAX_CHARS) == (200, 300, 350)
    assert synthesis_limits() == "around 250 characters (normally 200–300); the work preview shows at most 350 characters, with the full text available in the expanded turn"
    assert synthesis_limits() in workflow_narration_contract()
    assert synthesis_limits() in _od("chat") and synthesis_limits() in _od("code")
    assert f"{lo}–{hi} characters" in _nudge()


# ---- nudgen: levende arbejde, ikke tvungen syntese og ikke tavshed ---------------------------

def test_nudgen_tvinger_ingen_syntese_og_beder_ikke_om_tavshed():
    n = _nudge()
    assert "skriv én kort sætning" not in n, "den gamle tvungne syntese pr. runde er tilbage"
    assert "if these results change something" in n
    assert "If nothing new emerged" in n
    assert "no recap" in n
    for tavshed in ("without text", "uden tekst", "silent", "no text"):
        assert tavshed not in n.lower(), f"nudgen beder om tavshed: {tavshed}"
    assert "in Danish" in n


def test_nudgen_modsiger_ikke_kontrakten_om_at_udelade_tomme_synteser():
    assert "skip the synthesis" in workflow_narration_contract()
    assert "go straight to the next step" in _nudge()


# ---- modstridene fra den komponerede prompt er væk ------------------------------------------

def test_code_regel_16_forbyder_ikke_laengere_genoptagelse():
    sektion = _code_section()
    assert "derefter intet" not in sektion, "modsiger svarmarkørens kontrakt"
    assert "you may resume the work" in sektion
    assert "continue the SAME answer" in sektion
    for nr in ("**14.", "**15.", "**16.", "**17."):
        assert sektion.count(nr) == 1, nr


def test_discipline_modsiger_ikke_180_tegn_loftet():
    for scope in ("chat", "code"):
        t = _od(scope)
        assert "three findings are three lines" not in t
        assert "Place a visual surface where its point is made" in t
        assert "never as an" in t and "appendix" in t


def test_dil_blokken_siger_ikke_laengere_laeg_den_sidst():
    from core.services.visible_chat_pragmatics import CHAT_MODE_HOW_I_TALK as T

    assert "Læg den SIDST i beskeden" not in T
    assert "Place it inline where its concept is treated" in T
    assert "ONE surface" in T


# ---- det der IKKE må være ændret (batching, bevidst, 10/12-2026) -----------------------------

def test_batching_staar_i_kontrakten_og_code_og_chat_henviser_til_den():
    """Batching-autoriteten er workflow-kontrakten (Jarvis 10/12: COLLECT IN ROUNDS + PROGRAMMATIC
    BATCHING, run_code navngivet). Code-regel 14 og chat-reglen henviser til den i stedet for at gentage den."""
    from core.services.prompt_sections.chat_mode import _chat_flere_kald

    kontrakt = workflow_narration_contract()
    assert "COLLECT IN ROUNDS" in kontrakt and "PROGRAMMATIC BATCHING" in kontrakt
    assert "`run_code`" in kontrakt
    code14 = _code_section()
    assert "**14. One round = ALL the calls you can already write.**" in code14
    assert "WORKFLOW batching rules" in code14
    assert "`run_code` cannot write" not in code14
    assert "tools.bash" in code14 and "when listed" in code14
    chat = _chat_flere_kald()
    assert "WORKFLOW batching rules" in chat and "`run_code`" in chat


def test_alle_arme_og_testmaskineri_er_væk_fra_produktionskoden():
    import pathlib
    import re

    rod = pathlib.Path(__file__).resolve().parents[1]
    assert not (rod / "core/services/prompt_sections/arbejdsdisciplin.py").exists()
    for fil in (rod / "core/services").rglob("*.py"):
        # prewarm_scope is unrelated to the retired arm_scope experiment.
        assert not re.search(r"\barm_scope\b", fil.read_text(encoding="utf-8")), f"eksperiment-arm i {fil}"


# ---- lean-runder: reglen når frem i opfølgningsrunderne -------------------------------------

def test_workflow_kontrakten_overlever_lean_klipningen():
    """Opfølgningsrunder klipper alt fra første heavy-markør (baseline-rapporten: ~36.000 tegn).
    Kontrakten ligger FØR markørerne i halen og skal blive. Målt på de komponerede prompts på CT105:
    chat 94.374 < 96.220, code 86.919 < 90.835."""
    from core.services.visible_followup_lean import _lean_strip_user_message

    kontrakt = workflow_narration_contract()
    hale = "\n\n".join([
        "🔧 TOOL-OUTPUT: tool results are for you.", kontrakt,
        "📊 INTERN DIAGNOSTIK — baggrundsbriefing", "[AWARENESS] stor blok " * 200,
    ])
    lean, aendret, droppet = _lean_strip_user_message(hale)
    assert aendret and droppet > 1000, "testen klipper ikke noget — markørerne passer ikke længere"
    assert kontrakt in lean, "workflow-kontrakten bliver klippet væk i lean-runder"
    assert "INTERN DIAGNOSTIK" not in lean


# ---- prompt- og cacheparitet ----------------------------------------------------------------

def test_reglerne_er_statiske_og_afhaenger_ikke_af_mode_eller_tur():
    """Statisk tekst → cache-sikker. Samme kontrakt i begge modes, ens ved gentagne kald."""
    teksterne = set()
    for scope in ("chat", "code", ""):
        with tool_scope(scope):
            teksterne.add(workflow_narration_contract())
    assert len(teksterne) == 1
    assert workflow_narration_contract() == workflow_narration_contract()
    assert _nudge() == _nudge()
    assert _od("chat") == _od("chat") and _od("code") == _od("code")
    # Ingen tid, ingen tilfældighed, ingen ContextVar-læsning i teksterne.
    for t in (workflow_narration_contract(), _nudge(), _od("chat"), _od("code")):
        assert "{" not in t and "}" not in t, "uudfyldt pladsholder"


def test_nudgen_aendrer_kun_sidste_resultat_og_ikke_den_gemte_tur():
    from core.services import visible_followup_events as vf
    from core.services.visible_followup_results import med_react_nudge

    a = vf.ToolResult(tool_call_id="1", tool_name="bash", image_data_url="", status="ok", content="A")
    b = vf.ToolResult(tool_call_id="2", tool_name="bash", image_data_url="", status="ok", content="B")
    ud = med_react_nudge([a, b])
    assert ud[0].content == "A" and ud[1].content == "B" + _nudge()
    assert "batch independent checks now" in ud[1].content and "`run_code`" in ud[1].content
    assert a.content == "A" and b.content == "B", "nudgen er skrevet ind i de ORIGINALE resultater"


# ---- fast kernesæt og bølgeloft (10/12-2026) ---------------------------------------------------

KERNE = ("run_code", "no_reply", "react_to_message")


def test_kerneværktøjerne_er_i_begge_scope_sæt_og_i_den_pinnede_kerne():
    import json
    import pathlib

    from core.tools import tool_scoping as ts

    for navn in KERNE:
        assert navn in ts.CHAT_MODE_TOOLS_BASE, f"{navn} mangler i chat-sættet"
        assert navn in ts.CODE_MODE_TOOLS_BASE, f"{navn} mangler i code-sættet"
    pinnet = json.loads((pathlib.Path(__file__).resolve().parents[1] / "state/tool_tags.pinned.json").read_text())["pinned"]
    for navn in KERNE:
        assert navn in pinnet, f"{navn} er ikke pinnet — routeren kan fravælge det"


def test_run_code_bliver_faktisk_sendt_til_modellen_i_begge_modes():
    """Hullet var ikke sektionen eller gaten men at værktøjet ikke blev SENDT: 0 kald i 119 kørsler,
    og load_more_tools svarede «not permitted in scope 'chat'». Mål det der går på tråden."""
    from core.tools.simple_tools import get_tool_definitions

    for scope in ("chat", "code"):
        with tool_scope(scope):
            navne = {(d.get("function") or d).get("name") for d in get_tool_definitions(role="owner")}
        for navn in KERNE:
            assert navn in navne, f"{navn} sendes ikke i {scope}-scope"


def test_boelgeloftet_er_12_og_kommer_fra_en_kilde():
    import pathlib

    from core.services.execution_budget import DEFAULT_MAX_CONCURRENT

    assert DEFAULT_MAX_CONCURRENT == 12
    rod = pathlib.Path(__file__).resolve().parents[1] / "core/services"
    for fil in ("simple_tool_executor.py", "visible_tool_exec.py"):
        kilde = (rod / fil).read_text(encoding="utf-8")
        assert "max_concurrent) or 5" not in kilde, f"{fil} har et literalt loft på 5"
        assert "DEFAULT_MAX_CONCURRENT" in kilde
