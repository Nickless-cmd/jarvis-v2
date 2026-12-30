"""Continuity-v1 inkrement 5: Centralens oversigt som DATA (spec §9).

Ren, skrivebeskyttet sammenfatning for ét publikum: seneste vellykkede opdatering pr. kilde og dens alder,
dækningshuller, åbne løfter, projektionens revision, ventende levering, udeladte sektioner med årsag, om
lokalt svar er muligt og hvad der brugte tiden. Den læser kun gennem den autoriserede visning, så privat
indhold aldrig kommer med, og den tegner intet: visningen i Centralen er en senere, særskilt opgave.

Det der ikke er målt, står som umålt (``measured: False`` / ``missing``) og aldrig som nul.
"""
from __future__ import annotations

import math
from collections import Counter
from datetime import datetime
from typing import Any

from core.services.continuity_records import Audience, parse_utc
from core.services.continuity_store import ContinuityStore
from core.services.continuity_switches import Switches
from core.services.continuity_views import authorized_view_current


#: Hvor mange seneste episoder oversigten viser (tallene open/closed tæller dem alle).
EPISODE_LIMIT = 5


def percentile(values: list[float], p: float) -> float | None:
    """Nearest-rank. Tom liste er umålt (None), ikke 0."""
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, math.ceil(p / 100 * len(ordered)))
    return ordered[rank - 1]


def summarize_spans(reports: list[dict[str, Any]]) -> dict[str, Any]:
    """Hvad brugte tiden: pr. span p50/p95, den største, restandelen, og hvad der IKKE blev målt."""
    if not reports:
        return {"n": 0, "measured": False}
    by_span: dict[str, list[float]] = {}
    missing: Counter[str] = Counter()
    outcomes: Counter[str] = Counter()
    total = residual = 0.0
    for report in reports:
        for name, ms in (report.get("spans_ms") or {}).items():
            by_span.setdefault(name, []).append(ms)
        missing.update(report.get("missing") or [])
        outcomes[str(report.get("outcome", "unknown"))] += 1
        total += report.get("total_ms", 0)
        residual += report.get("residual_ms", 0)
    spans = {name: {"n": len(v), "p50": percentile(v, 50), "p95": percentile(v, 95)} for name, v in by_span.items()}
    largest = max(spans, key=lambda name: spans[name]["p50"]) if spans else None
    return {
        "n": len(reports), "measured": True, "spans": spans, "largest": largest,
        "residual_share": round(residual / total, 4) if total else None,
        "missing": dict(missing), "outcomes": dict(outcomes),
        "total_ms": {"p50": percentile([r.get("total_ms", 0) for r in reports], 50),
                     "p95": percentile([r.get("total_ms", 0) for r in reports], 95)},
    }


def _age_s(now: datetime, stamp: str) -> int:
    return max(0, int((now - parse_utc(stamp)).total_seconds()))


def centralen_overview(
    store: ContinuityStore, switches: Switches, audience: Audience, *, ingestor: Any = None,
    now: datetime, partition: str = "shared", turn_reports: list[dict[str, Any]] | None = None,
    runtime: dict[str, Any] | None = None,
) -> dict[str, Any]:
    view = authorized_view_current(store, partition, audience)
    current = view["status"] == "ok"
    handoff_on = switches.is_on("handoff")
    if not current:
        local = {"available": False, "reason": "no_current_state"}
    elif not switches.is_on("local_voice"):
        local = {"available": False, "reason": "flag_off"}
    else:
        local = {"available": True, "reason": ""}
    gaps = view["unknown_intervals"]
    episodes = view["episodes"]
    # Kilder der kun sender tilstandsskift (heartbeat, bridge) står aldrig i last_good; deres episoder skal ses.
    recent = sorted(episodes, key=lambda e: e["opened_at"], reverse=True)[:EPISODE_LIMIT]
    # En kilde med et hul men uden en eneste god opdatering (fx slukket) hører stadig til listen.
    names = sorted(set(view["last_good"]) | {g["source"] for g in gaps})
    sources = [
        {"source": name,
         "last_good": view["last_good"][name]["at"] if name in view["last_good"] else None,
         "age_s": _age_s(now, view["last_good"][name]["at"]) if name in view["last_good"] else None,
         "enabled": switches.source_enabled(name)}
        for name in names
    ]
    return {
        "status": view["status"],
        "revision": view["revision"],
        "age_s": _age_s(now, view["effective_at"]) if view["effective_at"] else None,
        "sources": sources,
        "coverage": {"gaps": len(gaps), "open": sum(1 for g in gaps if g.get("end") is None)},
        "episodes": {
            "open": sum(1 for e in episodes if e["closed_at"] is None),
            "closed": sum(1 for e in episodes if e["closed_at"] is not None),
            "recent": [{"subject": e["subject"], "opened_at": e["opened_at"], "closed_at": e["closed_at"]}
                       for e in recent],
        },
        "obligations": [
            {"ref": ob["obligation_id"], "execution": ob["facets"].get("execution"),
             "review": ob["facets"].get("review")}
            for ob in view["obligations"]
        ],
        "omitted": {"optional_groups": view["omitted_optional_groups"]},
        # En Ingestor i samme proces er den friskeste kilde; ellers jobbets hjerteslag (delt via lageret).
        # Hverken-eller er UMÅLT og aldrig «0 ventende». Et forældet hjerteslag mærkes forældet.
        "pending_delivery": (
            {"pending": ingestor.pending_count, "lost": ingestor.lost_count, "degraded": bool(ingestor.degraded)}
            if ingestor is not None else
            {"pending": runtime["pending"], "lost": runtime["lost"], "degraded": runtime["degraded"],
             "stale": runtime["stale"]} if runtime is not None else {"measured": False}),
        "runtime": runtime if runtime is not None else {"measured": False},
        "sections": {"handoff": {"on": handoff_on, "reason": "" if handoff_on else "flag_off"}},
        "local_response": local,
        "time": summarize_spans(turn_reports or []),
    }
