"""En delvis leverance er ikke en model-fejl (26/10-2026).

Maalt paa `asg-4a79ab1ca3094db2`: agenten laeste 6 vaerktoejskald og svarede
KORREKT paa 1 af 3 spoergsmaal. Udfaldet blev alligevel stemplet `AGENT_FAILED`
med `error_phase: "model"` — hvilket paastaar at MODELLEN fejlede, naar den
faktisk arbejdede og leverede.

Fasen er ikke kosmetik: den er det spor den naeste mig soeger i. "model" peger
paa udbyderen, "delivery" peger paa leverancen. Forkert fase = forkert jagt.

Vagten er et PAR: en delvis leverance skal markeres, og en aegte fejl maa ikke
blive sluppet igennem som "delivery" — ellers gør vagten systemet blindt.
"""
from __future__ import annotations

from core.runtime.db_agent_contract import partial_delivery_error

DELVIS = (
    "UFULDSTÆNDIG (3 ubesvarede spørgsmål) — agentens tekst:\n"
    "Confirmed: Task schema has exactly 5 fields: description, prompt, "
    "subagent_type, model, run_in_background."
)


# ── Acceptkriterium 1: delvis leverance markeres som delivery ────────────────
def test_delvis_leverance_faar_delivery_og_incomplete():
    kode, fase = partial_delivery_error(full=DELVIS, registry_status="failed")
    assert kode == "AGENT_INCOMPLETE", f"fik {kode!r}"
    assert fase == "delivery", f"fik {fase!r}"


# ── Acceptkriterium 2: tabellen er SIDSTE udvej, ikke foerste ───────────────
def test_uden_observeret_aarsag_er_tabellen_det_bedste_gaet():
    """Uden tekst, uden run-kode og uden last_error findes intet bevis.

    Tabellen er saa det bedste gaet der findes — men den er nu SIDSTE udvej.
    Indtil 17/11-2026 var den foerste, og den paastod "model" om infrastruktur.
    """
    kode, fase = partial_delivery_error(full="", registry_status="failed")
    assert (kode, fase) == ("AGENT_FAILED", "model")


def test_arvet_run_kode_slaar_tabellen():
    """17/11-2026: runnet ved HVAD der skete — tabellen gaetter.

    Maalt paa de 65 fejlede assignments: 26 blev stemplet `AGENT_FAILED`/`model`,
    mens runnet under dem bar `LEASE_EXPIRED` eller `CLI_QUOTA_EXHAUSTED`.
    Kun 2 af de 26 var aegte model-fejl.
    """
    kode, fase = partial_delivery_error(
        full="", registry_status="failed",
        run_error_code="LEASE_EXPIRED", run_error_phase="recovery")
    assert (kode, fase) == ("LEASE_EXPIRED", "recovery"), f"fik {(kode, fase)!r}"

    kode, fase = partial_delivery_error(
        full="", registry_status="failed",
        run_error_code="CLI_QUOTA_EXHAUSTED", run_error_phase="provider")
    assert (kode, fase) == ("CLI_QUOTA_EXHAUSTED", "provider")


def test_run_kode_uden_fase_faar_status_fasen():
    """En kode uden fase maa ikke give en tom fase — saa forsvinder sporet.

    22/11-2026: forventningen var `model`, altsaa status-tabellens gaet for
    `failed`. Den blev forældet 17/11, da `_META_KODER` (`RUN_STALE`,
    `RUN_ORPHANED`) fik deres egen gren i `partial_delivery_error`: begge
    beskriver at RUNNET blev forladt eller stod stille — ikke at modellen
    fejlede. `recovery` ville paastaa at vi genoprettede noget, og det er en
    anden historie end "vi ved ikke hvorfor". `unknown` er den aerlige etiket.

    Maalt 22/11 i `agent_runs`: alle 21 raekker med en meta-kode staar selv
    `recovery` — de skrives af runnets egen lease-vej (`db_agent_lease`), ikke
    af denne funktion. Det her er altsaa assignmentets etiket oven paa en fase
    runnet ikke selv kendte, og den maa hverken gaette (`model`) eller lyve
    (`recovery`).
    """
    kode, fase = partial_delivery_error(
        full="", registry_status="failed", run_error_code="RUN_STALE")
    assert kode == "RUN_STALE", "koden er observeret — den skal bevares"
    assert fase == "unknown", f"en meta-kode maa ikke paastaa en aarsag, fik {fase!r}"
    assert fase != "", "fasen maa ikke vaere tom — saa forsvinder sporet"


def test_kendt_infrastruktur_tekst_i_last_error_slaar_tabellen():
    """De to tekster `agent_runtime_spawn` selv skriver — et lukket, kendt saet.

    Maalt i den levende DB: alle 26 bar en af dem, mens assignmentet sagde "model".
    """
    kode, fase = partial_delivery_error(
        full="", registry_status="cancelled",
        last_error="auto_cleanup_stale_failed_after_363min")
    assert (kode, fase) == ("AGENT_RECLAIMED", "recovery")

    kode, fase = partial_delivery_error(
        full="", registry_status="failed",
        last_error="process restarted while agent was active")
    assert (kode, fase) == ("AGENT_RESTARTED", "recovery")


def test_ukendt_last_error_aendrer_ikke_fallback():
    """Fri tekst maa ikke tolkes — kun de kendte praefikser."""
    kode, fase = partial_delivery_error(
        full="", registry_status="failed", last_error="noget vi aldrig har set")
    assert (kode, fase) == ("AGENT_FAILED", "model")


def test_markeringen_slaar_begge_de_andre_kilder():
    """Markeringen er den mest specifikke: den beskriver LEVERANCEN.

    Selv om runnet baerer en infrastruktur-kode, skal en eksplicit
    UFULDSTÆNDIG-markering vinde — ellers mister vi den eneste kilde der
    siger HVORFOR leverancen var mangelfuld.
    """
    kode, fase = partial_delivery_error(
        full=DELVIS, registry_status="failed",
        run_error_code="LEASE_EXPIRED", run_error_phase="recovery",
        last_error="process restarted while agent was active")
    assert (kode, fase) == ("AGENT_INCOMPLETE", "delivery")


def test_fejl_med_tekst_uden_markering_er_stadig_model():
    """Tekst alene er ikke nok: markeringen skal vaere der, ellers er det en
    almindelig fejl der tilfaeldigt skrev noget."""
    kode, fase = partial_delivery_error(
        full="RuntimeError: udbyderen svarede 500", registry_status="failed")
    assert (kode, fase) == ("AGENT_FAILED", "model")


# ── Acceptkriterium 3: de andre terminale statusser er uberoerte ────────────
def test_cancelled_og_expired_beholder_sine_faser():
    assert partial_delivery_error(full="", registry_status="cancelled") == (
        "CANCELLED", "recovery")
    assert partial_delivery_error(full="", registry_status="expired") == (
        "TIMED_OUT", "budget")


def test_ukendt_status_giver_tomme_felter():
    assert partial_delivery_error(full="", registry_status="weird") == ("", "")


# ── Acceptkriterium 4: hvid rum er ikke en leverance ───────────────────────
def test_kun_hvidrum_taeller_ikke_som_leverance():
    kode, fase = partial_delivery_error(full="   \n\t ", registry_status="failed")
    assert (kode, fase) == ("AGENT_FAILED", "model")

def test_lykkedes_forsoeg_arver_ikke_doedt_forsoegs_kode(monkeypatch):
    """7/12-2026: et LYNKEDE forsøg må ikke bære det døde forsøgs fejlkode.

    Målt over 821 result.json: 20 `completed` bar `LEASE_EXPIRED` og 12 bar
    `MODEL_FAILOVER` — alle med et sidste forsøg der gik igennem. Koden er ægte
    historik, men den er ikke udfaldet, og næste læser (mig) troede leverancen
    manglede. Arven bevares for FEJLEDE assignments, hvor koden ER årsagen.
    """
    from core.runtime import db_agent_contract as dac

    # Fejlet assignment: arven består (testen i test_db_agent_lease.py vogter den).
    kode, fase = dac.partial_delivery_error(
        full="", registry_status="failed",
        run_error_code="LEASE_EXPIRED", run_error_phase="recovery")
    assert (kode, fase) == ("LEASE_EXPIRED", "recovery")

    # Lykkedes: koden må ikke overleve ind i udfaldet. Målt på ADFÆRD, ikke på
    # en streng i kilden — kilde-vagten her grep'ede efter den inline-betingelse
    # der nu er udtrukket til `_arvet_kode_skal_ryddes`, og en grøn grep-test
    # kunne i øvrigt ikke se om betingelsen blev BRUGT.
    assert dac._arvet_kode_skal_ryddes(
        target="completed", error_code="LEASE_EXPIRED", full="her er rapporten"), (
        "settle-stien skal rydde en arvet kode når assignmentet lykkedes")
    # ... og en reel fejl i sidste forsøg må ikke skjules af sluttekst.
    assert not dac._arvet_kode_skal_ryddes(
        target="failed", error_code="LEASE_EXPIRED", full="her er rapporten")
