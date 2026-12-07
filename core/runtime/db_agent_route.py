"""Varig rute-proveniens for agenter (agent-contract-v1 D, spec 7.1).

Hvert modelvalg gemmes som en raekke pr. FORSOEG: ``attempt`` 1 er valget ved dispatch, hoejere tal er
failover til naeste kandidat, og ``attempt`` 0 (``route_source='refused'``) er en afvist dispatch eller
aktivering foer noget assignment blev oprettet. Raekken baerer ``route_source``, den autentificerede ejer,
hele kandidatgrundlaget, afvisningsaarsagerne og den estimerede omkostning, saa "hvorfor koerte agenten paa
den model" og "hvorfor blev dispatch afvist" kan besvares efter en genstart - ogsaa for en anden ejers agent.

Inde i en BEGIN IMMEDIATE bruges kun den medgivne conn (``connect()`` ruller en aaben transaktion tilbage).
"""
from __future__ import annotations

import json
import logging
import sqlite3
import uuid
from typing import Any

from core.runtime.db_agent_contract import _conn, _now_iso

logger = logging.getLogger(__name__)

REFUSED_SOURCE = "refused"
REFUSED_KEY_PREFIX = "refused-"
SOURCES = ("explicit", "agent_pool", "owner_deepseek_fallback", "cheap_lane_fallback", REFUSED_SOURCE)


def ensure_route_tables(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS agent_route_decisions (
            decision_id TEXT PRIMARY KEY,
            assignment_id TEXT NOT NULL,
            agent_id TEXT NOT NULL,
            owner_user_id TEXT NOT NULL,
            attempt INTEGER NOT NULL,
            route_source TEXT NOT NULL,
            provider TEXT NOT NULL,
            model TEXT NOT NULL,
            decision_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE (assignment_id, attempt)
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_agent_route_agent "
                 "ON agent_route_decisions(agent_id, created_at)")


def record_decision(*, assignment_id: str, agent_id: str, owner_user_id: str,
                    decision: dict[str, Any], attempt: int = 1,
                    conn: sqlite3.Connection | None = None) -> dict[str, Any]:
    source = str(decision.get("route_source") or "")
    if source not in SOURCES:
        raise ValueError(f"ukendt route_source {source!r}")
    own = conn is None
    c = conn or _conn()
    row = {"decision_id": f"rt-{uuid.uuid4().hex}", "assignment_id": assignment_id,
           "agent_id": agent_id, "owner_user_id": owner_user_id, "attempt": int(attempt),
           "route_source": source, "provider": str(decision.get("provider") or ""),
           "model": str(decision.get("model") or ""),
           "decision_json": json.dumps(decision, ensure_ascii=False, default=str),
           "created_at": _now_iso()}
    c.execute("INSERT INTO agent_route_decisions (decision_id, assignment_id, agent_id, owner_user_id, "
              "attempt, route_source, provider, model, decision_json, created_at) "
              "VALUES (:decision_id,:assignment_id,:agent_id,:owner_user_id,:attempt,:route_source,"
              ":provider,:model,:decision_json,:created_at)", row)
    if own:
        c.commit()
    return row


def _view(r: sqlite3.Row) -> dict[str, Any]:
    out = dict(r)
    try:
        out["decision"] = json.loads(out.pop("decision_json") or "{}")
    except ValueError:
        logger.warning("raekke %s har ulaeselig decision_json", out.get("decision_id"))
        out["decision"] = {}
    return out


def attempts_for_assignment(assignment_id: str) -> list[dict[str, Any]]:
    rows = _conn().execute("SELECT * FROM agent_route_decisions WHERE assignment_id=? "
                           "ORDER BY attempt", (assignment_id,)).fetchall()
    return [_view(r) for r in rows]


def latest_for_agent(agent_id: str) -> dict[str, Any] | None:
    """Det SENESTE forsoeg for agentens senest oprettede assignment (None for en legacy-agent)."""
    r = _conn().execute(
        "SELECT d.* FROM agent_route_decisions d JOIN agent_assignments a "
        "ON a.assignment_id = d.assignment_id WHERE d.agent_id=? "
        "ORDER BY a.created_at DESC, d.attempt DESC LIMIT 1", (agent_id,)).fetchone()
    return _view(r) if r else None


def record_refusal(
    *,
    owner_user_id: str,
    code: str,
    detail: str,
    stage: str,
    reasons: list[dict[str, Any]] | None = None,
    agent_id: str = "",
    requested_model: str = "",
    model_required: bool = False,
    role: str = "",
    context_mode: str = "",
    parent_agent_id: str = "",
    parent_run_id: str = "",
    route: dict[str, Any] | None = None,
    extra: dict[str, Any] | None = None,
    conn: sqlite3.Connection | None = None,
) -> dict[str, Any]:
    """Gem en afvist dispatch-/aktiveringsbeslutning i ``agent_route_decisions`` uden et assignment.

    Bruger en entydig forsoegsnoegle (``refused-<hex>``) som ``assignment_id`` og ``attempt=0``
    med ``route_source='refused'``, saa raekken overholder NOT NULL og UNIQUE(assignment_id, attempt),
    aldrig opretter et kunstigt assignment og aldrig forstyrrer ``latest_for_agent`` (som JOIN'er
    ``agent_assignments``).
    """
    dispatch_key = f"{REFUSED_KEY_PREFIX}{uuid.uuid4().hex[:16]}"
    chosen = route if isinstance(route, dict) else {}
    decision: dict[str, Any] = {
        "contract": "agent-route-v1",
        "route_source": REFUSED_SOURCE,
        "outcome": "refused",
        "code": str(code or ""),
        "detail": str(detail or ""),
        "stage": str(stage or ""),
        "provider": str(chosen.get("provider") or ""),
        "model": str(chosen.get("model") or ""),
        "requested_model": str(requested_model or ""),
        "hard": bool(model_required),
        "role": str(role or ""),
        "context_mode": str(context_mode or ""),
        "parent_agent_id": str(parent_agent_id or ""),
        "parent_run_id": str(parent_run_id or ""),
        "owner_user_id": str(owner_user_id or ""),
        "reasons": list(reasons or []),
    }
    if chosen:
        decision["attempted_route_source"] = str(chosen.get("route_source") or "")
        if chosen.get("candidates"):
            decision["candidates"] = chosen["candidates"]
        if chosen.get("rejected"):
            decision["rejected"] = chosen["rejected"]
    if extra:
        # (7/12-2026, review R12) Kontraktfelterne ovenfor må ikke kunne
        # overskrives: et ``extra`` med ``outcome``/``code``/``route_source`` ville
        # ellers stille et afslag som noget andet. Nye nøgler kommer stadig med.
        for noegle, vaerdi in extra.items():
            decision.setdefault(noegle, vaerdi)
    return record_decision(
        assignment_id=dispatch_key,
        agent_id=str(agent_id or ""),
        owner_user_id=str(owner_user_id or ""),
        decision=decision,
        attempt=0,
        conn=conn,
    )


def get_decision(decision_id: str) -> dict[str, Any] | None:
    """Slaa én rutebeslutning (accepteret eller afvist) op paa ``decision_id``."""
    r = _conn().execute(
        "SELECT * FROM agent_route_decisions WHERE decision_id=?", (decision_id,)
    ).fetchone()
    return _view(r) if r else None


def recent_refusals(
    *,
    owner_user_id: str = "",
    agent_id: str = "",
    code: str = "",
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Seneste afviste dispatch-/aktiveringsbeslutninger, nyeste foerst."""
    clauses = ["route_source = ?"]
    params: list[Any] = [REFUSED_SOURCE]
    if owner_user_id:
        clauses.append("owner_user_id = ?")
        params.append(owner_user_id)
    if agent_id:
        clauses.append("agent_id = ?")
        params.append(agent_id)
    if code:
        clauses.append("json_valid(decision_json) AND json_extract(decision_json, '$.code') = ?")
        params.append(code)
    sql = (
        f"SELECT * FROM agent_route_decisions WHERE {' AND '.join(clauses)} "
        "ORDER BY created_at DESC, rowid DESC LIMIT ?"
    )
    params.append(max(1, min(int(limit), 200)))
    rows = _conn().execute(sql, params).fetchall()
    return [_view(r) for r in rows]
