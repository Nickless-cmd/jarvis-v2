"""Arbejdsdisciplin — de skærpede regler i tre arme (A/B/C) til live-A/B.

Opgave 10/12-2026 (Bjørn): skærp batching, arbejdssynteser, slutbesked og
visuel placering i BÅDE chat og code mode, og mål om engelsk giver bedre
instruktionsfølgning end dansk.

Dette modul er IKKE et nyt instruktionslag. Det bærer erstatningsteksterne for
de eksisterende autoritative regler, så de tre arme kan måles mod hinanden:

* **A** — de eksisterende tekster, uændrede (kontrolarm).
* **B** — samme rettelser, skrevet på dansk.
* **C** — samme rettelser, skrevet på engelsk. Svarsproget er fortsat dansk.

Armen er REQUEST-SCOPET som ``tool_scope``: en ContextVar der kun sættes af
``arm_scope(...)`` i testprocessen (``scripts/maal_arbejdsdisciplin_live.py``).
Intet i de kørende services sætter den, så Bjørns samtaler, autonome runs,
heartbeat og andre brugere får altid **A** — der er ingen fil, ingen lease og
ingen global tilstand at glemme. (En første udgave bandt armen til
``current_session_id()``; målt i et live-run var den tom i den tråd prompten
bygges i, så alle sektioner faldt tilbage til A. Se testen og harnessens
``arm_log``, der beviser at armen når hver sektion.)

Modulet kollapses først når resultaterne er gennemgået sammen med Bjørn.

Rettelserne (hver kan findes i den komponerede prompt, se
``scripts/dump_composed_prompt.py``):

1. ``workflow`` — ét autoritativt sted for runder, batching, syntese-længde og
   afslutning i begge modes (halen, 1.163 tegn før).
2. ``kode_14`` / ``kode_16`` — code-reglerne henviser til workflow'et i stedet
   for at gentage det, og regel 16 siger ikke længere «derefter intet», hvilket
   modsagde svarmarkørens kontrakt («værktøjer må køre bagefter»).
3. ``chat_flere_kald`` — chat-versionen af batching.
4. ``output_discipline`` — «three findings are three lines» modsagde
   180-tegns-loftet; erstattet af en henvisning til workflow'et plus
   placering/dobbeltproduktion for visuelle flader.
5. ``html_placering`` — «Læg den SIDST i beskeden» stod i samme blok som
   «placér fladen inline … ikke automatisk nederst».
"""
from __future__ import annotations

import contextvars
import logging
from collections.abc import Iterator
from contextlib import contextmanager

logger = logging.getLogger(__name__)

ARMS = ("A", "B", "C")
_ARM: contextvars.ContextVar[str | None] = contextvars.ContextVar("arbejdsdisciplin_arm", default=None)


@contextmanager
def arm_scope(valgt: str) -> Iterator[None]:
    """Sæt armen for den aktuelle kontekst (og alt der arver den, fx tasks og
    ``copy_context``-executors). Ukendt arm er en programmeringsfejl, ikke et A."""
    if valgt not in ARMS:
        raise ValueError(f"ukendt arm {valgt!r}; gyldige: {ARMS}")
    token = _ARM.set(valgt)
    try:
        yield
    finally:
        _ARM.reset(token)


def arm() -> str:
    """Aktiv arm i denne kontekst. Alt uden en ``arm_scope`` → ``A``."""
    valgt = _ARM.get()
    return valgt if valgt in ARMS else "A"


# ---------------------------------------------------------------- workflow --

_WORKFLOW_DA = (
    "🎬 ARBEJDSGANG (hver runde): Turens åbning er uden begrænsning; sig kort hvad "
    "du vil og hvorfor, før de første værktøjer.\n"
    "RUNDER: Saml information, analyse, handling og verificering inde i de "
    "agentiske runder, og afslut verificeringen FØR du begynder på slutsvaret. "
    "Bestil alle kald du allerede kan skrive i ÉN runde (læsninger, søgninger, "
    "statustjek, uafhængige verificeringer); sekventér kun når et kalds argumenter "
    "afhænger af et tidligere resultat, eller når det muterer noget som en læsning "
    "i samme runde skulle afgøre. Er arbejdet en løkke, et filter eller en "
    "aggregering over mange elementer, slår ét `run_code`-program en kæde af "
    "runder. Batching går aldrig forud for korrekthed, sikkerhed eller "
    "informationskvalitet: et afhængigt eller risikabelt skridt står alene.\n"
    "ARBEJDSSYNTESER: Mellem runderne er en syntese en kort, situationsbestemt "
    "orientering — ikke en delleverance. Sigt på 90–150 tegn, aldrig over 180. "
    "Skriv kun et væsentligt nyt fund, en beslutning, en ændring eller næste "
    "skridt, og åbn med hvad du nu gør eller hvad resultatet ændrer — aldrig med "
    "hvad du fandt; læseren har set resultatet. Tilfører den intet, så udelad den "
    "og kald de næste værktøjer. Ingen tabeller, rapporter eller visuelle flader "
    "i en syntese, og ingen rutinefortælling.\n"
    "AFSLUTNING: Luk arbejdet først, og lever så ÉN sammenhængende besked: den "
    "besvarer det brugeren faktisk havde brug for, holder verificerede resultater, "
    "vurderinger og usikkerheder synligt adskilt og genfortæller ikke synteserne. "
    "Opdager du en væsentlig mangel mens du formidler, må du genoptage arbejdet — "
    "sig det i én sætning og fortsæt uden at gentage det allerede leverede. Når "
    "foldet er lukket, sigt på at være færdig inden for 3–4 ekstra agentiske "
    "runder; fire er normalt øvre adfærdsgrænse, ikke en hård runtime-grænse, og "
    "overskrides når korrekthed eller sikkerhed kræver det."
)

_WORKFLOW_EN = (
    "🎬 WORKFLOW (every round): The opening of the turn is unrestricted; say "
    "briefly what you will do and why before the first tools.\n"
    "ROUNDS: Gather information, analyse, act and verify inside the agentic "
    "rounds, and finish the verification BEFORE you start the final answer. Put "
    "every call you can already write in ONE round (reads, searches, status "
    "checks, independent verifications); sequence only when a call's arguments "
    "depend on an earlier result, or when it mutates something that a read in the "
    "same round was meant to decide. When the work is a loop, a filter or an "
    "aggregation over many items, one `run_code` program beats a chain of rounds. "
    "Batching never outranks correctness, safety or information quality: a "
    "dependent or risky step stands alone.\n"
    "WORK SYNTHESES: Between rounds a synthesis is a short, situational note — "
    "not a partial deliverable. Aim for 90–150 characters, never more than 180. "
    "State only a materially new finding, a decision, a change or the next step, "
    "opening with what you now do or what the result changes — never with what "
    "you found; the reader has seen the result. If it adds nothing, omit it and "
    "call the next tools. No tables, reports or visual surfaces in a synthesis, "
    "and no routine narration. Syntheses and answers stay in natural Danish; the "
    "limit counts Danish characters.\n"
    "FINISH: Close the work first, then deliver ONE coherent message: it answers "
    "what the user actually needed, keeps verified results, judgements and "
    "uncertainties visibly apart, and does not retell the syntheses. If you find "
    "a material gap while presenting, you may resume the work — say so in one "
    "sentence and continue without repeating what was already delivered. Once the "
    "main fold has closed, aim to finish within 3–4 additional agentic rounds; "
    "four is the normal upper behavioral bound, not a hard runtime limit, and is "
    "exceeded when correctness or safety requires it."
)


def workflow(a: str) -> str | None:
    """Workflow-kontrakten for arm ``a``; ``None`` for A (den gamle tekst bruges)."""
    return {"B": _WORKFLOW_DA, "C": _WORKFLOW_EN}.get(a)


# ------------------------------------------------------------ code mode ----

_KODE_14_DA = (
    "**14. Én runde = ALLE de kald du allerede kan skrive.** Arbejdsgangens "
    "batching-regel gælder fuldt ud; et enkelt kald i en runde er undtagelsen og "
    "skal kunne begrundes i én sætning («B skal bruge A's resultat, fordi …»). "
    "Før HVER runde: (1) Hvad ved jeg allerede at jeg skal bruge — filer, "
    "søgninger, tilstandstjek? Bestil det nu. (2) Kan jeg skrive B's argumenter "
    "uden A's resultat? Så hører de i samme runde. (3) Skriver jeg «nu læser jeg "
    "X» mens jeg ved at jeg også skal læse Y? Så mangler Y. Første runde af en ny "
    "opgave er en bred kortlægning. Typiske batches: alle de filer opgaven rører; "
    "søgning plus oplagt fil; `git status` + `git diff` + `git log`; test og lint "
    "side om side; verifikation af flere ændringer på én gang. {grænse} To `bash` "
    "i række er næsten altid ét for meget: slå dem sammen (flere kommandoer, hver "
    "med sin `echo \"=== …\"`) eller send dem som to kald i samme runde. Et "
    "muterende kald batcher aldrig med den læsning der skulle afgøre om "
    "mutationen var nødvendig, og aldrig to skrivninger på samme fil; verificér "
    "ændringen i runden efter og læs ALLE resultater — også når ét fejlede."
)

_KODE_14_EN = (
    "**14. One round = ALL the calls you can already write.** The workflow's "
    "batching rule applies in full; a single call in a round is the exception and "
    "must be justifiable in one sentence (\"B needs A's result because …\"). "
    "Before EVERY round: (1) What do I already know I will need — files, "
    "searches, state checks? Order it now. (2) Can I write B's arguments without "
    "A's result? Then they belong in the same round. (3) Am I writing \"now I "
    "read X\" while knowing I must also read Y? Then Y is missing. The first "
    "round of a new task is a broad survey. Typical batches: every file the task "
    "touches; search plus the obvious file; `git status` + `git diff` + `git "
    "log`; tests and lint side by side; verification of several changes at once. "
    "{grænse} Two `bash` calls in a row are almost always one too many: merge "
    "them (several commands, each with its own `echo \"=== …\"`) or send both in "
    "the same round. A mutating call never batches with the read that was meant "
    "to decide whether the mutation was needed, and never two writes to the same "
    "file; verify the change in the following round and read ALL results — also "
    "when one failed."
)

_KODE_16_DA = (
    "**16. Svaret skrives én gang — efter arbejdet.** En tur har ét svar. Luk "
    "arbejdet (verificering inkluderet) først; skriv så markøren "
    "`[[jarvis:answer]]` på sin egen linje og svaret. Alt du skrev mens arbejdet "
    "stod på, er arbejdsnoter inde i foldet og skal ikke opsummeres igen: "
    "beskeden akkumulerer tekstblokke, så hver gentagelse bliver en kopi "
    "brugeren skal læse forbi. Opdager du under formidlingen en væsentlig "
    "mangel, må du genoptage arbejdet — skriv i én sætning hvad der mangler, kald "
    "værktøjet og fortsæt SAMME svar uden at gentage det der allerede står; en "
    "ny markør skal ikke til. Er arbejdet ikke færdigt, så skriv en arbejdsnote "
    "og gem svaret."
)

_KODE_16_EN = (
    "**16. The answer is written once — after the work.** A turn has one answer. "
    "Close the work (verification included) first; then write the marker "
    "`[[jarvis:answer]]` on its own line and the answer. Everything you wrote "
    "while the work was running is a work note inside the fold and must not be "
    "summarised again: the message accumulates text blocks, so every repetition "
    "is a copy the user must read past. If you find a material gap while "
    "presenting, you may resume the work — say in one sentence what is missing, "
    "call the tool and continue the SAME answer without repeating what already "
    "stands; no new marker is needed. If the work is not finished, write a work "
    "note and keep the answer for later."
)


def kode_regler(a: str, grænse_saetning: str) -> dict[str, str]:
    """Erstatninger for code-regel 14 og 16, nøglet på regelnummer."""
    if a == "B":
        r14, r16 = _KODE_14_DA, _KODE_16_DA
    elif a == "C":
        r14, r16 = _KODE_14_EN, _KODE_16_EN
    else:
        return {}
    return {"**14.": r14.replace("{grænse}", grænse_saetning), "**16.": r16}


# ------------------------------------------------------------- chat mode ---

_CHAT_FLERE_DA = (
    "- **Flere kald i samme runde.** Samme regel som i arbejdsgangen: bestil alle "
    "uafhængige opslag (hukommelse, fil, status, web) i ÉN runde — kan du skrive "
    "det andet kalds argumenter uden at kende det førstes resultat, hører de "
    "sammen. Sekventér kun når næste kalds argumenter kommer fra det forrige, og "
    "sig kort hvorfor. Saml undersøgelse og verificering før du begynder på svaret."
)

_CHAT_FLERE_EN = (
    "- **Several calls in the same round.** Same rule as the workflow: order every "
    "independent lookup (memory, file, status, web) in ONE round — if you can "
    "write the second call's arguments without knowing the first's result, they "
    "belong together. Sequence only when the next call's arguments come from the "
    "previous one, and say briefly why. Gather and verify before you start the "
    "answer."
)


def chat_flere_kald(a: str) -> str | None:
    return {"B": _CHAT_FLERE_DA, "C": _CHAT_FLERE_EN}.get(a)


# ----------------------------------------------------- output_discipline ----

_OD_SYNTESE_DA = [
    "- Et værktøjsassisteret tur har to synlige baner. Kald det første værktøj FØR du skriver prosa.",
    "  Tekst mellem værktøjsrunder er en arbejdssyntese efter ARBEJDSGANG-reglen (90–150 tegn,",
    "  højst 180, udeladt når den intet tilfører) — ikke en delleverance og ikke et miniature-slutsvar.",
    "  Klienten kan folde den under tur-overskriften.",
]
_OD_SYNTESE_EN = [
    "- A tool-assisted turn has two visible lanes. Call the first tool BEFORE writing prose.",
    "  Text between tool rounds is a work synthesis under the WORKFLOW rule (90–150 characters,",
    "  at most 180, omitted when it adds nothing) — not a partial deliverable and not a",
    "  miniature final answer. The client may fold it under the turn header.",
]
_OD_FLADE_DA = [
    "- Placér en visuel flade hvor dens pointe behandles i svaret — inline, aldrig som appendiks",
    "  efter en prosaversion af det samme. Fortæl ikke tallene i en lang tekst og gentag dem så",
    "  visuelt: fladen bærer det strukturerede, prosaen bærer læsningen og usikkerheden. Flere",
    "  relaterede oplysninger samles i ÉN flade. En flade skal være informationsbærende — er",
    "  prosa tydeligere, så brug prosa. Visuelle værktøjsresultater under arbejdet bliver stående.",
]
_OD_FLADE_EN = [
    "- Place a visual surface where its point is made in the answer — inline, never as an",
    "  appendix after a prose version of the same content. Do not narrate the numbers at length",
    "  and then repeat them visually: the surface carries the structure, the prose carries the",
    "  reading and the uncertainty. Several related facts go into ONE surface. A surface must",
    "  carry information — if prose is clearer, use prose. Visual tool results produced during",
    "  the work stay where they are.",
]


def output_discipline(a: str, lines: list[str]) -> list[str]:
    """Erstat kommentar-linjerne og tilføj flade-placering for arm B/C.

    Ankrer på tekst, ikke indeks (CLAUDE.md: en mutation der rammer en
    kommentar beviser intet). Findes ankeret ikke, returneres linjerne
    uændrede — og testen fanger det.
    """
    if a not in ("B", "C"):
        return lines
    synt, flade = (_OD_SYNTESE_DA, _OD_FLADE_DA) if a == "B" else (_OD_SYNTESE_EN, _OD_FLADE_EN)
    try:
        start = next(i for i, l in enumerate(lines) if l.startswith("- A tool-assisted turn has two visible lanes"))
        slut = next(i for i, l in enumerate(lines) if "The client may fold that workstream" in l)
    except StopIteration:
        logger.warning("arbejdsdisciplin: output_discipline-anker ikke fundet; arm %s ignoreres", a)
        return lines
    ud = lines[:start] + synt + lines[slut + 1:]
    try:
        efter = next(i for i, l in enumerate(ud) if l.startswith("- A surface must hold at the width"))
    except StopIteration:  # ingen bredde-regel at placere efter: fladereglen lægges sidst i blokken
        return ud + flade
    return ud[: efter + 2] + flade + ud[efter + 2:]


# ------------------------------------------------------- DIL-placering ------

_HTML_GAMMEL = "Læg den SIDST i beskeden, ikke midt i prosaen."
_HTML_DA = (
    "Placér den inline hvor dens begreb behandles — ikke som appendiks nederst — og lad den "
    "bære det formen er pointen i, så prosaen ikke gentager det. Flere relaterede oplysninger "
    "samles i ÉN flade (`box` eller `tabs`) frem for flere spredte."
)
_HTML_EN = (
    "Place it inline where its concept is treated — not as an appendix at the bottom — and let "
    "it carry what the form is the point of, so the prose does not repeat it. Several related "
    "facts are gathered in ONE surface (`box` or `tabs`) rather than several scattered ones."
)


def html_placering(a: str, tekst: str) -> str:
    """Ret «Læg den SIDST» i DIL-blokken for arm B/C. Uændret hvis ankeret mangler."""
    if a not in ("B", "C") or _HTML_GAMMEL not in tekst:
        return tekst
    return tekst.replace(_HTML_GAMMEL, _HTML_DA if a == "B" else _HTML_EN, 1)


__all__ = [
    "ARMS", "arm", "arm_scope", "workflow", "kode_regler", "chat_flere_kald",
    "output_discipline", "html_placering",
]
