"""Projektions-runtime — rene, versionerede folder over session-ledgeren.

Spec: `docs/specs/2026-09-08-deepseek-harness-lessons-for-jarvis.md`, Fase 1.

## Hvad en projektion er, og hvad den ikke er

En projektion er en REN funktion af ledger-hændelser: `(tilstand, hændelse) →
tilstand`. Den må ikke læse andet, og den må ikke skrive andet end sit eget
resultat. Dét er hele grunden til at den kan genskabes fra ingenting — og
grunden til at et cache-tab aldrig kan ændre sandheden.

Gap G i spec'en beskriver hvad vi havde i stedet: projektions-TABELLER og en
TTL-cache, men ingen registrering, ingen version-invalidering, intet fælles
`as_of_seq` og ingen deterministisk genafspilning. En cache reducerer
poll-omkostning; den etablerer ikke projektions-semantik.

## Checkpointet og genafspilningen

Hver (session, projektion) har ét checkpoint: hvor langt er den foldet, og med
hvilken version af folden. To ting følger af det:

* **Version-skifte kasserer resultatet.** Ændrer folden sig, er den gamle
  udregning ikke længere den samme funktion af de samme hændelser. Så foldes
  der forfra fra sekvens 0 frem for at bygge videre på noget der blev til efter
  andre regler.

* **Et nedbrud mellem arbejdet og markøren må ikke fordoble noget.** Derfor er
  kontrakten at folden er IDEMPOTENT pr. hændelse: at køre den igen på en
  hændelse den allerede har set, må ikke ændre resultatet. Så er en gentagelse
  harmløs, og markøren behøver ikke være atomisk med arbejdet.

## Cache-fejl må ikke ændre sandhed

Kan checkpointet ikke læses, foldes der fra 0. Det er langsommere og altid
rigtigt. Det modsatte — at antage at man er længere fremme end man er — ville
tabe hændelser i stilhed.
"""
from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Callable

logger = logging.getLogger(__name__)

#: (tilstand, hændelse) → tilstand. Skal være ren og idempotent pr. hændelse.
Fold = Callable[[Any, dict[str, Any]], Any]


@dataclass(frozen=True)
class Projection:
    navn: str
    version: str
    fold: Fold
    #: Starttilstanden. Kaldes ved hver genfoldning, så to kørsler ikke deler
    #: et muterbart objekt — dét ville gøre folden urent uden at det kunne ses.
    start: Callable[[], Any]


_REGISTER: dict[str, Projection] = {}
_NO_CAS = object()


def register(navn: str, *, version: str, fold: Fold,
             start: Callable[[], Any] = dict) -> None:
    """Registrér en projektion. Samme navn to gange er en fejl, ikke en erstatning.

    En stille erstatning ville betyde at hvilken fold der gælder afhænger af
    import-rækkefølgen — og dét er nøjagtig den slags dobbelt-sandhed
    registret findes for at forhindre.
    """
    n = str(navn or "").strip()
    if not n:
        raise ValueError("projektionen skal have et navn")
    if n in _REGISTER and _REGISTER[n].version != str(version):
        raise ValueError(f"projektionen {n!r} er allerede registreret med en anden version")
    _REGISTER[n] = Projection(navn=n, version=str(version), fold=fold, start=start)


def registered() -> list[str]:
    return sorted(_REGISTER)


def _unregister_all_for_tests() -> None:
    _REGISTER.clear()


# ── checkpoint ───────────────────────────────────────────────────────────

def _ensure_checkpoint_table(conn) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS projection_checkpoints (
            session_id TEXT NOT NULL,
            projection TEXT NOT NULL,
            version TEXT NOT NULL,
            as_of_seq INTEGER NOT NULL,
            updated_at TEXT NOT NULL,
            session_generation INTEGER,
            session_owner TEXT,
            session_workspace TEXT,
            PRIMARY KEY (session_id, projection)
        )
        """
    )
    columns = {str(row[1]) for row in conn.execute('PRAGMA table_info(projection_checkpoints)')}
    for column, kind in (('session_generation', 'INTEGER'), ('session_owner', 'TEXT'), ('session_workspace', 'TEXT')):
        if column not in columns:
            try:
                conn.execute(f'ALTER TABLE projection_checkpoints ADD COLUMN {column} {kind}')
            except sqlite3.OperationalError as exc:
                if 'duplicate column name' not in str(exc).lower():
                    raise


def checkpoint(session_id: str, navn: str) -> dict[str, Any] | None:
    """Hvor langt er denne projektion foldet for denne session?"""
    from core.runtime.db import connect
    try:
        with connect() as conn:
            _ensure_checkpoint_table(conn)
            row = conn.execute(
                "SELECT version, as_of_seq, updated_at, session_generation, session_owner, session_workspace FROM projection_checkpoints "
                "WHERE session_id = ? AND projection = ?",
                (str(session_id or ""), str(navn or "")),
            ).fetchone()
    except Exception:
        # Kan checkpointet ikke læses, foldes der fra 0. Langsommere og altid
        # rigtigt; det modsatte ville tabe hændelser i stilhed.
        logger.warning("projection_runtime: checkpoint utilgaengeligt", exc_info=True)
        return None
    if row is None:
        return None
    return {"version": str(row[0]), "as_of_seq": int(row[1]), "updated_at": str(row[2]),
            "session_generation": int(row[3]) if row[3] is not None else None,
            "session_owner": str(row[4]) if row[4] is not None else None,
            "session_workspace": str(row[5]) if row[5] is not None else None}


def _gem_checkpoint(session_id: str, navn: str, version: str, as_of_seq: int, *, expected_event=None, expected_scope=None,
                    expected_checkpoint=_NO_CAS) -> None:
    from core.runtime.db import connect
    try:
        proof = None
        if expected_event is not None:
            from core.services.session_projection_scope import prepare_current_event
            proof, _ = prepare_current_event(expected_event)
        with connect() as conn:
            if expected_scope is not None or expected_checkpoint is not _NO_CAS:
                conn.execute('BEGIN IMMEDIATE')
            _ensure_checkpoint_table(conn)
            if expected_checkpoint is not _NO_CAS:
                current = conn.execute('SELECT version,as_of_seq,updated_at,session_generation,session_owner,session_workspace FROM projection_checkpoints WHERE session_id=? AND projection=?',
                                       (str(session_id), str(navn))).fetchone()
                expected = (None if expected_checkpoint is None else
                            tuple(expected_checkpoint[k] for k in ('version', 'as_of_seq', 'updated_at', 'session_generation', 'session_owner', 'session_workspace')))
                if (tuple(current) if current else None) != expected:
                    raise RuntimeError('checkpoint changed')
            if expected_scope is not None:
                row = conn.execute("SELECT id,COALESCE(owner_user_id,'') FROM chat_sessions WHERE session_id=?", (str(session_id),)).fetchone()
                if not row or (int(row[0]), str(row[1])) != expected_scope[:2]:
                    raise RuntimeError('session generation changed')
                if expected_scope[2] is not None:
                    account = conn.execute('SELECT workspace,deleted_at FROM users WHERE user_id=?', (expected_scope[1],)).fetchone()
                    if not account or account[0] != expected_scope[2] or account[1] is not None:
                        raise RuntimeError('session authority changed')
            if expected_event is not None:
                from core.services.session_projection_scope import require_current_event
                require_current_event(conn, expected_event, proof)
            conn.execute(
                "INSERT INTO projection_checkpoints "
                "(session_id, projection, version, as_of_seq, updated_at, session_generation, session_owner, session_workspace) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(session_id, projection) DO UPDATE SET "
                "version = excluded.version, as_of_seq = excluded.as_of_seq, "
                "updated_at = excluded.updated_at, session_generation = excluded.session_generation, "
                "session_owner = excluded.session_owner, session_workspace = excluded.session_workspace",
                (str(session_id), str(navn), str(version), int(as_of_seq),
                 datetime.now(UTC).isoformat(), *(expected_scope if expected_scope is not None else (None, None, None))),
            )
    except Exception:
        if expected_scope is not None or expected_event is not None or expected_checkpoint is not _NO_CAS:
            raise
        # En tabt markør koster en genfoldning, ikke en forkert tilstand.
        logger.warning("projection_runtime: kunne ikke gemme checkpoint", exc_info=True)


# ── foldning ─────────────────────────────────────────────────────────────

def project(session_id: str, navn: str, *, force_refold: bool = False,
            require_known_scope: bool = False) -> dict[str, Any]:
    """Fold sessionens hændelser gennem projektionen og ryk markøren frem.

    Returnerer `{state, as_of_seq, refolded, events}` — `refolded` siger om der
    blev foldet fra 0 (ny projektion, version-skifte eller tabt markør).
    """
    from core.runtime.db_session_ledger import read_session_events

    p = _REGISTER.get(str(navn or ""))
    if p is None:
        raise KeyError(f"ukendt projektion: {navn!r}")

    original_cp = checkpoint(session_id, p.navn)
    cp = None if force_refold else original_cp
    if require_known_scope and cp is not None and (cp.get('session_generation') is None or
            not cp.get('session_owner') or not cp.get('session_workspace')):
        raise RuntimeError('session provenance unknown')
    genfoldet = cp is None or cp["version"] != p.version
    fra = 0 if genfoldet else int(cp["as_of_seq"])

    tilstand = p.start()
    haendelser = read_session_events(session_id, from_seq=fra, safe_stamped=True,
                                    require_known_scope=require_known_scope)
    scopes = [(e.get('session_generation'), e.get('session_owner'), e.get('session_workspace')) for e in haendelser]
    checkpoint_scope = ((cp['session_generation'], cp['session_owner'], cp['session_workspace'])
                        if cp is not None and cp.get('session_generation') is not None else None)
    scope = checkpoint_scope
    if scope is not None:
        if any(item != scope for item in scopes):
            raise RuntimeError('session generation changed')
    elif cp is None and scopes and scopes[0][0] is not None and isinstance(scopes[0][1], str):
        if all(item == scopes[0] for item in scopes):
            scope = scopes[0]
    if require_known_scope and (scope is None or type(scope[0]) is not int or scope[0] <= 0
                                or not isinstance(scope[1], str) or not scope[1]
                                or not isinstance(scope[2], str) or not scope[2]):
        raise RuntimeError('session provenance unknown')
    seq = fra
    for e in haendelser:
        tilstand = p.fold(tilstand, e)
        seq = int(e["seq"])

    last_stamped = haendelser[-1] if haendelser and scope is not None else None
    _gem_checkpoint(session_id, p.navn, p.version, seq, expected_event=last_stamped, expected_scope=scope,
                    expected_checkpoint=original_cp)
    return {"state": tilstand, "as_of_seq": seq,
            "refolded": genfoldet, "events": len(haendelser)}


def snapshot(session_id: str, navne: list[str] | None = None) -> dict[str, Any]:
    """Fold FLERE projektioner og giv dem ÉT fælles `as_of_seq`.

    Spec'ens krav: «every multi-key snapshot has one `as_of_seq`». Uden det
    kunne to celler i samme øjebliksbillede beskrive to forskellige tidspunkter
    — og en læser ville ikke kunne se det.

    Skæringen er den LAVESTE af de foldede sekvenser. At vælge den højeste ville
    love mere end den mindst opdaterede celle kan holde.
    """
    valgte = [n for n in (navne or registered()) if n in _REGISTER]
    celler: dict[str, Any] = {}
    seqs: list[int] = []
    for n in valgte:
        r = project(session_id, n)
        celler[n] = r["state"]
        seqs.append(int(r["as_of_seq"]))
    return {"cells": celler, "as_of_seq": min(seqs) if seqs else 0}


def run_for_session(session_id: str, navne: list[str] | None = None) -> dict[str, Any]:
    """Kør alle registrerede projektioner for én session.

    Dette er det kald der gør en `ledger`-session brugbar. Uden det er
    `chat_messages` en projektion ingen genopbygger — og så ville de 61 læsere
    stille vise gammelt indhold efter et skifte. Ingen fejl, ingen tom skærm:
    bare en samtale der holdt op med at ændre sig.

    Kaldes fra `SessionHandle.flush()`, fordi handlet er den eneste sanktionerede
    vej til at skrive i en kanonisk ledger-session. Så gælder «hver append
    følges af en projektion» for enhver skriver der bruger den rigtige vej —
    frem for at være noget hvert kaldested skulle huske.
    """
    ud: dict[str, Any] = {}
    for n in (navne or registered()):
        try:
            r = project(session_id, n)
            ud[n] = {"as_of_seq": r["as_of_seq"], "events": r["events"]}
        except Exception as e:
            # Én projektion der fejler, må ikke stoppe de andre. Fejlen står i
            # svaret OG i loggen — en projektion der tier, er værre end en der
            # er bagud, fordi ingen kan se forskel på den og en der er ajour.
            logger.warning("projection_runtime: %r fejlede for %s", n, session_id,
                           exc_info=True)
            ud[n] = {"fejl": f"{type(e).__name__}: {e}"}
    return ud
