"""Earmarked video budget ledger — $10 USD/måned (Europe/Copenhagen), akkumulerende.

Designet efter det godkendte media-mandat:
- $10 USD pr. kalendermåned i ``Europe/Copenhagen`` (justerbar via ejerens policy).
- Ubrugt beløb akkumuleres uden månedlig nulstilling (fx $10 → $20 → $30, eller
  $10 + $10 − $6 = $14).
- Starter med én tildeling ($10) for initialiseringsmåneden — ingen fiktiv
  historisk saldo.
- Budgettet er en intern udgiftsautorisation for VIDEO alene. Billedværktøjer
  (inkl. betalt billedfallback) afvises hårdt af scope-gaten.
- Ingen automatisk top-up eller køb af abonnement/kreditter.
- Atomisk reservation via SQLite ``BEGIN IMMEDIATE`` FØR betalt providerkald:
  beskytter mod parallelle jobs, dobbelt reservation (via ``idempotency_key``),
  genstart midt i reservation, ukendt pris og overspend.
- Ingen dobbelt månedlig tildeling ved restart, clock-skift bagud eller
  concurrency: ``month_key`` er PRIMARY KEY i ``video_budget_grants`` og
  ``max_seen_month`` i ``video_budget_policy`` håndhæver monoton fremgang.
- Afregning bogfører verificeret forbrug i både video-ledger og den fælles
  ``costs``-tabel (``core.costing.ledger.record_cost``).
- Frigivelse kræver dokumenteret ubetalt providerstatus. Ukendt providerstatus
  eller timeout holder reservationen fast i ``unknown_pending`` — antages ALDRIG
  gratis.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, datetime
import logging
import math
import sqlite3
import time
from typing import Any, Iterator
from uuid import uuid4
from zoneinfo import ZoneInfo

from core.runtime.db import connect

logger = logging.getLogger(__name__)

DEFAULT_MONTHLY_ALLOWANCE_USD = 10.0
DEFAULT_TIMEZONE = "Europe/Copenhagen"
EARMARKED_SCOPE = "video"

# Dokumenterede provider-tilstande hvor det er verificeret at intet betalt forbrug
# fandt sted, så en reservation må frigives igen.
DOCUMENTED_UNBILLED_STATUSES: frozenset[str] = frozenset({
    "pre_call_aborted",
    "pre_call_failed",
    "rejected_4xx",
    "model_not_found",
    "failed_unbilled",
    "safety_blocked_unbilled",
    "cancelled_unbilled",
    "validation_failed",
})

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS video_budget_policy (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    monthly_allowance_usd REAL NOT NULL,
    timezone TEXT NOT NULL,
    accumulate_unused INTEGER NOT NULL DEFAULT 1,
    auto_topup_enabled INTEGER NOT NULL DEFAULT 0,
    start_month TEXT NOT NULL,
    max_seen_month TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS video_budget_grants (
    month_key TEXT PRIMARY KEY,
    amount_usd REAL NOT NULL,
    granted_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS video_budget_reservations (
    reservation_id TEXT PRIMARY KEY,
    idempotency_key TEXT UNIQUE,
    job_id TEXT NOT NULL,
    scope TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    funding_source TEXT NOT NULL,
    reserved_usd REAL NOT NULL,
    settled_usd REAL,
    released_usd REAL NOT NULL DEFAULT 0.0,
    status TEXT NOT NULL,
    pricing_basis TEXT NOT NULL,
    provider_status TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    run_id TEXT NOT NULL DEFAULT '',
    user_id TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    settled_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_video_budget_res_status
    ON video_budget_reservations(status);
CREATE INDEX IF NOT EXISTS idx_video_budget_res_job
    ON video_budget_reservations(job_id);
"""


def _round_usd(value: float) -> float:
    return round(float(value), 6)


def _utc_now(now: datetime | None = None) -> datetime:
    if now is None:
        return datetime.now(UTC)
    if now.tzinfo is None:
        return now.replace(tzinfo=UTC)
    return now.astimezone(UTC)


def _month_key_for(now: datetime | None = None, tz_name: str = DEFAULT_TIMEZONE) -> str:
    tz = ZoneInfo(tz_name or DEFAULT_TIMEZONE)
    local_dt = _utc_now(now).astimezone(tz)
    return f"{local_dt.year:04d}-{local_dt.month:02d}"


def _parse_month(month_key: str) -> tuple[int, int]:
    year_s, month_s = month_key.split("-", 1)
    y, m = int(year_s), int(month_s)
    if not (1 <= m <= 12):
        raise ValueError(f"Ugyldig måned: {month_key!r}")
    return y, m


def _next_month(month_key: str) -> str:
    y, m = _parse_month(month_key)
    if m == 12:
        return f"{y + 1:04d}-01"
    return f"{y:04d}-{m + 1:02d}"


def _month_range_exclusive_start(start_exclusive: str, end_inclusive: str) -> list[str]:
    """Alle måneder strengt efter ``start_exclusive`` til og med ``end_inclusive``."""
    cur = start_exclusive
    out: list[str] = []
    while cur < end_inclusive:
        cur = _next_month(cur)
        out.append(cur)
    return out


def _next_grant_iso(month_key: str, tz_name: str) -> str:
    nxt = _next_month(month_key)
    y, m = _parse_month(nxt)
    tz = ZoneInfo(tz_name or DEFAULT_TIMEZONE)
    return datetime(y, m, 1, 0, 0, 0, tzinfo=tz).isoformat()


def _ensure_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(_SCHEMA_SQL)


@contextmanager
def _immediate_tx() -> Iterator[sqlite3.Connection]:
    """Atomisk SQLite ``BEGIN IMMEDIATE``-transaktion med bounded retry på lås."""
    last_exc: Exception | None = None
    for attempt in range(8):
        with connect() as conn:
            # Sørg for at tabeller findes før vi åbner en eksplicit IMMEDIATE-lås.
            _ensure_schema(conn)
            prev_iso = conn.isolation_level
            try:
                if conn.in_transaction:
                    conn.commit()
                conn.isolation_level = None
                conn.execute("BEGIN IMMEDIATE")
            except sqlite3.OperationalError as exc:
                conn.isolation_level = prev_iso
                if "locked" in str(exc).lower() and attempt < 7:
                    last_exc = exc
                    time.sleep(0.02 * (attempt + 1))
                    continue
                raise
            try:
                yield conn
                conn.execute("COMMIT")
            except Exception:
                try:
                    conn.execute("ROLLBACK")
                except Exception:
                    logger.debug("video_budget: rollback fejlede", exc_info=True)
                raise
            finally:
                conn.isolation_level = prev_iso
            return
    if last_exc is not None:
        raise last_exc


def _sync_policy_and_grants(
    conn: sqlite3.Connection,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Initialisér policy hvis fraværende og bogfør eventuelle nye kalendermåneder.

    Skal kaldes inde i en ``BEGIN IMMEDIATE``-transaktion.
    - Ved første kørsel: kun indeværende måned tildeles (ingen fiktiv historik).
    - Ved efterfølgende måneder: hver måned mellem ``max_seen_month`` og
      ``current_month`` tildeles én gang (``INSERT OR IGNORE`` på PK).
    - Ved clock-skift bagud (``current_month < max_seen_month``): ingen ekstra
      tildeling og ``max_seen_month`` rulles ikke tilbage.
    """
    now_utc = _utc_now(now)
    now_iso = now_utc.isoformat()
    row = conn.execute("SELECT * FROM video_budget_policy WHERE id = 1").fetchone()
    if row is None:
        tz_name = DEFAULT_TIMEZONE
        month_key = _month_key_for(now_utc, tz_name)
        conn.execute(
            """
            INSERT INTO video_budget_policy (
                id, monthly_allowance_usd, timezone, accumulate_unused,
                auto_topup_enabled, start_month, max_seen_month, updated_at
            )
            VALUES (1, ?, ?, 1, 0, ?, ?, ?)
            """,
            (DEFAULT_MONTHLY_ALLOWANCE_USD, tz_name, month_key, month_key, now_iso),
        )
        conn.execute(
            """
            INSERT OR IGNORE INTO video_budget_grants (month_key, amount_usd, granted_at)
            VALUES (?, ?, ?)
            """,
            (month_key, DEFAULT_MONTHLY_ALLOWANCE_USD, now_iso),
        )
        row = conn.execute("SELECT * FROM video_budget_policy WHERE id = 1").fetchone()

    tz_name = str(row["timezone"] or DEFAULT_TIMEZONE)
    allowance = float(row["monthly_allowance_usd"])
    accumulate = bool(row["accumulate_unused"])
    max_seen = str(row["max_seen_month"])
    current_month = _month_key_for(now_utc, tz_name)

    if current_month > max_seen:
        # Sikr at hver forløbet måned tildeles nøjagtigt én gang.
        new_months = _month_range_exclusive_start(max_seen, current_month)
        if not accumulate:
            # Hvis ejer senere slår akkumulering fra, tildeles kun den nyeste måned.
            new_months = [current_month]
        for mk in new_months:
            conn.execute(
                """
                INSERT OR IGNORE INTO video_budget_grants (month_key, amount_usd, granted_at)
                VALUES (?, ?, ?)
                """,
                (mk, allowance, now_iso),
            )
        conn.execute(
            "UPDATE video_budget_policy SET max_seen_month = ?, updated_at = ? WHERE id = 1",
            (current_month, now_iso),
        )
        max_seen = current_month
    else:
        # Clock-skift bagud eller samme måned: sørg kun for at start-/max-måneden
        # har sin grant (idempotent, opretter aldrig dubletter).
        conn.execute(
            """
            INSERT OR IGNORE INTO video_budget_grants (month_key, amount_usd, granted_at)
            VALUES (?, ?, ?)
            """,
            (max_seen, allowance, now_iso),
        )

    return {
        "monthly_allowance_usd": _round_usd(allowance),
        "timezone": tz_name,
        "accumulate_unused": accumulate,
        "auto_topup_enabled": bool(row["auto_topup_enabled"]),
        "start_month": str(row["start_month"]),
        "max_seen_month": max_seen,
        "effective_month": max(current_month, max_seen),
        "clock_month": current_month,
        "clock_skew_backwards": current_month < max_seen,
        "updated_at": str(row["updated_at"]),
    }


def _compute_balances(
    conn: sqlite3.Connection,
    policy: dict[str, Any],
) -> dict[str, Any]:
    effective_month = policy["effective_month"]
    accumulate = bool(policy["accumulate_unused"])

    if accumulate:
        grant_rows = conn.execute(
            "SELECT month_key, amount_usd, granted_at FROM video_budget_grants ORDER BY month_key ASC"
        ).fetchall()
    else:
        grant_rows = conn.execute(
            """
            SELECT month_key, amount_usd, granted_at
            FROM video_budget_grants
            WHERE month_key = ?
            ORDER BY month_key ASC
            """,
            (effective_month,),
        ).fetchall()

    grants = [
        {
            "month_key": str(r["month_key"]),
            "amount_usd": _round_usd(float(r["amount_usd"])),
            "granted_at": str(r["granted_at"]),
        }
        for r in grant_rows
    ]
    total_granted = _round_usd(sum(g["amount_usd"] for g in grants))
    current_month_grant = _round_usd(
        sum(g["amount_usd"] for g in grants if g["month_key"] == effective_month)
    )
    prior_grants = _round_usd(total_granted - current_month_grant)

    # Kun reservationer der trækker på det øremærkede budget (ikke gratis/inkluderet kvote).
    settled_row = conn.execute(
        """
        SELECT COALESCE(SUM(settled_usd), 0.0) AS s
        FROM video_budget_reservations
        WHERE funding_source = 'earmarked_budget' AND status = 'settled'
        """
    ).fetchone()
    reserved_active_row = conn.execute(
        """
        SELECT COALESCE(SUM(reserved_usd), 0.0) AS r
        FROM video_budget_reservations
        WHERE funding_source = 'earmarked_budget' AND status = 'reserved'
        """
    ).fetchone()
    unknown_pending_row = conn.execute(
        """
        SELECT COALESCE(SUM(reserved_usd), 0.0) AS u
        FROM video_budget_reservations
        WHERE funding_source = 'earmarked_budget' AND status = 'unknown_pending'
        """
    ).fetchone()

    settled_usd = _round_usd(float(settled_row["s"] or 0.0))
    reserved_active_usd = _round_usd(float(reserved_active_row["r"] or 0.0))
    unknown_pending_usd = _round_usd(float(unknown_pending_row["u"] or 0.0))
    total_held_usd = _round_usd(reserved_active_usd + unknown_pending_usd)
    available_usd = _round_usd(max(0.0, total_granted - settled_usd - total_held_usd))

    # Overført saldo fra tidligere måneder: tidligere tildelinger minus forbrug bogført
    # i tidligere måneder (eller enkelt og gennemsigtigt: prior_grants når intet brugt før).
    carryover_usd = _round_usd(max(0.0, prior_grants - settled_usd)) if accumulate else 0.0

    return {
        "grants": grants,
        "current_month": effective_month,
        "current_month_grant_usd": current_month_grant,
        "carryover_usd": carryover_usd,
        "total_granted_usd": total_granted,
        "settled_usd": settled_usd,
        "reserved_usd": total_held_usd,
        "active_reserved_usd": reserved_active_usd,
        "unknown_pending_usd": unknown_pending_usd,
        "available_usd": available_usd,
        "next_grant_month": _next_month(effective_month),
        "next_grant_at": _next_grant_iso(effective_month, policy["timezone"]),
    }


def _row_to_reservation(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "reservation_id": str(row["reservation_id"]),
        "idempotency_key": str(row["idempotency_key"] or ""),
        "job_id": str(row["job_id"]),
        "scope": str(row["scope"]),
        "provider": str(row["provider"]),
        "model": str(row["model"]),
        "funding_source": str(row["funding_source"]),
        "reserved_usd": _round_usd(float(row["reserved_usd"])),
        "settled_usd": (
            _round_usd(float(row["settled_usd"])) if row["settled_usd"] is not None else None
        ),
        "released_usd": _round_usd(float(row["released_usd"] or 0.0)),
        "status": str(row["status"]),
        "pricing_basis": str(row["pricing_basis"]),
        "provider_status": str(row["provider_status"] or ""),
        "note": str(row["note"] or ""),
        "run_id": str(row["run_id"] or ""),
        "user_id": str(row["user_id"] or ""),
        "created_at": str(row["created_at"]),
        "updated_at": str(row["updated_at"]),
        "settled_at": str(row["settled_at"]) if row["settled_at"] else None,
    }


def get_video_budget_status(
    *,
    now: datetime | None = None,
    limit: int = 25,
) -> dict[str, Any]:
    """Returnér fuld videobudget-status (tildeling, overførsel, reserveret, disponibelt, lineage)."""
    with _immediate_tx() as conn:
        policy = _sync_policy_and_grants(conn, now=now)
        balances = _compute_balances(conn, policy)
        rows = conn.execute(
            """
            SELECT * FROM video_budget_reservations
            ORDER BY created_at DESC, rowid DESC
            LIMIT ?
            """,
            (max(1, min(int(limit), 200)),),
        ).fetchall()
        reservations = [_row_to_reservation(r) for r in rows]

    return {
        "status": "ok",
        "earmarked_scope": EARMARKED_SCOPE,
        "note": (
            "Intern månedlig udgiftsautorisation til video ($10 USD/md akkumulerende, "
            "ingen automatisk top-up, må ikke bruges til billeder)."
        ),
        **policy,
        **balances,
        "recent_reservations": reservations,
    }


def update_video_budget_policy(
    *,
    monthly_allowance_usd: float | None = None,
    timezone: str | None = None,
    accumulate_unused: bool | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Opdatér ejerens videobudget-politik. Slår aldrig automatisk top-up til."""
    if monthly_allowance_usd is not None:
        val = float(monthly_allowance_usd)
        if not math.isfinite(val) or val < 0.0:
            raise ValueError("monthly_allowance_usd skal være et endeligt tal >= 0")
    if timezone is not None:
        # Validér tidszone-navnet inden skrivning.
        ZoneInfo(str(timezone))

    now_utc = _utc_now(now)
    with _immediate_tx() as conn:
        policy = _sync_policy_and_grants(conn, now=now_utc)
        new_allowance = (
            _round_usd(float(monthly_allowance_usd))
            if monthly_allowance_usd is not None
            else policy["monthly_allowance_usd"]
        )
        new_tz = str(timezone) if timezone is not None else policy["timezone"]
        new_acc = (
            1 if bool(accumulate_unused) else 0
            if accumulate_unused is not None
            else (1 if policy["accumulate_unused"] else 0)
        )
        conn.execute(
            """
            UPDATE video_budget_policy
            SET monthly_allowance_usd = ?,
                timezone = ?,
                accumulate_unused = ?,
                auto_topup_enabled = 0,
                updated_at = ?
            WHERE id = 1
            """,
            (new_allowance, new_tz, new_acc, now_utc.isoformat()),
        )
    return get_video_budget_status(now=now_utc)


def reserve_video_budget(
    *,
    job_id: str,
    provider: str,
    model: str,
    estimated_max_usd: float | None,
    pricing_basis: str,
    idempotency_key: str,
    scope: str = EARMARKED_SCOPE,
    funding_source: str = "earmarked_budget",
    run_id: str = "",
    user_id: str = "",
    now: datetime | None = None,
) -> dict[str, Any]:
    """Atomisk reservation FØR betalt videokald.

    Returnerer altid et dict med ``allowed: bool``. Kaster ikke på policy-afslag.
    """
    norm_scope = str(scope or "").strip().lower()
    if norm_scope != EARMARKED_SCOPE:
        return {
            "allowed": False,
            "reason": "budget_scope_forbidden",
            "text": (
                f"Videobudgettet er øremærket til 'video' og må ikke bruges til "
                f"{norm_scope!r}. Betalt billedfallback kræver separat mandat."
            ),
        }

    norm_funding = str(funding_source or "earmarked_budget").strip().lower()
    if norm_funding not in ("earmarked_budget", "included_quota"):
        return {
            "allowed": False,
            "reason": "invalid_funding_source",
            "text": f"Ukendt funding_source: {norm_funding!r}",
        }

    if not str(idempotency_key or "").strip():
        return {
            "allowed": False,
            "reason": "missing_idempotency_key",
            "text": "idempotency_key er påkrævet for atomisk reservation.",
        }

    if norm_funding == "earmarked_budget":
        if estimated_max_usd is None:
            return {
                "allowed": False,
                "reason": "unknown_price_blocked",
                "text": (
                    "Ukendt maksimalpris for denne model/konfiguration. "
                    "Betalt kald blokeres — ukendt pris må aldrig antages gratis."
                ),
            }
        try:
            max_cost = float(estimated_max_usd)
        except (TypeError, ValueError):  # returneres som fejl/fallback til kalderen
            return {
                "allowed": False,
                "reason": "unknown_price_blocked",
                "text": "Ugyldig prisangivelse — betalt kald blokeres.",
            }
        if not math.isfinite(max_cost) or max_cost <= 0.0:
            return {
                "allowed": False,
                "reason": "unknown_price_blocked",
                "text": (
                    f"Konservativ maksimalpris skal være > 0 USD (fik {estimated_max_usd!r}). "
                    "Betalt kald blokeres."
                ),
            }
        max_cost = _round_usd(max_cost)
    else:
        max_cost = 0.0

    now_utc = _utc_now(now)
    now_iso = now_utc.isoformat()
    idem = str(idempotency_key).strip()

    with _immediate_tx() as conn:
        policy = _sync_policy_and_grants(conn, now=now_utc)
        existing = conn.execute(
            "SELECT * FROM video_budget_reservations WHERE idempotency_key = ?",
            (idem,),
        ).fetchone()
        if existing is not None:
            existing_dict = _row_to_reservation(existing)
            balances = _compute_balances(conn, policy)
            return {
                "allowed": True,
                "idempotent_replay": True,
                "reservation": existing_dict,
                "reservation_id": existing_dict["reservation_id"],
                "available_usd": balances["available_usd"],
            }

        balances = _compute_balances(conn, policy)
        if norm_funding == "earmarked_budget" and max_cost > balances["available_usd"] + 1e-9:
            return {
                "allowed": False,
                "reason": "insufficient_video_budget",
                "text": (
                    f"Utilstrækkeligt videobudget: kræver konservativ reservation på "
                    f"${max_cost:.4f}, men disponibelt er ${balances['available_usd']:.4f} "
                    f"(tildelt ${balances['total_granted_usd']:.2f}, "
                    f"afregnet ${balances['settled_usd']:.4f}, "
                    f"reserveret ${balances['reserved_usd']:.4f}). "
                    "Ingen automatisk top-up."
                ),
                "requested_usd": max_cost,
                "available_usd": balances["available_usd"],
                "total_granted_usd": balances["total_granted_usd"],
                "reserved_usd": balances["reserved_usd"],
                "settled_usd": balances["settled_usd"],
            }

        res_id = f"vbres-{uuid4().hex[:12]}"
        conn.execute(
            """
            INSERT INTO video_budget_reservations (
                reservation_id, idempotency_key, job_id, scope, provider, model,
                funding_source, reserved_usd, settled_usd, released_usd, status,
                pricing_basis, provider_status, note, run_id, user_id,
                created_at, updated_at, settled_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, 0.0, 'reserved', ?, 'pending', '', ?, ?, ?, ?, NULL)
            """,
            (
                res_id,
                idem,
                str(job_id),
                EARMARKED_SCOPE,
                str(provider),
                str(model),
                norm_funding,
                max_cost,
                str(pricing_basis or "unspecified"),
                str(run_id or ""),
                str(user_id or ""),
                now_iso,
                now_iso,
            ),
        )
        new_row = conn.execute(
            "SELECT * FROM video_budget_reservations WHERE reservation_id = ?",
            (res_id,),
        ).fetchone()
        after = _compute_balances(conn, policy)

    res_dict = _row_to_reservation(new_row)
    return {
        "allowed": True,
        "idempotent_replay": False,
        "reservation": res_dict,
        "reservation_id": res_id,
        "available_usd": after["available_usd"],
    }


def settle_video_reservation(
    reservation_id: str,
    *,
    actual_cost_usd: float,
    provider_status: str = "succeeded",
    note: str = "",
    now: datetime | None = None,
) -> dict[str, Any]:
    """Afregn verificeret forbrug på en aktiv/uafklaret reservation og frigiv evt. overskud."""
    cost = float(actual_cost_usd)
    if not math.isfinite(cost) or cost < 0.0:
        raise ValueError(f"actual_cost_usd skal være et endeligt tal >= 0 (fik {actual_cost_usd!r})")
    cost = _round_usd(cost)
    now_utc = _utc_now(now)
    now_iso = now_utc.isoformat()

    record_ledger_args: dict[str, Any] | None = None
    with _immediate_tx() as conn:
        row = conn.execute(
            "SELECT * FROM video_budget_reservations WHERE reservation_id = ?",
            (str(reservation_id),),
        ).fetchone()
        if row is None:
            return {"status": "error", "text": f"Ukendt reservation: {reservation_id}"}
        cur_status = str(row["status"])
        if cur_status == "settled":
            return {
                "status": "ok",
                "already_settled": True,
                "reservation": _row_to_reservation(row),
            }
        if cur_status == "released":
            return {
                "status": "error",
                "text": f"Reservation {reservation_id} er allerede frigivet og kan ikke afregnes.",
            }

        reserved = float(row["reserved_usd"])
        released = _round_usd(max(0.0, reserved - cost))
        conn.execute(
            """
            UPDATE video_budget_reservations
            SET settled_usd = ?,
                released_usd = ?,
                status = 'settled',
                provider_status = ?,
                note = ?,
                updated_at = ?,
                settled_at = ?
            WHERE reservation_id = ?
            """,
            (
                cost,
                released,
                str(provider_status or "succeeded"),
                str(note or ""),
                now_iso,
                now_iso,
                str(reservation_id),
            ),
        )
        updated = conn.execute(
            "SELECT * FROM video_budget_reservations WHERE reservation_id = ?",
            (str(reservation_id),),
        ).fetchone()
        if cost > 0.0:
            record_ledger_args = {
                "lane": "video",
                "provider": str(row["provider"]),
                "model": str(row["model"]),
                "cost_usd": cost,
                "run_id": str(row["run_id"] or ""),
                "user_id": str(row["user_id"] or ""),
            }

    if record_ledger_args is not None:
        try:
            from core.costing.ledger import record_cost
            record_cost(**record_ledger_args)
        except Exception as exc:
            logger.warning("video_budget: kunne ikke spejle forbrug til costs-ledger: %s", exc)

    return {
        "status": "ok",
        "already_settled": False,
        "reservation": _row_to_reservation(updated),
    }


def release_video_reservation(
    reservation_id: str,
    *,
    documented_unbilled: bool,
    provider_status: str,
    reason: str = "",
    now: datetime | None = None,
) -> dict[str, Any]:
    """Frigiv KUN ved dokumenteret ubetalt status; ellers hold i ``unknown_pending``.

    Regel fra mandatet: ukendt providerstatus eller timeout må ALDRIG antages gratis.
    """
    now_utc = _utc_now(now)
    now_iso = now_utc.isoformat()
    norm_pstatus = str(provider_status or "unknown").strip().lower()
    can_release = bool(documented_unbilled) and (norm_pstatus in DOCUMENTED_UNBILLED_STATUSES)

    with _immediate_tx() as conn:
        row = conn.execute(
            "SELECT * FROM video_budget_reservations WHERE reservation_id = ?",
            (str(reservation_id),),
        ).fetchone()
        if row is None:
            return {"status": "error", "text": f"Ukendt reservation: {reservation_id}"}
        cur_status = str(row["status"])
        if cur_status == "settled":
            return {
                "status": "error",
                "text": f"Reservation {reservation_id} er allerede afregnet og kan ikke frigives.",
            }
        if cur_status == "released":
            return {
                "status": "ok",
                "released": True,
                "reservation": _row_to_reservation(row),
            }

        reserved = float(row["reserved_usd"])
        if can_release:
            conn.execute(
                """
                UPDATE video_budget_reservations
                SET settled_usd = 0.0,
                    released_usd = ?,
                    status = 'released',
                    provider_status = ?,
                    note = ?,
                    updated_at = ?,
                    settled_at = ?
                WHERE reservation_id = ?
                """,
                (reserved, norm_pstatus, str(reason or ""), now_iso, now_iso, str(reservation_id)),
            )
        else:
            # Ukendt eller udokumenteret providerstatus: HOLD reservationen fast!
            hold_note = str(reason or "Ukendt providerstatus — reservation fastholdes indtil verifikation")
            conn.execute(
                """
                UPDATE video_budget_reservations
                SET status = 'unknown_pending',
                    provider_status = ?,
                    note = ?,
                    updated_at = ?
                WHERE reservation_id = ?
                """,
                (norm_pstatus, hold_note, now_iso, str(reservation_id)),
            )
        updated = conn.execute(
            "SELECT * FROM video_budget_reservations WHERE reservation_id = ?",
            (str(reservation_id),),
        ).fetchone()

    return {
        "status": "ok",
        "released": can_release,
        "held_unknown": not can_release,
        "reservation": _row_to_reservation(updated),
    }


def get_reservation(reservation_id: str) -> dict[str, Any] | None:
    """Slå én reservation op uden at ændre tilstand."""
    with connect() as conn:
        _ensure_schema(conn)
        row = conn.execute(
            "SELECT * FROM video_budget_reservations WHERE reservation_id = ?",
            (str(reservation_id),),
        ).fetchone()
    return _row_to_reservation(row) if row is not None else None
