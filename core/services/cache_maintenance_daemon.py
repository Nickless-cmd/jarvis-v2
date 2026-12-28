"""Cache maintenance daemon — periodic cleanup of expired web cache entries.

Runs every 6 hours (cadence-gated). Deletes expired rows from the SQLite
web_cache table (shared by web_search and web_scrape tools), reports stats.

Also logs cache composition so we can track growth over time.
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from functools import wraps
from threading import Lock

from core.eventbus.bus import event_bus

_log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

_CADENCE_HOURS = 6          # every 360 minutes
_LOG_THRESHOLD_ENTRIES = 20  # log cache composition if more than this many entries

# ---------------------------------------------------------------------------
# Module-level state
# ---------------------------------------------------------------------------

_last_tick_at: datetime | None = None
_last_result: dict[str, object] = {}
_tick_lock = Lock()


def _single_tick(tick: Callable[[], dict[str, object]]) -> Callable[[], dict[str, object]]:
    """Only one local caller can check cadence, run cleanup and publish its result."""
    @wraps(tick)
    def guarded() -> dict[str, object]:
        if not _tick_lock.acquire(blocking=False):
            return {"maintained": False, "reason": "already_running"}
        try:
            return tick()
        finally:
            _tick_lock.release()

    return guarded


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


@_single_tick
def tick_cache_maintenance_daemon() -> dict[str, object]:
    """Run cache cleanup if cadence elapsed. Returns stats dict."""
    global _last_tick_at, _last_result

    now = datetime.now(UTC)

    if _last_tick_at is not None:
        if (now - _last_tick_at) < timedelta(hours=_CADENCE_HOURS):
            return {"maintained": False, "reason": "cadence"}

    try:
        from core.runtime.db import connect, web_cache_cleanup

        with connect() as conn:
            # Count entries before cleanup
            count_before = conn.execute(
                "SELECT COUNT(*) AS cnt FROM web_cache"
            ).fetchone()["cnt"]

            expired_before = conn.execute(
                "SELECT COUNT(*) AS cnt FROM web_cache WHERE expires_at < ?",
                (now.isoformat(),),
            ).fetchone()["cnt"]

            # Run cleanup
            deleted = web_cache_cleanup(conn=conn)

            # Count after
            count_after = conn.execute(
                "SELECT COUNT(*) AS cnt FROM web_cache"
            ).fetchone()["cnt"]

            # Optional: log composition stats
            composition = {}
            if count_after >= _LOG_THRESHOLD_ENTRIES:
                rows = conn.execute(
                    """
                    SELECT ttl_policy, COUNT(*) AS cnt
                    FROM web_cache
                    GROUP BY ttl_policy
                    ORDER BY cnt DESC
                    """
                ).fetchall()
                composition = {r["ttl_policy"]: r["cnt"] for r in rows}

        # Events-table retention: bound the unbounded telemetry table (large table
        # → slower INSERTs → longer WAL write-lock holds → API latency spikes).
        # Batched + capped → gradual, never a long lock. Best-effort.
        events_pruned = 0
        telemetry_pruned: dict[str, object] = {}
        versioned_pruned: dict[str, object] = {}
        cadence_pruned: dict[str, int] = {}
        try:
            from core.services.events_retention import (
                prune_old_events, prune_telemetry_tables, prune_versioned_tables,
            )
            events_pruned = int(prune_old_events().get("deleted", 0) or 0)
            telemetry_pruned = prune_telemetry_tables()
            versioned_pruned = prune_versioned_tables()
        except Exception:
            pass

        # Expired scoped render evidence must not accumulate while idle.
        try:
            from core.services.flade_late_tickets import prune_expired as prune_render_tickets
            prune_render_tickets()
        except Exception as exc:
            _log.warning("render-ticket-oprydning fejlede: %s", type(exc).__name__)

        # Kadence-journalen havde en prune-funktion der KUN blev kaldt fra en
        # test. Målt 16/11-2026: 231.645 rækker og ~19.000/dag, nul
        # produktionskald — samme figur som `cheap_lane_route_decisions`, der
        # blev 45 % af databasen i september fordi ingen havde sat den på
        # listen. Den kobles her frem for på en egen liste, så den følger den
        # kørsel der allerede rydder op.
        try:
            from core.runtime.db_cadence_journal import prune_cadence_decisions
            cadence_pruned = prune_cadence_decisions()
        except Exception as exc:  # noqa: BLE001 — best-effort oprydning, men den skal ses
            _log.warning("kadence-oprydning fejlede: %s", exc)

        # State-fil-rotation: de operationelle JSON-filer i ~/.jarvis-v2/state
        # havde aldrig fået ryddet (målt 30-08: plan_proposals havde 400 poster
        # hvoraf ALLE var over 7 dage, ældste 125). Samme princip som
        # events-retention ovenfor — bare på filerne i stedet for tabellerne.
        state_files_pruned: dict[str, int] = {}
        orphan_uploads: dict[str, int] = {}
        try:
            from core.services.state_file_retention import (
                cleanup_orphan_uploads, prune_all_state_files,
            )
            state_files_pruned = prune_all_state_files()
            # Vedhæftninger for sessioner der hverken har række eller beskeder.
            # Målt 30-08: 151 filer / 87 MB i 12 døde mapper.
            orphan_uploads = cleanup_orphan_uploads()
        except Exception:
            pass

        # Vagten mod at politikken sakker bagud for skemaet. Oprydningen ovenfor
        # virker — men den er en håndskreven liste, og 27/9-2026 var
        # `cheap_lane_route_decisions` nået 2.381 MB på ni dage uden at stå på
        # den. En liste kan ikke selv opdage hvad der mangler på den, så her
        # spørges der den anden vej: hvad fylder, som ingen har taget stilling
        # til? Rapporteres, slettes aldrig af sig selv.
        uden_politik: list[dict[str, object]] = []
        try:
            from core.services.retention_coverage import (
                rapport, tabeller_uden_politik,
            )
            uden_politik = tabeller_uden_politik()
            linje = rapport(uden_politik)
            if linje:
                _log.info("cache_maintenance: %s", linje)
        except Exception as exc:
            _log.debug("retention_coverage fejlede: %s", exc)

        # Roterede logfiler. Skrivernes cron-jobs roterer, men INGEN slettede
        # bagefter: målt 27/9-2026 lå `cache_warmer.jsonl.1` (28 MB) og
        # `cache_warmer_cron.log.1` (19 MB) fra 13. september. Kun det roterede
        # røres — den aktive fil skrives der til hvert tiende minut.
        rotated_logs: dict[str, int] = {}
        try:
            from core.services.state_file_retention import prune_rotated_logs
            rotated_logs = prune_rotated_logs()
        except Exception as exc:
            _log.debug("prune_rotated_logs fejlede: %s", exc)

        # Tool-resultater på disk. `cleanup_old_results(7)` har ligget i
        # `tool_result_store` siden den blev skrevet — men dens ENESTE kalder
        # var `scripts/tool_result_cleanup.py`, som hverken et cron-job eller
        # en timer kører. Målt 27/9-2026: 18.630 filer, den ældste elleve dage
        # gammel — fire dage forbi sin egen politik. Bygget, aldrig tilsluttet.
        tool_results_pruned = 0
        try:
            from core.services.tool_result_store import cleanup_old_results
            tool_results_pruned = cleanup_old_results(max_age_days=7)
        except Exception as exc:
            _log.debug("cleanup_old_results fejlede: %s", exc)

        # Daemon-output-loggen. `daemon_output_log_cleanup` blev kaldt fra ÉN
        # heartbeat-gren, og den gren kunne aldrig fyres fordi den manglede i
        # whitelisten — saa oprydningen kørte i praksis aldrig. Da grenen blev
        # fjernet 17/11-2026 stod funktionen helt uden kalder, og loggen ville
        # vokse frit. Samme mønster som de tre poster ovenfor: bygget, men
        # aldrig tilsluttet noget der faktisk kører.
        daemon_log_pruned = 0
        try:
            from core.runtime.db import daemon_output_log_cleanup
            daemon_log_pruned = daemon_output_log_cleanup(max_age_days=7)
        except Exception as exc:
            _log.debug("daemon_output_log_cleanup fejlede: %s", exc)

        # Forældreløse balancer-slots: profiler der aldrig vælges (backup-mapper,
        # provider-navngivne profiler). Målt 01-09: 166 af 264 poster var inert
        # historik, så state-filen så dobbelt så stor ud som virkeligheden.
        orphan_slots = 0
        try:
            from core.services.cheap_lane_balancer import prune_orphan_slots
            orphan_slots = prune_orphan_slots()
        except Exception:
            pass

        # Log the actual checkpoint result. WAL file size alone is only a
        # high-water mark: SQLite can reuse a large file with few live frames.
        # TRUNCATE reclaims the allocated file when no reader blocks it.
        wal_checkpoint = checkpoint_wal()

        result = {
            "deleted": deleted,
            "count_before": count_before,
            "count_after": count_after,
            "expired_before": expired_before,
            "composition": composition,
            "events_pruned": events_pruned,
            "telemetry_pruned": telemetry_pruned,
            "versioned_pruned": versioned_pruned,
            "cadence_pruned": cadence_pruned,
            "state_files_pruned": state_files_pruned,
            "orphan_uploads": orphan_uploads,
            "orphan_slots": orphan_slots,
            "rotated_logs": rotated_logs,
            "tool_results_pruned": tool_results_pruned,
            "daemon_log_pruned": daemon_log_pruned,
            "uden_politik": uden_politik,
            "wal_checkpoint": wal_checkpoint,
        }
    except Exception as exc:
        result = {"maintained": False, "error": str(exc)[:200]}

    _last_tick_at = now
    _last_result = result

    if result.get("deleted", 0) > 0:
        try:
            event_bus.publish(
                "cache_maintenance.cleanup_completed",
                {
                    "deleted": result["deleted"],
                    "count_before": result["count_before"],
                    "count_after": result["count_after"],
                    "completed_at": now.isoformat(),
                },
            )
        except Exception:
            pass

    return {"maintained": True, **result}


def checkpoint_wal() -> dict[str, object]:
    """Checkpoint and record the actual SQLite result, including busy frames."""
    try:
        from core.runtime.db import connect
        with connect() as conn:
            # The pooled connection is reused. Do not spend its normal write
            # timeout waiting for readers, or change it for subsequent statements.
            previous = int(conn.execute("PRAGMA busy_timeout").fetchone()[0])
            try:
                conn.execute("PRAGMA busy_timeout = 0")
                row = conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
            finally:
                conn.execute(f"PRAGMA busy_timeout = {previous}")
        if row is None:
            _log.warning("WAL checkpoint returned no result")
            return {}
        result: dict[str, object] = {
            "busy": row[0], "wal_frames": row[1], "checkpointed": row[2],
        }
        _log.info("WAL checkpoint: busy=%s wal_frames=%s checkpointed=%s",
                  row[0], row[1], row[2])
        return result
    except Exception as exc:
        _log.warning("WAL checkpoint failed: %s", exc)
        return {"error": str(exc)[:120]}


def get_cache_maintenance_stats() -> dict[str, object]:
    return {
        "last_result": _last_result,
        "last_tick_at": _last_tick_at.isoformat() if _last_tick_at else "",
    }


def build_cache_maintenance_surface() -> dict[str, object]:
    return {
        "last_deleted": _last_result.get("deleted", 0),
        "count_before": _last_result.get("count_before", 0),
        "count_after": _last_result.get("count_after", 0),
        "last_tick_at": _last_tick_at.isoformat() if _last_tick_at else "",
    }
