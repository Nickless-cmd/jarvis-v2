"""Supervisor-adapter for `central`-kildetypen — dæmon-crash, timeout og manglende tick.

Dæmon-tick-fejl nåede Centralen gennem `daemon_health.note_error`, men aldrig
indbakken: ingen post, ingen ejer, ingen kvittering. Adapteren publicerer
gennem den verificerede `central_inbox_adapter.publish`-vej, så posten bor i
samme kilde som de andre central-poster og er idempotent pr. source_id.

To signaler, begge udledt af det der allerede findes:

- **manglende tick** — en enabled dæmon hvis `last_run_at` er over
  `effective_cadence_minutes × STALE_FAKTOR` (3 kadence-cyklusser) gammel.
- **tick-fejl** — et tick-resultat der bærer en fejl (`_tick_fejl`).

Ingen egen tilstand: dagens nøgle (`supervisor:<navn>:<dato>`) gør at samme
dæmon kun giver én post pr. dag, og `publish` afviser dubletter.
"""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

STALE_FAKTOR = 3.0


def _timer_siden(iso: str | None, now: datetime) -> float | None:
    """Timer siden et ISO-tidsstempel. None når det mangler eller er ulæseligt."""
    raw = str(iso or "").strip()
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:  # ulæseligt tidsstempel → None (ukendt), ikke 0 (friskt)
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return max((now - dt).total_seconds() / 3600.0, 0.0)


def stale_daemons(*, now: datetime | None = None) -> list[dict[str, Any]]:
    """Read-only: enabled dæmoner der har misset STALE_FAKTOR kadence-cyklusser.

    En dæmon uden registreret kørsel (`last_run_at` tom) er IKKE stale — vi ved
    ikke om den er ny eller død, og et gæt ville give falske alarmer.
    """
    from core.services.daemon_manager import get_all_daemon_states

    nu = now or datetime.now(UTC)
    ud: list[dict[str, Any]] = []
    for d in get_all_daemon_states():
        if not d.get("enabled"):
            continue
        kadence = d.get("effective_cadence_minutes") or d.get("default_cadence_minutes") or 0
        timer = _timer_siden(d.get("last_run_at"), nu)
        if not kadence or timer is None:
            continue
        graense = float(kadence) * STALE_FAKTOR / 60.0
        if timer > graense:
            ud.append({
                "name": str(d.get("name") or ""),
                "kadence_minutter": int(kadence),
                "timer_siden": round(timer, 2),
                "graense_timer": round(graense, 2),
            })
    return ud


def scan(*, now: datetime | None = None, owner: str = "",
         session_id: str = "") -> dict[str, Any]:
    """Publicér én post pr. stale dæmon pr. dag. Returnerer hvad der blev sendt."""
    from core.services import central_inbox_adapter as central

    nu = now or datetime.now(UTC)
    dato = nu.date().isoformat()
    publiceret: list[dict[str, Any]] = []
    for d in stale_daemons(now=nu):
        svar = central.publish(
            source_id=f"supervisor:{d['name']}:{dato}",
            text=(f"Dæmonen {d['name']} har ikke kørt i {d['timer_siden']} t "
                  f"(kadence {d['kadence_minutter']} min, grænse {d['graense_timer']} t)."),
            owner=owner, session_id=session_id, importance="high",
        )
        publiceret.append({"daemon": d["name"], "status": svar.get("status"),
                           "source_id": f"supervisor:{d['name']}:{dato}"})
    return {"status": "ok", "dato": dato, "publiceret": publiceret}


def report_failure(daemon: str, error: Any, *, now: datetime | None = None,
                   owner: str = "", session_id: str = "") -> dict[str, Any]:
    """Publicér en dæmon-fejl (crash/timeout) i indbakken — én post pr. dag."""
    from core.services import central_inbox_adapter as central

    navn = str(daemon or "").strip()
    if not navn:
        return {"status": "rejected", "grund": "mangler_felter"}
    nu = now or datetime.now(UTC)
    dato = nu.date().isoformat()
    return central.publish(
        source_id=f"supervisor:fejl:{navn}:{dato}",
        text=f"Dæmonen {navn} fejlede: {str(error)[:400]}",
        owner=owner, session_id=session_id, importance="high",
    )
