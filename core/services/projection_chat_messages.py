"""Kompatibilitets-projektoren — ledger-hændelser → `chat_messages`-rækker.

Spec: Fase 1, udgangskriterium «projector can rebuild selected `chat_messages`
rows from an empty projection».

## Hvorfor den findes

`chat_messages` er hele husets læse-flade. Fase 0 talte 61 læsere fordelt på
API, tjenester og UI. Hvis ledgeren skulle blive sandheden, kan de 61 ikke
skrives om på én gang — og skal de ikke. Så bliver `chat_messages` en
PROJEKTION: stadig den flade alle læser, men ikke længere noget nogen skriver
direkte for en ledger-session.

Det er hele forskellen på en migration og et skifte man kan fortryde.

## Hvorfor en genafspilning ikke fordobler

Det oprindelige skrive-kald finder sit `message_id` med `uuid4()`. Kørte
projektoren to gange over samme hændelse med den regel, ville den lave to
rækker med samme indhold og forskelligt id — og ingen ville kunne se hvilken
der var den ægte.

Derfor UDLEDES id'et af hændelsen: samme hændelse giver altid samme
`message_id`. Så er den anden kørsel en `ON CONFLICT` frem for en dublet.
Dét er grunden til at markøren ikke behøver være atomisk med rækkearbejdet:
et nedbrud imellem dem koster en gentagelse, ikke en fordobling.

`DO UPDATE` frem for `DO NOTHING`, fordi en projektion skal KONVERGERE: retter
en senere version af folden en fejl, skal genfoldningen rette rækkerne — ikke
bevare den gamle udregning fordi rækken tilfældigvis fandtes.

## Én ugyldig hændelse må ikke gøre samtalen ulæselig

Validering der KASTER ville betyde at én misformet hændelse spærrede resten af
sessionen for altid. Validering der TIER ville være værre. Så: ugyldige
hændelser springes over, og de står med grund i projektionens tilstand og i
loggen. Man kan tælle dem.
"""
from __future__ import annotations

import hashlib
import json
import logging
from typing import Any

logger = logging.getLogger(__name__)

PROJEKTION = "chat_messages"
VERSION = "1"

#: Beskrivelsen af projektionen som DATA. Drift-sammenligneren slog
#: tidligere disse op ved at importere netop dette modul og hardkode
#: tabelnavn, hændelsestype og kolonner — hvilket gjorde den til en
#: `chat_messages`-sammenligner der hed noget generelt.
KIND = "message"
TABEL = "chat_messages"
NOEGLE = "session_id"
SAMMENLIGN = ("role", "content", "reasoning_content", "content_json", "created_at")

#: Hændelsen skal have en rolle og et indhold. Alt andet har et forsvarligt
#: standardsvar; disse to har ikke — en række uden dem ville være støj.
PAAKRAEVET = ("role", "content")

_KOLONNER = ("role", "content", "user_id", "workspace_name",
             "reasoning_content", "git_sha", "content_json", "created_at",
             "encrypted", "run_id")


def message_id_for(session_id: str, event_id: str) -> str:
    """Udled et stabilt `message_id`. Samme hændelse → altid samme id.

    Hashet er over BEGGE dele fordi `event_id` kun er unik pr. session, mens
    `chat_messages.message_id` er unik i hele tabellen.

    Bruges kun når hændelsen ikke ALLEREDE bærer et id — se `_message_id`.
    """
    h = hashlib.sha1(f"{session_id}\x00{event_id}".encode()).hexdigest()
    return f"message-{h}"


def _message_id(session_id: str, e: dict[str, Any], payload: dict[str, Any]) -> str:
    """Et id sessionen allerede har, VINDER over et udledt.

    Skygge-tilstanden skriver begge steder: rækken får sit `message_id` af
    `uuid4()`, og hændelsen bærer det med. Udledte projektoren sit eget ved
    skiftet, ville den lægge et NYT sæt rækker ved siden af de gamle — samme
    samtale, to gange, uden at nogen kunne se hvilken var den ægte.

    Hændelser født i ledgeren har intet id at bevare, og dér udledes det.
    """
    givet = str(payload.get("message_id") or "").strip()
    return givet or message_id_for(session_id, str(e["event_id"]))


def valider(payload: dict[str, Any]) -> str | None:
    """Returnér en grund hvis hændelsen ikke kan blive en række, ellers None."""
    if not isinstance(payload, dict):
        return "payload er ikke et objekt"
    for n in PAAKRAEVET:
        if not str(payload.get(n) or "").strip():
            return f"mangler {n}"
    cj = payload.get("content_json")
    if cj is not None and not isinstance(cj, (str, list, dict)):
        return "content_json er hverken tekst, liste eller objekt"
    return None


def _raekke(session_id: str, e: dict[str, Any]) -> dict[str, Any]:
    p = dict(e.get("payload") or {})
    cj = p.get("content_json")
    if isinstance(cj, (list, dict)):
        cj = json.dumps(cj, ensure_ascii=False)
    return {
        "message_id": _message_id(session_id, e, p),
        "session_id": str(session_id),
        "role": str(p["role"]).strip(),
        "content": str(p["content"]),
        "user_id": str(p.get("user_id") or ""),
        "workspace_name": str(p.get("workspace_name") or ""),
        "reasoning_content": str(p.get("reasoning_content") or ""),
        "git_sha": str(p.get("git_sha") or ""),
        "run_id": str(p.get("run_id") or ""),
        # Tiden kommer fra HÆNDELSEN, aldrig fra now(): ellers ville en
        # genfoldning flytte hele samtalen frem i tid.
        "created_at": str(p.get("created_at") or e.get("created_at") or ""),
        "content_json": cj,
    }


def _skriv(raekke: dict[str, Any], *, event: dict[str, Any] | None = None) -> None:
    proof = None
    member_role = None
    if event is not None and event.get('session_generation') is not None:
        from core.services.session_projection_scope import prepare_current_event
        proof, verified_event = prepare_current_event(event)
        if raekke != _raekke(str(verified_event['session_id']), verified_event):
            raise RuntimeError('session event changed')
    # §16.2 / task 3.3: en medlems-række fødes KRYPTERET. Det sker her og ikke
    # hos kalderen, fordi projektoren er det eneste sted en kanonisk session
    # bliver til en `chat_messages`-række — og en grænse der håndhæves ét sted
    # er en grænse. `krypter_raekke` er en no-op for owner-rækker, og den
    # returnerer en NY dict, så kalderens egen klartekst er urørt.
    from core.services.chat_crypto import krypter_raekke, er_krypteret
    if proof is not None and event.get('session_workspace') is not None:
        from core.runtime.db import connect as _connect
        with _connect() as check:
            account = check.execute('SELECT role FROM users WHERE user_id=?', (event['session_owner'],)).fetchone()
        if not account:
            raise RuntimeError('session authority changed')
        member_role = str(account[0] or '').lower()
    if member_role in {'member', 'partner', 'guest'}:
        if (raekke['user_id'] != event['session_owner'] or
                raekke['workspace_name'] != event['session_workspace']):
            raise RuntimeError('session encryption identity')
        raw = json.loads(proof[1])
        protected = dict(raekke)
        for field in ('content', 'reasoning_content', 'content_json'):
            value = raekke.get(field)
            if value:
                original = raw.get(field)
                if not er_krypteret(original):
                    raise RuntimeError('session encryption identity')
                protected[field] = original
        protected['encrypted'] = 1
        raekke = protected
    elif proof is not None and member_role == 'owner':
        if (raekke['user_id'] not in ('', event['session_owner']) or
                raekke['workspace_name'] not in ('', event['session_workspace']) or
                any(er_krypteret(json.loads(proof[1]).get(field))
                    for field in ('content', 'reasoning_content', 'content_json'))):
            raise RuntimeError('session encryption identity')
        raekke = {**raekke, 'encrypted': 0}
    elif proof is not None and member_role is not None:
        raise RuntimeError('session authority changed')
    else:
        raekke = krypter_raekke(raekke)

    from core.runtime.db import connect
    # `git_sha` er en DOVEN kolonne: den står ikke i CREATE TABLE, kun i en
    # migration der køres af den der skriver kompakt-markører. En frisk database
    # har den derfor ikke, og projektoren ville falde over sit første INSERT.
    sat = ", ".join(f"{k} = excluded.{k}" for k in _KOLONNER)
    with connect() as conn:
        if event is not None and event.get('session_generation') is not None:
            conn.execute('BEGIN IMMEDIATE')
            from core.services.session_projection_scope import require_current_event
            require_current_event(conn, event, proof)
            if member_role is not None:
                account = conn.execute('SELECT role FROM users WHERE user_id=?', (event['session_owner'],)).fetchone()
                if not account or str(account[0] or '').lower() != member_role:
                    raise RuntimeError('session authority changed')
        try:
            conn.execute("ALTER TABLE chat_messages ADD COLUMN git_sha TEXT NOT NULL DEFAULT ''")
        except Exception:
            pass  # kolonnen findes allerede
        # `encrypted` er lige så doven som `git_sha` og af samme grund: en frisk
        # database har den ikke før schema-migrationen har kørt, og projektoren
        # må ikke falde over sit første INSERT.
        try:
            conn.execute(
                "ALTER TABLE chat_messages ADD COLUMN encrypted INTEGER NOT NULL DEFAULT 0")
        except Exception:
            pass  # kolonnen findes allerede
        try:
            conn.execute(
                "ALTER TABLE chat_messages ADD COLUMN run_id TEXT NOT NULL DEFAULT ''")
        except Exception:
            pass  # kolonnen findes allerede
        try:
            conn.execute('ALTER TABLE chat_messages ADD COLUMN session_generation INTEGER')
        except Exception:
            pass  # kolonnen findes allerede
        try:
            conn.execute('ALTER TABLE chat_messages ADD COLUMN session_owner TEXT')
        except Exception:
            pass  # kolonnen findes allerede
        generation = event.get('session_generation') if event is not None else None
        owner = event.get('session_owner') if generation is not None else None
        existing = conn.execute('SELECT session_id,session_generation,session_owner FROM chat_messages WHERE message_id=?', (raekke['message_id'],)).fetchone()
        if existing and (str(existing[0]) != raekke['session_id'] or
                         (generation is not None and (existing[1] != generation or existing[2] != owner))):
            raise RuntimeError('projection identity collision')
        conn.execute(
            "INSERT INTO chat_messages "
            "(message_id, session_id, role, content, user_id, workspace_name, "
            " reasoning_content, git_sha, created_at, content_json, encrypted, run_id, session_generation, session_owner) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
            f"ON CONFLICT(message_id) DO UPDATE SET {sat} "
            "WHERE chat_messages.session_id=excluded.session_id AND "
            "chat_messages.session_generation IS excluded.session_generation AND "
            "chat_messages.session_owner IS excluded.session_owner",
            (raekke["message_id"], raekke["session_id"], raekke["role"],
             raekke["content"], raekke["user_id"], raekke["workspace_name"],
             raekke["reasoning_content"], raekke["git_sha"],
             raekke["created_at"], raekke["content_json"],
             int(raekke.get("encrypted") or 0), str(raekke.get("run_id") or ""), generation, owner),
        )


def start() -> dict[str, Any]:
    """Formen ligger i STARTEN, ikke i den første fold.

    Ellers ville en tom session svare `{}` og en tom session med hændelser
    svare med tællere — to former for det samme, og en læser der skulle gætte.
    """
    return {"skrevet": 0, "sprunget_over": 0, "afviste": []}


def fold(state: dict[str, Any], e: dict[str, Any]) -> dict[str, Any]:
    """Ren pr. hændelse og idempotent: samme hændelse igen ændrer ingenting."""
    if str(e.get("kind") or "") != "message":
        state["sprunget_over"] += 1
        return state

    # Late render followups require a generation-bound, atomic projection.
    # Never advance the checkpoint past an unverified event: it must remain
    # available for recovery when that contract is installed.
    payload = e.get("payload")
    if (str(e.get("event_id") or "").startswith("message-render-")
            or isinstance(payload, dict) and str(payload.get("message_id") or "").startswith("message-render-")):
        raise RuntimeError("late render projection unavailable")

    grund = valider(e.get("payload") or {})
    if grund is not None:
        # Ikke tavst, og ikke fatalt: én misformet hændelse må hverken spærre
        # resten af samtalen eller forsvinde.
        state["afviste"].append({"event_id": e.get("event_id"), "grund": grund})
        logger.warning("projection_chat_messages: afviste %s: %s", e.get("event_id"), grund)
        return state

    _skriv(_raekke(str(e["session_id"]), e), event=e)
    state["skrevet"] += 1
    return state


def register() -> None:
    from core.services.projection_runtime import register as _r
    _r(PROJEKTION, version=VERSION, fold=fold, start=start)


def rebuild(session_id: str) -> dict[str, Any]:
    """Genskab sessionens `chat_messages`-rækker fra ledgeren.

    Kaldes både ved indhentning og som prøve: kan rækkerne IKKE genskabes fra
    en tom projektion, er ledgeren ikke sandheden — og så skal man ikke skifte.
    """
    from core.services import projection_runtime as pr
    if PROJEKTION not in pr.registered():
        register()
    return pr.project(session_id, PROJEKTION, force_refold=True)


# ── kun projektoren må skrive kompatibilitets-rækker ─────────────────────
#
# Selve vagten bor i `projection_guard`, hvor alle projektioner kan naa den.
# Den laa her indtil 12/9-2026, og da drift-sammenligneren blev gjort
# genbrugelig, fulgte vagten ikke med — saa den anden projektion kunne foldes
# men ikke vogtes. Navnene bliver staaende her, saa `chat_sessions` og
# testene importerer som foer, og `isinstance` stadig holder: det er den
# SAMME klasse, ikke en kopi.

from core.services.projection_guard import (  # noqa: E402
    DirekteSkrivningAfvist,
    guard_direct_write as _guard,
)

__all__ = [n for n in dir() if not n.startswith("_")]


def guard_direct_write(session_id: str, *, conn=None) -> None:
    """Afvis direkte `chat_messages`-skrivninger for en ledger-session."""
    _guard(session_id, projektion=PROJEKTION, tabel="chat_messages", conn=conn)
