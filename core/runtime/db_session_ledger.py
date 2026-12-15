"""Append-only session-ledger — Fase 1 af DeepSeek-harness-spec'en.

Domæne: `session_events` (turens kanoniske hændelser) og
`session_write_leases` (hvem der må skrive til én session lige nu).

Spec: `docs/specs/2026-09-08-deepseek-harness-lessons-for-jarvis.md`, Fase 1.
Inventar: `docs/specs/2026-09-08-phase0-source-of-truth-inventory.md`.

## Hvorfor en ledger ved siden af `chat_messages`

`chat_messages` er i dag kanonisk og har PRÆCIS ÉN skrivende fil (målt 8/9-2026).
Det er en god udgangsposition, men rækkerne er en TILSTAND, ikke en historik: de
kan opdateres, og der er ingen rækkefølge man kan afspille. Ledgeren tilføjer det
der mangler — én uforanderlig, nummereret hændelsesrække pr. session.

`events`-tabellen kunne ikke bruges: den er telemetri og beskæres efter 14 dage
(`events_retention.py` kalder den selv «the unbounded events telemetry table»).
En tabel der beskæres kan ikke være kanonisk.

## De tre invarianter

1. **Sekvensen er tæt og pr. session.** `seq` starter på 1 og har ingen huller.
   Uden det kan man ikke afgøre om man har hele historikken.

2. **Append er idempotent på `event_id`.** Samme hændelse leveret to gange —
   ved gentagelse, genstart eller dobbelt-levering — giver ÉN række. Uden det
   ville en genafspilning fordoble turen.

3. **Kun lease-ejeren må skrive, og kun med sin egen mønt.** Et `fencing_token`
   stiger monotont pr. erhvervelse. Mister man leasen og skriver bagefter med
   sin gamle mønt, afvises skrivningen — også selvom man tror man stadig ejer
   sessionen. Det er forskellen på en lås og en lease: en lås kan man tro man
   har; en mønt kan man vise at man har.

Læsning kræver INGEN lease. En læser må aldrig kunne blokere en skriver, og en
skrivebeskyttet inspektion må aldrig efterlade spor.
"""
from __future__ import annotations

import json as _json
import logging
import sqlite3
from core.runtime.session_ledger_crypto import prepare_event_keys, protect_event, reveal_event
from datetime import UTC, datetime, timedelta
from typing import Any

from core.runtime.db_core import (
    _install_ensure_once_cache_for,
    connect,
)

logger = logging.getLogger(__name__)

#: Hvor længe en lease holder uden fornyelse. Kort nok til at en død proces
#: ikke spærrer en session i timevis; langt nok til at et almindeligt langt run
#: ikke taber den under sig.
DEFAULT_LEASE_TTL_S = 300


def _now() -> datetime:
    return datetime.now(UTC)


def _iso(dt: datetime) -> str:
    return dt.isoformat()


def _ensure_session_ledger_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS session_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            seq INTEGER NOT NULL,
            event_id TEXT NOT NULL,
            kind TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            session_generation INTEGER,
            session_owner TEXT,
            session_workspace TEXT,
            UNIQUE(session_id, seq),
            UNIQUE(session_id, event_id)
        )
        """
    )
    if 'session_generation' not in {str(row[1]) for row in conn.execute('PRAGMA table_info(session_events)')}:
        try:
            conn.execute('ALTER TABLE session_events ADD COLUMN session_generation INTEGER')
        except sqlite3.OperationalError as exc:
            if 'duplicate column name' not in str(exc).lower():
                raise
    if 'session_owner' not in {str(row[1]) for row in conn.execute('PRAGMA table_info(session_events)')}:
        try:
            conn.execute('ALTER TABLE session_events ADD COLUMN session_owner TEXT')
        except sqlite3.OperationalError as exc:
            if 'duplicate column name' not in str(exc).lower():
                raise
    if 'session_workspace' not in {str(row[1]) for row in conn.execute('PRAGMA table_info(session_events)')}:
        try:
            conn.execute('ALTER TABLE session_events ADD COLUMN session_workspace TEXT')
        except sqlite3.OperationalError as exc:
            if 'duplicate column name' not in str(exc).lower():
                raise
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_session_events_sid_seq "
        "ON session_events(session_id, seq)"
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS session_write_leases (
            session_id TEXT PRIMARY KEY,
            owner TEXT NOT NULL,
            fencing_token INTEGER NOT NULL,
            acquired_at TEXT NOT NULL,
            expires_at TEXT NOT NULL
        )
        """
    )


# ── lease ────────────────────────────────────────────────────────────────

def acquire_write_lease(
    session_id: str, *, owner: str, ttl_s: int = DEFAULT_LEASE_TTL_S,
    now: datetime | None = None,
) -> int | None:
    """Tag skrive-ejerskabet over én session. Returnér møntet, eller None.

    Møntet stiger MONOTONT for sessionen — også når en udløbet lease overtages.
    Det er dét der gør en gammel ejer harmløs: hans mønt er mindre end den
    nuværende, og hans skrivninger afvises uden at han behøver opdage det selv.
    """
    sid = str(session_id or "").strip()
    ejer = str(owner or "").strip()
    if not sid or not ejer:
        return None
    nu = now or _now()
    with connect() as conn:
        _ensure_session_ledger_table(conn)
        row = conn.execute(
            "SELECT owner, fencing_token, expires_at FROM session_write_leases "
            "WHERE session_id = ?", (sid,),
        ).fetchone()
        if row is not None:
            nuv_ejer, mont, udloeb = str(row[0]), int(row[1]), str(row[2])
            aktiv = _parse(udloeb) > nu
            if aktiv and nuv_ejer != ejer:
                return None                     # en anden ejer den lige nu
            ny_mont = mont if (aktiv and nuv_ejer == ejer) else mont + 1
            conn.execute(
                "UPDATE session_write_leases SET owner = ?, fencing_token = ?, "
                "acquired_at = ?, expires_at = ? WHERE session_id = ?",
                (ejer, ny_mont, _iso(nu), _iso(nu + timedelta(seconds=ttl_s)), sid),
            )
            return ny_mont
        conn.execute(
            "INSERT INTO session_write_leases "
            "(session_id, owner, fencing_token, acquired_at, expires_at) "
            "VALUES (?, ?, 1, ?, ?)",
            (sid, ejer, _iso(nu), _iso(nu + timedelta(seconds=ttl_s))),
        )
        return 1


def release_write_lease(session_id: str, *, owner: str, token: int) -> bool:
    """Giv ejerskabet fra sig. Kun den nuværende ejer med den rigtige mønt kan.

    Idempotent: at slippe noget man ikke ejer er ikke en fejl, det er en no-op.
    """
    sid = str(session_id or "").strip()
    with connect() as conn:
        _ensure_session_ledger_table(conn)
        cur = conn.execute(
            "DELETE FROM session_write_leases WHERE session_id = ? AND owner = ? "
            "AND fencing_token = ?", (sid, str(owner or ""), int(token)),
        )
        return cur.rowcount > 0


def lease_state(session_id: str) -> dict[str, Any] | None:
    """Diagnostik: hvem ejer sessionen, med hvilken mønt, hvor længe."""
    with connect() as conn:
        _ensure_session_ledger_table(conn)
        row = conn.execute(
            "SELECT owner, fencing_token, acquired_at, expires_at "
            "FROM session_write_leases WHERE session_id = ?",
            (str(session_id or ""),),
        ).fetchone()
    if row is None:
        return None
    return {
        "owner": str(row[0]), "fencing_token": int(row[1]),
        "acquired_at": str(row[2]), "expires_at": str(row[3]),
    }


# ── append ───────────────────────────────────────────────────────────────

class LeaseLost(RuntimeError):
    """Skrivningen blev afvist: leasen er væk eller møntet er forældet."""


def append_prepared_events(conn, session_id: str, *, owner: str, token: int,
                           events: list[dict[str, Any]], keys: dict[str, bytes],
                           members: list[str], now: datetime | None = None,
                           expected_session_generation: int | None = None,
                           expected_session_owner: str | None = None,
                           expected_session_workspace: str | None = None) -> dict[str, Any]:
    """Append a fenced batch inside the caller's existing transaction."""
    if not conn.in_transaction:
        raise ValueError("caller transaction required")
    if len(events) != len(members):
        raise ValueError("prepared member count mismatch")
    sid = str(session_id or "").strip()
    if not sid:
        raise ValueError("session_id påkrævet")
    if expected_session_generation is not None:
        generation_row = conn.execute("SELECT id,COALESCE(owner_user_id,'') FROM chat_sessions WHERE session_id=?", (sid,)).fetchone()
        actual_generation = int(generation_row[0]) if generation_row is not None else 0
        if (actual_generation != expected_session_generation or
                (expected_session_owner is not None and (str(generation_row[1]) if generation_row else '') != expected_session_owner)):
            raise LeaseLost('session generation changed')
        if expected_session_workspace is not None:
            account = conn.execute('SELECT workspace,deleted_at,role FROM users WHERE user_id=?', (expected_session_owner,)).fetchone()
            if not account or account[0] != expected_session_workspace or account[1] is not None:
                raise LeaseLost('session authority changed')
    prepared_keys, prepared_members = keys, members
    # A key may have been deleted or rotated after preparation.  Recheck on
    # this same write transaction so no event is committed with a stale DEK.
    if (expected_session_workspace is not None and str(account[2] or '').lower() in {'member', 'partner', 'guest'}
            and any(e.get('kind') == 'message' for e in events)):
        import hmac
        from core.runtime.config import SETTINGS_FILE
        from core.services.keyring_store import read_existing_headless_user_key
        try:
            current_key = read_existing_headless_user_key(expected_session_owner, conn=conn, settings_file=SETTINGS_FILE)
            members_used = {prepared_members[i] for i, event in enumerate(events) if event.get('kind') == 'message'}
            if (current_key is None or any(member not in prepared_keys or
                    not hmac.compare_digest(current_key, prepared_keys[member]) for member in members_used)):
                raise ValueError('key changed')
        except Exception:
            raise RuntimeError('session key unavailable') from None
    nu = now or _now()
    row = conn.execute(
        "SELECT owner, fencing_token, expires_at FROM session_write_leases "
        "WHERE session_id = ?", (sid,),
    ).fetchone()
    if row is None:
        raise LeaseLost(f"ingen lease på {sid}")
    if str(row[0]) != str(owner) or int(row[1]) != int(token):
        raise LeaseLost(
            f"forældet mønt: {token} mod nuværende {row[1]} (ejer {row[0]})"
        )
    if _parse(str(row[2])) <= nu:
        raise LeaseLost(f"leasen på {sid} er udløbet")

    seq = int(conn.execute(
        "SELECT COALESCE(MAX(seq), 0) FROM session_events WHERE session_id = ?",
        (sid,),
    ).fetchone()[0])
    skrevet = dubletter = 0
    for event_index, e in enumerate(events):
        eid = str(e.get("event_id") or "").strip()
        if not eid:
            raise ValueError("hver hændelse skal have et event_id")
        findes = conn.execute(
            "SELECT 1 FROM session_events WHERE session_id = ? AND event_id = ?",
            (sid, eid),
        ).fetchone()
        if findes is not None:
            dubletter += 1
            continue
        if expected_session_workspace is not None and e.get('kind') == 'message':
            identity_payload = e.get('payload') or {}
            if (not isinstance(identity_payload, dict) or
                    identity_payload.get('user_id') not in (None, '', expected_session_owner) or
                    identity_payload.get('workspace_name') not in (None, '', expected_session_workspace)):
                raise LeaseLost('session encryption identity')
            if str(account[2] or '').lower() == 'owner' and prepared_members[event_index]:
                raise LeaseLost('session encryption identity')
        if (expected_session_workspace is not None and str(account[2] or '').lower() in {'member', 'partner', 'guest'}
                and e.get('kind') == 'message'):
            payload = e.get('payload') or {}
            if (not isinstance(payload, dict) or payload.get('user_id') != expected_session_owner
                    or payload.get('workspace_name') != expected_session_workspace
                    or prepared_members[event_index] not in {expected_session_owner, 'canonical:' + expected_session_owner}):
                raise LeaseLost('session encryption identity')
        seq += 1
        protected = protect_event(sid, e, conn=conn, prepared_keys=prepared_keys, expected_member=prepared_members[event_index]).get('payload') or {}
        if (expected_session_workspace is not None and str(account[2] or '').lower() in {'member', 'partner', 'guest'}
                and e.get('kind') == 'message'):
            from core.services.chat_crypto import er_krypteret
            for field in ('content', 'reasoning_content', 'content_json'):
                if payload.get(field) and not er_krypteret(protected.get(field)):
                    raise LeaseLost('session encryption identity')
        conn.execute(
            "INSERT INTO session_events "
            "(session_id, seq, event_id, kind, payload_json, created_at, session_generation, session_owner, session_workspace) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (sid, seq, eid, str(e.get("kind") or "event"),
             _json.dumps(protected, ensure_ascii=False), _iso(nu),
             expected_session_generation or None, expected_session_owner if expected_session_generation else None,
             expected_session_workspace if expected_session_generation else None),
        )
        skrevet += 1
    return {"written": skrevet, "duplicates": dubletter, "seq": seq}


def append_session_events(
    session_id: str, *, owner: str, token: int, events: list[dict[str, Any]],
    now: datetime | None = None, expected_session_generation: int | None = None,
    expected_session_owner: str | None = None,
    expected_session_workspace: str | None = None,
) -> dict[str, Any]:
    """Tilføj hændelser ATOMISK og IDEMPOTENT.

    Enten lander hele batchen, eller også lander intet — en halv tur i ledgeren
    er værre end ingen, fordi den ser komplet ud.

    Allerede kendte `event_id`'er springes over uden at bryde batchen; det er
    dét der gør en genlevering harmløs. Returnerer hvor mange der blev skrevet,
    hvor mange der var kendt i forvejen, og sessionens nye sekvens.

    Rejser `LeaseLost` hvis møntet ikke er det nuværende. Tjekket sker INDE i
    transaktionen, så en lease der skifter ejer midt i en skrivning ikke kan
    smutte forbi.
    """
    sid = str(session_id or "").strip()
    if not sid:
        raise ValueError("session_id påkrævet")
    if not events:
        return {"written": 0, "duplicates": 0, "seq": current_seq(sid)}
    # Reject known-stale writers before key lookup, which may create a DEK.
    # The check under BEGIN IMMEDIATE below remains authoritative.
    with connect() as conn:
        _ensure_session_ledger_table(conn)
        initial = conn.execute(
            "SELECT owner, fencing_token, expires_at FROM session_write_leases WHERE session_id = ?",
            (sid,),
        ).fetchone()
        generation_row = (conn.execute("SELECT id,COALESCE(owner_user_id,'') FROM chat_sessions WHERE session_id=?", (sid,)).fetchone()
                          if expected_session_generation is not None else None)
        account = (conn.execute('SELECT workspace,deleted_at,role FROM users WHERE user_id=?', (expected_session_owner,)).fetchone()
                   if expected_session_workspace is not None else None)
    if expected_session_generation is not None and ((int(generation_row[0]) if generation_row else 0) != expected_session_generation
            or (expected_session_owner is not None and (str(generation_row[1]) if generation_row else '') != expected_session_owner)):
        raise LeaseLost('session generation changed')
    if expected_session_workspace is not None and (not account or account[0] != expected_session_workspace or account[1] is not None):
        raise LeaseLost('session authority changed')
    if (initial is None or str(initial[0]) != str(owner) or int(initial[1]) != int(token)
            or _parse(str(initial[2])) <= (now or _now())):
        raise LeaseLost(f"stale lease on {sid}")
    scoped_member = (expected_session_workspace is not None and str(account[2] or '').lower() in {'member', 'partner', 'guest'})
    if expected_session_workspace is not None:
        for event in events:
            if event.get('kind') == 'message':
                payload = event.get('payload') or {}
                if (not isinstance(payload, dict) or payload.get('user_id') not in (None, '', expected_session_owner)
                        or payload.get('workspace_name') not in (None, '', expected_session_workspace)):
                    raise LeaseLost('session encryption identity')
    if scoped_member:
        for event in events:
            if event.get('kind') == 'message':
                payload = event.get('payload') or {}
                if (not isinstance(payload, dict) or payload.get('user_id') != expected_session_owner
                        or payload.get('workspace_name') != expected_session_workspace):
                    raise LeaseLost('session encryption identity')
        try:
            prepared_keys, prepared_members = prepare_event_keys(sid, events, expected_member_owner=expected_session_owner, existing_headless_only=True)
        except RuntimeError as exc:
            if str(exc) == 'session encryption identity':
                raise LeaseLost('session encryption identity') from None
            raise
    elif expected_session_workspace is not None and str(account[2] or '').lower() == 'owner':
        prepared_keys, prepared_members = {}, [''] * len(events)
    else:
        prepared_keys, prepared_members = prepare_event_keys(sid, events)
    with connect() as conn:
        _ensure_session_ledger_table(conn)
        from core.runtime import session_generation_live_fence as live_fence
        def append_locked():
            return append_prepared_events(
                conn, sid, owner=owner, token=token, events=events,
                keys=prepared_keys, members=prepared_members, now=now,
                expected_session_generation=expected_session_generation,
                expected_session_owner=expected_session_owner,
                expected_session_workspace=expected_session_workspace,
            )
        if live_fence.pilot_enabled():
            with live_fence.event_insert_transaction(
                conn, session_id=sid, generation=expected_session_generation,
                owner=expected_session_owner, workspace=expected_session_workspace,
                lease_owner=owner, lease_token=token,
            ):
                appended = append_locked()
        else:
            conn.execute("BEGIN IMMEDIATE")
            try:
                appended = append_locked()
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
        skrevet, dubletter, seq = appended["written"], appended["duplicates"], appended["seq"]
    _annoncer(sid, skrevet, seq)
    return {"written": skrevet, "duplicates": dubletter, "seq": seq}


def _annoncer(session_id: str, skrevet: int, seq: int) -> None:
    """Fortæl bussen at der er kommet hændelser — EFTER commit, og aldrig fatalt.

    Spec: «eventbus loss does not lose committed ledger events».

    Rækkefølgen er hele garantien. Publicerede vi FØR commit, kunne en lytter
    reagere på noget der aldrig blev skrevet. Lod vi en fejl på bussen boble
    op, ville en committet hændelse se ud som en fejlet skrivning — og kalderen
    ville prøve igen eller give op på noget der faktisk ligger i ledgeren.

    Bussen er en NOTIFIKATION om sandheden, ikke sandheden. Går den tabt, kan
    enhver læser stadig hente hændelserne med `read_session_events`; det eneste
    der går tabt er at nogen fik det at vide med det samme.
    """
    if skrevet <= 0:
        return
    try:
        from core.eventbus.bus import event_bus
        event_bus.publish("session.ledger.appended",
                          {"session_id": session_id, "written": skrevet, "seq": seq})
    except Exception:
        logger.warning("db_session_ledger: kunne ikke annoncere paa bussen", exc_info=True)


def append_unowned(session_id: str, *, events: list[dict[str, Any]],
                   now: datetime | None = None) -> dict[str, Any]:
    """Tilføj hændelser i ÉN transaktion, uden lease. Kun for skygge-sessioner.

    ## Hvorfor den findes

    Den ejede vej koster tre skrive-transaktioner pr. besked: tag lease, skriv,
    giv fri. På en database hvor to processer skriver samtidig er det den
    forkerte pris at betale på hver eneste besked — og skygge-skrivning sker
    på nøjagtig den varmeste sti der findes.

    Denne vej koster én. Rækkefølgen er stadig sikker, fordi sekvensnummeret
    beregnes og skrives inde i SAMME transaktion: to samtidige skrivere kan
    ikke få det samme nummer, og `UNIQUE(session_id, seq)` fanger det hvis de
    kunne.

    ## Hvad den giver afkald på, og hvorfor det er forsvarligt

    Fencing. Uden lease er der ingen mønt der kan blive forældet, og altså
    ingen beskyttelse mod at en gammel skriver vender tilbage. Det er
    acceptabelt PRÆCIS så længe ledgeren ikke er sandheden: i `shadow` er
    `chat_messages` kanonisk, og en forkert ledger-rækkefølge bliver til en
    uenighed som drift-detektionen finder og som holder skiftet lukket.

    Derfor er reglen ikke overladt til disciplin: kaldet AFVISER en session der
    er i `ledger`. Dér skal skrivning gå gennem et `SessionHandle` med lease.
    """
    sid = str(session_id or "").strip()
    if not sid:
        raise ValueError("session_id mangler")
    if not events:
        return {"written": 0, "duplicates": 0, "seq": current_seq(sid)}

    # Do not resolve private keys for a caller already excluded by cutover.
    if storage_mode(sid) == "ledger":
        raise PermissionError(
            f"session {sid!r} er kanonisk i ledgeren: skriv gennem et "
            "SessionHandle med lease, ikke uden ejerskab"
        )
    prepared_keys, prepared_members = prepare_event_keys(sid, events)
    nu = now or datetime.now(UTC)
    with connect() as conn:
        _ensure_session_ledger_table(conn)
        conn.execute("BEGIN IMMEDIATE")
        try:
            if _storage_mode_on(conn, sid) == "ledger":
                raise PermissionError(
                    f"session {sid!r} er kanonisk i ledgeren: skriv gennem et "
                    "SessionHandle med lease, ikke uden ejerskab"
                )
            seq = int(conn.execute(
                "SELECT COALESCE(MAX(seq), 0) FROM session_events WHERE session_id = ?",
                (sid,),
            ).fetchone()[0])
            skrevet = dubletter = 0
            for event_index, e in enumerate(events):
                eid = str(e.get("event_id") or "").strip()
                if not eid:
                    raise ValueError("hver hændelse skal have et event_id")
                findes = conn.execute(
                    "SELECT 1 FROM session_events WHERE session_id = ? AND event_id = ?",
                    (sid, eid),
                ).fetchone()
                if findes is not None:
                    dubletter += 1
                    continue
                seq += 1
                conn.execute(
                    "INSERT INTO session_events "
                    "(session_id, seq, event_id, kind, payload_json, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (sid, seq, eid, str(e.get("kind") or "event"),
                     _json.dumps(protect_event(sid, e, conn=conn, prepared_keys=prepared_keys, expected_member=prepared_members[event_index]).get("payload") or {}, ensure_ascii=False), _iso(nu)),
                )
                skrevet += 1
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    # Her annonceres der IKKE — med vilje.
    #
    # I skygge-tilstand er ledgeren ikke sandheden, og der er derfor ingenting
    # nogen skal reagere på. Annonceringen målte sig selv frem som skadelig:
    # bus-skriveren er en tråd med sin EGEN forbindelse, og en publish pr.
    # besked fik den til at tage en skrive-lås midt mellem to beskeder — hvilket
    # gav `database is locked` på selve `INSERT INTO chat_messages`. Altså på
    # brugerens besked, for at annoncere en hændelse ingen lytter til.
    #
    # Den ejede vej (`append_session_events`) annoncerer stadig: den bruges når
    # ledgeren ER kanonisk, hvor der faktisk er noget at reagere på, og den
    # sker ikke pr. besked på den varme sti.
    return {"written": skrevet, "duplicates": dubletter, "seq": seq}


# ── læsning (ingen lease) ────────────────────────────────────────────────

def read_session_events(
    session_id: str, *, from_seq: int = 0, to_seq: int | None = None, safe_stamped: bool = False,
    require_known_scope: bool = False,
) -> list[dict[str, Any]]:
    """Læs hændelser i rækkefølge. Halvåbent interval: (from_seq, to_seq].

    Kræver INGEN lease og skriver ingenting — en skrivebeskyttet inspektion må
    aldrig efterlade spor, heller ikke en oprettet tabel-række.
    """
    sid = str(session_id or "").strip()
    sql = ("SELECT seq, event_id, kind, payload_json, created_at, session_generation, session_owner, session_workspace FROM session_events "
           "WHERE session_id = ? AND seq > ?")
    args: list[Any] = [sid, int(from_seq)]
    if to_seq is not None:
        sql += " AND seq <= ?"
        args.append(int(to_seq))
    sql += " ORDER BY seq"
    with connect() as conn:
        _ensure_session_ledger_table(conn)
        rows = conn.execute(sql, tuple(args)).fetchall()
    if require_known_scope and any(type(r[5]) is not int or r[5] <= 0 or not r[6] or not r[7] for r in rows):
        raise RuntimeError('session provenance unknown')
    ud: list[dict[str, Any]] = []
    for r in rows:
        try:
            payload = _json.loads(str(r[3]))
        except Exception:
            if require_known_scope or (safe_stamped and r[5] is not None):
                raise RuntimeError('session payload invalid') from None
            payload = {}
        if (require_known_scope or (safe_stamped and r[5] is not None)) and not isinstance(payload, dict):
            raise RuntimeError('session payload invalid')
        # session_id følger med hændelsen fordi den er en del af dens
        # identitet: en fold der skal udlede et stabilt id, kan ikke gætte
        # hvilken session hændelsen kom fra, og en ren fold må ikke slå det op.
        event = {"seq": int(r[0]), "session_id": sid, "event_id": str(r[1]),
                 "kind": str(r[2]), "payload": payload, "created_at": str(r[4]),
                 "session_generation": int(r[5]) if r[5] is not None else None,
                 "session_owner": str(r[6]) if r[6] is not None else None,
                 "session_workspace": str(r[7]) if r[7] is not None else None}
        if safe_stamped and event['session_generation'] is not None:
            from core.runtime.session_ledger_safe_reveal import reveal_stamped_event
            ud.append(reveal_stamped_event(sid, event))
        else:
            ud.append(reveal_event(sid, event))
    return ud


def current_seq(session_id: str) -> int:
    """Sessionens højeste sekvensnummer — 0 hvis ledgeren er tom for den."""
    with connect() as conn:
        _ensure_session_ledger_table(conn)
        row = conn.execute(
            "SELECT COALESCE(MAX(seq), 0) FROM session_events WHERE session_id = ?",
            (str(session_id or ""),),
        ).fetchone()
    return int(row[0]) if row else 0


def _parse(value: str) -> datetime:
    try:
        return datetime.fromisoformat(str(value))
    except Exception:
        return datetime.min.replace(tzinfo=UTC)


_install_ensure_once_cache_for(__name__)


# ── storage_mode: hvilken kilde er kanonisk for denne session ────────────
#
# KOLONNE-EJERSKAB. `chat_sessions` skrives af `core/services/chat_sessions.py`
# (og af `security_guard.py`, der ejer `locked*`-kolonnerne). Dette modul ejer
# ÉN kolonne — `storage_mode` — og rører ingen andre. Det er samme mønster som
# inventaret allerede registrerede for security_guard: delt tabel, disjunkte
# kolonner, erklæret.
#
# Kolonnen bor på sessions-rækken frem for i en sidetabel, fordi en session så
# ikke KAN findes uden en tilstand. En sidetabel kunne drive fra rækken, og et
# spørgsmål om «hvad er sandheden for denne session» må ikke kunne have to svar.

#: Rækkefølgen ER kontrakten: man kan kun rykke fremad.
STORAGE_MODES = ("legacy", "shadow", "ledger")


def _ensure_storage_mode_column(conn: sqlite3.Connection) -> None:
    kolonner = {str(r[1]) for r in conn.execute("PRAGMA table_info(chat_sessions)")}
    if "storage_mode" not in kolonner:
        conn.execute(
            "ALTER TABLE chat_sessions ADD COLUMN storage_mode TEXT NOT NULL "
            "DEFAULT 'legacy'"
        )


def storage_mode(session_id: str, *, conn=None) -> str:
    """Hvilken kilde er kanonisk for denne session?

    `legacy` — `chat_messages` er sandheden (alle sessioner i dag).
    `shadow` — der skrives BEGGE steder; ledgeren sammenlignes, men afgør intet.
    `ledger` — `session_events` er sandheden; `chat_messages` er en projektion.

    En ukendt session er `legacy`. Det er det sikre svar: en tom ledger må
    aldrig kunne læses som «der er ingen historik».

    `conn` findes fordi forbindelserne er POOLEDE: `with connect()` inde i et
    andet `with connect()` får den SAMME forbindelse — og committer den ydre
    transaktion når det indre blok slutter. En vagt der skal kaldes midt i en
    skrivning må derfor kunne slå op på den forbindelse der allerede er åben.
    """
    if conn is not None:
        return _storage_mode_on(conn, session_id)
    with connect() as c:
        return _storage_mode_on(c, session_id)


def _storage_mode_on(conn, session_id: str) -> str:
    _ensure_storage_mode_column(conn)
    row = conn.execute(
        "SELECT storage_mode FROM chat_sessions WHERE session_id = ?",
        (str(session_id or ""),),
    ).fetchone()
    if row is None or not str(row[0] or "").strip():
        return "legacy"
    mode = str(row[0]).strip()
    return mode if mode in STORAGE_MODES else "legacy"


def advance_storage_mode(session_id: str, *, to: str) -> bool:
    """Ryk EN session fremad. Envejs — der er ingen vej tilbage.

    Skiftet er envejs fordi et tilbageskift ville gøre allerede committede
    ledger-hændelser til noget der skal genfortolkes. Spec'ens Fase 1-kriterium
    siger det direkte: «rollback does not reinterpret or delete committed ledger
    events». At forbyde vejen tilbage er billigere end at kunne gå den sikkert.

    Returnerer False hvis skiftet ville gå baglæns, sidelæns eller til en ukendt
    tilstand — uden at ændre noget.
    """
    sid = str(session_id or "").strip()
    maal = str(to or "").strip()
    if not sid or maal not in STORAGE_MODES:
        return False
    nu = storage_mode(sid)
    if STORAGE_MODES.index(maal) <= STORAGE_MODES.index(nu):
        return False
    with connect() as conn:
        _ensure_storage_mode_column(conn)
        cur = conn.execute(
            "UPDATE chat_sessions SET storage_mode = ? WHERE session_id = ?",
            (maal, sid),
        )
        return cur.rowcount > 0


def abandon_shadow(session_id: str) -> bool:
    """Sluk skyggen igen: `shadow` → `legacy`. Aldrig fra `ledger`.

    Envejs-reglen ovenfor findes fordi et tilbageskift fra `ledger` ville gøre
    committede, KANONISKE hændelser til noget der skal genfortolkes. I `shadow`
    er ingen hændelse kanonisk — `chat_messages` er stadig sandheden, og
    ledgeren er en måling ved siden af.

    Derfor er dette ikke et hul i reglen, men dens anden halvdel: et eksperiment
    man ikke kan slukke, bliver stående tændt. Hændelserne slettes ikke; de
    holder bare op med at blive skrevet, og de er der stadig hvis nogen vil
    kigge på hvorfor det gik galt.
    """
    sid = str(session_id or "").strip()
    if not sid or storage_mode(sid) != "shadow":
        return False
    with connect() as conn:
        _ensure_storage_mode_column(conn)
        cur = conn.execute(
            "UPDATE chat_sessions SET storage_mode = 'legacy' WHERE session_id = ?",
            (sid,),
        )
        return cur.rowcount > 0
