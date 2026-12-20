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
        assert "between tool rounds is a work synthesis" in text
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


def test_syntesen_har_een_graense_og_den_kommer_fra_workflow_kontrakten():
    """10/12-2026 (Bjørn): arbejdssynteser er 90–150 tegn, aldrig over 180 — en MODELINSTRUKTION,
    ikke mekanisk afkortning. Tidligere stod her «three findings are three lines», som
    modsagde loftet; den er fjernet. Grænsen står kun ét sted (``synthesis_limits``)
    og output-discipline bygger sin tekst af den.

    Det der stadig er forbudt (7/12-2026): et ordloft bundet til model_trust og et loft på
    SLUTSVARET. Længden af selve svaret styres af indholdet alene.
    """
    from core.services.prompt_workflow_contract import synthesis_limits

    for s in ("weak", "strong"):
        t = _output_discipline_instruction(strength=s)
        assert synthesis_limits() in t, f"{s}: grænsen er ikke den fælles"
        assert "three findings are three lines" not in t, f"{s}: modsiger loftet"
        assert "25 words" not in t and "100 words" not in t
        # Slutsvaret har INGEN tegngrænse: ingen tegn-angivelse efter svar-afsnittet.
        slutsvar = t.split("terminal, tool-free response")[1][:700]
        assert "characters" not in slutsvar, f"{s}: der er kommet et tegnloft på slutsvaret"


def test_workflow_kontrakten_baerer_struktur_reglen_og_ikke_tegntallet():
    """Tallene må ikke staa som literaler i de afledte steder — kun i den fælles kilde.

    Genindfører nogen «180» eller «90–150» som tekst i output-discipline eller nudgen, kan de to
    drive fra kontrakten igen, og det er præcis den modstrid forsøget fandt. ``~150 characters``
    (loftet der gjorde 97 % af synteserne flade, 16/11-2026) må heller ikke vende tilbage.
    """
    from pathlib import Path

    rod = Path(__file__).resolve().parents[1]
    for navn in ("prompt_contract.py", "prompt_sections/output_discipline.py", "visible_followup_results.py"):
        tekst = (rod / "core" / "services" / navn).read_text(encoding="utf-8")
        assert "~150 characters" not in tekst, f"det flade tegntal er genindført i {navn}"
        assert "never more than 180" not in tekst and "90–150" not in tekst, (
            f"{navn} har tallene som literal; byg dem af synthesis_limits()/SYNTHESIS_TARGET_CHARS"
        )


def test_answer_start_is_declared_independently_of_text_length():
    for strength in ("weak", "strong"):
        text = _output_discipline_instruction(strength=strength)
        assert "[[jarvis:answer]]" in text
        assert "NOT turn end" in text
        assert "work preview shows at most 350 characters" in text
        boundary_rule = text.split("- Immediately BEFORE")[1].split("- Your terminal")[0]
        assert "350" not in boundary_rule
        assert "regardless of answer length" in boundary_rule


def test_markoeren_er_uigenkaldelig_og_kan_ikke_saettes_igen():
    """10/12-2026 (Bjørn): «den kun har en grænse.. du skal osse overholde grænsen».

    Instruksen hed tidligere «If you mistakenly put a marker on work narration,
    correct it by marking the actual closing answer». Den sætning GAV tilladelse
    til at sætte markøren igen senere i turen — og det var præcis hvad der skete:
    målt samme dag fire tekstblokke med `phase=final_answer` i én tur (runde 0/2/4/6),
    fordi hver runde hvor markøren blev skrevet fik sin egen svarblok.

    Rettelsen i `stamp_closing_boundary` (`98d2107b6`) degraderer de tidligere
    blokke, så der kun er ÉN grænse. Men en grænse hjælper ikke hvis prompten
    samtidig beder om at flytte den: vagten her vogter at sætningen ikke vender
    tilbage gennem en anden formulering.
    """
    from pathlib import Path

    from core.services.prompt_sections.code_mode import CODE_ANSWER_PRESENTATION

    assert "correct it by marking" not in CODE_ANSWER_PRESENTATION
    assert "IRREVOCABLE" in CODE_ANSWER_PRESENTATION
    assert "never emit the marker again" in CODE_ANSWER_PRESENTATION
    for s in ("weak", "strong"):
        t = _output_discipline_instruction(strength=s)
        assert "a second marker is never a correction" in t, f"{s}: uigenkaldeligheden mangler"
        assert "correct it by marking" not in t, f"{s}: den gamle tilladelse er tilbage"

    # Ingen prompt-fil må bære den gamle formulering som STRENG. Den sad to steder,
    # og et tredje sted ville være samme divergens som de tre batch-linjer havde.
    # Vagten parser AST'en: en grep ville også ramme den kommentar der forklarer
    # rettelsen, og så fælder vagten sin egen dokumentation (målt 10/12).
    import ast
    import warnings

    rod = Path(__file__).resolve().parents[1] / "core" / "services"
    for sti in rod.rglob("*.py"):
        with warnings.catch_warnings():
            # Kilden kan indeholde regex med ugyldige escapes; det er ikke vores sag her.
            warnings.simplefilter("ignore", DeprecationWarning)
            trae = ast.parse(sti.read_text(encoding="utf-8"))
        for node in ast.walk(trae):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                assert "correct it by marking the actual closing answer" not in node.value, (
                    f"den uigenkaldelige regel er brudt i {sti.name}:{node.lineno}"
                )



