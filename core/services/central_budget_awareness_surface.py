"""Centralen-flade: budget-awareness-målepunkter (fase 4).

De ni målepunkter fase 1-specifikationen kræver synlige, samlet i én read-only
flade der udelukkende læser de eksisterende autoritative kilder:

* ``visible_prompt_rounds`` — modelrunder og runder pr. run
* ``execution_budget_ledger`` / ``_runs`` / ``_calls`` — kald, PTC-subkald,
  fejl, retries og budgetudtømning
* ``tool_concurrency`` + ``haarde_graenser`` — samtidighed og dens loft
* ``cache_telemetry`` — kontekstbesparelse (prefix-cache-hit)
* ``costs`` + ``visible_runs`` — pris og tid (rå input til pr. leverance)

Ingen nye tællere, ingen skrivning, ingen ny tabel. Kaster aldrig: et
manglende datasæt meldes som ``measurable: False`` med en årsag — ikke som nul.

``cost_per_verified_delivery`` er målbar når ``visible_runs.verified_delivery``
findes i skemaet (``core/services/verified_delivery.py``); ellers meldes
``measurable: False`` med de rå input (pris, run-antal, median-varighed).
"""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

#: De ni målepunkter — navnene er kontrakten fase 4-testen låser.
POINTS: tuple[str, ...] = (
    "model_rounds",
    "tool_calls",
    "ptc_subcalls",
    "concurrency",
    "cache_savings",
    "failures",
    "retries",
    "budget_depletion",
    "cost_per_verified_delivery",
)

#: Afregningsudfald der betyder «kaldet fejlede eller står uafklaret».
_FAILURE_STATES: tuple[str, ...] = (
    "error",
    "unknown_outcome",
    "partial",
    "rejected_before_execution",
    "approval_needed",
    "cancelled",
    "blocked",
)

#: Hvor mange timer tilbage fladen som standard måler over.
_DEFAULT_WINDOW_HOURS = 24


def _conn():
    """Læse-forbindelse med busy_timeout — uvicorn holder DB'en åben."""
    from core.runtime.db import connect

    conn = connect()
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def _window(hours: int) -> str:
    return f"-{max(1, int(hours))} hours"


def _model_rounds(conn, hours: int) -> dict[str, Any]:
    row = conn.execute(
        "SELECT COUNT(*), COUNT(DISTINCT run_id) FROM visible_prompt_rounds "
        "WHERE julianday(created_at) >= julianday('now', ?)",
        (_window(hours),),
    ).fetchone()
    rounds = int(row[0] or 0)
    runs = int(row[1] or 0)
    by_model = [
        {"provider": str(prov or ""), "model": str(model or ""), "rounds": int(n)}
        for prov, model, n in conn.execute(
            "SELECT provider, model, COUNT(*) FROM visible_prompt_rounds "
            "WHERE julianday(created_at) >= julianday('now', ?) "
            "GROUP BY provider, model ORDER BY COUNT(*) DESC LIMIT 10",
            (_window(hours),),
        ).fetchall()
    ]
    return {
        "rounds": rounds,
        "runs": runs,
        "rounds_per_run": round(rounds / runs, 2) if runs else None,
        "by_model": by_model,
    }


def _tool_calls(conn) -> dict[str, Any]:
    row = conn.execute(
        "SELECT COALESCE(SUM(bestilt),0), COALESCE(SUM(admitted),0), "
        "       COALESCE(SUM(reserved),0), COALESCE(SUM(dispatched),0), "
        "       COALESCE(SUM(settled),0), COALESCE(SUM(forsog),0), "
        "       COALESCE(SUM(forbrugt_ms),0) "
        "FROM execution_budget_ledger"
    ).fetchone()
    bestilt, admitted, reserved, dispatched, settled, forsog, forbrugt_ms = (
        int(row[0] or 0), int(row[1] or 0), int(row[2] or 0), int(row[3] or 0),
        int(row[4] or 0), int(row[5] or 0), float(row[6] or 0.0),
    )
    return {
        "bestilt": bestilt,
        "admitted": admitted,
        "reserved": reserved,
        "dispatched": dispatched,
        "settled": settled,
        "unresolved": max(0, dispatched - settled),
        "attempts": forsog,
        "spent_ms": round(forbrugt_ms, 1),
    }


def _ptc_subcalls(conn) -> dict[str, Any]:
    """Subkald identificeres som ``call_id`` = forældrekaldets id + ``-<seq>``.

    ``ptc_dispatch`` bygger id'et som ``f"{parent_call_id}-{next(seq)}"`` og
    åbner en DEDIKERET PTC-runde (``<run>:round:ptc``) — forældrekaldet
    (``run_code``) ligger i den normale runde. Derfor må joinet ikke kræve
    samme ``round_key``: målt 23/12-2026 gav det nul på 1.569 reelle subkald.
    """
    count = conn.execute(
        "SELECT COUNT(*) FROM execution_budget_calls c "
        "WHERE EXISTS ("
        "  SELECT 1 FROM execution_budget_calls p "
        "  WHERE p.run_id = c.run_id "
        "    AND p.call_id != c.call_id "
        "    AND c.call_id GLOB p.call_id || '-[0-9]*'"
        ")"
    ).fetchone()[0]
    return {"count": int(count or 0)}


def _concurrency() -> dict[str, Any]:
    out: dict[str, Any] = {"mode": "off", "max_concurrent": 0, "available": False}
    try:
        from core.services.tool_concurrency import concurrency_mode

        out["mode"] = str(concurrency_mode() or "off")
    except Exception as exc:  # noqa: BLE001 — fladen er rådgivning; en fejl må ikke vælte den
        logger.debug("budget-awareness: concurrency_mode fejlede: %s", exc)
    try:
        from core.services import execution_budget as eb

        g = eb.haarde_graenser()
        out["max_concurrent"] = int(g.max_concurrent or 0)
        out["available"] = not bool(g.utilgaengelig)
    except Exception as exc:  # noqa: BLE001 — fladen er rådgivning; en fejl må ikke vælte den
        logger.debug("budget-awareness: haarde_graenser fejlede: %s", exc)
    return out


def _cache_savings() -> dict[str, Any]:
    try:
        from core.services.cache_telemetry import build_cache_telemetry_surface

        surface = build_cache_telemetry_surface()
    except Exception as exc:  # noqa: BLE001 — fladen er rådgivning; en fejl må ikke vælte den
        logger.debug("budget-awareness: maalepunkt fejlede: %s", exc)
        return {"measurable": False, "reason": f"cache_telemetry utilgængelig ({type(exc).__name__})"}
    signals = surface.get("signals") or {}
    if not surface.get("active"):
        return {"measurable": False, "reason": str(surface.get("reason") or "ingen cache-telemetri")}
    return {
        "measurable": True,
        "hit_pct": signals.get("hit_pct"),
        "calls_read": int(signals.get("calls_read") or 0),
        "read_hours": signals.get("read_hours"),
        "hit_tokens": int(signals.get("hit_tokens") or 0),
        "miss_tokens": int(signals.get("miss_tokens") or 0),
    }


def _failures(conn) -> dict[str, Any]:
    rows = conn.execute(
        "SELECT outcome_state, COUNT(*) FROM execution_budget_calls "
        "WHERE outcome_state != '' GROUP BY outcome_state"
    ).fetchall()
    counts = {str(state or ""): int(n or 0) for state, n in rows}
    out: dict[str, Any] = {state: counts.get(state, 0) for state in _FAILURE_STATES}
    out["ok"] = counts.get("ok", 0)
    out["other"] = sum(n for state, n in counts.items() if state not in out)
    out["failed_total"] = sum(counts.get(state, 0) for state in _FAILURE_STATES)
    return out


def _retries(conn) -> dict[str, Any]:
    row = conn.execute(
        "SELECT COUNT(*), COALESCE(SUM(forsog),0) FROM execution_budget_calls "
        "WHERE forsog > 1"
    ).fetchone()
    total = conn.execute(
        "SELECT COALESCE(SUM(forsog),0), COUNT(*) FROM execution_budget_calls"
    ).fetchone()
    attempts = int(total[0] or 0)
    calls = int(total[1] or 0)
    return {
        "calls_with_retry": int(row[0] or 0),
        "retry_attempts": int(row[1] or 0),
        "extra_attempts": max(0, attempts - calls),
    }


def _budget_depletion(conn) -> dict[str, Any]:
    row = conn.execute(
        "SELECT COUNT(*), "
        "       SUM(CASE WHEN dispatched > settled THEN dispatched - settled ELSE 0 END) "
        "FROM execution_budget_runs"
    ).fetchone()
    runs = int(row[0] or 0)
    unresolved = int(row[1] or 0)
    at_limit = conn.execute(
        "SELECT COUNT(*) FROM execution_budget_runs "
        "WHERE (haard_loft > 0 AND dispatched >= haard_loft) "
        "   OR (adaptiv_loft > 0 AND dispatched >= adaptiv_loft) "
        "   OR (shared_loft > 0 AND dispatched >= shared_loft)"
    ).fetchone()[0]
    return {
        "runs": runs,
        "runs_at_limit": int(at_limit or 0),
        "unresolved_calls": unresolved,
    }


def _median(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return round(ordered[mid], 1)
    return round((ordered[mid - 1] + ordered[mid]) / 2.0, 1)


def _verified_marker_exists(conn) -> bool:
    """Markøren findes kun hvis begge kolonner faktisk er i skemaet."""
    cols = {row[1] for row in conn.execute("PRAGMA table_info(visible_runs)")}
    return {"verified_delivery", "verification_basis"} <= cols


def _cost_per_verified_delivery(conn, hours: int) -> dict[str, Any]:
    """Pris og tid pr. verificeret leverance (fase 5).

    Findes ``visible_runs.verified_delivery`` (se ``verified_delivery.py``), er
    tallet målbart: ``cost_usd_per_verified`` = ALT forbrug i vinduet / antal
    verificerede runs (ikke-verificerede runs' forbrug er netop prisen for at nå
    en leverance), og ``median_duration_ms_per_verified`` over de verificerede
    runs. Findes markøren ikke i skemaet, meldes ``measurable: False``.
    """
    cost = conn.execute(
        "SELECT COALESCE(SUM(cost_usd),0.0), COUNT(*) FROM costs "
        "WHERE julianday(created_at) >= julianday('now', ?)",
        (_window(hours),),
    ).fetchone()
    marker = _verified_marker_exists(conn)
    durations: list[float] = []
    verified_durations: list[float] = []
    try:
        from datetime import datetime

        sel = "verified_delivery" if marker else "0"
        rows = conn.execute(
            f"SELECT started_at, finished_at, {sel} FROM visible_runs "
            "WHERE status != 'running' AND started_at IS NOT NULL AND started_at != '' "
            "  AND julianday(finished_at) >= julianday('now', ?)",
            (_window(hours),),
        ).fetchall()
        for started, finished, verified in rows:
            try:
                a = datetime.fromisoformat(str(started).replace("Z", "+00:00"))
                b = datetime.fromisoformat(str(finished).replace("Z", "+00:00"))
                ms = (b - a).total_seconds() * 1000.0
                if ms >= 0:
                    durations.append(ms)
                    if int(verified or 0) == 1:
                        verified_durations.append(ms)
            except ValueError:
                logger.debug("budget-awareness: fejl slugt")
                continue
    except Exception as exc:  # noqa: BLE001 — fladen er rådgivning; en fejl må ikke vælte den
        logger.debug("budget-awareness: varighedsberegning fejlede: %s", exc)
    total_cost = round(float(cost[0] or 0.0), 4)
    out: dict[str, Any] = {
        "cost_usd": total_cost,
        "cost_rows": int(cost[1] or 0),
        "runs": len(durations),
        "median_duration_ms": _median(durations),
    }
    if not marker:
        out["measurable"] = False
        out["reason"] = "verified_delivery findes ikke paa visible_runs"
        return out
    n = len(verified_durations)
    out["measurable"] = True
    out["verified_runs"] = n
    out["cost_usd_per_verified"] = round(total_cost / n, 4) if n else None
    out["median_duration_ms_per_verified"] = _median(verified_durations)
    if not n:
        out["note"] = "ingen verificerede runs i vinduet — ingen pris pr. leverance"
    return out


def _safe(fn, *args: Any) -> dict[str, Any]:
    """Ét målepunkt der fejler må ikke skjule de øvrige."""
    try:
        return fn(*args)
    except Exception as exc:  # noqa: BLE001 — fladen er rådgivning; en fejl må ikke vælte den
        logger.debug("budget-awareness: maalepunkt fejlede: %s", exc)
        return {"measurable": False, "reason": f"{type(exc).__name__}"}


def build_budget_awareness_surface(*, window_hours: int = _DEFAULT_WINDOW_HOURS) -> dict[str, Any]:
    """De ni målepunkter som én read-only projektion. Kaster aldrig."""
    hours = max(1, int(window_hours or _DEFAULT_WINDOW_HOURS))
    points: dict[str, Any] = {}
    try:
        conn = _conn()
    except Exception as exc:  # noqa: BLE001 — fladen er rådgivning; en fejl må ikke vælte den
        logger.debug("budget-awareness: maalepunkt fejlede: %s", exc)
        return {
            "mode": "budget-awareness-v1",
            "active": False,
            "reason": f"DB utilgaengelig ({type(exc).__name__})",
            "points": {name: {"measurable": False, "reason": "DB utilgaengelig"} for name in POINTS},
        }
    try:
        points["model_rounds"] = _safe(_model_rounds, conn, hours)
        points["tool_calls"] = _safe(_tool_calls, conn)
        points["ptc_subcalls"] = _safe(_ptc_subcalls, conn)
        points["concurrency"] = _safe(_concurrency)
        points["cache_savings"] = _safe(_cache_savings)
        points["failures"] = _safe(_failures, conn)
        points["retries"] = _safe(_retries, conn)
        points["budget_depletion"] = _safe(_budget_depletion, conn)
        points["cost_per_verified_delivery"] = _safe(_cost_per_verified_delivery, conn, hours)
    finally:
        try:
            conn.close()
        except Exception:  # noqa: BLE001 — lukning af en læseforbindelse er best-effort
            pass

    enabled = False
    try:
        from core.services.execution_budget_projection import awareness_enabled

        enabled = bool(awareness_enabled())
    except Exception as exc:  # noqa: BLE001 — fladen er rådgivning; en fejl må ikke vælte den
        logger.debug("budget-awareness: flag-laesning fejlede: %s", exc)

    measured = [name for name in POINTS if points.get(name, {}).get("measurable", True) is not False]
    return {
        "mode": "budget-awareness-v1",
        "active": True,
        "flag": {"enabled": enabled, "key": "execution_budget_awareness_v1"},
        "window_hours": hours,
        "points": points,
        "measured": measured,
        "not_measurable": [name for name in POINTS if name not in measured],
    }


def _record_timeseries(surface: dict[str, Any]) -> None:
    """Skriv målepunkterne til Centralens tidsserie (cluster ``budget``)."""
    try:
        from core.services import central_timeseries as ts

        pts = surface.get("points") or {}
        mr = pts.get("model_rounds") or {}
        tc = pts.get("tool_calls") or {}
        ptc = pts.get("ptc_subcalls") or {}
        ret = pts.get("retries") or {}
        dep = pts.get("budget_depletion") or {}
        fail = pts.get("failures") or {}
        cs = pts.get("cache_savings") or {}
        ts.record("budget", "awareness_enabled", value=1.0 if (surface.get("flag") or {}).get("enabled") else 0.0)
        if mr.get("rounds_per_run") is not None:
            ts.record("budget", "rounds_per_run", value=float(mr["rounds_per_run"]))
        ts.record("budget", "tool_calls_dispatched", value=float(tc.get("dispatched") or 0))
        ts.record("budget", "ptc_subcalls", value=float(ptc.get("count") or 0))
        ts.record("budget", "retry_extra_attempts", value=float(ret.get("extra_attempts") or 0))
        ts.record("budget", "runs_at_limit", value=float(dep.get("runs_at_limit") or 0))
        ts.record("budget", "failed_calls", value=float(fail.get("failed_total") or 0))
        if cs.get("measurable") and cs.get("hit_pct") is not None:
            ts.record("budget", "cache_hit_pct", value=float(cs["hit_pct"]))
    except Exception as exc:  # noqa: BLE001 — telemetri maa aldrig vaelte kalderen
        logger.debug("budget-awareness: timeseries-record fejlede: %s", exc)


def _run_producer(**_: Any) -> dict[str, object]:
    """Cadence-producer: mål og læg målepunkterne i tidsserien."""
    surface = build_budget_awareness_surface()
    _record_timeseries(surface)
    return {
        "status": "ok" if surface.get("active") else "degraded",
        "points": len(surface.get("measured") or []),
    }


def register_budget_awareness_producer() -> None:
    """Registrér den ~5-min cadence-producer der fodrer tidsserien."""
    from core.services.internal_cadence import ProducerSpec, register_producer

    register_producer(ProducerSpec(
        name="budget_awareness",
        cooldown_minutes=5,
        visible_grace_minutes=0,
        run_fn=_run_producer,
    ))


__all__ = [
    "POINTS",
    "build_budget_awareness_surface",
    "register_budget_awareness_producer",
]
