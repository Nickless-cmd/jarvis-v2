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
    from core.services import inbox_binding
    scope = inbox_binding.current_inbox_scope()
    if scope is None or inbox_binding.canonical_owner(bruger_id) != scope.owner_id:
        return None
    snapshot = inbox_binding.scoped_items(scope, limit=None)
    if snapshot['status'] == 'unknown':
        return None
    poster = []
    unresolved = snapshot['status'] == 'partial'
    for post in snapshot['items']:
        decision = inbox_binding.decision_for_item(post, action='read')
        # Readable future notifications do not impose a current dependency.
        if decision.allowed and decision.authority.due_at:
            from datetime import UTC, datetime
            if datetime.fromisoformat(decision.authority.due_at) > datetime.now(UTC):
                continue
        if not decision.allowed:
            unresolved = True
            continue
        poster.append(post)
    if not poster and unresolved:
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
    return kandidater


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
    ci_kvittering = (
        "\nFor CI-svar skal du først kalde `inbox_ack(id)`."
        if any(p.get("kildetype") == "ci_svar" for p in poster)
        else ""
    )
    return (f"{_system_maerke()}\n"
            f"`{navn}` er naegtet: {len(poster)} post(er) i indbakken har faaet "
            f"paamindelser uden at blive afgjort.\n" + "\n".join(linjer) +
            "\nLuk hver med `inbox_done(id)` eller `inbox_drop(id, reason)`. "
            "Et blik paa `inbox` frigiver ikke — afgoerelsen goer." + ci_kvittering)


def _ukvitterede_fejlede_agenter(bruger_id: str) -> list[str] | None:
    """Pending same-scope terminale agent-resultater. `None` ved ukendt scope (blokerer aldrig globalt)."""
    from core.services import inbox_binding
    from core.services.agent_result_inbox_adapter import pending_agent_results

    scope = inbox_binding.capture_authenticated_scope()
    if scope is None or inbox_binding.canonical_owner(bruger_id) != scope.owner_id:
        return None
    if scope.domain not in inbox_binding.SOURCE_DOMAINS["agent_result"]:
        return []
    snapshot = pending_agent_results(scope)
    if snapshot.get("status") == "unknown":
        return None
    return [str(item["assignment_id"]) for item in snapshot.get("items") or ()]


def _agent_kvittering_naegtelse(
    ider: list[str], navn: str, *, missing_recovery_tool: bool = False,
) -> str:
    vist = ", ".join(ider[:5]) + (f" (+{len(ider) - 5} mere)" if len(ider) > 5 else "")
    if missing_recovery_tool:
        return (
            f"{_system_maerke()}\n"
            f"`{navn}` er naegtet (missing_recovery_tool): {len(ider)} afsluttet(de) "
            f"agent-koersel(er) i dette scope har ukvitterede resultater: {vist}.\n"
            "Brug `inbox` til at inspicere resultaterne og `inbox_ack(id)` til at kvittere, "
            "naar `inbox_ack` er registreret i vaerktoejsscopet. Blokeringen bevares til "
            "hvert resultat er kvitteret."
        )
    return (
        f"{_system_maerke()}\n"
        f"`{navn}` er naegtet: {len(ider)} afsluttet(de) agent-koersel(er) i dette scope "
        f"har ikke-kvitterede resultater: {vist}.\n"
        "Brug `inbox` til at laese detaljer og kvittér hver med `inbox_ack(id)`. "
        "Laesning (`inbox`), model-claim eller sletning af worktree/gren kvitterer IKKE — "
        "kun `inbox_ack(id)` frigiver blokeringen."
    )


def _flugtvej_findes() -> bool:
    """Er det native kvitteringsvaerktoej (`inbox_ack`) tilgaengeligt i aktuelt scope?

    Manglende vaerktoej frigiver ALDRIG blokeringen: gaten returnerer typet
    `missing_recovery_tool` med `blokeret=True`.
    """
    try:
        from core.identity.workspace_context import current_role
        from core.tools.tool_scoping import allowed_tool_names, current_tool_scope
        scope = current_tool_scope()
        if not scope:
            return True
        tilladte = allowed_tool_names(
            role=current_role(), scope=scope, all_names=["inbox_ack"],
        )
        return "inbox_ack" in tilladte
    except Exception as exc:  # noqa: BLE001
        logger.warning("inbox_gate: kunne ikke afgoere om recovery-vaerktoejet findes: %s", exc)
        return False


def _agent_kvittering_gate(bruger_id: str, navn: str) -> dict[str, Any] | None:
    """Bloker alle tilsvarende mutationer (via `applicable_mutation`) ved ukvitterede
    same-scope agent-resultater. Recovery-vaerktoejer er undtaget foer kald hertil."""
    try:
        from core.services.operator_channel import er_agent_koersel
        if er_agent_koersel():
            return None
    except Exception as exc:  # noqa: BLE001
        logger.warning("inbox_gate: kunne ikke afgoere agent-koersel: %s", exc)
    try:
        ider = _ukvitterede_fejlede_agenter(bruger_id)
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "inbox_gate: kunne ikke laese agent-resultater for %r — "
            "%s NAEGTES (fail-closed): %s", bruger_id, navn, exc,
        )
        _spor("inbox_gate.fail_closed", {
            "bruger_id": bruger_id, "tool_name": navn, "aarsag": "db-fejl",
        })
        return {
            "blokeret": True,
            "status": "mandatory_gate_error",
            "poster": [],
            "grund": f"fail-closed: kunne ikke laese agent-resultater ({type(exc).__name__})",
            "varsel": (
                f"{_system_maerke()}\n`{navn}` er naegtet: tilstanden for "
                f"agent-resultater i dette scope kunne ikke laeses ({type(exc).__name__}). "
                "Brug `inbox` eller `inbox_ack(id)` efter genopretning."
            ),
        }
    if ider is None or not ider:
        return None
    if not _flugtvej_findes():
        logger.warning(
            "inbox_gate: %s naegtet (missing_recovery_tool): `inbox_ack` er ikke "
            "i det aktive vaerktoejsscope — blokeringen bevares", navn,
        )
        _spor("inbox_gate.missing_recovery_tool", {
            "bruger_id": bruger_id, "tool_name": navn, "poster": ider,
            "missing_tool": "inbox_ack", "aarsag": "missing_recovery_tool",
        })
        return {
            "blokeret": True,
            "status": "missing_recovery_tool",
            "missing_tool": "inbox_ack",
            "poster": ider,
            "varsel": _agent_kvittering_naegtelse(ider, navn, missing_recovery_tool=True),
            "grund": "missing_recovery_tool: inbox_ack mangler i aktuelt vaerktoejsscope",
        }
    _spor("inbox_gate.blocked", {
        "bruger_id": bruger_id, "tool_name": navn, "poster": ider,
        "aarsag": "ukvitteret_agent_resultat",
    })
    return {
        "blokeret": True,
        "status": "blocked",
        "poster": ider,
        "varsel": _agent_kvittering_naegtelse(ider, navn, missing_recovery_tool=False),
        "grund": f"{len(ider)} afsluttet(de) agent-koersel(er) med ukvitterede resultater",
    }


def haandter_inbox_gate_fejl(
    vaerktoejsnavn: str,
    argumenter: dict[str, Any] | None,
    exc: Exception,
    *,
    tur: str = "",
) -> dict[str, Any]:
    """Smal fejlhaandtering for executor's inbox_gate-except: obligatoriske
    code-scope fejl maa aldrig blive til blanket-except succes, mens
    recovery-vaerktoejer og ukendt scope ikke maa blokere globalt."""
    navn, args = _aegte_kald(vaerktoejsnavn, argumenter)
    try:
        from core.services.inbox_gate_effect import applicable_mutation
        if not applicable_mutation(navn, args):
            return {"blokeret": False, "poster": [], "varsel": "", "grund": "ikke en mutation"}
    except Exception:
        if navn in {"inbox", "inbox_ack", "inbox_done", "inbox_drop"}:
            return {"blokeret": False, "poster": [], "varsel": "", "grund": "recovery"}
    try:
        from core.services import inbox_binding
        scope = inbox_binding.capture_authenticated_scope()
    except Exception:
        scope = None
    if scope is None or scope.domain not in inbox_binding.SOURCE_DOMAINS["agent_result"]:
        logger.warning("inbox_gate: forudsaetningen fejlede i ukendt/ikke-obligatorisk scope: %s", exc)
        return {"blokeret": False, "coverage": "unknown", "poster": [], "varsel": "",
                "grund": f"unknown: {type(exc).__name__}"}
    logger.warning("inbox_gate: obligatorisk forudsaetning fejlede i code-scope, naegter %s: %s", navn, exc)
    _spor("inbox_gate.fail_closed", {
        "bruger_id": scope.owner_id, "tool_name": navn, "tur": tur,
        "aarsag": f"mandatory_gate_error:{type(exc).__name__}",
    })
    return {
        "blokeret": True,
        "status": "mandatory_gate_error",
        "poster": [],
        "grund": f"mandatory_gate_error: {type(exc).__name__}",
        "varsel": (
            f"{_system_maerke()}\n`{navn}` er naegtet: obligatorisk indbakke-/agent-gate "
            f"fejlede ({type(exc).__name__}). Brug `inbox` eller `inbox_ack(id)` efter genopretning."
        ),
    }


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

    navn, args = _aegte_kald(vaerktoejsnavn, argumenter)
    from core.services.inbox_gate_effect import applicable_mutation
    if not applicable_mutation(navn, args):
        return {**tomt, "grund": "ikke en mutation"}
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
    from core.services import inbox_attention
    receipt = inbox_attention.check(bruger_id, tur, _foer_blok())
    if receipt and receipt["blokeret"]:
        _spor("inbox_gate.blocked", {"bruger_id": bruger_id, "tool_name": navn,
              "poster": receipt["poster"], "aarsag": receipt["grund"]})
        return receipt
    normal = _ordinary_gate(bruger_id, navn, tur, tomt)
    if not receipt:
        return normal
    if normal["blokeret"]:
        normal["varsel"] += "\n" + receipt["varsel"]
        normal["poster"].extend(receipt["poster"])
        return normal
    if normal.get("varsel"):
        receipt["varsel"] += "\n" + normal["varsel"]
        receipt["poster"].extend(normal["poster"])
    _spor("inbox_gate.reminded", {"bruger_id": bruger_id, "tool_name": navn,
          "poster": receipt["poster"], "aarsag": receipt["grund"]})
    return receipt


def _ordinary_gate(bruger_id, navn, tur, tomt):
    poster = _gatende_poster(bruger_id)
    if poster is None:
        _spor("inbox_gate.fail_open", {"bruger_id": bruger_id, "tool_name": navn,
                                       "tur": tur, "aarsag": "db-fejl"})
        return {**tomt, "coverage": "unknown", "grund": "unknown: kunne ikke laese den aktuelle indbakke"}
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


__all__ = ["NERVE", "evaluer_inbox_mutation", "haandter_inbox_gate_fejl"]
