"""Fælles ur for runtime — med en eval-isoleret simuleret tid.

Simuleret tid er KUN aktiv når evalueringsmiljøet eksplicit markerer sig med
``JARVIS_EVAL_MODE=hermetic`` SAMMEN med ``JARVIS_SIMULATED_NOW`` (ISO) eller
``JARVIS_SIMULATED_NOW_FILE`` (fil med ISO-tid, læst pr. kald så en sekventiel
A/B kan skifte tiden pr. besked).

Uden begge er ``now_utc()`` identisk med ``datetime.now(timezone.utc)``:
produktionsadfærden er uændret, og en glemt env-variabel kan ikke flytte uret.

I hermetisk eval-mode er simuleret tid PÅKRÆVET: mangler den, eller kan den ikke
læses/parses, kaster ``simulated_now()`` en ``SimulatedTimeError`` i stedet for at
falde tilbage til væggens ur. En evaluering uden korrekt tid er ugyldig, og en
tavs fallback ville gøre den umulig at skelne fra en gyldig kørsel.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone

EVAL_MODE_ENV = "JARVIS_EVAL_MODE"
EVAL_MODE_HERMETIC = "hermetic"
SIMULATED_NOW_ENV = "JARVIS_SIMULATED_NOW"
SIMULATED_NOW_FILE_ENV = "JARVIS_SIMULATED_NOW_FILE"


class SimulatedTimeError(RuntimeError):
    """Hermetisk eval-mode uden gyldig simuleret tid — evalueringen skal stoppe."""


def _parse_iso(raw: str) -> datetime:
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise SimulatedTimeError(f"hermetic eval: ugyldig ISO-tid {raw!r}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def simulated_now() -> datetime | None:
    """Den simulerede tid, eller ``None`` uden for det hermetiske evalueringsmiljø.

    I hermetisk eval-mode kaster den hvis tiden mangler eller er ugyldig — ingen
    tavs fallback til væggens ur.
    """
    if os.environ.get(EVAL_MODE_ENV, "").strip() != EVAL_MODE_HERMETIC:
        return None
    raw = os.environ.get(SIMULATED_NOW_ENV, "").strip()
    fil = os.environ.get(SIMULATED_NOW_FILE_ENV, "").strip()
    if not raw and fil:
        try:
            with open(fil, encoding="utf-8") as fh:
                raw = fh.read().strip()
        except OSError as exc:  # hermetic: ulæselig tidsfil er en fejl, ikke «ingen tid»
            raise SimulatedTimeError(
                f"hermetic eval: kan ikke læse simuleret tid fra {fil}: {exc}"
            ) from exc
    if not raw:
        raise SimulatedTimeError(
            "hermetic eval: JARVIS_SIMULATED_NOW eller JARVIS_SIMULATED_NOW_FILE mangler"
        )
    return _parse_iso(raw)


def now_utc() -> datetime:
    """Nu i UTC — simuleret i det hermetiske evalueringsmiljø, ellers væggens ur."""
    sim = simulated_now()
    return sim if sim is not None else datetime.now(timezone.utc)
