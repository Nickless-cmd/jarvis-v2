"""Vagt om det brugeren ser.

Grundsandheden er ikke opdigtet: `ÆGTE` er ordret den tekst der stod på Bjørns
telefon 12/9-2026 22:49, hentet fra `chat_messages` på runtime.
"""
import pytest

from core.services.visible_text_scrub import (
    MAKS_NOTE, StroemSkrubber, fjern_interne_markoerer,
)

ÆGTE = (
    "tests/services/ er tung — den ramte 115s-grænsen. Jeg kører den i "
    "baggrunden og poller.\n\n"
    "[decision-signal: interceptor (verification: [interceptor:verification] "
    "R2 blød surface — uverificerede mutationer)]\n\n"
    "[decision-signal: interceptor (verification: [interceptor:verification] "
    "R2.5 hård blok — verifikation påkrævet)]\n\n"
    "Kører — 37% efter 100 s."
)


def _stroem(tekst: str, n: int) -> str:
    s = StroemSkrubber()
    ud = "".join(s.foed(tekst[i:i + n]) for i in range(0, len(tekst), n))
    return ud + s.skyl()


def test_aegte_besked_mister_begge_noter_og_beholder_prosaen():
    ud = fjern_interne_markoerer(ÆGTE)
    assert "decision-signal" not in ud
    assert "interceptor" not in ud
    assert ud.startswith("tests/services/ er tung")
    assert ud.endswith("Kører — 37% efter 100 s.")
    # Afsnitsbruddet mellem de to stykker prosa skal overleve — ellers klistrer
    # svaret sammen der hvor noten stod.
    assert "poller.\n\nKører" in ud


def test_indre_klamme_aeder_ikke_halvdelen_af_noten():
    """Et ikke-grådigt regex stopper ved `[interceptor:verification]`s `]` og
    efterlader resten af noten. Det er DEN fejl klammetællingen findes for."""
    ud = fjern_interne_markoerer(ÆGTE)
    assert "R2 blød surface" not in ud
    assert "uverificerede mutationer" not in ud
    assert ")]" not in ud


@pytest.mark.parametrize("n", range(1, 46))
def test_ingen_markoer_slipper_ud_uanset_hvor_stroemmen_knaekker(n):
    ud = _stroem(ÆGTE, n)
    assert "decision-signal" not in ud
    assert "interceptor" not in ud
    assert "R2 blød" not in ud


@pytest.mark.parametrize("n", range(1, 46))
def test_stroemmen_taber_ikke_et_eneste_tegn_prosa(n):
    """Vagten må aldrig kunne betale for sin renhed med brugerens svar."""
    ud = _stroem(ÆGTE, n)
    for stump in ("tests/services/ er tung", "baggrunden og poller.",
                  "Kører — 37% efter 100 s."):
        assert stump in ud, f"chunk={n} tabte {stump!r}"


@pytest.mark.parametrize("tekst", [
    "Se [foo.ts](src/foo.ts) og [bar](x).",
    "En liste med [kantede] klammer:\n- et\n- to",
    "Matrix-notation a[i][j] og en [TODO] i koden.",
    "",
])
def test_almindelig_tekst_roeres_ikke(tekst):
    assert fjern_interne_markoerer(tekst) == tekst.strip()
    assert _stroem(tekst, 3) == tekst.strip()


def test_uafsluttet_note_i_halen_er_ogsaa_stoej():
    """Klippes svaret midt i en note, er en halv note lige så meget støj."""
    assert fjern_interne_markoerer("Svar.\n\n[decision-signal: klippet") == "Svar."


def test_note_alene_giver_tom_streng_ikke_tomrum():
    assert fjern_interne_markoerer("[decision-signal: a (b: c)]") == ""


@pytest.mark.parametrize("n", range(1, 46))
def test_transkript_tider_bliver_interne_selv_nar_streamen_knaekker(n):
    tekst = (
        "[2026-10-23 21:59] [2026-10-23 21:59] "
        "Det her er svaret Bjørn skal se."
    )
    assert _stroem(tekst, n) == "Det her er svaret Bjørn skal se."


def test_transkript_tid_fjernes_fra_faerdig_synlig_tekst():
    assert fjern_interne_markoerer(
        "[2026-10-23 21:59] [2026-10-23 21:59] Svar."
    ) == "Svar."


def test_tid_midti_et_svar_er_indhold_og_bevares():
    tekst = "Aftalen er [2026-10-23 21:59], og det er vigtigt."
    assert fjern_interne_markoerer(tekst) == tekst
    assert _stroem(tekst, 2) == tekst


def test_afbrudt_tidsstempel_i_outputstart_er_ogsaa_internt():
    assert _stroem("[2026-10-", 2) == ""


def test_lang_uafsluttet_klamme_spiser_ikke_resten_af_svaret():
    """Holder vagten på ubestemt tid, kan én skæv «[» tie hele svaret ihjel.
    Derfor er tilbageholdelsen loftet — indholdet vejer tungere end formen."""
    hale = "x" * (MAKS_NOTE + 200)
    ud = fjern_interne_markoerer(f"Svar.\n\n[decision-signal: {hale}")
    assert ud.startswith("Svar.")
    s = StroemSkrubber()
    levende = s.foed(f"Svar.\n\n[decision-signal: {hale}") + s.skyl()
    assert "decision-signal" not in levende
    # Indholdet SLIPPES — kun markoer-ordet falder vaek. Foerste udgave af
    # denne test sagde det samme i en kommentar, men maalte kun at halen var
    # blevet kortere; den var groen mens koden smed alle 800 tegn vaek.
    assert hale in levende, "halen blev droppet i stedet for frigivet"


@pytest.mark.parametrize("n", range(1, 46))
def test_noten_efterlader_ikke_et_hul_i_svaret(n):
    """Den bærende invariant: tomrum sendes aldrig ud før vi ved hvad der
    følger. Uden den slipper «…poller.\\n\\n» af sted FØR noten dukker op, og
    de to blanke linjer omkring noten kan ikke længere smelte sammen — så står
    der et hul på fire linjer midt i svaret hvor gaten talte.

    Mutations-prøven fandt dette hul: `skaering = len(krop)` (altså ingen
    tilbageholdelse) lod alle 99 andre tests blive grønne.
    """
    assert "\n\n\n" not in _stroem(ÆGTE, n), f"chunk={n} efterlod et hul"


def test_vagten_er_faktisk_koblet_paa_kørslen():
    """Det hyppigste svigt i huset er en korrekt funktion ingen kalder.

    Tre steder skal bruge den, og de er ikke udskiftelige: strømmen (det
    brugeren ser LIVE), de to syntetiserede redninger (som bygges AF
    exchange-teksten og derfor bærer noterne videst), og tragten før persist
    (det der står i tråden bagefter). Falder ét af dem ud, er lækagen tilbage
    i netop den ene tilstand ingen tænker på.
    """
    import pathlib
    kilde = pathlib.Path("core/services/visible_runs.py").read_text()
    assert "from core.services import visible_text_scrub as _vts" in kilde
    # Modul-niveau, ikke inde i en gren: en import der kun er bundet HVIS
    # grenen kørte, er den fælde der brækkede .py-skrivning i syv uger.
    assert kilde.index("import visible_text_scrub") < kilde.index("_skrub = _vts.StroemSkrubber()")
    assert "_ren = _skrub.foed(_a_item.delta)" in kilde
    assert "_rest = _skrub.skyl()" in kilde, "halen ville stå tilbage over en værktøjskørsel"
    # RETTET 3/10-2026 (Opus). Tallet var 3 og er nu 1 i DENNE fil, fordi de to
    # syntese-stroemmes skrubning er udskilt til
    # `core/services/visible_synthesis_stream.py`. Boy Scout-reglen kraever en
    # udskillelse naar man roerer en fil over 2.000 linjer, og `visible_runs.py`
    # er 7.692.
    #
    # Kravet er UAENDRET: tre ikke-udskiftelige steder skal skrubbe. Vagten
    # foelger nu delegeringen frem for at pinne hvor koden BOR — en vagt der
    # maaler et sted braekker af en lovlig flytning, og saa bliver den loesnet
    # i stedet for fulgt. Det er saadan en vagt doer.
    #
    # Tragten foer persist taelles her; de to stroemme maales af
    # `test_de_STREAMEDE_synteser_bruger_stroem_skrubberen` nedenfor, som
    # kraever at HVER loekke gaar gennem skrubningen.
    assert kilde.count("_vts.fjern_interne_markoerer(") == 1, (
        "tragten foer persist mangler sin skrubning")
    _udskilt = pathlib.Path(
        "core/services/visible_synthesis_stream.py").read_text()
    assert "fjern_interne_markoerer(" in _udskilt, (
        "den udskilte stroem-skrubning skrubber ikke sit facit")
    assert "StroemSkrubber()" in _udskilt, (
        "den udskilte enhed bruger ikke stroem-skrubberen")
    assert "followup_text = _vts.fjern_interne_markoerer(followup_text)" in kilde


def test_de_STREAMEDE_synteser_bruger_stroem_skrubberen():
    """Et ANTAL er ikke nok — tre kald kunne alle sidde på den gemte tekst.

    Det er præcis hvad der skete 3/10-2026. De to blokerende syntese-kald blev
    erstattet med streamede (`stream_final_synthesis`, så syntesen ikke længere
    kommer som et blink), og begge `fjern_interne_markoerer` faldt ud i samme
    greb. `test_vagten_er_faktisk_koblet_paa_koerslen` fangede det — men dens
    tal kunne være bragt i orden ved at skrubbe den færdige tekst tre gange, og
    så ville strømmen stadig lække.

    Og en strøm KAN ikke skrubbes med funktionen på den færdige tekst: en
    markør kan være delt over to deltaer. `StroemSkrubber` er bygget til det,
    og hovedstrømmen bruger den allerede.

    Målt da fejlen stod: det eneste tilbageværende skrub ramte `followup_text`
    — altså det PERSISTEREDE. Interne markører nåede skærmen live og forsvandt
    bagefter fra tråden. Den asymmetri er værre end en konsekvent lækage, for
    den kan ikke genfindes i historikken.
    """
    import ast
    import pathlib
    kilde = pathlib.Path("core/services/visible_runs.py").read_text()
    træ = ast.parse(kilde)

    # Hver løkke over `stream_final_synthesis` skal have en skrubber i sin
    # egen krop. AST, ikke grep: en kommentar der nævner navnet må ikke tælle,
    # og denne fils egne docstrings nævner dem alle.
    strømme = [n for n in ast.walk(træ)
               if isinstance(n, ast.AsyncFor)
               and "stream_final_synthesis" in ast.unparse(n.iter)]
    assert len(strømme) >= 2, \
        f"forventede mindst to streamede synteser, fandt {len(strømme)}"
    for n in strømme:
        krop = ast.unparse(n)
        # Skrubningen sker ENTEN inline (`.foed(`) ELLER gennem den udskilte
        # enhed `visible_synthesis_stream`. Begge opfylder kravet; det der ikke
        # maa forekomme er en loekke der sender `_synth_event.text` direkte
        # videre.
        #
        # Vagten foelger altsaa DELEGERINGEN frem for at pinne hvor koden bor.
        # En vagt der maaler et sted braekker af en lovlig flytning — og saa
        # bliver den loesnet i stedet for fulgt. Det er saadan en vagt doer.
        assert ".foed(" in krop or "skrubbet_syntese(" in krop, \
            "en streamet syntese sender RAA tekst ud — markoerer naar skaermen"

    # Og den udskilte enhed SKAL skylle sin hale. Uden `skyl()` staar en
    # markoer til sidst tilbageholdt for evigt, og det sidste stykke svar
    # forsvinder — en tavs fejl: svaret ser bare kortere ud.
    udskilt = pathlib.Path("core/services/visible_synthesis_stream.py").read_text()
    assert ".skyl()" in udskilt, "den udskilte enhed skyller ikke sin hale"
    # I et `finally`, ikke i kroppen: afbrydes stroemmen (cutoff, en
    # udbyder-fejl), ville det tilbageholdte stykke ellers forsvinde med
    # resten. `test_en_AFBRUDT_stroem_skyller_stadig_halen` maaler adfaerden;
    # denne linje fanger flytningen.
    u_traeet = ast.parse(udskilt)
    _finallys = [x for x in ast.walk(u_traeet)
                 if isinstance(x, ast.Try) and x.finalbody
                 and ".skyl()" in ast.unparse(x.finalbody)]
    assert _finallys, ("skylningen staar ikke i et `finally` — en afbrudt "
                       "stroem ville tabe sin hale")


# --- lukning-d3 række 33: model→stream, ikke kun stream↔gemt -----------------
HAARD = "Første linje  \nAnden linje  \nTredje.\n\n- punkt  \n  fortsat\n\nSlut."


@pytest.mark.parametrize("n", [1, 2, 3, 5, 7, 64])
def test_33_haarde_linjeskift_overlever_model_til_stream(n):
    """Markdowns «  \\n» er betydning. Modeloutput == leveret prosa for tekst
    uden noter, uanset hvor strømmen knækker (også midt i de to mellemrum)."""
    assert fjern_interne_markoerer(HAARD) == HAARD
    assert _stroem(HAARD, n) == HAARD


@pytest.mark.parametrize("n", [1, 3, 8, 64])
def test_33_haardt_linjeskift_ved_siden_af_fjernet_note(n):
    tekst = "Linje a  \nLinje b.\n\n[decision-signal: x (y: z)]\n\nLinje c  \nd."
    ventet = "Linje a  \nLinje b.\n\nLinje c  \nd."
    assert fjern_interne_markoerer(tekst) == ventet
    assert _stroem(tekst, n) == ventet


def test_33_blanke_efterstillede_tomrum_efter_note_ryddes_stadig():
    tekst = "A.\n\n[decision-signal: x (y: z)]  \n\nB."
    assert fjern_interne_markoerer(tekst) == "A.\n\nB."


def test_33_markoerfri_slutprosa_bevarer_alle_utf8_bytes():
    tekst = "  Før: æøå 🙂.  \n\n\nEfter:\t日本. \nSidste\t\n  "
    ventet = tekst.encode('utf-8')
    assert fjern_interne_markoerer(tekst).encode('utf-8') == ventet
    for n in range(1, len(tekst) + 1):
        assert _stroem(tekst, n).encode('utf-8') == ventet, f'chunk={n}'
