"""Server-dedup for offline-koeens chat-beskeder (fase 1 resten).

Klienten sender postens stabile id som ``client_message_id``. Foerste gang
reserveres (principal, id) atomisk med kanonisk indholdshash; en retry efter
tabt kvittering faar den oprindelige kvittering igen i stedet for at sende
beskeden to gange. Samme id med andet indhold/session er en konflikt (409).
Efter vinduet (7 dage) er posten i karantaene: den geneksekveres aldrig
tavst, den afvises som konflikt, saa klienten stopper i stedet for at
gentage en gammel handling.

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


def indholdshash(session_id: str, message: str, attachment_ids: list[str] | None) -> str:
    kanonisk = json.dumps(
        {"session_id": session_id, "message": message,
         "attachment_ids": sorted(attachment_ids or [])},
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
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            PRIMARY KEY (principal, client_message_id)
        )
        """
    )


def reserver(principal: str, client_message_id: str, session_id: str,
             message: str, attachment_ids: list[str] | None,
             *, nu: datetime | None = None) -> dict:
    """Atomisk reservation. Returnerer {status: ny|replay|konflikt|karantaene|pending, message_id}.

    - ny: kaldende maa eksekvere og skal kalde ``fuldfoer`` med message_id.
    - replay: allerede eksekveret; returner oprindelig kvittering, eksekver ikke.
    - pending: reserveret men ikke fuldfoert (foerste forsog i gang eller
      doede midt i). Eksekver ikke igen — klienten proever senere.
    - konflikt/karantaene: samme id, andet indhold eller udloebet vindue.
    """
    nu = nu or datetime.now(UTC)
    h = indholdshash(session_id, message, attachment_ids)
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
            return {"status": "ny", "message_id": ""}
        except sqlite3.IntegrityError:
            pass
        row = conn.execute(
            "SELECT content_hash, session_id, message_id, expires_at"
            " FROM client_message_dedup WHERE principal=? AND client_message_id=?",
            (principal, client_message_id),
        ).fetchone()
    if row is None:  # slettet mellem insert og select — behandl som pending
        return {"status": "pending", "message_id": ""}
    gammel_hash, gammel_session, message_id, expires_at = row
    if gammel_hash != h or gammel_session != session_id:
        return {"status": "konflikt", "message_id": message_id or ""}
    try:
        udloebet = datetime.fromisoformat(expires_at) <= nu
    except ValueError:
        udloebet = True
    if udloebet:
        return {"status": "karantaene", "message_id": message_id or ""}
    if message_id:
        return {"status": "replay", "message_id": message_id}
    return {"status": "pending", "message_id": ""}


def fuldfoer(principal: str, client_message_id: str, message_id: str) -> None:
    with connect() as conn:
        _ensure(conn)
        conn.execute(
            "UPDATE client_message_dedup SET message_id=?"
            " WHERE principal=? AND client_message_id=? AND message_id=''",
            (message_id, principal, client_message_id),
        )
