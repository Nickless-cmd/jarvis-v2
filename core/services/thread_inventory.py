"""Trådinventar: hvilke tråde lever i processen, grupperet på navn — read-only, ingen adfærdsændring.

Maalt 23/12-2026 paa CT105: `jarvis-runtime` har 98 traade lige efter start og 151 efter 31 min (api 64); 134 sidder i
futex (ledige pool-traade), 13 sover i loops. Ingen kode kaldte `threading.enumerate()`, saa HVILKE traade der vokser
kunne ikke ses. Dette sampler antal pr. gruppe til central_timeseries("system","traade").

Navngivning: `Thread-12 (loop)` -> `loop`, `ThreadPoolExecutor-3_7` -> `ThreadPoolExecutor-3`, `gate_2` -> `gate`.
Anonyme `Thread-N` (uden target) bliver `Thread-?`. Kun skalarer i meta (egress-sikkert); kaster aldrig.
"""
from __future__ import annotations

import re
import threading
from collections import Counter

_TOP = 12
_MED_TARGET = re.compile(r"^Thread-\d+ \((.+)\)$")
_ANONYM = re.compile(r"^Thread-\d+$")
_POOL = re.compile(r"^(.*?)[_-]\d+$")


def gruppe(navn: str) -> str:
    n = str(navn or "").strip()
    if not n:
        return "ukendt"
    m = _MED_TARGET.match(n)
    if m:
        return m.group(1)
    if _ANONYM.match(n):
        return "Thread-?"
    m = _POOL.match(n)
    return m.group(1) if m else n


def inventar(traade: list[threading.Thread] | None = None) -> dict[str, int]:
    """Antal levende tråde pr. gruppe, størst først."""
    ts = threading.enumerate() if traade is None else traade
    return dict(Counter(gruppe(t.name) for t in ts).most_common())


def run_thread_inventory_tick(*, trigger: str = "cadence", last_visible_at: str = "") -> dict[str, object]:
    """Cadence-producer: ét sample med totalen som skalar og de største grupper i meta. Self-safe."""
    try:
        inv = inventar()
    except Exception:  # selvsikker: en cadence-producer maa aldrig vaelte loopet; status "error" er svaret
        return {"status": "error"}
    total = sum(inv.values())
    meta: dict[str, object] = {"total": total, "grupper": len(inv)}
    for i, (navn, antal) in enumerate(list(inv.items())[:_TOP]):
        meta[f"top{i + 1}_navn"] = navn
        meta[f"top{i + 1}_antal"] = antal
    try:
        from core.services import central_timeseries
        central_timeseries.record("system", "traade", value=float(total), meta=meta)
    except Exception:  # telemetri maa aldrig vaelte cadence-loopet; fejlen vises som status "error"
        return {"status": "error", "total": total}
    return {"status": "ok", "total": total, "grupper": len(inv)}


def register_thread_inventory_producer() -> None:
    """Registrér som cadence-producer (~hvert 10. minut). Samme mekanisme som hardware_body."""
    from core.services.internal_cadence import ProducerSpec, register_producer
    register_producer(ProducerSpec(
        name="thread_inventory",
        cooldown_minutes=10,
        visible_grace_minutes=0,
        run_fn=run_thread_inventory_tick,
        priority=8,
    ))
