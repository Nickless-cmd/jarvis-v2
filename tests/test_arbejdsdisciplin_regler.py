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
    assert (lo, hi, SYNTHESIS_MAX_CHARS) == (90, 150, 180)
    assert synthesis_limits() == "90–150 characters, never more than 180"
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

def test_batching_er_urort():
    from core.services.prompt_sections.chat_mode import _chat_flere_kald

    kontrakt = workflow_narration_contract()
    assert "Then call EVERY tool that step needs — all at once, in the same round." in kontrakt
    assert "Only split when a call genuinely needs the previous result." in kontrakt
    assert "run_code" not in kontrakt, "programmatisk batching afventer — ingen ny regel nu"
    assert "**14. Én runde = ALLE de kald du allerede kan skrive.**" in _code_section()
    assert "**Flere kald i samme runde.**" in _chat_flere_kald()


def test_alle_arme_og_testmaskineri_er_væk_fra_produktionskoden():
    import pathlib

    rod = pathlib.Path(__file__).resolve().parents[1]
    assert not (rod / "core/services/prompt_sections/arbejdsdisciplin.py").exists()
    for fil in (rod / "core/services").rglob("*.py"):
        assert "arm_scope" not in fil.read_text(encoding="utf-8"), f"eksperiment-arm i {fil}"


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
    assert a.content == "A" and b.content == "B", "nudgen er skrevet ind i de ORIGINALE resultater"
