"""De fem udfald et værktøjskald kan ende i — og hvad man må gøre ved hvert.

## Hvorfor modulet findes

Indtil 7/12-2026 havde eksekveringsvejen to udfald: `ok` og `error`. Det er
en sammenlægning der koster, fordi de to ord dækker over fem forskellige
virkeligheder:

  * et kald der blev **afvist før det kørte** (gate, mandat, ugyldige args)
  * et kald der **lykkedes**
  * et kald der **fejlede med et dokumenteret udfald** (vi VED det intet gjorde)
  * et kald der blev **delvist gennemført** (skrev 3 af 5 rækker, sendte
    halvdelen af en fil, dræbte processen midt i)
  * et kald hvor vi **ikke ved** om det skete

Forskellen er ikke akademisk. Den afgør om et automatisk genforsøg er sikkert.
At kalde en delvist gennemført mutation for «fejlet» inviterer til at gøre den
to gange — og to mutationer er værre end en manglende viden.

## De tre regler der styrer dommen (Bjørn 7/12-2026)

    En fejl rapporteret af klienten betyder ikke nødvendigvis, at operationen
    ikke har haft sideeffekter. En mutation kan fejle efter delvis gennemførelse.

1. **PARTIAL kræver evidens.** En mulig delvis mutation er `UNKNOWN`, indtil
   udfaldet er afklaret. Vi må ikke kalde noget «delvist gennemført» ud fra en
   formodning — kun ud fra et observeret spor (3 af 5 rækker, halv fil).
   Uden sporet er svaret «vi ved det ikke», ikke «det gik halvt».

2. **Effektklassen bygger på kontrakt og argumenter.** Ikke på navnet alene og
   ikke på et felt der er tomt i drift. `read_only` skal være ERKLÆRET og
   forsvarligt; alt andet er `unknown` og behandles konservativt.

3. **Retry-sikkerhed er ikke mandat.** `sikkert_at_gentage` svarer på «kan en
   gentagelse fordoble virkningen?». Det svarer IKKE på «må jeg gentage?».
   Et kald kan være effekt-sikkert og stadig kræve et nyt mandat, en ny
   godkendelse eller en ny beslutning. De to spørgsmål bor i hvert sit felt.

## Hvad der allerede fandtes — og genbruges

`core/services/retry_admissibility.py` (K7) har dommen for `unknown_outcome`:
kun `read_only` må gentages automatisk. Dette modul udvider den dom til alle
fem tilstande i stedet for at bygge en parallel beslutning. `may_auto_retry`
kaldes stadig for bagudkompatibilitet.
"""
from __future__ import annotations

import logging
import shlex
from dataclasses import dataclass

logger = logging.getLogger(__name__)

# ── de fem tilstande ─────────────────────────────────────────────────────
#: Kaldet nåede aldrig en executor. Der er intet at fortryde.
REJECTED = "rejected_before_execution"
#: Kaldet kørte og gjorde præcis det det skulle.
SUCCEEDED = "succeeded"
#: Kaldet fejlede, og vi kan dokumentere at det ikke efterlod sig noget.
FAILED_DOCUMENTED = "failed_documented"
#: Kaldet fejlede, OG vi har set et spor af en delvis virkning.
PARTIAL = "partial"
#: Vi afsendte og så aldrig udfaldet — eller vi kan ikke afgøre virkningen.
UNKNOWN = "unknown_outcome"

ALLE = (REJECTED, SUCCEEDED, FAILED_DOCUMENTED, PARTIAL, UNKNOWN)

#: Tilstande hvor en automatisk gentagelse er meningsløs eller farlig uden
#: yderligere bevis. `SUCCEEDED` er ikke i listen fordi man ikke gentager en
#: succes — den er afgjort, ikke blokeret.
KRÆVER_MENNESKE = frozenset({PARTIAL, UNKNOWN})


@dataclass(frozen=True)
class Evidens:
    """Hvad vi FAKTISK ved om kaldets virkning — ikke hvad status-strengen antyder.

    Kernen i Bjørns korrektion: en status-streng er et signal, ikke et bevis.
    `error` betyder «nogen rapporterede en fejl»; det siger intet om hvorvidt
    en fil blev halvt skrevet. Kun denne struktur kan skelne de fem tilstande
    uden at gætte.

    Et kald uden `Evidens` er ikke «sikkert» — det er uafklaret, og det er
    præcis hvad `UNKNOWN` findes til.
    """

    #: Blev kaldet sendt til en executor? Afgør REJECTED mod de øvrige.
    dispatched: bool = False
    #: Sand KUN når vi har SET en delvis virkning (3 af 5 rækker skrevet,
    #: halv fil, proces dræbt midt i). Dette er det eneste grundlag der må
    #: give `PARTIAL`.
    partial_effect_confirmed: bool = False
    #: Sand når vi har VERIFICERET at intet blev efterladt — fx at filen
    #: stadig ikke findes, at rækken aldrig blev indsat. Gør `FAILED_DOCUMENTED`
    #: mulig også for et muterende værktøj.
    absence_confirmed: bool = False
    #: En kanonisk disposition der allerede er afgjort længere ude i kæden.
    #: Når den findes, må den ikke genfortolkes her — ellers lærer
    #: hukommelseslaget af en anden dom end den eksekveringsvejen gav.
    authoritative_state: str | None = None


@dataclass(frozen=True)
class Udfald:
    tilstand: str
    grund: str
    #: Kan værktøjet ændre verden? `read_only`, `non_idempotent_write` eller
    #: `unknown` — sidstnævnte behandles som farligst.
    effekt: str = "unknown"
    #: Sand når vi VED at intet blev efterladt. Kun da må en mutation gentages
    #: uden at et menneske ser på virkningen. Dette er EFFECT-SAFETY.
    sikkert_at_gentage: bool = False
    #: Sand når en gentagelse kræver et nyt mandat eller en ny godkendelse.
    #: Adskilt fra `sikkert_at_gentage` med vilje: en sikker gentagelse er
    #: ikke automatisk en autoriseret gentagelse (Bjørn 7/12-2026).
    kraever_mandat: bool = True


# ── effekt-klassifikation: kontrakt og argumenter, ikke navn alene ────────

#: Værktøjer der BEVISELIGT kun læser, deklareret ét for ét.
#:
#: Hvert navn her skal kunne forsvares: værktøjet har ingen skriveoperation i
#: sin kontrakt. Det er en kurateret erklæring, ikke et mønster-match — målt
#: 7/12-2026 var 546 af 554 definitioner `unknown` og NUL `read_only`, fordi
#: `_udled_effekt` kun slog op i en mutationsliste. Resultatet var at
#: `failed_documented`-grenen var død i drift: alt muterende blev konservativt
#: `partial`, også et rent `read_file` der fejlede på en manglende fil.
#:
#: Alt der ikke står her er fortsat `unknown` og behandles konservativt.
_LÆSENDE_KONTRAKT = frozenset({
    # fil- og søgelag
    "read_file", "read_attachment", "search", "find_files", "grep",
    "find_symbol", "find_usages", "list_dir", "operator_read_file",
    "operator_list_dir", "pdf_read",
    # hukommelse og opslag
    "recall", "search_memory", "repo_recall", "read_memory_topic",
    "inbox", "todo_list", "list_agents", "list_side_tasks", "list_plans",
    # git (læsende subkommandoer)
    "git_status", "git_diff", "git_log", "git_blame", "git_branch",
    # web og data
    "web_fetch", "web_search", "db_query", "drive_search", "slides_read",
    "github_list_issues", "github_list_prs", "github_ci_status",
    # centralen (`nexus_post` udeladt: `svar`/`laes` muterer, ikke read_only)
    "central_query", "video_budget_status",
})

#: Præsentationsværktøjer — de bygger en VISNING, ikke en tilstand.
#:
#: Målt 9/12-2026, før klassen fandtes: `vaelg_flade`, `vis_graf` og
#: `render_mermaid` slog alle op som `unknown`, fordi de hverken stod i
#: `_LÆSENDE_KONTRAKT` eller havde en post i kontraktopslaget. `unknown`
#: behandles som skrivende, så PTC-toolboxen skar dem væk — og et program kunne
#: ikke bygge en flade, uanset at det er hele pointen med PTC.
#:
#: Klassen er med vilje IKKE `read_only`. Verificeret i kilden: `vis_graf` og
#: `render_mermaid` skriver en PNG i workspace'et, registrerer en vedhæftning og
#: lægger en post på turen; `vaelg_flade` tæller adoption. De er
#: ikke-destruktive og scope-lokale — ingen brugerdata, git, netværk eller
#: systemtilstand røres — men de er heller ikke rene læsninger, og at kalde dem
#: det ville gøre klassifikationen til en løgn. Derfor en særskilt klasse:
#: toolboxen må EKSPONERE den, mutationsbarrieren må ikke behandle den som
#: uskadelig (`_er_beviseligt_uskadeligt` kræver fortsat `read_only`).
_PRÆSENTATIONS_KONTRAKT = frozenset({
    "vaelg_flade", "vis_graf", "render_mermaid",
})

#: Værktøjer hvis argument afgør effekten — de skal inspiceres, ikke gættes.
_SKAL_INSPICERES = frozenset({
    "bash", "operator_bash", "bash_session_run", "operator_bash_session_run",
    "operator_run_in_background",
})

#: Kommandoer der er rene læsninger i ALLE former. Bevidst smal: `git` kan
#: pushe, `systemctl` kan genstarte, `python3` kan skrive, `sed -i` muterer,
#: `tee` skriver. Ingen af dem er her.
_RENE_LÆSE_KOMMANDOER = frozenset({
    "ls", "cat", "head", "tail", "wc", "stat", "file", "pwd", "whoami",
    "hostname", "date", "df", "du", "free", "uptime", "uname", "id",
    "which", "nproc", "lscpu", "lsblk", "nvidia-smi", "printenv", "echo",
})

#: Skal-signaler der gør en ellers læsende kommando muterende.
#:
#: `|` er med med vilje (målt 8/12-2026): `ls | xargs rm` blev klassificeret
#: `read_only` fordi kun det FØRSTE ord blev set — og et rør kan bære en
#: muterende kommando i det næste segment. Klassifikationen må ikke selv blive
#: en sikkerhedsrisiko (Bjørn 7/12-2026).
#: `\n` og enkelt `&` er også separatorer (målt 8/12-2026, GPT-review): en
#: kommando kan skjule en mutation i linje 2 eller efter en baggrunds-operator.
_SKRIVE_SIGNALER = (">", ">>", "$(", "`", "&&", "||", ";", "|", "\n", "&")


def _kommando_er_læsende(kommando: str) -> bool:
    """Er HELE kommandoen beviseligt en læsning? Konservativ: tvivl = nej."""
    tekst = str(kommando or "").strip()
    if not tekst:
        return False
    # En sammensat kommando kan skjule en skrivning i et senere segment.
    # Vi afviser hellere end at analysere halvt.
    if any(s in tekst for s in _SKRIVE_SIGNALER):
        return False
    try:
        dele = shlex.split(tekst)
    except ValueError:  # ubalanceret citat: kan ikke afgøres
        return False
    if not dele:
        return False
    # Kun det FØRSTE ord afgør: `find` er ikke i listen, så `find . -exec rm`
    # bliver aldrig read_only. `grep -r x /` er heller ikke — grep er ikke her.
    return dele[0] in _RENE_LÆSE_KOMMANDOER


def _effekt(tool_name: str, arguments: dict | None = None) -> str:
    """Værktøjets effekt-klasse — udledt af kontrakt og argumenter.

    Rækkefølgen er konservativ med vilje: en deklareret kontrakt slår igennem
    først, derefter en argument-analyse der kun må svare `read_only` når den
    er sikker. Alt andet er `unknown` — det er ikke en mangel, det er svaret.
    """
    navn = str(tool_name or "").strip()
    if navn in _LÆSENDE_KONTRAKT:
        return "read_only"
    if navn in _PRÆSENTATIONS_KONTRAKT:
        return "presentation"
    if navn in _SKAL_INSPICERES:
        args = dict(arguments or {})
        kommando = args.get("command") or args.get("cmd") or ""
        if kommando and _kommando_er_læsende(kommando):
            return "read_only"
        return "unknown"
    try:
        from core.tools.tool_definition_v2 import describe
        d = describe(navn)
        return d.effect_class if d is not None else "unknown"
    except Exception:  # et fejlet opslag er svaret «ved det ikke» — ikke en fejl der må vælte kaldet
        return "unknown"


def _er_beviseligt_uskadeligt(tool_name: str, arguments: dict | None = None) -> bool:
    """Kun `read_only` — og kun når den er ERKLÆRET eller argument-bevist."""
    return _effekt(tool_name, arguments) == "read_only"


def klassificér(
    *,
    tool_name: str,
    status: str,
    dispatched: bool,
    client_reported_error: bool = False,
    arguments: dict | None = None,
    evidens: Evidens | None = None,
) -> Udfald:
    """Oversæt en rå eksekveringsstatus til en af de fem tilstande.

    `dispatched` er afgørende: et kald der blev sendt til en executor men ikke
    svarede er `UNKNOWN`. Et kald der aldrig blev sendt er `REJECTED` — uanset
    hvad status-feltet siger, for der er intet der kan have haft en virkning.

    `evidens` er hvad vi FAKTISK ved. Uden den kan et fejlet kald efter
    dispatch ikke blive `PARTIAL` — kun `UNKNOWN`. En formodning om delvis
    virkning er ikke et bevis for delvis virkning.
    """
    s = str(status or "").strip()
    e = evidens or Evidens(dispatched=bool(dispatched))
    effekt = _effekt(tool_name, arguments)
    uskadelig = effekt == "read_only"

    # ── en kanonisk disposition må ikke genfortolkes ────────────────────
    # Er udfaldet allerede afgjort længere ude i kæden, bærer vi det videre.
    # At bygge en ny dom her ville give to sandheder om samme kald — og
    # hukommelseslaget ville lære af den forkerte.
    if e.authoritative_state in ALLE:
        # Den kanoniske tilstand bæres videre — men sikkerhed og mandat må ikke
        # UDLEDES af den alene (GPT 7/12-2026). `SUCCEEDED` sagde før både
        # «sikkert at gentage» og «intet mandat krævet», hvilket er forkert for
        # en gennemført mutation: en gentagelse af en skrivning er ikke sikker
        # fordi den første gik godt, og den kræver stadig et mandat.
        # Evidensen og effektklassen afgør de to felter; tilstanden afgør kun
        # hvilken dom der bæres videre.
        kanonisk = e.authoritative_state
        if kanonisk == REJECTED:
            sikkert, mandat = True, True
        elif kanonisk == FAILED_DOCUMENTED:
            sikkert, mandat = True, False
        elif kanonisk == SUCCEEDED:
            # En succes er afgjort — der er intet at gentage. Men er værktøjet
            # ikke beviseligt read_only, må et nyt kald ikke arve «sikkert».
            sikkert, mandat = uskadelig, not uskadelig
        else:  # PARTIAL / UNKNOWN
            sikkert, mandat = False, True
        return Udfald(
            kanonisk,
            f"kanonisk disposition fra eksekveringsvejen ({kanonisk})",
            effekt,
            sikkert,
            mandat,
        )

    # ── afventer godkendelse ────────────────────────────────────────────
    # `approval_needed` er ikke et terminalt afslag og ikke en autorisation —
    # kaldet er parkeret FOER dispatch og afventer ejerens svar. Intet er
    # udfoert, saa intet kan fordobles. Uden denne gren faldt det i «fejl» og
    # blev laest som et eksekveret kald der fejlede (fase 3, 7/12-2026).
    if s == "approval_needed":
        return Udfald(
            REJECTED,
            "afventer godkendelse — intet udført endnu, og intet mandat givet",
            effekt,
            True,
            True,  # en genoptagelse kræver ejerens svar, ikke blot effekt-sikkerhed
        )

    # ── afvist før execution ────────────────────────────────────────────
    if s in {"gate_blocked", "duplicate_suppressed", "invalid_tool_call"}:
        return Udfald(REJECTED, f"afvist før dispatch ({s})", effekt, True, True)
    if not dispatched and s not in {"ok", "error", UNKNOWN}:
        return Udfald(REJECTED, f"nåede aldrig en executor ({s})", effekt, True, True)

    # ── gennemført ──────────────────────────────────────────────────────
    if s == "ok":
        return Udfald(SUCCEEDED, "kaldet kørte og rapporterede succes", effekt,
                      False, False)

    # ── ukendt: afsendt uden svar ───────────────────────────────────────
    if s == UNKNOWN or not dispatched:
        return Udfald(
            UNKNOWN,
            "afsendt uden svar — kan være udført",
            effekt,
            uskadelig,
            not uskadelig,
        )

    # ── fejl efter dispatch: hvad VED vi? ───────────────────────────────
    #
    # Rækkefølgen her er hele pointen. Vi må ikke gætte «delvist» ud fra at
    # værktøjet KAN mutere — det er en formodning, ikke evidens. Bjørn:
    # «PARTIAL kræver evidens for delvis gennemførelse. En mulig delvis
    # mutation er UNKNOWN, indtil udfaldet er afklaret.»
    if e.partial_effect_confirmed:
        return Udfald(
            PARTIAL,
            ("fejlede efter dispatch, og der er SET et spor af delvis virkning "
             "— undersøg tilstanden før du prøver igen"),
            effekt,
            False,
            True,
        )
    if e.absence_confirmed or uskadelig:
        return Udfald(
            FAILED_DOCUMENTED,
            ("fejlede, og fraværet af virkning er verificeret"
             if e.absence_confirmed
             else "fejlede, men værktøjet er beviseligt read_only — intet blev ændret"),
            effekt,
            True,
            False,
        )
    return Udfald(
        UNKNOWN,
        ("fejlede efter dispatch på et værktøj der kan mutere. Vi ved IKKE om "
         "noget blev efterladt — en mulig delvis virkning er ikke et bevis for "
         "delvis virkning"),
        effekt,
        False,
        True,
    )


def maa_gentages_automatisk(udfald: Udfald, *, tool_name: str) -> Udfald:
    """Kan dette udfald gentages uden at et menneske ser på VIRKNINGEN?

    Dette svarer kun på effect-safety. Mandat-spørgsmålet ligger i
    `kraever_mandat` og må ikke blandes ind her.

    Konservativ med vilje: `REJECTED` (intet skete), `FAILED_DOCUMENTED`
    (bevist intet skete) og en `SUCCEEDED` (afgjort, ikke en gentagelse) er
    tilladt. `PARTIAL` og `UNKNOWN` kræver altid et menneske.
    """
    if udfald.tilstand == REJECTED:
        return udfald
    if udfald.tilstand == SUCCEEDED:
        # En succes er afgjort. Der er intet genforsøg at tillade, og en dom
        # der siger «et menneske skal se på det» om en vellykket læsning er
        # støj der gør de rigtige advarsler usynlige. Målt i drift 7/12-2026.
        return udfald
    if udfald.sikkert_at_gentage:
        return udfald

    # Ukendt udfald har sin egen, ældre dom i K7 — spørg den, så de to ikke
    # kan divergere. Den ser også på om PRÆCIS dette kald allerede er sket.
    if udfald.tilstand == UNKNOWN:
        try:
            from core.services.retry_admissibility import may_auto_retry
            dom = may_auto_retry(tool_name, None)
            if not dom.tilladt:
                return Udfald(UNKNOWN, dom.grund, udfald.effekt, False, True)
        except Exception:
            logger.warning("K7-opslag fejlede for %s — nægter gentagelse",
                           tool_name, exc_info=True)

    return Udfald(
        udfald.tilstand,
        (f"{udfald.tilstand}: {udfald.grund}. Et automatisk genforsøg kan "
         "gøre det samme to gange — et menneske skal se på det."),
        udfald.effekt,
        False,
        True,
    )


def beskriv(udfald: Udfald) -> str:
    """Én linje til modellen — hvad skete der, og hvad må jeg gøre."""
    if udfald.tilstand == REJECTED:
        return f"[afvist] {udfald.grund}. Intet blev udført."
    if udfald.tilstand == SUCCEEDED:
        return ""
    if udfald.tilstand == FAILED_DOCUMENTED:
        return f"[fejlet] {udfald.grund}. Sikkert at prøve igen."
    if udfald.tilstand == PARTIAL:
        return (f"[delvist] {udfald.grund}. Undersøg tilstanden FØR du prøver "
                "igen — en gentagelse kan fordoble virkningen.")
    return (f"[ukendt udfald] {udfald.grund}. Gentag IKKE en mutation — "
            "undersøg tilstanden først.")
