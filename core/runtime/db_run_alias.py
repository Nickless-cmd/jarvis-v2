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

## Kardinaliteten er ikke symmetrisk — og det er efterprøvet i BEGGE retninger

MÅLT 29/11-2026 (Bjørns indvending: «inner_run_id er ikke unik»): relationen
har forskellig kardinalitet alt efter hvilken vej man læser den.

**wrapper → indre er ÉN-TIL-ÉN.** Der findes ingen produktionsvej hvor samme
wrapper får et nyt indre run. ``claim_or_create`` returnerer kun et eksisterende
id når runnet **ikke** er ``done`` — og i netop den gren kaldes
``start_user_run_detached`` slet ikke (klienten hægter sig på det kørende run og
injicerer sin besked som steer). De to øvrige kaldeveje — ``approval_followup``
og ``visible_run_recovery_dispatcher`` — sender slet ikke ``run_id`` og får
derfor et friskt wrapper-id af ``claim_or_create``. Det er derfor
``wrapper_run_id`` er PRIMARY KEY.

**indre → wrapper er ÉN-TIL-MANGE.** En genoptaget opgave får et NYT wrapper-id
pr. forsøg, men kan fortsætte samme indre kørsel. Derfor er ``inner_run_id``
bevidst IKKE unik — kun indekseret — og ``wrapper_for()`` returnerer en liste.
En analyse der kun fik det ene tilfældigt valgte id ville se en genoptaget tur
som én tur.

De to retninger modsiger ikke hinanden: nøglen sidder på wrapperen, fordi det er
wrapperen der ikke må skifte. Læses relationen den anden vej, er flere rækker
med samme ``inner_run_id`` den korrekte og forventede tilstand.

Derfor er en modstridende relation **ikke** en nyere kendsgerning: den er et
brud på kontrakten. Den afvises, den eksisterende række røres ikke, og bruddet
registreres i ``run_id_alias_konflikter`` — ellers ville et overskriv forbinde
tidligere målinger med en kørsel de ikke hører til, og et tavst drop ville
skjule at kontrakten blev brudt.

Gentagen registrering af SAMME par er idempotent og bevarer det oprindelige
tidspunkt: det er den samme kendsgerning, ikke en ny.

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
    # Integritetsbrud skal kunne ses efter logrotation. Én række pr. unikt
    # (wrapper, afvist indre) — `antal` viser hvor mange gange bruddet blev
    # meldt, saa en gentagen fejlende gen-sending ikke skjuler sig som én.
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS run_id_alias_konflikter (
            wrapper_run_id TEXT NOT NULL,
            gemt_inner     TEXT NOT NULL,
            afvist_inner   TEXT NOT NULL,
            foerste_set    TEXT NOT NULL,
            seneste_set    TEXT NOT NULL,
            antal          INTEGER NOT NULL DEFAULT 1,
            PRIMARY KEY (wrapper_run_id, afvist_inner)
        )
        """
    )


def gem_alias(wrapper_run_id: str, inner_run_id: str) -> bool:
    """Gem parret. Returnerer True hvis wrapperen peger på ``inner_run_id``.

    ``wrapper_run_id`` er PRIMARY KEY, og relationen er én-til-én: én wrapper
    har præcis ét indre run. Et nyt indre run for samme wrapper er derfor et
    kontraktbrud, ikke en opdatering — se modulets docstring for den målte
    begrundelse. Det afvises, den eksisterende række bevares, og bruddet
    registreres i ``run_id_alias_konflikter``.
    """
    wrapper = str(wrapper_run_id or "").strip()
    indre = str(inner_run_id or "").strip()
    if not wrapper or not indre:
        return False
    now = datetime.now(UTC).isoformat()
    try:
        with connect() as conn:
            _ensure(conn)
            # Atomisk: INSERT OR IGNORE lader en eksisterende række staa urørt,
            # saa det oprindelige tidspunkt bevares ved en gentaget registrering.
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO run_id_aliases
                    (wrapper_run_id, inner_run_id, created_at)
                VALUES (?, ?, ?)
                """,
                (wrapper, indre, now),
            )
            if cur.rowcount == 1:
                return True
            row = conn.execute(
                "SELECT inner_run_id FROM run_id_aliases WHERE wrapper_run_id = ?",
                (wrapper,),
            ).fetchone()
            if row is not None and str(row[0]) == indre:
                return True  # samme par igen — samme kendsgerning
            gemt = str(row[0]) if row else ""
            conn.execute(
                """
                INSERT INTO run_id_alias_konflikter
                    (wrapper_run_id, gemt_inner, afvist_inner,
                     foerste_set, seneste_set, antal)
                VALUES (?, ?, ?, ?, ?, 1)
                ON CONFLICT(wrapper_run_id, afvist_inner) DO UPDATE SET
                    seneste_set = excluded.seneste_set,
                    antal       = antal + 1
                """,
                (wrapper, gemt, indre, now, now),
            )
        logger.error(
            "run-alias: INTEGRITETSKONFLIKT — wrapper %s peger allerede paa %s,"
            " afviste %s (én wrapper skal have præcis ét indre run)",
            wrapper, gemt, indre,
        )
        return False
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


def konflikter(*, limit: int = 50) -> dict[str, Any]:
    """Registrerede kontraktbrud — MED målingens udfald skilt ud.

    (Bjørns indvending 29/11-2026: «funktionen returnerer også en tom liste ved
    databasefejl».) En tom liste betød tre forskellige ting på én gang, og det
    er samme fejlklasse som ``central_relational.landing`` blev rettet for: en
    læser kunne udlede «relationen holdt» af en kørsel der aldrig målte.

    ``outcome`` skiller dem nu ad:

    * ``"maalt_uden_konflikter"`` — vi læste tabellen, og den var tom.
    * ``"maalt_med_konflikter"`` — vi læste tabellen, og den havde rækker.
    * ``"utilgaengelig"`` — vi kunne IKKE læse. Det er ikke det samme som ro.

    Returnerer ``{"outcome": …, "konflikter": [...], "reason": …}``. Kaldesteder
    må ikke behandle ``utilgaengelig`` som et grønt lys.
    """
    try:
        with connect() as conn:
            _ensure(conn)
            rows = conn.execute(
                """
                SELECT wrapper_run_id, gemt_inner, afvist_inner,
                       foerste_set, seneste_set, antal
                FROM run_id_alias_konflikter
                ORDER BY seneste_set DESC
                LIMIT ?
                """,
                (max(1, int(limit)),),
            ).fetchall()
    except Exception as exc:  # noqa: BLE001
        logger.warning("run-alias: kunne ikke laese konflikter: %s", exc)
        return {
            "outcome": "utilgaengelig",
            "konflikter": [],
            "reason": f"konflikt-tabellen kunne ikke laeses ({exc})",
        }
    fundet = [dict(row) for row in rows]
    if fundet:
        return {
            "outcome": "maalt_med_konflikter",
            "konflikter": fundet,
            "reason": f"{len(fundet)} wrapper(e) peger paa et andet indre run end det gemte",
        }
    return {
        "outcome": "maalt_uden_konflikter",
        "konflikter": [],
        "reason": "tabellen blev laest og var tom",
    }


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


__all__ = ["gem_alias", "indre_for", "wrapper_for", "konflikter", "seneste"]
