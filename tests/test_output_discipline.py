"""Harness Part 1: tiered output-discipline instruction."""
from core.services.prompt_contract import _output_discipline_instruction


def test_both_tiers_get_synthesis():
    for s in ("weak", "strong"):
        t = _output_discipline_instruction(strength=s)
        assert "enough" in t.lower() and "synthes" in t.lower()


def test_both_tiers_define_commentary_and_final_answer_lanes():
    for strength in ("weak", "strong"):
        text = _output_discipline_instruction(strength=strength)
        assert "Call the first tool BEFORE writing prose" in text
        assert "between tool rounds is commentary" in text
        assert "terminal, tool-free response completes the current turn" in text
        assert "final answer" in text


def test_ordloftet_er_fjernet_for_begge_niveauer():
    """7/12-2026: 25/100-ords-lofterne blev FJERNET. De var koblet til en
    model_trust-pin, saa en pin indfoerte tavst et laengdeloft i prompten.
    Bjorn: «Du skal selv afgoere den passende svarlaengde». Testen vogter at
    loftet ikke kommer tilbage gennem en anden vej."""
    for s in ("weak", "strong"):
        t = _output_discipline_instruction(strength=s)
        assert "25 words" not in t and "100 words" not in t
        assert "word cap" not in t


def test_self_safe_on_bad_input():
    assert isinstance(_output_discipline_instruction(strength="bogus"), str)


# ── Visuelle svar: kapabiliteten skal STAA der, og ikke modsiges ─────────────


def test_begge_niveauer_faar_at_vide_at_mermaid_tegnes():
    """Maalt 6/10-2026: **0 af 10.774** assistent-beskeder havde et
    mermaid-hegn — han har aldrig emitteret ét. (Foerste opslag gav 3; de var en
    compact_marker og to tool-resultater, fordi jeg ikke filtrerede paa rolle.)

    Jeg begrundede det med at rendereren «fandtes men var utalt». Det var
    forkert: den var slettet 29/9 (`93be59bb6`, Codex), og jeg laeste den fra et
    gammelt checkout. Linjen var FALSK da den gik live — og Jarvis gjorde den
    sand ved selv at bygge rendereren (`c78754043`).

    Testen findes fordi en kapabilitet kun eksisterer hvis den er NAEVNT —
    linjen her er hele forbindelsen mellem en bygget renderer og en model der
    bruger den."""
    for s in ("weak", "strong"):
        t = _output_discipline_instruction(strength=s)
        assert "```mermaid" in t, f"{s}: mermaid-kapabiliteten mangler"
        assert "RENDERED" in t
        # Mobilen kan ikke tegne den endnu — han skal vide det, ellers svarer
        # han kun i et diagram og telefonen staar med rå kilde.
        assert "mobile" in t.lower()


def test_der_findes_ingen_ordloft_undtagelse_fordi_der_intet_loft_er():
    """Undtagelsen («et diagram taeller ikke mod ordloftet») gav kun mening saa
    laenge loftet fandtes. Nu hvor det er fjernet, skal undtagelsen ogsaa vaere
    vaek — ellers peger prompten paa en regel der ikke eksisterer."""
    for s in ("weak", "strong"):
        t = _output_discipline_instruction(strength=s)
        assert "does NOT count toward the word cap" not in t


def test_de_tre_visuelle_vaerktoejer_er_alle_NAEVNT_og_pinned():
    """Et vaerktoej prompten beder om SKAL vaere pinned — routeren sender 70-97
    af ~495, og et nyt uden kald-historik kommer ikke i always-core af sig selv.
    Reglen staar i pinned-filens eget `_doc`.

    `suggest_next_task` er med fordi den var det tredje tilfaelde af samme
    moenster: maalt 6/10-2026 kaldt 281 gange af 96.399 vaerktoejskald (0,29 %)
    og naevnt NUL steder i prompten — mens de forslag han faktisk skrev blev
    accepteret 49 af 192 gange (25,5 %)."""
    from core.services.tool_tagger import get_pinned_set, invalidate_cache

    invalidate_cache()
    pinned = get_pinned_set()
    tekst = _output_discipline_instruction(strength="strong")
    for navn in ("vis_graf", "vis_widget", "suggest_next_task"):
        assert navn in tekst, f"{navn} naevnes ikke i prompten"
        assert navn in pinned, (
            f"prompten beder om {navn}, men det er ikke pinned — anvisningen "
            f"kan ikke indfries"
        )


def test_spoergsmaal_gaar_til_pause_and_ask_ikke_komponisten():
    """Maalt 11/10-2026: `pause_and_ask` blev naevnt NUL steder i hele
    prompt_sections/. Reglen fandtes kun for den ENE halvdel — den der peger
    paa komponisten — og en vagt bakkede den op. Saa naar Jarvis havde et
    spoergsmaal, endte det i Bjorns skrivefelt som om det var hans egen besked.
    Bjorn 11/10-2026: «spoergsmaal skal gaa til pause and ask».

    Rangeringen er ogsaa en del af reglen: der findes INTET saerskilt
    anbefalet-felt — raekkefoelgen af options ER rangeringen, saa den
    anbefalede skal staa foerst med «(anbefalet)» i teksten."""
    for s in ("weak", "strong"):
        t = _output_discipline_instruction(strength=s)
        assert "pause_and_ask" in t, f"{s}: spoergsmaal-vejen mangler"
        assert "QUESTION does NOT" in t, f"{s}: forbuddet mod spoergsmaal mangler"
        assert "anbefalet" in t, f"{s}: rangeringen mangler"


def test_pause_and_ask_er_pinned_som_prompten_kraever():
    """Samme regel som de tre visuelle: beder prompten om et vaerktoej, SKAL det
    staa i pinned-filen — ellers kan anvisningen ikke indfries, og Jarvis maa
    hente det midt i turen."""
    from core.services.tool_tagger import get_pinned_set, invalidate_cache

    invalidate_cache()
    tekst = _output_discipline_instruction(strength="weak")
    assert "pause_and_ask" in tekst
    assert "pause_and_ask" in get_pinned_set()


def test_forslaget_loves_at_overleve_en_genstart():
    """Linjen siger det, OG koden gør det (`test_composer_suggest`). Et loefte
    i prompten uden daekning i koden er vaerre end ingen linje."""
    t = _output_discipline_instruction(strength="weak")
    assert "survives an app restart" in t


# ── Syntesen: strukturen følger indholdet (16/11-2026) ─────────────────────


def test_syntesen_struktureres_efter_indholdet_i_begge_niveauer():
    """MAALT 16/11-2026 over 5.246 mellemsynteser: **97 % havde nul
    linjeskift**, og 0 % bar en egentlig liste. Slutsvaret i samme maaling:
    2 % uden linjeskift, 28 % med liste, 21 linjeskift i snit.

    Aarsagen stod i prompten selv. To steder bad om det modsatte af struktur:
    workflow-kontrakten sagde «max two lines (~150 characters)», og
    kommentar-linjen sagde «a concise synthesis». Medianen paa mine synteser
    var 163 tegn — jeg ramte loftet paa decimalen.

    Loftet er vaek. Det der staar nu er at strukturen foelger indholdet: én
    pointe er én saetning, tre fund er tre linjer. Kortheden er stadig der,
    men den er bundet til at der er lidt at sige — ikke til et tegntal.
    """
    for s in ("weak", "strong"):
        t = _output_discipline_instruction(strength=s)
        assert "three findings are three lines" in t, f"{s}: struktur-reglen mangler"
        assert "150 characters" not in t, f"{s}: tegn-loftet er tilbage"


def test_workflow_kontrakten_baerer_struktur_reglen_og_ikke_tegntallet():
    """Workflow-blokken ligger inline i `prompt_contract.py` — den er statisk
    og cache-sikker og kan derfor ikke kaldes isoleret. Saa maales kilden.

    Her ER prompten en streng-literal, saa grep er den rigtige maaling og ikke
    en erstatning for en. Vagtens pointe er regressionen: genindfoerer nogen
    tegntallet, skal den fælde — ellers vender de flade synteser tilbage uden
    at nogen opdager hvorfor.
    """
    from pathlib import Path

    # 6/12-2026: workflow-kontrakten blev flyttet ud af `prompt_contract.py` til
    # `prompt_workflow_contract.py`, og struktur-reglen bor nu i
    # `prompt_sections/output_discipline.py`. Derfor måles de filer der FAKTISK
    # bærer teksten — ikke den gamle placering. Tegntallet må ikke findes i nogen
    # af dem.
    rod = Path(__file__).resolve().parents[1]
    discipline = (rod / "core" / "services" / "prompt_sections"
                  / "output_discipline.py").read_text(encoding="utf-8")
    assert "three findings are three lines" in discipline, (
        "output-discipline mangler struktur-reglen — saa er syntesen igen kun 'vaer kort'"
    )
    for navn in ("prompt_contract.py", "prompt_workflow_contract.py",
                 "prompt_sections/output_discipline.py"):
        tekst = (rod / "core" / "services" / navn).read_text(encoding="utf-8")
        assert "~150 characters" not in tekst, (
            f"tegntallet er genindfoert i {navn}; det var det der gjorde 97 % af "
            "synteserne flade"
        )


def test_answer_start_is_declared_independently_of_text_length():
    for strength in ("weak", "strong"):
        text = _output_discipline_instruction(strength=strength)
        assert "[[jarvis:answer]]" in text
        assert "NOT turn end" in text
        assert "at most 350 characters" not in text
