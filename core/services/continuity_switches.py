"""Continuity-v1 inkrement 5: uafhængige afbrydere og rollback (spec §11).

«Allow independent disablement of proactive notices, local phrasing, new prompt selection and individual
source refreshes. Stop an affected path immediately on scope leakage, false completion, invalid receipts or
repeated effects … Keep evidence and pending items for authorized recovery. Never restore the premature
acknowledgment behavior, bypass live rights or revert a deletion.»

Tre stier har hver sin kontakt: ``handoff`` (kontinuitets-blokken i prompten), ``local_voice`` (lokale svar)
og ``notices`` (hovedkontakten for valgfrie meddelelser). Hver KILDE har desuden sin egen kontakt.
Kontakterne er uafhængige: en rollback af én rører ikke de andre.

Asymmetrien er bevidst: kun ejeren selv (``by="owner"``) kan TÆNDE noget; en vagt (``by="guard"``) kan kun
SLUKKE. En rollback sletter intet — observationer, revisioner og kø bevares — og den genindfører aldrig den
gamle kvitteringsadfærd, omgår ikke tilbagekaldte rettigheder og fortryder ikke en sletning, for den rører
ingen af dem: den slukker kun udtryks- og leveringsstierne.

En slukket kilde er et brugervalg og bliver aldrig tændt igen for at fylde et hul (spec §3.1).
"""
from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from core.services.continuity_store import ContinuityStore

#: sti → (kv-nøgle, standard). Kun hovedkontakten for notifikationer er TIL som standard; den tænder intet
#: alene (hver ejers kategorier er stadig FRA).
_KEYS: dict[str, tuple[str, bool]] = {
    "handoff": ("continuity_handoff_enabled", False),
    "local_voice": ("continuity_local_voice_enabled", False),
    "notices": ("continuity_notices_enabled", True),
    # Selve indtagelsen i baggrundsjobbet. TIL som standard: den skriver kun til continuity.db og udtrykker intet.
    "ingest": ("continuity_ingest_enabled", True),
}
PATHS = tuple(_KEYS)

_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS switch_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        at TEXT NOT NULL,
        path TEXT NOT NULL,
        action TEXT NOT NULL,
        by TEXT NOT NULL,
        reason TEXT NOT NULL,
        evidence_json TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS source_switches (
        name TEXT PRIMARY KEY,
        enabled INTEGER NOT NULL,
        updated_at TEXT NOT NULL,
        by TEXT NOT NULL
    )""",
)


def _kv_get(key: str, default: Any) -> Any:
    try:
        from core.runtime.db_core import get_runtime_state_value

        value = get_runtime_state_value(key, default)
        return default if value is None else value
    except Exception:  # state ulæselig: standarden er den sikre (nye stier er FRA)
        return default


def _kv_set(key: str, value: Any) -> None:
    from core.runtime.db_core import set_runtime_state_value

    set_runtime_state_value(key, value)


@dataclass(frozen=True, slots=True)
class SetResult:
    status: str
    reason: str = ""


class Switches:
    def __init__(
        self, store: ContinuityStore, *, clock: Callable[[], datetime],
        kv_get: Callable[[str, Any], Any] = _kv_get, kv_set: Callable[[str, Any], None] = _kv_set,
    ) -> None:
        self.store = store
        self._clock = clock
        self._kv_get = kv_get
        self._kv_set = kv_set
        with store.transaction() as conn:
            for statement in _SCHEMA:
                conn.execute(statement)

    def _stamp(self) -> str:
        return self._clock().astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

    def _log(self, path: str, action: str, by: str, reason: str, evidence: tuple[str, ...]) -> None:
        with self.store.transaction() as conn:
            conn.execute(
                "INSERT INTO switch_log (at, path, action, by, reason, evidence_json) VALUES (?,?,?,?,?,?)",
                (self._stamp(), path, action, by, reason, json.dumps(list(evidence))),
            )

    # ── stier ────────────────────────────────────────────────────────────────
    def is_on(self, path: str) -> bool:
        key, default = _KEYS[path]
        return bool(self._kv_get(key, default))

    def set(self, path: str, on: bool, *, by: Any, reason: str = "") -> SetResult:
        if path not in _KEYS:
            return SetResult("refused", "unknown_path")
        if on and by != "owner":
            return SetResult("refused", "must_be_explicit_owner")
        if not on and by not in ("owner", "guard"):
            return SetResult("refused", "not_authorised")
        self._kv_set(_KEYS[path][0], bool(on))
        self._log(path, "set_on" if on else "set_off", str(by), reason, ())
        return SetResult("set")

    def rollback(self, paths: list[str], *, reason: str, evidence_refs: tuple[str, ...] = ()) -> dict[str, list[str]]:
        """Sluk de navngivne stier med det samme. Intet slettes; beviser og kø bevares. Idempotent."""
        done: list[str] = []
        refused: list[str] = []
        for path in paths:
            if path not in _KEYS:
                refused.append(path)
                continue
            self._kv_set(_KEYS[path][0], False)
            self._log(path, "rollback", "guard", reason, tuple(evidence_refs))
            done.append(path)
        return {"rolled_back": done, "refused": refused}

    # ── kilder ───────────────────────────────────────────────────────────────
    def source_enabled(self, name: str) -> bool:
        with self.store.reader() as conn:
            row = conn.execute("SELECT enabled FROM source_switches WHERE name=?", (name,)).fetchone()
        return True if row is None else bool(row["enabled"])

    def set_source(self, name: str, on: bool, *, by: Any, reason: str = "") -> SetResult:
        if on and by != "owner":
            return SetResult("refused", "must_be_explicit_owner")
        if not on and by not in ("owner", "guard"):
            return SetResult("refused", "not_authorised")
        with self.store.transaction() as conn:
            conn.execute(
                "INSERT INTO source_switches (name, enabled, updated_at, by) VALUES (?,?,?,?) "
                "ON CONFLICT(name) DO UPDATE SET enabled=excluded.enabled, updated_at=excluded.updated_at, by=excluded.by",
                (name, int(on), self._stamp(), str(by)),
            )
        self._log(f"source:{name}", "set_on" if on else "set_off", str(by), reason, ())
        return SetResult("set")

    # ── log ──────────────────────────────────────────────────────────────────
    def log(self) -> list[dict[str, Any]]:
        with self.store.reader() as conn:
            rows = conn.execute("SELECT * FROM switch_log ORDER BY id").fetchall()
        return [{**dict(r), "evidence": json.loads(r["evidence_json"])} for r in rows]
