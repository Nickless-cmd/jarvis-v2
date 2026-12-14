"""Hollow-promise guard (4. jul) — fang "lovede handling, kaldte intet værktøj".

Set live 4. jul 17:12-17:19: kimi-k2.7-code degenererede til en "anerkend-men-handl-ikke"-
løkke — svarede gang på gang "jeg kører nu 🎯" UDEN at kalde et tool, og runtimen fuldførte
hver tom løfte som en normal tur, så Bjørn måtte sige "du kaldte intet tool.." fire gange.
(deepseek på samme runtime løste opgaven på ét forsøg → proksimal årsag = model-degeneration;
MEN runtimen manglede et værn der fangede den tomme løfte. Dette er værnet.)

Provider-agnostisk: fanger MØNSTERET (løfte-om-imminent-handling + NUL tool-kald hele runnet),
uanset model. Rent + side-effekt-frit → unit-testbart. Integreres i visible_runs ved no-tool-
kald-loop-exit: ét nudge-round ("gør det nu eller sig ærligt hvorfor du ikke kan"), cap 1,
fail-open til normal break ved enhver tvivl/fejl.
"""
from __future__ import annotations

import os
import re

_ENV = "JARVIS_HOLLOW_PROMISE_GUARD"
_STATE_KEY = "hollow_promise_guard_enabled"
_TRUTHY = {"1", "true", "yes", "on"}
_FALSY = {"0", "false", "no", "off"}

HOLLOW_PROMISE_NUDGE = (
    "Dit sidste svar annoncerede en ny handling uden et efterfølgende værktøjskald. "
    "Tidligere værktøjskald i samme run tæller stadig som udført arbejde. "
    "Det du allerede har skrevet står for brugeren: gentag det ikke og omskriv det ikke. "
    "Hvis der faktisk mangler en handling, kald det relevante værktøj og skriv bagefter kun det "
    "der er nyt; ellers afslut uden at gentage arbejdet. Er der intet nyt, så skriv ikke "
    "svaret igen."
)
# (10/12-2026) Før stod her «ellers afslut … og forklar kort hvorfor». Den tvungne runde svarede
# med hele slutsvaret igen — målt: ét svar skrevet tre gange i én tur. Vagten kører EFTER at
# teksten er streamet og svargrænsen sendt, så dens afhjælpning må aldrig være en ny besvarelse.

# Løfte-om-imminent-handling (dansk + engelsk). Bevidst SNÆVERT: selv + handlings-verbum +
# nu-adverbium — ikke passivt/hypotetisk — for at undgå falske positive på normale svar.
_DEFERRED_TEXT_PATTERNS = [
    r"\b(søjle|bid|del)\s+\d+\b[^.]{0,160}\bkommer nu\b",
    r"\bsidste graverunde\s*:",
]

_PROMISE_PATTERNS = [
    r"\bjeg (kører|starter|gør|går i gang med|igangsætter|udfører|fortsætter|tjekker|kigger på|"
    r"retter|fikser|opdaterer|committer|kalder|henter|læser)\b[^.]{0,40}\b(nu|lige nu|med det samme|straks)\b",
    r"\bjeg (kører|starter|gør|udfører|fortsætter)\s+\w+\s+(nu|og gemmer|og committer)\b",
    r"\bjeg (kører|starter|gør|udfører)\s+det\s+nu\b",
    r"\bi gang\b",  # dansk "[jeg er] i gang" = on it (stærkt handlings-løfte)
    r"\b(går i gang|sætter i gang|starter self-review|kører self-review)\b",
    r"\bnu (kører|starter|gør|udfører) jeg\b",
    r"\blad mig (lige )?(køre|starte|hente|tjekke|rette|fikse|committe)\b",
    r"\bet (øjeblik|sekund),? så (kører|henter|tjekker|starter) jeg\b",
    r"\bi'?ll (run|do|start|check|fetch|read|fix|update|call|execute|kick off)\b[^.]{0,40}\b(it|that|this|now|right now)\b",
    r"\b(let me|i'?m going to|i will now|now i'?ll|i'?m about to)\s+(run|start|check|fetch|read|fix|call|execute)\b",
    r"\b(running|starting|kicking off|executing)\s+(it|that|this|the)\b[^.]{0,30}\bnow\b",
    r"\bon it\b|\bright away\b",
    # ── Udvidet 30-08-2026 efter live-fund ──────────────────────────────────────
    # Bjørn: "han bliver cuttet" = turen ender med et HELT svar der annoncerer
    # næste skridt, og stopper. Sproget lignede allerede et løfte, men ramte ved
    # siden af på to måder:
    #   (a) ADVERBIET STÅR FØRST. Han skriver "nu læser jeg X", ikke "jeg læser X
    #       nu" — og mønstret ovenfor kræver verbum FØR adverbium.
    #   (b) VERBET MANGLEDE. "læser"/"skriver" stod ikke i "nu <verb> jeg"-listen.
    # Faktiske haler fra 30-08: "nu læser jeg `_pop_pre_run_state`",
    # "Nu læser jeg `_git_staged_paths`", "før jeg skriver fixet og nye tests".
    r"\bnu (læser|skriver|kører|starter|gør|udfører|tjekker|kigger|retter|fikser|"
    r"opdaterer|committer|kalder|henter|verificerer|implementerer|tilføjer) jeg\b",
    # Fremtidig hensigt UDEN nu-adverbium — "så skriver jeg", "før jeg skriver",
    # "derefter retter jeg". Kræver stadig førsteperson + konkret handlingsverbum,
    # så passive/hypotetiske formuleringer ikke fanges.
    r"\b(så|dernæst|derefter|herefter|bagefter) (læser|skriver|kører|retter|fikser|"
    r"tjekker|opdaterer|committer|henter|implementerer|tilføjer|verificerer) jeg\b",
    r"\b(før|inden) jeg (skriver|kører|retter|fikser|committer|implementerer|tilføjer)\b",
    r"\bjeg (læser|skriver|retter|fikser|implementerer|tilføjer|verificerer)\b[^.]{0,60}"
    r"\b(før|inden) jeg\b",
    # Live 2. sep: svaret annoncerede næste tekstbid uden et tool-call. Et visible
    # run kan ikke spontant sende den bagefter, så det er samme tomme løfteklasse.
    *_DEFERRED_TEXT_PATTERNS,
]
# ── Omskrevet 04-09-2026 efter tredje runde af misser ────────────────────────
# Listen ovenfor opremser ORDSTILLINGER: "jeg læser … nu", "nu læser jeg".
# Dansk tillader flere, og hver gang Bjørn blev ladt i stikken var det en ny:
#   «Den læser jeg nu præcist.»              ← verbum, subjekt, adverbium
#   «Først åbner jeg en session …»           ← adverbial, verbum, subjekt
#   «Lad mig læse resten (linje 350-520).»   ← verbet stod ikke i lad-mig-listen
# At tilføje endnu et mønster ville bare udskyde den fjerde.
#
# Det der ER fælles: FØRSTEPERSON tæt på et KONKRET handlingsverbum. Ordstilling
# er ligegyldig. Én liste over verber, ét nærhedskrav — så holder det for de
# ordstillinger jeg ikke har set endnu.
_ACTION_VERB = (
    r"(?:læs(?:er|e)?|skriv(?:er|e)?|kør(?:er|e)?|åbn(?:er|e)?|find(?:er|e)?|"
    r"tjekk(?:er|e)?|se(?:r)?|kigg(?:er|e)?|gennemgå(?:r|e)?|ret(?:ter|te)?|"
    r"fiks(?:er|e)?|opdater(?:er|e)?|committ?(?:er|e)?|kald(?:er|e)?|hent(?:er|e)?|"
    r"verificer(?:er|e)?|implementer(?:er|e)?|tilføj(?:er|e)?|start(?:er|e)?|"
    r"udfør(?:er|e)?|undersøg(?:er|e)?|analyser(?:er|e)?|bygg(?:er|e)?|test(?:er|e)?|"
    r"bekræft(?:er|e)?|bekraeft(?:er|e)?|gør(?:e)?|sammenhold(?:er|e)?|"
    r"mål(?:er|e)?|deploy(?:er|e)?|push(?:er|e)?|installer(?:er|e)?|genstart(?:er|e)?)"
)
# ── Omvendt default for «lad mig» 05-09-2026, efter fjerde runde af misser ───
# Bjørn, live: fire ture i traek hvor Jarvis annoncerede og stoppede. Vaernet
# fangede to. De to der slap igennem sagde begge «Lad mig BEKRAEFTE …» — og
# `bekraeft` stod ikke i verbelisten. At tilfoeje det ville vaere femte runde af
# samme trae: listen er nu selv flaskehalsen.
#
# «Lad mig <verbum>» ER et loefte om imminent handling i kraft af KONSTRUKTIONEN,
# uanset verbet. De eneste undtagelser er TALEHANDLINGER — «lad mig forklare»,
# «lad mig vaere aerlig» — som fuldfoeres i selve beskeden og derfor ikke kan
# staa tomme. Saa listen vendes: alt fanges undtagen dem.
#
# Det flytter risikoen fra «Bjoern efterlades haengende» (den fejl der faktisk er
# sket fem gange) til «et unoedigt nudge» (et ekstra kald). Den byttehandel er
# bevidst.
_SPEECH_ACT_VERB = (
    r"(?:forklar(?:er|e)?|uddyb(?:er|e)?|opsummer(?:er|e)?|sig(?:er|e)?|"
    r"svar(?:er|e)?|vaere|være|fortael(?:ler)?|fortæl(?:ler|le)?|naevn(?:er|e)?|"
    r"nævn(?:er|e)?|pointer(?:er|e)?|understreg(?:er|e)?|indroemm(?:er|e)?|"
    r"indrømm(?:er|e)?|gaette|gætte|tro(?:r)?|mene|antag(?:er|e)?)"
)

# «jeg» inden for få ord fra verbet — i begge retninger, så ordstillingen er fri.
_FIRST_PERSON_ACTION = [
    re.compile(rf"\bjeg\s+(?:(?!ikke\b)\w+\s+){{0,2}}{_ACTION_VERB}\b", re.IGNORECASE),
    re.compile(rf"\b{_ACTION_VERB}\s+jeg\b", re.IGNORECASE),
    # Konstruktionen baerer loeftet: «lad mig <hvadsomhelst>» — undtagen talehandlinger.
    # «lad me» er ikke en tastefejl fra Bjørn — det er MODELLEN. En svag model
    # skriver ødelagt dansk, og 7/9 slap et løfte igennem netop dér: «Lad me
    # starte med at se hvad mobilens API-lag faktisk kan kalde.» Værnet skal
    # ikke kræve korrekt dansk af en model der er ved at fejle.
    re.compile(rf"\blad\s+m(?:ig|e)\s+(?:lige\s+)?(?!{_SPEECH_ACT_VERB}\b)\w+", re.IGNORECASE),
]

_PROMISE_RE = [re.compile(p, re.IGNORECASE) for p in _PROMISE_PATTERNS]
_DEFERRED_TEXT_RE = [re.compile(p, re.IGNORECASE) for p in _DEFERRED_TEXT_PATTERNS]

# Billig negativ-guard: slutter svaret på et spørgsmål → afventer brugeren (ikke tom løfte).
_QUESTION_TAIL = re.compile(r"[?]\s*$")
_COMPLETED_TAIL = re.compile(
    r"\b(?:er|blev|har)\s+(?:udført|gjort|rettet|løst|færdig|committet|pushet|testet)\b"
    r"|\b(?:intet|ikke)\b[^.]{0,80}\bmere\b",
    re.IGNORECASE,
)


def _last_sentence(text: str) -> str:
    """Sidste hele sætning. Løftet står dér — det er dét man efterlades med."""
    parts = [p for p in re.split(r"(?<=[.!?])\s+", text.strip()) if p.strip()]
    return parts[-1] if parts else text.strip()


_NEGATOR = re.compile(r"\b(?:ikke|aldrig|ingen|intet)\b", re.IGNORECASE)


def _first_person_promise(tail: str) -> bool:
    """Første-persons-mønsteret, men et NÆGTET udsagn er ikke et løfte.

    «Jeg kalder den ikke grøn, før den er faldet til bunds» er en afvisning, ikke en annoncering —
    men ``jeg kalder`` matcher verbet, og nægtelsen står EFTER det (lookaheadet ``(?!ikke)`` ser
    kun foran). Målt på CT105 26/11-10/12: 45 af 204 træf på dette mønster var nægtede eller
    betingede («jeg kalder det ikke virkende før det er målt», «gør jeg det på dit ord — ikke på
    eget initiativ»). Hvert falsk træf tvang en værktøjsrunde (tool_choice=required), og
    modellen skrev så sit slutsvar igen. 10/12 blev ét svar skrevet tre gange på den måde.
    Nægtelsen skal stå i samme sætning, tæt på verbet.
    """
    for rx in _FIRST_PERSON_ACTION:
        for match in rx.finditer(tail):
            window = re.split(r"[.!?]", tail[match.end():match.end() + 45], maxsplit=1)[0]
            if not _NEGATOR.search(window):
                return True
    return False


def is_promise_of_action(text: str) -> bool:
    """True hvis `text` lover at assistenten tager en handling imminent. Self-safe."""
    try:
        if not text:
            return False
        t = text.strip()
        if not t:
            return False
        if _QUESTION_TAIL.search(t):     # spørgsmål-hale = afventer bruger, ikke løfte
            return False
        tail = _last_sentence(t)
        # Et tidligere løfte er ikke stadig åbent, når den sidste sætning
        # beskriver afsluttet arbejde. Bevar dog et NYT løfte i selve halen.
        if (_COMPLETED_TAIL.search(tail)
                and not any(rx.search(tail) for rx in _PROMISE_RE)
                and not _first_person_promise(tail)):
            return False
        if any(rx.search(t) for rx in _PROMISE_RE):
            return True
        # Kun den SIDSTE sætning tæller. Et svar der undervejs siger «jeg
        # læste filen» er ikke et løfte — det er en beretning. Løftet står til
        # sidst, som dét man efterlades med.
        #
        # 7/9 blev det prøvet af: et svar hvor løftet stod i FØRSTE sætning
        # slap igennem. Fristelsen var at læse hele teksten for korte svar —
        # men «Jeg kigger på filen … alle tre er rettet» er også kort, og dét
        # ER en beretning. Reglen blev stående; det var den ØDELAGTE dansk i
        # sidste sætning der lukkede hullet (se `lad m(ig|e)` ovenfor).
        return _first_person_promise(tail)
    except Exception:
        return False


def is_deferred_text_promise(text: str) -> bool:
    """True for a promise to emit another prose section after this run ends."""
    try:
        t = (text or "").strip()
        return bool(t) and not _QUESTION_TAIL.search(t) and any(
            rx.search(t) for rx in _DEFERRED_TEXT_RE
        )
    except Exception:
        return False


def is_hollow_promise(
    final_text: str,
    total_tool_calls: int,
    user_message: str = "",
    nudged_already: bool = False,
    last_round_tool_calls: int | None = None,
) -> bool:
    """Tom løfte = lovede handling + NUL tool-kald i SIDSTE runde + ikke allerede nudget.

    Konservativ: enhver tvivl → False (→ nuværende adfærd). `user_message` accepteres til
    fremtidig request-intent-gating men KRÆVES ikke (løfte+nul-tool er allerede stærkt +
    provider-agnostisk). Self-safe."""
    try:
        if nudged_already:
            return False
        # 30-08-2026: FØR kiggede vi paa hele runnet — "et tool koerte nogensinde
        # → ikke tomt". Det gjorde vaernet strukturelt blindt for Bjoerns faktiske
        # fejl: Jarvis kalder 15 vaerktoejer, opsummerer, annoncerer naeste skridt
        # og stopper. Summen er saa aldrig 0, og vaernet sagde nej med det samme.
        # Det RELEVANTE er om han kaldte et vaerktoej i den SIDSTE runde — altsaa
        # om han handlede paa det han lige lovede. Falder tilbage til hele runnet
        # naar kalderen ikke oplyser sidste runde (bagudkompatibelt).
        _calls = total_tool_calls if last_round_tool_calls is None else last_round_tool_calls
        if int(_calls) != 0:                 # et tool KOERTE i sidste runde → ikke tomt
            return False
        if not final_text or not final_text.strip():
            return False                     # tomt håndteres af empty-completion-vagten
        return is_promise_of_action(final_text)
    except Exception:
        return False


def hollow_promise_guard_enabled() -> bool:
    """Default TRUE (Bjørn bad om værnet 4. jul). Env `JARVIS_HOLLOW_PROMISE_GUARD` vinder;
    ellers runtime-state `hollow_promise_guard_enabled`. Fail-safe: tvivl → True (værnet aktivt).
    Bemærk: selve guard-BLOKKEN i visible_runs er try/except → fail-open til normal break, så
    'on' aldrig kan brække runtimen — flaget styrer kun OM værnet forsøger."""
    env = os.environ.get(_ENV)
    if env is not None:
        v = env.strip().lower()
        if v in _TRUTHY:
            return True
        if v in _FALSY:
            return False
    try:
        from core.runtime.db_core import get_runtime_state_value
        return bool(get_runtime_state_value(_STATE_KEY, True))
    except Exception:
        return True
