"""Inbox-adapter for `agent_completion`-vækninger (baggrundsbarn færdigt).

Authority udledes af den durabare `agent_registry`-række (ejer =
`owner_user_id`, ikke et gæt) og af at den konkrete `agent_runs`-række findes.
Scope er forælder-sessionen når den er ejerens, ellers ejerens silo.
"""
from __future__ import annotations

import json

from core.services import inbox_wake_common as common
from core.services.inbox_binding import SourceAuthority

SOURCE_KIND = "agent_completion"


def build_occurrence(agent_id: str) -> str:
    """`<agent>:<seneste run>` — kalderens og resolverens fælles forekomstnøgle."""
    run_id = ""
    try:
        from core.runtime.db_agent_runtime import list_agent_runs
        runs = list_agent_runs(agent_id=agent_id, limit=1)
        run_id = str((runs[0] if runs else {}).get("run_id") or "")
    except Exception:  # self-safe: intet run-opslag → "none", resolveren afviser
        run_id = ""
    return f"{agent_id}:{run_id or 'none'}"


def _parent_session(agent: dict) -> str:
    ctx = agent.get("context_json") or agent.get("context") or {}
    if isinstance(ctx, str):
        try:
            ctx = json.loads(ctx or "{}")
        except ValueError:
            ctx = {}
    return str((ctx or {}).get("parent_session_id") or "").strip()


def resolve_authority(source_id: str, occurrence_id: str) -> SourceAuthority | None:
    agent_id = str(source_id or "").strip()
    occ = str(occurrence_id or "").strip()
    if not agent_id or not occ.startswith(f"{agent_id}:"):
        return None
    run_id = occ[len(agent_id) + 1:]
    try:
        from core.runtime.db_agent_runtime import get_agent_registry_entry, get_agent_run
        agent = get_agent_registry_entry(agent_id)
        if not agent:
            return None
        if run_id != "none":
            run = get_agent_run(run_id)
            if not run or str(run.get("agent_id") or "") != agent_id:
                return None
    except Exception:  # self-safe: kilden kan ikke læses → ingen authority
        return None
    owner = common.binding.canonical_owner(str(agent.get("owner_user_id") or "").strip())
    if not owner or owner.startswith("__"):  # LEGACY_UNSCOPED er ikke evidens
        return None
    scope = common.scope_for(owner, _parent_session(agent))
    if scope is None:
        return None
    return common.authority(SOURCE_KIND, agent_id, occ, scope,
                            lineage=f"agent_completion:{agent_id}")


def wake_gate(auth: SourceAuthority) -> tuple[bool, str]:
    return common.wake_gate(SOURCE_KIND, auth)
