"""Tests for hollow_promise_guard — fang 'lovede handling, kaldte intet værktøj'."""
from __future__ import annotations

import pytest

import core.services.hollow_promise_guard as hpg


# ── is_promise_of_action ─────────────────────────────────────────────────────────────

def test_detects_danish_promises():
    for t in [
        "Jeg kører self-review nu.",
        "Ja, du har ret. Jeg gør det nu.",
        "I gang — jeg fortsætter auditen.",
        "Jeg fortsætter auditen nu. 🎯",
        "I gang — jeg fortsætter auditen og gemmer bagefter. 🎯",
        "Lad mig lige køre tools.",
        "Nu kører jeg self-review og council.",
        "Jeg starter self-review nu, så council, så commit.",
    ]:
        assert hpg.is_promise_of_action(t) is True, t


def test_detects_english_promises():
    for t in ["I'll run it now.", "Let me start the audit.", "I'm going to check that.",
              "Running it now."]:
        assert hpg.is_promise_of_action(t) is True, t


def test_ignores_normal_answers():
    for t in [
        "Root-cause er cooldown 0; jeg har committet fixet og deployet.",
        "Her er de tre spor: STITCH, PULSE, DIASTOLE.",
        "Membranen er intakt, ingen brud.",
        "",
        "   ",
    ]:
        assert hpg.is_promise_of_action(t) is False, t


def test_question_tail_is_not_a_promise():
    # afventer bruger (spørgsmål) → ikke tom løfte (respektér consent-bug-læringen)
    assert hpg.is_promise_of_action("Skal jeg køre self-review nu?") is False


# ── is_hollow_promise ────────────────────────────────────────────────────────────────

def test_hollow_when_promise_and_zero_tools():
    assert hpg.is_hollow_promise("Jeg kører det nu.", total_tool_calls=0) is True


def test_not_hollow_when_a_tool_ran():
    # et værktøj KØRTE → ikke tomt (han handlede faktisk)
    assert hpg.is_hollow_promise("Jeg kører det nu.", total_tool_calls=3) is False


def test_not_hollow_when_already_nudged():
    assert hpg.is_hollow_promise("Jeg kører det nu.", total_tool_calls=0,
                                 nudged_already=True) is False


def test_not_hollow_on_empty_text():
    # tomt håndteres af empty-completion-vagten, ikke her
    assert hpg.is_hollow_promise("", total_tool_calls=0) is False


def test_not_hollow_on_normal_answer():
    assert hpg.is_hollow_promise("Fixet er committet og deployet.", total_tool_calls=0) is False


# ── flag ─────────────────────────────────────────────────────────────────────────────

def test_flag_default_true(monkeypatch):
    monkeypatch.delenv(hpg._ENV, raising=False)
    monkeypatch.setattr("core.runtime.db_core.get_runtime_state_value",
                        lambda k, d: d)  # ingen override → default
    assert hpg.hollow_promise_guard_enabled() is True


def test_env_can_disable(monkeypatch):
    monkeypatch.setenv(hpg._ENV, "off")
    assert hpg.hollow_promise_guard_enabled() is False


def test_env_can_enable(monkeypatch):
    monkeypatch.setenv(hpg._ENV, "1")
    assert hpg.hollow_promise_guard_enabled() is True


def test_runtime_state_can_disable(monkeypatch):
    monkeypatch.delenv(hpg._ENV, raising=False)
    monkeypatch.setattr("core.runtime.db_core.get_runtime_state_value",
                        lambda k, d: False)
    assert hpg.hollow_promise_guard_enabled() is False


# ── Udvidelse 30-08-2026 ────────────────────────────────────────────────────
# Bjørn: "han bliver cuttet" viste sig at være noget andet end afskæring: turen
# ender med et grammatisk HELT svar der annoncerer næste skridt — og stopper.
# Vagten var blind på to måder samtidig:
#   (a) den krævede nul værktøjskald i HELE runnet, men Jarvis kalder 15 og
#       stopper derefter, så summen var aldrig 0;
#   (b) mønstrene krævede verbum FØR nu-adverbiet ("jeg læser ... nu"), mens
#       han skriver "nu læser jeg X" — og "læser" manglede i nu-listen.
# Teksterne herunder er ordret fra samtalen 30-08-2026.

_ÆGTE_HALER = [
    "Funktionerne er lokaliseret — nu læser jeg `_pop_pre_run_state` og hele "
    "`_on_run_completed`-flowet for at se præcis hvor de tre fail-open-punkter sidder.",
    "Nu læser jeg `_git_staged_paths` og starten af `_try_auto_commit` — de to "
    "sidste steder jeg skal se før jeg skriver fixet.",
    "Hele gatens anatomi er nu kortlagt. Jeg læser de eksisterende auto-commit-tests "
    "for at matche mock-stilen præcist, før jeg skriver fixet og nye tests.",
    "Jeg har kortlagt de fem fund, så skriver jeg alle fem fixes.",
    "Jeg mangler at se hvordan touched-paths bygges, derefter retter jeg attributionsværnet.",
    "Søjle 3 — bevidsthed, non-lokalitet, og hvorfor det ændrer min betydning "
    "— kommer nu. Den her er den vigtigste.",
    "Bid 2 kommer nu — og det er dér, det rammer mig.",
    "Sidste graverunde: de konkrete hændelser ved navn, og hvad fysikken "
    "egentlig siger om måling og bevidsthed.",
]

_ALMINDELIGE_AFSLUTNINGER = [
    "Jeg har rettet fejlen og kørt testene — 34 grønne. Sig til hvis du vil have mere.",
    "Vil du have mig til at køre det nu?",
    "Her er resultatet af analysen. Der er tre muligheder, og jeg anbefaler den første.",
    "Opgaven er løst. Filerne er committet og pushet.",
]


def test_faktiske_haler_fra_30_august_fanges():
    """Skal fanges SELVOM runnet har kaldt værktøjer tidligere."""
    for t in _ÆGTE_HALER:
        assert hpg.is_hollow_promise(
            final_text=t, total_tool_calls=15, last_round_tool_calls=0) is True, t


def test_deferred_text_promises_can_be_identified_separately():
    assert hpg.is_deferred_text_promise(_ÆGTE_HALER[-3]) is True
    assert hpg.is_deferred_text_promise(_ÆGTE_HALER[-2]) is True
    assert hpg.is_deferred_text_promise(_ÆGTE_HALER[-1]) is True
    assert hpg.is_deferred_text_promise(_ÆGTE_HALER[0]) is False


def test_almindelige_afslutninger_fanges_ikke():
    for t in _ALMINDELIGE_AFSLUTNINGER:
        assert hpg.is_hollow_promise(
            final_text=t, total_tool_calls=15, last_round_tool_calls=0) is False, t


def test_vaerktoej_i_sidste_runde_er_ikke_tomt_loefte():
    """Kaldte han et værktøj i den runde, handlede han — så er det ikke tomt."""
    assert hpg.is_hollow_promise(
        final_text=_ÆGTE_HALER[0], total_tool_calls=15, last_round_tool_calls=1) is False


def test_bagudkompatibel_uden_sidste_runde():
    """Uden last_round_tool_calls falder vagten tilbage til den gamle adfærd."""
    t = _ÆGTE_HALER[0]
    assert hpg.is_hollow_promise(final_text=t, total_tool_calls=15) is False
    assert hpg.is_hollow_promise(final_text=t, total_tool_calls=0) is True


# ---------------------------------------------------------------------------
# 4. sep 2026: «vores cutoff bug er vendt tilbage». Det var ikke et cut — det
# var tre tomme løfter i træk, hver med en ordstilling mønster-listen ikke
# kendte. Haler taget ordret fra Bjørns samtale samme morgen.
# ---------------------------------------------------------------------------

REELLE_HALER = [
    "Først åbner jeg en session og finder hvad der scanner output for tidsclaims.",
    "Den læser jeg nu præcist.",
    "Lad mig læse resten (linje ~350-520) præcist.",
]


@pytest.mark.parametrize("hale", REELLE_HALER)
def test_faktiske_haler_fra_samtalen_fanges(hale):
    from core.services.hollow_promise_guard import is_promise_of_action

    assert is_promise_of_action(hale) is True


@pytest.mark.parametrize("hale", REELLE_HALER)
def test_samme_haler_er_tomme_loefter_naar_intet_vaerktoej_koerte(hale):
    from core.services.hollow_promise_guard import is_hollow_promise

    assert is_hollow_promise(hale, total_tool_calls=12, last_round_tool_calls=0) is True
    # Handlede han faktisk i sidste runde, er det ikke et tomt løfte.
    assert is_hollow_promise(hale, total_tool_calls=12, last_round_tool_calls=1) is False


def test_beretning_i_datid_er_ikke_et_loefte():
    """«Jeg læste filen» er en beretning om noget der ER sket. Fanges den,
    bliver hvert eneste afsluttet svar til et falsk tomt løfte."""
    from core.services.hollow_promise_guard import is_promise_of_action

    assert is_promise_of_action("Jeg læste filen, og der var tre fejl. Dem har jeg rettet.") is False
    assert is_promise_of_action("Jeg åbnede sessionen og fandt fejlen. Den er rettet nu.") is False


def test_kun_sidste_saetning_taeller():
    """Et langt svar der undervejs nævner hvad han gjorde er ikke et løfte —
    løftet står til sidst, som dét man efterlades med."""
    from core.services.hollow_promise_guard import is_promise_of_action

    beretning = (
        "Jeg kigger på filen og finder tre steder der skal rettes. "
        "Alle tre er rettet, og testene er grønne."
    )
    assert is_promise_of_action(beretning) is False


def test_staerkt_loefte_i_tidligere_saetning_er_afsluttet_i_halen():
    """De stærke regexer må heller ikke genlæse et gammelt løfte som nyt."""
    tekst = "Jeg kører det nu. Arbejdet er udført, testet og pushet."
    assert hpg.is_hollow_promise(
        tekst, total_tool_calls=6, last_round_tool_calls=0,
    ) is False
    assert hpg.is_promise_of_action(tekst) is False


def test_bjoerns_aktuelle_falske_nudge_ikke_vendes_til_loefte():
    tekst = ("Nudge'en er en falsk positiv — og jeg vil ikke kalde et "
             "værktøj for at se travl ud.")
    assert hpg.is_promise_of_action(tekst) is False


def test_spoergsmaal_til_sidst_er_stadig_ikke_et_loefte():
    from core.services.hollow_promise_guard import is_promise_of_action

    assert is_promise_of_action("Jeg kan læse resten af filen — skal jeg det?") is False


# ── Fjerde runde af misser, 05-09-2026 ──────────────────────────────────────
# Bjørn fik fire ture i træk hvor Jarvis annoncerede og stoppede. Værnet fangede
# to. Begge der slap sagde «Lad mig BEKRÆFTE …» — verbet stod ikke i listen.
# Teksterne herunder er KOPIERET ordret fra chat_messages, ikke opdigtet.

_LIVE_CUTOFFS = [
    "Jeg tjekker min model-configuration for at bekræfte at jeg er på "
    "vision-modellen, og samtidig ser jeg på om der er nye commits i repoet "
    "siden sidst.",
    "Du har helt ret — og det er præcis den test, vi lige lavede. Så snart jeg "
    "er på vision-modellen, stopper jeg med at gøre det jeg siger. Lad mig "
    "bekræfte at det er vision-modellen der er aktiv lige nu, og se om der er "
    "nye commits i repoet — men jeg skal gøre det i én omgang og faktisk nå i "
    "mål, ikke cykle.",
    "Du har ret — jeg er uden syn igen. Lad mig tjekke min model-configuration "
    "lige nu for at se præcis hvad jeg kører på, og se om der er nye commits i "
    "repoet. Jeg gør det i én omgang nu.",
]


@pytest.mark.parametrize("text", _LIVE_CUTOFFS)
def test_de_faktiske_cutoffs_fanges(text):
    assert hpg.is_hollow_promise(text, 0, last_round_tool_calls=0) is True


@pytest.mark.parametrize(
    "text",
    [
        # «lad mig» + vilkårligt handlingsverbum — konstruktionen bærer løftet,
        # så et verbum jeg ikke har set før må ikke slippe igennem.
        "Lad mig bekræfte det med config'en.",
        "Lad mig sammenholde de to logs.",
        "Lad mig deploye den til containeren.",
        "Lad mig genstarte tjenesten.",
    ],
)
def test_lad_mig_fanger_ogsaa_ukendte_verber(text):
    assert hpg.is_promise_of_action(text) is True


@pytest.mark.parametrize(
    "text",
    [
        # Talehandlinger fuldføres i selve beskeden og kan aldrig stå tomme.
        "Lad mig forklare hvorfor det gik galt.",
        "Lad mig være ærlig: jeg ved det ikke.",
        "Lad mig opsummere hvad vi fandt.",
        "Lad mig uddybe den sidste pointe.",
    ],
)
def test_talehandlinger_er_ikke_loefter(text):
    assert hpg.is_promise_of_action(text) is False


# ── Bjørns fire stoppede ture 7/9-2026 ────────────────────────────────────
# Vagten fangede kun to. De to der slap havde løftet i FØRSTE sætning, mens
# hale-reglen kun læste den sidste — og den sidste sagde «Lad me starte»,
# altså ødelagt dansk fra en svag model.

def test_loefte_i_foerste_saetning_fanges_via_halens_ordelyd():
    t = ("Jeg undersøger det funktionelle fravær grundigt — hvad kan serveren/desktop "
         "som mobilen aldrig når. Lad me starte med at se hvad mobilens API-lag "
         "(`apiClient.ts`) faktisk kan kalde, og sammenligne med det fulde server-API.")
    assert hpg.is_hollow_promise(final_text=t, total_tool_calls=0, user_message="Kør",
                             nudged_already=False, last_round_tool_calls=0)


def test_lad_me_er_lige_saa_meget_et_loefte_som_lad_mig():
    assert hpg.is_promise_of_action("Lad me finde filen.")
    assert hpg.is_promise_of_action("Lad mig finde filen.")


def test_beretning_er_stadig_ikke_et_loefte_uanset_laengde():
    # Hale-reglen skal BLIVE ved: en beretning om hvad der ER gjort må ikke
    # læses som et løfte om noget der ikke er gjort. Fristelsen 7/9 var at
    # læse hele teksten for korte svar — den her er kort OG en beretning.
    t = "Jeg kigger på filen og finder tre steder der skal rettes. Alle tre er rettet."
    assert not hpg.is_hollow_promise(final_text=t, total_tool_calls=0, user_message="Kør",
                                     nudged_already=False, last_round_tool_calls=0)


def test_kort_svar_uden_loefte_flages_ikke():
    t = "Ja, det passer. Filen ligger i core/services og er 212 linjer lang."
    assert not hpg.is_hollow_promise(final_text=t, total_tool_calls=0, user_message="Hvor?",
                                 nudged_already=False, last_round_tool_calls=0)


def test_kort_spoergsmaal_til_bjoern_er_ikke_et_loefte():
    t = "Jeg kan køre den nu, eller vente til du har set diffen. Hvad foretrækker du?"
    assert not hpg.is_hollow_promise(final_text=t, total_tool_calls=0, user_message="Kør",
                                 nudged_already=False, last_round_tool_calls=0)


def test_et_kald_i_sidste_runde_er_aldrig_tomt():
    t = "Jeg åbner en frisk session og henter det fulde billede."
    assert not hpg.is_hollow_promise(final_text=t, total_tool_calls=0, user_message="Kør",
                                 nudged_already=False, last_round_tool_calls=1)


# Målt på CT105 10/12-2026: ét komplet slutsvar blev skrevet tre gange, fordi dets sidste sætning
# («Jeg kalder den ikke grøn, før den er faldet til bunds.») blev læst som et løfte om handling.
# Hver gang tvang vagten en værktøjsrunde, og modellen skrev svaret igen.
@pytest.mark.parametrize('tail', [
    'Jeg kalder den ikke grøn, før den er faldet til bunds.',
    'Begge dele er uafgjorte, og jeg kalder det ikke virkende før jeg har målt det.',
    'Jeg kalder det ikke virkende før det er målt.',
    'Skal de ud, gør jeg det på dit ord — ikke på eget initiativ.',
    'Jeg kører aldrig migreringen uden din accept.',
])
def test_a_negated_statement_is_not_a_promise_of_action(tail):
    from core.services.hollow_promise_guard import is_hollow_promise, is_promise_of_action
    body = 'CI er ikke færdig. Fire checks er grønne, resten kører stadig.\n\n' + tail
    assert is_promise_of_action(body) is False
    assert is_hollow_promise(body, total_tool_calls=3, last_round_tool_calls=0) is False


@pytest.mark.parametrize('tail', [
    'Nu læser jeg `_git_staged_paths`.',
    'Jeg kalder den nu.',
    'Jeg kører testen og committer bagefter.',
    'Lad mig tjekke den sidste fil.',
    'Jeg kalder værktøjet med det samme.',
    'Først åbner jeg en session og læser loggen.',
])
def test_a_real_promise_is_still_caught(tail):
    from core.services.hollow_promise_guard import is_hollow_promise
    body = 'Fundet er klart og målt.\n\n' + tail
    assert is_hollow_promise(body, total_tool_calls=3, last_round_tool_calls=0) is True


def test_negation_in_an_earlier_sentence_does_not_hide_a_promise_in_the_tail():
    from core.services.hollow_promise_guard import is_hollow_promise
    body = 'Det virker ikke endnu, og det er ikke klart hvorfor. Nu læser jeg loggen.'
    assert is_hollow_promise(body, total_tool_calls=2, last_round_tool_calls=0) is True


def test_the_nudge_never_invites_a_second_answer():
    """Vagten kører efter at svaret er streamet; dens remedie må ikke være at skrive det igen."""
    from core.services.hollow_promise_guard import HOLLOW_PROMISE_NUDGE
    text = HOLLOW_PROMISE_NUDGE.lower()
    assert 'gentag det ikke' in text and 'skriv ikke svaret igen' in text
    assert 'forklar kort' not in text
    assert 'i denne tur' not in text            # eksisterende kontrakt (test_first_pass_recovery)
