"""Server-dedup for offline-koeens chat-beskeder (fase 1 resten).

Klienten sender postens stabile id som ``client_message_id``. Foerste gang
reserveres (principal, id) atomisk med kanonisk indholdshash; en retry efter
tabt kvittering faar den oprindelige kvittering igen i stedet for at sende
beskeden to gange. Samme id med andet indhold/session er en konflikt (409).
Efter vinduet (7 dage) er posten i karantaene: den geneksekveres aldrig
tavst, den afvises som konflikt, saa klienten stopper i stedet for at
gentage en gammel handling.

Tilstandsmaskine (Codex-review PR #66): en reservation er IKKE en kvittering.

- ``pending``: reserveret, besked ikke engang appended endnu.
- ``appended``: brugerbeskeden er persisteret, men intet arbejde er endnu
  bevist bestilt. En retry her er et UKENDT udfald — den maa hverken
  geneksekvere eller kvittere som replay.
- ``accepted``: arbejde er holdbart koblet til posten — gyldigt run_id
  (started/attached) eller dokumenteret legacy-accept ved foerste frame
  (``legacy_first_frame`` ved positivt startbevis, run kan mangle).
  Foerst her er replay en aerlig
  kvittering. At OPRETTE en iterator er ikke accept: en async-generator
  har ikke koert foer foerste iteration.
- ``terminal``: proven terminal uden run (override/guard/skip-reply).

Overgangene er sikrede: ``accepter``/``terminal_uden_run`` kraever en
registreret besked (eller besked-id'et atomisk med overgangen) og en
komplet konsistent run/outcome-kombination. En direkte
pending -> accepted uden besked-id giver aldrig replay. Inkonsistente
raekker (gamle eller beskadigede) afstemmes som ``ukendt``, aldrig replay.

Principal udledes altid server-side fra den autentificerede bruger — aldrig
fra klientens payload.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import UTC, datetime, timedelta

from core.runtime.db import connect

VINDUE_DAGE = 7
KONTRAKT_VERSION = 2

# Maskinlaesbare koder, saa klienten kan skelne "proev igen senere" fra
# "permanent afvist" uden at parse prosa.
KODER = {
    "ny": ("dedup_new", False),
    "replay": ("dedup_replay", False),
    "pending": ("dedup_pending", True),
    "ukendt": ("dedup_unknown_outcome", True),
    "konflikt": ("dedup_conflict", False),
    "karantaene": ("dedup_expired", False),
}


def _gyldig_id(value: str) -> bool:
    return (isinstance(value, str) and bool(value)
            and value.strip() == value and value != "skipped")


def _gyldig_accepteret(run_id: str, outcome: str) -> bool:
    """Komplet konsistent accept: run+started/attached, eller legacy."""
    if outcome in ("started", "attached"):
        return _gyldig_id(run_id)
    if outcome == "legacy_first_frame":
        return run_id == "" or _gyldig_id(run_id)
    return False


def _gyldig_terminal(run_id: str, outcome: str) -> bool:
    """Dokumenteret terminal uden run — intet andet er proven terminal."""
    if run_id != "":
        return False
    if outcome in ("override", "identity_guard"):
        return True
    if outcome.startswith("reply_skipped:"):
        grund = outcome.split(":", 1)[1]
        return bool(grund) and all(
            (c.isascii() and c.isalnum()) or c in "_.:-" for c in grund)
    return False


def _kvittering_gyldig(state: str, message_id: str, run_id: str,
                       outcome: str) -> bool:
    """Er raekken et komplet bevis, der maa genudstedes som replay?"""
    if not _gyldig_id(message_id):
        return False
    if state == "accepted":
        return _gyldig_accepteret(run_id, outcome)
    if state == "terminal":
        return _gyldig_terminal(run_id, outcome)
    return False


def indholdshash(session_id: str, message: str, attachment_ids: list[str] | None,
                 controls: dict | None = None) -> str:
    """Versioneret kanonisk hash over hele den semantiske handling.

    Bilag er ORDNede: [a, b] og [b, a] er ikke samme besked (Codex' modproeve
    gav replay paa ombyttede bilag). Controls og handlingstype indgaar, saa
    samme tekst med anden mode/model/godkendelse er en konflikt, ikke replay.
    """
    kanonisk = json.dumps(
        {"v": KONTRAKT_VERSION, "kind": "chat_message",
         "session_id": session_id, "message": message,
         "attachment_ids": list(attachment_ids or []),
         "controls": controls or {}},
        ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    )
    return hashlib.sha256(kanonisk.encode("utf-8")).hexdigest()


def _ensure(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS client_message_dedup (
            principal TEXT NOT NULL,
            client_message_id TEXT NOT NULL,
            content_hash TEXT NOT NULL,
            session_id TEXT NOT NULL,
            message_id TEXT NOT NULL DEFAULT '',
            state TEXT NOT NULL DEFAULT 'pending',
            run_id TEXT NOT NULL DEFAULT '',
            outcome TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            PRIMARY KEY (principal, client_message_id)
        )
        """
    )
    # Migration for tabeller oprettet foer tilstandsmaskinen: gamle raekker
    # med message_id var kvitteret efter append alene — de kan ikke bevises
    # accepterede, saa de afstemmes som 'appended' (ukendt), aldrig replay.
    kolonner = {r[1] for r in conn.execute("PRAGMA table_info(client_message_dedup)")}
    for navn, ddl in (("state", "TEXT NOT NULL DEFAULT 'pending'"),
                      ("run_id", "TEXT NOT NULL DEFAULT ''"),
                      ("outcome", "TEXT NOT NULL DEFAULT ''")):
        if navn not in kolonner:
            conn.execute(f"ALTER TABLE client_message_dedup ADD COLUMN {navn} {ddl}")
    conn.execute(
        "UPDATE client_message_dedup SET state='appended'"
        " WHERE state='pending' AND message_id<>''"
    )


def _svar(status: str, message_id: str = "", run_id: str = "",
          outcome: str = "", state: str = "") -> dict:
    kode, retryable = KODER[status]
    return {"status": status, "code": kode, "retryable": retryable,
            "message_id": message_id or "", "run_id": run_id or "",
            "outcome": outcome or "", "state": state or status}


def reserver(principal: str, client_message_id: str, session_id: str,
             message: str, attachment_ids: list[str] | None,
             controls: dict | None = None,
             *, nu: datetime | None = None) -> dict:
    """Atomisk reservation.

    Returnerer {status, code, retryable, message_id, run_id, outcome, state}:

    - ny: kaldende maa eksekvere og skal registrere besked + accepteret
      arbejde/terminal, foer posten kan kvitteres ved replay.
    - replay: accepteret eller terminal; returner oprindelig kvittering,
      eksekver ikke.
    - pending/ukendt: reserveret/appended uden bevist arbejde. Eksekver
      ikke igen og kvitter ikke — klienten proever senere (retryable).
    - konflikt/karantaene: permanent (ikke retryable).
    """
    nu = nu or datetime.now(UTC)
    h = indholdshash(session_id, message, attachment_ids, controls)
    with connect() as conn:
        _ensure(conn)
        try:
            conn.execute(
                "INSERT INTO client_message_dedup"
                " (principal, client_message_id, content_hash, session_id, created_at, expires_at)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (principal, client_message_id, h, session_id,
                 nu.isoformat(), (nu + timedelta(days=VINDUE_DAGE)).isoformat()),
            )
            return _svar("ny", state="pending")
        except sqlite3.IntegrityError:
            pass
        row = conn.execute(
            "SELECT content_hash, session_id, message_id, state, run_id, outcome, expires_at"
            " FROM client_message_dedup WHERE principal=? AND client_message_id=?",
            (principal, client_message_id),
        ).fetchone()
    if row is None:  # slettet mellem insert og select — ukendt, ikke replay
        return _svar("ukendt")
    gammel_hash, gammel_session, message_id, state, run_id, outcome, expires_at = row
    if gammel_hash != h or gammel_session != session_id:
        return _svar("konflikt", message_id, run_id, outcome, state)
    try:
        udloebet = datetime.fromisoformat(expires_at) <= nu
    except ValueError:
        udloebet = True
    if udloebet:
        return _svar("karantaene", message_id, run_id, outcome, state)
    if state in ("accepted", "terminal"):
        if _kvittering_gyldig(state, message_id, run_id, outcome):
            return _svar("replay", message_id, run_id, outcome, state)
        # Inkonsistent kvittering (tomt besked-id, accept uden gyldigt
        # run/outcome, terminal med run): beviset holder ikke hele vejen.
        # Afstem som ukendt — genudsted aldrig en kvittering mobilen
        # med rette afviser, og geneksekver aldrig.
        return _svar("ukendt", message_id, run_id, outcome, state)
    if state == "appended":
        # Beskeden findes, men arbejdet er ikke bevist bestilt (crash mellem
        # append og run-bestilling, eller legacy-iterator oprettet men
        # aldrig itereret). Afstem som ukendt: ingen geneksekvering,
        # ingen falsk kvittering.
        return _svar("ukendt", message_id, run_id, outcome, state)
    if state == "pending" and not message_id and not run_id and not outcome:
        return _svar("pending", message_id, run_id, outcome, state)
    # Ukendt state eller pending med halve felter: ukendt, ikke pending.
    return _svar("ukendt", message_id, run_id, outcome, state)


def registrer_besked(principal: str, client_message_id: str,
                     message_id: str) -> bool:
    """Beskeden er appended. Det er IKKE en kvittering endnu.

    Kun pending -> appended med et gyldigt besked-id. Et tomt id
    efterlader posten pending i stedet for en appended-raekke uden
    besked, som ingen kvittering nogensinde kan binde til.
    """
    if not _gyldig_id(message_id):
        return False
    with connect() as conn:
        _ensure(conn)
        cur = conn.execute(
            "UPDATE client_message_dedup SET message_id=?, state='appended'"
            " WHERE principal=? AND client_message_id=? AND state='pending'"
            " AND message_id=''",
            (message_id, principal, client_message_id),
        )
        return cur.rowcount > 0


def _overgang(principal: str, client_message_id: str, *, state: str,
              run_id: str, outcome: str, message_id: str) -> bool:
    """Sikret overgang til accepted/terminal.

    Kraever enten en allerede registreret besked (appended med gyldigt
    id) eller besked-id'et leveret atomisk med overgangen — saa et brud
    mellem registrering og accept ikke efterlader en kvittering uden
    besked. Direkte pending -> accepted uden besked-id afvises altid.
    """
    if message_id and not _gyldig_id(message_id):
        return False
    with connect() as conn:
        _ensure(conn)
        if message_id:
            cur = conn.execute(
                "UPDATE client_message_dedup"
                " SET state=?, run_id=?, outcome=?,"
                "     message_id=CASE WHEN message_id='' THEN ?"
                "                     ELSE message_id END"
                " WHERE principal=? AND client_message_id=?"
                " AND state IN ('pending', 'appended')"
                " AND (message_id='' OR message_id=?)",
                (state, run_id, outcome, message_id,
                 principal, client_message_id, message_id),
            )
        else:
            cur = conn.execute(
                "UPDATE client_message_dedup"
                " SET state=?, run_id=?, outcome=?"
                " WHERE principal=? AND client_message_id=?"
                " AND state='appended' AND message_id<>''"
                " AND message_id<>'skipped'",
                (state, run_id, outcome, principal, client_message_id),
            )
        return cur.rowcount > 0


def accepter(principal: str, client_message_id: str, run_id: str = "",
             outcome: str = "", message_id: str = "") -> bool:
    """Holdbar kobling til accepteret arbejde. Foerst nu er replay aerlig.

    Kun komplet konsistente kombinationer: gyldigt run med
    started/attached (outcome tom = started), eller dokumenteret
    legacy-accept ved foerste frame. Alt andet er ingen overgang —
    posten forbliver appended/ukendt i stedet for falsk accepteret.
    """
    run_id = run_id or ""
    outcome = outcome or ""
    if run_id and not outcome:
        outcome = "started"
    if not _gyldig_accepteret(run_id, outcome):
        return False
    return _overgang(principal, client_message_id, state="accepted",
                     run_id=run_id, outcome=outcome, message_id=message_id)


def terminal_uden_run(principal: str, client_message_id: str,
                      outcome: str, message_id: str = "") -> bool:
    """Proven terminal uden run (override/guard/skip). Replay er aerlig."""
    if not _gyldig_terminal("", outcome or ""):
        return False
    return _overgang(principal, client_message_id, state="terminal",
                     run_id="", outcome=outcome, message_id=message_id)


def _frame_beviser_start(frame, forventet_run_id: str = "") -> bool:
    """Positivt bevis for arbejdsstart i en legacy SSE-frame.

    Kun to former beviser start: ``run``/started med gyldigt run-id
    (bundet til det verificerede run-id, naar kalderen har et) og
    ``research_started`` med gyldigt research-run-id. Alt andet —
    error, done/failed, heartbeat, delta, ukendt eller malformet —
    beviser intet: en modelafvisning foer run (error -> done failed)
    maa aldrig blive til legacy-accept.
    """
    if not isinstance(frame, str):
        return False
    for blok in frame.split("\n\n"):
        event = ""
        data_linjer = []
        for linje in blok.splitlines():
            if linje.startswith("event:"):
                event = linje[6:].strip()
            elif linje.startswith("data:"):
                data_linjer.append(linje[5:].strip())
        if not event or not data_linjer:
            continue
        try:
            data = json.loads("\n".join(data_linjer))
        except ValueError:
            continue
        if not isinstance(data, dict):
            continue
        if event == "run" and data.get("type") == "run" \
                and data.get("status") == "started":
            frame_run = data.get("run_id")
            if not _gyldig_id(frame_run):
                continue
            if forventet_run_id and frame_run != forventet_run_id:
                continue
            return True
        if event == "research_started" \
                and _gyldig_id(data.get("research_run_id")):
            return True
    return False


async def accepter_ved_foerste_frame(iterator, principal: str,
                                     client_message_id: str, *,
                                     run_id: str = "",
                                     message_id: str = ""):
    """Legacy-accept foerst ved positivt bevis for arbejdsstart.

    At oprette iteratoren beviser intet, og det goer den foerste frame
    heller ikke i sig selv: ``start_visible_run`` kan afvise modellen
    foer noget run med error -> done/failed (Codex-modproeve PR #66).
    Accept registreres foerst naar en frame positivt beviser start
    (run/started eller research_started) — og foer den gives videre
    nedstroems. Fejl foer start, tom eller fejlende iterator
    accepterer aldrig; posten forbliver ukendt ved retry.
    """
    accepteret = False
    async for frame in iterator:
        if not accepteret and _frame_beviser_start(frame, run_id):
            try:
                accepter(principal, client_message_id, run_id=run_id,
                         outcome="legacy_first_frame", message_id=message_id)
            except Exception:
                # Beviset kunne ikke skrives: posten forbliver ukendt ved
                # retry, men stroemmen maa ikke doede paa bogfoering.
                pass
            accepteret = True
        yield frame


def fuldfoer(principal: str, client_message_id: str, message_id: str) -> None:
    """Bagudkompatibel alias: registrerer kun beskeden, kvitterer ikke."""
    registrer_besked(principal, client_message_id, message_id)
