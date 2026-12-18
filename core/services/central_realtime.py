"""Real-time Central-surface til owner-vinduet i jarvis-desk (code mode).

Aggregerer Den Intelligente Centrals live-tilstand til ÉT snapshot som desk-panelet poller:
  Lag 1 (puls):   status-lys + dækning (nerver/clusters) + self-diagnose
  Lag 2 (feed):   de seneste nerve-fyringer (decide/observe) — det levende vindue
  Lag 3 (flag):   uløste incidents + åbne circuit-breakers + config-drift
  Lag 4 (læring): degraderende clusters + autonomi-dom + forslag-antal

ALT er read-only og self-safe — surfacen må ALDRIG kaste eller forstyrre runtime.
NB: central_trace er per-proces (ring-buffer); dette snapshot er jarvis-api-processens
syn (= den synlige lanes fyringer). Incidents/breakers/læring er DB/cross-proces-komplette.
"""
from __future__ import annotations

from typing import Any

_FEED_CAP = 80  # hvor mange records vi trækker pr. proces før fletning/limit


def _status_from(diag: dict, incidents: list, open_breakers: list, drift: dict,
                 degrading: list, anomaly_counts: dict | None = None,
                 processes: list | None = None,
                 incident_counts: dict | None = None) -> str:
    """🔴 red / 🟡 yellow / 🟢 green — værst-vinder. Inkluderer ALLE processers helbred
    (api + runtime): en åben breaker eller degradering i runtime-processen tæller lige
    så meget som i api-processen.

    Målt 4/10-2026: farven blev regnet på `incidents` — som kalderen henter med
    ``limit=40``. Er der flere end 40 uløste, falder en ægte fejl uden for vinduet,
    og Centralen kunne stå GRØN med en uløst ``error`` i DB'en. ``incident_counts``
    (talt i DB) er autoritativ når den findes; ellers bruges listen som før."""
    ac = anomaly_counts or {}
    procs = processes or []
    any_proc_breaker = any((p.get("open_breakers") or []) for p in procs)
    any_proc_degraded = any(p.get("degraded") for p in procs)
    ic = incident_counts or {}
    if ic:
        _severe = int(ic.get("severe") or 0)
        _errors = int(ic.get("errors") or 0)
        _fail_open = int(ic.get("fail_open") or 0)
    else:
        _severe = len([i for i in incidents if str(i.get("severity")) == "severe"])
        _errors = len([i for i in incidents
                       if str(i.get("severity")) in ("error", "severe")])
        _fail_open = len([i for i in incidents if str(i.get("kind")) == "fail_open"])
    if (open_breakers or any_proc_breaker or _severe or _fail_open
            or int(ac.get("critical") or 0) > 0):
        return "red"
    if (diag.get("degraded") or any_proc_degraded or _errors or degrading
            or (drift or {}).get("drift") or int(ac.get("high") or 0) > 0):
        return "yellow"
    return "green"


def runtime_liveness() -> dict[str, Any]:
    """Sandfærdig runtime-topologi + heartbeat-friskhed.

    Modvirker at Jarvis OPFINDER sine egne heartbeat- og central-tråde som døde
    systemd-services i sin status: de findes IKKE som units — de er tråde inde i
    jarvis-runtime (hvis unit-beskrivelse er 'runtime owner (heartbeat, schedulers,
    bridges)'). Kun jarvis-api og jarvis-runtime er systemd-units. Self-safe."""
    info: dict[str, Any] = {
        "systemd_services": ["jarvis-api", "jarvis-runtime"],
        "note": ("heartbeat, schedulers og bridges kører INDE i jarvis-runtime — "
                 "de er IKKE separate systemd-services. Rapportér dem aldrig som "
                 "'inactive services'; tjek heartbeat_alive i stedet."),
        "heartbeat_last_tick_age_seconds": None,
        "heartbeat_alive": None,
    }
    try:
        from datetime import datetime, UTC
        from core.runtime.db import connect
        with connect() as conn:
            row = conn.execute(
                "SELECT MAX(created_at) mx FROM events WHERE kind LIKE 'heartbeat.%'"
            ).fetchone()
        mx = (row["mx"] if row else None) or (row[0] if row else None)
        if mx:
            age = (datetime.now(UTC) - datetime.fromisoformat(str(mx))).total_seconds()
            info["heartbeat_last_tick_age_seconds"] = round(age, 1)
            info["heartbeat_alive"] = age < 300
    except Exception:
        pass
    return info


def realtime_snapshot(*, trace_limit: int = 24) -> dict[str, Any]:
    """Ét snapshot af Centralens live-tilstand. Self-safe (delvise data ved fejl)."""
    snap: dict[str, Any] = {
        "status": "green", "coverage": {}, "diagnose": {},
        "feed": [], "incidents": [], "open_breakers": [], "config_drift": None,
        "learning": {},
    }

    # ── Lag 1: puls ──────────────────────────────────────────────────────
    diag: dict[str, Any] = {}
    try:
        from core.services.central_core import central
        diag = central().self_diagnose()
    except Exception:
        diag = {"degraded": True, "decide_ok": False, "observe_ok": False,
                "open_breakers": [], "trace_records": 0}
    snap["diagnose"] = diag
    snap["open_breakers"] = list(diag.get("open_breakers") or [])
    try:
        from core.services import central_catalog as cc
        clusters = sorted(cc.clusters())
        snap["coverage"] = {
            "nerves": sum(len(list(cc.by_cluster(c))) for c in clusters),
            "clusters": len(clusters),
            "security_clusters": sum(1 for c in clusters if cc.is_security_cluster(c)),
            "trace_buffer": int(diag.get("trace_records") or 0),
        }
    except Exception:
        pass

    # ── Lag 2: feed (de seneste fyringer) — BÅDE denne proces OG de andre ─
    # central_trace er per-proces; vi fletter vores egen in-memory ring (friskest) med
    # de andre processers publicerede feeds (via central_xproc/shared_cache) → ét vindue
    # der fanger runtime-processens daemons/autonome runs lige så vel som api-lanen.
    try:
        from core.services import central_trace, central_xproc
        from core.services.central_catalog import is_security_cluster
        own_role = _safe(central_xproc.process_role) or "api"
        merged: list[dict[str, Any]] = []
        for r in central_trace.sink().recent(limit=_FEED_CAP):  # egen proces
            merged.append({
                "cluster": str(getattr(r, "cluster", "") or ""),
                "nerve": str(getattr(r, "nerve", "") or ""),
                "kind": str(getattr(r, "kind", "") or ""),       # decide|observe|error
                "decision": str(getattr(r, "decision", "") or ""),  # red|yellow|green|skip
                "reason": str(getattr(r, "reason", "") or "")[:120],
                "run_id": str(getattr(r, "run_id", "") or ""),
                "ts": float(getattr(r, "ts", 0.0) or 0.0),
                "process": own_role,
            })
        merged.extend(_safe(central_xproc.foreign_feeds, own_role) or [])  # andre processer
        # Balanceret fletning: api fyrer konstant (self_probe/endpoint_call) og ville ellers
        # sulte runtime-processens sparsomme daemon-fyringer ud af top-N. Giv hver proces en
        # garanteret andel, flet så efter tid → owner ser BEGGE lanes uanset volumen-forskel.
        feed = []
        for f in _balanced_feed(merged, trace_limit):
            f["security"] = bool(_safe(is_security_cluster, f.get("cluster") or ""))
            feed.append(f)
        snap["feed"] = feed
    except Exception:
        pass

    # ── Per-proces sundhed: ser owner BÅDE api- og runtime-processens Central-helbred ──
    try:
        from core.services import central_xproc
        snap["processes"] = central_xproc.all_health()
    except Exception:
        snap["processes"] = []

    # ── Lag 3: flag ──────────────────────────────────────────────────────
    incidents: list[dict[str, Any]] = []
    try:
        from core.runtime.db_central_incidents import list_central_incidents
        incidents = list_central_incidents(unresolved_only=True, limit=40)
        snap["incidents"] = [
            {"cluster": str(i.get("cluster") or ""), "nerve": str(i.get("nerve") or ""),
             "kind": str(i.get("kind") or ""), "severity": str(i.get("severity") or ""),
             "message": str(i.get("message") or "")[:200], "ts": str(i.get("ts") or "")}
            for i in incidents[:12]
        ]
    except Exception:
        pass
    # Sande tal (4/10-2026): listen ovenfor er KLIPPET til 12 for visning, så
    # `len()` af den svarer altid ≤12. Panelet viste derfor «12» uanset om der
    # stod 12 eller 240 åbne, og `unresolved_errors` blev talt i det klippede
    # vindue — så en ægte fejl uden for top-12 var usynlig, mens status-farven
    # (regnet på den fulde liste) var gul. Tal og farve modsagde hinanden.
    try:
        from core.runtime.db_central_incidents import count_open_incidents
        snap["incident_counts"] = count_open_incidents()
    except Exception:  # self-safe: kalderen falder tilbage til den klippede liste
        snap["incident_counts"] = {}
    # Config-drift: udled fra de PERSISTEREDE incidents (config_drift-cadence-produceren
    # skriver dem) — KALD IKKE observe_config_drift() live: dens port-probe blokerer ~10s
    # (connect-timeout mod port 80), og panelet poller hvert 2s → ville hænge endpointet.
    drift: dict[str, Any] = {}
    try:
        _drift_inc = next((i for i in incidents
                           if str(i.get("nerve")) == "config_drift"), None)
        if _drift_inc:
            drift = {"drift": True}
            snap["config_drift"] = {"message": str(_drift_inc.get("message") or "")[:120]}
    except Exception:
        pass

    # ── Lag 4: læring ────────────────────────────────────────────────────
    degrading: list[Any] = []
    try:
        from core.services import central_learning as cl
        inc = cl._load()
        degrading = cl.degrading(incidents=inc)
        autonomy = cl.assess_autonomy(incidents=inc)
        snap["learning"] = {
            "degrading": [{"target": f"{d['cluster']}/{d['nerve']}",
                           "rate_hr": d.get("recent_rate_hr")} for d in degrading[:5]],
            "autonomy": autonomy.get("verdict"),
            "autonomy_reason": autonomy.get("reason"),
            "proposals": len(cl.propose_adjustments(incidents=inc)),
            "root_causes": [{"target": f"{g['cluster']}/{g['nerve']}", "count": g["count"]}
                            for g in cl.root_causes(incidents=inc)[:4]],
        }
    except Exception:
        pass

    # ── Anomalier: de udefinerede fejl Centralen fangede (uden for de 113 nerver) ──
    try:
        from core.services.central_anomaly import anomaly_summary
        snap["anomalies"] = anomaly_summary(limit=6)
    except Exception:
        snap["anomalies"] = {"counts": {"total": 0}, "recent": []}
    # ── Kendte signaler: anomalier promoveret til routet/kendt status (§3.12) ──
    try:
        from core.runtime.db_anomalies import list_known_signals
        snap["known_signals"] = list_known_signals(limit=8)
    except Exception:
        snap["known_signals"] = []

    # ── Cluster-grid: grøn/gul/rød/idle pr. cluster (se når ét cluster brækker/går offline)
    try:
        snap["clusters"] = _cluster_grid(snap["feed"], incidents, snap["open_breakers"], degrading)
    except Exception:
        snap["clusters"] = []

    snap["runtime_liveness"] = runtime_liveness()
    snap["status"] = _status_from(diag, incidents, snap["open_breakers"], drift, degrading,
                                  snap.get("anomalies", {}).get("counts", {}),
                                  snap.get("processes", []),
                                  snap.get("incident_counts"))
    return snap


def _balanced_feed(records: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    """Flet feed-records på tværs af processer UDEN at en højvolumen-proces (api) sulter en
    lavvolumen-proces (runtime) ud. Hver proces får en garanteret kvote af sine NYESTE; resten
    fyldes op efter tid. Endeligt sorteret nyeste-først. Self-safe-agtig (ren funktion)."""
    by_proc: dict[str, list[dict[str, Any]]] = {}
    for r in records:
        by_proc.setdefault(str(r.get("process") or "?"), []).append(r)
    if not by_proc:
        return []
    for recs in by_proc.values():
        recs.sort(key=lambda f: f.get("ts") or 0.0, reverse=True)
    nproc = len(by_proc)
    quota = max(1, limit // nproc)  # garanteret andel pr. proces
    picked: list[dict[str, Any]] = []
    seen: set[int] = set()
    for recs in by_proc.values():           # først hver proces' kvote
        for r in recs[:quota]:
            picked.append(r); seen.add(id(r))
    # fyld resten op med de globalt nyeste der ikke allerede er valgt
    rest = sorted((r for r in records if id(r) not in seen),
                  key=lambda f: f.get("ts") or 0.0, reverse=True)
    for r in rest:
        if len(picked) >= limit:
            break
        picked.append(r)
    picked.sort(key=lambda f: f.get("ts") or 0.0, reverse=True)
    return picked[:limit]


def _cluster_grid(feed: list, incidents: list, open_breakers: list,
                  degrading: list) -> list[dict[str, Any]]:
    """Pr. cluster: grøn (fyrer), gul (fejl/degraderer), rød (breaker/severe/fail-open),
    idle (stille). Lader owner se ÉT cluster brække/gå offline med ét blik."""
    from core.services import central_catalog as cc
    from core.services.central_catalog import nerve_cluster
    clusters = sorted(cc.clusters())
    # breaker-nerver → deres cluster
    broken = {nerve_cluster(b) for b in open_breakers if nerve_cluster(b)}
    red_clusters: set = set(broken)
    yellow_clusters: set = set()
    for i in incidents:
        c = str(i.get("cluster") or "")
        if str(i.get("severity")) == "severe" or str(i.get("kind")) == "fail_open":
            red_clusters.add(c)
        elif str(i.get("severity")) in ("warning", "error"):
            yellow_clusters.add(c)
    for d in degrading:
        yellow_clusters.add(str(d.get("cluster") or ""))
    active = {str(f.get("cluster") or "") for f in feed}
    out = []
    for c in clusters:
        if c in red_clusters:
            st = "red"
        elif c in yellow_clusters:
            st = "yellow"
        elif c in active:
            st = "green"
        else:
            st = "idle"
        out.append({"cluster": c, "status": st,
                    "security": bool(_safe(cc.is_security_cluster, c))})
    # rød/gul først (så de mest kritiske er øverst i grid'et)
    _order = {"red": 0, "yellow": 1, "green": 2, "idle": 3}
    out.sort(key=lambda x: (_order.get(x["status"], 9), x["cluster"]))
    return out


def _safe(fn, *a):
    try:
        return fn(*a)
    except Exception:
        return None
