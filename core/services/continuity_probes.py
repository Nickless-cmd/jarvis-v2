"""Continuity-v1 inkrement 5: periodiske målinger der ikke kommer som bus-events.

En måling er POSITIV evidens for at kilden blev observeret. Findes evidensen ikke, kommer der INGEN måling, og hullet
opstår som ``no_samples`` i dækningen (spec §3.1). Aldrig en opfundet måling for at holde en kilde grøn.

Bridge: bro-tilstedeværelsen genudgives kun ved register/unregister/dispatch og udløber efter 300 s, og
``shared_cache.get`` kaster aldrig (mangler, udløbet og læsefejl er alle ``None``). En læsefejl kan derfor ikke skelnes
fra «ingen snapshot», og en probe kan ikke melde ``unavailable`` ærligt. Et FRISKT snapshot er derimod evidens for at
en proces lever og rapporterer, så kun det giver en måling.
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

logger = logging.getLogger(__name__)

#: Et snapshot ældre end dette er ikke evidens for NU (samme TTL som bridge_presence selv).
BRIDGE_TTL_S = 300
_ROLES = ("api", "runtime")
_PREFIX = "bridge:presence:"


# ── heartbeat: fristen udledes af schedulerens egen plan ─────────────────────

#: Schedulerens egen standard (se heartbeat_scheduler.assess_liveness) når planen ikke kan læses.
HEARTBEAT_DEFAULT_MINUTES = 15
#: Tolerance oven på planens interval: et tick har varighed, og en måling er først til stede når det er AFSLUTTET.
HEARTBEAT_TOLERANCE_S = 120


def read_heartbeat_plan() -> dict[str, Any] | None:
    """Schedulerens plan (enabled, kill_switch, interval_minutes), eller None hvis den ikke kan læses."""
    from core.services.heartbeat_runtime import _cheap_heartbeat_schedule_state

    state = _cheap_heartbeat_schedule_state("default")
    return state if isinstance(state, dict) else None


def heartbeat_expected_interval_s(plan: dict[str, Any] | None) -> int | None:
    """Forventet tid mellem AFSLUTTEDE ticks, eller None når der med vilje ikke forventes noget (pause/kill switch).

    Hul-grænsen er to udeblevne forventede ticks (``STALE_FACTOR`` i projektionen). Planen læses hvert tick, så en
    konfigurationsændring slår igennem. Kan planen ikke læses, bruges schedulerens egen standard; det er bedre end
    at lade en død heartbeat ligne en kilde uden forventning."""
    fallback = HEARTBEAT_DEFAULT_MINUTES * 60 + HEARTBEAT_TOLERANCE_S
    if plan is None:
        return fallback
    if not plan.get("enabled") or plan.get("kill_switch") != "enabled":
        return None  # planlagt pause: ingen forventning, altså intet falsk hul
    minutes = plan.get("interval_minutes")
    if isinstance(minutes, bool) or not isinstance(minutes, int) or minutes <= 0:
        return fallback
    return minutes * 60 + HEARTBEAT_TOLERANCE_S


def read_presence_snapshots() -> list[Any]:
    """Rå tilstedeværelses-snapshots fra begge processer. Mangler/udløbet/fejl er ``None`` (cachen kaster aldrig)."""
    from core.services import shared_cache

    return [shared_cache.get(_PREFIX + role) for role in _ROLES]


class BridgePresenceProbe:
    def __init__(self, reader: Callable[[], list[Any]] = read_presence_snapshots, *,
                 clock: Callable[[], datetime]) -> None:
        self._reader = reader
        self._clock = clock

    def sample(self) -> dict[str, Any] | None:
        """En rå observation hvis der findes et frisk snapshot, ellers None. Kaster aldrig."""
        try:
            snapshots = self._reader()
        except Exception as exc:  # en læsefejl er ingen måling; hullet opstår af udeblivelsen, ikke af et gæt
            logger.warning("continuity: bridge-probe kunne ikke læse (%s)", exc)
            return None
        now = self._clock().astimezone(UTC)
        fresh = [s for s in snapshots if isinstance(s, dict) and self._fresh(s, now)]
        if not fresh:
            return None
        bridges = sum(len(s.get("bridges") or {}) for s in fresh)
        # Observationens tid er snapshottenes EGEN tid, aldrig det øjeblik vi genlæste dem: ellers kan ét snapshot flytte
        # last_good i op til 300 s og forlænge hul-tærsklen. Nøglen identificerer selve snapshottene (proces + tid), så
        # en genlæsning er en dublet og kun en genudgivelse (ny tid) er en ny måling.
        stamps = sorted((str(s.get("process") or "?"), int(s["ts"])) for s in fresh)
        newest = max(ts for _, ts in stamps)
        return {
            "source": "bridge", "source_generation": 1,
            "dedupe_key": "sample:bridge:" + ",".join(f"{proc}@{ts}" for proc, ts in stamps),
            "subject": "bridge", "kind": "bridge.sample",
            "occurred_at": datetime.fromtimestamp(newest, UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "fields": {"snapshots": str(len(fresh)), "bridges": str(bridges)},
        }

    @staticmethod
    def _fresh(snapshot: dict[str, Any], now: datetime) -> bool:
        ts = snapshot.get("ts")
        if not isinstance(ts, (int, float)) or isinstance(ts, bool):
            return False
        age = now.timestamp() - float(ts)
        return -MAX_FUTURE_S <= age <= BRIDGE_TTL_S


#: Et snapshot må ikke ligge mere end dette ude i fremtiden (urforskydning); ellers er tidsstemplet ikke til at stole på.
MAX_FUTURE_S = 5
