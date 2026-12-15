"""Agentens model-/vaerktoejsloekke som ren logik (agent-contract-v1 C6, spec 12.1).

Loekken ved INGENTING om DB, eventbus, udbydere eller filsystem: al I/O gaar gennem et
``LoopIO``-objekt. I serveren er det en in-process-implementation (``agent_runtime_base``);
i den sandboxede workerproces er det RPC-stubs til serverens broker. Samme funktion begge
steder = samme adfaerd, og workeren behoever hverken credentials eller adgang til runtime-filer.

Modulet maa kun importere standardbiblioteket (en test vogter det), fordi det indlaeses i
en sandbox hvor intet andet er monteret.
"""
from __future__ import annotations

import ipaddress
import json
import logging
import os
import re
import time
from datetime import datetime
from typing import Any, Callable, Protocol

logger = logging.getLogger(__name__)

#: Et scouts aabningssaetning er ikke et researchresultat; den faar ét afgraenset forsoeg til.
_PROGRESS_PREFIXES = ("jeg starter", "jeg vil", "prøver ", "proever ",
                      "i will", "i'll ", "starting ", "let me ")
_SCOUT_NUDGE = (
    "Du har endnu ikke leveret et research-resultat. Brug et af "
    "dine tilgængelige læseværktøjer nu. Afslut først med "
    "konkrete fund, kilde og hvad du ikke kunne verificere.")

#: Et loefte i tekst er ikke et resultat. Maalt 8/10-2026 paa en rigtig agent: den laeste
#: filen (ét wt_bash-kald), svarede "Filen har 161 linjer. Nu tilfoejer jeg kommentarlinjen"
#: og kaldte ALDRIG skrivevaerktoejet. Loekken laeste den stille runde som et faerdigt svar
#: og meldte ``completed`` med files=[] og diff_bytes=0. Vagten fandtes kun for scouts, og
#: kun naar teksten STARTEDE med et loefte - her stod det i anden saetning.
#:
#: Dansk vender ordstillingen om: "nu tilfoejer JEG" — den maalte saetning havde netop den
#: omvendte form. Baade "jeg <verb>" og "<verb> jeg" taeller derfor.
#:
#: To signaler i stedet for ét: et loefte HVOR som helst i teksten, og - staerkere - at en
#: agent der HAR skrivevaerktoejer slutter uden at have skrevet noget.
_PROMISE_VERBS = ("tilføjer", "tilføje", "retter", "opdaterer", "skriver", "ændrer",
                  "fjerner", "implementerer", "indsætter", "bygger", "laver",
                  # 26/10-2026: LÆSE-løfter. En read-only agent lover at UNDERSØGE, ikke at
                  # skrive — og gik hjem uden at gøre det. Målt på en rigtig researcher:
                  # "Task schema har kun 5 felter … Lad mig verificere required-listen."
                  # Den svarede på 1 af 3 spørgsmål og kaldte intet værktøj bagefter.
                  "verificerer", "verificere", "tjekker", "tjekke",
                  # 18/11-2026: LÆSE-verber der manglede. Målt på 455 gemte
                  # agent-sluttekster (kind='result'): 14 skiftede til promised=True med
                  # disse tilføjet, og ALLE 14 var ægte cliffhangere — «Nu læser jeg
                  # backend-bygningen», «Jeg ser på de øverste docs», «Jeg læser de
                  # relevante blokke». Nul falske positiver i håndmærkningen. For en
                  # LÆSENDE agent er `promised` det eneste signal, så et ufanget løfte
                  # blev meldt `completed`.
                  "finder", "ser på", "leder efter", "læser")
_PROMISE_EN = ("i'll ", "i will ", "let me ", "now i'll", "now i will",
               # 18/11-2026: «let's » manglede mens «let me » var dækket — samme
               # enkeltsprogs-hul som `lad mig` havde 26/10. Målt: «Now let's look at
               # db_inbox.py» slap gennem som færdig.
               "let's ")
#: 26/10-2026: `let me ` stod i listen — `lad mig ` gjorde ikke. Præcis den engelske form
#: var dækket og den danske manglede, så en dansk cliffhanger slap gennem vagten og
#: agenten blev meldt ``completed`` midt i en sætning. Samme fejlklasse som MEMORY-
#: påstanden tidligere samme dag: jeg greppede på ét sprog og konkluderede om begge.
#: Fraserne er signalet — ikke verbet der følger, for det skifter med opgaven.
_PROMISE_DA = ("lad mig ", "lad os ")
_ACTION_NUDGE = (
    "Du har ikke kaldt et værktøj i denne runde, og du har ikke udført nogen ændring. "
    "Skal opgaven løses, så udfør den nu med et skriveværktøj. Kan du ikke, så sig det "
    "eksplicit med grunden — afslut ikke med et løfte om noget du ikke gjorde.")

#: Rundebudget-signal (5/11-2026). Maalt i `cache_telemetry.jsonl` over 1.646
#: runde-overgange: 67,3 % af alle runder baerer PRAECIS ét vaerktoejskald, og i de 21
#: koersler der kom over 40 runder FALDER kald/runde fra 1,62 i runde 0-4 til 1,07 i
#: runde 25-29. Altsaa: jeg batcher mindst praecis naar der er mindst tilbage.
#:
#: Aarsagen er ikke manglende instruks — prompten har tre batch-linjer
#: (`visible_capability_truth.py:37`, `:56`, `prompt_contract.py:3055`) og de virker
#: ikke. Aarsagen er at `while rounds < max_rounds` giver modellen NUL signal om hvor
#: mange runder der er tilbage: knapheden findes kun i koden, aldrig i konteksten.
#: Uden den kan modellen ikke prioritere, og en sekventiel vane koster en hel runde
#: pr. kald — praecis den runde der mangler til sidst.
#:
#: Noten injiceres derfor som en USER-besked midt i loopet, samme kanal som
#: `_ACTION_NUDGE` og `_SCOUT_NUDGE`, naar der er 10, 5 og 2 runder tilbage. Tre
#: punkter, ikke hver runde: hver injektion skifter praefikset og koster et
#: cache-miss, og tre gange er prisen vi allerede betaler for de andre nudges.
#:
#: Absolutte tal frem for fraktioner: budgettet skrues ned til 20 eller 12 runder af
#: `affect_modulation` naar kropspres/fatigue er hoej, saa et fraktions-baseret signal
#: ville fyre paa naseten hver runde i netop de koersler hvor det er dyrest.
_BUDGET_NOTE_AT_REMAINING = (10, 5, 2)


def _budget_note(rounds: int, max_rounds: int, messages: list[dict]) -> str:
    """Rundebudget-noten, eller ``""`` naar den ikke skal injiceres.

    Tre betingelser, alle noedvendige:

    1. ``remaining`` er et af de tre punkter. Ellers ville hver runde baere en ny
       besked og praefikset ville skifte hver gang.
    2. Sidste besked er et ``tool``-resultat. En note foer noget arbejde er gjort er
       stoj — der er intet at batche endnu — og den ville ligge som to brugerbeskeder
       i traek i runde 1. (En dublet ved genoptagelse kan ikke opstaa: baade
       ``rounds`` og beskedlisten ligger i checkpointen, saa en genoptaget runde
       fortsaetter paa det naeste rundetal, ikke det samme.)
    """
    remaining = max_rounds - rounds
    if remaining not in _BUDGET_NOTE_AT_REMAINING:
        return ""
    if not messages or str(messages[-1].get("role") or "") != "tool":
        return ""
    return (
        f"Rundebudget: runde {rounds} af {max_rounds} — {remaining} runder tilbage. "
        "Kald ALLE uafhængige værktøjer i SAMME runde fra nu af: læs flere filer på én "
        "gang, læg flere kommandoer i samme bash-kald, søg og læs side om side. "
        "Et kald pr. runde koster en hel runde du ikke har tilbage. "
        "Del dem kun op naar det næste kald har brug for det forriges resultat.")


#: Tærskler for tidsnoten, i minutter tilbage. Samme begrundelse som
#: ``_BUDGET_NOTE_AT_REMAINING``: knapheden skal staa i KONTEKSTEN, ikke kun i
#: koden. ``while``-betingelsen gav modellen nul signal, og en agent der ikke ved
#: at tiden loeber prioriterer ikke sin leverance.
_DEADLINE_NOTE_MIN = (10, 3)

#: Rundeloftet naar der findes en deadline: ikke et tal men fravaeret af et tal.
#: MAALT 11/11-2026 paa 133 completed-koersler: median 3,5 s pr. runde (p90 10,5 s),
#: og det stoerste antal runder nogen faktisk brugte var 14. Et loft paa 60 runder
#: svarer altsaa til ~3,5 minut — mens kontraktens deadline er 45 minutter for en
#: skrivende agent. Rundetallet rammer derfor FOERST og klipper et arbejde der
#: stadig havde tid, mens det tal der beskriver den ressource der faktisk loeber
#: op (tiden) var dekoration. Naar tiden er gjort levende, er den grænsen.
_UDEN_RUNDELOFT = 10 ** 6


def _deadline_epoch(deadline_at: str) -> float:
    """Deadline som epoch-sekunder, eller ``0.0`` naar der ingen gyldig er.

    MAALT 11/11-2026: ``deadline_at`` blev skrevet ind i kontrakten af
    ``agent_task_facade`` (nu + 45 min for skrivende, + 30 for laesende), gemt i
    ``agent_assignments``, projiceret til Desk — og **aldrig laest i loopet**.
    Den var dekoration: det eneste loft der faktisk stoppede en agent var et
    rundetal, som intet har med den ressource at goere der bliver brugt op.
    """
    if not str(deadline_at or "").strip():
        return 0.0
    try:
        return datetime.fromisoformat(str(deadline_at).replace("Z", "+00:00")).timestamp()
    except ValueError:
        logger.warning("ugyldig deadline_at %r — tidsgraensen handhaeves ikke", deadline_at)
        return 0.0


def _deadline_note(minutter: int) -> str:
    return (
        f"Tidsgrænse: {minutter} minutter tilbage af opgavens deadline. "
        "Prioritér LEVERANCEN nu: skriv det du har fundet, og brug de sidste kald på "
        "at verificere det du har lavet — ikke på nye læsninger.")


def _answers_directive(unanswered: int) -> str:
    """Ordre om at svare NU ud fra det agenten allerede har fundet (26/10-2026).

    MAALT 26/10-2026 paa `asg-b0e20bf925564962` (researcher, run-2d564e05a1f14ef5):
    agenten kaldte tre laesvaerktoejer, svarede korrekt paa spoergsmaal 1 og stoppede
    med "Nu har jeg bekræftet 5 felter. Lad mig se de resterende properties ...".
    Stoffet var der — den fik aldrig ordre til at svare. Scout-nudgen var brugt
    (``scout_retries < 1``), loekken faldt til ``break``, og leverancen blev afvist
    som UFULDSTÆNDIG med tre ubesvarede spoergsmaal. En agent der HAR svaret skal
    ikke doemmes for et spoergsmaal den aldrig fik lov at besvare.
    """
    return (
        f"Du har stadig {unanswered} ubesvarede spørgsmål. Svar på ALLE spørgsmålene NU, "
        "nummereret præcis som de står i opgaven (1), 2), 3) …), ud fra det du allerede "
        "har fundet. Kald INGEN værktøjer — opgaven er at SVARE, ikke at undersøge videre. "
        "Kan du ikke "
        "svare på et spørgsmål, så skriv det eksplicit med grunden; afslut ikke med et "
        "løfte om at undersøge det senere. Et spørgsmål du ikke kunne verificere er IKKE "
        "besvaret — tæl det ikke med. Slut af med én linje, "
        "'DÆKNING: <de numre du faktisk besvarede>'.")

#: Skrivevaerktoejerne i kataloget. Bruges til at afgoere om agenten overhovedet KAN udfoere
#: en handling: en agent der ikke kan skrive skal ikke nudges for ikke at have skrevet.
_WRITE_TOOL_NAMES = frozenset({
    "write_file", "edit_file", "wt_write_file", "operator_write_file",
    "multi_edit", "apply_patch", "operator_edit_file", "operator_multi_edit",
})


def _promises_action(text: str) -> bool:
    """True naar teksten lover en handling i stedet for at udfoere den.

    Baade aabningssaetningen (``_PROGRESS_PREFIXES``) og et loefte laengere inde i teksten
    taeller: den maalte agent skrev resultatet foerst og loeftet bagefter."""
    low = (text or "").strip().lower()
    if not low:
        return False
    if low.startswith(_PROGRESS_PREFIXES):
        return True
    if any(f"jeg {v}" in low or f"{v} jeg" in low for v in _PROMISE_VERBS):
        return True
    # 18/11-2026: dansk cliffhanger stiller gerne verbet UDEN «jeg»: «Nu finder den
    # anden starter i visible_runs_memory.py:». Formen «jeg <verb>» dækkede den ikke.
    if any(f"nu {v}" in low for v in _PROMISE_VERBS):
        return True
    return any(m in low for m in _PROMISE_EN) or any(m in low for m in _PROMISE_DA)


#: 26/10-2026: en tekstheuristik kan ikke afgoere om et svar er FULDSTAENDIGT — den kan
#: kun se om det LYDER som et loefte. Maalt samme dag paa en rigtig Task-agent: den svarede
#: paa 1 af 3 nummererede spoergsmaal og sluttede med "Nu spoergsmaal 2 og 3." Hverken
#: `_PROGRESS_PREFIXES` eller `_PROMISE_DA` fangede den form, saa agenten blev meldt
#: `completed` med `partial: false` — og Jarvis fik intet signal om at halvdelen manglede.
#:
#: Denne vagt gaar den anden vej: den TAELLER i stedet for at gaette. Antallet af
#: nummererede spoergsmaal i opgaven holdes op mod antallet af nummererede svar i
#: resultatet. Er der faerre svar end spoergsmaal, er leverancen ufuldstaendig — uanset
#: hvordan den afsluttende saetning lyder. Den fyrer kun naar opgaven FAKTISK stiller
#: flere spoergsmaal (maalt: 1 af 60 historiske agent-opgaver), saa den er tavs for
#: enkeltspoergsmaal-opgaver og koster intet der.
#: 26/10-2026 (aften): den foerste form var blind for almindelig nummerering. Maalt paa en
#: rigtig Task-agent: opgaven skrev spoergsmaalene som "1)" "2)" "3)", regex'en kraevede
#: ordet "spoergsmaal" foran tallet, fandt NUL spoergsmaal og returnerede 0 — hvorefter
#: agenten blev meldt `completed` efter at have svaret paa 1 af 3. Vagtens tavshed var
#: ikke "alt besvaret", den var "jeg kunne ikke se opgaven". Formerne daekkes nu begge
#: veje: med ordet foran ("SPØRGSMÅL 2", "Spørgsmål 2:") OG som ren nummerering
#: ("1)", "2.", "- 3)"). Kravet om mindst to fundne spoergsmaal staar uaendret, saa en
#: enkeltspoergsmaal-opgave stadig er tavs.
_QUESTION_RE = re.compile(
    r"(?mi)^\s*(?:[-*]\s*)?(?:"
    r"(?:spørgsmål|spoergsmaal|question)\s*(\d+)\b"   # SPØRGSMÅL 2 / Spørgsmål 2:
    r"|(\d+)\s*[.):]"                                  # 1) / 2. / 3:
    r")"
)
_ANSWER_RE = re.compile(r"(?m)^\s*(\d+)\s*[.):]")
#: 27/10-2026: en feltdeklaration ("goal: str", "`scope_files: tuple[str, ...]`") er
#: INDHOLDET af et svar, ikke et svar paa et nummereret spoergsmaal. Maalt paa
#: `asg-cb17dfab58834177`: agenten svarede kun paa spoergsmaal 1 med en nummereret
#: liste over otte felter, og tallene 1-3 blev laest som svar paa spoergsmaal 1-3.
#: Moensteret er snaevert: et bart navn efterfulgt af en PYTHON-TYPE. Prosa som
#: "Fil: agent_loop_core.py:139" skal stadig taelle som et svar.
_DECLARATION_RE = re.compile(
    r"^[A-Za-z_][A-Za-z0-9_]*\s*:\s*"
    r"(?:str|int|float|bool|bytes|dict|list|tuple|set|Any|None|Optional|Sequence|Mapping)\b"
)

#: 27/10-2026: agentens EGEN daeknings-erklæring. Kontrakten findes fordi en teksttaelling
#: kun kan se FORM, ikke BETYDNING — og det blev maalt tre gange i traek samme doegn:
#:   1) en feltliste ("1. goal: str") blev laest som svar paa spoergsmaal 1-3,
#:   2) "1) 2) 3)"-formen blev slet ikke fundet (regex'en kraevede ordet "spoergsmaal"),
#:   3) en AFVISNING ("3) Jeg kunne ikke verificere ...") blev laest som et svar.
#: Hver lap paa regex'en saa rigtig ud og fejlede paa den naeste formulering. Den eneste
#: kilde der ikke kan narres af formatering er agenten selv: den ved hvad den naaede.
#:
#: Formatet er en linje, ikke prosa: "DAEKNING: 1,2". Kun de numre agenten erklaerer
#: BESVARET. Mangler linjen, falder vi tilbage til taellingen — saa kontrakten kan kun
#: goere maalingen bedre, aldrig efterlade en tidligere korrekt koersel som fejl.
#: "DAEKNING: ingen" (eller tom liste) betyder at intet er besvaret.
_COVERAGE_RE = re.compile(
    r"(?mi)^[\s>*_-]*(?:dækning|daekning|coverage)[\s*_:-]*"
    r"(?:([0-9][0-9, \t]*)|(ingen|none|intet)\b)"
)


def _declared_coverage(final_text: str) -> set[int] | None:
    """Spoergsmaalsnumrene agenten SELV erklaerer besvaret. ``None`` = ingen erklaering.

    ``None`` og ``set()`` betyder ikke det samme og maa ikke blandes sammen:
    ``None`` = agenten skrev ingen daeknings-linje (vi ved det ikke, brug taellingen),
    ``set()`` = agenten skrev at den ikke besvarede noget.
    """
    m = _COVERAGE_RE.search(final_text or "")
    if m is None:
        return None
    if not m.group(1):
        # "DÆKNING: ingen" — agenten erklaerer at den ikke besvarede NOGET. Det er en
        # erklaering, ikke en manglende erklaering: et tomt saet, ikke ``None``.
        return set()
    return {int(x) for x in re.findall(r"\d+", m.group(1))}


#: Et team-medlem faar HELE raadets tekst PLUS sin egen opgave
#: (`agent_task_facade.derive_team`). Uden et snit taeller spoergsmaalene i de ANDRE
#: medlemmers opgaver med, og et medlem der svarer paa sin egen akse bliver doemt for
#: de tres. MAALT 11/11-2026 i raad `council-7a4a3d1795f64c1f`: alle fire medlemmer
#: leverede filnavne og linjenumre, og alle fire blev stemplet `AGENT_INCOMPLETE` med
#: "3 spoergsmaal uden daekning" — de tre andre medlemmers akser. Syntesen laeste
#: deres status som "intet indhold" og erklaerede fuldstaendigt evidenssvigt.
_MEMBER_TASK_MARK = "Din opgave i teamet:"


def _own_task(prompt: str) -> str:
    """Kun den del af prompten der er DENNE agents opgave.

    Et team-medlem skal maales paa sin egen akse, ikke paa raadets. Markoeren saettes af
    `derive_team`; findes den ikke, er prompten en almindelig enkeltopgave og bruges hel.
    """
    text = prompt or ""
    at = text.rfind(_MEMBER_TASK_MARK)
    if at < 0:
        return text
    return text[at + len(_MEMBER_TASK_MARK):]


#: 11/11-2026: en nummereret linje kan vaere et FORMATKRAV i stedet for et spoergsmaal.
#: MAALT i drift paa `asg-bfde7917307541aa`: opgaven bad om to ting (version og
#: udgivelsesdato) og nummererede derefter tre krav, hvor nummer 3 var "Skriv «DÆKNING:
#: 2/2» som sidste linje". Agenten svarede korrekt paa begge spoergsmaal og erklaerede
#: `DÆKNING: 1,2` — og blev alligevel stemplet `AGENT_INCOMPLETE` med "1 spoergsmaal uden
#: daekning", fordi detektoren kraevede {1,2,3}. Et korrekt svar, doemt fordi opgavens
#: FORMATERING blev laest som et ubesvaret spoergsmaal.
#:
#: Maalt over de 31 `AGENT_INCOMPLETE` i basen: 26 (84 %) ramte denne detektor, ikke
#: agenternes arbejde.
#:
#: Moensteret er snaevert med vilje: kun en linje der beskriver svarets FORM — ordantal,
#: en daeknings-markoer, eller hvilken linje markoeren skal staa paa. En linje som "Nævn
#: versionen" stiller et indholdskrav og ER et spoergsmaal, ogsaa naar den staar under en
#: krav-overskrift. En bredere regel (fx alt efter "Krav til svaret:") blev proevet og
#: forkastet samme dag: den skar de aegte krav vaek og gjorde detektoren blind i stedet
#: for praecis.
_FORMAT_DEMAND_RE = re.compile(
    r"(?i)\b(?:dækning|daekning|coverage)\b"
    r"|\bsom\s+(?:den\s+)?(?:sidste|første|foerste)\s+linje\b"
    r"|\b(?:last|first)\s+line\b"
    r"|\b(?:maksimalt|maks\.?|højst|hoejst|at\s+most|max\.?)\s+\d+\s*"
    r"(?:ord|words|tegn|chars|linjer|lines)\b"
    r"|\b\d+\s*(?:ord|words)\b"
)


def _question_numbers(prompt: str) -> set[int]:
    """Spoergsmaalsnumrene i opgaven, uanset om de er skrevet med ord eller som ren nummerering.

    11/11-2026: en nummereret linje der beskriver svarets FORM er et formatkrav, ikke et
    spoergsmaal — se `_FORMAT_DEMAND_RE`. Uden filtreringen blev et korrekt svar doemt,
    fordi opgaven nummererede sine formkrav sammen med sine spoergsmaal.
    """
    text = prompt or ""
    out: set[int] = set()
    for m in _QUESTION_RE.finditer(text):
        tal = m.group(1) or m.group(2)
        if not tal:
            continue
        # Linjens eget indhold afgoer, ikke dens placering: et formatkrav er kendetegnet
        # ved hvad det beder om, ikke ved hvilken overskrift der staar over det.
        linje_start = text.rfind("\n", 0, m.start()) + 1
        linje_slut = text.find("\n", m.end())
        linje = text[linje_start: linje_slut if linje_slut >= 0 else len(text)]
        if _FORMAT_DEMAND_RE.search(linje):
            continue
        out.add(int(tal))
    return out


def _answered_numbers(final_text: str, qs: set[int]) -> set[int]:
    """Hvilke af opgavens spoergsmaalsnumre der faktisk er besvaret i resultatet.

    27/10-2026: den foerste form talte ALLE nummererede linjer i resultatet som svar.
    Maalt paa `asg-cb17dfab58834177`: agenten svarede kun paa spoergsmaal 1, men svaret
    var en nummereret liste over otte felter ("1. goal", "2. scope_files", ...). De otte
    tal blev laest som svar paa spoergsmaal 1-8, `qs - answered` blev tom, og en
    HALV leverance blev meldt `completed` med tom `error_code`.

    Reglen er derfor ikke "et tal ved linjestart" men "et tal der hoerer til opgaven":
    kun numre der FINDES i opgaven taelles, og et nummer taeller kun naar linjen baerer
    svar-indhold — ikke en tom nummerering og ikke en ren feltdeklaration.
    """
    out: set[int] = set()
    for m in _ANSWER_RE.finditer(final_text or ""):
        n = int(m.group(1))
        if n not in qs:
            continue
        rest = (final_text[m.end():m.end() + 200].split("\n")[0] or "").strip()
        if not rest:
            continue
        # En feltdeklaration er ikke et svar: "1. `goal: str`" og "1. goal: int" er
        # indholdet AF et svar (en liste), ikke et svar paa et nummereret spoergsmaal.
        # Reglen er snaever med vilje: kun et bart navn efterfulgt af en PYTHON-TYPE.
        # "1. Fil: agent_loop_core.py:139" er prosa og skal stadig taelle — derfor
        # matcher vi typenavnet, ikke bare "navn: noget".
        if _DECLARATION_RE.match(rest.strip("`")):
            continue
        out.add(n)
    return out

#: 11/11-2026: en agent der svarer i PUNKTER i stedet for numre.
#:
#: MAALT i drift paa `run-b835a42813304393` (node-opgaven, efter fix `35ce649a7`):
#: opgaven stillede to nummererede spoergsmaal, agenten svarede med to bullets, og
#: `_unanswered_detail` gav 2 — den mente IKKE spoergsmaalene var besvaret. Alligevel
#: slap koerslen igennem, fordi daeknings-grenen kraever et NUMMERERET svar og derfor
#: faldt den ned til tegn-taersklen paa 160, som svaret var laengere end.
#:
#: Det er den fejlform der blev maalt hele dagen: en mekanisme hvis indgangsbetingelse
#: halvdelen af virkeligheden ikke kan opfylde. Daeknings-grenen fandtes kun for
#: nummererede svar, saa en bullet-leverance blev laest som et hul.
#:
#: Bjoerns valg 11/11-2026 var den MEKANISKE variant frem for emneord-matchning:
#: stiller opgaven N nummererede spoergsmaal og svarer agenten med mindst N punkter der
#: baerer indhold, er leverancen daekket. Den kan ikke doemme et rigtigt svar forkert
#: paa ordvalg. Prisen er den modsatte: en agent der skriver fem tilfaeldige punkter til
#: tre spoergsmaal slipper igennem. Den pris er valgt bevidst — de falske
#: `AGENT_INCOMPLETE` kostede ti koersler samme dag, og en vagt der rammer gode svar er
#: vaerre end hullet den lukker.
_BULLET_RE = re.compile(r"(?m)^[ \t]*[-*•–][ \t]+(\S.*)$")


def _bullet_answers(final_text: str) -> int:
    """Antal punkter i svaret der baerer indhold.

    En tom bullet ("- ") er ikke et svar. Markdown-fremhaevet tekst i starten af en
    linje ("**Opsummering**") er ikke et punkt: moensteret kraever et mellemrum efter
    markoeren, og der staar et `*` som naeste tegn.
    """
    return sum(1 for m in _BULLET_RE.finditer(final_text or "") if m.group(1).strip())


def _unanswered_questions(prompt: str, final_text: str) -> int:
    """Antal nummererede spoergsmaal i opgaven uden et NUMMERERET svar i resultatet.

    Mekanisk taelling, ikke en vurdering af teksten: spoergsmaalene identificeres ved deres
    nummer i opgaven, svarene ved deres nummer i resultatet. En agent der svarer paa 1 af 3
    giver 2 — ogsaa naar dens afsluttende saetning lyder faerdig.

    Graensen (maalt 26/10-2026): en agent der svarer i PROSA uden at nummerere — fx
    "Confirmed: Task har 5 properties: ..." — taelles som et hul selv om den svarede.
    Tallet er derfor et OVERKANT-tal, og kalderen skal ikke kalde det "ubesvarede
    spoergsmaal" men "spoergsmaal uden nummereret svar". Det er stadig et brugbart signal:
    det fyrer naar en leverance stopper midt i arbejdet, og teksten foelger altid med."""
    return _unanswered_detail(prompt, final_text)[0]


def _unanswered_detail(prompt: str, final_text: str) -> tuple[int, str]:
    """(antal, ord) — tallet OG hvad der faktisk blev maalt.

    27/10-2026, maalt i drift paa `run-18acb0c3120142f2`: agenten erklaerede selv
    `DÆKNING: 1,3`, og tallet 1 var KORREKT — spoergsmaal 2 blev aerligt afvist.
    Men markeringen kaldte det «1 spoergsmaal uden nummereret svar», og agenten
    HAVDE et nummereret svar paa 2) («Kan ikke besvares»). Ordet paastod altsaa en
    formateringsfejl der ikke fandtes — praecis som «ubesvarede» gjorde foer.

    Derfor foelger ordet KILDEN: giver erklaeringen tallet, maa ordet sige daekning;
    giver taellingen det, maa ordet sige nummereret svar (den taelling er et
    overkant-tal, se docstringen ovenfor).
    """
    qs = _question_numbers(_own_task(prompt))
    if len(qs) < 2:
        return 0, ""
    # 27/10-2026: agentens egen erklaering vinder over taellingen. Den er den eneste kilde
    # der ikke kan narres af formatering — maalt tre gange samme doegn (feltliste, usynlig
    # nummerering, afvisning laest som svar). Mangler linjen, er svaret uaendret.
    declared = _declared_coverage(final_text or "")
    if declared is not None:
        return len(qs - declared), "spørgsmål uden dækning"
    answered = _answered_numbers(final_text or "", qs)
    missing = qs - answered
    if missing and _bullet_answers(final_text or "") >= len(qs):
        # 11/11-2026: svaret er leveret i PUNKTER. Formen er en anden, daekningen er
        # den samme — se `_BULLET_RE`. Denne gren kan kun GOERE maalingen mildere for
        # en koersel der ellers blev doemt paa formatering; den kan ikke faelde noget
        # der slap igennem foer.
        return 0, ""
    return len(missing), "spørgsmål uden nummereret svar"


#: Kontrakten (`expected_result`) kan selv bestille et bevis af en bestemt FORM. Staar der
#: at svaret skal indeholde filnavne eller linjenumre, er det et maalbart vilkaar — ikke en
#: vurdering af om teksten lyder faerdig.
_REF_REQUEST_RE = re.compile(
    r"filnavn|filnavne|linjenummer|linjenumre|linje\s*\d|"
    r"file\s*name|line\s*number|file:line", re.IGNORECASE)
#: Det bevis kontrakten i saa fald bestiller. Matcher et filnavn med en kode-endelse (med
#: valgfrit `:linje`) eller en eksplicit `linje N`-reference.
_REF_EVIDENCE_RE = re.compile(
    r"[\w./-]+\.(?:py|ts|tsx|js|jsx|md|json|ya?ml|toml|sql)\b(?::\d+)?"
    r"|\b(?:linje|line)\s*\d+", re.IGNORECASE)

#: Et formkrav er en INSTRUKSION til agenten. En diff er materiale den skal VURDERE — ord
#: i den kan ikke bestille noget. MAALT 14/12-2026: reviewer `asg-4cf0b761e6054ffa` havde
#: laest koden i builderens worktree og skrev «Dette matcher diffen fuldstændigt. Nu testfilen
#: og kørsel af pytest.» — og blev stemplet `AGENT_INCOMPLETE` med grunden «kontrakten
#: bestiller filnavne og linjenumre, og svaret indeholder ingen». Kontrakten bestilte ingen
#: saadan form; det gjorde parameteren `filename` i en hunk-header i diffen, som
#: `_REF_REQUEST_RE` laeste som et krav (8 traef i prompten, alle inde i bilaget).
#: Bilaget skaeres derfor ud foer kravet maales.
_DIFF_START_RE = re.compile(r"^diff --git ")
#: Diffens kontekstlinjer starter med et MELLEMRUM — blokken kan derfor ikke skaeres pr.
#: praefiks alene; den slutter foerst ved en linje der ikke er diff.
_DIFF_LINJE_RE = re.compile(r"^(?: |\+|-|@@|diff --git |index |--- |\+\+\+ |\\ )")


def _uden_diff(tekst: str) -> str:
    """Instruktionsteksten uden diff-bilag — se `_DIFF_START_RE` for maalingen."""
    ud: list[str] = []
    i_diff = False
    for ln in (tekst or "").splitlines():
        if _DIFF_START_RE.match(ln):
            i_diff = True
            continue
        if i_diff:
            if _DIFF_LINJE_RE.match(ln) or not ln.strip():
                continue
            i_diff = False
        ud.append(ln)
    return "\n".join(ud)


#: MAALT 11/11-2026: laengde er det FORKERTE maal for om en undersoegelse er afleveret.
#: I raad `council-ae9a075e13514694` blev et svar paa 89 tegn faeldet af taersklen, mens
#: arbejdsintentioner paa 214, 233 og 500 tegn gik lige igennem. Det der kendetegner dem
#: er ikke laengden men MODALITETEN: de slutter med en plan for hvad agenten vil goere nu
#: ("Let's check …", "Now check …"), ikke med hvad den har gjort.
#:
#: Maalt over 111 completed-koersler: 9 slutter fremadrettet, og alle 9 er
#: arbejdsintentioner — nul falske positiver. Taersklen fangede 3 af dem.
#:
#: "naeste skridt"/"next step" er BEVIDST udeladt: det kan staa i en gyldig anbefaling
#: ("naeste skridt er at tilfoeje e2e"), og en vagt der rammer gode svar er vaerre end
#: hullet den lukker.
_FORWARD_TAIL_RE = re.compile(
    r"(?:^|[\s(\[])(?:let'?s|lad\s+os|lad\s+mig|let\s+me)\s+\w+"
    r"|\bnow\s+check\b|\bnow\s+let'?s\b"
    r"|\bnu\s+(?:tjekker|skal\s+jeg\s+\w+)\b"
    r"|^\s*nu\s+(?:linj(?:en|erne)?|fil(?:en|erne)?)\s+(?:omkring|fra|i)\b"
    # MAALT 14/12-2026, reviewer `asg-4cf0b761e6054ffa`: «Dette matcher diffen
    # fuldstændigt. Nu testfilen og kørsel af pytest.» — en nominal opremsning af det
    # agenten vil goere NU, uden et finit verbum. Den gamle gren kraevede et verbum
    # («Nu skal jeg», «Nu tjekker») eller «linjerne omkring», og slap derfor en plan
    # igennem der ellers var den rigtige fejlform. «og»/»,» efter det bestemte navneord
    # er det der skiller opremsningen fra en konklusion («Nu er …», «Nu viser …»).
    r"|(?:^|[.!?]\s+|\n)\s*nu\s+[\wæøå]+(?:en|et|erne|ene)\b[^.!?]*?(?:\s+og\s+|,\s*)",
    re.IGNORECASE)
#: Hvor meget af slutningen der undersoeges. En intention staar til sidst; at soege i
#: hele teksten ville ramme et svar der naevner en plan midt i og konkluderer bagefter.
_FORWARD_TAIL_CHARS = 220


def _io_wrote_something(io: Any) -> bool:
    """Har agenten aendret sin worktree — uanset hvilket vaerktoej den brugte?

    Hvorfor den findes (12/11-2026, Bjoern: «fikset skal laves»)
    -----------------------------------------------------------
    ``write_calls`` taelles kun naar vaerktoejsnavnet staar i ``_WRITE_TOOL_NAMES``.
    ``wt_bash`` staar ikke der, men den ER skrivevejen i worktree-politikken: den
    koerer i bwrap med worktree'et som ``/work`` (agent_approval_gate.py:45). Maalt i
    drift 12/11-2026: tre executor-agenter blev stemplet ``AGENT_NO_WRITE``. To havde
    reelt skrevet intet, men den tredje havde **1933 bytes** i ``diff.patch`` — den
    skrev gennem ``python3 - <<'EOF'`` i ``wt_bash``. Dens arbejde blev kasseret som
    «nåede aldrig til skrivning» og lavet om i haanden bagefter.

    At tilfoeje ``wt_bash`` til navnelisten ville vaere lige saa forkert: ``sed -n``
    og ``grep`` gaar gennem samme shell, saa hver laesning ville taelle som en
    skrivning — og en tom leverance ville slippe igennem. Derfor spoerges den der
    kender svaret: worktree'ens diff mod base, som allerede maales til ``diff.patch``.

    En IO der ikke kan svare (broker-ruten, en test-double) svarer ``False``, og
    vagten opfoerer sig praecis som foer. En hook der fejler maa ikke goere en tom
    leverance godkendt — fejlretningen er «stemplet som foer», ikke «slippet igennem».
    """
    hook = getattr(io, "wrote_something", None)
    if not callable(hook):
        return False
    try:
        return bool(hook())
    except Exception:  # noqa: BLE001 — se docstringen: fejl giver den gamle adfaerd
        return False


#: Miljøfejl der betyder at agenten blev STOPPET af sin omverden — ikke at dens
#: leverance var mangelfuld. Målt 18/11-2026 på de otte kørsler der blev stemplet
#: «agenten kunne skrive men skrev intet»: syv var ægte cliffhangere, og kun én var
#: en ærlig blokering. Dens bevis stod i **stdout** — ``stderr`` var tom (0 tegn).
#: Mønstrene læses derfor fra begge strømme; en vagt der kun læser stderr fyrer
#: aldrig på den sag den blev bygget til.
_BLOK_MOENSTRE = (
    "network is unreachable", "no route to host", "could not resolve host",
    "connection refused", "timed out", "cap_net_raw", "no user exists for uid",
    "operation not permitted", "permission denied", "sandbox",
)

_IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}(?:/\d{1,2})?\b")
_HOST_RE = re.compile(
    r"\b[a-z0-9][a-z0-9.-]{3,}\.(?:local|lan|dk|com|net|org|io)\b", re.IGNORECASE)

#: Flag for blokeringssignalet. Standard FRA: målingen havde **n=1** ægte blokering,
#: og mønstrene er delvist tilpasset netop den sag. Recall ud over én sag er umålt.
#: Ankeret OMDØBER kun dommen (``AGENT_NO_WRITE``/``delivery`` →
#: ``AGENT_BLOCKED_BY_ENVIRONMENT``/``environment``); det gør aldrig en fejl til
#: succes. Derfor er det sikkert at slå til — men ikke bevist generelt.
_BLOK_FLAG = "JARVIS_AGENT_BLOCK_SIGNAL"


def _blok_flag_paa() -> bool:
    """Er blokeringssignalet slået til? Læses pr. kald, så en test kan skifte den."""
    raa = os.environ.get(_BLOK_FLAG, "0").strip().lower()
    return raa not in ("", "0", "false", "no", "off")


def _ud_felter(ud: Any) -> dict[str, Any]:
    """(status, exit, tekst) fra et værktøjssvar.

    Svaret er JSON med ``text``, som selv er JSON med ``stdout``/``stderr``. En
    læser der kun kigger på det ydre eller kun på ``stderr`` ser intet bevis —
    derfor samles begge strømme her.
    """
    try:
        ydre = json.loads(ud) if isinstance(ud, str) else ud
    except (TypeError, ValueError):
        ydre = None
    if not isinstance(ydre, dict):
        return {"status": "", "exit": None, "timed_out": False, "tekst": str(ud or "")}
    status = str(ydre.get("status") or "")
    tekst = str(ydre.get("text") or "")
    try:
        indre = json.loads(tekst)
    except (TypeError, ValueError):
        indre = None
    if not isinstance(indre, dict):
        indre = {}
    stroem = f"{indre.get('stdout') or ''}\n{indre.get('stderr') or ''}".strip()
    return {"status": status, "exit": indre.get("exit_code"),
            "timed_out": bool(indre.get("timed_out")), "tekst": stroem or tekst}


def _ressourcer(tekst: str) -> set[str]:
    """IPv4/CIDR og værtsnavne i en tekst — det anker der binder et kald til opgaven."""
    ud: set[str] = set()
    for m in _IPV4_RE.findall(tekst or ""):
        ud.add(m)
    for m in _HOST_RE.findall(tekst or ""):
        ud.add(m.lower())
    return ud


def _daekker(naal: str, ress: set[str]) -> bool:
    """CIDR-indeslutning: ``10.0.0.2`` dækkes af ``10.0.0.0/24``."""
    for r in ress:
        if r == naal:
            return True
        try:
            par = (ipaddress.ip_network(r, strict=False), ipaddress.ip_address(naal))
        except ValueError:  # en streng der hverken er net eller adresse er ikke et bevis
            continue
        if par[1] in par[0]:
            return True
    return False


def _kaldet_fejlede(felter: dict[str, Any]) -> bool:
    return (felter["status"] in ("error", "denied")
            or felter["exit"] not in (None, 0) or felter["timed_out"])


def _blokerings_grund(kald_log: list[dict[str, Any]], *, prompt: str,
                      expected_result: str, final_text: str) -> str:
    """Grund til at en tom leverance var en ÆRLIG BLOKERING — eller ``""``.

    Hvorfor den findes (18/11-2026, side-e2e78f3beb)
    ------------------------------------------------
    ``must_write`` dømmer en agent der kunne skrive men intet skrev. Det er rigtigt
    for en cliffhanger, men forkert når agenten faktisk FORSØGTE og blev stoppet af
    miljøet: ``asg-fe4d17b42e594a4f`` (pihole, 16/11) kaldte ``wt_bash`` to gange,
    fik «No user exists for uid 1000» og «missing cap_net_raw+p capability», navngav
    ressourcen i sit svar — og blev alligevel stemplet som et leverancesvigt. Den
    næste jagt blev derfor «hvorfor skrev agenten ikke?» i stedet for «hvad blokerer
    netværket?».

    De fem kriterier er målt, ikke gættet. På de otte kørsler med samme dom gav de
    **1 sand positiv, 0 falske positive**, og på hele korpusset (255 kørsler) fyrer
    de på præcis én: pihole-sagen. Kriterium 3 er den tynde tråd: en ægte
    cliffhanger (``run-cd4486a0160f45f0``) har også ``denied``-kald, og det eneste
    der skiller den fra blokeringen er at dens kald ikke navngiver en ressource fra
    opgaven.

    Forbeholdet hører med: recall ud over én sag er umålt, og mønstrene er delvist
    tilpasset den samme sag. Derfor står signalet bag et flag (``_BLOK_FLAG``), og
    derfor omdøber det kun — det frikender intet.
    """
    if not kald_log or _promises_action(final_text):
        return ""
    opg_ress = _ressourcer(prompt) | _ressourcer(expected_result)
    if not opg_ress:
        return ""
    for kald in kald_log:
        felter = _ud_felter(kald.get("ud"))
        miljoe = any(m in felter["tekst"].lower() for m in _BLOK_MOENSTRE)
        if not (_kaldet_fejlede(felter) or miljoe):
            continue
        arg_ress = _ressourcer(json.dumps(kald.get("args") or {}, ensure_ascii=False))
        # Begge retninger: opgaven kan skrive et netværk og kalden en adresse i det,
        # eller omvendt. `_daekker` tager HELE sættet som andet argument — at give
        # den ét element får den til at iterere over tegn.
        ramte = {r for r in arg_ress
                 if r in opg_ress or _daekker(r, opg_ress)
                 or any(_daekker(o, arg_ress) for o in opg_ress)}
        if not ramte:
            continue
        slut = _ressourcer(final_text)
        if not any(_daekker(r, slut) or r in slut for r in ramte):
            continue
        # Et SENERE kald af samme værktøj på samme ressource der lykkedes beviser at
        # vejen var åben — så var det ikke miljøet der stoppede agenten.
        if any(o.get("navn") == kald.get("navn")
               and not _kaldet_fejlede(_ud_felter(o.get("ud")))
               and (_ressourcer(json.dumps(o.get("args") or {}, ensure_ascii=False)) & ramte)
               for o in kald_log):
            continue
        return f"agenten blev blokeret af miljøet: {', '.join(sorted(ramte))}"
    return ""


def _delivery_gap(expected_result: str, final_text: str, total_tool_calls: int,
                  prompt: str = "", write_calls: int = 0,
                  write_capable: bool = False) -> str:
    """Grunden til at leverancen ikke kan accepteres — eller ``""`` hvis den kan.

    MAALT 10/11-2026 i drift, raad `council-92089f9dc9a842f2` (team-6096a3fb53c51a2c):
    to medlemmer blev meldt ``completed`` med **28 og 56 tegn** efter 3-4 vaerktoejskald:
    "Nu linjerne omkring 187-320." og "Nu skal jeg se linjer omkring 670-720 for fuld
    kontekst." Begge havde `max_turns: 8`, brugte 3-4 kald, sluttede 30 min foer deres
    deadline, og hvert kald var `ok` — ingen budgetgraense, ingen fejl. Modellen stoppede
    selv midt i laesningen.

    Hvorfor ingen eksisterende vagt fangede dem: stop-grenen har praecis tre indgange —
    ``scout`` (research-rollen), ``must_write`` (agenten KAN skrive) og ``unanswered``
    (tal i opgaven). Et laese-medlem i et raad rammer nul af dem. ``_promises_action``
    kender kun verber ("lad mig", "tjekker"), og "Nu skal jeg se" har futurum uden et af
    dem.

    Kilden er derfor ikke en ny ordliste men KONTRAKTEN: ``expected_result`` er allerede
    skrevet ned for hver opgave (fx "Præcis forskel mellem worktree-write på worker-ruten
    og CLI-ruten", med "citer linjenumre, gæt ikke" i goal'en). Den blev hidtil kun sendt
    TIL agenten som tekst i prompten — aldrig laest som et vilkaar TIL agenten. Det er den
    samme fejlform som resten af dagen: kontrakten findes, men ingen laeser den.

    De maalbare signaler er modalitet, nummereret daekning og eksplicitte formkrav.
    Laengde er ikke et signal: et kort svar kan opfylde en kort kontrakt, mens en lang
    arbejdsintention stadig ikke er en leverance.
    """
    if write_capable:
        # En agent der KAN skrive har aendringen som leverance, ikke teksten. Spoergsmaalet
        # om en skrivende agent der IKKE skrev ejes af ``must_write``-grenen, og en der
        # skrev har bevist sit arbejde i worktree'en. Maalt 10/11-2026: uden denne linje
        # fik en skrivende agent ``_delivery_nudge`` i stedet for ``_ACTION_NUDGE``, fordi
        # dens korte svar blev maalt som en undersøgelse der ikke var afleveret.
        return ""
    contract = (expected_result or "").strip()
    if not contract:
        # Uden en kontrakt er der intet at maale imod. Denne spaerring er BEVIDST bevaret:
        # at lade prompten alene aktivere vagten ville ramme hver agent uden kontrakt —
        # maalt 10/11-2026 som fire brudte tests, bl.a. en resume-koersel der svarede
        # "alt klaret" som sin helt korrekte afslutning.
        return ""
    if total_tool_calls < 1:
        return ""                      # agenten undersøgte ikke; en anden gren ejer det
    text = (final_text or "").strip()
    # Har agenten besvaret ALLE opgavens nummererede spoergsmaal, er leverancen daekket —
    # uanset laengde. Maalt 10/11-2026: "1. Fem felter. 2. agent_assignment_mandates.
    # 3. To steder." er 58 tegn og en FULD besvarelse; laengdetaersklen afviste den.
    # Det er praecis den falske positiv taersklen selv advarer om.
    # 11/11-2026: `_own_task` — et team-medlem maales paa SIN akse. Uden snittet talte de
    # andre medlemmers roller som ubesvarede spoergsmaal; maalt i raad
    # `council-7a4a3d1795f64c1f` blev alle fire medlemmer stemplet `AGENT_INCOMPLETE` for
    # de tre andre medlemmers opgaver. `_own_task` fandtes og blev brugt i
    # `_unanswered_detail`; her blev den glemt.
    if len(_question_numbers(_own_task(prompt))) >= 2 and not _unanswered_questions(prompt, text):
        return ""
    # MAALT 11/11-2026, raad `council-ae9a075e13514694`: et svar paa 89 tegn blev faeldet af
    # laengdetaersklen, mens arbejdsintentioner paa 214, 233 og 500 tegn slap igennem — de
    # var alle laengere end taersklen. Det afgoerende er ikke laengden men om svaret slutter
    # med en LEVERANCE eller med en PLAN. Se `_FORWARD_TAIL_RE`.
    tail = text[-_FORWARD_TAIL_CHARS:]
    if _FORWARD_TAIL_RE.search(tail):
        return ("svaret slutter med en arbejdsintention i stedet for en leverance "
                f"(«…{tail[-70:].strip()}»)")
    # Kravene kan staa i PROMPTEN selv om kontrakten er kort: `Task` saetter
    # `expected_result` til description, mens "citer linjenumre, gæt ikke" staar i
    # prompten. Maalt 10/11-2026 paa 139 assignments: 1 bestilte en form, 89 var under
    # 60 tegn — saa form-kravet var dødt for alle praktiske formaal.
    if (_REF_REQUEST_RE.search(f"{contract}\n{_uden_diff(prompt or '')}")
            and not _REF_EVIDENCE_RE.search(text)):
        return "kontrakten bestiller filnavne og linjenumre, og svaret indeholder ingen"
    return ""


def _delivery_nudge(gap: str) -> str:
    """Ordre til en agent hvis leverance ikke kan accepteres. Navngiver hullet, ikke dommen."""
    return (
        f"Din leverance kan ikke accepteres endnu: {gap}. "
        "Fortsæt undersøgelsen med dine værktøjer og afslut med det KONKRETE resultat "
        "kontrakten bestiller — ikke en beskrivelse af hvad du skal gøre. "
        "Kan opgaven ikke løses, så sig det eksplicit med grunden.")


class ApprovalPending(Exception):
    """Et vaerktoejskald kraever en menneskelig godkendelse: loekken PARKERER (checkpoint) i stedet for at
    udfoere det. ``approval_id`` er den varige approval; ``tool_call_id`` det kald der venter."""

    def __init__(self, approval_id: str, tool_call_id: str = "") -> None:
        super().__init__(f"APPROVAL_PENDING:{approval_id}")
        self.approval_id, self.tool_call_id = approval_id, tool_call_id


def _drain_messages(drain_inbox: Callable[[], list[str]] | None) -> list[str]:
    """Hent nye indgaaende beskeder. Fejler tavst-til-tom for RUNNET, men hoejt i loggen."""
    if drain_inbox is None:
        return []
    try:
        return [t for t in (str(x).strip() for x in (drain_inbox() or [])) if t]
    except Exception:
        logger.warning("drain af agent-inbox fejlede - runnet fortsaetter uden", exc_info=True)
        return []


class LoopIO(Protocol):
    def model(self, *, messages: list[dict], tools: list[dict], requires_tools: bool,
              provider: str, model: str) -> dict[str, Any]: ...

    def tool(self, tc: dict) -> str: ...

    def after_tool(self, tc: dict, tool_out: str) -> None: ...

    def after_round(self, rounds: int, tool_calls: list[dict]) -> None: ...


def run_tool_loop(io: LoopIO, *, prompt: str, tools_payload: list[dict], requires_tools: bool,
                  provider: str, model: str, scout: bool, max_rounds: int,
                  synthesis_directive: str, resume: dict[str, Any] | None = None,
                  expected_result: str = "", deadline_at: str = "",
                  drain_inbox: Callable[[], list[str]] | None = None) -> dict[str, Any]:
    """Koer loekken og returner raa tal + tekst. Kaster aldrig: en fejl bliver ``error_str``.

    Kraever et kald en godkendelse (``ApprovalPending`` fra ``io.tool``), STOPPER loekken og returnerer
    ``parked`` med en checkpoint (beskeder, de kald der staar tilbage, taellere). Gives checkpointen tilbage
    som ``resume``, genoptages praecis dér: de ventende kald koeres foerst (det foerste afgoeres nu af
    brugerens beslutning), derefter fortsaetter runderne.

    ``drain_inbox`` (valgfri) er indgangen for beskeder UDEFRA midt i et run: ved hver rundestart kaldes
    den, og hver returneret tekst bliver en user-besked FOER modelkaldet - saa en rettelse virker paa
    NAESTE runde, aldrig midt i et vaerktoejskald. Cursoren (hvad der allerede er set) ejes af den
    injicerede callable, ikke af loekken, saa loekken forbliver ren logik. Den maa ikke blokere; en
    fejl i den doeraer aldrig runnet (se ``_drain_messages``)."""
    messages: list[dict] = [{"role": "user", "content": prompt}]
    total_input = 0
    total_output = 0
    total_cost = 0.0
    total_tool_calls = 0          # kald faktisk udfoert paa tvaers af runder
    final_text = ""
    rounds = 0
    error_str = ""
    tool_calls: list = []         # sidste runde: sandt <=> opbrugt midt i vaerktoejsbrug
    scout_retries = 0
    action_retries = 0
    #: 26/10-2026: ét afsluttende svar-kald uden vaerktoejer, naar spoergsmaal staar
    #: ubesvarede efter nudgen. Uden den gik loekken hjem med stoffet i haanden.
    forced_answers = False
    write_calls = 0
    #: 18/11-2026: hvad agenten faktisk FORSØGTE. `write_calls` tæller kun navne i
    #: `_WRITE_TOOL_NAMES`; blokeringssignalet har brug for selve kaldet og dets
    #: svar for at kunne skelne «kunne ikke» fra «kom ikke i gang». Fyldes i
    #: `run_calls`. Ved genoptagelse efter en parkering er tidligere kald væk —
    #: ankeret ser da færre beviser og fyrer sjældnere, hvilket er den sikre retning.
    kald_log: list[dict[str, Any]] = []
    incomplete = False
    # 26/10-2026: antallet af ubesvarede nummererede spoergsmaal. Baeres med ud til
    # kalderen, saa Jarvis kan se HVOR MEGET der manglede — ikke bare AT der manglede
    # noget. Kravet (Bjørn 26/10): "Jarvis skal altid vide, hvad den naaede, hvad den
    # ikke naaede, og hvorfor arbejdet stoppede."
    unanswered_total = 0
    unanswered_ord = ""
    deadline_ts = _deadline_epoch(deadline_at)
    deadline_noter: set[int] = set()
    if deadline_ts:
        # Tiden er grænsen. Uden dette ville `while rounds < max_rounds` stadig
        # klippe et igangvaerende arbejde ved et tal der ikke beskriver noget
        # forbrug — se `_UDEN_RUNDELOFT` for maalingen.
        max_rounds = _UDEN_RUNDELOFT
    # 26/10-2026: HVORFOR arbejdet stoppede. Et maalt faktum (rundebudgettet loeb ud), ikke
    # en vurdering af teksten. Maalt paa `asg-a413aa7ac3704131`: agenten brugte 7
    # vaerktoejskald, fik sin nudge i runde 8 — som ER loftet — og loekken udloeb uden at
    # markere noget som helst. Udfaldet blev `completed` med en statusnote som "svar".
    stop_reason = ""
    parked: dict[str, Any] | None = None
    t0 = time.monotonic()
    # Kan agenten skrive i det hele taget? Det afgoeres af SKEMAET den fik, ikke af dens ord.
    write_capable = bool(
        {str((t.get("function") or {}).get("name") or "") for t in tools_payload if isinstance(t, dict)}
        & _WRITE_TOOL_NAMES)

    def checkpoint(pending: list[dict], pending_round_calls: list[dict]) -> dict[str, Any]:
        return {"messages": messages, "pending_calls": pending, "round_calls": pending_round_calls,
                "rounds": rounds, "total_input": total_input, "total_output": total_output,
                "total_cost": total_cost, "total_tool_calls": total_tool_calls,
                "scout_retries": scout_retries, "action_retries": action_retries,
                "write_calls": write_calls, "final_text": final_text}

    def budget_reached() -> bool:
        """Kontrollér tokenloftet efter enhver modelrunde, også uden tool-calls."""
        nonlocal incomplete, stop_reason
        _budget_hook = getattr(io, "over_budget", None)
        if not callable(_budget_hook):
            return False
        try:
            grund = str(_budget_hook(rounds, total_input, total_output, total_cost) or "")
        except Exception:  # noqa: BLE001 — en IO der ikke kan maale spaerrer ikke arbejdet
            logger.debug("over_budget fejlede — koerslen fortsaetter", exc_info=True)
            return False
        if not grund:
            return False
        incomplete = True
        stop_reason = grund
        return True

    last_call_tokens = 0          # tokens i det senest afsluttede modelkald (proxy for naeste)

    def would_exceed_before_call() -> bool:
        """Forhaandskontrol: ville NAESTE modelkald sandsynligvis sprænge loftet?

        ``budget_reached`` kigger først EFTER et kald, så ét kald kunne bruge hele loftet og
        mere til (maalt: 29.006 tokens mod loft 18.000 i ét forsoeg). Kontekstens størrelse
        vokser monotont, så det senest afsluttede kalds tokens er et LAVT estimat for næste —
        er resten mindre end det, er et overskridelse næsten sikker. Hooket er valgfrit.
        """
        nonlocal incomplete, stop_reason
        hook = getattr(io, "budget_remaining", None)
        if not callable(hook) or last_call_tokens <= 0:
            return False
        try:
            rest = hook(total_input, total_output)
        except Exception:  # noqa: BLE001 — kan der ikke maales, fortsaetter arbejdet
            logger.debug("budget_remaining fejlede — koerslen fortsaetter", exc_info=True)
            return False
        if rest is None or int(rest) >= last_call_tokens:
            return False
        incomplete = True
        stop_reason = (f"budgettet naaet foer modelkald: {int(rest)} tokens tilbage, "
                       f"forrige kald brugte {last_call_tokens}")
        return True

    def run_calls(calls: list[dict], round_calls: list[dict]) -> bool:
        """Udfoer kald i raekkefoelge. ``True`` hvis loekken skal stoppe nu.

        Stoppet er enten en parkering (en godkendelse mangler) eller at budgettet blev
        naaet. Begge forlader loekken gennem samme ``_outcome``; forskellen er at
        ``parked`` er sat i det ene tilfaelde og ``stop_reason`` i det andet.
        """
        nonlocal total_tool_calls, parked, write_calls, kald_log, incomplete, stop_reason
        for i, tc in enumerate(calls):
            tc_id = str(tc.get("id") or "")
            fun = tc.get("function") or {}
            navn = str(fun.get("name") or "")
            args = fun.get("arguments") or {}
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except (TypeError, ValueError):
                    args = {"_raa": args}
            try:
                tool_out = io.tool(tc)
            except ApprovalPending as ap:
                parked = {"approval_id": ap.approval_id, "tool_call_id": tc_id or ap.tool_call_id,
                          "checkpoint": checkpoint(calls[i:], round_calls)}
                return True
            total_tool_calls += 1
            if navn in _WRITE_TOOL_NAMES:
                write_calls += 1
            io.after_tool(tc, tool_out)
            kald_log.append({"navn": navn, "args": args, "ud": tool_out})
            messages.append({"role": "tool", "tool_call_id": tc_id, "content": tool_out})
        io.after_round(rounds, round_calls)
        # H4 (7/12-2026): budgettet var en port ved modelskift, ikke en loebende graense —
        # ét forsoeg kunne bruge hele loftet og mere til, og ingen stoppede det. Hooket er
        # valgfrit for aeldre IO-implementeringer, og en fejl i det doeraer aldrig runnet.
        return budget_reached()

    try:
        if resume:
            messages = list(resume["messages"])
            rounds = int(resume.get("rounds") or 0)
            total_input = int(resume.get("total_input") or 0)
            total_output = int(resume.get("total_output") or 0)
            total_cost = float(resume.get("total_cost") or 0.0)
            total_tool_calls = int(resume.get("total_tool_calls") or 0)
            scout_retries = int(resume.get("scout_retries") or 0)
            action_retries = int(resume.get("action_retries") or 0)
            write_calls = int(resume.get("write_calls") or 0)
            final_text = str(resume.get("final_text") or "")
            tool_calls = list(resume.get("round_calls") or [])
            if run_calls(list(resume.get("pending_calls") or []), tool_calls):
                return _outcome(final_text, total_input, total_output, total_cost, total_tool_calls, rounds,
                                error_str, t0, parked, incomplete=incomplete, stop_reason=stop_reason)
        while rounds < max_rounds:
            if deadline_ts and time.time() >= deadline_ts:
                # 11/11-2026: tidsgrænsen er den ressource der faktisk bliver brugt op.
                # Foer denne linje fandtes der kun et rundetal, og `deadline_at` laa
                # ubrugt i kontrakten. Grunden skrives ind i markeringen, saa
                # `partial_delivery_error` kan stemple den `AGENT_BUDGET_EXHAUSTED`
                # i stedet for at kalde et kapacitetsstop for en mangelfuld leverance.
                incomplete = True
                stop_reason = f"deadline nået efter {rounds} runder"
                break
            rounds += 1
            for _indgaaende in _drain_messages(drain_inbox):
                messages.append({"role": "user", "content": _indgaaende})
            # 5/11-2026: knapheden skal staa i konteksten, ikke kun i `while`-betingelsen.
            # Se `_BUDGET_NOTE_AT_REMAINING` for hvorfor den ligger her og ikke i prompten.
            budget_note = _budget_note(rounds, max_rounds, messages)
            if budget_note:
                messages.append({"role": "user", "content": budget_note})
            if deadline_ts:
                minutter = (deadline_ts - time.time()) / 60.0
                # Mindste opfyldte taerskel vinder: er der 2 minutter tilbage, er
                # "10 minutter tilbage" en loegn. `sorted` gaar fra 3 til 10.
                note_t = next((t for t in sorted(_DEADLINE_NOTE_MIN)
                               if minutter <= t and t not in deadline_noter), None)
                if (note_t is not None and messages
                        and str(messages[-1].get("role") or "") == "tool"):
                    deadline_noter.update(t for t in _DEADLINE_NOTE_MIN if t >= note_t)
                    messages.append({"role": "user", "content": _deadline_note(note_t)})
            if would_exceed_before_call():
                break
            result = io.model(messages=messages, tools=tools_payload, requires_tools=requires_tools,
                              provider=provider, model=model)
            last_call_tokens = (int(result.get("input_tokens") or 0)
                                + int(result.get("output_tokens") or 0))
            total_input += int(result.get("input_tokens") or 0)
            total_output += int(result.get("output_tokens") or 0)
            total_cost += float(result.get("cost_usd") or 0.0)
            final_text = str(result.get("text") or "")
            tool_calls = list(result.get("tool_calls") or [])
            if not tool_calls:
                # H4b (14/12-2026): ``run_calls`` ejer kun runder MED tool-calls. Tekst-only
                # runder gik derfor direkte til scout-/delivery-retry uden budgetkontrol og
                # kunne starte endnu et dyrt modelkald efter at tokenloftet var naaet.
                if budget_reached():
                    break
                promised = _promises_action(final_text)
                unanswered = _unanswered_questions(prompt, final_text)
                if scout and scout_retries < 1 and (total_tool_calls == 0 or promised or unanswered):
                    scout_retries += 1
                    messages.append({"role": "assistant", "content": final_text})
                    messages.append({"role": "user", "content": _SCOUT_NUDGE})
                    continue
                # Samme vaern for en SKRIVENDE agent (8/10-2026). Afgraenset nudge - ikke et
                # krav om succes: naeste runde maa gerne vaere "det kan jeg ikke, fordi ...".
                #
                # 10/11-2026: en SKRIVENDE agent der ikke har skrevet ét tegn er IKKE en
                # agent med ubesvarede spoergsmaal - dens leverance er AENDRINGEN, ikke
                # teksten. Maalt paa fem executor-koersler i traek: 6-9 vaerktoejskald, alle
                # laesning, nul skriv. Kravlisten i opgaven blev laest som spoergsmaal, og
                # `_answers_directive` gav den ét kald UDEN vaerktoejer - hvor skrivning er
                # strukturelt umulig - mens der var 4 af 12 runder tilbage. Svar-grenen maa
                # ikke vinde over skrivningen, saa laenge der er runder tilbage at skrive i.
                must_write = (write_capable and write_calls == 0
                              and not _io_wrote_something(io))
                # 10/11-2026: den fjerde indgang. En LAESE-agent i et raad ramte ingen af
                # de tre andre, fordi dens leverance hverken er en aendring (must_write),
                # et loefte (_promises_action) eller et svar paa et tal i opgaven
                # (unanswered). Kontrakten `expected_result` siger hvad der SKULLE leveres;
                # se `_delivery_gap` for den maalte fejlform.
                # 11/11-2026: kontrakten gaelder OGSAA scouts. Indtil nu stod der
                # ``"" if scout else ...``, og `scout` er sat for enhver researcher med
                # laesepolitik (agent_runtime_base.py:342). Maalt i drift: en researcher
                # kaldte fire find_files, svarede 117 tegn ("Now check reconnect logic,
                # approval flow, and autoUpdate.ts") mod en kontrakt paa 48 tegn, og blev
                # meldt ``completed``. Vagten var bygget til praecis den fejlform og sprang
                # den rolle over der laver den. Scout-grenen ved linje 521 daekker kun nul
                # vaerktoejskald; denne agent havde fire.
                #
                # Prisen er maalt og accepteret: en KORT men gyldig scout-konklusion bliver
                # ogsaa ramt af laengdetaersklen. Den faar ét afgraenset forsoeg med
                # `_delivery_nudge`, som navngiver hullet — ikke en dom. En vagt der ikke
                # rammer den rolle der fejler, er teater.
                gap = _delivery_gap(
                    expected_result, final_text, total_tool_calls, prompt, write_calls,
                    write_capable)
                if action_retries < 1 and (gap or (
                        not scout and (promised or unanswered or must_write))):
                    action_retries += 1
                    # 26/10-2026: nudgen maa ikke forbruge den SIDSTE tilladte runde. Goer den
                    # det, udloeb loekken paa `while rounds < max_rounds` uden at naa ned til
                    # markeringen nedenfor — og en afbrudt leverance blev meldt `completed`.
                    # Er der ingen runde tilbage, er STOPPET et faktum og skal meldes som et.
                    if rounds >= max_rounds:
                        incomplete = True
                        unanswered_total = unanswered
                        stop_reason = gap or f"rundebudgettet løb ud efter {rounds} runder"
                        break
                    messages.append({"role": "assistant", "content": final_text})
                    messages.append({"role": "user",
                                     "content": _delivery_nudge(gap) if gap else _ACTION_NUDGE})
                    continue
                # Nudgen blev givet, og svaret er STADIG et loefte uden en eneste skrivning.
                # Det er ikke en fuldfoert opgave - kalderen skal kunne se forskel.
                if promised and write_capable and write_calls == 0:
                    incomplete = True
                # En skrivende agent der ikke skrev er et MAALT faktum med sin egen grund.
                # Uden denne linje blev den stemplet med antallet af ubesvarede spoergsmaal
                # - en grund der ikke findes for en skriveopgave.
                if must_write:
                    incomplete = True
                    # 18/11-2026: en tom leverance er ikke altid et svigt. Se
                    # `_blokerings_grund` for målingen bag de fem kriterier — og for
                    # hvorfor svaret kun omdøbes, aldrig frikendes.
                    blokering = (_blokerings_grund(
                        kald_log, prompt=prompt, expected_result=expected_result,
                        final_text=final_text) if _blok_flag_paa() else "")
                    stop_reason = (stop_reason or blokering
                                   or "agenten kunne skrive men skrev intet")
                # Nudgen er givet, og leverancen kan STADIG ikke accepteres. Grunden baeres
                # med ud, saa kalderen kan se HVAD der manglede — ikke bare at noget gjorde.
                if gap:
                    incomplete = True
                    stop_reason = stop_reason or gap
                # 26/10-2026: ubesvarede nummererede spoergsmaal er et MAALELIGT faktum, ikke
                # en vurdering af teksten. Staar der stadig huller efter nudgen, er leverancen
                # ufuldstaendig — ogsaa for en laese-agent, og ogsaa naar teksten lyder faerdig.
                if unanswered and not must_write:
                    incomplete = True
                    unanswered_total = unanswered
                    # 26/10-2026 (nat): nudgen er brugt, men spoergsmaalene staar stadig aabne.
                    # Loekken maa ikke gaa hjem her — den skal give agenten ÉT afsluttende kald
                    # UDEN vaerktoejer, hvor den svarer paa alle spoergsmaal ud fra det den
                    # allerede har fundet. Maalt paa `asg-b0e20bf925564962`: tre vaerktoejskald,
                    # derefter "Lad mig se de resterende properties" — stoffet var der, ordren
                    # manglede. En agent der HAR svaret skal ikke doemmes for et spoergsmaal den
                    # aldrig fik lov at besvare.
                    if not forced_answers and not error_str and not would_exceed_before_call():
                        forced_answers = True
                        try:
                            messages.append({"role": "assistant", "content": final_text})
                            messages.append({"role": "user", "content": _answers_directive(unanswered)})
                            svar = io.model(messages=messages, tools=[], requires_tools=False,
                                            provider=provider, model=model)
                            total_input += int(svar.get("input_tokens") or 0)
                            total_output += int(svar.get("output_tokens") or 0)
                            total_cost += float(svar.get("cost_usd") or 0.0)
                            svar_text = str(svar.get("text") or "").strip()
                            if svar_text:
                                final_text = svar_text
                                # Svaret er NYT: antallet skal maales paa det, ikke paa runden foer.
                                unanswered_total, unanswered_ord = _unanswered_detail(
                                    prompt, final_text)
                                incomplete = bool(unanswered_total)
                                stop_reason = (
                                    f"{unanswered_total} {unanswered_ord} "
                                    "efter afsluttende svar" if unanswered_total else "")
                        except Exception:
                            logger.warning(
                                "afsluttende svar fejlede - beholder teksten fra sidste runde",
                                exc_info=True)
                break
            messages.append({"role": "assistant", "content": final_text, "tool_calls": tool_calls})
            if run_calls(tool_calls, tool_calls):
                return _outcome(final_text, total_input, total_output, total_cost, total_tool_calls, rounds,
                                error_str, t0, parked, incomplete=incomplete, stop_reason=stop_reason)
    except Exception as exc:                      # model-/loekkefejl - aldrig en falsk succes
        error_str = str(exc)[:400]

    # Rundebudgettet opbrugt midt i vaerktoejsbrug: ÉT afsluttende kald UDEN vaerktoejer, saa
    # agenten giver et brugbart svar. Afgraenset; en fejl her degraderer til teksten foer.
    if (not error_str and rounds >= max_rounds and tool_calls
            and not would_exceed_before_call()):
        try:
            messages.append({"role": "user", "content": synthesis_directive})
            synth = io.model(messages=messages, tools=[], requires_tools=False,
                             provider=provider, model=model)
            total_input += int(synth.get("input_tokens") or 0)
            total_output += int(synth.get("output_tokens") or 0)
            total_cost += float(synth.get("cost_usd") or 0.0)
            synth_text = str(synth.get("text") or "").strip()
            if synth_text:
                final_text = synth_text
                # Syntesen er et NYT svar: antallet af ubesvarede spoergsmaal skal maales paa
                # det, ikke paa runden foer.
                unanswered_total, unanswered_ord = _unanswered_detail(prompt, final_text)
            else:
                # Ingen syntese = agenten blev afbrudt midt i arbejdet. Det er et faktum.
                incomplete = True
                stop_reason = stop_reason or f"rundebudgettet løb ud efter {rounds} runder"
        except Exception:
            logger.warning("afsluttende syntese fejlede - beholder teksten fra sidste runde", exc_info=True)
            incomplete = True
            stop_reason = stop_reason or f"rundebudgettet løb ud efter {rounds} runder"

    if unanswered_total:
        incomplete = True
        # 16/11-2026: grunden skal baeres med ud, ikke kun faktum. Uden denne linje stod
        # `incomplete` uden `stop_reason` naar den afsluttende svar-runde fejlede — og
        # kalderen kunne se AT noget manglede, men ikke HVAD. Det var den ene gren der
        # slap igennem efter at laengdetaersklen blev fjernet: et bullet-svar der daekker
        # 1 af 2 spoergsmaal blev maalt korrekt (unanswered=2) men uden en grund.
        stop_reason = stop_reason or (
            f"{unanswered_total} {unanswered_ord or 'spørgsmål uden dækning'}")

    # 22/11-2026: den FEMTE indgang — og den foerste der ikke er runtime-maalt. De fire
    # andre (must_write, loefte, kontrakt, nummererede spoergsmaal) kan alle ramme forbi
    # en LAESE-agent paa en opgave uden tal: der er intet at maale paa, saa markeringen
    # blev aldrig skrevet og `decline_error` aldrig spurgt. Maalt paa
    # `run-3d7235b3553245c5`: agenten skrev «Ingen af mine vaerktoejer kan afvikle
    # `systemctl status …`» og blev meldt `completed` med tom fejlkode.
    #
    # Erklaeringen er STRUKTUREL — et fast format agenten selv udfylder
    # (`_AGENT_COVERAGE_RULE`) — ikke en soegning i dens prosa. Den maales paa den
    # ENDELIGE tekst, efter den afsluttende svar-runde, saa et svar der retter op
    # ikke bliver doemt paa teksten foer det. `set()` er «erklaerede at den ikke
    # besvarede noget»; `None` er «skrev ingen linje» og doemmer intet.
    if _declared_coverage(final_text) == set():
        incomplete = True
        stop_reason = (stop_reason
                       or "agenten erklærede selv at den ikke leverede noget")

    return _outcome(final_text, total_input, total_output, total_cost, total_tool_calls, rounds, error_str, t0,
                    None, incomplete=incomplete, unanswered=unanswered_total,
                    unanswered_ord=unanswered_ord, stop_reason=stop_reason)


def _outcome(final_text: str, total_input: int, total_output: int, total_cost: float, total_tool_calls: int,
             rounds: int, error_str: str, t0: float, parked: dict[str, Any] | None,
             incomplete: bool = False, unanswered: int = 0, unanswered_ord: str = "",
             stop_reason: str = "") -> dict[str, Any]:
    out = {"final_text": final_text, "total_input": total_input, "total_output": total_output,
           "total_cost": total_cost, "total_tool_calls": total_tool_calls, "rounds": rounds,
           "error_str": error_str, "duration_ms": int((time.monotonic() - t0) * 1000)}
    if parked is not None:
        out["parked"] = parked
    if incomplete:
        out["incomplete"] = True
    if unanswered:
        out["unanswered"] = int(unanswered)
    if unanswered_ord:
        out["unanswered_ord"] = str(unanswered_ord)
    if stop_reason:
        out["stop_reason"] = str(stop_reason)
    return out
