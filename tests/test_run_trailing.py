"""Halen maa ikke forskyde historikken — hverken naar den kommer eller gaar.

## Hvad der var galt

Beskedlisten bygges som ``base_messages + exchanges + hale``. Fem steder i den
agentiske loekke blev der appendet en user-besked til ``base_messages`` midt i
en tur: styringer, hollow-promise-nudgen, hook-noter, baggrunds-shell-noter.
De landede derfor FORAN hele vaerktoejshistorikken.

To ting gik galt af det, og den anden er den dyre:

1. Historikken blev forskudt én plads, saa praefiks-cachen braekkede dér.
2. ``build_lean_base_messages`` finder den tunge hale ved at lede efter den
   SIDSTE user-besked i ``base_messages``. Kom der en ny bagest, pegede den
   ikke laengere paa halen — saa slankningen fandt intet at skaere og gav den
   FULDE hale tilbage resten af turen.

Maalt paa CT105 28/9-2026, run `bedc3ac7cd8e`:

    runde  1-12   hale  5.859 tegn   hit vokser til 130.176
    runde 13      hale 26.838 tegn   hit 9.472     miss 125.101
    runde 14      hale 26.838 tegn

Ét run, én runde: 120.704 tokens tabt genkendelse.
"""
from __future__ import annotations

import ast
import pathlib

from core.services.run_trailing import RundeHale


def test_vedvarende_beskeder_bliver_i_ALLE_foelgende_runder():
    """En styring brugeren skrev midtvejs gaelder resten af turen. Faldt den
    ud, ville historikken skifte mellem runder — samme braek, modsat vej."""
    h = RundeHale()
    h.tilfoej_vedvarende("stop med at lede i loggen", rolle="user")
    h.ny_runde()
    h.ny_runde()
    assert [m["content"] for m in h.som_liste()] == ["stop med at lede i loggen"]


def test_runde_beskeder_ryddes_ved_ny_runde():
    """Et batch-vink hoerer til den runde det blev lavet til. Blev det
    haengende, ville halen vokse for hver runde."""
    h = RundeHale()
    h.tilfoej_runde("saml dine kald")
    h.ny_runde()
    assert h.som_liste() == []


# ── Den tredje levetid: `naeste` (7/10-2026) ────────────────────────────────
#
# De fem gates i loekken fyrer ved runde-SLUT og skal praege praecis den runde
# der kommer. Foer laa de i halen som «vedvarende»: noten blev tilfoejet én
# gang, men halen sendes hver runde, saa den blev gen-sendt til turen sluttede.
# Maalt paa hollow-promise-noten alene: 426 fyringer over 356 ture og 2.226
# gen-sendinger — 5,4 i snit pr. ramt tur, vaerst 40 i én tur.


def test_naeste_gaelder_KUN_den_naeste_runde():
    """Kernen i rettelsen. Var noten «vedvarende», blev den sendt igen i hver
    runde til turen sluttede."""
    h = RundeHale()
    h.tilfoej_naeste("Du lovede lige at handle")
    h.ny_runde()                                    # noten rykker ind
    assert len(h.som_liste()) == 1
    h.ny_runde()                                    # ... og videre ud
    assert h.som_liste() == [], "noten blev haengende — det er den gamle fejl"


def test_naeste_er_USYNLIG_i_den_runde_der_loeb():
    """Gaten fyrer ved runde-SLUT. Runden der allerede er sendt maa ikke se
    noten — den hoerer til den naeste."""
    h = RundeHale()
    h.ny_runde()                                    # runden aabner
    h.tilfoej_naeste("saml dine kald")
    assert h.som_liste() == [], "noten laekkede ind i den runde der loeb"
    h.ny_runde()
    assert len(h.som_liste()) == 1


def test_naeste_staar_FOER_rundens_egne_vink():
    """Noten er aeldst naar runden aabner — den skal laeses foer vinket."""
    h = RundeHale()
    h.tilfoej_naeste("note fra gaten")
    h.ny_runde()
    h.tilfoej_runde("saml dine kald")
    indhold = [m["content"] for m in h.som_liste()]
    assert len(indhold) == 2
    assert "note fra gaten" in indhold[0]
    assert indhold[1].endswith("saml dine kald")


def test_de_tre_levetider_aeder_ikke_hinanden():
    """Den vedvarende bliver, den naeste gaar videre efter én runde, og
    rundens eget vink ryddes ved runde-graensen."""
    h = RundeHale()
    h.tilfoej_vedvarende("resten af turen")
    h.tilfoej_naeste("kun naeste")
    h.ny_runde()
    h.tilfoej_runde("kun denne")
    assert len(h.som_liste()) == 3
    h.ny_runde()
    rest = h.som_liste()
    assert len(rest) == 1 and "resten af turen" in rest[0]["content"], (
        "den vedvarende skulle overleve; naeste og runde skulle vaere vaek")


def test_et_retry_af_samme_runde_ser_den_samme_note():
    """Pumpen binder halen som default-argument for at et retry af runde K
    sender byte-identisk. Noten maa ikke kunne forsvinde under forsoeget."""
    h = RundeHale()
    h.tilfoej_naeste("note")
    h.ny_runde()
    bundet = h.som_liste()                          # pumpen binder denne
    h.ny_runde()                                    # ... og et runde-skift sker
    assert len(bundet) == 1, "retry'et fik en anden hale end foerste forsoeg"


def test_naeste_er_system_med_runtime_ramme():
    h = RundeHale()
    h.tilfoej_naeste("Du lovede lige at handle")
    h.ny_runde()
    m = h.som_liste()[0]
    assert m["role"] == "system"
    assert "ikke en besked fra brugeren" in m["content"]


def test_en_TOM_naeste_besked_kommer_ikke_med():
    """En tom besked ville aabne en ny runde uden at sige noget."""
    h = RundeHale()
    for tom in ("", None, 0):
        h.tilfoej_naeste(tom)                       # type: ignore[arg-type]
    h.ny_runde()
    assert h.som_liste() == []


# ── ARTEN: forpligtelse vs raadgivning (10/10-2026) ─────────────────────────
#
# Levetiden siger HVOR LAENGE en note bliver; arten siger HVAD den er. Skellet
# findes fordi en note i halen kun kan naa modellen ved at koere modellen igen:
# enhver note ved runde-SLUT koster +1 runde. Maalt 10/10-2026 stod batch-vinket
# i halen i runde 4, og runde 5 fulgte — én ekstra runde for et stil-raad.


def test_naeste_er_som_standard_en_FORPLIGTELSE():
    """De fem gater er forpligtelser: de fyrer fordi modellen gjorde noget
    ufuldstaendigt, og de tvinger deres runde. Standarden skal derfor vaere
    forpligtelse — en gate der blev klassificeret som raadgivning ville ikke
    kunne kraeve sin runde."""
    from core.services.run_trailing import FORPLIGTELSE
    h = RundeHale()
    h.tilfoej_naeste("Du lovede lige at handle")
    h.ny_runde()
    assert h.som_liste()[0]["art"] == FORPLIGTELSE


def test_runde_er_som_standard_en_RAADGIVNING():
    """Batch-vinket og budget-varslet kraever intet — de siger «du kunne gøre
    det anderledes», ikke «du mangler noget». De maa ikke vaere grunden til at
    turen fortsaetter."""
    from core.services.run_trailing import RAADGIVNING
    h = RundeHale()
    h.tilfoej_runde("saml dine kald")
    assert h.som_liste()[0]["art"] == RAADGIVNING


def test_arten_kan_saettes_eksplicit():
    """En kalder der ved bedre end standarden skal kunne sige det — fx en
    raadgivning der alligevel skal gaelde naeste runde."""
    from core.services.run_trailing import RAADGIVNING
    h = RundeHale()
    h.tilfoej_naeste("et raad til naeste runde", art=RAADGIVNING)
    h.ny_runde()
    assert h.som_liste()[0]["art"] == RAADGIVNING


def test_raadgivning_i_runden_taeller_KUN_det_sendte():
    """Løkken skal kunne se om runden baerer et krav. En `naeste`-note er ikke
    sendt endnu og maa derfor ikke taelles med — den ville melde om et krav i
    en runde der ikke har det."""
    from core.services.run_trailing import RAADGIVNING
    h = RundeHale()
    h.tilfoej_naeste("et raad der ikke er sendt endnu", art=RAADGIVNING)
    assert h.raadgivning_i_runden == 0        # endnu ikke rykket ind
    h.ny_runde()
    assert h.raadgivning_i_runden == 1


def test_raadgivning_i_runden_skelner_krav_fra_raad():
    """Kernebeviset: en runde med baade en forpligtelse og et raad skal vise
    at der ER et krav — ellers kunne løkken afslutte en tur der manglede
    noget."""
    h = RundeHale()
    h.tilfoej_naeste("Du lovede lige at handle")     # forpligtelse
    h.ny_runde()
    h.tilfoej_runde("saml dine kald")                # raadgivning
    assert h.raadgivning_i_runden == 1
    assert len(h.som_liste()) == 2, "forpligtelsen skal stadig vaere der"


def test_telemetrien_viser_arten_saa_en_fejlklassificering_kan_SES():
    """Uden arten i telemetrien kan en raadgivning der opfoerer sig som et krav
    ikke findes i driften — kun ved at grave i koden."""
    from core.services.run_trailing import FORPLIGTELSE, RAADGIVNING
    h = RundeHale()
    h.tilfoej_naeste("Du lovede lige at handle")
    h.ny_runde()
    h.tilfoej_runde("saml dine kald")
    t = h.telemetri()
    arter = {p["label"][:12]: p["art"] for p in t["poster"]}
    assert arter["Du lovede li"] == FORPLIGTELSE
    assert arter["saml dine ka"] == RAADGIVNING
    assert t["raadgivning"] == 1


def test_telemetriens_raadgivningstal_er_self_safe():
    t = RundeHale().telemetri()
    assert t["raadgivning"] == 0


# ── Kilde-vagt: raadgivning maa ikke tvinge en runde ────────────────────────


def test_batch_vinket_er_FJERNET_helt():
    """Vinket blev fjernet 10/10-2026 — ikke omklassificeret.

    Det var en raadgivning (laa i `runde`), men selv en raadgivning i halen
    koster +1 runde: en note ved runde-SLUT kan kun naa modellen ved at koere
    modellen igen. Maalt samme doegn stod vinket i halen i runde 4, og runde 5
    fulgte. Det dublerede desuden workflow-kontrakten, der staar permanent i
    prompten («call EVERY tool that step needs — all at once»).

    Vagtens form er derfor vendt: den fangede foer en fejlklassificering, nu
    fanger den en GENINDFOERSEL. Baade kaldet, modulet og dets test skal vaere
    vaek — en tilbagevenden til `tilfoej_runde(_vink)` er lige saa forkert som
    den var foer."""
    kilde = pathlib.Path("core/services/visible_runs.py").read_text(encoding="utf-8")
    assert "_vink" not in kilde, (
        "batch-vinket er tilbage i loekken — det koster en runde pr. tur for "
        "et stil-raad prompten allerede giver")
    assert "tool_batch_notice" not in kilde
    assert not pathlib.Path("core/services/tool_batch_notice.py").exists(), (
        "modulet skal vaere slettet, ikke bare ude af import-stien")


def test_budgetvarslet_er_ogsaa_en_RAADGIVNING():
    """Samme klasse: det siger hvor modellen er, ikke hvad den mangler."""
    # Flyttet til `round_advisory_notes` 6/12-2026 (Boy Scout-udskillelse);
    # den nye Nexus-note er samme klasse og ligger samme vej.
    kilde = pathlib.Path("core/services/round_advisory_notes.py").read_text(encoding="utf-8")
    assert "tur_hale.tilfoej_runde(varsel)" in kilde
    assert "tur_hale.tilfoej_runde(note)" in kilde
    assert "laeg_rundens_noter(" in pathlib.Path(
        "core/services/visible_runs.py").read_text(encoding="utf-8")


def test_de_fire_halegater_er_FORPLIGTELSER():
    """De skal kunne kraeve deres runde. Ligger de i `runde`, ryddes de ved
    runde-START — foer de blev sendt."""
    kilde = pathlib.Path("core/services/visible_runs.py").read_text(encoding="utf-8")
    assert kilde.count("_tur_hale.tilfoej_naeste(") >= 4


# ── Kilde-vagt: gaterne maa ikke falde tilbage til «resten af turen» ────────


def test_gaterne_bruger_naeste_ikke_vedvarende():
    """En tilbagevenden til `tilfoej_vedvarende` i loekken genindfoerer
    gen-sendingen i hver runde. Fejlen er usynlig i drift — noten «er jo med»
    — og den kostede op til 40 gentagelser i én tur."""
    kilde = pathlib.Path("core/services/visible_runs.py").read_text(encoding="utf-8")
    assert "_tur_hale.tilfoej_vedvarende(" not in kilde, (
        "en gate i loekken er faldet tilbage til «resten af turen»")
    assert kilde.count("_tur_hale.tilfoej_naeste(") >= 4, (
        "de fire halegates (hollow-promise, baggrunds-shell, stop-hook, "
        "stillingtagen) skal alle bruge `naeste`; skill-gaten skriver bevidst "
        "ikke længere i turens hale")


def test_vedvarende_staar_FOERST_fordi_de_er_aeldst():
    h = RundeHale()
    h.tilfoej_vedvarende("styring", rolle="user")
    h.tilfoej_runde("vink")
    assert h.som_liste()[0]["content"] == "styring"
    assert h.som_liste()[1]["content"].endswith("\nvink")


def test_en_TOM_besked_kommer_ikke_med():
    """En tom besked ville forskyde historikken uden at sige noget."""
    h = RundeHale()
    for tom in ("", None, 0):
        h.tilfoej_vedvarende(tom)          # type: ignore[arg-type]
        h.tilfoej_runde(tom)               # type: ignore[arg-type]
    assert h.som_liste() == []


def test_som_liste_giver_en_KOPI():
    """Pumpen binder halen som default-argument for at et retry sender
    byte-identisk. Gav vi den interne liste, ville en styring der lander
    imens aendre en runde der allerede er sendt."""
    h = RundeHale()
    h.tilfoej_vedvarende("a", rolle="user")
    foerste = h.som_liste()
    h.tilfoej_vedvarende("b", rolle="user")
    assert [m["content"] for m in foerste] == ["a"]


def test_raekkefoelgen_inden_for_hver_slags_bevares():
    h = RundeHale()
    for t in ("en", "to", "tre"):
        h.tilfoej_vedvarende(t, rolle="user")
    assert [m["content"] for m in h.som_liste()] == ["en", "to", "tre"]


def test_vedvarende_kilde_bevarer_nye_fund_men_erstatter_levende_status():
    h = RundeHale()
    h.opdater_vedvarende("agent-inbox", nyt_indhold="resultat et", aktuel_status="1 aktiv")
    h.ny_runde()
    h.opdater_vedvarende("agent-inbox", nyt_indhold="resultat et", aktuel_status="2 aktive")
    h.ny_runde()
    h.opdater_vedvarende("agent-inbox", nyt_indhold="resultat to", aktuel_status="0 aktive")

    assert h.antal_vedvarende == 1
    tekst = h.som_liste()[0]["content"]
    assert tekst.count("resultat et") == 1
    assert "resultat to" in tekst
    assert "0 aktive" in tekst
    assert "1 aktiv" not in tekst and "2 aktive" not in tekst


def test_interne_beskeder_er_system_og_aegte_styringer_er_user():
    h = RundeHale()
    h.tilfoej_vedvarende("Du lovede lige at handle")
    h.tilfoej_runde("Skriv nu dit endelige svar")
    h.tilfoej_vedvarende("stop med at lede", rolle="user")
    assert [m["role"] for m in h.som_liste()] == ["system", "user", "system"]
    assert "ikke en besked fra brugeren" in h.som_liste()[0]["content"]
    assert h.som_liste()[1]["content"] == "stop med at lede"


# ── Kilde-vagt ──────────────────────────────────────────────────────────────


def test_INTET_appendes_laengere_til_base_messages():
    """AST, ikke grep: en streng-soegning kan ikke skelne kaldet fra en
    kommentar der naevner det — og filen naevner det flere steder netop fordi
    det var fejlen.

    Det er den vagt der skal fange en tilbagevenden. Hver gang nogen skal
    tilfoeje en besked midt i en tur, er `base_messages.append` det nemme
    greb, og det er praecis det der kostede 120.704 tokens paa én runde.
    """
    traeet = ast.parse(pathlib.Path("core/services/visible_runs.py").read_text(encoding="utf-8"))
    syndere = [
        n.lineno for n in ast.walk(traeet)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and n.func.attr == "append"
        and isinstance(n.func.value, ast.Name)
        and n.func.value.id == "base_messages"
    ]
    assert not syndere, (
        f"base_messages.append paa linje {syndere} — beskeden havner foran hele "
        "vaerktoejshistorikken og braekker baade cachen og den slanke prompt")


def test_halen_bruges_FAKTISK_af_loekken():
    """En hale ingen sender er en klasse, ikke en rettelse."""
    kilde = pathlib.Path("core/services/visible_runs.py").read_text(encoding="utf-8")
    assert "_tur_hale = RundeHale()" in kilde
    assert "round_trailing=_tur_hale.som_liste()" in kilde


def test_slankningen_efterlader_et_VARIGT_spor(isolated_runtime, monkeypatch):
    """Both applied and unchanged rounds must survive a snapshot reload."""
    import asyncio
    from types import SimpleNamespace
    from core.services import central_timeseries as series
    from core.services.visible_runs_sections.round_prompt import _round_prompt

    monkeypatch.setattr(series, "_series", {})
    monkeypatch.setenv("JARVIS_AGENTIC_LEAN_PROMPT", "1")
    run = SimpleNamespace(autonomous=False, run_id="visible-round-metrics",
                          provider="deepseek", model="deepseek-flash")
    base = [{"role": "system", "content": "core"},
            {"role": "system", "content": "header\n\n[AWARENESS]\nnoise"},
            {"role": "user", "content": "task"}]
    lean = asyncio.run(_round_prompt(base, run, 1))
    assert lean[1]["content"] == "header"
    assert asyncio.run(_round_prompt(lean, run, 2)) == lean
    assert series.persist_snapshot()["status"] == "ok"
    series._series.clear()
    series._load_durable()
    records = [s.meta for s in series.recent("context", "lean_prompt")
               if s.meta.get("run_id") == run.run_id]
    assert [(r["round"], r["applied"]) for r in records] == [(2, True), (3, False)]
    assert records[0]["after_chars"] == records[1]["before_chars"]


def test_telemetrien_taeller_hver_levetid_for_sig():
    """Uden tal pr. levetid kan man ikke se om en note haenger. `naeste`
    taelles med, men maa IKKE indgaa i `beskeder`: den er ikke sendt endnu."""
    h = RundeHale()
    h.tilfoej_vedvarende("en varig note")
    h.tilfoej_naeste("en note til naeste runde")
    h.tilfoej_runde("et vink til denne runde")
    t = h.telemetri()
    assert (t["vedvarende"], t["naeste"], t["runde"]) == (1, 1, 1)
    assert t["beskeder"] == 2          # naeste sendes IKKE endnu
    assert [p["levetid"] for p in t["poster"]] == ["vedvarende", "runde"]


def test_telemetrien_viser_noten_i_PRAECIS_en_runde():
    """Kernebeviset. Den gamle fejl var netop at noten blev staaende: 2.226
    gen-sendinger over 416 ture. Telemetrien skal vise BEGGE bevaegelser — at
    noten kommer, og at den forsvinder igen. Kan den kun det foerste, maaler
    den ikke det den blev bygget til."""
    h = RundeHale()
    h.tilfoej_naeste("HOLLOW-PROMISE: du lovede et kald")
    assert h.telemetri()["beskeder"] == 0        # endnu ikke rykket ind
    h.ny_runde()
    t = h.telemetri()
    assert t["beskeder"] == 1
    assert t["poster"][0]["label"].startswith("HOLLOW-PROMISE")
    assert t["poster"][0]["levetid"] == "runde"
    h.ny_runde()
    assert h.telemetri()["beskeder"] == 0        # vaek igen


def test_telemetriens_etiket_skaeler_runtime_rammen_fra():
    """Rammen er konstant og siger intet om noten. Stod den i etiketten, ville
    hver post begynde med de samme tegn — og ingen kunne se forskel paa dem."""
    h = RundeHale()
    h.tilfoej_runde("Skriv nu dit endelige svar")
    p = h.telemetri()["poster"][0]
    assert not p["label"].startswith("[RUNTIME")
    assert p["label"].startswith("Skriv nu")
    assert p["tegn"] == len("Skriv nu dit endelige svar")


def test_telemetriens_total_er_hvad_modellen_faar():
    """`tegn` skal vaere den raa laengde INKL. runtime-rammen — det er den pris
    modellen betaler. Et tal uden rammen ville underdrive hver eneste runde."""
    h = RundeHale()
    h.tilfoej_runde("abc")
    t = h.telemetri()
    assert t["tegn"] == len(h.som_liste()[0]["content"])
    assert t["tegn"] > t["poster"][0]["tegn"]


def test_telemetrien_er_self_safe_paa_tom_hale():
    """Den kaldes inde i den hede loekke. Kaster den, vaelter den turen."""
    t = RundeHale().telemetri()
    assert t["beskeder"] == 0 and t["poster"] == []


def test_hale_telemetrien_publiceres_FAKTISK_fra_loekken():
    """En telemetri ingen publicerer, er en klasse — ikke en maaling."""
    kilde = pathlib.Path("core/services/visible_runs.py").read_text(encoding="utf-8")
    assert "runtime.visible_run_tail" in kilde
    assert "_tur_hale.telemetri()" in kilde


def test_alder_stemplet_kan_flyttes_uden_at_kaste():
    """`re` blev brugt uden at vaere importeret — og fejlen draebte turen.

    Maalt i drift 11/11-2026: ti runs doede paa rad med
    `name 're' is not defined` mellem 18:54 og 21:09. Vejen var
    `agent_result_inbox` -> `stempl_vedvarende_alder`, altsaa HVER gang en
    agent leverede sit svar i en runde efter den foerste. Foerste levering gik
    i else-grenen og slap igennem; anden levering ramte `re.sub` og kastede.
    Kaldestedet har ingen try/except, saa NameError'en gik hele vejen op og
    turen sluttede uden assistent-svar — praecis den «tavse cutoff» Bjørn
    rapporterede gentagne gange.

    Testen kalder BEGGE grene: foerst den der saetter stemplet, saa den der
    flytter tallet. Kun den anden rammer `re.sub`, og det var den der doede.
    """
    h = RundeHale()
    h.opdater_vedvarende("agent_result_inbox", nyt_indhold="RESUME: to filer aendret")

    # 1. kald: blokken findes ikke med stempel endnu -> else-grenen
    h.stempl_vedvarende_alder("agent_result_inbox", runde=2)
    tekst = h.som_liste()[-1]["content"]
    assert "LEVERET I RUNDE 1" in tekst, tekst

    # 2. kald: stemplet findes -> re.sub-grenen. Det var HER NameError'en kom.
    h.stempl_vedvarende_alder("agent_result_inbox", runde=3)
    tekst = h.som_liste()[-1]["content"]
    assert "LEVERET I RUNDE 2" in tekst, tekst
    assert "LEVERET I RUNDE 1" not in tekst, "stemplet blev lagt til i stedet for flyttet"

    # Indholdet skal staa urørt: praefiks-cachen kraever samme blok.
    assert "RESUME: to filer aendret" in tekst
