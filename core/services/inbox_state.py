"""Proveniens og bogføring for indbakken.

Opgave 1 og 3 i `docs/superpowers/specs/2026-10-03-indbakke-som-kontrolflade-design.md`.

## Hele pointen: ejer er BEVIS, ikke et flag

Spec'ens skrive-kontrakt siger det kort: *det du selv har lovet kommer tilbage
til dig; huset kan informere, men ikke kræve.* Kun en post Jarvis selv har
startet må nægte en mutation. En daemon, et heartbeat eller et recurring-job må
gerne OPRETTE en post — den må blot aldrig gate.

Derfor må `kilde_ejer="jarvis"` fra en vilkårlig kalder ikke være nok. Et flag
kalderen selv vælger er ikke proveniens; det er en påstand.

## Hvad der faktisk KAN bevise det (målt 3/10-2026 på CT105)

Spec'ens Opgave 1 beder om at knytte registreringen til «et faktisk tool-/run-id
og autentificeret bruger». Jeg målte hvor det står, før jeg valgte kilde:

* `visible_runs.user_id` er **tom på alle 1037 runs** i de sidste syv dage
  (843 synlige, 194 autonome, én distinkt værdi: tom streng). Kolonnen findes,
  men intet skriver den. Den kan altså ikke bevise noget — havde jeg bygget
  verifikationen på den, ville den have svaret «ukendt» hver gang, og hele
  gaten var født død. Det er `built_but_not_connected` i den retning der er
  sværest at se: koden ville være korrekt, og tabellen tom.
* `costs.user_id` er tom i alle 16.695 rækker på to døgn. Samme historie.
* `chat_messages.user_id` ER udfyldt: 3.579 af 4.462 beskeder på to døgn bærer
  et rigtigt bruger-id. Brugeren kendes altså på BESKED-niveau.
* Den autentificerede principal findes i `workspace_context`'s ContextVar,
  sat fra bearer-tokenet. Det er den ÆGTE autentificering, og den er levende i
  det øjeblik et tool-kald kører.

Beviset er derfor **den levende kontekst ved oprettelsen**, ikke en kolonne:
run-id'et skal være det run der kører NU, og den autentificerede bruger skal
være den post'en skrives for. En kalder der sender et run-id der ikke er i gang
har ikke bevist noget.

## Fald-retningen

Ukendt proveniens ⇒ `verificeret_ejer = "ukendt"` og `kraever_handling = False`.
Posten er stadig SYNLIG. En post der ikke kan bevise sit ejerskab må aldrig
blokere — men den må heller ikke forsvinde, for så ville gaten kunne omgås ved
at gøre proveniensen utydelig.

`current_role()` bruges, ikke `effective_role()`: den sidste kalder `touch(sid)`
og **fornyer override-vinduet**. En registrering må ikke forlænge en TOTP-
elevering som skjult sideeffekt.
"""
from __future__ import annotations

import logging
from typing import Any, Final

from core.runtime import db_inbox
from core.runtime.db_inbox import (
    EJER_BRUGER,
    EJER_HUSET,
    EJER_JARVIS,
    EJER_UKENDT,
    STATUS_AABEN,
    STATUS_DONE,
    STATUS_DROP,
    STATUS_FEJLET,
)

logger = logging.getLogger(__name__)


def _spor(kind: str, payload: dict[str, Any]) -> None:
    """Publicér til eventbussen. Kaster aldrig — se `inbox_gate._spor`."""
    try:
        from core.eventbus.bus import event_bus
        event_bus.publish(kind, payload)
    except Exception as exc:  # noqa: BLE001
        logger.warning("inbox_state: kunne ikke spore %s: %s", kind, exc)

#: Kildetyper der ALDRIG gater, uanset hvor kaldet kom fra. Spec'ens tabel:
#: recurring/heartbeat/daemoner må oprette, ikke kræve. Godkendelser har sin
#: egen klasse («venter på Bjørn») og gater ikke, fordi hans svartid ikke må
#: blive Jarvis' blokering.
IKKE_GATENDE_KILDETYPER: Final[frozenset[str]] = frozenset({
    "daemon", "heartbeat", "recurring", "approval", "digest", "proposal",
    # `decision` (4/10-2026): beslutnings-gaten har sin EGEN eskalering i tre
    # bånd, og indbakken må ikke lægge en anden oven på den. I dag gater de
    # alligevel ikke, fordi de registreres uden for et levende run og derfor
    # får ejeren `huset` — men det er en KONSEKVENS af proveniensen, ikke en
    # regel. Registrerede nogen senere en beslutning inde i et run, ville den
    # kunne nægte en mutation, og så ville to gater skubbe til det samme.
    "decision", "agent_result",
    # `scheduled` (10/10-2026): en planlagt opgave er husets, ikke en
    # forpligtelse. Den maa oprette, aldrig naegte en mutation. Uden dette
    # ville hver fyret `schedule_task` laegge en blokerende post i indbakken
    # — og en planlagt efterkontrol ville gate det naeste vaerktoejskald.
    "scheduled", "routine_event", "background_attention",
    # `run_closure` (13/10-2026): run-closure-gatens beskeder (tavst run,
    # ucommittede ændringer) flyttede fra Discord til indbakken efter Bjørns
    # ønske — «den bør lande i din inbox i dine og mine sessioner». De er
    # INFORMATION: huset må oprette dem, aldrig nægte en mutation på dem. Uden
    # dette led kunne en post fra et AFLUTTET run gate det næste værktøjskald —
    # præcis den lammelse der kostede 8,5 timer 12/10.
    "run_closure",
    # `genstart` (13/10-2026): den udskudte genstart skriver her naar den
    # ABBRYDER fordi en anden session koerer. Samme klasse som `run_closure`:
    # huset informerer. Posten registreres med `paastaaet_ejer="huset"`, saa
    # `kraever_handling` er allerede False (`inbox_state.py:408`) — leddet her
    # goer reglen EKSPLICIT i stedet for at hvile paa proveniensen alene.
    "genstart",
    # `dream` (15/10-2026): en drømmesession fyrer i en baggrundstråd og har
    # intet run at gate. Posten er INFORMATION — huset informerer, nægter
    # aldrig en mutation. Uden dette led ville drømmesessioner forblive
    # usynlige i indbakken (Bjørn 15/10: «ellers er de usynlige for os»).
    "dream",
})

#: Kildetyper der KAN dispatches — starte et run når intet kører — men som
#: ALDRIG må nægte en mutation. Den TREDJE klasse (13/10-2026).
#:
#: Grænsen er hele kontrakten: «kun det du selv har lovet kan blokere». En
#: `wakeup` er netop det — Jarvis' egen forpligtelse, booket af ham selv — så
#: den MÅ vække ham. Men magten til at låse det næste værktøjskald kommer fra
#: `kraever_handling`, ikke herfra: sættet her siger kun «denne post må starte
#: et run», og `kan_dispatch` rører ikke gating-flaget.
#:
#: HVORFOR det skal stå EKSPLICIT: målt 13/10-2026 står ALLE 148 `wakeup`-
#: rækker med `kraever_handling=0`. Ikke fordi nogen besluttede det — fordi
#: `opret_eller_hent` giver enhver gatende post en frist (`_FRIST_DAGE`), og
#: `kraever_handling` falder ved udløb. Rækkerne er altså gamle. Uden dette
#: led ville vækkerens kandidat-filter derfor afhænge af hvor længe siden
#: vækningen blev booket — en usynlig afhængighed af en udløbstid. Sættet her
#: er stabilt uanset alder, og det er den egenskab vækkeren skal bygge på.
KAN_DISPATCHES_KILDETYPER: Final[frozenset[str]] = frozenset({
    "wakeup",
    # `afvist_run` (14/10-2026): en forpligtelse der blev afvist af run-guarden
    # fordi samtalen var optaget. Den er Jarvis' egen — booket af et ur eller en
    # vækning — og skal derfor kunne vække ham når sessionen er ledig. Uden
    # dette led ville posten kun dukke op når Bjørn selv skrev næste gang, og
    # forpligtelsen ville stå stille indtil da.
    "afvist_run",
    # `ci_alarm` (15/10-2026): en CI-fejl kræver at Jarvis handler — den er ikke
    # en informerende husets begivenhed. Vagten (`ci_status_watch`) skrev den
    # med `daemon`, som hverken gater eller dispatcher, saa alarmen stod stille
    # til næste heartbeat. Egen klasse, fordi den er den ENESTE ikke-wakeup-post
    # der baade maa starte et run og er moden i det oejeblik den skrives.
    "ci_alarm",
    # `recurring` (19/10-2026). Bjørn: «når en rutine oprettes skal man vælge om
    # den skal udføre i baggrunden og rapportere til inbox eller om rutines
    # udføres af dig hvor brugeren sidst var aktiv».
    #
    # Sættet her siger KUN «denne post må starte et run». Det er ikke nok: en
    # baggrunds-rutine skal netop IKKE vække — den rapporterer til indbakken og
    # venter til nogen kigger. Derfor er `_er_moden` i `inbox_idle_waker` det
    # afgørende led, og det svarer kun ja for de rutiner der er bundet til en
    # samtale (`recurring_tasks.session_id`). Uden den todeling ville alle 13
    # levende opgaver — inkl. den 4×daglige inspektion — begynde at vække runs.
    "recurring",
    # `vaekning` (11/11-2026): ÉN indgang til at vække. Alle vækningskilder
    # melder deres ønske via `wake_gateway.anmod_om_vaekning`, som kun skriver
    # en post af denne type. Posten bærer ALDRIG `kraever_handling` (den må ikke
    # nægte en mutation i et kørende run), og er moden i det øjeblik den
    # skrives — det er kildens egen anmodning.
    "vaekning",
    # `ci_svar` (24/11-2026): det svar nogen VENTER paa. `ci_alarm` er for det
    # der gik galt; dette er for «den kørsel jeg ventede paa er afgjort» — og
    # den kan være grøn. Den SKAL kunne vække, for alternativet blev maalt:
    # jeg pollede `gh run list` i haanden to gange samme dag, 7-14 forsøg pr.
    # gang, for at se noget systemet allerede kunne se. Abonnementet er Jarvis'
    # egen forventning (som `wakeup`), ikke en husets begivenhed — og det
    # baerer derfor heller ikke `kraever_handling`.
    "ci_svar",
    # `nexus` (3/12-2026): en indgående besked fra en autoriseret ekstern
    # principal. Den må VÆKKE — men aldrig GATE.
    #
    # Målt samme dag: `nexus_inbox._register_in_inbox` skrev allerede hver
    # besked til `db_inbox`, men kildetypen stod her ikke, så vækkeren sprang
    # den over. Claudes `priority: high`-fund lå i indbakken og ventede på et
    # tilfælde, mens Bjørn måtte fortælle mig at den var ankommet.
    #
    # Posten bærer ALDRIG `kraever_handling` (ejeren er den eksterne principal,
    # ikke Jarvis), så den kan hverken nægte en mutation eller arve
    # `inbox_gate`s blokering. Vækningen er selektiv og afgøres ét sted:
    # `nexus_attention.er_opmaerksomhedskraevende` — kun `high`/`critical`
    # prioritet eller et spørgsmål/blokeret fund. En probe-kvittering vækker
    # ikke, og det er hele forskellen mellem et signal og støj.
    "nexus",
})


def kan_dispatch(kildetype: str) -> bool:
    """Må denne kildetype starte et run når intet kører? Rent opslag."""
    return str(kildetype or "").strip().lower() in KAN_DISPATCHES_KILDETYPER


def _autentificeret_bruger_matcher(bruger_id: str) -> bool:
    """Er den autentificerede principal netop `bruger_id`?

    To veje, og KUN to:

    1. Tokenet bærer et bruger-id, og det er det samme. Den normale multi-bruger-vej.
    2. Tokenet bærer intet bruger-id, men rollen er `owner`, og posten skrives
       for det workspace konteksten peger på. Det er ejerens egen vej — og
       `_DEFAULT_STATE` har `role=""`, så en ubundet standardkontekst (scripts,
       daemoner, tests) falder IKKE igennem her. Det er netop meningen: huset
       må ikke kunne gate.
    """
    try:
        from core.identity.workspace_context import (
            current_role,
            current_user_id,
            current_workspace_name,
        )
    except Exception as exc:  # noqa: BLE001
        # Kan vi ikke læse konteksten, kan vi ikke bevise noget. Log det —
        # sker det hver gang, gater intet, og uden linjen ville det aldrig
        # stå nogen steder.
        logger.warning("inbox_state: kunne ikke laese bruger-konteksten: %s", exc)
        return False
    bruger_id = str(bruger_id or "").strip()
    if not bruger_id:
        return False
    uid = str(current_user_id() or "").strip()
    if uid:
        if uid == bruger_id:
            return True
        # Alias-bevidst (flag ``inbox_alias_laesning``, standard slukket): samme PERSON under et verificeret alias. Friskt og
        # to-vejs verificeret (``er_samme_ejer``); workspace-navne, andre brugere og ukendte identiteter giver aldrig sand.
        from core.runtime import db_inbox_alias
        if db_inbox_alias.aktiv():
            from core.services.inbox_identity import er_samme_ejer
            return er_samme_ejer(uid, bruger_id)
        return False
    return str(current_role() or "").strip().lower() == "owner" and \
        str(current_workspace_name() or "").strip() == bruger_id


#: Har vi allerede advaret om det ubundne fald i denne proces? Én linje er
#: diagnosen; én per tur er støj der gør loggen ulæselig.
_HAR_ADVARET: list[bool] = [False]


def _ejer_workspace() -> str:
    """Ejerens workspace-navn — `workspace_context`'s EGEN standard.

    Hardkodet «bjorn» ville være en fjerde kopi af samme sandhed. Navnet blev
    omdøbt fra «default» én gang før (Task 5), og en kopi her ville have
    overlevet omdøbningen tavst og lukket ejeren ude.
    """
    try:
        from core.identity.workspace_context import _DEFAULT_STATE
        return str(getattr(_DEFAULT_STATE, "workspace_name", "") or "").strip()
    except Exception as exc:  # noqa: BLE001
        logger.warning("inbox_state: kunne ikke laese ejer-workspacet: %s", exc)
        return ""


def _ejer_id() -> str:
    """Ejerens rigtige bruger-id, med workspace-navnet som sidste udvej.

    Faldet er med vilje mod at BEVARE hans indbakke. Svarer `owner_user_id()`
    tom — intet ejer-record, en DB der ikke kan læses — er alternativet en
    indbakke der er tom hver tur uden at sige hvorfor, og det er den fejlform
    hele dette spor handler om. Den gamle adfærd er stadig den dårligste af de
    to, så den er sidst og den siger til.
    """
    try:
        from core.identity.owner_resolver import owner_user_id
        uid = str(owner_user_id() or "").strip()
    except Exception as exc:  # noqa: BLE001
        logger.warning("inbox_state: kunne ikke oploese ejeren: %s", exc)
        uid = ""
    if uid:
        return uid
    ws = _ejer_workspace()
    logger.warning("inbox_state: ingen ejer-identitet kunne oploeses — falder "
                   "tilbage paa workspace-navnet %r. Det er den gamle adfaerd "
                   "der opfandt en ANDEN indbakke til samme person.", ws)
    return ws


def _advar_om_ubundet_fald(rolle: str) -> None:
    """Sig ÉN gang at læsningen kørte uden bundet bruger.

    Tilstanden er lovlig for ejeren og farlig for alle andre, og inde i
    processen kan de to ikke skelnes. Så længe det er sådan, er en linje i
    loggen det eneste der kan gøre tilstanden synlig — uden den sker faldet
    tavst, og tavshed er præcis hvad der lod to indbakker opstå.
    """
    if _HAR_ADVARET[0]:
        return
    _HAR_ADVARET[0] = True
    logger.warning(
        "inbox_state: laeser indbakken UDEN bundet bruger-id (rolle=%r) og "
        "falder tilbage paa ejeren. Lovligt for Bjoern, hvis desk-request "
        "ikke binder noget; en TABT ContextVar i en anden brugers session ser "
        "identisk ud herinde. Lukkes foerst naar ejeren bindes eksplicit.",
        rolle)


def bruger_for_workspace(navn: str) -> str:
    """Oversæt et workspace-NAVN til et bruger-id. Tom streng når det ikke går.

    Den findes fordi nogle kilder kun kender navnet: `self_wakeup` læser
    vækningens egen række, hvor `user_id` kan være tom og `workspace_name`
    udfyldt. Den gamle kode skrev så navnet direkte i `bruger_id` — og det er
    netop sammenblandingen af to navnerum i én kolonne der lavede to
    indbakker til samme person.

    Ejerens workspace oversættes til `owner_user_id()`; alle andre slås op i
    bruger-tabellen. Kan navnet ikke oversættes, svarer den tomt frem for at
    gætte: en post i den forkerte indbakke er værre end ingen post.
    """
    navn = str(navn or "").strip()
    if not navn:
        return ""
    if navn == _ejer_workspace():
        return _ejer_id()
    try:
        from core.identity.users import find_user_by_workspace
        u = find_user_by_workspace(navn)
    except Exception as exc:  # noqa: BLE001
        logger.warning("inbox_state: kunne ikke slaa workspace %r op: %s", navn, exc)
        return ""
    uid = str(getattr(u, "discord_id", "") or "").strip() if u is not None else ""
    if not uid:
        # Et navn uden bruger. Tavshed her ville lade posten forsvinde uden
        # spor, og det er den fejlform hele dette spor handler om.
        logger.warning("inbox_state: workspace %r har ingen bruger — posten "
                       "kan ikke knyttes til en indbakke", navn)
    return uid


def normaliser_indbakke_bruger(bruger_id: str) -> str:
    """Opløs en kendt identitet til den indbakke personen faktisk læses i.

    En kilde kan bære en ÆLDRE identitet for samme person end den hans
    sessioner opløser til. `routine_dispatch` sender rutinens `owner_user_id`,
    som for en system-ejet rutine er ejerens legacy-identitet — mens hans
    indbakke læses under hans discord-id. Posten blev derfor skrevet i en
    indbakke ingen poller kigger i: vækningen stod stille, mens den så ud som
    om den var kørt. Målt 12/11-2026 lå tre rutine-vækninger `aaben` på tre
    forskellige identiteter, alle med tom `sidste_vaekning_tur`.

    Huset har ramt navnerumsblandingen før: `self_wakeup` skrev
    workspace-NAVNET i `bruger_id`, og 36 poster blev aldrig arbejdet i (se
    `bruger_for_workspace`). Det her er samme fejl med et legacy-id i stedet
    for et navn, så den genbruger samme opslag frem for at opfinde et nyt.

    En UKENDT identitet returneres uændret. At gætte en indbakke er værre end
    at lade kilden bestemme: en post i den forkerte indbakke forsvinder lige
    så stille som ingen post.
    """
    b = str(bruger_id or "").strip()
    if not b:
        return ""
    if b == _ejer_id():
        return b
    try:
        from core.runtime.db_core import connect

        with connect() as conn:
            row = conn.execute(
                "SELECT workspace FROM users WHERE user_id=? AND deleted_at IS NULL",
                (b,),
            ).fetchone()
    except Exception as exc:  # noqa: BLE001 — et opslag maa ikke vaelte en vaekning
        logger.warning("inbox_state: kunne ikke slaa identitet %r op: %s",
                       b[:20], exc)
        return b
    navn = str(row[0] or "").strip() if row else ""
    if not navn:
        return b
    return bruger_for_workspace(navn) or b


def laese_bruger() -> str:
    """An explicit bound principal, never the default workspace/implicit owner."""
    from core.identity.workspace_context import current_user_id
    from core.services.inbox_binding import canonical_owner
    try:
        return canonical_owner(current_user_id())
    except Exception:  # self-safe: ingen bundet principal kan afgøres → tom ejer, aldrig implicit standardejer
        return ''


def verificeret_jarvis_run(oprettende_run_id: str, bruger_id: str) -> bool:
    """Er dette Jarvis' EGET arbejde, i et run der kører nu, for denne bruger?

    Begge led skal holde. Et run-id alene beviser ikke hvem det var for, og en
    autentificeret bruger alene beviser ikke at det var Jarvis der startede
    posten — det kunne være huset der skrev i hendes navn.
    """
    run = str(oprettende_run_id or "").strip()
    if not run:
        return False
    try:
        from core.services.session_context_resolve import aktivt_run_id
        levende = str(aktivt_run_id("") or "").strip()
    except Exception as exc:  # noqa: BLE001
        logger.warning("inbox_state: kunne ikke laese aktivt run: %s", exc)
        return False
    # Et kalder-leveret run-id der IKKE er det kørende run er en påstand.
    # Netop den form — «jeg siger det kom fra dette run» — er den spoofing
    # spec'ens Trin 1 tester imod.
    if not levende or levende != run:
        # CROSS-PROCES (19/10-2026). `aktivt_run_id` læser en ContextVar i
        # DENNE proces. Rutiner fyrer i `jarvis-runtime`, Bjørns tur kører i
        # `jarvis-api` — så et ægte run-id fra den anden proces kunne
        # strukturelt aldrig verificeres. Målt: mid-dagsmedicinen blev afvist
        # korrekt, posten skrevet, og stod derefter `ukendt`: hverken gate
        # eller vækning.
        #
        # Det er ikke en påstand der nu accepteres — det er et OPSLAG i den
        # DELTE journal (`in_flight_runs`, fil + flock), som begge processer
        # skriver til. To led skal holde: runnet skal stå som levende, og dets
        # `force_user_id` skal være netop denne bruger. Uden det andet kunne et
        # run for en anden bruger løfte posten.
        if not _levende_run_for_bruger(run, bruger_id):
            return False
        return True
    return _autentificeret_bruger_matcher(bruger_id)


def _levende_run_for_bruger(run_id: str, bruger_id: str) -> bool:
    """Står dette run i den DELTE journal som levende — for denne bruger?

    Self-safe: enhver fejl → False. En utilgængelig journal må ikke løfte en
    post; den må kun undlade at løfte den.
    """
    run_id = str(run_id or "").strip()
    bruger_id = str(bruger_id or "").strip()
    if not run_id or not bruger_id:
        return False
    try:
        from core.services import in_flight_runs as ifr

        for post in ifr.levende_koersler() or []:
            if str(post.get("run_id") or "") != run_id:
                continue
            if str(post.get("status") or "") != "running":
                continue
            # `force_user_id` er den bruger runnet kører for. Er den tom, er
            # der intet bevis — så tæller runnet ikke.
            return str(post.get("force_user_id") or "").strip() == bruger_id
    except Exception as exc:  # noqa: BLE001
        logger.debug("inbox_state: kunne ikke laese den delte journal: %s", exc)
        return False
    return False



def _kilde_ejer_kan_loefte(kildetype: str, kilde_ejer: str) -> bool:
    """Må KILDENS egen ejer sætte etiketten til `jarvis`?

    Kun når kildetypen ikke kan gate. Den grænse ER sikkerheden: uden den
    kunne et `kilde_ejer="jarvis"` på en `job`-post både mærke OG låse, og så
    var skrive-kontrakten omgået ad en ny vej — «huset kan informere, men ikke
    kræve» ville være uden virkning igen, bare med et andet parameter-navn.

    Med grænsen kan denne vej ændre ETIKETTEN og aldrig magten.
    """
    if str(kilde_ejer or "").strip().lower() != EJER_JARVIS:
        return False
    return str(kildetype or "").strip().lower() in IKKE_GATENDE_KILDETYPER


def registrer_kilde(
    *,
    bruger_id: str,
    kildetype: str,
    kilde_id: str,
    oprettende_run_id: str = "",
    paastaaet_ejer: str = "",
    kilde_ejer: str = "",
    beskrivelse: str = "",
    output_sti: str = "",
    output_bytes: int | None = None,
    expires_at: str = "",
    afsluttet_ved_registrering: bool = False,
    bloker: bool = False,
    session_id: str = "",
    importance: str = "normal",
) -> dict[str, Any]:
    """Registrér en kilde i indbakken. Idempotent per (bruger, kildetype, kilde_id).

    `paastaaet_ejer` ignoreres som bevis — den læses KUN for at kunne mærke en
    post `huset` når kalderen selv siger det. Den kan aldrig løfte en post til
    `jarvis`; det afgør den levende kontekst.

    `kilde_ejer` er den ANDEN slags ejerskab, og den er ikke en påstand om
    noget kalderen selv fandt på: den er ejeren som KILDENS EGEN RÆKKE bærer
    den — i dag `behavioral_decisions.created_by`. Den accepteres kun for
    kildetyper der ikke kan gate (`_kilde_ejer_kan_loefte`), så den flytter
    etiketten `[huset]` → `[dig]` og aldrig evnen til at nægte en mutation.

    ## Hvorfor den findes (målt 4/10-2026)

    Beslutnings-posterne blev mærket `huset`, fordi de registreres fra en
    baggrundsvej uden et levende run. Mærket beskriver SKRIVEREN — og blev
    læst som et udsagn om EJERSKABET. Bjørn: «du må aldrig være i tvivl om
    hvad der er til dig.» En beslutning er Jarvis' egen forpligtelse
    (`created_by` står `jarvis` i 79 af 80 rækker), og posten skal sige det.
    """
    kildetype_n = str(kildetype or "").strip().lower()

    ejer = EJER_UKENDT
    if verificeret_jarvis_run(oprettende_run_id, bruger_id):
        ejer = EJER_JARVIS
    elif _kilde_ejer_kan_loefte(kildetype_n, kilde_ejer):
        ejer = EJER_JARVIS
    elif str(paastaaet_ejer or "").strip().lower() == EJER_HUSET:
        ejer = EJER_HUSET

    # Skrive-kontraktens betingelse 1: ejeren er verificeret som Jarvis. Plus
    # kildetypen — en recurring-post er husets, uanset hvem der kaldte.
    kraever_handling = ejer == EJER_JARVIS and kildetype_n not in IKKE_GATENDE_KILDETYPER

    # En post må ikke PÅSTÅ at spærre uden at kunne det (8/11-2026, post 10349).
    # `inbox_gate._gatende_poster` kræver `kraever_handling`, og herfra er `bloker`
    # aldrig vej (2) — den vej er `flag_fra_bruger`, hvor ejeren er `bruger`.
    # Kom `bloker=True` hertil med `ukendt`/`huset` (eller en ikke-gatende
    # kildetype), stod posten som blokerende uden at gate eller vække noget —
    # det kommentaren her tidligere lovede, og som aldrig var sandt. Posten
    # LANDER stadig (en afvist forpligtelse må ikke forsvinde sporløst), men
    # uden et flag den ikke kan indfri; og nedgraderingen SES i svaret og loggen.
    bloker_nedgraderet = bool(bloker) and not kraever_handling
    if bloker_nedgraderet:
        logger.warning(
            "inbox_state: bloker=True nedgraderet for %s/%s (ejer=%s, "
            "kraever_handling=False) — posten kunne ikke gate",
            kildetype_n, kilde_id, ejer)
        bloker = False

    r = db_inbox.opret_eller_hent(
        bruger_id=bruger_id,
        kildetype=kildetype_n,
        kilde_id=kilde_id,
        oprettende_run_id=str(oprettende_run_id or ""),
        verificeret_ejer=ejer,
        kraever_handling=kraever_handling,
        beskrivelse=beskrivelse,
        output_sti=output_sti,
        output_bytes=output_bytes,
        # En kilde der KENDER en frist kan sætte den (5/10-2026). Er den tom,
        # afgør `db_inbox.opret_eller_hent` om posten skal have en: kun en post
        # der kan nægte en mutation får en, og reglen står ét sted.
        expires_at=expires_at,
        # `bloker` (14/10-2026) giver posten en frist i `opret_eller_hent`. Det
        # gater KUN når `kraever_handling` også er sand — det er rettet 8/11-2026:
        # kommentaren her lovede tidligere «gater uanset», hvilket gaten aldrig
        # gjorde. Et `bloker` uden `kraever_handling` er nedgraderet ovenfor.
        bloker=bool(bloker),
        # Samtalen forpligtelsen hørte til, så vækkeren kan vække DEN og ikke
        # en `auto-*`-silo (se `inbox_idle_waker._maal_session`).
        session_id=str(session_id or ""),
        importance=importance,
    )
    if r.get("status") != "ok":
        # Spec'ens Global Constraint: en handlingskrævende post der ikke blev
        # skrevet SKAL logges på WARNING. En fejlet skrivning må ikke blive en
        # værdi der ser ud som succes.
        logger.warning(
            "inbox_state: kunne IKKE registrere %s/%s for %s (kraever_handling=%s): %s",
            kildetype_n, kilde_id, bruger_id, kraever_handling, r.get("error"))
        _spor("inbox.registrering_fejlede", {
            "bruger_id": bruger_id, "kildetype": kildetype_n, "kilde_id": kilde_id,
            "kraever_handling": kraever_handling, "error": str(r.get("error") or "")})
        return r
    # En UDSAT post kommer tilbage (målt 5/10-2026). `drop` og `udloebet` er
    # udsættelser, ikke afgørelser — så en kilde der stadig melder posten aktuel
    # må genåbne den. Uden dette var genregistrering en no-op: `opret_eller_hent`
    # returnerer en eksisterende række urørt, `expires_at` blev aldrig sat, og
    # 76 beslutnings-poster stod i `drop` og kom aldrig igen.
    #
    # Grænsen er den samme som for etiketten: kun en kildetype der IKKE kan
    # nægte en mutation må flyttes af sin kilde — ellers kunne en daemon
    # genåbne en blokerende post.
    post = r.get("post") or {}
    if (kildetype_n in IKKE_GATENDE_KILDETYPER
            and str(post.get("status") or "") in db_inbox.GENAABNING_STATUSSER):
        g = db_inbox.genaabn_af_kilde(bruger_id=bruger_id, kilde_id=kilde_id)
        if g.get("status") == "ok":
            r = {**r, "post": g.get("post") or post, "genaabnet": True}
            post = r["post"]
    # ── Teksten følger kilden (målt 5/10-2026) ──────────────────────────────
    #
    # `opret_eller_hent` er `INSERT OR IGNORE`: beskrivelsen blev skrevet ÉN
    # gang og derefter frossen. Målt i drift stod `dec_b596dcde9db7` med
    # «[imperativ 33%]» i indbakken mens gaten viste «Adherence 50% (advisory
    # band)» — den flade Bjørn læser løj om båndet, fordi scoren havde ændret
    # sig siden registreringen.
    #
    # Det er samme fejlform som `expires_at`: en regel der kun gælder ved INSERT
    # dækker ikke de rækker der allerede står der. Kilden er den eneste der
    # KENDER sin tekst, så den må rette den — men kun på en post der ikke er
    # afgjort, og kun når teksten faktisk er en anden. Rækkefølgen er med vilje
    # genåbning FØRst: en post der netop er genåbnet er `aaben`, og får derfor
    # sin friske tekst i samme runde.
    if beskrivelse:
        o = db_inbox.opdater_beskrivelse(
            bruger_id=bruger_id, kilde_id=kilde_id, beskrivelse=beskrivelse)
        if o.get("status") == "ok":
            r = {**r, "post": o.get("post") or post}
            post = r["post"]
    # ── Informerende poster der ikke er opgaver (målt 14/10-2026) ───────────
    #
    # Nogle kildetyper spejles til indbakken som INFORMATION, ikke som arbejde:
    # en beslutning lever i `behavioral_decisions` (dec_*), vises i
    # BESLUTNINGER-sektionen, og har sin EGEN eskalering i gaten. Alligevel
    # blev den spejlet med `status='aaben'` — og intet lukkede den, fordi
    # `kraever_handling=0` betyder «ingen frist». Målt: fem beslutnings-poster
    # stod åbne 1-3 dage (id 2424, 2436, 2487, 2552, 2660) indtil manuel
    # `inbox_drop`, og «N åbne poster» voksede med poster der ikke er opgaver.
    #
    # `done` — IKKE `drop` — og det er hele pointen: `drop` står i
    # `GENAABNING_STATUSSER`, så en droppet post ville blive GENÅBNET ved
    # næste registrering, og den falske opgave ville være tilbage. `done` er
    # terminal og kan ikke genoplives af sin kilde.
    if afsluttet_ved_registrering:
        a = db_inbox.afgoer(
            bruger_id=bruger_id, kilde_id=kilde_id,
            ny_status=db_inbox.STATUS_DONE,
            grund="informerende post — kilden ejer den, ikke indbakken",
        )
        if a.get("status") in ("ok", "allerede"):
            frisk = db_inbox.hent(bruger_id=bruger_id, kilde_id=kilde_id)
            if frisk is not None:
                r = {**r, "post": frisk, "afsluttet": True}
                post = frisk
    if bloker_nedgraderet:
        r = {**r, "bloker_nedgraderet": True}
    if int(post.get("paamindelser") or 0) == 0 and not post.get("afgjort_at"):
        _spor("inbox.registreret", {
            "bruger_id": bruger_id, "kildetype": kildetype_n, "kilde_id": kilde_id,
            "verificeret_ejer": ejer, "kraever_handling": kraever_handling})
    # Critical findings arriving during an active turn must have an end-of-turn
    # address even if no further model round occurs. The durable inbox remains
    # truth; session_inbox is only the deduplicated delivery queue.
    if (str(post.get("importance") or "") == "critical"
            and str(session_id or "").strip()
            and not str(post.get("vist_at") or "").strip()):
        try:
            from core.services.session_inbox import enqueue
            enqueue(
                session_id=str(session_id),
                content=(f"Kritisk inbox-post: {kilde_id}\n{beskrivelse}"),
                source="durable-inbox-critical",
                importance="critical",
                dedupe_key=f"inbox:{bruger_id}:{kilde_id}",
                user_id=bruger_id,
            )
        except Exception as exc:  # durable row is still safe; delivery failure is visible
            logger.warning("inbox_state: critical end-of-turn delivery failed: %s", exc)
    return r


# ── Bjørns egen vej ind (4/10-2026) ─────────────────────────────────────────

#: Kildetypen for noget et MENNESKE har flagget. Egen type, ikke `job` eller
#: `daemon`, fordi den har en anden proveniens end alle de andre: den er
#: oprettet af en autentificeret handling, ikke udledt af en kilde.
KILDETYPE_FLAG: Final[str] = "bug"


def flag_fra_bruger(
    *,
    bruger_id: str,
    titel: str,
    beskrivelse: str = "",
    bloker: bool = False,
) -> dict[str, Any]:
    """Et menneske flagger noget. Den FJERDE skriver.

    ## Hullet dette lukker

    Indbakken havde tre skrivere: Jarvis gennem verificeret proveniens, huset
    gennem `paastaaet_ejer="huset"`, og `ukendt` når intet kunne bevises. Der
    fandtes **ingen vej hvor en menneskelig handling oprettede en post** —
    `registrer_kilde` blev kun kaldt af kilder.

    `side_tasks` var næsten det, men med en anden sandhed: en JSON-fil uden
    bruger-scoping, uden proveniens, uden terminale tilstande og uden
    retention. Og dens eneste skriver var et VÆRKTØJ, altså kun Jarvis — som
    oven i købet har det skjult fra sit katalog (`tool_hunt_nudge` siger det),
    så det kræver `load_more_tools` og dermed 92 % → 26 % cache-hit. Målt: 8
    poster i alt, alle terminale. Fladen fandtes og var praktisk uopnåelig.

    ## `bloker` er et VALG, ikke en bivirkning

    Bjørns afgørelse 4/10: «synlig men gater ikke som standard».

    Normal gating kræver `verificeret_ejer == "jarvis"` — det du selv har
    lovet kommer tilbage til dig. En post Bjørn flagger har ham som ejer og
    ville derfor aldrig gate under den regel. `bloker` er den eksplicitte
    undtagelse: huset kan informere, Jarvis kan binde sig selv, og Bjørn kan
    **kræve** — men kun når han siger det.

    Faren er konkret og målt i dag: en post der gater kan spærre for netop de
    værktøjer der skulle rette den. Det var dead-locken i
    `mark_wakeup_consumed`. Derfor er `bloker` falsk som standard, og
    `inbox_done`/`inbox_drop` virker uændret på en blokerende post — så
    pressionen er reel uden at kunne låse ham fast.
    """
    bruger_id = str(bruger_id or "").strip()
    titel = str(titel or "").strip()
    if not bruger_id:
        return {"status": "fejl", "error": "bruger_id kraeves"}
    if not titel:
        # En post uden titel kan ikke navngives i visningen, og
        # skrive-kontraktens betingelse 2 siger at en post der ikke kan
        # navngives ikke må gate. Så afvis frem for at oprette en stum post.
        return {"status": "fejl", "error": "titel kraeves"}

    from uuid import uuid4
    kilde_id = f"bug-{uuid4().hex[:10]}"
    tekst = f"{titel} — {beskrivelse}".strip(" —") if beskrivelse else titel
    r = db_inbox.opret_eller_hent(
        bruger_id=bruger_id,
        kildetype=KILDETYPE_FLAG,
        kilde_id=kilde_id,
        # Ejeren ER brugeren. Det er ikke en påstand: ruten kalder kun med den
        # autentificerede principal, og `bruger_id` kommer derfra.
        verificeret_ejer=EJER_BRUGER,
        kraever_handling=bool(bloker),
        beskrivelse=tekst,
        bloker=bool(bloker),
    )
    if r.get("status") != "ok":
        logger.warning("inbox_state: kunne IKKE flagge %r for %s: %s",
                       titel[:60], bruger_id, r.get("error"))
        return r
    _spor("inbox.flagget_af_bruger", {
        "bruger_id": bruger_id, "kilde_id": kilde_id, "bloker": bool(bloker)})
    return {"status": "ok", "id": kilde_id, "bloker": bool(bloker),
            "post": r.get("post")}


# ── Opgave 3: bogføringen ───────────────────────────────────────────────────

#: Hvilken kilde-mekanisme lukker hvilken kildetype. `done` på en vækning skal
#: ramme `mark_wakeup_consumed`; et job stoppes IKKE af `done` — det er en
#: selvstændig, kilde-specifik mutation med egne tilladelser.
def _luk_kilden(post: dict[str, Any]) -> dict[str, Any]:
    """Kør kildens egen kvitterings-mekanisme, hvis den har én.

    Returnerer `{"status": "ok"|"ingen"|"fejl", ...}`. «ingen» er et gyldigt
    svar: de fleste kildetyper har ingen kvittering at give, og så er den
    durable afgørelse hele lukningen.
    """
    binding = post.get("binding") if isinstance(post.get("binding"), dict) else {}
    if post.get("binding_version") and binding.get("source_kind") == "self_wakeup":
        return {
            "status": "rejected",
            "reason": "self_wakeup_source_decision_unavailable",
            "error": "self_wakeup source decision handler unavailable",
            "definite_no_effect": True,
        }
    kildetype = str(post.get("kildetype") or "")
    kilde_id = str(post.get("kilde_id") or "")
    #: Peger `kilde_id` på en SØSTER-række, eller er det postens eget id?
    #: Kun `vaekning`-emballagen (`vaek-wakeup:<id>`) peger et andet sted hen.
    #: For `wakeup` er id'et postens eget, og den lukkes af kalderen bagefter.
    soester = False
    if kildetype == "vaekning":
        # En `vaekning`-post er INDBakkens emballage om en vækning der kom
        # gennem `wake_gateway` (`vaek-wakeup:<wakeup_id>`). Målt 12/11-2026:
        # posten blev lukket som `done` af `afslut_efter_run`, men vækningens
        # egen record stod stadig `fired` og uforbrugt — fordi denne funktion
        # kun kendte `kildetype='wakeup'` og svarede «ingen». Kilden er den
        # samme; kun emballagen er ny. En `vaekning` om noget ANDET end en
        # vækning (fx et baggrundsjob) har intet wakeup-id og lukkes som før.
        from core.services.wake_gateway import wakeup_id_fra_vaekning

        kilde_id = wakeup_id_fra_vaekning(kilde_id)
        if not kilde_id:
            return {"status": "ingen"}
        soester = True
    elif kildetype != "wakeup":
        return {"status": "ingen"}
    try:
        from core.services import self_wakeup
        # `wake-` ER en del af det rigtige wakeup-id (målt: `wake-` + 10 hex),
        # og `mark_wakeup_consumed` slår op på `record["wakeup_id"] ==
        # wakeup_id`. Strippes præfikset, fejler opslaget og returnerer
        # «wakeup not found». Præfikset vælger mekanisme; det klippes ikke af.
        svar = self_wakeup.mark_wakeup_consumed(kilde_id)
    except Exception as exc:  # noqa: BLE001
        logger.warning("inbox_state: mark_wakeup_consumed(%s) kastede: %s", kilde_id, exc)
        return {"status": "fejl", "error": str(exc)}
    if isinstance(svar, dict) and str(svar.get("status") or "") not in ("ok", "already"):
        # Kilden selv FANGER sine fejl og returnerer dem som en værdi. Et
        # `except` omkring kaldet rammes derfor aldrig — fejlen skal læses af
        # svaret, ellers bliver den en værdi vi ikke kan skelne fra succes.
        return {"status": "fejl", "error": str(svar.get("error") or svar)}
    if soester:
        # Vækningens EGEN indbakke-række (`wake-<id>`) blev oprettet ved
        # BOOKINGEN med `kraever_handling=1`, og `mark_wakeup_consumed` rører
        # kun JSON-filen — ikke rækken. Målt 12/11-2026: hver booket vækning
        # efterlod derfor en gatende række der skulle kvitteres i hånden, og
        # vejen ud gik gennem netop det værktøj gaten blokerer. Vækningen er nu
        # forbrugt; sagen er afgjort, og rækken skal følge den.
        try:
            db_inbox.afgoer(
                bruger_id=str(post.get("bruger_id") or ""),
                kilde_id=kilde_id,
                ny_status=STATUS_DONE,
                grund="vaekningen forbrugt",
            )
        except Exception as exc:  # noqa: BLE001 — en lukket søster må ikke vælte kilden
            logger.warning(
                "inbox_state: kunne ikke lukke soester-raekken %s: %s", kilde_id, exc
            )
    return {"status": "ok"}


def _find_i_kilderne(bruger_id: str, post_id: str) -> tuple[str, str] | None:
    """(kildetype, beskrivelse) for et id visningen VISER men tabellen ikke har.

    ## Hullet dette lukker

    Målt 4/10-2026 kl. 07:16, Jarvis' FØRSTE brug af værktøjerne: `inbox` →
    ok, derefter `inbox_done(wake-cf0577f5bb)` → fejl, `inbox_drop(
    phase3-final-classifier)` → fejl, `inbox_drop(jarvis_bare)` → fejl. Tre af
    seks kald. Han skrev det selv: «kunne ikke lukke dem (id'erne matcher
    ikke)».

    Årsagen: `byg_indbakke` læser FIRE kilder — `inbox_items`, vækninger, jobs
    og godkendelser — mens `done`/`drop` kun kendte `inbox_items`. De tre
    poster var ældre end skriveren i `schedule_self_wakeup`, så de havde ingen
    række. Visningen viste altså poster der ikke kunne lukkes: en blindgyde,
    og samme form som da skriveren manglede helt.

    ## Hvorfor den spørger VISNINGENS egne adaptere

    Ikke id-præfikset. Spec'ens Opgave 3 trin 3 siger det: «vælg kildehandler
    fra postens typede `kildetype`, ikke alene fra et brugerleveret
    id-præfiks.» Og ved at bruge `Kilder()` — de samme funktioner visningen
    bruger — kan de to ikke blive uenige om hvad der findes. Det er en garanti
    ved konstruktion frem for to lister der skal holdes i sync.
    """
    try:
        from core.services.inbox_view import Kilder
        k = Kilder()
    except Exception as exc:  # noqa: BLE001
        logger.warning("inbox_state: kunne ikke laese kilderne: %s", exc)
        return None
    for hent, kildetype, id_felt, tekst_felter in (
            (k.vaekninger, "wakeup", "wakeup_id", ("prompt", "reason")),
            (k.jobs, "job", "id", ("navn", "beskrivelse", "kommando")),
    ):
        try:
            for r in hent(bruger_id) or []:
                if str(r.get(id_felt) or "").strip() != post_id:
                    continue
                for felt in tekst_felter:
                    if str(r.get(felt) or "").strip():
                        return kildetype, str(r[felt])[:200]
                return kildetype, ""
        except Exception as exc:  # noqa: BLE001
            # Én kilde der fejler maa ikke skjule de andre — men den skal ses,
            # ellers bliver et id tavst «ukendt» fordi en laesning braekkede.
            logger.warning("inbox_state: kilde %s fejlede ved opslag af %r: %s",
                           kildetype, post_id[:40], exc)
    return None


def _hent_eller_optag(bruger_id: str, post_id: str) -> dict[str, Any] | None:
    """Postens række — og opret den hvis KILDEN findes men rækken ikke gør.

    Posten optages som `ukendt` og dermed ikke-gatende, og det er ærligt: vi
    kunne ikke bevise proveniensen da den blev oprettet, for den blev oprettet
    før registreringen fandtes. Men den skal kunne LUKKES — en afgørelse er
    hele pointen, og en post man ikke kan afgøre er værre end ingen post.
    """
    post = db_inbox.hent(bruger_id=bruger_id, kilde_id=post_id)
    if post is not None:
        return post
    fundet = _find_i_kilderne(bruger_id, post_id)
    if fundet is None:
        return None
    kildetype, beskrivelse = fundet
    r = db_inbox.opret_eller_hent(
        bruger_id=bruger_id, kildetype=kildetype, kilde_id=post_id,
        verificeret_ejer=EJER_UKENDT, kraever_handling=False,
        beskrivelse=beskrivelse)
    if r.get("status") != "ok":
        logger.warning("inbox_state: kunne ikke optage %s/%s for %s: %s",
                       kildetype, post_id, bruger_id, r.get("error"))
        return None
    _spor("inbox.optaget_ved_lukning", {
        "bruger_id": bruger_id, "kildetype": kildetype, "kilde_id": post_id,
        "grund": "kilden fandtes, raekken gjorde ikke"})
    return r.get("post")


def _afgoer_sideopgave(bruger_id: str, post_id: str, *, decision: str,
                       reason: str = "", bevis: str = "") -> dict[str, Any] | None:
    """Route en sideopgave til dens eget lager; skriv aldrig inbox_items.

    Et `side-` præfiks er kun routing. Ejerskab kontrolleres før opslaget,
    og et ukendt id bliver aldrig til en vellykket afgørelse.
    """
    if not str(post_id or "").startswith("side-"):
        return None
    if str(bruger_id or "") != _ejer_id():
        return {"status": "ukendt", "id": post_id}
    from core.services.side_tasks import get, resolve
    task = get(post_id)
    if task is None:
        return {"status": "ukendt", "id": post_id}
    old = str(task.get("status") or "")
    if old in {"completed", "dismissed"}:
        if old == decision:
            return {"status": "ok", "type": "side_task", "id": post_id,
                    "allerede": old}
        return {"status": "fejl", "type": "side_task", "id": post_id,
                "error": f"side task is already {old}"}
    result = resolve(post_id, decision=decision, lukket_af="inbox",
                     reason=reason, bevis=bevis)
    if result.get("status") != "ok":
        return {"status": "fejl", "type": "side_task", "id": post_id,
                "error": str(result.get("error") or "status update failed")}
    return {"status": "ok", "type": "side_task", "id": post_id}


def done(bruger_id: str, post_id: str, bevis: str = "") -> dict[str, Any]:
    """Kvittér en ALLEREDE UDFØRT opgave gennem den bundne beslutningsgrænse."""
    from core.services import inbox_decisions
    return inbox_decisions.done(bruger_id, post_id, bevis=bevis)


def drop(bruger_id: str, post_id: str, reason: str) -> dict[str, Any]:
    """Afvis en åben post med begrundelse gennem den bundne beslutningsgrænse."""
    from core.services import inbox_decisions
    return inbox_decisions.drop(bruger_id, post_id, reason=reason)


def afslut_efter_run(
    bruger_id: str,
    post_id: str,
    *,
    udfald: str,
    run_id: str = "",
    error: str = "",
) -> dict[str, Any]:
    """Afregn en post automatisk når det run den vækkede er terminalt.

    Bjørn 12/11-2026: «du skal enten kvittere når en vækning er overstået —
    færdig/fejlet/pauset — eller systemet skal gøre det automatisk efter en
    vækning er fuldført.»

    Hullet var reelt: den ENESTE kvitteringsvej var `inbox_done`, altså et
    værktøjskald jeg selv skulle huske. Glemte jeg det, blev vækningen stående
    `fired` og uforbrugt — og fordi `kandidater()` springer poster med et
    `sidste_vaekning_tur` over, kunne den hverken vækkes igen eller lukkes af
    nogen anden. Den stod fast i visningen for evigt.

    Udfaldene, og hvorfor de er tre og ikke to:

      * ``completed``   → posten lukkes som `done`. Kildens egen kvittering
                          kører (`_luk_kilden`), så en vækning bliver
                          `consumed` og ikke bare skjult.
      * ``failed``      → posten lukkes som `fejlet`. Kilden kvitteres OGSÅ:
                          et vækst-forsøg der fejlede er stadig forsøgt, og
                          skal ikke blive hængende som uforbrugt.
      * ``interrupted`` → «pauset». Vækningen kvitteres, men posten forbliver
                          ÅBEN og dens vækkespor ryddes, så den kan rejses
                          igen. Arbejdet er ikke i mål, og det forrige forsøg
                          må ikke blokere det næste.

    Idempotent: en post der allerede er terminal svarer `allerede` og røres
    ikke — `db_inbox.afgoer` skriver kun på `status = 'aaben'`. Self-safe:
    denne funktion kaldes fra et runs `finally`, og en fejl her må aldrig
    kunne vælte afslutningen af runnet.
    """
    bruger_id = str(bruger_id or "").strip()
    post_id = str(post_id or "").strip()
    if not bruger_id or not post_id:
        return {"status": "fejl", "error": "bruger_id og post_id kraeves"}
    udfald = str(udfald or "").strip().lower()
    if udfald not in {"completed", "failed", "interrupted"}:
        return {"status": "fejl", "error": f"ukendt udfald: {udfald}"}

    if udfald == "completed":
        return done(bruger_id, post_id)

    post = _hent_eller_optag(bruger_id, post_id)
    if post is None:
        return {"status": "ukendt", "id": post_id}

    # Kildens kvittering FØRST, som i `done`: fejler den, står posten åben og
    # et nyt forsøg er idempotent hos kilden. Omvendt rækkefølge ville lukke
    # posten mens vækningen blev hængende som uforbrugt.
    kilde = _luk_kilden(post)
    if kilde.get("status") == "fejl":
        logger.warning(
            "inbox_state: kildens kvittering fejlede for %s (%s): %s",
            post_id, udfald, kilde.get("error"),
        )

    if udfald == "interrupted":
        # «Pauset»: posten skal kunne rejses igen. Sporet ryddes, fordi
        # `kandidater()` springer alt med et `sidste_vaekning_tur` over.
        try:
            db_inbox.nulstil_vaekning(bruger_id=bruger_id, kilde_id=post_id)
        except Exception as exc:  # noqa: BLE001 — se self-safe i docstringen
            logger.warning("inbox_state: kunne ikke rydde vaekkespor for %s: %s",
                           post_id, exc)
        _spor("inbox.efter_run", {
            "bruger_id": bruger_id, "kilde_id": post_id, "udfald": "pauset",
            "run_id": run_id, "kildetype": str(post.get("kildetype") or ""),
        })
        return {"status": "ok", "id": post_id, "udfald": "pauset"}

    r = db_inbox.afgoer(
        bruger_id=bruger_id, kilde_id=post_id, ny_status=STATUS_FEJLET,
        grund=f"run fejlede: {str(error or '')[:200]}",
    )
    if r.get("status") == "allerede":
        return {"status": "ok", "type": str(post.get("kildetype") or ""),
                "id": post_id, "allerede": str(r.get("havde") or "")}
    if r.get("status") != "ok":
        return {"status": "fejl", "type": str(post.get("kildetype") or ""),
                "id": post_id, "error": str(r.get("error") or r.get("status"))}
    _spor("inbox.efter_run", {
        "bruger_id": bruger_id, "kilde_id": post_id, "udfald": "fejlet",
        "run_id": run_id, "kildetype": str(post.get("kildetype") or ""),
    })
    return {"status": "ok", "type": str(post.get("kildetype") or ""),
            "id": post_id, "udfald": "fejlet"}


#: Hvor gammel en vækning skal være før sweepen må røre den. Et run der lige er
#: startet har endnu ikke nået den delte journal, og må ikke erklæres dødt.
SWEEP_MINSTE_ALDER_S: Final = 120.0


def afregn_doede_vaekninger(
    bruger_id: str = "", *, mindste_alder_s: float = SWEEP_MINSTE_ALDER_S,
) -> dict[str, Any]:
    """Afregn vækninger hvis run døde med processen (12/11-2026).

    ## Hullet

    `afslut_efter_run` kaldes fra ÉN closure i `inbox_idle_waker`, som sendes
    med til `start_autonomous_run`. Den lever kun i hukommelsen. Dør processen
    mens væknings-runnet kører — en genstart er nok — forsvinder callbacken, og
    posten står tilbage som `aaben` med et vækkespor.

    `kandidater()` springer alt med et `sidste_vaekning_tur` over, så posten kan
    hverken vækkes igen eller lukkes. Den står fast for evigt.

    Der findes ingen durable kobling at falde tilbage på: `leveret_til_run_id`
    betyder «vist til dette run» og sættes kun af `claim_high_for_run` — målt
    12/11-2026 var den tom i alle 448 wakeup-poster.

    ## Hvad den gør

    For hver åben post med et vækkespor: spørg `run_guard` om der lever et run i
    postens session. Gør der ikke det, er postens run dødt, og posten afregnes
    som ``interrupted`` — «pauset». Det rydder vækkesporet, så posten kan rejses
    igen, og lader den stå åben: arbejdet er ikke i mål, og det forrige forsøg må
    ikke blokere det næste.

    `mindste_alder_s` værner et run der lige er startet. Er sessionen ukendt,
    røres posten ikke — en post der ikke kan afgøres må ikke lukkes på et gæt.
    """
    bruger = str(bruger_id or "").strip()
    try:
        brugere = [bruger] if bruger else list(db_inbox.brugere_med_vaekkespor())
    except Exception as exc:  # noqa: BLE001 — fail-open: en læsefejl må ikke lukke noget
        logger.warning("inbox_state: kunne ikke finde brugere til sweep: %s", exc)
        return {"status": "ok", "afregnet": 0, "aarsag": "laesefejl"}

    from datetime import UTC, datetime, timedelta

    from core.services.run_guard import levende_run_i_session

    graense = datetime.now(UTC) - timedelta(seconds=max(0.0, float(mindste_alder_s)))
    afregnet: list[str] = []

    for b in brugere:
        try:
            poster = db_inbox.liste(bruger_id=b, kun_aabne=True)
        except Exception as exc:  # noqa: BLE001 — se fail-open ovenfor
            logger.warning("inbox_state: kunne ikke liste poster for sweep: %s", exc)
            continue
        for post in poster:
            if post.get('binding_version'):
                continue  # fenced admissions reconcile by their exact run, never age/session
            kilde_id = str(post.get("kilde_id") or "")
            if not kilde_id:
                continue
            if not str(post.get("sidste_vaekning_tur") or "").strip():
                continue
            session = str(post.get("session_id") or "").strip()
            if not session:
                continue
            raa = str(post.get("sidste_vaekning_at") or post.get("created_at") or "")
            try:
                vaekket = datetime.fromisoformat(raa)
            except (TypeError, ValueError):  # utolkeligt tidsstempel: alderen kan ikke afgoeres, og en post maa ikke lukkes paa et gaet
                continue
            if vaekket.tzinfo is None:
                vaekket = vaekket.replace(tzinfo=UTC)
            if vaekket > graense:
                continue
            try:
                if levende_run_i_session(session):
                    continue
            except Exception as exc:  # noqa: BLE001 — uafgjort er ikke dødt
                logger.debug("inbox_state: kunne ikke afgoere levende run: %s", exc)
                continue
            try:
                r = afslut_efter_run(b, kilde_id, udfald="interrupted")
            except Exception as exc:  # noqa: BLE001 — én fejl må ikke stoppe resten
                logger.warning(
                    "inbox_state: sweep kunne ikke afregne %s: %s", kilde_id, exc)
                continue
            if r.get("status") == "ok":
                afregnet.append(kilde_id)

    if afregnet:
        logger.info(
            "inbox_state: sweep afregnede %d doed vaekning(er) som pauset",
            len(afregnet),
        )
    return {"status": "ok", "afregnet": len(afregnet), "poster": afregnet}


#: Sekunder en accepted-post maa staa foer en helt manglende run-raekke lukker den.
#: Run-raekken kan vaere forsinket i forhold til acceptance; en ung post roeres ikke.
_RUN_MISSING_ALDER_S: Final[float] = 600.0


def _accepted_alder(post: dict[str, Any]) -> float | None:
    """Sekunder siden posten blev vaekket; None hvis tiden ikke kan afgoeres."""
    from datetime import UTC, datetime

    for felt in ("sidste_vaekning_at", "created_at"):
        raw = str(post.get(felt) or "").strip()
        if not raw:
            continue
        try:
            tid = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:  # utolkeligt tidsstempel: prøv næste felt frem for at gætte alderen
            continue
        if tid.tzinfo is None:
            tid = tid.replace(tzinfo=UTC)
        return (datetime.now(UTC) - tid).total_seconds()
    return None


def _afregn_manglende_run(post: dict[str, Any], run_id: str) -> bool:
    """Luk en accepted-post hvis admitted run aldrig fandtes i visible_runs.

    Samme betingede UPDATE som settle_claim, men grunden er den manglende
    run-raekke. Kilden afregnes bagefter med en replaybar terminal-kvittering.
    """
    from core.runtime.db_inbox_admission import _authority_connection

    claim = {name: post.get(name) for name in
             ("bruger_id", "kilde_id", "binding_version", "claim_token", "claim_epoch")}
    with _authority_connection() as conn:
        db_inbox._ensure_skema(conn)
        conn.execute("BEGIN IMMEDIATE")
        cur = conn.execute(
            "UPDATE inbox_items SET admission_state='terminal', status=?, "
            "afgjort_at=?, afgjort_grund='admitted_run_missing', "
            "admission_reason='admitted_run_missing' "
            "WHERE bruger_id=? AND kilde_id=? AND binding_version=? "
            "AND claim_token=? AND claim_epoch=? AND admitted_run_id=? "
            "AND admission_state='accepted' AND status=?",
            (STATUS_DROP, db_inbox._nu(), post.get("bruger_id"), post.get("kilde_id"),
             post.get("binding_version"), post.get("claim_token"),
             post.get("claim_epoch"), run_id, STATUS_AABEN),
        )
        if cur.rowcount != 1:
            return False
    try:
        from core.runtime.db_inbox_source_lifecycle import deliver
        deliver(claim, run_id=run_id, event="terminal")
    except Exception as exc:  # noqa: BLE001 — kvitteringen kan gentages af reconcile
        logger.debug("inbox_state: terminal-kvittering fejlede: %s", exc)
    return True


def afregn_terminale_claims(bruger_id: str = "") -> dict[str, Any]:
    """Afregn ``accepted``-claims hvis admitted run er terminalt i ``visible_runs``.

    Et completion-callback der tabte skrivelåsen («database is locked»)
    efterlader posten i ``accepted`` for altid. ``claim_item`` afviser enhver ny
    claim i samme session (``session_claimed``) så længe en åben accepted-post
    findes — én tabt settle blokerer dermed hele samtalen for vækninger.

    Kun et run der står som terminalt i ``visible_runs`` afregnes. Et levende
    run røres ikke: et gæt må ikke lukke en post. En accepted-post hvis
    admitted_run_id slet ikke findes i ``visible_runs`` lukkes først efter
    ``_RUN_MISSING_ALDER_S`` (``admitted_run_missing``): run-raekken kan vaere
    forsinket, men ellers blokerer posten sessionen permanent.
    """
    from core.runtime import db_inbox_admission as admissions

    bruger = str(bruger_id or "").strip()
    try:
        with db_inbox.connect() as conn:
            db_inbox._ensure_skema(conn)
            if bruger:
                rows = conn.execute(
                    "SELECT * FROM inbox_items WHERE bruger_id=? AND status=? "
                    "AND admission_state='accepted' AND admitted_run_id!=''",
                    (bruger, STATUS_AABEN),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM inbox_items WHERE status=? "
                    "AND admission_state='accepted' AND admitted_run_id!=''",
                    (STATUS_AABEN,),
                ).fetchall()
            poster = [db_inbox._post_fra_raekke(r) for r in rows]
    except Exception as exc:  # noqa: BLE001 — fail-open: en læsefejl må ikke lukke noget
        logger.warning("inbox_state: kunne ikke liste accepted-claims: %s", exc)
        return {"status": "ok", "afregnet": 0, "aarsag": "laesefejl"}

    afregnet: list[str] = []
    for post in poster:
        run_id = str(post.get("admitted_run_id") or "").strip()
        if not run_id:
            continue
        try:
            with db_inbox.connect() as conn:
                row = conn.execute(
                    "SELECT status,user_id,session_id,finished_at FROM visible_runs WHERE run_id=?", (run_id,)
                ).fetchone()
        except Exception as exc:  # noqa: BLE001 — uafgjort er ikke terminalt
            logger.debug("inbox_state: kunne ikke læse run-status for %s: %s", run_id, exc)
            continue
        status = str(row["status"] or "") if row is not None else ""
        if row is None:
            alder = _accepted_alder(post)
            if alder is None or alder < _RUN_MISSING_ALDER_S:
                continue
            try:
                if _afregn_manglende_run(post, run_id):
                    afregnet.append(str(post.get("kilde_id") or ""))
            except Exception as exc:  # noqa: BLE001 — én fejl må ikke stoppe resten
                logger.warning("inbox_state: kunne ikke afregne manglende run %s: %s",
                               post.get("kilde_id"), exc)
            continue
        # settle_claim parks interruptions without closing or retrying them.
        if status not in ("completed", "failed", "cancelled") and not (
            status == "interrupted" and post.get("origin") == "self_wakeup"
            and row["user_id"] == post.get("bruger_id") and row["finished_at"]
            and row["session_id"] == post.get("session_id")
        ):
            continue
        claim = {name: post.get(name) for name in
                 ("bruger_id", "kilde_id", "binding_version", "claim_token", "claim_epoch")}
        try:
            if not admissions.settle_claim(claim, run_id=run_id, outcome=status):
                continue
        except Exception as exc:  # noqa: BLE001 — én fejl må ikke stoppe resten
            logger.warning("inbox_state: kunne ikke afregne terminal claim %s: %s",
                           post.get("kilde_id"), exc)
            continue
        try:
            from core.runtime.db_inbox_source_lifecycle import deliver
            deliver(claim, run_id=run_id, event="terminal")
        except Exception as exc:  # noqa: BLE001 — kvitteringen kan gentages af reconcile
            logger.debug("inbox_state: terminal-kvittering fejlede: %s", exc)
        afregnet.append(str(post.get("kilde_id") or ""))

    if afregnet:
        logger.info("inbox_state: afregnede %d terminal(e) accepted-claim(s)", len(afregnet))
    return {"status": "ok", "afregnet": len(afregnet), "poster": afregnet}


__all__ = [
    "KILDETYPE_FLAG", "flag_fra_bruger", "laese_bruger",
    "EJER_BRUGER", "EJER_HUSET", "EJER_JARVIS", "EJER_UKENDT", "STATUS_AABEN",
    "IKKE_GATENDE_KILDETYPER", "done", "drop", "registrer_kilde",
    "afslut_efter_run",
    "afregn_doede_vaekninger", "SWEEP_MINSTE_ALDER_S",
    "verificeret_jarvis_run",
]
