"""Continuity-v1 inkrement 3: opt-in-notifikationer som uafhængige kontakter.

Spec §6: «Default to passive availability. Reserve interruption for already authorized
notifications.» Spec §11: «Opt-in notices remain independently switchable.»

Denne modul BESLUTTER kun om en meddelelse må sendes (``decide``). Den sender intet og
genopfinder ikke levering, stille timer eller kanaler: de findes allerede (spec §6, «Use existing
opt-in, urgency, quiet-hour and delivery settings»).

- Alt valgfrit er FRA som standard; hver kategori er en uafhængig kontakt pr. ejer, og kun ejeren
  selv (``by="owner"``) kan tænde den. Tavshed og gentagelse tænder aldrig noget.
- Valgfrie meddelelser nedkøles pr. (ejer, kategori, nøgle), så den samme episode ikke bliver til
  en strøm.
- En ALARM (``mandatory``) kan ikke mutes af en kontakt, en nedkøling eller en ordforrådsændring:
  beslutningen tager intet visningsnavn som input.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from core.services.continuity_store import ContinuityStore

CATEGORIES = ("episode", "obligation", "coverage_gap")
URGENCIES = ("optional", "mandatory")
#: Hvor længe en valgfri meddelelse for samme nøgle holdes tilbage efter en afsendelse.
COOLDOWN_SECONDS = 3600

_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS notice_settings (
        owner_id TEXT NOT NULL,
        category TEXT NOT NULL,
        enabled INTEGER NOT NULL,
        updated_at TEXT NOT NULL,
        PRIMARY KEY (owner_id, category)
    )""",
    """CREATE TABLE IF NOT EXISTS notice_log (
        owner_id TEXT NOT NULL,
        category TEXT NOT NULL,
        notice_key TEXT NOT NULL,
        sent_at TEXT NOT NULL
    )""",
    "CREATE INDEX IF NOT EXISTS idx_notice_log ON notice_log (owner_id, category, notice_key)",
)


@dataclass(frozen=True, slots=True)
class SetResult:
    status: str
    reason: str = ""


@dataclass(frozen=True, slots=True)
class Decision:
    send: bool
    reason: str


class Notices:
    def __init__(
        self, store: ContinuityStore, *, clock: Callable[[], datetime], switches: Any = None,
    ) -> None:
        self.store = store
        self._clock = clock
        self.switches = switches  # hovedkontakten «notices» (rollback); None = ingen hovedkontakt
        with store.transaction() as conn:
            for statement in _SCHEMA:
                conn.execute(statement)

    def _now(self) -> datetime:
        return self._clock().astimezone(UTC)

    def set_enabled(self, owner_id: str, category: str, enabled: bool, *, by: Any) -> SetResult:
        if by != "owner":
            return SetResult("refused", "must_be_explicit_owner")
        if category not in CATEGORIES:
            return SetResult("refused", "unknown_category")
        with self.store.transaction() as conn:
            conn.execute(
                "INSERT INTO notice_settings (owner_id, category, enabled, updated_at) VALUES (?,?,?,?) "
                "ON CONFLICT(owner_id, category) DO UPDATE SET enabled=excluded.enabled, "
                "updated_at=excluded.updated_at",
                (owner_id, category, int(bool(enabled)), self._now().strftime("%Y-%m-%dT%H:%M:%SZ")),
            )
        return SetResult("set")

    def decide(self, owner_id: str, category: str, key: str, *, urgency: str) -> Decision:
        """Må denne meddelelse sendes NU? Registrerer afsendelsen, så nedkølingen kan holde."""
        if urgency not in URGENCIES:
            return Decision(False, "unknown_urgency")
        now = self._now()
        stamp = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        if urgency == "mandatory":
            return Decision(True, "mandatory")  # ingen kontakt, nedkøling eller navn kan mute en alarm
        if self.switches is not None and not self.switches.is_on("notices"):
            return Decision(False, "disabled_globally")  # rollback: valgfrie meddelelser er slukket for alle
        with self.store.transaction() as conn:
            row = conn.execute(
                "SELECT enabled FROM notice_settings WHERE owner_id=? AND category=?",
                (owner_id, category)).fetchone()
            if row is None or not row["enabled"]:
                return Decision(False, "not_opted_in")
            cutoff = (now - timedelta(seconds=COOLDOWN_SECONDS)).strftime("%Y-%m-%dT%H:%M:%SZ")
            recent = conn.execute(
                "SELECT 1 FROM notice_log WHERE owner_id=? AND category=? AND notice_key=? AND sent_at>?",
                (owner_id, category, key, cutoff)).fetchone()
            if recent:
                return Decision(False, "cooldown")
            conn.execute(
                "INSERT INTO notice_log (owner_id, category, notice_key, sent_at) VALUES (?,?,?,?)",
                (owner_id, category, key, stamp))
        return Decision(True, "opted_in")
