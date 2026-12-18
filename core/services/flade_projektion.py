"""Read-only operatør-/headless-projektion af flade-telemetrien.

Samler de tre aggregatorer (`flade_server_taeller.taelling/daekning` og
`flade_adoption.maal`) i ét svar uden at skrive noget. Ack-observationen
(`flade_ack_observation.retained_cohort_locked`) kræver et autoriseret
SQLite-snapshot og eksponeres bevidst IKKE her; projektionen siger det
eksplicit, så manglende ack aldrig læses som forbedring.
"""
from __future__ import annotations

from typing import Any


def _sikkert(navn: str, fn, *args) -> dict[str, Any]:
    try:
        return fn(*args)
    except Exception:  # noqa: BLE001 — en projektion må ikke vælte kalderen
        return {"status": "unavailable", "fejl": f"{navn} er ikke tilgængelig"}


def projektion(dage: int = 7) -> dict[str, Any]:
    from core.services import flade_adoption, flade_server_taeller

    return {
        "dage": max(1, int(dage or 7)),
        "taelling": _sikkert("taelling", flade_server_taeller.taelling, dage),
        "daekning": _sikkert("daekning", flade_server_taeller.daekning, dage),
        "adoption": _sikkert("adoption", flade_adoption.maal, dage),
        "ack_observation": {
            "status": "not_projected",
            "coverage": "none",
            "note": "kræver autoriseret snapshot; manglende ack tæller aldrig som succes",
        },
    }
