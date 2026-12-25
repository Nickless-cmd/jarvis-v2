"""Fælles ur for runtime — med en eval-isoleret simuleret tid.

Simuleret tid er KUN aktiv når evalueringsmiljøet eksplicit markerer sig med
``JARVIS_EVAL_MODE=hermetic`` SAMMEN med ``JARVIS_SIMULATED_NOW`` (ISO) eller
``JARVIS_SIMULATED_NOW_FILE`` (fil med ISO-tid, læst pr. kald så en sekventiel
A/B kan skifte tiden pr. besked).

Uden begge er ``now_utc()`` identisk med ``datetime.now(timezone.utc)``:
produktionsadfærden er uændret, og en glemt env-variabel kan ikke flytte uret.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone

EVAL_MODE_ENV = "JARVIS_EVAL_MODE"
EVAL_MODE_HERMETIC = "hermetic"
SIMULATED_NOW_ENV = "JARVIS_SIMULATED_NOW"
SIMULATED_NOW_FILE_ENV = "JARVIS_SIMULATED_NOW_FILE"


def simulated_now() -> datetime | None:
    """Den simulerede tid, eller ``None`` uden for det hermetiske evalueringsmiljø."""
    if os.environ.get(EVAL_MODE_ENV, "").strip() != EVAL_MODE_HERMETIC:
        return None
    raw = os.environ.get(SIMULATED_NOW_ENV, "").strip()
    fil = os.environ.get(SIMULATED_NOW_FILE_ENV, "").strip()
    if not raw and fil:
        try:
            with open(fil, encoding="utf-8") as fh:
                raw = fh.read().strip()
        except OSError:  # filen findes ikke/er ulæselig — ingen simuleret tid, væggens ur gælder
            raw = ""
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:  # ugyldig ISO-tid — behandles som ingen simuleret tid
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def now_utc() -> datetime:
    """Nu i UTC — simuleret i det hermetiske evalueringsmiljø, ellers væggens ur."""
    sim = simulated_now()
    return sim if sim is not None else datetime.now(timezone.utc)
