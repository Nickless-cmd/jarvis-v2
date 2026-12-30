"""Continuity-v1 inkrement 5: periodiske målinger der ikke kommer som bus-events.

En måling er POSITIV evidens for at kilden blev observeret. Findes evidensen ikke, kommer der INGEN måling, og hullet
opstår som ``no_samples`` i dækningen (spec §3.1). Aldrig en opfundet måling for at holde en kilde grøn.

Bridge: evidensen er KLIENTENS EGET livstegn (pong/ping fra desk-broen), bevaret pr. forbindelse med en generation i
tilstedeværelses-snapshottet. At serveren kunne SENDE en ping, at et snapshot blev genudgivet, eller at registreringen er
tom eller blot genlæst, beviser intet og giver ingen måling. ``shared_cache.get`` kaster aldrig (mangler, udløbet og
læsefejl er alle ``None``), så en læsefejl kan heller ikke melde ``unavailable`` ærligt: den giver bare ingen måling.
"""
from __future__ import annotations

import hashlib
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

logger = logging.getLogger(__name__)

#: Et snapshot ældre end dette er ikke evidens for NU (samme TTL som bridge_presence selv).
BRIDGE_TTL_S = 300
#: Hvor gammelt et klient-livstegn må være. Serveren pinger hvert 25. s, Desk svarer og pinger selv hvert 25. s, og
#: en tavs forbindelse lukkes efter 70 s: et livstegn ældre end dette beviser ikke at forbindelsen lever nu.
ALIVE_MAX_AGE_S = 90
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
        """En rå observation hvis mindst én forbindelse har et FRISKT eget livstegn, ellers None. Kaster aldrig."""
        try:
            snapshots = self._reader()
        except Exception as exc:  # en læsefejl er ingen måling; hullet opstår af udeblivelsen, ikke af et gæt
            logger.warning("continuity: bridge-probe kunne ikke læse (%s)", exc)
            return None
        now = self._clock().astimezone(UTC).timestamp()
        alive: list[tuple[str, str, str, int, int]] = []  # (proces, ejer-hash, klient, generation, livstegn)
        snapshots_with_evidence = 0
        for snap in snapshots:
            if not isinstance(snap, dict) or not self._number_within(snap.get("ts"), now, BRIDGE_TTL_S):
                continue
            found = False
            for uid, entry in (snap.get("bridges") or {}).items():
                clients = entry.get("clients") if isinstance(entry, dict) else None
                for client_key, info in (clients or {}).items():
                    if not isinstance(info, dict) or not self._number_within(info.get("alive_at"), now, ALIVE_MAX_AGE_S):
                        continue
                    found = True
                    generation = info.get("generation")
                    alive.append((
                        str(snap.get("process") or "?"), _short_hash(str(uid)), str(client_key),
                        generation if isinstance(generation, int) and not isinstance(generation, bool) else 0,
                        int(info["alive_at"]),
                    ))
            snapshots_with_evidence += found
        if not alive:
            return None
        # Observationens tid er det NYESTE klient-livstegn (aldrig genlæsningsøjeblikket), og nøglen identificerer selve
        # livstegnene (proces, ejer-hash, klient, generation, tid): en genlæsning er en dublet, kun et nyt livstegn eller
        # en ny generation er en ny måling. Ejerens id indgår aldrig i klartekst.
        alive.sort()
        newest = max(entry[4] for entry in alive)
        return {
            "source": "bridge", "source_generation": 1,
            "dedupe_key": "sample:bridge:" + ",".join(f"{p}:{u}:{c}:{g}@{t}" for p, u, c, g, t in alive),
            "subject": "bridge", "kind": "bridge.sample",
            "occurred_at": datetime.fromtimestamp(newest, UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "fields": {"snapshots": str(snapshots_with_evidence), "alive_clients": str(len(alive))},
        }

    @staticmethod
    def _number_within(value: Any, now: float, max_age_s: float) -> bool:
        """Et rigtigt tal (ikke bool/tekst) hvis alder er mellem -MAX_FUTURE_S og max_age_s."""
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            return False
        return -MAX_FUTURE_S <= now - float(value) <= max_age_s


def _short_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]


#: Et snapshot må ikke ligge mere end dette ude i fremtiden (urforskydning); ellers er tidsstemplet ikke til at stole på.
MAX_FUTURE_S = 5
