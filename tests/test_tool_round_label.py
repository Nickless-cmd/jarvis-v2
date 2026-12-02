"""Etiketten over en værktøjs-runde — «Rettede NPE i UserService».

Budgetterne og formen stammer fra Claude Codes egen kilde, læst af Jarvis
14/9-2026 (`src/services/toolUseSummary/toolUseSummaryGenerator.ts`): 300 tegn
pr. værktøj, brugerens hensigt som kontekst, og en prompt der siger
*«single-line row in a mobile app … truncates around 30 characters … think
git-commit-subject, not sentence»*.

Det er den ene af TO linjer om en runde. Den mekaniske («Kørte en kommando og
redigerede 2 filer +12 −4») siger hvad der SKETE og bygges af værktøjernes egne
resultater. Denne siger hvad runden UDRETTEDE.
"""
from __future__ import annotations

import pytest

from core.services import tool_round_label as trl


def _v(navn: str, inp: object = None, res: object = None, id_: str = "") -> dict:
    return {"name": navn, "input": inp, "result": res, "id": id_}


# ────────────────────────────────────────────────────────── hvad modellen ser

def test_hvert_kald_klippes_FOR_SIG():
    """Klippedes hele blokken under ét, ville ét stort bash-output skubbe de
    oevrige kald ud af billedet — og etiketten ville beskrive én tilfaeldig del
    af runden som om den var det hele."""
    p = trl.byg_prompt([_v("bash", {"command": "ls"}, "x" * 5000),
                        _v("read_file", {"path": "vigtig.py"}, "indhold")])
    assert "vigtig.py" in p, "det andet kald forsvandt bag det foerstes output"
    # Maal afkortningen DIREKTE. Foerste udgave taalte «hoejst ét hundrede
    # x'er i traek», hvilket er noget andet: 300 tegn rummer tre af dem.
    langt = max(len(s) for s in p.split("Output: ")[1].split("\n"))
    assert langt == trl.MAKS_PR_VAERKTOEJ, f"output klippet til {langt}"


def test_budgettet_pr_vaerktoej_er_kildens():
    assert trl.MAKS_PR_VAERKTOEJ == 300


def test_brugerens_HENSIGT_kommer_med():
    """Etiketten skal beskrive hvad runden udrettede I FORHOLD TIL det der blev
    bedt om — ikke bare hvad vaerktoejet gjorde."""
    p = trl.byg_prompt([_v("bash", {"command": "pytest"})], hensigt="ret den fejl i login")
    assert "ret den fejl i login" in p


def test_en_tom_hensigt_fylder_ingenting():
    p = trl.byg_prompt([_v("bash", {"command": "ls"})], hensigt="   ")
    assert "Brugeren bad om" not in p


def test_et_kald_UDEN_navn_springes_over():
    """En halvt streamet raekke har ikke noget navn endnu. «Vaerktoej: » med
    ingenting efter ville faa modellen til at digte."""
    p = trl.byg_prompt([_v("", {"a": 1}), _v("bash", {"command": "ls"})])
    assert p.count("Værktøj:") == 1


def test_None_bliver_TOMT_og_ikke_teksten_None():
    p = trl.byg_prompt([_v("bash", None, None)])
    assert "None" not in p


def test_nylinjer_i_output_braekker_ikke_billedet():
    """Et bash-output med linjeskift ville ellers se ud som flere felter."""
    p = trl.byg_prompt([_v("bash", {"command": "ls"}, "a\nb\nc")])
    assert "Output: a b c" in p


# ─────────────────────────────────────────────────────────────── selve etiketten

def test_etiketten_er_KORT(monkeypatch):
    monkeypatch.setattr(trl, "_kald_model", lambda p: "ord " * 40)
    ud = trl.etiket([_v("bash", {"command": "ls"})])
    assert len(ud) <= trl.MAKS_ETIKET
    assert not ud.endswith("or"), "klippet midt i et ord"


def test_punktum_og_anfoerselstegn_fjernes(monkeypatch):
    """Det er et commit-emne, ikke en saetning."""
    monkeypatch.setattr(trl, "_kald_model", lambda p: '«Rettede NPE i UserService.»')
    assert trl.etiket([_v("bash")]) == "Rettede NPE i UserService"


def test_kun_FOERSTE_linje(monkeypatch):
    """Fiksturen baerer stien, fordi opdigt-vagten ellers — med rette —
    kasserer en etiket der naevner en fil kaldet aldrig roerte. Den fangede
    denne test da vagten kom til, og fiksturen var det der ikke lignede
    virkeligheden."""
    monkeypatch.setattr(trl, "_kald_model", lambda p: "Læste config.json\n\nHer er hvorfor:")
    assert trl.etiket([_v("read_file", {"path": "config.json"})]) == "Læste config.json"


def test_INGEN_vaerktoejer_giver_intet_kald(monkeypatch):
    kaldt: list[int] = []
    monkeypatch.setattr(trl, "_kald_model", lambda p: kaldt.append(1) or "x")
    assert trl.etiket([]) == ""
    assert trl.etiket([_v("")]) == ""
    assert kaldt == []


def test_en_MODELFEJL_giver_tomt_og_kaster_ikke(monkeypatch):
    """En etiket er en overskrift. En tur maa aldrig vaelte fordi overskriften
    ikke kunne skrives — CC's egen kilde loggger og lader kaldet passere."""
    monkeypatch.setattr(trl, "_kald_model",
                        lambda p: (_ for _ in ()).throw(RuntimeError("nede")))
    assert trl.etiket([_v("bash", {"command": "ls"})]) == ""


def test_et_TOMT_modelsvar_giver_tomt(monkeypatch):
    monkeypatch.setattr(trl, "_kald_model", lambda p: "   ")
    assert trl.etiket([_v("bash")]) == ""


# ────────────────────────────────────────── etiketten haefter paa SIT batch

def test_tool_use_ids_baeres_med():
    """CC baerer det samme som `preceding_tool_use_ids`, og det er ikke pynt:
    uden det haefter etiketten sig paa en PLADS i stroemmen i stedet for paa
    sit batch, og en sen etiket ville saette sig over de forkerte kald."""
    assert trl.tool_use_ids([_v("bash", id_="a"), _v("read_file", id_="b")]) == ["a", "b"]


def test_kald_uden_id_udelades_frem_for_at_faa_en_tom_plads():
    assert trl.tool_use_ids([_v("bash", id_=""), _v("read_file", id_="b")]) == ["b"]


def test_tool_use_id_accepteres_ogsaa_som_navn():
    """Serveren og klienten kalder feltet hver sit."""
    assert trl.tool_use_ids([{"name": "bash", "tool_use_id": "z"}]) == ["z"]


# ──────────────────────────────────────────── den betalte lane er FORBUDT

def test_der_bruges_en_LOKAL_model():
    """CC bruger Haiku — den lille hjaelpe-model — netop fordi det er
    nyttearbejde. CLAUDE.md siger det samme: billige modeller maa STOETTE ham,
    ikke definere ham. En etiket er ikke hans samtale, den er en overskrift
    over den."""
    import inspect
    kilde = inspect.getsource(trl)
    assert "127.0.0.1" in kilde
    assert "deepseek.com" not in kilde


def test_ventetiden_har_et_loft():
    """Et loefte der ikke er indfriet inden da, er uinteressant.

    Loftet blev haevet fra 3 til 6 s 17/9-2026, fordi maalingen viste hvad det
    KOSTEDE: paa aegte runder ramte de lange kald loftet og gav TOM etiket.
    Ingen venter paa den — traaden er daemon, og etiketten baerer sine
    tool_use_ids, saa den finder sine kald uanset hvornaar den lander. Loftet
    findes stadig, fordi et kald der haenger, ikke maa haenge for evigt.
    """
    assert trl.TIMEOUT_S <= 8.0


def test_prompten_vokser_ikke_med_en_KAEMPE_runde():
    """En runde paa 50 kald gav 15.000 tegns prompt og dermed timeout. De
    foerste kald siger hvad runden handlede om; resten taelles."""
    kald = [{"name": f"vaerktoej_{i}", "input": {"x": "y" * 200}} for i in range(50)]
    p = trl.byg_prompt(kald)
    assert p.count("Værktøj: ") == trl.MAKS_KALD
    assert "(og 42 kald mere i samme runde)" in p


# ────────────────────────────── serverens EGEN form (14/9-2026)
#
# Runde-løkken i `visible_runs` holder kaldene i OpenAI-form:
# `{id, type, function: {name, arguments}}` — og UDEN resultater. Målt: det
# koster næsten ingenting. Samme fire runder med og uden outputs gav
# «Rettede fejl i login» begge gange, og «Søgte i heartbeat_model_provider»
# uden outputs mod «Søgte i heartbeat_runtime» med — den uden er endda mere
# præcis. Derfor kobles den på den form serveren HAR, frem for at vente på en
# den ikke har.

def test_openai_formen_forstaas():
    p = trl.byg_prompt([{"id": "a", "type": "function",
                         "function": {"name": "bash", "arguments": '{"command": "ls"}'}}])
    assert "Værktøj: bash" in p
    assert '"command": "ls"' in p


def test_id_hentes_ogsaa_fra_openai_formen():
    kald = [{"id": "call_1", "function": {"name": "bash", "arguments": "{}"}}]
    assert trl.tool_use_ids(kald) == ["call_1"]


def test_de_to_former_kan_BLANDES():
    """En runde kan indeholde begge, og en etiket der tier om halvdelen er
    værre end ingen."""
    p = trl.byg_prompt([
        {"id": "a", "function": {"name": "bash", "arguments": "{}"}},
        {"name": "read_file", "input": {"path": "x.py"}},
    ])
    assert p.count("Værktøj:") == 2


def test_et_openai_kald_UDEN_navn_springes_over():
    p = trl.byg_prompt([{"id": "a", "function": {"name": "", "arguments": "{}"}},
                        {"name": "bash", "input": {}}])
    assert p.count("Værktøj:") == 1


# ───────────────────────────── opdigt kasseres (14/9-2026, maalt i produktion)
#
# Foerste ægte etiketter: «Kørte ssh og hentede logfiler» (god) og
# «Søgte i bash/» (opdigt). Den anden er modellen der efteraber promptens eget
# eksempel «Søgte i auth/» og opfinder et bibliotek `bash/` der ikke findes.
#
# En strammere prompt er et haab. Huset har et bedre greb: `explore_claim_check`
# slaar paastande op i kilden. Samme princip her — en etiket der naevner en sti
# eller et navn der ikke staar i kaldene, er opdigt. En kedelig etiket er
# harmloes; en der lyver om hvad der skete, er ikke.

def test_en_opdigtet_sti_kasseres(monkeypatch):
    """Det ægte fund fra produktion."""
    monkeypatch.setattr(trl, "_kald_model", lambda p: "Søgte i bash/")
    assert trl.etiket([_v("bash", {"command": "ssh bs@10.0.0.39 'journalctl -n 50'"})]) == ""


def test_en_sti_der_FAKTISK_staar_i_kaldet_slipper_igennem(monkeypatch):
    monkeypatch.setattr(trl, "_kald_model", lambda p: "Læste config.json")
    assert trl.etiket([_v("read_file", {"path": "apps/config.json"})]) == "Læste config.json"


def test_et_navn_med_understreg_efterproeves_ogsaa(monkeypatch):
    monkeypatch.setattr(trl, "_kald_model", lambda p: "Søgte i heartbeat_model_provider")
    kald = [_v("grep", {"pattern": "heartbeat_model_provider"})]
    assert trl.etiket(kald) == "Søgte i heartbeat_model_provider"
    monkeypatch.setattr(trl, "_kald_model", lambda p: "Søgte i noget_der_ikke_findes")
    assert trl.etiket(kald) == ""


def test_almindelige_ORD_efterproeves_ikke(monkeypatch):
    """«Kørte ssh og hentede logfiler» skal igennem. Kraevede vi at hvert ord
    stod i kaldet, ville enhver omskrivning blive kasseret — og en etiket der
    kun maa gentage input er ikke en etiket."""
    monkeypatch.setattr(trl, "_kald_model", lambda p: "Kørte ssh og hentede logfiler")
    ud = trl.etiket([_v("bash", {"command": "ssh bs@10.0.0.39 'journalctl -n 50'"})])
    assert ud == "Kørte ssh og hentede logfiler"


def test_tal_og_korte_stumper_udloeser_ikke_vagten(monkeypatch):
    """«2 filer» og «v2» maa ikke se ud som opdigtede stier."""
    monkeypatch.setattr(trl, "_kald_model", lambda p: "Rettede 2 fejl")
    assert trl.etiket([_v("edit_file", {"path": "a.py"})]) == "Rettede 2 fejl"


# ──────────────────────────── etiketten maa ikke VAERE kommandoen (17/9-2026)
#
# Maalt paa 45 aegte etiketter i produktion: «Sed 645 700p chatview tsx», «cd
# /media/projects/jarvis-v2 && grep -n», «Grep -rn instrument_fix core»,
# «Grepede approved i core apps py», «Sættede maksimum til 5 kald». Etiketten
# blev kommandolinjen igen — praecis det den mekaniske linje viser i forvejen —
# eller et engelsk kommandonavn boejet som et dansk verbum.

@pytest.mark.parametrize("raa", [
    "Sed 645 700p chatview tsx",
    "cd /media/projects/jarvis-v2 && grep -n",
    "Grep -rn instrument_fix core",
    "Grepede approved i core apps py",
    "CD'et til projects jarvis v2",
    "git log for de sidste 25",
])
def test_en_etiket_der_bare_gentager_kommandoen_kasseres(monkeypatch, raa):
    monkeypatch.setattr(trl, "_kald_model", lambda p: raa)
    assert trl.etiket([_v("bash", {"command": "cd /media/projects/jarvis-v2 && grep -rn x core"})]) == ""


@pytest.mark.parametrize("raa", [
    "Søgte efter instrument_fix i core",
    "Læste linjerne i chatview",
    "Hentede historikken fra repoet",
])
def test_en_RIGTIG_etiket_om_de_samme_kald_slipper_igennem(monkeypatch, raa):
    """Vagten maa ikke ramme etiketter der BESKRIVER en kommando i stedet for
    at gentage den — det er hele den form vi beder om."""
    monkeypatch.setattr(trl, "_kald_model", lambda p: raa)
    kald = [_v("bash", {"command": "cd /repo && grep -rn instrument_fix core chatview historikken"})]
    assert trl.etiket(kald) == raa


def test_et_naeget_verbum_er_ikke_en_etiket(monkeypatch):
    """Maalt: modellen svarede «Søgte agent-21cc158c0a274d98ae2e4c0fb56bb57»,
    og klipningen ved 40 tegn aad hele objektet. Tilbage stod «Søgte», som
    ikke siger mere end den mekaniske linje."""
    monkeypatch.setattr(trl, "_kald_model",
                        lambda p: "Søgte agent-21cc158c0a274d98ae2e4c0fb56bb57xyz")
    assert trl.etiket([_v("bash", {"command": "grep agent-21cc158c0a274d98ae2e4c0fb56bb57xyz x"})]) == ""


def test_efterproevningen_ser_bort_fra_KASSE(monkeypatch):
    """Modellen retter gerne begyndelsesbogstavet. Et match der kraevede samme
    kasse ville kassere en RIGTIG etiket."""
    monkeypatch.setattr(trl, "_kald_model", lambda p: "Læste Config.json")
    assert trl.etiket([_v("read_file", {"path": "apps/config.json"})]) == "Læste Config.json"


# ──────── to fejl fra anden produktions-runde (14/9-2026)
#
# Fem ægte etiketter efter opdigt-vagten. Tre var gode. To var ikke:
#
#   «Skriv etiketten: Kørte beacon scriptet»  — modellen skrev min INSTRUKTION
#                                               med som en del af svaret
#   «Restartede crash-beacon og hentede»      — klippet ved 40 tegn og efterlod
#                                               et hængende bindeord
#
# Begge er mekaniske. En etiket der bærer sin egen prompt, og en der slutter
# på «og», ligner begge en fejl i appen — og de ER det.

def test_en_laekket_instruktion_fjernes(monkeypatch):
    """Det ægte fund. Modellen skrev prompten med."""
    monkeypatch.setattr(trl, "_kald_model", lambda p: "Skriv etiketten: Kørte beacon scriptet")
    assert trl.etiket([_v("bash", {"command": "./beacon.sh"})]) == "Kørte beacon scriptet"


def test_flere_former_for_instruktion(monkeypatch):
    for raa in ("Etiket: Læste loggen", "etiketten: Læste loggen",
                "Svar: Læste loggen", "Etiket - Læste loggen"):
        monkeypatch.setattr(trl, "_kald_model", lambda p, r=raa: r)
        assert trl.etiket([_v("bash", {"command": "cat log"})]) == "Læste loggen", raa


def test_et_almindeligt_kolon_MIDT_i_etiketten_roeres_ikke(monkeypatch):
    """«Kørte: ls» ville vaere en anden sag — men kun et kendt instruktions-ord
    foran kolonet maa udloese det. Ellers ville vi klippe i rigtige etiketter."""
    monkeypatch.setattr(trl, "_kald_model", lambda p: "Kørte ls: fandt 3 filer")
    assert trl.etiket([_v("bash", {"command": "ls"})]) == "Kørte ls: fandt 3 filer"


def test_en_KLIPPET_etiket_slutter_hvor_et_led_slutter(monkeypatch):
    """Det ægte fund: «Restartede crash-beacon og hentede».

    Den ender IKKE paa et bindeord — den ender paa et VERBUM hvis objekt blev
    klippet vaek, og derfor kunne en liste over bindeord aldrig fange den.
    Foerste udgave af den her test proevede netop for et haengende bindeord og
    bestod TOMT: to mutationer overlevede den.

    Reglen er en anden: er teksten klippet, ryger det sidste led med.
    """
    monkeypatch.setattr(
        trl, "_kald_model",
        lambda p: "Restartede crash-beacon og hentede logfilerne bagefter ogsaa")
    ud = trl.etiket([_v("bash", {"command": "systemctl restart crash-beacon"})])
    assert ud == "Restartede crash-beacon", ud


def test_en_KORT_etiket_med_og_klippes_IKKE(monkeypatch):
    """Var den ikke klippet, er «og» forfatterens egen saetning."""
    monkeypatch.setattr(trl, "_kald_model", lambda p: "Læste og rettede filen")
    assert trl.etiket([_v("edit_file", {"path": "filen.py"})]) == "Læste og rettede filen"


def test_klipning_efterlader_ikke_et_haengende_ord(monkeypatch):
    """Uden led-skel, men med et forholdsord til sidst efter klipningen.

    Foerste udgave brugte en tekst med «og» i — og saa var det LED-reglen der
    ryddede op, ikke den her loekke. Testen bestod uden loekken, og mutationen
    overlevede. Inputtet er nu valgt saa KUN loekken kan redde den: klippet
    ved 40 tegn ender den paa «til».
    """
    monkeypatch.setattr(trl, "_kald_model",
                        lambda p: "Læste beskeden fra brugeren til systemet med")
    ud = trl.etiket([_v("read_file", {"path": "a.py"})])
    assert ud == "Læste beskeden fra brugeren", ud


def test_et_forholdsord_til_sidst_ryger_ogsaa_UDEN_klipning(monkeypatch):
    """«Skrev den nye fil til disken som» er en braekket saetning uanset om den
    blev klippet. Loekken koerer derfor altid."""
    monkeypatch.setattr(trl, "_kald_model", lambda p: "Skrev den nye fil til disken som")
    assert trl.etiket([_v("write_file", {"path": "a.py"})]) == "Skrev den nye fil til disken"


def test_en_klippet_etiket_uden_led_MARKERES(monkeypatch):
    """«Undersøgte hvordan etiketter bliver» ser faerdig ud og er det ikke.

    Maalt 18/11-2026 paa Jarvis' egne runde-linjer: tre af dem endte paa et
    verbum hvis objekt var klippet vaek, og hverken et led eller et bindeord
    kunne fjernes. Uden markering staar der en uafsluttet saetning foran
    brugeren som om den var hel.
    """
    monkeypatch.setattr(
        trl, "_kald_model",
        lambda p: "Undersøgte hvordan etiketter bliver klippet når de er for lange")
    ud = trl.etiket([_v("read_file", {"path": "a.py"})])
    assert ud.endswith("…"), ud
    assert len(ud) <= trl.MAKS_ETIKET, ud


def test_en_klippet_etiket_MED_led_faar_ingen_markering(monkeypatch):
    """Skete der en oprydning, er saetningen hel og skal staa uden markering.

    Ellers ville vaernet goere hver eneste klippede etiket til en afbrydelse,
    ogsaa dem der slutter praecist.
    """
    monkeypatch.setattr(
        trl, "_kald_model",
        lambda p: "Restartede crash-beacon og hentede logfilerne bagefter ogsaa")
    ud = trl.etiket([_v("bash", {"command": "systemctl restart crash-beacon"})])
    assert ud == "Restartede crash-beacon", ud
    assert not ud.endswith("…"), ud


# ─────────────────────────────────────────── verbet må ikke lyve (19/9-2026)

def test_skrive_verbum_over_en_ren_laesning_kasseres(monkeypatch):
    """Maalt i Bjoerns traad: «Redigerede rediger-mig.txt» over ÉN
    `operator_read_file`. Navnet stod i kaldet, saa navne-vagten lod den gaa."""
    monkeypatch.setattr(trl, "_kald_model", lambda p: "Redigerede rediger-mig.txt")
    v = _v("operator_read_file", {"path": "/home/bs/test-jarvis-bro/rediger-mig.txt"})
    assert trl.etiket([v]) == ""


def test_skrive_verbum_over_en_rigtig_redigering_bestaar(monkeypatch):
    monkeypatch.setattr(trl, "_kald_model", lambda p: "Redigerede rediger-mig.txt")
    v = _v("operator_edit_file", {"path": "/home/bs/rediger-mig.txt", "old_string": "a", "new_string": "b"})
    assert trl.etiket([v, _v("search", {"pattern": "x"})]) == "Redigerede rediger-mig.txt"


def test_laese_verbum_over_en_laesning_bestaar(monkeypatch):
    monkeypatch.setattr(trl, "_kald_model", lambda p: "Læste rediger-mig.txt")
    v = _v("operator_read_file", {"path": "/home/bs/rediger-mig.txt"})
    assert trl.etiket([v]) == "Læste rediger-mig.txt"


# ─────────────────────────────── Jarvis' egen beskrivelse vinder (19/9-2026)

def test_et_kald_med_egen_beskrivelse_faar_ingen_etiket(monkeypatch):
    kaldt = []
    monkeypatch.setattr(trl, "_kald_model", lambda p: kaldt.append(p) or "Tjekkede status")
    v = _v("bash", {"command": "git status", "description": "Vis arbejdstræets status"})
    assert trl.etiket([v]) == ""
    assert kaldt == [], "modellen skal slet ikke kaldes"


def test_ogsaa_i_openai_form_med_arguments_som_streng(monkeypatch):
    monkeypatch.setattr(trl, "_kald_model", lambda p: "Tjekkede status")
    v = {"id": "c1", "type": "function", "function": {"name": "bash",
         "arguments": '{"command": "git status", "description": "Vis status"}'}}
    assert trl.etiket([v]) == ""


def test_en_beskrivelse_der_bare_er_kommandoen_taeller_ikke(monkeypatch):
    monkeypatch.setattr(trl, "_kald_model", lambda p: "Tjekkede arbejdstræet")
    v = _v("bash", {"command": "git status", "description": "git status"})
    assert trl.etiket([v]) == "Tjekkede arbejdstræet"


def test_flere_kald_faar_stadig_etiket(monkeypatch):
    monkeypatch.setattr(trl, "_kald_model", lambda p: "Tjekkede repoet")
    a = _v("bash", {"command": "git status", "description": "Vis status"})
    b = _v("bash", {"command": "git log", "description": "Vis historik"})
    assert trl.etiket([a, b]) == "Tjekkede repoet"


# ────────────────────── Jarvis' egen linje for HELE runden (18/11-2026)
#
# `description` beskriver ÉT kald og bruges kun når runden ER det ene kald.
# Ved flere kald fandtes ingen plads til hans eget sprog, så etiketten blev
# altid modellens. `runde_etiket` er den plads — og den er ikke en fritagelse:
# teksten går gennem PRÆCIS samme værn som modellens svar.

def test_egen_linje_bruges_ved_FLERE_kald(monkeypatch):
    """Kernen i laget: én linje skrevet i ét kald dækker hele forløbet."""
    kaldt = []
    monkeypatch.setattr(trl, "_kald_model", lambda p: kaldt.append(p) or "Modellens linje")
    a = _v("bash", {"command": "grep -rn x", "runde_etiket": "Fandt de tre kaldesteder"})
    b = _v("read_file", {"path": "/x/y.py"})
    assert trl.etiket([a, b]) == "Fandt de tre kaldesteder"
    assert kaldt == [], "modellen skal ikke kaldes når Jarvis selv skrev linjen"


def test_egen_linje_kan_staa_i_et_SENERE_kald(monkeypatch):
    """Runden er forløbet, ikke det første kald — feltet læses fra alle."""
    monkeypatch.setattr(trl, "_kald_model", lambda p: "Modellens linje")
    a = _v("bash", {"command": "ls"})
    b = _v("bash", {"command": "git log", "runde_etiket": "Sammenlignede to logs"})
    assert trl.etiket([a, b]) == "Sammenlignede to logs"


def test_egen_linje_i_openai_form(monkeypatch):
    monkeypatch.setattr(trl, "_kald_model", lambda p: "Modellens linje")
    v = {"id": "c1", "type": "function", "function": {
        "name": "bash", "arguments": '{"command": "ls", "runde_etiket": "Listede mappen"}'}}
    assert trl.etiket([v]) == "Listede mappen"


def test_runde_etiket_har_forrang_over_description_ved_ET_kald(monkeypatch):
    """Ellers blev feltet tavst ignoreret netop når runden var ét kald.

    `_har_egen_beskrivelse` returnerer `""` for ét kald med en brugbar
    `description` — så et `runde_etiket` skrevet i samme kald forsvandt uden
    spor. Feltet ville se ud som om det virkede, men aldrig gøre det.
    """
    kaldt = []
    monkeypatch.setattr(trl, "_kald_model", lambda p: kaldt.append(p) or "Modellens linje")
    v = _v("bash", {"command": "git status", "description": "Vis arbejdstræets status",
                    "runde_etiket": "Tjekkede om træet var rent"})
    assert trl.etiket([v]) == "Tjekkede om træet var rent"
    assert kaldt == [], "hans egen linje skal bruges — ikke modellen"


def test_OPDIGTET_navn_i_egen_linje_kasseres(monkeypatch):
    """Værnet læser KALDENE, ikke hans egen tekst. Ellers kunne han opfinde et
    filnavn og få det godkendt fordi det stod i hans egen sætning."""
    monkeypatch.setattr(trl, "_kald_model", lambda p: "Læste konfigurationen")
    a = _v("bash", {"command": "ls", "runde_etiket": "Rettede fejlen i auth/login.py"})
    assert trl.etiket([a]) == "Læste konfigurationen", "den opdigtede sti skal kasseres"


def test_danske_sammensætninger_med_bindestreg_slipper_igennem(monkeypatch):
    """Bindestreg er dansk ortografi, ikke en sti-separator.

    Målt 18/11-2026: fem af seks ægte linjer blev kasseret — «tænke-resuméet»,
    «runde-etiketten», «tool-linjen», «selv-tilliden», «etiket-maskineriet» —
    fordi navne-vægten læste dem som opdigtede filnavne. En vagt der afviser
    korrekt sprog er ikke en vagt; den er en tavs etiket-dræber, og runden
    faldt tilbage til den lokale model uden at nogen så hvorfor.
    """
    monkeypatch.setattr(trl, "_kald_model", lambda p: "skal ikke kaldes")
    a = _v("read_file", {"path": "/x/y.py", "runde_etiket": "Læste tænke-resuméet"})
    assert trl.etiket([a]) == "Læste tænke-resuméet"


def test_en_sti_med_bindestreg_efterproeves_STADIG(monkeypatch):
    """Undtagelsen gælder sammensatte ORD — ikke stier.

    En sti med bindestreg har stadig et skråstreg eller en endelse, så den
    skal fanges på præcis samme måde som før. Ellers ville rettelsen ovenfor
    have åbnet et hul hvor opdigtede filnavne slap igennem.
    """
    monkeypatch.setattr(trl, "_kald_model", lambda p: "Læste konfigurationen")
    a = _v("read_file", {"path": "/x/y.py", "runde_etiket": "Rettede auth-login.ts"})
    assert trl.etiket([a]) == "Læste konfigurationen", "stien skal stadig kasseres"


def test_SKRIVE_verbum_over_ren_laesning_kasseres(monkeypatch):
    """Målt 19/9: modellen skrev «Redigerede …» over en ren læsning. Jarvis må
    ikke kunne gøre det samme bare fordi det er ham."""
    monkeypatch.setattr(trl, "_kald_model", lambda p: "Læste filen")
    a = _v("read_file", {"path": "/x/y.py", "runde_etiket": "Redigerede y.py"})
    assert trl.etiket([a]) == "Læste filen"


def test_KOMMANDOLINJE_som_egen_linje_kasseres(monkeypatch):
    monkeypatch.setattr(trl, "_kald_model", lambda p: "Søgte i filen")
    a = _v("bash", {"command": "grep -rn x", "runde_etiket": "grep -rn x"})
    assert trl.etiket([a]) == "Søgte i filen"


def test_et_noegent_verbum_som_egen_linje_kasseres(monkeypatch):
    monkeypatch.setattr(trl, "_kald_model", lambda p: "Søgte i filen")
    a = _v("bash", {"command": "grep -rn x", "runde_etiket": "Søgte"})
    assert trl.etiket([a]) == "Søgte i filen"


def test_egen_linje_klippes_og_ryddes_som_modellens(monkeypatch):
    """Anførselstegn, punktum og længde: samme `_ryd` som modellens svar."""
    monkeypatch.setattr(trl, "_kald_model", lambda p: "Modellens linje")
    a = _v("bash", {"command": "ls", "runde_etiket": '"Listede mappen."'})
    assert trl.etiket([a]) == "Listede mappen"


def test_egen_runde_etiket_finder_feltet_og_ellers_tom():
    assert trl.egen_runde_etiket([_v("bash", {"runde_etiket": "  Noget  "})]) == "Noget"
    assert trl.egen_runde_etiket([_v("bash", {"command": "ls"})]) == ""
    assert trl.egen_runde_etiket([]) == ""


def test_egen_runde_etiket_taaler_oedelagt_json():
    v = {"name": "bash", "input": "{ikke json"}
    assert trl.egen_runde_etiket([v]) == ""


def test_parameter_egen_gaar_forud_for_feltet(monkeypatch):
    """Kalderen kan sende linjen direkte; feltet er den anden vej ind."""
    monkeypatch.setattr(trl, "_kald_model", lambda p: "Modellens linje")
    a = _v("bash", {"command": "ls", "runde_etiket": "Fra feltet"})
    assert trl.etiket([a], egen="Fra parameteren") == "Fra parameteren"


def test_uden_egen_linje_er_adfaerden_uaendret(monkeypatch):
    """Ingen regression: uden feltet skriver modellen som før."""
    monkeypatch.setattr(trl, "_kald_model", lambda p: "Tjekkede repoet")
    a = _v("bash", {"command": "git status"})
    b = _v("bash", {"command": "git log"})
    assert trl.etiket([a, b]) == "Tjekkede repoet"


# ─────────────────────────────────────────── tiden: aktiv = nutid, færdig = datid
#
# Bjørn 18/11-2026: «det aktive runde linje skal være nutid og den færdige runde
# linjes samlet forløb datid». Den kørende linje skrives i klienten
# (`summarizeRound`, «Læser 3 filer»). Denne funktion skriver den FÆRDIGE, og
# den skal derfor stå i datid. Målt over 400 linjer 18/11: «Gør måling til
# test» stod 11 gange og «Måler …» enkelte — alle tre i den færdige rundes
# linje, hvor de lyver om tiden.


def test_linje_i_NUTID_kasseres(monkeypatch):
    """«Måler …» beskriver noget der sker nu — ikke et afsluttet forløb."""
    monkeypatch.setattr(trl, "_kald_model", lambda p: "Måler 19/11-fødslen")
    v = _v("bash", {"command": "ls"})
    assert trl.etiket([v]) == ""


def test_linje_i_BYDEform_kasseres(monkeypatch):
    """«Gør måling til test» er en opgave, ikke et forløb — målt 11 gange."""
    monkeypatch.setattr(trl, "_kald_model", lambda p: "Gør måling til test")
    v = _v("bash", {"command": "ls"})
    assert trl.etiket([v]) == ""


def test_linje_i_DATID_slipper_igennem(monkeypatch):
    """Værnet må ikke afvise det rigtige: datid er hele pointen."""
    monkeypatch.setattr(trl, "_kald_model", lambda p: "Målte fødslen")
    v = _v("bash", {"command": "ls"})
    assert trl.etiket([v]) == "Målte fødslen"


def test_egen_linje_i_NUTID_kasseres_ogsaa(monkeypatch):
    """Værnet gælder BEGGE forfattere.

    Ellers ville «jeg skriver den selv» betyde «jeg godkender den selv», og så
    forsvandt den eneste uafhængige læser af kaldene. Min linje afvises, og
    modellen overtager — med datid.
    """
    kaldt: list[str] = []
    monkeypatch.setattr(trl, "_kald_model", lambda p: kaldt.append(p) or "Søgte i filerne")
    v = _v("bash", {"command": "ls", "runde_etiket": "Søger i filerne"})
    assert trl.etiket([v]) == "Søgte i filerne"
    assert kaldt, "modellen skulle have overtaget efter afvisningen"


# ──────────────────── feltet skal sidde paa de vaerktoejer der ARBEJDER
#
# Maalt 18/11-2026: `runde_etiket` blev monteret paa elleve fil- og
# soegevaerktoejer, men `bash_session_run` — netop den kanal husets egne regler
# foretraekker frem for loese bash-kald — fik det ikke. Ingen test fangede det;
# det blev opdaget ved at maale det INDLAESTE skema. En runde der kun koerer
# gennem sessionen fik derfor modellens linje, og det er de runder hvor hans
# eget sprog betyder mest.

#: De vaerktoejer en RUNDE kan bestaa af. Kommer der en ny shell- eller
#: fil-kanal, hoerer den her — ellers faar dens runder modellens linje.
_RUNDE_VAERKTOEJER = (
    "bash",
    "operator_bash",
    "bash_session_run",
    "operator_bash_session_run",
    "operator_session_run",
    "read_file",
    "operator_read_file",
    "write_file",
    "operator_write_file",
    "edit_file",
    "operator_edit_file",
    "operator_multi_edit",
    "search",
    "find_files",
)


def test_feltet_sidder_paa_de_vaerktoejer_der_ARBEJDER():
    """Vagten der ville have fanget hullet den 18/11."""
    from core.tools.simple_tools_definitions import TOOL_DEFINITIONS

    props: dict[str, dict] = {}
    for d in TOOL_DEFINITIONS:
        f = d.get("function") or {}
        navn = f.get("name")
        if navn:
            props[str(navn)] = (f.get("parameters") or {}).get("properties") or {}

    # Et navn der er forsvundet maa ikke goere vagten tavst groen: saa pegede
    # listen paa noget andet end det der koerer, og den vogtede ingenting.
    forsvundet = [n for n in _RUNDE_VAERKTOEJER if n not in props]
    assert not forsvundet, f"listen peger paa vaerktoejer der ikke findes: {forsvundet}"

    mangler = [n for n in _RUNDE_VAERKTOEJER if "runde_etiket" not in props[n]]
    assert not mangler, (
        f"disse kan baere en runde, men mangler runde_etiket: {mangler}. "
        "Uden feltet skriver den lokale model linjen for deres runder."
    )


def test_et_SESSION_kald_baerer_linjen(monkeypatch):
    """Den kanal husets regler foretraekker skal ogsaa kunne baere linjen."""
    kaldt: list[str] = []
    monkeypatch.setattr(trl, "_kald_model", lambda p: kaldt.append(p) or "Modellens linje")
    v = _v("bash_session_run", {
        "session_id": "s1", "command": "pytest -q",
        "runde_etiket": "Kørte testene i sessionen",
    })
    assert trl.etiket([v]) == "Kørte testene i sessionen"
    assert not kaldt, "modellen skulle ikke vaere kaldt naar linjen holdt"


# ───────────────────────────────── værn mod opdigtede SHA'er og verber der ikke passer (2/12-2026, tur 331191)

def _bash(kommando: str, res: object = "ok") -> dict:
    return _v("bash_session_run", {"command": kommando}, res)


@pytest.mark.parametrize(
    "tekst, kald, forventet",
    [
        # SHA i etiketten der ikke står i kaldene → kasseret
        ("Pushede HEAD 7a3b2c1 til main", [_bash("git push origin main", "To github.com b48a2d697..48f7fc99b main -> main")], ""),
        # Versalt første ord (kommando, ikke verbum) → kasseret
        ("PUSH til main, HEAD: opdateret", [_bash("git push origin main")], ""),
        # SHA der STÅR i kaldets output er sand → bevares
        ("Pushede b48a2d697 til main", [_bash("git push origin main", "To github.com 123..b48a2d697 main -> main")], "Pushede b48a2d697 til main"),
        # Versionsnumre er ikke hex
        ("Pushede release 0.6.473", [_bash("git push origin main", "release 0.6.473")], "Pushede release 0.6.473"),
    ],
)
def test_hex_og_versaler_doemmes_mod_kaldene(tekst, kald, forventet):
    assert trl._doem(tekst, kald, trl.byg_prompt(kald)) == forventet


@pytest.mark.parametrize(
    "tekst, kald, forventet",
    [
        # commit-beskeden gengivet som handling → erstattet af familiens eget verbum
        ("Undersøgede hvorfor fejl gentog", [_v("commit_attributed", {"message": "docs: undersøg hvorfor fejl gentog"})], "Committede ændringerne"),
        ("Fjernede release-note for Desk", [_bash("git merge origin/main --no-edit", "Merge made")], "Flettede ændringerne"),
        ("Hentede historikken for main", [_bash("git push origin main")], "Pushede ændringerne"),
        # rigtigt verbum bevares
        ("Committede docs-rettelsen", [_v("commit_attributed", {"message": "docs: rettelse"})], "Committede docs-rettelsen"),
        ("Pushede til main", [_bash("git push origin main")], "Pushede til main"),
        # sammensat kommando og blandede runder dømmes ikke af handlingsværnet
        ("Rettede og pushede filen", [_bash("git commit -am x && git push")], "Rettede og pushede filen"),
        ("Læste historikken for main", [_bash("git log --oneline"), _bash("git push origin main")], "Læste historikken for main"),
    ],
)
def test_verbet_er_givet_af_vaerktoejet(tekst, kald, forventet):
    assert trl._doem(tekst, kald, trl.byg_prompt(kald)) == forventet
