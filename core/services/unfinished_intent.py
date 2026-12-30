"""Unfinished-intent detector for visible-run output.

Bug 2026-05-17 (Bjørn observation): Jarvis svarer ofte "lad mig først se..."
eller "jeg skal lige..." og stopper. Hans runtime auto-terminerer turen ved
det naturlige pause-punkt selv om opgaven ikke er færdig. Bjørn må pinge
"ja?" eller "og?" før han fortsætter.

Detector scanner output for pause-patterns. Hvis match → caller kan
trigge en continuation autonomous-run der vækker Jarvis igen med
kontekst om at fortsætte hvor han slap.

Konservativ filosofi: false-negatives er bedre end false-positives.
En savnet continuation = Bjørn må pinge én gang. En unødig continuation
= Jarvis svarer igen uden grund. Vi vælger den første fejlretning.

Konsolideret 2026-05-17 efter parallel-build-incident: Jarvis havde
bygget en parallel implementation inline i visible_runs.py med bedre
regex (`.*?` mellem keywords for at fange "lad mig SELV se") + cooldown
+ min-text-len guard. Det er nu fusioneret hertil.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from threading import Lock


@dataclass(frozen=True)
class UnfinishedIntent:
    """Resultat af detector: hvilken pattern matched."""
    pattern: str
    matched_text: str


# Patterns der signalerer "jeg er ved at gå i gang, men har ikke gjort det".
# Bredt regex-design: `.*?` mellem keywords så "lad mig SELV se" matcher
# (insight fra Jarvis' parallel implementation 2026-05-17).
#
# Tail-window guard (se _TAIL_WINDOW_CHARS): vi scanner kun sidste 250 tegn
# så et "lad mig se" tidligt i et langt svar ikke triggerer hvis han
# allerede fulgte op.
_TAIL_WINDOW_CHARS = 250
# 50 tegn er tærsklen — Bjørn observerede live 2026-05-17 at Jarvis
# stoppede med "Hold — lad mig selv se hvad der ligger, så vi ikke
# bygger parallelt igen." (73 tegn). Tidligere tærskel på 80 missede den.
_MIN_TEXT_LEN = 50

_LAD_MIG_RE = re.compile(
    r"\blad\s+mig\b.{0,40}?\b(først|se\b|tjekke|undersøge|prøve\b|kigge\b|finde\b|hente\b|starte\b)",
    re.IGNORECASE | re.DOTALL,
)

_JEG_SKAL_RE = re.compile(
    r"\bjeg\s+skal\b.{0,40}?\b(først|lige\b|prøve\b|tjekke|undersøge|finde\b|kigge\b)",
    re.IGNORECASE | re.DOTALL,
)

_FOERST_SKAL_RE = re.compile(
    r"\bførst\s+(?:skal\s+jeg|lad\s+mig|må\s+jeg)\b",
    re.IGNORECASE,
)

# Future-tense action-promises uden faktisk handling.
# 2026-06-11 (Bjørn frustration crisis): Jarvis sagde "Jeg fikser med
# et rent sed-kald nu" + "Efter kaldet verificerer jeg øjeblikkeligt"
# — og afsluttede sit run UDEN at kalde et eneste værktøj. DeepSeek
# har vane med at love handling og afslutte runden, så next-action
# kommer aldrig. Matches "Jeg [verb] X nu" → trigger continuation der
# vækker ham med "du sagde du ville X — gør det nu i stedet for at
# tale om det".
# Arbejdsrunder adskilles af en tom linje. Et tidsord i et nyt afsnit
# må ikke gøre en afsluttet status fra en tidligere runde til et løfte.
_FUTURE_ACTION_PROMISE_RE = re.compile(
    r"\bjeg\s+(?:fikser|fixer|retter|laver|kører|skriver|opretter|sletter|"
    r"ændrer|opdaterer|tilføjer|implementerer|bygger|kalder|sender|"
    r"committer|pusher|verificerer|tjekker|tester|starter|genstarter|"
    r"deployer|redigerer|patcher|prøver)\b"
    r"(?:(?![.!?][ \t]*\r?\n[ \t]*\r?\n).){0,80}?\b(?:nu|straks|"
    r"øjeblikkeligt|med\s+det\s+samme|lige\s+nu|"
    r"lige(?!\s*(?:så|meget|sådan)\b)|først|i\s+et\s+sekund|"
    r"i\s+et\s+øjeblik|et\s+sekund|et\s+øjeblik)\b",
    re.IGNORECASE | re.DOTALL,
)

# Approval-style spørgsmål til user EFTER user allerede har givet go-ahead.
# Vi kan ikke vide om user sagde ja først — men hvis Jarvis ender sin
# besked med "vil du have...?" eller "skal jeg...?" så er han i pause-state.
# (Insight fra Jarvis' parallel-build.)
_APPROVAL_QUESTION_RE = re.compile(
    r"\b(vil\s+du|skal\s+jeg|må\s+jeg)\b.{10,120}\?",
    re.IGNORECASE | re.DOTALL,
)

# 16. jun 2026 (Bjørn lie-crisis): bare-bones start-løfter UDEN tidsord, ofte korte
# ("Jeg går i gang!", "Jeg gør det."). De rammer under _MIN_TEXT_LEN og slap derfor
# igennem _FUTURE_ACTION_PROMISE_RE. Tjekkes nu SEPARAT og LÆNGDE-uafhængigt — de er
# høj-signal løfte-fraser. Negation ("jeg gør det ikke") ekskluderes.
_PROMISE_PHRASE_RE = re.compile(
    r"\bjeg\s+(?:går\s+i\s+gang|gør\s+det|er\s+i\s+gang\s+med|sætter\s+i\s+gang|"
    r"kaster\s+mig\s+(?:over|ud\s+i)|tager\s+fat|går\s+straks\s+i\s+gang)\b",
    re.IGNORECASE,
)
_PROMISE_NEGATION_RE = re.compile(
    r"\bjeg\s+(?:går\s+i\s+gang|gør\s+det)\s+ikke\b", re.IGNORECASE,
)

# Cliffhanger-endings: tekst der slutter med "..." eller ":" antyder
# at Jarvis var ved at fortsætte men stoppede.
_CLIFFHANGER_ELLIPSIS_RE = re.compile(r"[.…]{2,}\s*$")
_CLIFFHANGER_COLON_RE = re.compile(r":\s*$")

# Handoff-endings (2026-08-15, Bjørn): en AFSLUTTENDE høflig frase der giver kontrollen
# tilbage til brugeren ("så sig til", "lad mig vide", "giv besked") = Jarvis venter
# bevidst på svar — ligesom et afsluttende "?". UDEN denne misfyrede detektoren på
# "jeg skal kigge" i "…hvis der er andet, jeg skal kigge på, så sig til." og spawnede
# en continuation der fabrikerede en cache-check. Matcher kun NÆR slutningen (valgfri
# kort "hvis …"-hale + trailing tegn/emoji), så en handoff midt i teksten ikke tæller.
_HANDOFF_TAIL_RE = re.compile(
    r"\b(?:"
    r"(?:så\s+)?sig\s+(?:endelig\s+|bare\s+|blot\s+|gerne\s+)?til"
    r"|lad\s+mig\s+(?:det\s+)?vide"
    r"|giv\s+(?:mig\s+)?(?:endelig\s+)?besked"
    r"|du\s+ved\s+hvor\s+(?:jeg\s+er|du\s+har\s+mig)"
    r")\b"
    # 10/11-2026: her stod et krav om at frasen skulle stå HELT til sidst
    # (`[^.?!]{0,60}[\W_]*$`). Målt: «Lad mig vide, hvis du vil have mig til at
    # tjekke noget mere i morgen.» slap derfor igennem som et løfte — både i
    # continuation og i registreringen — fordi et komma efter frasen brød
    # matchningen. En handoff er en handoff uanset om der følger en bisætning.
    # Vi tillader nu et komma og en kort hale, men stadig ikke en ny sætning:
    # et «?» eller «.» efter frasen betyder at sætningen er afsluttet, og så
    # gælder spørgsmåls-guarden i stedet.
    r"(?:\s*,\s*[^.?!]{0,80}|\s+(?:hvis|hvad|hvornår|når|om)\b[^.?!]{0,60})?"
    r"[\W_]*$",
    re.IGNORECASE | re.UNICODE,
)

# Bruger-handlings-handoff (14/11-2026, målt falsk positiv): Jarvis sluttede
# med «intet tag — du ser PWA'en først», men et tidligere «jeg skriver ... nu»
# lå stadig i tail-vinduet. Det tidligere løfte startede derfor et autonomt run,
# selv om den sidste sætning udtrykkeligt gav næste handling til Bjørn.
#
# Kun den afsluttende sætning matches. En handoff tidligere i teksten må ikke
# blokere et efterfølgende, ægte «jeg retter X nu»-løfte.
_BRUGER_HANDLING_TAIL_RE = re.compile(
    r"(?:^|[.!?]\s+|\n+)[^.?!]{0,160}\b(?:"
    r"venter\s+(?:nu\s+)?på\s+dig"
    r"|du\s+[^.?!]{0,80}?\bførst\b"
    r"|er\s+(?:din|dit)\s+at\s+(?:afgøre|beslutte|godkende|vurdere|"
    r"teste|se|prøve|kigge)\b"
    r")[^.?!]*[.!?…]*\s*$",
    re.IGNORECASE | re.UNICODE,
)


def _tail(text: str, n: int = _TAIL_WINDOW_CHARS) -> str:
    """Returner sidste ~n tegn af teksten."""
    if len(text) <= n:
        return text
    return text[-n:]


# ── Negations-guard (1/10-2026, målt falsk positiv) ────────────────────────
# «…går den direkte UDEN AT jeg skal lede efter entity-ID'et først» blev læst
# som et løfte om at lede — sætningen betød det modsatte. Konsekvensen var
# målbar: et autonomt run på `ollama/glm-5.2:cloud` startede 24 s efter turen
# og skrev et ANDET svar til Bjørn i samme chat (besked 157649, 1/10-2026).
#
# Samme fejlklasse som handoff-guarden (15/8-2026): en UNDERORDNET
# «jeg skal»-sætning er ikke en pause. Handoff-guarden fanger den kun når
# teksten SLUTTER med «så sig til»; min sluttede med «først.».
#
# Guarden dækker kun de utvetydige negationer. «for at» og «før jeg» er
# bevidst udeladt — de kan også indlede et ægte løfte, og et tabt ægte
# træf er den fejl retningen her foretrækker (se modulets filosofi).
_NEGATION_BEFORE_RE = re.compile(
    r"(?:\buden\s+at|\bi\s+stedet\s+for\s+at)\s*$",
    re.IGNORECASE,
)


def _er_negeret(tail: str, m: re.Match) -> bool:
    """True hvis pausenøgleordet er indledt af en negation («uden at …»)."""
    return bool(_NEGATION_BEFORE_RE.search(tail[: m.start()]))


# ── Sætnings-guard (19/10-2026, målt: 3 af 8 træf var falske) ──────────────
# De tre falske havde hver sin form, men fælles fejlklasse: reglen læste et
# SÆTNINGSFRAGMENT uden at se sætningens type eller polaritet.
#
#   19/10 «…og jeg skal lige lukke min egen fejl ordentligt:» — midt i en
#         sætning der LUKKER en fejl, ikke åbner en opgave.
#   18/10 «…eller skal vi først finde ud af…?» — et spørgsmål til Bjørn.
#   11/10 «Jeg skriver ikke noget nu.» — en negation af det regex'et læste
#         som et løfte.
#
# Guarden ser derfor på den sætning matchet står i. Er der en negation i
# samme sætning, eller er sætningen spørgende, er der ingen pause.
# Konservativ retning (modulets filosofi): et tabt ægte træf koster ét ping
# fra Bjørn; et falsk træf starter et autonomt run der svarer i hans navn.
_SÆTNING_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")

# 26/11-2026: 3 af de 5 bevarede continuation-træf var falske. Et match i en
# tidligere sætning må kun overleve, når den afsluttende sætning selv lover en
# handling; ellers har modellen allerede skrevet videre og lukket svaret.
_AABEN_SLUTSÆTNING_RE = re.compile(
    r"(?:\b(?:jeg|vi)\s+(?:skal|vil|må|kan|fortsætter|starter|begynder|"
    r"tjekker|tester|finder|retter|lukker|afslutter|gør|tager|går)\b"
    r"|^\s*(?:bagefter|derefter|så)\b[^.!?]{0,80}\b(?:jeg|vi)\b)",
    re.IGNORECASE,
)

# «hvor jeg skal kigge» og «at jeg skal finde» beskriver en placering eller
# erkendelse inde i en bisætning; de er ikke et førstepersonsløfte.
_BISÆTNING_FØR_JEG_SKAL_RE = re.compile(
    r"\b(?:at|hvor|hvis|når|som|om|fordi|mens)\b[^.!?;,:]{0,40}$",
    re.IGNORECASE,
)

# Negation i samme sætning. Dækker «ikke», «aldrig», «ingen», «uden» og
# sammentrækninger som «ikk'». Bevidst bred: en falsk negation koster kun
# ét tabt træf, mens en overset negation koster et autonomt run.
_SÆTNING_NEGATION_RE = re.compile(
    r"\b(?:ikke|aldrig|ingen|intet|uden|hverken|ikk)\b",
    re.IGNORECASE,
)

# Spørgende led i samme sætning. «eller skal vi først» er et spørgsmål selv
# uden «?» fordi det er en alternativ-tilbud til brugeren.
# Kun utvetydige spørgsmål. «skal jeg» er BEVIDST udeladt: «Først skal jeg
# dog hente seneste version» er en konstatering, ikke et spørgsmål — og den
# er et ægte træf (målt 19/10-2026, kostede en rød test).
_SÆTNING_SPOERGSMAAL_RE = re.compile(
    r"(?:\?|\b(?:eller\s+skal\s+(?:vi|jeg)|vil\s+du\b|"
    r"kunne\s+du\s+tænke|hvad\s+(?:siger|synes)\s+du))",
    re.IGNORECASE,
)

# Registrerings-variant (side-02afb491ea, 10/11-2026). Målt: et jeg-form-løfte
# med et afsluttende «?» — «Jeg tjekker lige at nøglerne er væk … citerer?» —
# blev hverken registreret eller fanget, fordi _SÆTNING_SPOERGSMAAL_RE blokerer
# på ETHVERT «?».
#
# FØRSTE FORSØG VAR FOR LØST (målt 10/11-2026 af reviewer, verificeret af mig):
# jeg krævede BÅDE et tilbuds-ord OG et «?», hvilket lod «Er det ok at jeg
# genstarter serveren nu?» og «Giver det mening at jeg tester det nu?» blive
# registreret som løfter. Ledger-prompten siger «Hvis nej, så GØR det nu», så
# et ubesvaret spørgsmål blev til en ordre om at handle — 23/6-fejlen ad en ny vej.
#
# Retningen er derfor den modsatte: ved registrering blokerer et «?» STADIG,
# men kun når sætningen ikke er en jeg-form-handling i indikativ. Et retorisk
# «?» i «Jeg tjekker lige … citerer?» er en konstatering med et løftet
# spørgsmålstegn; et spørgsmål der INDledes af et spørgeord eller et
# modal-verbum er et tilbud til brugeren og skal blokere.
_SPOERGE_INDLEDNING_RE = re.compile(
    r"^\s*(?:er|kan|kunne|vil|ville|skal|skulle|må|måtte|bør|burde|"
    r"har|havde|hvad|hvordan|hvor|hvornår|hvorfor|hvilken|hvilket|hvilke|"
    r"giver|gælder|tænker|synes|siger|ønsker|foretrækker)\b",
    re.IGNORECASE,
)
# Spørgende led MIDT i sætningen («Jeg tjekker lige tabellen nu, hvad siger du
# om det?»). Målt 10/11-2026: uden dette slap et reelt spørgsmål til Bjørn
# igennem som et løfte, fordi sætningen INDledes af «Jeg». Leddet er kun
# spørgende når sætningen også slutter med «?» — ellers er «hvad jeg synes»
# en bisætning, ikke et spørgsmål.
_SPOERGE_LED_RE = re.compile(
    r"\b(?:hvad\s+(?:siger|synes|tænker|mener|foretrækker)\s+du|"
    r"vil\s+du|skal\s+(?:jeg|vi)|må\s+jeg|kunne\s+du\s+tænke|"
    r"er\s+det\s+ok|giver\s+det\s+mening|hvordan\s+ser\s+du)\b",
    re.IGNORECASE,
)
# Et jeg-form-løfte står i indikativ: «Jeg tjekker …», «Jeg skal …», «Lad mig …».
_JEG_FORM_RE = re.compile(
    r"^\s*(?:jeg\s+\w+|lad\s+mig\b)", re.IGNORECASE,
)

# Hvilke detektor-patterns der er et LØFTE om en handling (og derfor hører i
# promise-ledgeren). ``cliffhanger`` er bevidst udeladt: en tekst der slutter
# med «…» eller «:» er en uafsluttet tanke, ikke et udsagn om hvad Jarvis vil
# gøre — at registrere den som løfte ville gøre ledgeren til støj.
# (side-02afb491ea, 10/11-2026: filteret krævede tidligere KUN
# ``future_action_promise``, så «Jeg skal lige tjekke X» — et klart løfte —
# faldt ud fordi detekteren klassificerer den som ``jeg_skal``.)
_LOFTE_PATTERNS = frozenset({
    "future_action_promise",
    "jeg_skal",
    "lad_mig",
    "foerst_skal",
})

# Lukke-verber (19/10-2026): «jeg skal lige LUKKE min egen fejl ordentligt»
# er ikke en opgave der åbnes — det er en sætning der AFSLUTTER noget. Samme
# familie som negationen: ordet «skal» bærer ikke et løfte når verbet efter
# det lukker i stedet for at åbne.
_LUKKE_VERBUM_RE = re.compile(
    r"\bjeg\s+skal\s+(?:lige\s+)?(?:lukke|afslutte|runde\s+af|sige|"
    r"bekræfte|konstatere|indrømme|erkende|gentage|understrege)\b",
    re.IGNORECASE,
)


def _sætning_omkring(tail: str, m: re.Match) -> tuple[str, int]:
    """Returner (sætning, startindeks) for sætningen matchet står i."""
    start = 0
    for s in _SÆTNING_SPLIT_RE.finditer(tail, 0, m.start()):
        start = s.end()
    end = len(tail)
    for s in _SÆTNING_SPLIT_RE.finditer(tail, m.end()):
        end = s.start()
        break
    return tail[start:end], start


def _er_jeg_skal_beskrivelse_eller_afsluttet(tail: str, m: re.Match) -> bool:
    """True når ``jeg skal`` beskriver noget eller efterfølges af en lukning."""
    sætning, start = _sætning_omkring(tail, m)
    før_match = sætning[: max(0, m.start() - start)]
    sidste_led = re.split(r"[,;]", før_match)[-1]
    if _BISÆTNING_FØR_JEG_SKAL_RE.search(sidste_led):
        return True

    næste_sætning = _SÆTNING_SPLIT_RE.search(tail, m.end())
    if næste_sætning is None:
        return False
    hale = tail[næste_sætning.end():].strip()
    if not hale:
        return False

    sidste_start = 0
    for skel in _SÆTNING_SPLIT_RE.finditer(hale):
        sidste_start = skel.end()
    slutsætning = hale[sidste_start:].strip()
    return not _AABEN_SLUTSÆTNING_RE.search(slutsætning)


def _er_sætningsblokeret(
    tail: str, m: re.Match, *, registrering: bool = False,
) -> bool:
    """True hvis sætningen omkring matchet er negeret eller spørgende.

    To målte forfinelser (19/10-2026, efter første forsøg slog 4 ægte træf ihjel):

    1. Negationen tæller KUN når den står FØR matchet i samme sætning.
       «…så jeg ikke kun måler én kilde» negerer bisætningen efter løftet,
       ikke løftet selv. En negation EFTER matchet er en anden påstand.
    2. Spørgende led tæller kun når sætningen ER et spørgsmål — dvs. slutter
       med «?» eller indledes af et spørgeord. «Vil du have jeg tjekker X?» er
       et tilbud til brugeren, men det er stadig et spørgsmål han skal svare
       på, så det blokerer. «…eller skal vi først» blokerer af samme grund.
    """
    sætning, start = _sætning_omkring(tail, m)
    før_match = sætning[: max(0, m.start() - start)]
    efter_match = sætning[max(0, m.end() - start):]

    # Negation der styrer matchet. To positioner tæller:
    #  - FØR matchet, men kun i samme ledsætning (efter sidste komma/og).
    #    «…og hvert værktøjskald jeg laver nu…» har «ikke dit» i en ANDEN
    #    ledsætning — det negerer ikke løftet.
    #  - DIREKTE EFTER matchet: «Jeg skriver ikke noget nu» — her står
    #    negationen inde i selve løfte-frasen og vender den.
    sidste_led = re.split(r",|\bog\b|\bmen\b|;", før_match)[-1]
    if _SÆTNING_NEGATION_RE.search(sidste_led):
        return True
    # Negationen kan ligge INDE i matchet: «Jeg skriver ikke noget nu» rammer
    # hele frasen, så der står intet negerende tilbage uden for den.
    if _SÆTNING_NEGATION_RE.search(m.group(0)):
        return True
    if _SÆTNING_NEGATION_RE.match(efter_match.strip()):
        return True

    # Spørgende sætning. To varianter, fordi de to gater har forskellig pris:
    #
    # * continuation: ethvert «?» eller spørgende led blokerer. Et autonomt run
    #   der fabrikerer samtykke er skadeligt (23/6-incidenten).
    # * registrering: et «?» blokerer KUN når sætningen ikke er en
    #   jeg-form-handling i indikativ. Målt 10/11-2026: «Jeg tjekker lige …
    #   citerer?» er en konstatering med et løftet spørgsmålstegn og skal
    #   registreres, mens «Er det ok at jeg genstarter nu?» er et ubesvaret
    #   tilbud og IKKE må blive en ordre i næste prompt.
    if registrering:
        if "?" in sætning:
            if _SPOERGE_INDLEDNING_RE.search(sætning):
                return True
            # Spørge-leddet blokerer kun når det står FØR løftet. Målt
            # 10/11-2026: «Jeg tjekker lige tabellen nu, hvad siger du om
            # det?» er et LØFTE i indikativ med et tillægsspørgsmål — at
            # spørge hvad Bjørn synes ophæver ikke at jeg tjekker. Stod
            # leddet først («Er det ok at jeg …?»), er sætningen et tilbud
            # og skal blokere; det fanges af indlednings-grenen ovenfor og
            # af denne positions-sammenligning.
            led = _SPOERGE_LED_RE.search(sætning)
            if led is not None and led.start() < max(0, m.start() - start):
                return True
            if not _JEG_FORM_RE.search(sætning):
                return True
        return False
    if _SÆTNING_SPOERGSMAAL_RE.search(sætning):
        return True
    return False

def detect_unfinished_intent(text: str | None) -> UnfinishedIntent | None:
    """Returner UnfinishedIntent hvis teksten antyder Jarvis stoppede midt
    i en opgave, ellers None.

    Konservativ: pause-keyword patterns matcher kun nær slutningen af
    teksten (sidste ~250 tegn). Hvis Jarvis først sagde "lad mig se"
    og derefter rapporterede resultat, er pattern langt fra slutningen
    og vi triggerer ikke continuation.

    Cliffhanger-endings og approval-questions matcher altid (de er per
    definition i slutningen).
    """
    if not text or not isinstance(text, str):
        return None
    stripped = text.strip()
    if not stripped:
        return None
    intent = _detect_intent_core(stripped)
    if intent is None:
        return None
    # ── Spørgsmåls-guard (2026-06-23, Bjørn) ────────────────────────────────
    # Rodårsag 2 (side-02afb491ea, 13/11-2026): guarden stod tidligere ØVERST i
    # den fælles detektor som blank `return None` og dræbte AL detektion — også
    # registreringen af et udsagt løfte. Den hører til i continuation-gaten:
    # et løfte der bare huskes koster intet; et autonomt run der fabrikerer
    # samtykke er skadeligt. detect_promise_intent springer derfor begge
    # guards over, mens sætnings-guarden (negation/spørgende sætning) gælder
    # for registrering — se _detect_intent_core.
    #
    # Hvis Jarvis AFSLUTTER med et spørgsmål til brugeren, VENTER han bevidst på
    # svar — det er IKKE en "stoppede midt i opgaven"-pause. Auto-continuation her
    # fabrikerer samtykke ("the user already green-lit it. Continue without waiting")
    # og får ham til at HANDLE UDEN LOV: Bjørn spurgte "skal jeg genstarte?", svarede
    # ikke (snakkede med Claude), og Jarvis genstartede SELV — plus gen-skrev specs
    # (dobbelt/tripel de sidste dage). Et afsluttende "?" = kontrollen givet tilbage
    # til brugeren → ALDRIG continuation. (Promise-fraser UDEN spørgsmål fanges stadig.)
    if stripped.rstrip().endswith("?"):
        return None

    # En afsluttende sætning der lægger næste handling hos brugeren er en
    # bevidst tilbageholdenhed, ikke et glemt løfte. Denne guard bor i
    # continuation-detektoren; promise-ledgeren er fortsat uafhængig.
    if _BRUGER_HANDLING_TAIL_RE.search(stripped):
        return None

    # ── Handoff-guard (2026-08-15, Bjørn) ───────────────────────────────────
    # Samme logik som spørgsmåls-guarden: en AFSLUTTENDE handoff-frase ("så sig
    # til", "lad mig vide", "giv besked") giver kontrollen tilbage til brugeren →
    # Jarvis venter bevidst, det er IKKE en pause midt i opgaven. Fanger den høflige
    # afslutnings-familie der ellers misfyrer via "jeg skal"/"lad mig".
    if _HANDOFF_TAIL_RE.search(stripped):
        return None
    return intent


def detect_promise_intent(text: str | None) -> UnfinishedIntent | None:
    """Registrerings-gate (rodårsag 2, side-02afb491ea 10/11-2026).

    Løfte-registrering må ikke afhænge af continuation-guarden: et løfte
    der bare huskes koster intet, mens et autonomt run der fabrikerer
    samtykke på et spørgsmål (23/6-incidenten) er skadeligt. Derfor
    springer denne gate spørgsmåls- og handoff-guarden over.

    Sætnings-guarden gælder stadig, men i sin registrerings-variant: et
    retorisk «?» i en jeg-form-handling dræber ikke længere løftet (målt
    10/11-2026 — «Jeg tjekker lige … citerer?» blev hverken registreret
    eller fanget), mens et egentligt tilbud til brugeren stadig gør
    («Vil du have at jeg tjekker X?» er ikke et løfte).
    """
    if not text or not isinstance(text, str):
        return None
    stripped = text.strip()
    if not stripped:
        return None
    intent = _detect_intent_core(stripped, registrering=True)
    if intent is None or intent.pattern not in _LOFTE_PATTERNS:
        return None
    # Handoff-guard (15/8-2026) gælder OGSÅ her — målt 10/11-2026: uden den
    # registrerede «…hvis der er andet, jeg skal kigge på, så sig til.» som et
    # løfte, fordi registreringen sprang guarden over. En handoff er Jarvis der
    # bevidst giver kontrollen tilbage — ikke en uafsluttet opgave. Guarden
    # matcher kun NÆR slutningen, så et ægte løfte midt i teksten rammes ikke.
    if _HANDOFF_TAIL_RE.search(stripped):
        return None
    return intent


def _detect_intent_core(
    stripped: str, *, registrering: bool = False,
) -> UnfinishedIntent | None:
    """Alle detektor-mønstrene på en allerede strippet tekst — uden
    continuation-guarden (spørgsmål/handoff), som bor i de to gater.

    ``registrering=True`` videresendes til sætnings-guarden og løsner KUN
    spørgsmålstegn-leddet; negation og lukke-verber gælder uændret."""
    if len(stripped) < _MIN_TEXT_LEN:
        # Korte beskeder: fang KUN høj-signal start-løfter der ellers ryger under
        # grænsen ("Jeg går i gang!"). Negation undtaget. Lange beskeder beholder
        # deres eksisterende klassifikation (ingen reordering).
        if _PROMISE_PHRASE_RE.search(stripped) and not _PROMISE_NEGATION_RE.search(stripped):
            m = _PROMISE_PHRASE_RE.search(stripped)
            return UnfinishedIntent(pattern="future_action_promise", matched_text=m.group(0))
        # Tillæg (side-02afb491ea, 13/11-2026): _PROMISE_PHRASE_RE har ingen
        # «tjekker», så korte løfter som «Jeg tjekker det nu.» (19 tegn) fyrer
        # aldrig. Future-promise-mønstret gælder nu også under 50 tegn — med
        # samme sætnings-guard som de lange tekster.
        m = _FUTURE_ACTION_PROMISE_RE.search(stripped)
        if m and not _er_sætningsblokeret(stripped, m, registrering=registrering):
            return UnfinishedIntent(
                pattern="future_action_promise", matched_text=m.group(0),
            )
        return None

    tail = _tail(stripped)

    # 1. "Lad mig først / lad mig se / lad mig selv tjekke ..."
    m = _LAD_MIG_RE.search(tail)
    if m and not _er_negeret(tail, m) and not _er_sætningsblokeret(tail, m, registrering=registrering):
        return UnfinishedIntent(pattern="lad_mig", matched_text=m.group(0))

    # 2. "Jeg skal lige / jeg skal først / jeg skal tjekke ..."
    # Negations-guard 1/10-2026: «uden at jeg skal …» er ikke et løfte.
    m = _JEG_SKAL_RE.search(tail)
    if (
        m
        and not _er_negeret(tail, m)
        and not _er_sætningsblokeret(tail, m, registrering=registrering)
        and not _er_jeg_skal_beskrivelse_eller_afsluttet(tail, m)
        # Lukke-verbum-guard 19/10-2026: «jeg skal lige LUKKE min fejl» er en
        # afslutning, ikke en opgave. Verbet står EFTER matchet («jeg skal
        # lige» + «lukke»), så vi ser på matchet plus dets umiddelbare
        # fortsættelse — ikke på hele tail, som ville dræbe ægte træf.
        and not _LUKKE_VERBUM_RE.search(
            tail[m.start(): m.start() + 60]
        )
    ):
        return UnfinishedIntent(pattern="jeg_skal", matched_text=m.group(0))

    # 3. "Først skal jeg / først lad mig / først må jeg"
    m = _FOERST_SKAL_RE.search(tail)
    if m and not _er_sætningsblokeret(tail, m, registrering=registrering):
        return UnfinishedIntent(pattern="foerst_skal", matched_text=m.group(0))

    # 3b. "Jeg fikser/laver/kører X nu" — future-tense action promise.
    # 2026-06-11 (Bjørn frustration crisis): DeepSeek-vane med at love
    # handling og afslutte runde uden faktisk tool-kald. Auto-continuation
    # vækker ham med "du sagde X — gør det nu".
    m = _FUTURE_ACTION_PROMISE_RE.search(tail)
    if m and not _er_sætningsblokeret(tail, m, registrering=registrering):
        return UnfinishedIntent(
            pattern="future_action_promise", matched_text=m.group(0),
        )

    # 4. Cliffhanger-endings (på hele stripped tekst, ikke kun tail)
    last30 = stripped[-30:].rstrip()
    if _CLIFFHANGER_ELLIPSIS_RE.search(last30):
        return UnfinishedIntent(pattern="cliffhanger", matched_text=last30[-10:])
    if stripped.rstrip().endswith(":"):
        return UnfinishedIntent(pattern="cliffhanger", matched_text=last30[-10:])

    # 5. Approval-style spørgsmål — DEAKTIVERET 2026-06-10 (Claude).
    # Bjørn observerede en tom "JARVIS" boks der dukker op efter hvert svar
    # og forsvinder. Årsag: dette pattern matchede "Vil du have at jeg X?"
    # som er per definition Jarvis der VENTER på user-input. Auto-fortsætte
    # uden go-ahead gav forvirret/tom autonomous-run pr. svar. 5 falske
    # triggers på 2.5 timer i logs. Vi beholder lad_mig/jeg_skal/cliffhanger
    # som er ægte pause-patterns (Jarvis stoppede uden at vente på svar).
    # if stripped.rstrip().endswith("?"):
    #     m = _APPROVAL_QUESTION_RE.search(tail)
    #     if m:
    #         return UnfinishedIntent(pattern="approval_question", matched_text=m.group(0))

    return None


# ── Cooldown-mekanik ──────────────────────────────────────────────────────
# Forhindrer continuation-spam: hvis Jarvis lige har fået en continuation
# i denne session, vent mindst 45s før vi triggerer en ny.
# (Insight fra Jarvis' parallel-build.)

_COOLDOWN_SECONDS = 45.0
_last_trigger: dict[str, float] = {}
_cooldown_lock = Lock()


def is_in_cooldown(session_id: str) -> bool:
    """True hvis session_id har triggered en continuation indenfor cooldown-vinduet."""
    if not session_id:
        return True  # ingen session = kan ikke trigge → behandler som cooldown
    with _cooldown_lock:
        last = _last_trigger.get(session_id, 0.0)
    return (time.time() - last) < _COOLDOWN_SECONDS


def mark_triggered(session_id: str) -> None:
    """Marker at en continuation netop er triggered for session_id."""
    if not session_id:
        return
    with _cooldown_lock:
        _last_trigger[session_id] = time.time()


def reset_cooldown_for_tests() -> None:
    """Test-helper: tøm cooldown-state mellem test cases."""
    with _cooldown_lock:
        _last_trigger.clear()
