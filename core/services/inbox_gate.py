"""Indbakkens to-trins forudsætning i mutationspunktet.

Opgave 4 og 12 i `docs/superpowers/specs/2026-10-03-indbakke-som-kontrolflade-design.md`.

## To trin, fordi det var Bjørns form

> «først bede ham checke indbox, og hvis ignoreret eskalerer som den gør nu»

Første udkast af spec'en kollapsede det til øjeblikkelig blokering. Det var en
vurdering sat i stedet for hans form, og uden at sige det. To trin er bedre: den
høflige anmodning koster ingenting, og blokeringen fanger dem der ignorerer den.

```
TRIN 1  åben, verificeret Jarvis-post?  → ÉN kilde-mærket systemlinje.
        Mutationen slipper igennem. Påmindelsen noteres durabelt pr. post.
TRIN 2  nok leverede, ubesvarede påmindelser? → nægt DENNE mutation,
        med post-id'et nævnt. Frigives KUN af done/drop på dens poster.
```

## Hvorfor en EGEN forudsætning, ikke en gren i R2.5

`r2_5_haandhaevelse` holder ÉN procesglobal `_blok`, som frigives ved første
readback eller efter 10 minutter. Begge dele er forkert livscyklus for en åben
inbox-post:

* en inbox-post er **per bruger og per post**, ikke per proces — en procesglobal
  blok er usikker på tværs af brugere og workers;
* et readback frigiver ingenting her. Posten er stadig åben. Kunne et blik
  frigive den, var læsningen en formalitet, og vi var tilbage i banner
  blindness — bare med en blokering i stedet for en advarsel, hvilket er værre.

Det der DELES er mutations-klassifikationen og bagdørs-undtagelsen. Begge læses
fra `r2_5_haandhaevelse`, så der kun er ét sted der afgør hvad en mutation er.
To definitioner driver fra hinanden, og det er præcis hvordan et filter bliver
stille virkningsløst.

## Opgave 12: tælleren læser ÉN liste

Skill-gaten fejlede 3/10 fordi den læste `_a_tool_calls`, der bærer
transport-navnet `call_loaded_tool`, mens udpakningen til det ægte navn sker i
`core/tools/kaldt_vaerktoej.pak_ud`.

**Beslutningen (Opgave 12 trin 1): indbakke-gaten deler IKKE kilde med
skill-gaten.** De tæller forskellige ting: skill-gaten tæller *kald i turen*,
indbakke-gaten tæller *leverede påmindelser pr. post*. Den sidste er durabel i
`inbox_items.paamindelser` og skal overleve en procesgenstart — en turs
kald-liste kan ikke bære den.

Men gaten rammer samme fælde fra den anden side: den får et **værktøjsnavn**
ind, og et indpakket kald bærer transport-navnet. Derfor pakkes navnet ud
gennem den ENE definition (`kaldt_vaerktoej.pak_ud`) frem for at reimplementere
reglen her.

## Fald-retningen

DB-fejl ⇒ **slip igennem**, og log med bruger- og post-id. En mutation må ikke
blokeres på et gæt; en gate der blokerer når den ikke kan læse sin egen tilstand
er værre end ingen gate, fordi den ikke kan slås fri.
"""
from __future__ import annotations

import logging
from typing import Any, Final

from core.runtime import db_inbox

logger = logging.getLogger(__name__)

NERVE: Final[str] = "inbox_gate"


def _gate_tændt() -> bool:
    try:
        from core.runtime.settings import load_settings
        return bool(getattr(load_settings(), "inbox_gate_enabled", True))
    except Exception as exc:  # noqa: BLE001
        # Kan vi ikke læse kontakten, er gaten TÆNDT som standard — men det
        # skal ses. En gate der tavst slukkede sig selv er den fejlform
        # `vagten_var_groen_fordi_forudsaetningen_var_i_stykker` beskriver.
        logger.warning("inbox_gate: kunne ikke laese kontakten: %s", exc)
        return True


def _foer_blok() -> int:
    try:
        from core.runtime.settings import load_settings
        return max(1, int(getattr(load_settings(), "inbox_paamindelser_foer_blok", 2)))
    except Exception as exc:  # noqa: BLE001
        logger.warning("inbox_gate: kunne ikke laese taersklen: %s", exc)
        return 2


def _aegte_kald(
    vaerktoejsnavn: str, argumenter: dict[str, Any] | None,
) -> tuple[str, dict[str, Any]]:
    """Det ÆGTE navn OG de ægte argumenter, også ad en indpakket vej.

    **Begge dele, ikke kun navnet.** Det var den fælde jeg selv gik i først:
    jeg hentede det indre navn og sendte det videre med de YDRE argumenter. For
    et indpakket shell-kald ligger `command` i de INDRE argumenter, så
    `shell_command_is_mutating("")` ville svare False — og en muterende
    kommando ville slippe uhindret gennem gaten. Navn og argumenter hører
    sammen; de kan ikke skilles her.

    Én definition, importeret — ikke reimplementeret. Skill-gaten læste
    transport-navnet `call_loaded_tool` i timevis og fyrede på en forkert
    præmis; to kopier af udpakningen ville give samme fejl igen.
    """
    navn = str(vaerktoejsnavn or "")
    args = argumenter or {}
    try:
        from core.tools.kaldt_vaerktoej import pak_ud
        ud = pak_ud(navn, args)
    except Exception as exc:  # noqa: BLE001
        # Kan kaldet ikke pakkes ud, bliver transport-navnet staaende. Det er
        # status quo og fejler i den rigtige retning: en ukendt indpakning
        # bliver IKKE udnaevnt til en mutation den ikke er.
        logger.debug("inbox_gate: pak_ud(%r) fejlede: %s", navn[:40], exc)
        return navn, args
    if (isinstance(ud, tuple) and len(ud) == 2
            and isinstance(ud[0], str) and ud[0]):
        return ud[0], ud[1] if isinstance(ud[1], dict) else args
    # Svarede `pak_ud` noget andet end sin kontrakt, er det ikke et bevis paa
    # noget. Behold det vi kom med.
    logger.warning("inbox_gate: pak_ud svarede uventet: %r", type(ud).__name__)
    return navn, args


def _gaar_til_en_anden(navn: str, argumenter: dict[str, Any] | None) -> bool:
    """Er dette en udgående besked til en ANDEN bruger end Bjørn?

    12/10-2026 (Bjørn: «den skal være undtaget»). Målt samme dag: Michelles og
    Mikkels morgenbrief fejlede kl. 05:30 fordi gaten nægtede `send_discord_dm`
    — min egen åbne post havde fået to påmindelser. Konsekvensen var at en post
    i MIN indbakke lammede den proaktive kanal til ANDRE mennesker i 8,5 timer.

    Det er ikke gatens formål. Gaten beskytter Bjørn mod uverificerede
    mutationer i HANS navn; en DM til Michelle er ikke en mutation i hans navn,
    og hun kan hverken se eller lukke posten der blokerede den. At nægte den
    straffer den forkerte part.

    Grænsen er derfor `recipient`: er den sat, går beskeden til en anden og
    slipper igennem. Er den tom, er modtageren Bjørn selv (`send_dm_to_owner`)
    — og så gælder gaten uændret, for det er præcis den kanal den skal vogte.
    """
    if str(navn or "") != "send_discord_dm":
        return False
    return bool(str((argumenter or {}).get("recipient") or "").strip())


def _gatende_poster(bruger_id: str) -> list[dict[str, Any]] | None:
    """Åbne poster der MÅ gate. `None` = kunne ikke læses (fail-open).

    `None` og `[]` må ikke mappes sammen: en tom liste betyder «intet venter»,
    mens `None` betyder «jeg ved det ikke». Blev de ét, ville en DB-fejl se ud
    som en ren indbakke — og gaten var tavst slukket.
    """
    try:
        poster = db_inbox.liste(bruger_id=bruger_id, kun_aabne=True)
    except Exception as exc:  # noqa: BLE001
        logger.warning("inbox_gate: kunne ikke laese poster for %r — "
                       "mutationen SLIPPER igennem: %s", bruger_id, exc)
        return None
    # To veje ind i gaten, og kun to.
    #
    # 1) Jarvis' EGET arbejde, verificeret ved oprettelsen. «Det du selv har
    #    lovet kommer tilbage til dig.»
    # 2) En post Bjørn har sat `bloker` på. Det er ikke en omgåelse af
    #    skrive-kontrakten, det er dens anden halvdel: huset kan informere,
    #    Jarvis kan binde sig selv, og principalen kan KRÆVE — men kun ved en
    #    eksplicit handling, aldrig som standard (Bjørns valg 4/10).
    #
    # `ukendt` og `huset` kan stadig ALDRIG gate. Det er netop de to der ville
    # kunne sætte flaget ved et uheld.
    kandidater = [
        p for p in poster
        if p.get("kraever_handling") and (
            str(p.get("verificeret_ejer") or "") == db_inbox.EJER_JARVIS
            or (bool(p.get("bloker"))
                and str(p.get("verificeret_ejer") or "") == db_inbox.EJER_BRUGER)
        )
    ]
    if not kandidater:
        return []
    # En PLANLAGT vækning venter ikke på nogen. Rækkens `kraever_handling` er
    # et øjebliksbillede fra bookingen og opdateres ikke når vækningen fyrer,
    # så uden dette led gater hver vækning jeg booker til mig selv — målt
    # 4/10-2026, hvor gaten nægtede et `bash`-kald med min egen netop bookede
    # efterkontrol som grund.
    #
    # Reglen HENTES fra visningen, ikke kopieret her: to definitioner af
    # «venter» er præcis den drift der gav fire fejl i dette spor. Kan den ikke
    # hentes, falder vi tilbage til den gamle adfærd — og det skal SES.
    try:
        from core.services.inbox_view import planlagte_vaekning_ids
        planlagte = planlagte_vaekning_ids(bruger_id)
    except Exception as exc:  # noqa: BLE001
        logger.warning("inbox_gate: kunne ikke hente planlagte vaekninger — "
                       "falder tilbage til raekkens eget flag: %s", exc)
        planlagte = set()
    return [p for p in kandidater
            if not (str(p.get("kildetype") or "") == "wakeup"
                    and str(p.get("kilde_id") or p.get("id") or "") in planlagte)]


#: Husets ENE mærkning, importeret. Jeg skrev først min egen her, og det var
#: den samme fejl jeg lige havde advaret om i Opgave 12: to definitioner af
#: samme regel driver fra hinanden, og så bliver det ene filter stille
#: virkningsløst.
#:
#: `visible_run_guard_notices.SYSTEM_MAERKE` har de tre egenskaber der gør
#: formen virksom: den siger hvad den ER, hvad den IKKE er, og den **forbyder
#: eksplicit at læse den som samtykke**. Den sidste er vigtigst — uden den kan
#: en systembesked blive et «ja».
#:
#: Og den er allerede den tekst `fjern_menneske_noter` genkender, så en
#: mærkning herfra kan filtreres af de samme to lag.
def _system_maerke() -> str:
    try:
        from core.services.visible_run_guard_notices import SYSTEM_MAERKE
        return SYSTEM_MAERKE
    except Exception as exc:  # noqa: BLE001
        # Kan husets maerkning ikke hentes, maerker vi ALLIGEVEL — umaerket
        # tekst i jeg-form startede runder i Bjoerns navn, og det er den
        # vaerste af de to udfald. Men fejlen skal ses.
        logger.warning("inbox_gate: kunne ikke hente husets systemmaerke: %s", exc)
        return ("[SYSTEM — IKKE FRA BJØRN] Automatisk haendelse, IKKE en besked "
                "fra brugeren. Maa IKKE laeses som samtykke.")


def _spor(kind: str, payload: dict[str, Any]) -> None:
    """Publicér til eventbussen. Kaster aldrig.

    Sporet er ikke pynt: Opgave 7 skal kunne PARRE hændelser per post-id og
    bruger-id, og skelne `done`, `drop`, udløb, fail-open og DB-fejl. «released
    uden årsag» er ikke efterlevelse — og uden et spor pr. trin kan de to
    heed-rater ikke måles hver for sig. R2's punkt 2 ventede fra 13. juni på en
    måling der aldrig blev lavet, fordi tallene ikke blev skrevet nogen steder.
    """
    try:
        from core.eventbus.bus import event_bus
        event_bus.publish(kind, payload)
    except Exception as exc:  # noqa: BLE001
        # Telemetrien maa aldrig vaelte gaten. Men en bus der er nede goer hele
        # Opgave 7 blind, saa den skal kunne SES.
        logger.warning("inbox_gate: kunne ikke spore %s: %s", kind, exc)


def _varsel(poster: list[dict[str, Any]]) -> str:
    n = len(poster)
    ider = ", ".join(str(p["id"]) for p in poster[:3])
    mere = f" (+{n - 3} mere)" if n > 3 else ""
    return (f"{_system_maerke()}\n"
            f"{n} post(er) venter i indbakken: {ider}{mere} → kald `inbox`")


def _naegtelse(poster: list[dict[str, Any]], navn: str) -> str:
    linjer = [f"  {p['id']}  «{str(p.get('beskrivelse') or '')[:60]}»" for p in poster[:5]]
    return (f"{_system_maerke()}\n"
            f"`{navn}` er naegtet: {len(poster)} post(er) i indbakken har faaet "
            f"paamindelser uden at blive afgjort.\n" + "\n".join(linjer) +
            "\nLuk hver med `inbox_done(id)` eller `inbox_drop(id, reason)`. "
            "Et blik paa `inbox` frigiver ikke — afgoerelsen goer.")


#: Værktøjer agent-kvitterings-gaten låser. BEVIDST kun `bash`: `bash_session_run`
#: og `operator_bash_session_*` er Bjørns aftalte flugtvej udenom gates
#: (`er_bagdoer`) og rammes aldrig — også fordi kvitteringen ellers ikke kunne
#: gives, hvis alt andet var låst.
_AGENT_KVITTERING_LAAST: Final[frozenset[str]] = frozenset({"bash"})


def _ukvitterede_fejlede_agenter(bruger_id: str) -> list[str]:
    """Id'er på ejerens TERMINALE assignments med endnu ikke leverede resultater. Kaster ved DB-fejl.

    Gaten beskytter leveringen til modelkonteksten, ikke brugerens separate
    kvittering i Desk. Målt 26/11-2026: et resultat i
    ``claimed_by_model_step`` var atomisk leveret, men blev stadig valgt af
    ``!= 'acknowledged'`` og blokerede næste ``bash``. Kun terminale assignments
    tæller. Navnet er historisk.

    SESSION-FILTER (målt 30/11-2026): ``claim_pending_results`` kræver at både
    ejer OG ``origin_session_id`` matcher, så en leverance fra en afsluttet
    session kan ALDRIG hentes i en anden. Uden filteret låste 59 forældede
    claims fra tre døde sessioner enhver senere ``bash`` — en gæld der ikke kan
    betales i den tur der straffes. Er sessionen ukendt (heartbeat, intern
    kontekst), bevares den gamle adfærd: så gælder gaten for alt.
    """
    from core.runtime.db_agent_contract import ASSIGNMENT_TERMINAL, _conn
    try:
        from core.identity.workspace_context import current_session_id
        _sid = str(current_session_id() or "")
    except Exception:  # uden en session maa filteret ikke gætte — bred adfaerd er den sikre
        _sid = ""
    marks = ",".join("?" for _ in ASSIGNMENT_TERMINAL)
    session_filter = " AND o.origin_session_id=?" if _sid else ""
    args: list[Any] = [bruger_id, *sorted(ASSIGNMENT_TERMINAL)]
    if _sid:
        args.append(_sid)
    rows = _conn().execute(
        "SELECT a.assignment_id FROM agent_assignments a "
        f"WHERE a.owner_user_id=? AND a.status IN ({marks}) AND EXISTS ("
        "SELECT 1 FROM agent_result_outbox o WHERE o.assignment_id=a.assignment_id "
        "AND o.delivery_status IN ('accepted','delivered')" + session_filter + ") "
        "ORDER BY a.created_at, a.rowid",
        tuple(args)).fetchall()
    return [str(r["assignment_id"]) for r in rows]


def _agent_kvittering_naegtelse(ider: list[str], navn: str) -> str:
    vist = ", ".join(ider[:5]) + (f" (+{len(ider) - 5} mere)" if len(ider) > 5 else "")
    return (f"{_system_maerke()}\n"
            f"`{navn}` er naegtet: {len(ider)} afsluttet(de) agent-koersel(er) har ikke-kvitterede "
            f"resultater: {vist}.\n"
            "Kvitter hver: `POST /agents/contract/assignments/{assignment_id}/acknowledge` "
            "(service: `agent_contract_projection.acknowledge(owner, assignment_id)`). "
            "At slette worktree/gren rydder IKKE `agent_assignments` — kun kvitteringen "
            "goer. `bash_session_run` er upaavirket.")


def _flugtvej_findes() -> bool:
    """Er den flugtvej gaten SELV annoncerer faktisk tilgaengelig?

    `_agent_kvittering_naegtelse` siger «`bash_session_run` er upaavirket» — men
    et værktøj der ikke er i det aktive scope findes reelt ikke for modellen.
    Maalt 16/11-2026: `is_tool_allowed(role='owner', scope='code',
    name='bash_session_run')` svarede False, mens gaten pegede paa den som den
    eneste vej ud. Naegtelsen var dermed en laas uden noegle, og den maatte
    brydes i haanden via operator-broen.

    Det er praecis den fejlform filens egen indledning advarer om: en gate der
    blokerer naar den ikke kan laese — eller ikke kan frigives — er vaerre end
    ingen gate, fordi den ikke kan slaaes fri.

    Fail-open: kan scopet ikke afgoeres, antages flugtvejen at findes, saa
    gammel adfaerd bevares uaendret.
    """
    try:
        from core.identity.workspace_context import current_role
        from core.tools.tool_scoping import allowed_tool_names, current_tool_scope
        scope = current_tool_scope()
        if not scope:
            # Ubegraenset katalog (legacy-vejen): alt er naaeligt.
            return True
        # SAMME funktion som `load_more_tools` selv filtrerer med. `is_tool_allowed`
        # er en ANDEN sandhed: maalt 16/11-2026 svarede den True i chat-scope for
        # et vaerktoej der ikke laa i nogen chat-liste. To definitioner af samme
        # regel driver fra hinanden — det er praecis den drift filen advarer om.
        tilladte = allowed_tool_names(role=current_role(), scope=scope,
                                      all_names=["bash_session_run"])
        return "bash_session_run" in tilladte
    except Exception as exc:  # noqa: BLE001
        logger.warning("inbox_gate: kunne ikke afgoere om flugtvejen findes: %s", exc)
        return True


def _agent_kvittering_gate(bruger_id: str, navn: str) -> dict[str, Any] | None:
    """Naegtelsen hvis `navn` er låst af ukvitterede fejl, ellers None.

    Fald-retning: kan tilstanden ikke læses, STANDSER vi (og logger hvorfor) —
    modsat indbakke-posterne ovenfor. Flugtvejen er `bash_session_run`.

    Gaten hører til EJERENS tur. En agent-worker kan ikke kvittere (værktøjet
    er ikke i dens sæt), og den bærer ejerens id — så uden denne undtagelse
    ville en FÆRDIG agents ukvitterede resultat låse dens endnu kørende
    søskende midt i arbejdet, uden nogen vej ud. Målt 16/11-2026: tre agenter
    kørte parallelt og ville ramme præcis det.
    """
    if navn not in _AGENT_KVITTERING_LAAST:
        return None
    try:
        from core.services.operator_channel import er_agent_koersel
        if er_agent_koersel():
            return None
    except Exception as exc:  # noqa: BLE001
        # Kan skellet ikke afgøres, gælder gaten — den er den sikre side for
        # ejeren, og en agent har `bash_session_run`.
        logger.warning("inbox_gate: kunne ikke afgoere agent-koersel: %s", exc)
    try:
        ider = _ukvitterede_fejlede_agenter(bruger_id)
    except Exception as exc:  # noqa: BLE001
        logger.warning("inbox_gate: kunne ikke laese agent-assignments for %r — "
                       "%s NAEGTES (fail-closed): %s", bruger_id, navn, exc)
        _spor("inbox_gate.fail_closed", {"bruger_id": bruger_id, "tool_name": navn,
                                         "aarsag": "db-fejl"})
        return {"blokeret": True, "poster": [], "grund": "fail-closed: kunne ikke laese agent-assignments",
                "varsel": (f"{_system_maerke()}\n`{navn}` er naegtet: tilstanden for "
                           f"agent-koersler kunne ikke laeses ({type(exc).__name__}). "
                           "Proev igen, eller brug `bash_session_run`.")}
    if not ider:
        return None
    # En naegtelse uden en vej ud er en laas, ikke en gate. Er flugtvejen ikke
    # i scopet, slippes mutationen igennem med et SPORET varsel — ellers kan
    # hverken jeg eller nogen anden kvittere, og tilstanden kan aldrig forlade
    # sig selv. Maalt 16/11-2026: deadlocken maatte brydes via operator-broen.
    if not _flugtvej_findes():
        logger.warning("inbox_gate: %s ville vaere naegtet, men flugtvejen "
                       "`bash_session_run` er ikke i scopet — slipper igennem "
                       "for at undgaa en laas uden noegle", navn)
        _spor("inbox_gate.fail_open", {"bruger_id": bruger_id, "tool_name": navn,
                                       "poster": ider,
                                       "aarsag": "flugtvej ikke i scope"})
        return None
    _spor("inbox_gate.blocked", {"bruger_id": bruger_id, "tool_name": navn,
                                 "poster": ider, "aarsag": "ukvitteret_agent_fejl"})
    return {"blokeret": True, "poster": ider, "varsel": _agent_kvittering_naegtelse(ider, navn),
            "grund": f"{len(ider)} afsluttet(de) agent-koersel(er) med ukvitterede resultater"}


def evaluer_inbox_mutation(
    bruger_id: str,
    vaerktoejsnavn: str,
    argumenter: dict[str, Any] | None = None,
    *,
    tur: str = "",
) -> dict[str, Any]:
    """Skal `vaerktoejsnavn` nægtes, eller skal der bare påmindes?

    Returnerer altid typet:
    `{"blokeret": bool, "poster": [id…], "varsel": str, "grund": str}`.

    `tur` er turens id (run_id) og bruges som påmindelsens idempotens-nøgle:
    højst ÉN påmindelse pr. post pr. tur. Uden den kunne en enkelt tur med
    mange mutationer tælle sig op til tærsklen alene og springe hele den
    høflige anmodning over — præcis den støj R2 blev kritiseret for.
    """
    tomt = {"blokeret": False, "poster": [], "varsel": "", "grund": ""}
    bruger_id = str(bruger_id or "").strip()
    if not bruger_id:
        # Ingen autentificeret bruger ⇒ ingen poster der kan gate. Blokerede vi
        # her, ville en ubundet kontekst (scripts, daemoner) kunne låse sig
        # selv ude af en flade de ikke engang har poster i.
        return {**tomt, "grund": "ingen bruger"}
    if not _gate_tændt():
        return {**tomt, "grund": "kontakt slukket"}

    from core.services.r2_5_haandhaevelse import er_bagdoer, er_mutation
    navn, args = _aegte_kald(vaerktoejsnavn, argumenter)
    # Bagdørene FØRST. `bash_session*` og `operator_bash_session*` er Bjørns
    # aftalte vej udenom systemet, og en inbox-post må ikke utilsigtet fjerne
    # den. `er_mutation` afviser dem også, men rækkefølgen gør hensigten
    # læsbar frem for at hvile på en anden funktions interne detalje.
    if er_bagdoer(navn):
        return {**tomt, "grund": "bagdoer"}
    # Agent-kvittering: `bash` låses til fejlede agent-kørsler er kvitteret —
    # uanset kommandoens art (en «ryd op»-kommando er netop det der snyder).
    _akv = _agent_kvittering_gate(bruger_id, navn)
    if _akv is not None:
        return {**tomt, **_akv}
    # 12/10-2026: udgående besked til en ANDEN bruger er ikke en mutation i
    # Bjørns navn — se `_gaar_til_en_anden`. Den skal slippe, ellers kan en
    # post i MIN indbakke lamme kanalen til Michelle og Mikkel (målt 8,5 timer).
    if _gaar_til_en_anden(navn, args):
        return {**tomt, "grund": "udgaaende til en anden bruger"}
    if not er_mutation(navn, args):
        # Læse-værktøjer slipper ALTID igennem: han skal kunne komme fri, og
        # `inbox`/`inbox_done`/`inbox_drop` er selv læse/bogførings-kald.
        return {**tomt, "grund": "ikke en mutation"}

    poster = _gatende_poster(bruger_id)
    if poster is None:
        _spor("inbox_gate.fail_open", {"bruger_id": bruger_id, "tool_name": navn,
                                       "tur": tur, "aarsag": "db-fejl"})
        return {**tomt, "grund": "fail-open: kunne ikke laese indbakken"}
    if not poster:
        return {**tomt, "grund": "intet venter"}

    graense = _foer_blok()
    modne = [p for p in poster if int(p.get("paamindelser") or 0) >= graense]
    if modne:
        _spor("inbox_gate.blocked", {
            "bruger_id": bruger_id, "tool_name": navn, "tur": tur,
            "poster": [str(p["id"]) for p in modne],
            "graense": graense})
        return {"blokeret": True,
                "poster": [str(p["id"]) for p in modne],
                "varsel": _naegtelse(modne, navn),
                "grund": f"{len(modne)} post(er) med >= {graense} paamindelser"}

    # TRIN 1: påmind, men slip igennem. Tællingen sker KUN når påmindelsen
    # faktisk blev leveret — derfor noteres den her, i samme greb som varslet
    # dannes, og ikke når gaten blev spurgt.
    leveret: list[dict[str, Any]] = []
    for p in poster:
        r = db_inbox.noter_paamindelse(bruger_id=bruger_id, kilde_id=str(p["id"]),
                                       tur=tur or "ukendt-tur")
        if r.get("status") == "ok":
            leveret.append(p)
    if not leveret:
        # Alle poster havde allerede faaet deres paamindelse i DENNE tur.
        # Mutationen slipper igennem uden et nyt varsel — ellers ville samme
        # linje gentages i hver runde.
        return {**tomt, "poster": [str(p["id"]) for p in poster],
                "grund": "paamindet i denne tur"}
    _spor("inbox_gate.reminded", {
        "bruger_id": bruger_id, "poster": [str(p["id"]) for p in leveret],
        "tool_name": navn, "tur": tur,
        "paamindelser": {str(p["id"]): int(p.get("paamindelser") or 0) + 1
                         for p in leveret}})
    return {**tomt, "poster": [str(p["id"]) for p in leveret],
            "varsel": _varsel(leveret),
            "grund": f"trin 1: paamindede {len(leveret)} post(er)"}


__all__ = ["NERVE", "evaluer_inbox_mutation"]
