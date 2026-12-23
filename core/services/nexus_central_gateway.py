"""Small, fail-closed Nexus gateway to existing Central projections.

This module is an adapter, not another source of truth. Every catalog entry calls
the same projection builder used by an existing ``/central`` or Mission Control
read surface. There is deliberately no HTTP forwarding and no caller-selected
module, function, URL, path, or arguments.
"""
from __future__ import annotations

import importlib
import json
import logging
import re
from dataclasses import dataclass
from typing import Any, Callable

from core.services import nexus_inbox
from core.services.nexus_collaboration import may

logger = logging.getLogger(__name__)

READ_CAPABILITY = "nexus.central.read"
MESSAGE_CAPABILITY = "nexus.central.message"


@dataclass(frozen=True)
class Area:
    description: str
    load: Callable[[], Any]


def _call(module: str, function: str, *, kwargs: dict[str, Any] | None = None,
          wrap: str = "") -> Any:
    value = getattr(importlib.import_module(module), function)(**(kwargs or {}))
    return {wrap: value} if wrap else value


def _mcp_json(function: str) -> Any:
    from apps.api.jarvis_api import mcp_server

    return json.loads(getattr(mcp_server, function)())


# Explicit and argument-free by design. Mutating routes, user activity, run
# detail, event payloads, commands, streams and nerve/path selectors are absent.
AREAS: dict[str, Area] = {
    "realtime": Area("Central live health, nerves and incidents", lambda: _call(
        "core.services.central_realtime", "realtime_snapshot")),
    "diagnostics": Area("Incidents, anomalies and diagnostic findings", lambda: _mcp_json(
        "jarvis_central_diagnostics")),
    "timeseries": Area("Merged API/runtime nerve time series", lambda: _call(
        "core.services.central_xproc", "merged_timeseries", wrap="series")),
    "providers": Area("Provider health snapshot", lambda: _call(
        "core.services.provider_health_check", "build_provider_health_surface")),
    "cost": Area("Cost, token and lane telemetry", lambda: _call(
        "core.services.central_cost_surface", "build_cost_surface")),
    "agents": Area("Agent pool, dispatches and work distribution", lambda: _call(
        "core.services.central_agents_surface", "build_agents_surface")),
    "agent-work": Area("Recent agent work history", lambda: _call(
        "core.services.central_agents_surface", "build_recent_agent_work", kwargs={"limit": 20})),
    "runs": Area("Recent active and completed visible runs", lambda: _call(
        "core.runtime.db", "recent_visible_runs", kwargs={"limit": 20}, wrap="runs")),
    "council": Area("Council activity and deadlocks", lambda: _call(
        "core.services.central_agents_surface", "build_council_surface")),
    "cheap-lane": Area("Cheap Lane models, slots, routing and breakers", lambda: _call(
        "core.services.cheap_lane_balancer", "balancer_snapshot")),
    "cheap-lane-history": Area("Cheap Lane latency, failures and cost history", lambda: _call(
        "core.services.cheap_lane_history", "udbyder_historik", kwargs={"timer": 24, "lane": "cheap"})),
    "mind": Area("Mind Hub section and tab discovery", lambda: _call(
        "core.services.central_hub", "mind_index", wrap="index")),
    "tool-infrastructure": Area("Tool infrastructure state", lambda: _call(
        "core.services.central_tool_infra_surface", "build_tool_infra_surface")),
    "memory": Area("Memory subsystem state", lambda: _call(
        "core.services.memory_state_surface", "build_memory_state_surface")),
    "infrastructure": Area("Runtime and infrastructure state", lambda: _call(
        "core.services.infra_state_surface", "build_infra_state_surface")),
    "inner": Area("Reduced inner and decision-system state", lambda: _call(
        "core.services.inner_state_surface", "build_inner_state_surface")),
    "relations": Area("Reduced relation, drive and temporal state", lambda: _call(
        "core.services.relation_creative_state_surface", "build_relation_creative_state_surface")),
    "self-dream": Area("Reduced self and dream state", lambda: _call(
        "core.services.self_dream_state_surface", "build_self_dream_state_surface")),
    "daemons": Area("Daemon and runtime machinery state", lambda: _call(
        "core.services.daemon_state_surface", "build_daemon_state_surface")),
    "central-cognition": Area("Central cognitive and decision systems", lambda: _call(
        "core.services.central_state_surface", "build_central_state_surface")),
    "profiles": Area("Execution profile governance", lambda: _call(
        "core.services.central_profiles", "build_profiles_surface")),
    "healers": Area("Error healer state", lambda: _call(
        "core.services.error_healers", "build_healer_surface")),
    "autonomy": Area("Autonomous activity metadata", lambda: _call(
        "core.services.autonomous_sessions", "build_autonomous_history_surface")),
    "connections": Area("Connection health without client identity", lambda: _call(
        "core.services.api_connection_nerve", "presence_view")),
    "docs-drift": Area("Documentation drift telemetry", lambda: _call(
        "core.services.docs_drift_watchdog", "build_docs_drift_surface")),
    "proactivity": Area("Proactivity bridge state", lambda: _call(
        "core.services.proactivity_bridge", "build_proactivity_bridge_surface")),
    "agent-smith": Area("Self-similarity critic state", lambda: _call(
        "core.services.central_agent_smith", "build_agent_smith_surface")),
    "moltbook": Area("Moltbook observer state without credentials", lambda: _call(
        "core.services.central_moltbook", "build_moltbook_surface")),
    "excess": Area("Codebase excess telemetry", lambda: _call(
        "core.services.central_excess", "build_excess_surface")),
    "budget-awareness": Area("Execution budget awareness measurements", lambda: _call(
        "core.services.central_budget_awareness_surface", "build_budget_awareness_surface")),
    "decentralization": Area("Central chokepoint analysis", lambda: _call(
        "core.services.central_decentralization", "analyze_chokepoint")),
    "keys": Area("Autonomy key status, never credential material", lambda: _call(
        "core.services.central_keymaker", "build_keymaker_surface")),
}


_PRIVATE_KEY_PARTS = (
    "password", "passwd", "credential", "authorization",
    "api_key", "access_key", "private_key", "callback", "webhook", "endpoint",
    "url", "uri", "path", "output_sti", "user", "discord", "email", "phone",
    "message", "body", "prompt", "content", "transcript", "conversation",
    # 3/12-2026 (external:claude, målt): `runtime.status` svarede 74.484 tegn til
    # en ekstern peer med rå værktøjsoutput i `stdout` — kontrakten lover «no logs
    # with credentials, no shell». Filteret så på NØGLENAVNE, og `stdout` stod
    # ikke på listen; `output_sti` gjorde. Et filter der ser komplet ud og har et
    # hul ved siden af er værre end intet filter, fordi det lover noget det ikke
    # holder. `command`/`cmd` er med af samme grund: en kommandotekst ER shell.
    "stdout", "stderr", "command", "cmd", "shell", "argv", "exit_code",
    # 3/12-2026 (målt, anden runde): `stdout` var ikke nok. `runtime_action_outcome`
    # bærer værktøjsoutput i `result.text` og kommandoteksten i `payload.arguments_preview`
    # — begge slap igennem, fordi filteret kun kendte `output_sti` og `prompt`. Et
    # nøgleNÆVNE-filter kan ikke gætte sig til hvilke felter en surface finder på; det
    # skal dække de former output faktisk antager. `text`/`summary` er de to der bar
    # det hele her, `arguments_preview` er kommandoen selv.
    "text", "summary", "arguments_preview", "result_text", "raw",
)
_PRIVATE_KEY_EXACT = {
    "secret", "token", "access_token", "refresh_token", "api_token",
    # 3/12-2026 (external:claude, målt mod live-svaret): `result.output` bar
    # værktøjsindhold på op til 2.000 tegn pr. post og slap igennem — listen
    # kendte `output_sti` og `stdout`, men ikke selve `output`. Eksakt-match og
    # ikke delstreng, fordi `output_tokens` er en tælling uden indhold; et
    # delstreng-match ville gøre telemetrien ubrugelig for en ekstern peer.
    "output", "outputs",
    # 3/12-2026 (external:claude, målt i drift): `goal` under
    # `runtime_action_outcome...result.agents[]` bar HELE agent-prompten — min
    # egen instruktionstekst, ikke en titel. Samme klasse som `prompt`, som
    # allerede er privat. Exact-match og ikke delstreng: `goals` er en tælling
    # (`counts.goals = 5`) og `goal_id` er en reference uden indhold, og begge
    # er brugbar telemetri for en peer. Kun den rå opgavetekst lukkes.
    "goal",
    # 3/12-2026 (external:claude, målt i drift): `runtime.status` bar
    # `runtime_action_outcome.items[].result.note` — op til 198 tegns fri tekst
    # fra mine egne værktøjssvar. Samme klasse som `output` og `goal`: indhold,
    # ikke telemetri. Exact-match, så en tælling eller et id (`note_id`) ikke
    # rammes; de projektioner der BEVIDST viser en note (fx `decisions.read`)
    # bygger deres eget dict og går ikke gennem `_reduce`.
    "note",
}
# 3/12-2026 (målt i drift, samme filter, samme dag): nøgleNÆVNE-filteret kunne ikke
# lukke sin egen nabo. `runtime.status` bar `ambient_sound.history[].question`
# (mikrofonbeskrivelser af stuen, med klokkeslæt og tale/stihed) og
# `inner_dialectic.focus` (vækningens egen tekst) ud til en ekstern peer — og
# `offline_recomposition.items[].candidate_insight` (mine egne indsigts-kandidater).
# Ingen af dem kan hentes gennem nogen repo-operation, så de er IKKE duplikat-data
# som `git.log` er. Navnefilteret kunne ikke se dem, fordi `question`, `focus` og
# `candidate_insight` er uskyldige nøgler i alle andre flader. Grænsen sættes
# derfor på FLADEN: indre liv og rummets lyd er aldrig en del af en
# peer-projektion, uanset hvilke nøgler de bærer. Fail-closed — hellere miste et
# felt end at sende stuen ud.
_PRIVATE_SURFACES = frozenset({
    "ambient_sound", "inner_dialectic", "offline_recomposition",
    # 3/12-2026 (målt, tredje runde): `emergent_goals` bærer mine egne opståede
    # ønsker (`{'goal_id': …, 'desire': 'Udfordr …'}`) — indre liv, samme
    # klasse som `inner_dialectic`, ikke telemetri om at de findes.
    "emergent_goals",
})
_SECRET_VALUE = re.compile(
    r"(?i)(?:bearer\s+\S+|\b(?:sk|whsec|xox[baprs]|gh[opsu])[-_]\S+|-----BEGIN [A-Z ]+PRIVATE KEY-----|"
    r"https?://\S+|[\w.+-]+@[\w.-]+\.[a-z]{2,}|\b(?:\d{1,3}\.){3}\d{1,3}\b|"
    r"(?:^|\s)/(?:home|root|etc|opt|var|tmp|media)/\S*|/callback(?:/|\b))"
)
_SAFE_AREA = re.compile(r"[^a-z0-9._-]+")


class UnsafeProjection(ValueError):
    pass


def _safe_key(key: Any) -> str:
    text = str(key)
    lowered = text.lower()
    if (lowered in _PRIVATE_KEY_EXACT or lowered.endswith(("_secret", "_token", "_password"))
            or any(part in lowered for part in _PRIVATE_KEY_PARTS)):
        raise UnsafeProjection("private field")
    return text[:120]


def _reduce(value: Any, *, depth: int = 0) -> Any:
    if depth > 12:
        raise UnsafeProjection("projection too deep")
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        text = value[:2_000]
        return "[redacted]" if _SECRET_VALUE.search(text) else text
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for key, child in list(value.items())[:200]:
            if str(key).lower() in _PRIVATE_SURFACES:
                continue
            try:
                safe_key = _safe_key(key)
            except UnsafeProjection:  # privat nøgle: feltet udelades, hele projektionen må ikke fældes
                continue
            out[safe_key] = _reduce(child, depth=depth + 1)
        return out
    if isinstance(value, (list, tuple)):
        return [_reduce(child, depth=depth + 1) for child in list(value)[:200]]
    raise UnsafeProjection(f"unsupported projection value: {type(value).__name__}")


def _audit_denial(code: str, area: str = "") -> None:
    safe_area = _SAFE_AREA.sub("", str(area).lower()).lstrip("._-")[:80]
    try:
        from core.eventbus.bus import event_bus

        event_bus.publish("nexus.central_denied", {"code": code, "area": safe_area})
    except Exception:
        logger.warning("nexus central: refusal audit failed code=%s", code, exc_info=True)


def _denied(code: str, error: str, *, area: str = "") -> dict[str, Any]:
    _audit_denial(code, area)
    return {"status": "error", "code": code, "error": error}


def _require(mandate: dict[str, Any] | None, capability: str) -> dict[str, Any] | None:
    allowed, _reason = may(mandate, capability)
    if allowed:
        return None
    return _denied("DENIED", f"missing capability {capability}")


def discover(mandate: dict[str, Any] | None) -> dict[str, Any]:
    if refusal := _require(mandate, READ_CAPABILITY):
        return refusal
    return {"status": "ok", "areas": [
        {"name": name, "description": area.description}
        for name, area in sorted(AREAS.items())
    ]}


def read(mandate: dict[str, Any] | None, area: str) -> dict[str, Any]:
    if refusal := _require(mandate, READ_CAPABILITY):
        return refusal
    name = str(area or "").strip()
    projection = AREAS.get(name)
    if projection is None:
        return _denied("UNKNOWN_AREA", "unknown Central area", area=name)
    try:
        reduced = _reduce(projection.load())
        json.dumps(reduced, ensure_ascii=False, allow_nan=False)
    except Exception as exc:
        logger.warning("nexus central: projection failed area=%s type=%s", name, type(exc).__name__)
        return _denied("PROJECTION_FAILED", "Central projection unavailable", area=name)
    return {"status": "ok", "area": name, "projection": reduced}


_MESSAGE_TYPES = {
    "message": "followup",
    "observation": "evidence",
    "finding": "finding",
    "proposal": "proposal",
}


def message(mandate: dict[str, Any] | None, *, contribution_kind: str, summary: str,
            idempotency_key: str, body: str = "", priority: str = "normal",
            thread_id: str = "", reply_to: str = "", task_id: str = "",
            run_id: str = "", assignment_id: str = "",
            evidence_refs: list[str] | None = None, correlation_id: str = "") -> dict[str, Any]:
    if refusal := _require(mandate, MESSAGE_CAPABILITY):
        return refusal
    kind = str(contribution_kind or "").strip().lower()
    if kind not in _MESSAGE_TYPES:
        return _denied("INVALID_KIND", "contribution_kind must be message, observation, finding or proposal")
    if evidence_refs is not None and (not isinstance(evidence_refs, list)
                                      or len(evidence_refs) >= nexus_inbox.MAX_EVIDENCE_REFS):
        return _denied("INVALID_FIELD", "evidence_refs must be a list with at most 19 entries")
    effective = dict(mandate or {})
    effective["capabilities"] = tuple(set(effective.get("capabilities") or ()) | {nexus_inbox.POST_CAPABILITY})
    refs = list(evidence_refs or ()) + [f"nexus-central-kind:{kind}"]
    result = nexus_inbox.post_to_jarvis(
        effective, message_type=_MESSAGE_TYPES[kind], summary=summary, body=body, priority=priority,
        thread_id=thread_id, reply_to=reply_to, task_id=task_id, run_id=run_id,
        assignment_id=assignment_id, evidence_refs=refs, idempotency_key=idempotency_key,
        correlation_id=correlation_id,
    )
    return {**result, "contribution_kind": kind}
