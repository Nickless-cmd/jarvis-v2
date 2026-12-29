"""Indbakken som LÆSEFLADE. Otte sektioner, én linje per post, aldrig payload.

Opgave 2 i `docs/superpowers/specs/2026-10-03-indbakke-som-kontrolflade-design.md`.

## Denne fil skriver ikke

Det er ikke en stilregel, det er filens eneste ansvar. Tre af husets kilder ser
ud som læsninger og er det ikke:

* `self_wakeup.due_wakeups()` **fyrer og gemmer** forfaldne vækninger.
* `build_tool_intent_approval_surface()` kan oprette og udløbe godkendelser.
* `background_jobs.liste()` starter ikke daemonen, men dens `_shell_sessioner()`
  nulstiller daemonens idle-ur, så en session-løs daemon ikke lukker ned mens
  panelet er åbent.

Ingen af dem kaldes herfra. Jobbene læses gennem `_supervisor_jobs`,
`_scout_jobs` og `_tool_jobs` — de tre rene — og shell-sessionerne er med vilje
helt ude: de er Bjørns aftalte bagdør og hører ikke i en flade der kan gate.
`tests/test_inbox_view.py` har en AST-vagt om præcis den liste, fordi
«en læseflade der kan skrive» er den fælde en hel memory er skrevet om.

## Kilderne er injicérbare

`Kilder` samler de syv læsninger som felter. Testene sender en fake ind, så de
er deterministiske uden at mocke halve moduler — og `nu_ts` injiceres af samme
grund: forfald i dage kan ikke testes mod en klokke der går.

## Ejer-mærket afgør ALT om gating

En post bærer `[dig]`, `[huset]` eller `[ukendt]`. Kun `[dig]` kan gate, og
`[ukendt]` kan det aldrig. Visningen regner det ikke ud — den viser hvad
`inbox_items.verificeret_ejer` blev sat til ved oprettelsen, hvor konteksten
kunne bevise det. En visning der selv udnævnte en ejer ville være et flag
forklædt som et bevis.
"""
from __future__ import annotations

import logging
import os
import os.path
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Final

from core.runtime import db_inbox
from core.services.inbox_state import IKKE_GATENDE_KILDETYPER

logger = logging.getLogger(__name__)

#: Hvor længe et job må stå `kører` med beviseligt død proces, før det flyttes
#: fra «I GANG» til «VENTER PÅ DIG» som `foraeldreloes`. Måles i Opgave 7.
#: Lavt sat med vilje: et dødt job der står «kører» i dagevis er netop fejlen —
#: men under et minut kan en pid-læsning ramme et hul mellem fork og registrering.
_FORAELDRELOES_EFTER_S: Final[float] = 300.0

from core.services.inbox_view_format import (
    EJER_MAERKE, _LINJE_LOFT, _BESKRIVELSE_LOFT,
    _kort, _bytes_tekst, _alder_dage, _post,
    _meta_source_id, _tilfoej_kilde_meta,
)

# ── Kilderne ────────────────────────────────────────────────────────────────

def _aegte_poster(bruger_id: str) -> list[dict[str, Any]]:
    """Åbne poster PLUS de nyligt afgjorte.

    De afgjorte er ikke pynt: visningen skal kunne SPRINGE en lukket post
    over, også når kilden stadig rapporterer den. Før 4/10 hentede denne kun
    åbne rækker, og så havde visningen ingen måde at vide at en post var
    lukket — `drop` skrev en afgørelse ingen læste.

    `liste_aktiv` er Opgave 11's retention-vindue, og den havde indtil nu
    ingen kalder i koden. Nu er den vejen ind.
    """
    return db_inbox.liste_aktiv(bruger_id=bruger_id)


def _aegte_side_opgaver(bruger_id: str) -> list[dict[str, Any]]:
    """Kun ejerens åbne sideopgaver; status bliver i side_tasks-lageret."""
    if bruger_id != _ejer_id():
        return []
    from core.services.side_tasks import list_open
    return list_open()


def _aegte_vaekninger(bruger_id: str) -> list[dict[str, Any]]:
    """`list_wakeups()` er GLOBAL — den har intet brugerfilter.

    Derfor filtreres her, eksplicit, på postens eget `user_id`. En post uden
    ejer udelades og tælles som `ukendt`; den må ikke få Bjørn som stiltiende
    fallback, for så ville en anden brugers vækning dukke op i hans indbakke.
    """
    try:
        from core.services import self_wakeup
        alle = self_wakeup.list_wakeups(limit=200)
    except Exception as exc:  # noqa: BLE001
        logger.warning("inbox_view: kunne ikke laese vaekninger: %s", exc)
        return []
    ud = []
    for r in alle:
        uid = str(r.get("user_id") or "").strip()
        if uid and uid != bruger_id:
            continue
        ud.append(r)
    return ud


def planlagte_vaekning_ids(
    bruger_id: str, kilder: "Kilder | None" = None,
) -> set[str]:
    """Vækninger der er PLANLAGT (`pending`) — de venter ikke på nogen.

    Delt af visningen og indbakke-gaten, så de to ikke kan blive uenige om
    hvad «venter» betyder. Det er læren i dette spor: hver gang to led hver
    for sig afgjorde hvad der «findes» eller «venter», drev de fra hinanden og
    efterlod en post der blev vist men ikke kunne afgøres.

    ## Hvorfor (målt 4/10-2026)

    Den durable række skrives ved BOOKINGEN, og `kraever_handling` sættes
    derfra: `ejer == jarvis and kildetype not in IKKE_GATENDE_KILDETYPER`.
    `wakeup` står ikke på den liste — så hver vækning jeg bookede til mig selv
    fik en post der stod i VENTER PÅ DIG og GATEDE, før den havde fyret. Intet
    opdaterer rækken når vækningen fyrer (`meld_kilde_faerdig` har nul
    kaldere), så flaget er et øjebliksbillede fra bookingen.

    Målt i drift: gaten nægtede et `bash`-kald med min egen netop bookede
    efterkontrol som grund (`wake-155d570154`, `paamindelser=1`, tærskel 2).

    Uden `kilder` læses den ægte vækning-kilde — det er gaten, der ikke har en
    injiceret flade. Med `kilder` bruges SAMME læsning som visningen selv, så
    en test kan bytte kilden ud ét sted uden at kende klassen.
    """
    raekker = (kilder.vaekninger(bruger_id) if kilder is not None
               else _aegte_vaekninger(bruger_id))
    return {
        str(r.get("wakeup_id") or "").strip()
        for r in raekker
        if str(r.get("status") or "") == "pending"
        and str(r.get("wakeup_id") or "").strip()
    }


#: Vækningens statusser der betyder «nogen har afgjort den». Bevidst en
#: POSITIV liste: en status vi ikke kender skal lade posten staa, ikke skjule
#: den. Modsat retning ville en ny status kunne fjerne en post i stilhed.
_TERMINALE_VAEKNING_STATUSSER: Final[frozenset[str]] = frozenset(
    {"consumed", "cancelled"})


def afgjorte_vaekning_ids(
    bruger_id: str, kilder: "Kilder | None" = None,
) -> set[str]:
    """Vækninger KILDEN selv har afgjort — deres post skal ikke staa aaben.

    Modstykket til `planlagte_vaekning_ids`, og samme lære: kilden bærer en
    tilstand som den durable række ikke kender, og de to maa ikke blive uenige
    om hvad «afgjort» betyder.

    ## Hullet (maalt 4/10-2026)

    `inbox_done(wake-…)` lukker BEGGE sider: den kalder `mark_wakeup_consumed`
    OG skriver den durable afgørelse. Men `mark_wakeup_consumed` kaldt DIREKTE
    — værktøjet, uden om `inbox_done` — ændrer kun vækningens EGEN status.
    Rækken blev staaende `aaben` med tomt `afgjort_at`.

    Den gatede ikke (`kraever_handling` var aldrig sat), saa den var ikke
    farlig. Den var bare umulig at blive af med: `liste_aktiv` bevarer netop
    rækker UDEN lukke-tidspunkt for evigt, saa posten stod i VENTER PÅ DIG
    permanent og kunne ikke længere afgøres — `done` meldte «allerede» fordi
    vækningen var terminal, mens rækken aldrig blev lukket.

    Maalt: tre rækker (`wake-0e7892004e`, `wake-9e550077c0`, `wake-feec8eb4ea`),
    alle `status='aaben'`, alle med vækningen `consumed`.

    ## Hvorfor i LÆSEREN og ikke kun hos skriveren

    Skriver-siden kan ikke dække rækker der allerede staar der, og en fremtidig
    vej kan glemme at lukke. Reglen hører hvor den kan ses: en post hvis kilde
    er terminal er afgjort, uanset hvad den durable række siger.
    """
    raekker = (kilder.vaekninger(bruger_id) if kilder is not None
               else _aegte_vaekninger(bruger_id))
    return {
        str(r.get("wakeup_id") or "").strip()
        for r in raekker
        if str(r.get("status") or "") in _TERMINALE_VAEKNING_STATUSSER
        and str(r.get("wakeup_id") or "").strip()
    }


def _aegte_jobs(bruger_id: str) -> list[dict[str, Any]]:
    """De TRE rene job-læsninger. Aldrig `liste()`, aldrig shell-sessionerne."""
    from core.services import background_jobs
    ud: list[dict[str, Any]] = []
    for navn in ("_supervisor_jobs", "_scout_jobs", "_tool_jobs"):
        fn = getattr(background_jobs, navn, None)
        if fn is None:
            continue
        try:
            ud += list(fn() or [])
        except Exception as exc:  # noqa: BLE001
            # Én kilde der fejler må ikke tømme panelet — men den skal ses,
            # ellers forsvinder en hel jobtype tavst.
            logger.warning("inbox_view: %s fejlede: %s", navn, exc)
    return ud


def _aegte_godkendelser(bruger_id: str) -> list[dict[str, Any]]:
    """`recent_tool_intent_approval_requests` med EKSPLICIT bruger.

    `include_unassigned=False`: en godkendelse uden tildelt bruger hører ikke i
    nogens indbakke. Og `build_tool_intent_approval_surface()` bruges IKKE —
    den kan oprette og udløbe.
    """
    try:
        from core.runtime.db_governance import recent_tool_intent_approval_requests
        return list(recent_tool_intent_approval_requests(
            limit=50, user_id=bruger_id, include_unassigned=False) or [])
    except Exception as exc:  # noqa: BLE001
        logger.warning("inbox_view: kunne ikke laese godkendelser: %s", exc)
        return []


def _aegte_backlog_tal() -> int:
    """Hvor mange står i backloggen — ÉT tal, med en adresse.

    Spec'ens egen afgørelse: kandidat-backloggen er **ude** af indbakken, kun
    tællingen er med, fordi «1.896 poster ville drukne den dag ét». Men tallet
    skal så faktisk VÆRE der.

    Målt 4/10-2026: `Kilder.backlog_tal` stod som `lambda: 0`, altså den
    standard jeg skrev da jeg byggede klassen. Linjen «Backlog: N → …» har
    derfor aldrig stået i en visning. Det er den samme fejl som de tre andre i
    dette spor — en korrekt mekanisme uden en kilde — og den er min.

    Instrument-fundene er den store: 2.259 åbne, den ældste set 23/6-2026.
    De hører IKKE som poster (samme argument som kandidaterne), men et tal
    uden en adresse er ingen oplysning, og et tal der altid er nul er værre:
    det siger at der ikke er noget.
    """
    try:
        from core.runtime.db_core import connect
        with connect() as conn:
            r = conn.execute(
                "SELECT count(*) FROM central_instrument_findings "
                "WHERE status = 'open'").fetchone()
        return int(r[0] or 0) if r else 0
    except Exception as exc:  # noqa: BLE001
        # Et tal vi ikke kan laese er ikke nul. Fald til 0 betyder «ingen
        # backlog-linje», hvilket er aerligt — men fejlen skal ses, ellers
        # ser en tabel der mangler ud som en tom backlog.
        logger.warning("inbox_view: kunne ikke taelle backloggen: %s", exc)
        return 0


def _aegte_backlog_handling_tal() -> int:
    """Hvor mange af backloggen der FAKTISK kræver handling.

    Målt 3/11-2026: linjen sagde «Backlog: 2516 kandidat-forslag», mens
    instrumentets egen beslutning var at 0 af dem krævede handling — kun
    score >= `_PROPOSAL_THRESHOLD` bliver et forslag, resten er bevidst
    «note». Tallet var ikke forkert, men dets betydning var: en linje der
    ser ud som en kø paa 2516 opgaver, naar koen er tom, er samme slags
    tavshed som et nul der skjuler en backlog — bare spejlvendt.

    Derfor to tal: hvor mange der findes, og hvor mange der kraever noget.
    Tærsklen læses fra instrumentet selv, saa de to ikke kan drive fra
    hinanden.
    """
    try:
        from core.services.central_instrument import _PROPOSAL_THRESHOLD
        taerskel = int(_PROPOSAL_THRESHOLD)
    except Exception:  # noqa: BLE001
        taerskel = 3
    try:
        from core.runtime.db_core import connect
        with connect() as conn:
            r = conn.execute(
                "SELECT count(*) FROM central_instrument_findings "
                "WHERE status = 'open' AND score >= ?", (taerskel,)).fetchone()
        return int(r[0] or 0) if r else 0
    except Exception as exc:  # noqa: BLE001
        logger.warning("inbox_view: kunne ikke taelle handlings-backloggen: %s", exc)
        return 0


def _aegte_proces_lever(pid: int | None) -> bool | None:
    """Lever processen? `None` = kan ikke afgøres HER.

    Forældreløs kræver pålideligt procesbevis fra den SAMME host. Et job på en
    utilgængelig operator-maskine er `status_ukendt`, ikke bevist dødt — og det
    er forskellen mellem «ryd op» og «du må kigge selv».
    """
    if not pid:
        return None
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:  # processen findes IKKE — bevist doed
        return False
    except PermissionError:  # findes, men en anden brugers — den LEVER
        return True
    except Exception as exc:  # noqa: BLE001
        # Alt andet er «kan ikke afgoeres»: en ugyldig pid, en kerne der
        # naegter, en host vi ikke naar. Det er sin EGEN klasse, og den maa
        # ikke blive «doed» — forskellen er «ryd op» mod «du maa kigge selv».
        logger.debug("inbox_view: proces-bevis for pid %r kunne ikke afgoeres: %s",
                     pid, exc)
        return None
    return True


def _std_poster(b: str) -> list[dict[str, Any]]:
    return _aegte_poster(b)


def _std_side_opgaver(b: str) -> list[dict[str, Any]]:
    return _aegte_side_opgaver(b)


def _std_vaekninger(b: str) -> list[dict[str, Any]]:
    return _aegte_vaekninger(b)


def _std_jobs(b: str) -> list[dict[str, Any]]:
    return _aegte_jobs(b)


def _std_godkendelser(b: str) -> list[dict[str, Any]]:
    return _aegte_godkendelser(b)


def _std_proces_lever(p: int | None) -> bool | None:
    return _aegte_proces_lever(p)


def _std_turens_wakeup_id() -> str:
    return ""


def _std_backlog_tal() -> int:
    return _aegte_backlog_tal()


def _std_backlog_handling_tal() -> int:
    return _aegte_backlog_handling_tal()


def _std_planlagte(_b: str) -> list[dict[str, Any]]:
    return []


def _std_gentagende(_b: str) -> list[dict[str, Any]]:
    return []


@dataclass(slots=True)
class Kilder:
    """Rene, bruger-afgrænsede læsninger. Ingen af dem muterer.

    Standardværdierne er SENT bundne gennem modul-wrappers (`_std_*`), så en
    patch af `inbox_view._aegte_*` stadig slår igennem i den rene renderer, og
    scope-laget kan skelne urørte standardkilder fra eksplicit injicerede
    server-læsere.
    """
    poster: Callable[[str], list[dict[str, Any]]] = field(
        default=_std_poster)
    side_opgaver: Callable[[str], list[dict[str, Any]]] = field(
        default=_std_side_opgaver)
    vaekninger: Callable[[str], list[dict[str, Any]]] = field(
        default=_std_vaekninger)
    jobs: Callable[[str], list[dict[str, Any]]] = field(
        default=_std_jobs)
    godkendelser: Callable[[str], list[dict[str, Any]]] = field(
        default=_std_godkendelser)
    proces_lever: Callable[[int | None], bool | None] = field(
        default=_std_proces_lever)
    #: Vækningen der startede DENNE tur. Skal komme fra dispatcherens
    #: registrerede årsag — ikke gættes fra den seneste fyrede vækning, for så
    #: ville en tur han selv startede arve en tilfældig vækning som sin grund.
    turens_wakeup_id: Callable[[], str] = field(
        default=_std_turens_wakeup_id)
    backlog_tal: Callable[[], int] = field(
        default=_std_backlog_tal)
    #: Hvor mange af backloggen der kraever handling (score over taersklen).
    #: `backlog_tal` er hvor mange der FINDES — to tal, fordi et enkelt tal
    #: ikke kan sige begge ting uden at lyve om den ene.
    backlog_handling_tal: Callable[[], int] = field(
        default=_std_backlog_handling_tal)
    planlagte: Callable[[str], list[dict[str, Any]]] = field(
        default=_std_planlagte)
    gentagende: Callable[[str], list[dict[str, Any]]] = field(
        default=_std_gentagende)


# ── Postens seks felter ─────────────────────────────────────────────────────

def _indenfor_workspace(
    sti: str,
    bruger_id: str,
    *,
    workspace_navn: str | None = None,
) -> bool:
    """Må stien vises? Uden for brugerens autoriserede workspace: nej.

    Global Constraint: «En sti må ikke læses uden for brugerens autoriserede
    workspace.» Posten vises stadig — stien gør ikke. En absolut sti uden for
    workspacet er netop den vej en anden brugers krypterede mappe kunne blive
    navngivet i Bjørns indbakke.
    """
    s = str(sti or "").strip()
    if not s:
        return False
    if ".." in s.split("/"):
        return False
    if not s.startswith("/"):
        return True            # relativ sti = inde i arbejdsområdet
    if workspace_navn is not None:
        navn = str(workspace_navn or "").strip()
    else:
        try:
            from core.identity.workspace_context import current_workspace_name
            navn = str(current_workspace_name() or "").strip()
        except Exception:  # noqa: BLE001 — kan vi ikke afgøre det, viser vi ikke stien
            return False
    if not navn:
        return False
    normaliseret = os.path.normpath(s)
    base = f"/home/bs/.jarvis-v2/workspaces/{navn}"
    if normaliseret == base or normaliseret.startswith(base + "/"):
        return True
    # 27/10-2026: AGENT-ARTEFAKTER er systemets EGNE filer, ikke en anden
    # brugers workspace. Uden denne gren blev hver agent-leverance skjult i
    # visningen: `scout_inbox_delivery` satte den korrekte absolutte sti, og
    # `_indenfor_workspace` tømte den igen — målt på post 8144, hvor filen
    # fandtes og stien var rigtig, men `vis_sti` var False.
    #
    # Grænsen er ikke svækket: stien skal ligge under `state/agent-artifacts/`,
    # som kun runtime skriver til, og `..` er allerede afvist ovenfor. Det
    # bevarer præcis det constraint'et værner — at en ANDEN BRUGERS mappe ikke
    # kan navngives i Bjørns indbakke.
    if normaliseret.startswith("/home/bs/.jarvis-v2/state/agent-artifacts/"):
        return True
    return False


def _ejer_id() -> str:
    """Ejerens id — ÉN definition, i `inbox_state`. Aldrig en kopi her."""
    try:
        from core.services.inbox_state import _ejer_id as _id
        return _id()
    except Exception as exc:  # noqa: BLE001
        # Kan ejeren ikke oploeses, viser vi INGEN ejerloese poster. Det er
        # den sikre retning: husets aktivitet maa hellere mangle i hans
        # indbakke end staa i en andens.
        logger.warning("inbox_view: kunne ikke oploese ejeren: %s", exc)
        return ""


def _min_post(r: dict[str, Any], bruger_id: str) -> bool:
    """Er denne rå kilde-post min?

    En post med en ANDEN ejer slippes aldrig — en fremmed ejer er et databrud.

    En post UDEN ejer slipper kun igennem til **ejeren**. Det er en rettelse,
    målt 4/10-2026: min egen isolations-test gav otte rækker i
    `en-anden-bruger`s visning —

        overnight-temp-monitor, overnight-temp-watch, proc, watch-clock,
        dealwork-worker, grid-bot, superteam-scanner, toku-poller

    — alle ægte baggrundsjob fra denne maskine. `not uid` betød «hører til
    ALLE», og ejerløs er ikke undtagelsen her, det er normen: `visible_runs`
    har tomt `user_id` i alle 1037 rækker, `costs` i alle 16.695. Så
    asymmetrien var ikke «ejerløse poster får [ukendt]» — den var «husets
    samlede aktivitet står i hver brugers indbakke».

    Begrundelsen for faldet holder stadig, bare ikke for alle: `list_wakeups()`
    ER global, og skjulte vi de ejerløse for ejeren, forsvandt reel tilstand
    fra hans flade. Derfor går de til ham og kun ham. `_indenfor_workspace`
    dækkede kun STIERNE; beskrivelserne stod der frit.
    """
    uid = str(r.get("user_id") or r.get("bruger_id") or "").strip()
    if uid:
        return uid == bruger_id
    return bruger_id == _ejer_id()


def _dubletter_sammen(poster: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Grupper PRÆSENTATIONEN på (kildetype, beskrivelse) — bevar alle id'er.

    Dublet-tællingen må ikke erstatte identiteten: tre reelle vækninger har hver
    sit id og kan fyre eller annulleres selvstændigt. Lighed på (type,
    beskrivelse) er et FORSLAG om dublet, ikke et bevis — derfor bæres alle tre
    `kilde_ider` med, og afgørelser rammer stadig den enkelte.
    """
    ud: list[dict[str, Any]] = []
    indeks: dict[tuple[str, str], int] = {}
    for p in poster:
        # Grupper paa den AFKORTEDE beskrivelse. Maalt 3/10: 174 fyrede
        # «Resume interrupted visible run <id>»-vaekninger blev IKKE grupperet,
        # fordi hvert id er unikt i den GEMTE tekst — men de er den samme sag,
        # og i linjen ser de ens ud. En gruppering der ikke samler dem lader
        # husets stoej fylde hele sektionen.
        n = (str(p.get("kildetype") or ""),
             _kort(str(p.get("beskrivelse") or ""), _BESKRIVELSE_LOFT))
        if not n[1]:
            ud.append(p)        # uden beskrivelse er der intet at gruppere på
            continue
        i = indeks.get(n)
        if i is None:
            indeks[n] = len(ud)
            ud.append(p)
            continue
        g = ud[i]
        g["dubletter"] += 1
        g["kilde_ider"].append(p["id"])
        # BYG linjen om fra grundformen. Foerste udgave TILFOEJEDE til den
        # forrige, og med rigtige data stod der
        # «… booket 2 gange booket 3 gange booket 4 gange» — én gang per
        # dublet. 38 groenne tests saa det ikke, fordi de alle havde praecis
        # TRE dubletter og testede antallet, ikke teksten.
        grund = g.get("_grundlinje")
        if grund is None:
            grund = g["linje"].replace(g["ejer_maerke"], "").rstrip()
            g["_grundlinje"] = grund
        g["linje"] = _kort(
            f"{grund}  booket {g['dubletter']} gange  {g['ejer_maerke']}",
            _LINJE_LOFT)
    return ud


# ── Opgave 10: loft og rangorden ────────────────────────────────────────────
#
# BESLUTNINGEN (trin 1): **8 linjer per sektion, ældste først**, og den
# blokerende sektion har INTET loft.
#
# Hvorfor et loft overhovedet: argumentet der udelukkede kandidat-backloggen
# («1.896 poster ville drukne den dag ét») gælder også INDE i sektionerne. Seks
# sektioner uden loft er den samme kurve, bare senere.
#
# Hvorfor ældste først: forfald er postens vigtigste egenskab, og en post der
# har ventet tre dage er mere presserende end en der kom i morges. Sortering på
# «mest handlingskrævende» ville kræve en rangering vi ikke har målt endnu.
#
# Hvorfor «VENTER PÅ DIG» er undtaget: en SKJULT blokerende post er en usynlig
# blokering. Et gate-loft blev afvist af samme grund — «rammes et loft af støj,
# er den vigtige post den der falder udenfor». Et visnings-loft er kun
# forsvarligt fordi det SIGER hvor mange der er skjult; dér hvor det ikke kan
# sige det meningsfuldt, gælder det ikke.
_SEKTION_LOFT: Final[int] = 8

#: Sektioner uden loft. To, og de er undtaget af HVER SIN grund.
#:
#: `venter_paa_dig`: en SKJULT blokerende post er en usynlig blokering.
#:
#: `beslutninger` (5/10-2026): sektionen kan ikke gate, men den er det ENESTE
#: sted alle beslutnings-id'er står. Beslutnings-gaten viser de 12 værste og
#: skriver «… og N flere under tærsklen» uden at kunne navngive resten — og der
#: findes ingen anden flade hvor de kan slås op og lukkes. Målt 5/10: 42 poster
#: stod der, og de 30 der ikke nåede gaten havde ingen anden adresse. Et loft
#: her ville skjule ADRESSER, ikke støj.
_UDEN_LOFT: Final[frozenset[str]] = frozenset(
    {"venter_paa_dig", "beslutninger"})


def _ordn(poster: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Ældste først, med id som sekundær nøgle.

    Den sekundære nøgle er ikke pynt: poster med SAMME alder ville ellers
    flakke mellem ture, og en visning der flakker buster prompt-cachen fra sit
    eget sted og alt efter den. `None` i alder sorterer sidst — et uparsabelt
    tidsstempel skal ikke kunne snige sig øverst.
    """
    return sorted(
        poster,
        key=lambda p: (-(p.get("alder_dage") if p.get("alder_dage") is not None else -1),
                       str(p.get("id") or "")))


def _med_loft(navn: str, poster: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """(viste, skjulte). Et loft der ikke siger hvad det skjuler er selv en tavshed."""
    vist, skjult, _blok, _ordnet = _med_loft_detaljer(navn, poster)
    return vist, skjult


def _med_loft_detaljer(
    navn: str,
    poster: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], int, int, list[dict[str, Any]]]:
    """(viste, skjulte, blokerende_skjulte, ordnet)."""
    ordnet = _ordn(poster)
    if navn in _UDEN_LOFT or len(ordnet) <= _SEKTION_LOFT:
        return ordnet, 0, 0, ordnet
    skjulte_poster = ordnet[_SEKTION_LOFT:]
    blokerende_skjult = sum(
        1 for p in skjulte_poster if bool(p.get("kraever_handling"))
    )
    return ordnet[:_SEKTION_LOFT], len(skjulte_poster), blokerende_skjult, ordnet


# ── Visningen ───────────────────────────────────────────────────────────────

def _render_indbakke(
    bruger_id: str,
    *,
    nu_ts: float,
    alle_poster: list[dict[str, Any]],
    side_opgaver_raekker: list[dict[str, Any]],
    vaekning_raekker: list[dict[str, Any]],
    job_raekker: list[dict[str, Any]],
    godkendelse_raekker: list[dict[str, Any]],
    planlagte_raekker: list[dict[str, Any]],
    gentagende_raekker: list[dict[str, Any]],
    proces_lever: Callable[[int | None], bool | None],
    turens_wake: str = "",
    planlagte_vaek_ids: set[str] | None = None,
    afgjorte_vaek_ids: set[str] | None = None,
    ekstra_afgjorte: set[str] | None = None,
    inkluder_sideopgaver: bool = True,
    filter_min_post: bool = False,
    backlog_tal: int | None = None,
    backlog_handling_tal: int | None = None,
    workspace_navn: str | None = None,
    kilde_meta: dict[int, dict[str, Any]] | None = None,
    group_similar_titles: bool = True,
    apply_caps: bool = True,
) -> dict[str, Any]:
    """Delt ren renderer til indbakke-sektioner. Kaldes efter scope-filter."""
    nu = float(nu_ts)
    planlagte_vaek_ids = set(planlagte_vaek_ids or ())
    afgjorte_vaek_ids = set(afgjorte_vaek_ids or ())

    vakte: list[dict[str, Any]] = []
    venter_paa_dig: list[dict[str, Any]] = []
    beslutninger: list[dict[str, Any]] = []
    i_gang: list[dict[str, Any]] = []
    paa_vej: list[dict[str, Any]] = []
    planlagte: list[dict[str, Any]] = []
    venter_paa_bjorn: list[dict[str, Any]] = []
    sideopgaver: list[dict[str, Any]] = []
    # Genstarter har deres EGEN sektion (25/10-2026).
    #
    # Målt: 15 `genstart`-poster lå `aaben` i `inbox_items`, de ældste siden
    # 18/10 — skrevet korrekt under Bjørns id, men `genstart` blev nævnt NUL
    # gange i denne fil. Kilden skrev, visningen læste ikke: samme form som
    # de tre foregående fejl i dette spor. Prisen var at jeg efter en genstart
    # startede i en ny samtale uden at vide at genstarten var sket — Bjørn
    # 25/10: «bekræftelse af genstart i prompten efter genstart».
    #
    # De hører IKKE i «VENTER PÅ DIG»: en genstart er noget jeg skal VIDE,
    # ikke noget nogen skal svare på. Uden denne gren faldt de i den sektion
    # fordi `verificeret_ejer` er `ukendt` — genstarten har intet levende run
    # at verificere imod.
    genstarter: list[dict[str, Any]] = []

    # REFERATER (13/11-2026). Bjørn: «hjerte slag eller initativ køen behøvs
    # ikk at ligge i chat view nødvendigvis.. de kunne lande i din inbak og
    # lade værnet der styre inboxen sørge for du fortæller når der er noget
    # nyt». Et referat fra et baggrundsrun er noget jeg skal VIDE — ikke noget
    # nogen skal svare på, og ikke en blokering. Uden denne gren faldt de i
    # «VENTER PÅ DIG» (ejer=jarvis, ikke-gatende → else-grenen), præcis den
    # samme løgn om postens art som `decision` blev reddet fra 5/10.
    referater: list[dict[str, Any]] = []

    # ORIENTERING (1/12-2026). Målt: 10 åbne poster stod i «VENTER PÅ DIG» —
    # 7 `run_closure`, 2 `background_attention` og 1 `vaekning` — og ALLE
    # havde `kraever_handling=0`. De stod der, fordi else-grenen kun så på
    # EJEREN: alt der ikke var Bjørns eget gik i den sektion der pr. definition
    # betyder «noget nogen skal svare på». Kildetyperne står alle i
    # `IKKE_GATENDE_KILDETYPER`, så gaten kunne aldrig nægte på dem — kun
    # overskriften løj. Orientering er ikke en opgave.
    orientering: list[dict[str, Any]] = []

    turens_wake = str(turens_wake or "").strip()

    # ── Afgjorte poster, ÉT sted ──────────────────────────────────────────
    #
    # Jarvis' review 4/10-2026. Han lukkede tre poster; vækningen forsvandt,
    # men de to jobs stod der stadig som `fejlet`. Vækningen forsvandt kun
    # fordi `mark_wakeup_consumed` ændrer vækningens EGEN status i kilden —
    # job-grenen læste jobbets status og konsulterede aldrig `inbox_items`.
    # `drop` skrev altså en afgørelse visningen ikke læste.
    #
    # Det er samme form som de tre foregående fejl i dette spor, bare
    # spejlvendt: dér manglede en skriver og en læser, her læses der et andet
    # sted end der skrives.
    #
    # Derfor ÉT sæt, brugt af hver kilde-gren. En ny kilde der tilføjes senere
    # skal bruge `_er_afgjort` — og `tests/test_inbox_view.py` måler det for
    # hver gren, så et hul i den næste ikke kan være tavst.
    afgjorte: set[str] = {
        str(p.get("id") or "") for p in alle_poster
        if str(p.get("status") or "") != db_inbox.STATUS_AABEN
    } | {str(x) for x in (ekstra_afgjorte or ()) if str(x)}

    def _er_afgjort(kilde_id: str) -> bool:
        """Har nogen truffet en afgørelse om denne post?

        Alle terminale tilstande tæller — `done`, `drop`, `udloebet` og
        `afsluttet_af_kilde`. Dækkede den kun `done`/`drop`, ville en udløbet
        post stå for evigt, og Opgave 8's hele formål var at den ikke skulle.
        """
        return kilde_id in afgjorte

    seen_occurrences: set[tuple[str, str, str]] = set()

    def _occurrence_key(raekke: dict[str, Any]) -> tuple[str, str, str] | None:
        if not kilde_meta:
            return None
        meta = kilde_meta.get(id(raekke))
        if not meta:
            return None
        sk = str(meta.get("source_kind") or "").strip()
        sid = str(meta.get("source_id") or "").strip()
        oid = str(meta.get("occurrence_id") or "").strip()
        return (sk, sid, oid) if (sk and sid and oid) else None

    def _claim_occurrence(raekke: dict[str, Any]) -> bool:
        if group_similar_titles:
            return True
        key = _occurrence_key(raekke)
        if key is None:
            return True
        if key in seen_occurrences:
            return False
        seen_occurrences.add(key)
        return True

    # Sideopgaver er en projektion af deres eget lager. Der skrives ingen
    # inbox_items-række, og hverken læsning eller statusmapping muterer kilden.
    if inkluder_sideopgaver:
        navne = {
            "pending": "venter", "queued": "kø", "activated": "starter",
            "running": "i gang", "paused": "pauset", "blocked": "blokeret",
            "failed": "fejlet",
        }
        for t in side_opgaver_raekker:
            status = navne.get(str(t.get("status") or ""))
            sid = str(t.get("side_task_id") or _meta_source_id(t, kilde_meta) or "").strip()
            if not status or not sid or not _claim_occurrence(t):
                continue
            from core.services.side_tasks import sove_tekst
            # (2/12-2026) En opgave der blev sat på pause fordi en AGENT
            # sluttede, må ikke se ud som en hvilken som helst pauset opgave.
            # `frigiv_for_assignment` frigiver den med vilje uden at lukke den
            # — agentens egen påstand om succes er ikke bevis — men indtil nu
            # stod der kun «pauset», og reviewet faldt ud af opmærksomheden.
            # Målt 2/12: fem opgaver var reelt løst men stod åbne, og tre
            # agenter blev dræbt uden at nogen samlede deres diffs op.
            # Markøren gør den tavse gæld synlig på linjen, uden at opfinde
            # en ny mekanisme eller en ny status.
            agent_review = ""
            if (str(t.get("status") or "") in ("paused", "failed")
                    and str(t.get("lukket_af") or "") == "runtime"
                    and str(t.get("assignment_id") or "")):
                agent_review = "agent sluttede — review mangler"
            p = _post(
                post_id=sid, status=status, kildetype="side_task",
                beskrivelse=str(t.get("title") or ""),
                ejer=db_inbox.EJER_JARVIS, nu_ts=nu,
                udfald=agent_review,
                alder_dage=_alder_dage(str(t.get("created_at") or ""), nu),
                # Timeren (16/10-2026): en sovende opgave er stadig ÅBEN — den
                # skal ses, men den må ikke læses som noget der skal tages nu.
                # Teksten kommer fra `sove_tekst`, så formen ikke findes i to
                # kopier; `_post` lægger den ind i selve linjen.
                tid_tekst=sove_tekst(t),
            )
            p["kraever_handling"] = False  # udsat arbejde må ikke gate aktuelle tools
            p["session_id"] = str(t.get("arbejds_session") or "")
            p["run_id"] = str(t.get("arbejds_run_id") or "")
            _tilfoej_kilde_meta(p, t, kilde_meta, kilde_id=sid)
            sideopgaver.append(p)

    # 1. De durable poster. DE er sandheden om hvad der kræver handling —
    #    kilderne nedenfor bidrager med tilstand, ikke med gating.
    for p in alle_poster:
        if p.get("status") != db_inbox.STATUS_AABEN:
            continue
        # Kilden kan have afgjort posten UDEN at rækken blev lukket. Den
        # durable række er skrevet ved bookingen og opdateres ikke af kilden
        # selv — se `afgjorte_vaekning_ids` for det maalte tilfælde.
        if (str(p.get("kildetype") or "") == "wakeup"
                and str(p.get("kilde_id") or "") in afgjorte_vaek_ids):
            continue
        if not _claim_occurrence(p):
            continue
        # Keep the open source row. Only the rendered follow-up waits for proof.
        waiting = (kilde_meta or {}).get(id(p), {}).get("awaiting_evidence") is True
        sti = str(p.get("output_sti") or "")
        vis_sti = _indenfor_workspace(
            sti, bruger_id, workspace_navn=workspace_navn)
        post = _post(
            post_id=str(p["id"]), status="venter" if waiting else str(p.get("status") or ""),
            beskrivelse=str(p.get("beskrivelse") or ""),
            ejer=str(p.get("verificeret_ejer") or db_inbox.EJER_UKENDT),
            kildetype=str(p.get("kildetype") or ""),
            output_sti=sti if vis_sti else "",
            output_bytes=p.get("output_bytes"),
            har_artefakt=bool(sti) and vis_sti,
            alder_dage=_alder_dage(str(p.get("created_at") or ""), nu),
            forfalden_dage=None if waiting else _alder_dage(str(p.get("created_at") or ""), nu),
            bloker=bool(p.get("bloker")),
            # Udløb er BEREGNET (Opgave 8), og den læses fra `db_inbox` — ikke
            # genberegnet her. To definitioner af «død» ville drive fra
            # hinanden på præcis samme måde som to definitioner af «venter»
            # gjorde det 4/10.
            udloebet=bool(p.get("udloebet")) or db_inbox.er_udloebet(p),
            importance=str(p.get("importance") or "normal"),
            vist_at=str(p.get("vist_at") or ""),
            created_at=str(p.get("created_at") or ""),
            nu_ts=nu,
        )
        # Rækkens EGET flag er sandheden — samme kolonne gaten læser. `_post`
        # udleder flaget af ejer + kildetype, hvilket er rigtigt for kilder
        # uden en række; men for en række gav to udledninger to svar. Målt
        # 1/12-2026: `vaekning` bar `kraever_handling=0` i basen (skriverens
        # egen regel: «den må ikke nægte en mutation»), mens visningen
        # udledte «ja» af ejer=jarvis. Én definition, hentet fra skriveren.
        post["kraever_handling"] = (
            bool(p.get("kraever_handling"))
            and not (bool(p.get("udloebet")) or db_inbox.er_udloebet(p)))
        _tilfoej_kilde_meta(
            post, p, kilde_meta, kilde_id=str(p.get("kilde_id") or ""))
        if post["id"] == turens_wake:
            vakte.append(post)
        # En vækning der stadig er PLANLAGT venter ikke på nogen. Dens række
        # findes allerede ved bookingen, så uden denne gren stod hver vækning
        # jeg booker til mig selv i VENTER PÅ DIG — og gatede — før den havde
        # fyret. Sektion 2's egen regel siger det samme; den sprang bare over,
        # fordi rækken kom først.
        if (str(p.get("kildetype") or "") == "wakeup"
                and str(p.get("kilde_id") or "") in planlagte_vaek_ids):
            paa_vej.append(post)
        elif str(p.get("kildetype") or "") == "genstart":
            # Egen sektion — se `genstarter` ovenfor. `kraever_handling` er
            # allerede falsk: `genstart` står i `IKKE_GATENDE_KILDETYPER`, så
            # posten kan aldrig nægte en mutation. Den skal bare SES.
            genstarter.append(post)
        elif str(p.get("kildetype") or "") == "decision":
            # Beslutnings-posterne har deres EGEN sektion (5/10-2026).
            #
            # Målt samme dag: 42 åbne `dec_*`-poster stod i «VENTER PÅ DIG» —
            # den eneste sektion der pr. definition betyder «noget DU skal
            # svare på». De kan ikke gate (`decision` står i
            # `IKKE_GATENDE_KILDETYPER`, og rækken bærer `kraever_handling=0`),
            # så de låste ingenting. De lå bare under en overskrift der løj om
            # hvad de var — og de druknede de poster der FAKTISK kunne blokere.
            #
            # Det er postens ART der afgør sektionen, ikke dens ejer: en
            # beslutning er min egen forpligtelse, også når nogen har flagget
            # den. Ejer-grenen nedenfor betyder «min at MINDES om», og en
            # beslutning er ikke noget Bjørn skylder at svare på.
            beslutninger.append(post)
        elif str(p.get("kildetype") or "") in ("digest", "autonomt_run"):
            # Rapporten om et afsluttet baggrundsrun. Den er ORIENTERING:
            # `digest` står i `IKKE_GATENDE_KILDETYPER`, så den kan aldrig
            # nægte en mutation, og den skal derfor heller ikke stå under en
            # overskrift der siger at nogen venter på et svar.
            referater.append(post)
        elif post["ejer"] == db_inbox.EJER_BRUGER:
            # BJØRNS post er MIN at minde HAM om — ikke min at udføre.
            #
            # Målt 4/10-2026: uden denne gren gik HVER åben post i
            # `venter_paa_dig`, uanset ejer. Bjørn: «den skal skelne dine og
            # mine — så du ved hvad er til dig og hvad er til dig du skal
            # minde mig om.» Og overskriften løj for den ene læser: i prompten
            # betyder «dig» MIG, i `inbox`-værktøjet betyder den HAM — samme
            # streng, modsat betydning. Ejer-mærket fandtes hele tiden på
            # linjen; det var SEKTIONEN der ikke fulgte det.
            venter_paa_bjorn.append(post)
        elif post["kraever_handling"]:
            # KUN poster der faktisk kan nægte en mutation hører her. Målt
            # 1/12-2026 stod 10 poster med `kraever_handling=0` under den
            # overskrift, fordi grenen kun så på EJEREN: `run_closure`,
            # `background_attention` og `vaekning` er alle husets orientering,
            # og ingen af dem kan gate.
            venter_paa_dig.append(post)
        else:
            orientering.append(post)

    # 2. Vækninger. `pending` → PÅ VEJ; `fired` uden kvittering → VENTER PÅ DIG.
    for r in vaekning_raekker:
        # DOBBELT bruger-filter, med vilje i den rene renderer; i den offentlige
        # scoped vej er hver række allerede verificeret gennem M1-autoritet.
        if filter_min_post and not _min_post(r, bruger_id):
            continue
        wid = str(r.get("wakeup_id") or _meta_source_id(r, kilde_meta) or "").strip()
        if not wid or _er_afgjort(wid):
            continue                      # afgjort — uanset hvad kilden siger
        if not group_similar_titles and _occurrence_key(r) is not None:
            if not _claim_occurrence(r):
                continue
        elif any(wid in p["kilde_ider"] or p.get("kilde_id") == wid
                 for p in venter_paa_dig + paa_vej + venter_paa_bjorn + orientering):
            continue                      # den durable post bærer den allerede
        st = str(r.get("status") or "")
        if st not in ("pending", "fired"):
            continue
        ejer = (db_inbox.EJER_JARVIS if str(r.get("user_id") or "") == bruger_id
                else db_inbox.EJER_UKENDT)
        forfald = _alder_dage(str(r.get("fired_at") or ""), nu) if st == "fired" else None
        post = _post(
            post_id=wid, status=st, kildetype="wakeup",
            beskrivelse=str(r.get("prompt") or r.get("reason") or ""),
            ejer=ejer, forfalden_dage=forfald,
            alder_dage=_alder_dage(str(r.get("scheduled_at") or ""), nu),
            tid_tekst=("fyrede " + str(r.get("fired_at") or "")[11:16]) if st == "fired" else "",
            nu_ts=nu)
        _tilfoej_kilde_meta(post, r, kilde_meta, kilde_id=wid)
        (venter_paa_dig if st == "fired" else paa_vej).append(post)
        if wid == turens_wake:
            vakte.append(post)

    # 3. Jobs. Et dødt job må IKKE stå som «kører» — men «kan ikke afgøres» er
    #    sin egen klasse, ikke et bevis på død.
    for j in job_raekker:
        if filter_min_post and not _min_post(j, bruger_id):
            continue
        jid = str(j.get("id") or _meta_source_id(j, kilde_meta) or "").strip()
        if not jid or _er_afgjort(jid):
            # DEN fejl Jarvis fandt. Uden denne linje stod et droppet job som
            # `fejlet` for evigt, fordi grenen kun saa jobbets egen status.
            continue
        if not group_similar_titles and _occurrence_key(j) is not None:
            if _occurrence_key(j) in seen_occurrences:
                continue
        elif any(jid in p["kilde_ider"] or p.get("kilde_id") == jid
                 for p in venter_paa_dig):
            continue
        st = str(j.get("status") or "")
        sek = int(j.get("sekunder") or 0)
        try:
            lever = proces_lever(j.get("pid"))
        except Exception as exc:  # noqa: BLE001
            logger.debug("inbox_view: proces_lever fejlede for %r: %s", jid, exc)
            lever = None
        exit_kode = j.get("exit_code")
        udfald = "" if exit_kode in (None, "") else f"exit {exit_kode}"
        sti = str(j.get("output_sti") or j.get("output") or "")
        vis_sti = _indenfor_workspace(
            sti, bruger_id, workspace_navn=workspace_navn)
        faelles = {
            "post_id": jid, "kildetype": "job",
            "beskrivelse": str(j.get("navn") or j.get("beskrivelse") or ""),
            "ejer": db_inbox.EJER_UKENDT, "udfald": udfald,
            "output_sti": sti if vis_sti else "",
            "output_bytes": j.get("output_bytes"),
            "har_artefakt": bool(sti) and vis_sti, "nu_ts": nu,
        }
        # Et job UDEN pid er et KALD, ikke en proces — og `_tool_jobs`' egen
        # kontrakt er «Uparret = kører stadig». `lever is None` betyder derfor
        # to ting, og det er `pid` der skiller dem:
        #
        #   * MED pid, som ikke kan ses herfra (supervisor/operator på en host
        #     vi ikke kan nå) → «kan ikke afgøres» er det RIGTIGE svar.
        #   * UDEN pid → der er intet at spørge om. Grenen er en tautologi, og
        #     hvert kørende kald lander i «VENTER PÅ DIG» med et epoch i id'et,
        #     hvor `drop` aldrig kan ramme det.
        #
        # Kilden på listen, ikke navnet: `tool`, `tool_operator`, `agent`,
        # `shell` og `shell_operator` bærer alle `pid: None` og rammes derfor
        # af samme fejl. Målt 4/10-2026: `venter_paa_dig:
        # [('bash#1791092371','status_ukendt')]`, `i_gang: []` — og `== "tool"`
        # slap `tool_operator` forbi, som er netop den vej desk-broen bruger.
        er_kald = not j.get("pid")
        job_post: dict[str, Any] | None = None
        job_sektion: list[dict[str, Any]] | None = None
        if st in ("kører", "running") and er_kald:
            job_post = _post(status="koerer", **faelles)
            job_sektion = i_gang
        elif st in ("kører", "running") and lever is False and sek >= _FORAELDRELOES_EFTER_S:
            job_post = _post(status="foraeldreloes", **faelles)
            job_sektion = venter_paa_dig
        elif st in ("kører", "running") and lever is None:
            job_post = _post(status="status_ukendt", **faelles)
            job_sektion = venter_paa_dig
        elif st in ("kører", "running"):
            job_post = _post(status="koerer",
                             tid_tekst=f"{sek // 60}m" if sek else "", **faelles)
            job_sektion = i_gang
        elif udfald and str(exit_kode) not in ("0",):
            job_post = _post(status="fejlet", **faelles)
            job_sektion = venter_paa_dig
        if job_post is not None and job_sektion is not None:
            if not _claim_occurrence(j):
                continue
            _tilfoej_kilde_meta(job_post, j, kilde_meta, kilde_id=jid)
            job_sektion.append(job_post)

    # 4. Planlagte engangsopgaver → PÅ VEJ. Gentagende → PLANLAGTE.
    #    De er adskilt fordi `scheduled_tasks` fyrer ÉN gang mens
    #    `recurring_tasks` har interval og næste affyring. Blandedes de, ville
    #    indbakken overdrive hvor meget der venter — og så bliver den noget man
    #    lukker i stedet for at læse.
    for t in planlagte_raekker:
        tid = str(t.get("id") or _meta_source_id(t, kilde_meta) or "").strip()
        if _er_afgjort(tid) or not _claim_occurrence(t):
            continue
        post = _post(
            post_id=tid, status=str(t.get("status") or "planlagt"), kildetype="scheduled",
            beskrivelse=str(t.get("beskrivelse") or t.get("prompt") or ""),
            ejer=db_inbox.EJER_UKENDT, nu_ts=nu)
        _tilfoej_kilde_meta(post, t, kilde_meta, kilde_id=tid)
        if t.get("status") in {"needs_reconcile", "notify_inflight"}:
            venter_paa_bjorn.append(post)
        elif t.get("status") == "accepted":
            i_gang.append(post)
        else:
            paa_vej.append(post)
    for t in gentagende_raekker:
        gid = str(t.get("id") or _meta_source_id(t, kilde_meta) or "").strip()
        if _er_afgjort(gid) or not _claim_occurrence(t):
            continue
        post = _post(
            post_id=gid, status=str(t.get("status") or "gentagende"), kildetype="recurring",
            beskrivelse=str(t.get("beskrivelse") or t.get("prompt") or ""),
            ejer=db_inbox.EJER_HUSET, nu_ts=nu,
            tid_tekst=f"hver {t.get('interval_minutes')}m" if t.get("interval_minutes") else "")
        _tilfoej_kilde_meta(post, t, kilde_meta, kilde_id=gid)
        if post.get("source_kind") == "routine" and str(post.get("occurrence_id", "")).startswith("definition:"):
            post["action"] = str(t.get("action") or "")
            post["next_occurrence"] = t.get("next_occurrence", "unknown")
        planlagte.append(post)

    # 5. Godkendelser: synlige, gater ALDRIG. Hans svartid må ikke blive
    #    Jarvis' blokering.
    for a in godkendelse_raekker:
        aid = str(
            a.get("request_id") or a.get("id") or _meta_source_id(a, kilde_meta) or ""
        ).strip()
        if _er_afgjort(aid) or not _claim_occurrence(a):
            continue
        post = _post(
            post_id=aid,
            status=str(a.get("effective_approval_state") or a.get("approval_state") or ""),
            kildetype="approval", beskrivelse=str(a.get("summary") or a.get("tool") or ""),
            ejer=db_inbox.EJER_HUSET, nu_ts=nu,
            alder_dage=_alder_dage(str(a.get("created_at") or ""), nu))
        _tilfoej_kilde_meta(post, a, kilde_meta, kilde_id=aid)
        venter_paa_bjorn.append(post)

    ud: dict[str, Any] = {
        "status": "ok",
        "bruger_id": bruger_id,
        # «VAKTE» har pr. definition nul eller én linje og behoever intet loft.
        "vakte": vakte,
    }
    if backlog_tal is not None:
        ud["backlog_tal"] = int(backlog_tal)
    if backlog_handling_tal is not None:
        ud["backlog_handling_tal"] = int(backlog_handling_tal)
    vakte_blok = sum(1 for p in vakte if bool(p.get("kraever_handling")))
    section_counts: dict[str, dict[str, int]] = {
        "vakte": {
            "shown": len(vakte),
            "hidden": 0,
            "total": len(vakte),
            "item_count": sum(int(p.get("dubletter") or 1) for p in vakte),
            "blockers_shown": vakte_blok,
            "blockers_hidden": 0,
            "blockers_total": vakte_blok,
        }
    }
    def _afslut_sektion(
        navn: str, poster: list[dict[str, Any]], *, grupper: bool
    ) -> tuple[list[dict[str, Any]], int, int, list[dict[str, Any]]]:
        kilde = _dubletter_sammen(poster) if grupper else poster
        if apply_caps:
            return _med_loft_detaljer(navn, kilde)
        ordnet = _ordn(kilde)
        return ordnet, 0, 0, ordnet

    # Faktiske opgaver grupperes ikke på titel: to ens titler kan have hver
    # sin kilde og afgørelse. Dedupe sker ved finding_key ved oprettelsen.
    vist_side, skjulte_sideopgaver, blok_skjult_side, ordnet_side = _afslut_sektion(
        "sideopgaver", sideopgaver, grupper=False)
    ud["sideopgaver"] = vist_side
    if skjulte_sideopgaver:
        ud["sideopgaver_skjult"] = skjulte_sideopgaver
        ud["sideopgaver_blokerende_skjult"] = blok_skjult_side
    blok_vist_side = sum(1 for p in vist_side if bool(p.get("kraever_handling")))
    section_counts["sideopgaver"] = {
        "shown": len(vist_side),
        "hidden": skjulte_sideopgaver,
        "total": len(vist_side) + skjulte_sideopgaver,
        "item_count": sum(int(p.get("dubletter") or 1) for p in ordnet_side),
        "blockers_shown": blok_vist_side,
        "blockers_hidden": blok_skjult_side,
        "blockers_total": blok_vist_side + blok_skjult_side,
    }
    for navn, poster in (("venter_paa_dig", venter_paa_dig), ("i_gang", i_gang),
                         ("paa_vej", paa_vej), ("planlagte", planlagte),
                         ("beslutninger", beslutninger),
                         ("genstarter", genstarter),
                         ("referater", referater),
                         ("orientering", orientering),
                         ("venter_paa_bjorn", venter_paa_bjorn)):
        # Dubletter FOERST, saa loftet taeller grupper og ikke raa poster —
        # ellers kunne tre bookinger af samme vaekning spise tre af de otte
        # pladser og skubbe noget andet ud.
        vist, skjult, blok_skjult, ordnet = _afslut_sektion(
            navn, poster, grupper=group_similar_titles)
        ud[navn] = vist
        # Kun naar der ER noget skjult. «+0 mere» er en loegn i formen af et tal.
        if skjult:
            ud[f"{navn}_skjult"] = skjult
            ud[f"{navn}_blokerende_skjult"] = blok_skjult
        blok_vist = sum(1 for p in vist if bool(p.get("kraever_handling")))
        section_counts[navn] = {
            "shown": len(vist),
            "hidden": skjult,
            "total": len(vist) + skjult,
            "item_count": sum(int(p.get("dubletter") or 1) for p in ordnet),
            "blockers_shown": blok_vist,
            "blockers_hidden": blok_skjult,
            "blockers_total": blok_vist + blok_skjult,
        }
    ud["section_counts"] = section_counts
    return ud


def _byg_indbakke_ren(
    bruger_id: str,
    *,
    nu_ts: float | None = None,
    kilder: Kilder | None = None,
) -> dict[str, Any]:
    """Privat ren renderer-indgang til legacy/pure-renderer unit tests.

    Offentlige kald SKAL gaa gennem `byg_indbakke`, som haandhaever M1-scope og
    frisk kildetilladelse. Eksisterende rene renderer-tests kan opdateres til at
    importere denne funktion uden at svaekke den offentlige graense.
    """
    bruger_id = str(bruger_id or "").strip()
    if not bruger_id:
        return {"status": "fejl", "error": "bruger_id kraeves"}
    k = kilder or Kilder()
    nu = float(nu_ts if nu_ts is not None else time.time())
    alle_poster = list(k.poster(bruger_id))
    vaekning_raekker = list(k.vaekninger(bruger_id))
    planlagte_vaek_ids = {
        str(r.get("wakeup_id") or "").strip()
        for r in vaekning_raekker
        if str(r.get("status") or "") == "pending"
        and str(r.get("wakeup_id") or "").strip()
    }
    afgjorte_vaek_ids = {
        str(r.get("wakeup_id") or "").strip()
        for r in vaekning_raekker
        if str(r.get("status") or "") in _TERMINALE_VAEKNING_STATUSSER
        and str(r.get("wakeup_id") or "").strip()
    }
    inkluder_side = bruger_id == _ejer_id()
    side_raekker = list(k.side_opgaver(bruger_id)) if inkluder_side else []
    return _render_indbakke(
        bruger_id,
        nu_ts=nu,
        alle_poster=alle_poster,
        side_opgaver_raekker=side_raekker,
        vaekning_raekker=vaekning_raekker,
        job_raekker=list(k.jobs(bruger_id)),
        godkendelse_raekker=list(k.godkendelser(bruger_id)),
        planlagte_raekker=list(k.planlagte(bruger_id)),
        gentagende_raekker=list(k.gentagende(bruger_id)),
        proces_lever=k.proces_lever,
        turens_wake=str(k.turens_wakeup_id() or "").strip(),
        planlagte_vaek_ids=planlagte_vaek_ids,
        afgjorte_vaek_ids=afgjorte_vaek_ids,
        inkluder_sideopgaver=inkluder_side,
        filter_min_post=True,
        backlog_tal=int(k.backlog_tal() or 0),
        backlog_handling_tal=int(k.backlog_handling_tal() or 0),
    )


def byg_indbakke(
    bruger_id: str,
    *,
    nu_ts: float | None = None,
    kilder: Kilder | None = None,
) -> dict[str, Any]:
    """Scope-autoriseret session-indbakke via M1 `current_inbox_scope`.

    Returnerer typet `unknown` uden kildelaesninger ved manglende/ugyldigt scope
    eller ejer-mismatch. Filtrerer hver kilde gennem frisk M1-autoritet foer
    sortering, dubletgruppering, sektionsloft og taelling, og udelader global
    Central-backlog fra denne session-visning.
    """
    from core.services.inbox_view_scope import byg_scoped_indbakke
    return byg_scoped_indbakke(bruger_id, nu_ts=nu_ts, kilder=kilder)


__all__ = ["Kilder", "byg_indbakke"]
