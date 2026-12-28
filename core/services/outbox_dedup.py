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
- ``accepted``: arbejde er holdbart koblet til posten (run_id, eller
  outcome for en legacy-stroem uden kendt run-id). Foerst her er replay en
  aerlig kvittering.
- ``terminal``: proven terminal uden run (override/guard/skip-reply).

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
        return _svar("replay", message_id, run_id, outcome, state)
    if state == "appended":
        # Beskeden findes, men arbejdet er ikke bevist bestilt (crash mellem
        # append og run-bestilling). Afstem som ukendt: ingen geneksekvering,
        # ingen falsk kvittering.
        return _svar("ukendt", message_id, run_id, outcome, state)
    return _svar("pending", message_id, run_id, outcome, state)


def registrer_besked(principal: str, client_message_id: str, message_id: str) -> None:
    """Beskeden er appended. Det er IKKE en kvittering endnu."""
    with connect() as conn:
        _ensure(conn)
        conn.execute(
            "UPDATE client_message_dedup SET message_id=?, state='appended'"
            " WHERE principal=? AND client_message_id=? AND state='pending'",
            (message_id, principal, client_message_id),
        )


def accepter(principal: str, client_message_id: str, run_id: str = "",
             outcome: str = "") -> None:
    """Holdbar kobling til accepteret arbejde. Foerst nu er replay aerlig."""
    with connect() as conn:
        _ensure(conn)
        conn.execute(
            "UPDATE client_message_dedup SET state='accepted', run_id=?, outcome=?"
            " WHERE principal=? AND client_message_id=? AND state IN ('pending', 'appended')",
            (run_id or "", outcome or "", principal, client_message_id),
        )


def terminal_uden_run(principal: str, client_message_id: str, outcome: str) -> None:
    """Proven terminal uden run (override/guard/skip). Replay er aerlig."""
    with connect() as conn:
        _ensure(conn)
        conn.execute(
            "UPDATE client_message_dedup SET state='terminal', outcome=?"
            " WHERE principal=? AND client_message_id=? AND state IN ('pending', 'appended')",
            (outcome or "", principal, client_message_id),
        )


def fuldfoer(principal: str, client_message_id: str, message_id: str) -> None:
    """Bagudkompatibel alias: registrerer kun beskeden, kvitterer ikke."""
    registrer_besked(principal, client_message_id, message_id)
