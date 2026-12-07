"""Levende execution-budget — Fase 4.

Fire mekanismer der ofte blandes sammen, holdt adskilt her:

1. **KALD-TÆLLING** — bestilt, admitted, dispatched, settled. Fire tal, ikke
   ét. Et kald kan være bestilt uden at være admitted (budget/loft), admitted
   uden at være dispatched (gate), og dispatchet uden at være settled (ukendt
   udfald). Slår man dem sammen til «antal kald», kan man ikke se hvor et kald
   faktisk stoppede — og det er præcis den forskel P0-arbejdet handlede om.

2. **CONCURRENCY vs SAMLET BUDGET** — hvor mange må køre SAMTIDIG, og hvor
   mange må køre I ALT. To forskellige tal: «3 samtidige, 20 i alt» er en
   anden politik end «20 samtidige». Bølgestørrelsen (fase 5) er det første;
   rundens loft er det andet.

3. **RESSOURCER** — token, økonomi, tid, antal forsøg. Tid og forsøg håndhæves
   her. Token og økonomi MÅLES (de ejes af cost-laget), ikke håndhæves her.

4. **HÅRD GRÆNSE vs ADAPTIV JUSTERING** — ejerens grænse er et LOFT. Centralen
   må sænke den, aldrig hæve den: ``effektiv = min(adaptiv, hård)``.

## Hvorfor min() og ikke «adaptiv vinder»

En adaptiv mekanisme der kan HÆVE ejerens grænse er ikke en justering, den er
en omgåelse. Centralen må gøre arbejdsbetingelserne bedre eller billigere —
ikke give sig selv mere mandat. Derfor er den hårde grænse et loft i ordets
forstand: den kan kun sænkes. Det er også hvad Bjørn bad om 7/12-2026:
«Adaptive budgetter må dog aldrig tilsidesætte mandat, sikkerhed eller ejerens
hårde grænser.»

## Atomisk reservation — hvorfor SQLite og ikke en tæller i hukommelsen

Reservationen skal holde ved parallel execution, subagenter, retry og failover.
En ContextVar tæller kun i én proces og forsvinder ved genstart; en tæller i
hukommelsen kan to tråde læse samtidig og begge konkludere «der er plads».
Husets mønster er ``BEGIN IMMEDIATE`` + ``rowcount == 1`` (se
``integration_authorization.py``): betingelsen står i WHERE, så databasen selv
afgør kapløbet.

## Ingen stiltiende nulstilling

``aabn_runde`` er den ENESTE vej til at sætte tællerne. Kaldes den for en
runde der findes, kastes ``RundeFindes`` — den nulstiller ikke. En runde der
skal genåbnes (retry af samme batch) skal bruge ``genaabn_runde``, som er
eksplicit og logger det.
"""
from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass

logger = logging.getLogger(__name__)

#: Ejerens hårde grænser. `None`/0 betyder «ingen grænse» — bevarer alle
#: eksisterende kørsler og gør modulet additivt.
DEFAULT_MAX_DISPATCHED = 0          # 0 = ubegrænset inden for runden
DEFAULT_MAX_CONCURRENT = 5          # bølgestørrelse; concurrency, ikke loft
DEFAULT_MAX_ATTEMPTS = 3            # forsøg pr. kald før det er opgivet
DEFAULT_MAX_SECONDS = 0.0           # 0 = ingen tidsgrænse


class RundeFindes(RuntimeError):
    """Runden er allerede åbnet. Nulstilling kræver ``genaabn_runde``."""


@dataclass(frozen=True)
class Graenser:
    """De fire akser, hver for sig. Ejerens grænser — ikke Centralens."""

    #: 1. Kald: hvor mange må dispatches i alt i runden (0 = ubegrænset).
    max_dispatched: int = DEFAULT_MAX_DISPATCHED
    #: 2a. Concurrency: hvor mange må køre samtidig (bølgestørrelse).
    max_concurrent: int = DEFAULT_MAX_CONCURRENT
    #: 2b/3. Forsøg: hvor mange gange må ét kald forsøges.
    max_attempts: int = DEFAULT_MAX_ATTEMPTS
    #: 3. Tid: rundens samlede væg-tid i sekunder (0 = ingen grænse).
    max_seconds: float = DEFAULT_MAX_SECONDS

    def med_adaptiv(self, *, max_dispatched: int | None = None,
                    max_concurrent: int | None = None) -> "Graenser":
        """Centralens justering. Kan kun SÆNKE — aldrig hæve over ejerens loft."""
        def _sænk(haard: int, adaptiv: int | None) -> int:
            if adaptiv is None or adaptiv <= 0:
                return haard
            if haard <= 0:
                # Ejerens loft er «ubegrænset»; en adaptiv værdi må gerne sætte
                # en grænse der hvor der ingen var. Det indskrænker, ikke udvider.
                return int(adaptiv)
            return min(int(haard), int(adaptiv))

        return Graenser(
            max_dispatched=_sænk(self.max_dispatched, max_dispatched),
            max_concurrent=_sænk(self.max_concurrent, max_concurrent),
            max_attempts=self.max_attempts,
            max_seconds=self.max_seconds,
        )


def haarde_graenser() -> Graenser:
    """Ejerens grænser. Læses fra runtime-state, så de kan sættes uden deploy."""
    try:
        from core.runtime.db import get_runtime_state_value
        raw = get_runtime_state_value("execution_budget_hard_limits", {}) or {}
    except Exception:  # state utilgængelig: brug modullets defaults, ikke et gæt
        logger.warning("kunne ikke laese ejerens budget-graenser — bruger defaults")
        raw = {}
    if not isinstance(raw, dict):
        raw = {}

    def _i(key: str, default: int) -> int:
        try:
            return max(0, int(raw.get(key, default)))
        except (TypeError, ValueError):  # en korrupt state-vaerdi maa ikke vaelte budgettet; default er den ejer-konfigurerede graense
            return default

    return Graenser(
        max_dispatched=_i("max_dispatched", DEFAULT_MAX_DISPATCHED),
        max_concurrent=_i("max_concurrent", DEFAULT_MAX_CONCURRENT),
        max_attempts=_i("max_attempts", DEFAULT_MAX_ATTEMPTS),
        max_seconds=float(raw.get("max_seconds", DEFAULT_MAX_SECONDS) or 0.0),
    )


def autonom_justering() -> tuple[int | None, int | None]:
    """Centralens eksisterende autonome budget som (kald, concurrency).

    Genbrug, ikke en parallel mekanisme: ``run_autonomy_context`` ejer allerede
    den autonome kørsels loft, og dens kontrakt er kompatibel — et tal eller 0
    for «ingen ekstra grænse». Vi læser den og lader ``med_adaptiv`` sænke
    ejerens grænse med den. Concurrency har den intet tal for, så den er None.
    """
    try:
        from core.services.run_autonomy_context import autonomous_budget_state
        st = autonomous_budget_state()
    except Exception:  # intet autonomt budget i denne kontekst: ingen justering
        return None, None
    kald = int(st.get("max_tool_calls") or 0)
    return (kald or None), None


# ── Den durable ledger ────────────────────────────────────────────────────


def _ensure(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS execution_budget_ledger (
            run_id        TEXT NOT NULL,
            round_key     TEXT NOT NULL,
            bestilt       INTEGER NOT NULL DEFAULT 0,
            admitted      INTEGER NOT NULL DEFAULT 0,
            dispatched    INTEGER NOT NULL DEFAULT 0,
            settled       INTEGER NOT NULL DEFAULT 0,
            forsog        INTEGER NOT NULL DEFAULT 0,
            forbrugt_ms   REAL    NOT NULL DEFAULT 0,
            haard_loft    INTEGER NOT NULL DEFAULT 0,
            adaptiv_loft  INTEGER NOT NULL DEFAULT 0,
            aabnet_at     TEXT    NOT NULL DEFAULT '',
            PRIMARY KEY (run_id, round_key)
        )
        """
    )


def _conn():
    from core.runtime import db_core
    conn = db_core.connect()
    # Sæt busy_timeout i SAMME kald som skrivningen (QUICK_FACTS): uvicorn
    # holder DB'en åben, og uden timeout fejler en samtidig skrivning straks.
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def aabn_runde(run_id: str, round_key: str, *, bestilt: int,
               adaptiv: int | None = None) -> None:
    """Åbn rundens ledger. Kaster ``RundeFindes`` hvis den allerede findes.

    Det er værn mod stiltiende nulstilling: en ny runde må ikke kunne overskrive
    en igangværende rundes tællere ved et uheld.
    """
    g = haarde_graenser()
    if adaptiv is not None:
        g = g.med_adaptiv(max_dispatched=adaptiv)
    with _conn() as conn:
        _ensure(conn)
        conn.execute("BEGIN IMMEDIATE")
        try:
            cur = conn.execute(
                "INSERT OR IGNORE INTO execution_budget_ledger "
                "(run_id, round_key, bestilt, haard_loft, adaptiv_loft, aabnet_at) "
                "VALUES (?, ?, ?, ?, ?, datetime('now'))",
                (str(run_id), str(round_key), int(bestilt),
                 int(g.max_dispatched), int(adaptiv or 0)),
            )
            if cur.rowcount != 1:
                raise RundeFindes(f"runden findes: {run_id}/{round_key}")
            conn.execute("COMMIT")
        except RundeFindes:
            conn.execute("ROLLBACK")
            raise
        except Exception:
            conn.execute("ROLLBACK")
            raise


def genaabn_runde(run_id: str, round_key: str) -> None:
    """Genåbn en runde der allerede findes — EKSPLICIT, og den logger det.

    Bruges når samme batch køres igen (``JARVIS_AGENTIC_ROUND_RETRY``). Den
    nulstiller ikke tællerne: et forsøg der allerede er brugt, er stadig brugt.
    """
    logger.info("genaabner budget-runde %s/%s — taellere bevares", run_id, round_key)
    with _conn() as conn:
        _ensure(conn)
        conn.execute("BEGIN IMMEDIATE")
        try:
            conn.execute(
                "UPDATE execution_budget_ledger SET aabnet_at = datetime('now') "
                "WHERE run_id = ? AND round_key = ?",
                (str(run_id), str(round_key)),
            )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise


def reserver(run_id: str, round_key: str, antal: int = 1) -> bool:
    """Reservér dispatch-plads ATOMISK. True = reserveret, False = afvist.

    Betingelsen står i WHERE, så databasen selv afgør kapløbet mellem to
    parallelle kald. ``rowcount == 1`` er beviset for at reservationen blev
    gennemført — ikke at SQL'en blev sendt.
    """
    n = max(1, int(antal))
    with _conn() as conn:
        _ensure(conn)
        conn.execute("BEGIN IMMEDIATE")
        try:
            cur = conn.execute(
                "UPDATE execution_budget_ledger "
                "SET dispatched = dispatched + ?, forsog = forsog + 1 "
                "WHERE run_id = ? AND round_key = ? "
                "  AND (haard_loft = 0 OR dispatched + ? <= haard_loft) "
                "  AND (adaptiv_loft = 0 OR dispatched + ? <= adaptiv_loft)",
                (n, str(run_id), str(round_key), n, n),
            )
            ok = cur.rowcount == 1
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    return ok


def afregn(run_id: str, round_key: str, *, udfald: str,
           forbrugt_ms: float = 0.0) -> None:
    """Afregn et dispatchet kald. Kun ``settled`` tælles — ikke forsøget.

    ``udfald`` gemmes ikke her (det hører i udfaldsdommen); parameteren findes
    fordi kalderen SKAL have klassificeret kaldet før det kan afregnes. Det er
    en bevidst friktion: et kald uden udfald må ikke se afregnet ud.
    """
    if not str(udfald or "").strip():
        raise ValueError("afregn kraever et udfald — et uklassificeret kald maa ikke se afregnet ud")
    with _conn() as conn:
        _ensure(conn)
        conn.execute("BEGIN IMMEDIATE")
        try:
            conn.execute(
                "UPDATE execution_budget_ledger "
                "SET settled = settled + 1, forbrugt_ms = forbrugt_ms + ? "
                "WHERE run_id = ? AND round_key = ?",
                (max(0.0, float(forbrugt_ms or 0.0)), str(run_id), str(round_key)),
            )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise


def tilstand(run_id: str, round_key: str) -> dict[str, int | float | bool]:
    """De fire tællere + de to lofter, som de faktisk står i ledgeren."""
    with _conn() as conn:
        _ensure(conn)
        row = conn.execute(
            "SELECT bestilt, admitted, dispatched, settled, forsog, forbrugt_ms, "
            "       haard_loft, adaptiv_loft "
            "FROM execution_budget_ledger WHERE run_id = ? AND round_key = ?",
            (str(run_id), str(round_key)),
        ).fetchone()
    if row is None:
        return {"findes": False, "bestilt": 0, "admitted": 0, "dispatched": 0,
                "settled": 0, "forsog": 0, "forbrugt_ms": 0.0,
                "haard_loft": 0, "adaptiv_loft": 0}
    keys = ("bestilt", "admitted", "dispatched", "settled", "forsog",
            "forbrugt_ms", "haard_loft", "adaptiv_loft")
    out = dict(zip(keys, row))
    out["findes"] = True
    #: Uafgjorte kald: dispatchet men ikke afregnet. Det er dem en bølge eller
    #: en oprydning skal tage stilling til — ikke dem der «blev kørt».
    out["uafgjorte"] = max(0, int(out["dispatched"]) - int(out["settled"]))
    return out


def noter_admitted(run_id: str, round_key: str, antal: int) -> None:
    """Bogfør hvor mange kald admissionen slap igennem med."""
    with _conn() as conn:
        _ensure(conn)
        conn.execute("BEGIN IMMEDIATE")
        try:
            conn.execute(
                "UPDATE execution_budget_ledger SET admitted = admitted + ? "
                "WHERE run_id = ? AND round_key = ?",
                (max(0, int(antal)), str(run_id), str(round_key)),
            )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise


__all__ = [
    "Graenser",
    "RundeFindes",
    "haarde_graenser",
    "autonom_justering",
    "aabn_runde",
    "genaabn_runde",
    "reserver",
    "afregn",
    "tilstand",
    "noter_admitted",
]
