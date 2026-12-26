"""Én doer ind og ud af en godkendelse — Fase 4's sidste stykke.

Spec'en: «move policy resolution, request/decision persistence, answerer
dispatch, expiry, and the Phase 3 atomic claim bridge behind
`ApprovalRuntime`.»

## Hvad der faktisk var spredt — maalt, ikke antaget

BESLUTNINGEN var allerede samlet: tre svarere (chat /approve, /deny, cowork)
gaar alle gennem `resolve_pending_approval`, hvor udloeb, ejerskab, digest og
den atomiske overtagelse ligger. Den doer skal ikke bygges om; den virker.

KORTET var derimod bygget i haanden FIRE steder. Det er ikke teoretisk: hver
gang Fase 4 tilfoejede et felt — ejer, tidsstempel, digest — skulle det
tilfoejes fire gange, og en glemt kopi ville have vaeret et stille hul. Tre
gange paa én dag har det moenster kostet en ekstra runde.

Derfor er dette moduls kerne `build_request()`: ét sted der ved hvordan et
gyldigt kort ser ud, saa et nyt kald-sted ikke KAN glemme et felt.

UDLOEBET blev kun tjekket to steder — ved svar og ved opstart. Et udloebet kort
blev altsaa liggende i filen til nogen roerte det. Ikke et sikkerhedshul (svar
afvises), men tilstanden loej om hvad der var i vente. `sweep_expired()` er
fejningen der manglede.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

logger = logging.getLogger(__name__)

# Felter ethvert kort SKAL have. Fase 4 tilfoejede de tre sidste én ad gangen,
# hver gang fire steder. Listen er her saa en test kan haevde den.
PAAKRAEVEDE = ("tool_name", "arguments", "run_id", "session_id",
               "created_at", "owner_user_id", "invocation_digest")


def new_id() -> str:
    return f"approval-{uuid4().hex[:12]}"


def build_request(*, tool_name: str, arguments: dict[str, Any],
                  result: Any, run: Any,
                  created_at: str | None = None) -> dict[str, Any]:
    """Byg et gyldigt godkendelses-kort. Det ENE sted formen bor.

    `run` giver ejer og herkomst; resten kommer fra kaldet. Ejeren og digesten
    udledes gennem `visible_runs`' egne hjaelpere, saa der ikke opstaar en
    anden definition af «hvem» og «samme kald».
    """
    import core.services.visible_runs as _vr

    return {
        "tool_name": tool_name,
        "arguments": arguments,
        "result": result,
        "run_id": getattr(run, "run_id", "") or "",
        "session_id": getattr(run, "session_id", "") or "",
        # Fladen turen blev skrevet fra. Uden den ved notifikationen ikke
        # hvor den skal hen, og falder tilbage på en rangliste over enheder.
        "surface": getattr(run, "surface", "") or "",
        "created_at": created_at or datetime.now(UTC).isoformat(),
        "owner_user_id": _vr._godkendelses_ejer(run),
        "invocation_digest": _vr._kald_digest(tool_name, arguments),
    }


# ── Godkendelsen som historik ───────────────────────────────────────────────
#
# MAALT 31/10-2026: et godkendelses-kort levede KUN i `pendingApproval` i
# klientens hukommelse. Efter en reload var det væk — og en afgjort godkendelse
# blev aldrig til noget man kunne scrolle tilbage til. Bjoerns symptom:
# «approval cards maa ikk kunne doe et run».
#
# Formen er bevidst APPEND-ONLY: anmodningen og afgoerelsen er TO haendelser,
# ikke én raekke der opdateres. En UPDATE ville bryde ledgerens append-only-
# invariant, hvor raekken ER en projektion af en haendelse der allerede er
# skrevet. Klienten grupperer paa `approval_id` og viser den seneste status.
#
# Self-safe: en fejlet persistering maa ALDRIG vaelte godkendelses-flowet. Et
# kort der ikke kan gemmes er daarligt; et kort der ikke kan VISES fordi
# skrivningen kastede, er vaerre.

def _handling_fra_historikken(session_id: str, approval_id: str) -> str:
    """Kommandoen fra den række godkendelsen FØRST blev skrevet med.

    Kun til udfalds-hændelser: de kommer bagefter, hvor `arguments` er væk.
    Fejler opslaget, skrives rækken uden kommando — men ALDRIG uden status.
    """
    try:
        import json as _json
        import sqlite3

        from core.runtime import db as runtime_db

        conn = sqlite3.connect(str(runtime_db.DB_PATH))
        try:
            row = conn.execute(
                "SELECT content_json FROM chat_messages "
                "WHERE session_id = ? AND role = 'approval_request' "
                "AND content_json LIKE ? ORDER BY id LIMIT 1",
                (session_id, f"%{approval_id}%"),
            ).fetchone()
        finally:
            conn.close()
        if not row:
            return ""
        blokke = _json.loads(row[0] or "[]")
        return str((blokke[0] if blokke else {}).get("action") or "")
    except Exception:  # intet opslag = ingen kommando i teksten, ikke ingen række
        return ""


def persist_approval_message(
    *, approval_id: str, kort: dict[str, Any], status: str,
    decided_by: str = "",
) -> str | None:
    """Skriv en godkendelses-haendelse ind i samtalens historik.

    `status` er en af ``pending`` / ``approved`` / ``denied`` / ``expired``.
    Returnerer raekkens message_id, eller ``None`` hvis den ikke kunne skrives.
    """
    import json

    try:
        sid = str(kort.get("session_id") or "").strip()
        if not sid:
            return None
        tool = str(kort.get("tool_name") or "").strip()
        args = kort.get("arguments")
        handling = ""
        if isinstance(args, dict):
            handling = str(args.get("command") or args.get("path") or "")
        if not handling:
            handling = str((kort.get("result") or {}).get("command") or "")
        if not handling:
            # Udfaldet skrives BAGEFTER (fx `failed` eller `outcome_unknown`),
            # og dér findes argumenterne ikke længere — kun digesten. Men
            # rækken fra `pending` bærer dem. Uden dette stod der «failed: bash»
            # uden kommandoen, og så kan man ikke se HVAD der ikke skete.
            handling = _handling_fra_historikken(sid, str(approval_id))
        foerste_linje = handling.splitlines()[0][:160] if handling else ""

        _praefiks = {
            "pending": "Godkendelse afventer",
            "approved": "Godkendt",
            "denied": "Afvist",
            "expired": "Udløb uden svar",
        }.get(status, status)
        content = f"{_praefiks}: {tool}" + (f" — {foerste_linje}" if foerste_linje else "")

        # Formen er en LISTE af blokke, ikke et objekt — maalt 31/10-2026:
        # `_content_json_for_row` returnerer kun gemt JSON naar det er en liste,
        # ellers rekonstruerer den blokke fra teksten, og saa ville de
        # strukturelle felter vaere tabt for klienten. En blok-type er samtidig
        # den form resten af transcriptet allerede taler.
        content_json = json.dumps([{
            "type": "approval",
            "approval_id": str(approval_id),
            "tool": tool,
            "action": handling,
            "status": status,
            "risk": str((kort.get("result") or {}).get("classification") or ""),
            "run_id": str(kort.get("run_id") or ""),
            "created_at": str(kort.get("created_at") or ""),
            "decided_by": str(decided_by or ""),
            "decided_at": (
                datetime.now(UTC).isoformat()
                if status != "pending" else ""
            ),
        }], ensure_ascii=False)

        from core.services.chat_sessions import append_chat_message

        raekke = append_chat_message(
            session_id=sid,
            role="approval_request",
            content=content,
            content_json=content_json,
            user_id=str(kort.get("owner_user_id") or ""),
            run_id=str(kort.get("run_id") or ""),
        )
        # `append_chat_message` returnerer noeglen `id`, ikke `message_id` —
        # maalt 31/10-2026. At laese det forkerte felt gav en raekke der BLEV
        # skrevet og en funktion der svarede None: praecis den tavse fejlform
        # hvor «skete det?» og «gik det galt?» ser ens ud.
        return str((raekke or {}).get("id") or "") or None
    except Exception:
        logger.debug(
            "kunne ikke persistere godkendelses-haendelse %s (%s)",
            approval_id, status, exc_info=True,
        )
        return None


def pending_for_session(session_id: str) -> dict[str, Any] | None:
    """Det ventende godkendelses-kort for ÉN samtale — eller ``None``.

    ## Hvorfor den findes (20/9-2026)

    Desk får kortet som et LIVE-event i streamen; mobilen finder det ved at
    polle. Er streamen ikke forbundet i det øjeblik kortet laves — en
    genforbindelse, et vindue der lige er åbnet, et svar der kom videre efter
    en afbrydelse — ser desk det ALDRIG. Bjørn 20/9-2026: «jeg sidder og laver
    noget med ham i desk og så står han bare og hænger, indtil jeg kigger på
    min telefon og så ligger der et approval card».

    Kortet har hele tiden vidst hvilken samtale det hørte til
    (`build_request` sætter `session_id`); der var bare ingen der kunne spørge.

    Nyeste først, så et gammelt kort ikke skygger for det han venter på.
    """
    sid = str(session_id or "").strip()
    if not sid:
        return None
    import core.services.visible_runs as _vr

    kandidater = [
        {**kort, "approval_id": aid}
        for aid, kort in _vr.godkendelser_nu().items()
        if str((kort or {}).get("session_id") or "") == sid
    ]
    if not kandidater:
        return None
    kandidater.sort(key=lambda k: str(k.get("created_at") or ""), reverse=True)
    return kandidater[0]


def pending_for_owner(user_id: str) -> dict[str, Any] | None:
    """Det ventende kort for en EJER — uanset hvilken samtale det hører til.

    ## Hvorfor den findes (20/9-2026, samme aften som `pending_for_session`)

    Session-udgaven lukkede kun det halve hul. Bjørn 20/9: «der ligger en jeg
    ikke kan få lov at se som skal godkendes, den holder hans run».

    Målt i det øjeblik: FIRE kort ventede, alle i session
    `chat-ceb50330…` — en samtale desk ikke selv streamede. Desk spurgte kun
    om sin EGEN arbejdende session, og kun mens dens egen stream kørte. To
    gates, og kortene lå uden for dem begge.

    Et kort hører til en ejer, ikke til det vindue der tilfældigvis er åbent.
    Nyeste først, og `session_id` følger med, så klienten kan sige HVOR det
    kom fra i stedet for at vise et kort uden ophav.
    """
    uid = str(user_id or "").strip()
    if not uid:
        return None
    import core.services.visible_runs as _vr

    # Udløbne kort er IKKE ventende (11/11-2026).
    #
    # `godkendelser_nu` læser bevidst disken råt, så et udløbet kort kan
    # afvises med «udløbet» i stedet for at forsvinde. Men den filtrering
    # hører til RESOLVE-stien — her betyder et udløbet kort noget andet:
    # klienten får det, ser at fristen er passeret, rydder det, spørger igen
    # to sekunder senere og får det SAMME døde kort. Målt 11/11-2026: fire
    # kort, 5,7–14,5 timer gamle, gav en notifikations-løkke («Jarvis venter
    # på din godkendelse» gentaget) og 3.778 kald til /chat/approvals/pending
    # på fire minutter. Et kort der ikke kan besvares, må ikke meldes som
    # ventende.
    try:
        from core.services.visible_runs_approvals import _er_udloebet
    except Exception:
        _er_udloebet = None  # kan udløbet ikke afgøres, ændres intet her

    kandidater = [
        {**kort, "approval_id": aid}
        for aid, kort in _vr.godkendelser_nu().items()
        if str((kort or {}).get("owner_user_id") or "") == uid
        and not (_er_udloebet and _er_udloebet(kort))
    ]
    if not kandidater:
        return None
    kandidater.sort(key=lambda k: str(k.get("created_at") or ""), reverse=True)
    return kandidater[0]


def udloeb_tid(kort: dict[str, Any]) -> str:
    """Hvornår kortet ikke længere må bruges — ISO-tid, eller ``""`` hvis ukendt.

    ## Hvorfor den findes (25/10-2026)

    Et kort kunne hænge i Desk **for evigt**. Klienten holder nemlig op med at
    spørge når den først HAR et kort (``StreamContext``: ``if (pendingApproval)
    return``), så et udløb der skete på serveren blev aldrig opdaget i UI'et.
    Bjørn sad med et kort han ikke kunne gøre noget ved: både «Godkend» og
    «Afvis» ville fejle, fordi posten for længst var for gammel. Opgaven siger
    det direkte: et kort skal blive **afvist eller godkendt** — ikke hænge.

    Fristen er ``created_at + DEFAULT_TTL_S``: præcis den samme grænse som
    ``_er_udloebet`` håndhæver. Klienten regner ikke sin egen frist — den får
    serverens, så de to ikke kan blive uenige om hvornår kortet døde.

    Kan alderen ikke afgøres (manglende eller urykkelig ``created_at``), siges
    det med en tom streng frem for en gættet tid: et kort uden frist skal
    stadig kunne vises, og en opdigtet nedtælling ville være værre end ingen.
    """
    from datetime import UTC, datetime, timedelta

    from core.runtime.db_approval_bridge import DEFAULT_TTL_S

    raa = str(kort.get("created_at") or "").strip()
    if not raa:
        return ""
    try:
        t = datetime.fromisoformat(raa)
    except ValueError:
        # Et urykkeligt tidsstempel er husets egen fejl, ikke brugerens.
        # Kortet skal stadig kunne VISES — men uden nedtælling, for en
        # opdigtet frist ville vaere vaerre end ingen.
        logger.warning("udloeb_tid: urykkelig created_at %r", raa)
        return ""
    if t.tzinfo is None:
        t = t.replace(tzinfo=UTC)
    return (t + timedelta(seconds=DEFAULT_TTL_S)).isoformat()


def alle_pending_for_owner(user_id: str) -> list[dict[str, Any]]:
    """ALLE ventende kort for en EJER — ikke kun det nyeste.

    K2 (2026-09-22): `pending_for_owner` returnerer med vilje kun ét kort, og
    det er rigtigt for kaldere der vil vise ét kort. Men notifikations-feedens
    afstemning (`notifikations_emittere.afstem_godkendelser`) brugte den
    samme funktion til at lægge RÆKKER — og fik derfor kun det NYESTE kort
    nogensinde med. Efterprøvet: fire kort ventede samtidig, kun ét nåede
    feeden, stabilt over gentagne afstemninger.

    Selvsamme scenarie var grunden til at `pending_for_owner` blev bygget i
    sin tid (se dens docstring) — det halve hul lukkede aldrig helt.

    `pending_for_owner` er URØRT: andre kaldere skal fortsat kun se ét kort.
    """
    uid = str(user_id or "").strip()
    if not uid:
        return []
    import core.services.visible_runs as _vr

    kandidater = []
    for aid, kort in _vr.godkendelser_nu().items():
        if str((kort or {}).get("owner_user_id") or "") != uid:
            continue
        # Filen kan kortvarigt indeholde et kort som DB allerede har afgjort.
        # Kun et reelt ventende kort maa faa afstemningen til at genaabne en
        # notifikation. Manglende DB-status er normalt lige efter oprettelse.
        status = str(_vr._get_visible_approval_state(aid).get("status") or "pending")
        if status != "pending" or str(kort.get("status") or "pending") != "pending":
            continue
        kandidater.append({**kort, "approval_id": aid})
    kandidater.sort(key=lambda k: str(k.get("created_at") or ""), reverse=True)
    return kandidater


def decide(approval_id: str, *, approved: bool,
           answered_by: str | None = None) -> dict[str, Any]:
    """Svar paa en godkendelse. Den ENE vej ind for enhver svarer.

    Delegerer med vilje til `resolve_pending_approval`: dér ligger udloebet,
    ejerskabet, digesten og den atomiske overtagelse allerede, og at flytte
    dem ville vaere at bygge den mest konsekvenstunge sti om uden en fejl at
    rette.
    """
    from core.services.visible_runs_approvals import resolve_pending_approval
    return resolve_pending_approval(approval_id, approved=approved,
                                    answered_by=answered_by)


def state(approval_id: str) -> dict[str, Any] | None:
    """Hvad ved vi om dette kort? None hvis det ikke findes.

    Kaster videre hvis DB-opslaget bag `_get_visible_approval_state` fejler —
    fanges IKKE her. Hydreringen skal se fejlen for at kunne skelne
    «kortet findes ikke» fra «ejeren kunne ikke naas». Et internt net
    her ville goere de to umulige at skelne igen (se
    docs/superpowers/specs/2026-09-21-notifikations-feed-design.md).
    """
    import core.services.visible_runs as _vr
    delt = _vr._get_visible_approval_state(approval_id)
    # Terminal DB-state vinder over et kort der endnu ikke er fjernet fra
    # den delte fil. Nye kort i filen har derimod intet statusfelt: tilstede-
    # vaerelsen betyder pending, og skal ikke faa feedet til at lukke dem.
    if str(delt.get("status") or "") not in {"", "pending"}:
        return dict(delt)
    kort = _vr.godkendelser_nu().get(approval_id)
    if kort is not None:
        return {**kort, "status": str(kort.get("status") or "pending")}
    return dict(delt) if delt else None


def sweep_expired() -> dict[str, int]:
    """Fjern udloebne kort. Returnerer hvad der blev fejet.

    Fejningen der manglede: udloeb blev kun tjekket ved svar og ved opstart, saa
    et doedt kort blev liggende og fik tilstanden til at loeve om hvad der var
    i vente. Kaster aldrig.
    """
    ud = {"fejet": 0, "tilbage": 0}
    try:
        import core.services.visible_runs as _vr
        from core.services.visible_runs_approvals import _er_udloebet

        # Fejningen koerer i BEGGE processer. Uden read-modify-write under laas
        # ville den ene kunne gemme sin (aeldre) dict oven paa den andens nye
        # kort — altsaa slette et kort Bjoern venter paa at se.
        aktuelle = _vr.godkendelser_nu()
        doede = [k for k, v in aktuelle.items()
                 if isinstance(v, dict) and _er_udloebet(v)]
        # Periodisk fejning maa ikke roere et kort hvis claim er i gang
        # (approved/dispatching): den afsendelse ejer kortets livscyklus.
        if doede:
            try:
                from core.runtime.db_approval_bridge import APPROVED, DISPATCHING
                from core.runtime.db_approval_bridge import state as _claim_state
                aktive = set()
                for k in doede:
                    c = _claim_state(k)
                    if c and c.get("state") in (APPROVED, DISPATCHING):
                        aktive.add(k)
                doede = [k for k in doede if k not in aktive]
            except Exception:
                logger.debug("claim-tjek foer fejning fejlede", exc_info=True)
        for k in doede:
            _vr.fjern_godkendelse(k)
        if doede:
            logger.info("approval_runtime: fejede %d udloebne kort", len(doede))
        ud["fejet"] = len(doede)
        ud["tilbage"] = len(_vr.godkendelser_nu())
    except Exception:
        logger.warning("approval_runtime: fejningen fejlede", exc_info=True)
    return ud


def build_approval_runtime_surface() -> dict[str, Any]:
    """Mission Control-surface: hvilke godkendelses-kort venter lige nu?

    `godkendelser_nu()` falder stille tilbage på processens egen kopi hvis
    disken ikke kan læses — så en ulæselig kortfil ville se ud som «processen
    ved ingenting». Her læses disken direkte, og en fejl bliver en årsag.
    """
    base = {"mode": "approval-runtime"}
    try:
        import core.services.visible_runs as _vr
        from core.services.visible_runs_approvals import _er_udloebet

        kort = dict(_vr._load_approvals_state(_vr._APPROVALS_STATE_KEY, {}) or {})
    except Exception as exc:  # surface skal melde årsagen, ikke kaste ind i MC
        return {**base, "active": False, "signals": {},
                "reason": f"godkendelses-kortene kunne ikke læses: {type(exc).__name__}: {exc}"[:300],
                "summary": "godkendelses-kort ulæselige"}
    if not kort:
        return {**base, "active": False, "signals": {"pending": 0},
                "reason": "ingen ventende godkendelses-kort på disken",
                "summary": "ingen godkendelser venter"}
    valid = {k: v for k, v in kort.items() if isinstance(v, dict)}
    expired = sorted(k for k, v in valid.items() if _er_udloebet(v))
    tools: dict[str, int] = {}
    for v in valid.values():
        t = str(v.get("tool_name") or "")
        tools[t] = tools.get(t, 0) + 1
    created = sorted(str(v.get("created_at") or "") for v in valid.values() if v.get("created_at"))
    oldest = created[0] if created else None
    return {
        "active": True, **base,
        "signals": {
            "pending": len(valid), "malformed": len(kort) - len(valid),
            "expired_not_swept": len(expired), "expired_ids": expired[:10],
            "by_tool": dict(sorted(tools.items(), key=lambda kv: (-kv[1], kv[0]))),
            "owners": len({str(v.get("owner_user_id") or "") for v in valid.values()}),
            "oldest_created_at": oldest,
        },
        "summary": (f"{len(valid)} kort venter, {len(expired)} udløbet men ikke fejet; "
                    f"ældste {oldest or 'ukendt'}"),
    }
