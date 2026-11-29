"""Wrapper- og indre run-id for samme tur — den eksisterende relation, gjort varig.

## Hvorfor den findes

MÅLT 29/11-2026: én synlig tur har TO identiteter, og begge er ægte.

* **Wrapper-id'et** dannes af ``run_event_log.claim_or_create()`` FØR
  prompt-assembly. Det er det id klienten abonnerer på, det ``svar_tempo``
  starter sit ur under, og det relayen lægger rammer i kø under.
* **Det indre id** dannes i ``visible_runs.start_visible_run()`` (linje 1181)
  og bæres i den første ``system_event(kind=run)``-ramme. Det er dét id
  ``visible_runs``-rækken skrives under, og dét ``run_autonomy_context``
  sætter som kørslens identitet.

Konsekvensen var målbar og skæv: ``svar_tempo_maalinger`` er nøglet på
wrapper-id'et, mens ``visible_runs`` og ``cache_telemetry.jsonl`` er nøglet på
det indre. 760 tempo-rækker og **nul** fælles id'er — selv om det er de samme
ture. En korrelation måtte derfor gættes på tidsafstand, og tidsafstand er
ikke identitet.

## Hvorfor dette ikke er en ny identitetsmekanisme

Relationen findes allerede: ``run_event_log.alias(indre, wrapper)`` registrerer
den når den første run-ramme ankommer, og ``detached_run`` bruger den til
ejerskabs-tjek. Men ``_RUNS``/``_ALIASER`` er PROCESLOKALE (se
``run_event_log.ramme_ejerskab``s docstring) og forsvinder ved genstart.

Denne tabel er præcis den samme relation, blot varig. Der dannes ingen nye
id'er, og intet id skifter navn — der gemmes et par der allerede er kendt.

## Skrive- og læsekæden

Skrives fra ``detached_run._consume`` i det øjeblik ``rel.alias`` binder
parret, altså i samme gren som ejerskabs-tjekket godkendte det. Læses af
analyseværktøjer der skal forbinde tempo-målinger med cache-telemetri.

Self-safe som ``db_tempo``: en måling der ikke kan gemmes må ikke vælte den tur
den måler.
"""
from __future__ import annotations

import logging
import sqlite3
from datetime import UTC, datetime
from typing import Any

from core.runtime.db import connect

logger = logging.getLogger(__name__)


def _ensure(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS run_id_aliases (
            wrapper_run_id TEXT PRIMARY KEY,
            inner_run_id   TEXT NOT NULL,
            created_at     TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_run_id_aliases_inner"
        " ON run_id_aliases(inner_run_id)"
    )


def gem_alias(wrapper_run_id: str, inner_run_id: str) -> bool:
    """Gem parret. Returnerer True hvis det landede.

    ``wrapper_run_id`` er PRIMARY KEY: én wrapper har præcis ét indre run i den
    normale vej. En genoptagelse får et NYT wrapper-id af ``claim_or_create``,
    så gentagne forsøg på samme opgave giver flere rækker — ikke en overskrift
    der skjuler hvor mange forsøg der var.

    ``INSERT OR REPLACE`` fordi en gen-sendt run-ramme (reconnect) kan nå at
    melde samme par igen; det er den samme kendsgerning, ikke en ny.
    """
    wrapper = str(wrapper_run_id or "").strip()
    indre = str(inner_run_id or "").strip()
    if not wrapper or not indre:
        return False
    try:
        with connect() as conn:
            _ensure(conn)
            conn.execute(
                """
                INSERT OR REPLACE INTO run_id_aliases
                    (wrapper_run_id, inner_run_id, created_at)
                VALUES (?, ?, ?)
                """,
                (wrapper, indre, datetime.now(UTC).isoformat()),
            )
        return True
    except Exception as exc:  # noqa: BLE001
        # En manglende alias-række koster en korrelation, ikke en tur. Log med
        # begge id'er så et systematisk frafald kan ses frem for at give et
        # tavst hul i historikken.
        logger.warning(
            "run-alias: kunne ikke gemme %s -> %s: %s", wrapper, indre, exc,
        )
        return False


def indre_for(wrapper_run_id: str) -> str:
    """Det indre id for en wrapper — tom streng når parret ikke kendes."""
    wrapper = str(wrapper_run_id or "").strip()
    if not wrapper:
        return ""
    try:
        with connect() as conn:
            _ensure(conn)
            row = conn.execute(
                "SELECT inner_run_id FROM run_id_aliases WHERE wrapper_run_id = ?",
                (wrapper,),
            ).fetchone()
    except Exception as exc:  # noqa: BLE001
        logger.warning("run-alias: kunne ikke laese %s: %s", wrapper, exc)
        return ""
    return str(row[0] or "") if row else ""


def wrapper_for(inner_run_id: str) -> list[str]:
    """Alle wrapper-id'er der peger på dette indre run — nyeste først.

    En liste, ikke ét id: en genoptaget opgave kan have flere wrapper-forsøg
    bag samme indre kørsel, og en analyse skal kunne se dem alle i stedet for
    at få det ene tilfældigt valgte.
    """
    indre = str(inner_run_id or "").strip()
    if not indre:
        return []
    try:
        with connect() as conn:
            _ensure(conn)
            rows = conn.execute(
                "SELECT wrapper_run_id FROM run_id_aliases"
                " WHERE inner_run_id = ? ORDER BY created_at DESC",
                (indre,),
            ).fetchall()
    except Exception as exc:  # noqa: BLE001
        logger.warning("run-alias: kunne ikke laese indre %s: %s", indre, exc)
        return []
    return [str(r[0] or "") for r in rows]


def seneste(*, limit: int = 200) -> list[dict[str, Any]]:
    """De nyeste par, nyeste først."""
    try:
        with connect() as conn:
            _ensure(conn)
            rows = conn.execute(
                """
                SELECT wrapper_run_id, inner_run_id, created_at
                FROM run_id_aliases
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (max(1, int(limit)),),
            ).fetchall()
    except Exception as exc:  # noqa: BLE001
        logger.warning("run-alias: kunne ikke laese par: %s", exc)
        return []
    return [dict(row) for row in rows]


__all__ = ["gem_alias", "indre_for", "wrapper_for", "seneste"]
