"""Central agents-/council-surface (B3, 13. jul 2026) — gør de nye agent-/council-
observabilitets-data synlige (owner-only).

To surfaces, samme mønster som central_cost_surface:
  build_agents_surface  → costs-aggregat (lane in agent/council) + agent-dispatch-udfald
                          (status/nerve fra agents-cluster-trace) + recent results.
  build_council_surface → council-convocations/roller/event-vs-ondemand-split (læser
                          agents-cluster council_session/council_convene-events).

Datakilder (instrumenteret af tidligere tasks — vi re-instrumenterer IKKE):
  - costs-tabellen, rækker med lane in ('agent','council') (via record_cost).
  - agents-cluster trace-events (agent_result/agent_blocked/agent_error/council_session)
    læst fra central_trace-ring-bufferen (samme kilde som agents.agents_summary).

Self-safe: en DB/read-fejl må ALDRIG vælte surfacen — den returnerer et validt
skelet-dict. Serves via /central/agents + /central/council + `jc agents|council`.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from core.runtime.db import connect

_WINDOWS = {"today": None, "7d": 7}
_AGENT_LANES = ("agent", "council")
_TRACE_LIMIT = 1500  # hvor mange trace-records vi scanner for agents-cluster-signal


def _window_threshold(window: str) -> str:
    """ISO8601-tærskel (samme format som costs.created_at → lex-sammenlignelig).

    VIGTIGT: vi sammenligner mod Python-genereret isoformat (…T…+00:00), IKKE
    sqlite datetime('now',…) (mellemrum-format) som ville mis-sortere."""
    now = datetime.now(UTC)
    if window == "today":
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    else:
        start = now - timedelta(days=_WINDOWS.get(window) or 7)
    return start.isoformat()


def _agg_for_window(conn, window: str) -> dict:
    thr = _window_threshold(window)
    placeholders = ",".join("?" for _ in _AGENT_LANES)
    row = conn.execute(
        f"""SELECT COUNT(*) AS calls,
                   COALESCE(SUM(input_tokens),0) AS inp,
                   COALESCE(SUM(output_tokens),0) AS outp,
                   COALESCE(SUM(cost_usd),0.0) AS cost
            FROM costs
            WHERE created_at >= ? AND lane IN ({placeholders})""",
        [thr, *_AGENT_LANES],
    ).fetchone()
    return {
        "calls": int(row["calls"]),
        "input_tokens": int(row["inp"]),
        "output_tokens": int(row["outp"]),
        "cost_usd": round(float(row["cost"]), 4),
    }


def _lane_breakdown(conn, window: str) -> list[dict]:
    thr = _window_threshold(window)
    placeholders = ",".join("?" for _ in _AGENT_LANES)
    rows = conn.execute(
        f"""SELECT COALESCE(lane,'') AS lane, provider, model,
                   COUNT(*) AS calls,
                   COALESCE(SUM(input_tokens),0) AS inp,
                   COALESCE(SUM(output_tokens),0) AS outp,
                   COALESCE(SUM(cost_usd),0.0) AS cost
            FROM costs
            WHERE created_at >= ? AND lane IN ({placeholders})
            GROUP BY lane, provider, model
            ORDER BY cost DESC, calls DESC""",
        [thr, *_AGENT_LANES],
    ).fetchall()
    return [{
        "lane": str(r["lane"] or ""),
        "provider": str(r["provider"] or ""),
        "model": str(r["model"] or ""),
        "calls": int(r["calls"]),
        "input_tokens": int(r["inp"]),
        "output_tokens": int(r["outp"]),
        "cost_usd": round(float(r["cost"]), 4),
    } for r in rows]


def _agents_trace() -> list:
    """De seneste agents-cluster trace-records (nyeste sidst). Self-safe."""
    try:
        from core.services import central_trace
        return [r for r in central_trace.sink().recent(limit=_TRACE_LIMIT)
                if str(getattr(r, "cluster", "")) == "agents"]
    except Exception:
        return []


def _dispatch_signal(records: list) -> dict:
    """Per-status + recent fra agent_result/agent_blocked/agent_error-events."""
    by_status: dict[str, int] = {}
    recent: list[dict] = []
    total = 0
    for r in records:
        nerve = str(getattr(r, "nerve", ""))
        p = getattr(r, "payload", None) or {}
        if nerve == "agent_result":
            status = str(p.get("status") or "unknown")
        elif nerve == "agent_blocked":
            status = "blocked"
        elif nerve == "agent_error":
            status = "error"
        else:
            continue
        total += 1
        by_status[status] = by_status.get(status, 0) + 1
        recent.append({
            "agent_id": str(p.get("agent_id") or ""),
            "status": status,
            "role": str(p.get("role") or ""),
            "nerve": nerve,
            "tokens_in": int(p.get("tokens_in") or 0),
            "tokens_out": int(p.get("tokens_out") or 0),
            "cost_usd": round(float(p.get("cost_usd") or 0.0), 4),
            "duration_ms": int(p.get("duration_ms") or 0),
            "reason": str(p.get("reason") or "")[:120],
        })
    recent.reverse()  # nyeste først
    return {"total": total, "by_status": by_status, "recent": recent[:20]}


def _runtime_agents(conn, limit: int = 100) -> list[dict]:
    """Runtime-agenter fra agent_registry med aggregerede run-/tool-tal.

    Én hurtig samlet forespørgsel (~14ms for 100 rækker) i stedet for
    build_agent_runtime_surface's N+1-opslag (~740ms for 20 rækker).
    Aktive agenter sorteres først, derefter senest opdaterede.
    """
    cap = max(1, min(int(limit), 200))
    rows = conn.execute(
        """
        SELECT r.agent_id, r.role, r.kind, r.status, r.goal, r.tokens_burned,
               r.provider, r.model, r.updated_at,
               COALESCE(rc.run_count, 0) AS run_count,
               COALESCE(tc.tool_call_count, 0) AS tool_call_count
        FROM agent_registry r
        LEFT JOIN (SELECT agent_id, COUNT(*) AS run_count FROM agent_runs GROUP BY agent_id) rc
          ON rc.agent_id = r.agent_id
        LEFT JOIN (SELECT agent_id, COUNT(*) AS tool_call_count FROM agent_tool_calls GROUP BY agent_id) tc
          ON tc.agent_id = r.agent_id
        ORDER BY
          CASE WHEN r.status IN ('active', 'running', 'starting', 'queued', 'waiting', 'blocked')
               THEN 0 ELSE 1 END,
          r.updated_at DESC
        LIMIT ?
        """,
        (cap,),
    ).fetchall()
    return [
        {
            "agent_id": str(r["agent_id"] or ""),
            "role": str(r["role"] or ""),
            "kind": str(r["kind"] or ""),
            "status": str(r["status"] or ""),
            "goal": str(r["goal"] or "")[:200],
            "tokens_burned": int(r["tokens_burned"] or 0),
            "run_count": int(r["run_count"] or 0),
            "tool_call_count": int(r["tool_call_count"] or 0),
            "last_activity": str(r["updated_at"] or "") or None,
            "provider": str(r["provider"] or ""),
            "model": str(r["model"] or ""),
        }
        for r in rows
    ]


def build_agents_surface(*, window: str = "today", limit: int = 100) -> dict:
    """Agent-observabilitet til /central/agents + `jc agents` + Mission Control.

    window: hvilket vindue lane-breakdown vises for (today/7d). Totaler for begge
    vinduer returneres altid. ``roster`` er model-poolen (til `jc agents`);
    ``agents`` er de faktiske runtime-agenter fra ``agent_registry`` (til Desk MC).
    Self-safe — DB/read-fejl → skelet-dict med ``degraded=True``."""
    if window not in _WINDOWS:
        window = "today"
    windows: dict = {}
    breakdown: list = []
    agents_list: list[dict] = []
    degraded_err: str | None = None
    try:
        with connect() as conn:
            windows = {w: _agg_for_window(conn, w) for w in _WINDOWS}
            breakdown = _lane_breakdown(conn, window)
            try:
                agents_list = _runtime_agents(conn, limit=limit)
            except Exception as exc:
                agents_list = []
                degraded_err = type(exc).__name__
    except Exception as exc:
        windows = {w: {"calls": 0, "input_tokens": 0, "output_tokens": 0,
                       "cost_usd": 0.0} for w in _WINDOWS}
        breakdown = []
        agents_list = []
        degraded_err = type(exc).__name__
    try:
        dispatches = _dispatch_signal(_agents_trace())
    except Exception:
        dispatches = {"total": 0, "by_status": {}, "recent": []}
    roster = _roster()
    return {
        "windows": windows,
        "lane_breakdown": breakdown,
        "breakdown_window": window,
        "dispatches": {"total": dispatches["total"],
                       "by_status": dispatches["by_status"]},
        "recent": dispatches["recent"],
        "roster": roster,
        "agents": agents_list,
        "count": len(agents_list),
        "note": "costs lane in (agent,council); dispatch-status fra agents-cluster-trace.",
        "generated_at": datetime.now(UTC).isoformat(),
        **({"degraded": True, "error_type": degraded_err} if degraded_err else {}),
    }


def _roster() -> list[dict]:
    """Full model roster (every pool model as a row) fra core.services.agents.

    Self-safe: en roster-fejl må ALDRIG vælte /central/agents — falder tilbage til
    [] så den øvrige surface altid svarer. CLI'en konsumerer denne nøgle."""
    try:
        from core.services.agents import agents_summary
        roster = agents_summary().get("roster", [])
        return roster if isinstance(roster, list) else []
    except Exception:
        return []


def build_council_surface(*, window: str = "today") -> dict:
    """Council-observabilitet til /central/council + `jc council`.

    Læser agents-cluster council_session/council_convene-events: convocations,
    deadlocks, escalations, roller (recruited), event-vs-ondemand-split. Empty-safe
    (ingen council-data → zeros). Self-safe."""
    if window not in _WINDOWS:
        window = "today"
    convocations = deadlocks = escalations = 0
    roles: dict[str, int] = {}
    split = {"event": 0, "ondemand": 0}
    recent: list[dict] = []
    try:
        for r in _agents_trace():
            nerve = str(getattr(r, "nerve", ""))
            if nerve not in ("council_session", "council_convene"):
                continue
            p = getattr(r, "payload", None) or {}
            convocations += 1
            if p.get("deadlocked"):
                deadlocks += 1
            if p.get("escalated"):
                escalations += 1
            recruited = str(p.get("recruited") or "").strip()
            if recruited:
                roles[recruited] = roles.get(recruited, 0) + 1
            trigger = str(p.get("trigger") or "").strip().lower()
            if trigger in split:
                split[trigger] += 1
            elif trigger:
                split.setdefault(trigger, 0)
                split[trigger] += 1
            recent.append({
                "topic": str(p.get("topic") or "")[:80],
                "rounds": int(p.get("rounds") or 0),
                "deadlocked": bool(p.get("deadlocked")),
                "escalated": bool(p.get("escalated")),
                "recruited": recruited,
            })
    except Exception:
        pass
    recent.reverse()
    return {
        "convocations": convocations,
        "deadlocks": deadlocks,
        "escalations": escalations,
        "roles": roles,
        "split": split,
        "recent": recent[:20],
        "window": window,
        "note": "council_convene kan være tom indtil WS-C; håndteret empty-safe.",
        "generated_at": datetime.now(UTC).isoformat(),
    }


def build_recent_agent_work(limit: int = 20) -> dict:
    """De sidste subagent-koersler som arbejdskort — rolle, udfald, pris.

    Hvorfor ikke `dispatches.recent`: den bygger paa dispatch-nerven
    (`agent_result`/`agent_blocked`/`agent_error`), og den producerer nul.
    Maalt 6/9-2026: dispatches.total = 0, mens `agent_runs` havde 383 raekker
    (376 completed, 7 failed). Arbejdet SKETE — det blev bare aldrig vist.

    Rollen ligger i `agent_registry`, ikke paa koerslen, saa den slaas op og
    haeftes paa. Findes agenten ikke i registret, siges det aabent med et tomt
    rolle-felt fremfor at gaette en.
    """
    from core.runtime.db import connect
    from core.runtime.db_agent_runtime import list_agent_runs

    runs = list_agent_runs(limit=max(1, min(int(limit), 100)))
    if not runs:
        return {"runs": [], "antal": 0}

    roller: dict[str, dict[str, str]] = {}
    try:
        ids = sorted({str(r.get("agent_id") or "") for r in runs if r.get("agent_id")})
        if ids:
            with connect() as conn:
                pladser = ",".join("?" for _ in ids)
                for row in conn.execute(
                    f"SELECT agent_id, role, kind, goal FROM agent_registry "
                    f"WHERE agent_id IN ({pladser})",
                    tuple(ids),
                ).fetchall():
                    roller[str(row["agent_id"])] = {
                        "role": str(row["role"] or ""),
                        "kind": str(row["kind"] or ""),
                        "goal": str(row["goal"] or "")[:200],
                    }
    except Exception:  # pragma: no cover - registret maa ikke vaelte listen
        roller = {}

    kort = []
    for r in runs:
        aid = str(r.get("agent_id") or "")
        meta = roller.get(aid, {})
        kort.append({
            "run_id": str(r.get("run_id") or ""),
            "agent_id": aid,
            "role": meta.get("role", ""),
            "kind": meta.get("kind", ""),
            "goal": meta.get("goal", ""),
            "status": str(r.get("status") or ""),
            "execution_mode": str(r.get("execution_mode") or ""),
            "model": str(r.get("model") or ""),
            "input_summary": str(r.get("input_summary") or "")[:200],
            "output_summary": str(r.get("output_summary") or "")[:300],
            "started_at": str(r.get("started_at") or ""),
            "finished_at": str(r.get("finished_at") or ""),
            "tokens": int(r.get("input_tokens") or 0) + int(r.get("output_tokens") or 0),
            "cost_usd": round(float(r.get("cost_usd") or 0.0), 4),
        })
    return {"runs": kort, "antal": len(kort)}
