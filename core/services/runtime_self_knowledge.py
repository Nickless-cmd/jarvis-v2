"""Runtime self-knowledge — a bounded map of what Jarvis can do, what
influences him, what is gated, and what is structurally given.

This service reads from existing runtime surfaces and composes a single
self-knowledge map.  It does not create new state — it reads and classifies
what already exists.

Categories:
1. active_capabilities — things Jarvis can actively use right now
2. approval_gated — things that exist but require user/approval
3. passive_inner_forces — things that influence Jarvis but are not tools
4. structural_constraints — things that are part of his nature/boundaries
5. unavailable_or_inactive — things in the system but currently off

Design constraints:
- Read-only composition from existing surfaces
- No canonical identity mutation
- No fake consciousness claims
- Bounded output suitable for prompt inclusion
"""
from __future__ import annotations

from functools import cache

from core.identity.workspace_bootstrap import workspace_memory_paths

from core.services.frame_timing import knowledge_step as _measure
from core.services import cheap_lane_timing
from core.services.runtime_surface_cache import runtime_surface_cache


def _brain_input():
    with _measure("build_private_brain_context"):
        from core.services.session_distillation import build_private_brain_context
        return build_private_brain_context(limit=4)


def _capabilities_input():
    with _measure("load_workspace_capabilities"):
        from core.tools.workspace_capabilities import load_workspace_capabilities
        return load_workspace_capabilities()


def build_runtime_self_knowledge_map(
    *, heartbeat_state: dict[str, object] | None = None
) -> dict[str, object]:
    """Build a bounded self-knowledge map from existing runtime surfaces.

    Returns a dict with five categories and a compact prompt-ready summary.
    """
    # One consistent read per map. These two local callables never leave this
    # invocation. A failed read is retried by the next consumer as before.
    brain = cache(_brain_input)
    capabilities = cache(_capabilities_input)
    with runtime_surface_cache():
        with _measure("active_capabilities", group=True):
            active = _build_active_capabilities(heartbeat_state=heartbeat_state, read_brain=brain)
        with _measure("approval_gated", group=True):
            gated = _build_approval_gated(read_caps=capabilities)
        with _measure("passive_inner_forces", group=True):
            inner = _build_passive_inner_forces(read_brain=brain)
        with _measure("structural_constraints", group=True):
            constraints = _build_structural_constraints()
        with _measure("unavailable_or_inactive", group=True):
            inactive = _build_unavailable_or_inactive(read_caps=capabilities)

    # Compact prompt-ready summary
    with _measure("summary", group=True):
        summary_parts = []
        if active["items"]:
            summary_parts.append(f"{len(active['items'])} active capabilities")
        if gated["items"]:
            summary_parts.append(f"{len(gated['items'])} approval-gated")
        if inner["items"]:
            summary_parts.append(f"{len(inner['items'])} passive inner forces")
        if inactive["items"]:
            summary_parts.append(f"{len(inactive['items'])} currently unavailable")

        return {
            "active_capabilities": active,
            "approval_gated": gated,
            "passive_inner_forces": inner,
            "structural_constraints": constraints,
            "unavailable_or_inactive": inactive,
            "summary": {
                "overview": " | ".join(summary_parts) if summary_parts else "No runtime self-knowledge available.",
                "active_count": len(active["items"]),
                "gated_count": len(gated["items"]),
                "inner_force_count": len(inner["items"]),
                "constraint_count": len(constraints["items"]),
                "inactive_count": len(inactive["items"]),
            },
        }


# ---------------------------------------------------------------------------
# Category builders
# ---------------------------------------------------------------------------


def _build_active_capabilities(
    *, heartbeat_state: dict[str, object] | None = None, read_brain=_brain_input,
) -> dict[str, object]:
    """Things Jarvis can actively use right now."""
    items: list[dict[str, str]] = []

    # Visible lane
    try:
        with _measure("visible_execution_readiness"):
            from core.services.visible_model import visible_execution_readiness
            vis = visible_execution_readiness()
        status = str(vis.get("provider_status") or "unknown")
        items.append({
            "id": "visible-chat-lane",
            "label": "Visible chat lane",
            "status": status,
            "mutability": "usable",
            "detail": f"provider={vis.get('provider')} model={vis.get('model')}",
        })
    except Exception:
        pass

    # Heartbeat
    try:
        hb_state = heartbeat_state or {}
        if not hb_state:
            with _measure("get_heartbeat_runtime_state"):
                from core.runtime.db import get_heartbeat_runtime_state
                hb_state = get_heartbeat_runtime_state() or {}
        enabled = bool(hb_state.get("enabled"))
        items.append({
            "id": "heartbeat-runtime",
            "label": "Heartbeat runtime",
            "status": "enabled" if enabled else "disabled",
            "mutability": "usable",
            "detail": f"schedule={hb_state.get('schedule_state', 'unknown')}",
        })
    except Exception:
        pass

    # Private brain / distillation
    try:
        brain = read_brain()
        if brain.get("active"):
            items.append({
                "id": "private-brain-continuity",
                "label": "Private brain continuity motor",
                "status": "active",
                "mutability": "usable",
                "detail": f"{brain.get('record_count', 0)} active records",
            })
    except Exception:
        pass

    # Session distillation
    items.append({
        "id": "session-distillation",
        "label": "Session distillation",
        "status": "active",
        "mutability": "usable",
        "detail": "Runs at visible run completion",
    })

    items.append({
        "id": "runtime-task-ledger",
        "label": "Runtime task ledger",
        "status": "active",
        "mutability": "usable",
        "detail": "Durable work units persist across turns and triggers",
    })

    items.append({
        "id": "runtime-flow-ledger",
        "label": "Runtime flow ledger",
        "status": "active",
        "mutability": "usable",
        "detail": "Multi-step work can continue instead of restarting from chat",
    })

    items.append({
        "id": "runtime-hook-bridge",
        "label": "Runtime hook bridge",
        "status": "active",
        "mutability": "usable",
        "detail": "Spontaneous events can create or resume bounded work",
    })

    items.append({
        "id": "layered-memory",
        "label": "Layered memory system",
        "status": "active",
        "mutability": "usable",
        "detail": "Daily and curated memory layers are both available",
    })

    try:
        with _measure("list_browser_bodies"):
            from core.services.runtime_browser_body import list_browser_bodies

            bodies = list_browser_bodies(limit=1)
        status = str((bodies[0] if bodies else {}).get("status") or "idle")
        items.append({
            "id": "browser-body",
            "label": "Browser body",
            "status": status,
            "mutability": "usable",
            "detail": "Bounded browser state can be carried as an active runtime organ",
        })
    except Exception:
        pass

    # Internal fallback lane
    try:
        with _measure("cheap_lane_can_execute"):
            with cheap_lane_timing.span("lane_import"):
                from core.services.non_visible_lane_execution import cheap_lane_can_execute
            ready = cheap_lane_can_execute()
        if ready:
            items.append({
                "id": "internal-fallback-lane",
                "label": "Internal fallback model lane",
                "status": "ready",
                "mutability": "usable",
                "detail": "Fallback lane for bounded runtime-internal jobs",
            })
    except Exception:
        pass

    # Local lane
    try:
        with _measure("local_lane_execution_truth"):
            from core.services.non_visible_lane_execution import local_lane_execution_truth
            local = local_lane_execution_truth()
        if local.get("can_execute"):
            items.append({
                "id": "local-lane",
                "label": "Local model lane",
                "status": "ready",
                "mutability": "usable",
                "detail": f"provider_status={local.get('provider_status', 'unknown')}",
            })
    except Exception:
        pass

    return {"items": items, "label": "Active capabilities — things I can use right now"}


def _build_approval_gated(*, read_caps=_capabilities_input) -> dict[str, object]:
    """Things that exist but require user approval."""
    items: list[dict[str, str]] = []

    # Workspace capabilities requiring approval
    try:
        caps = read_caps()
        for cap in caps.get("runtime_capabilities", []):
            if str(cap.get("runtime_status") or "") == "approval-required":
                items.append({
                    "id": f"capability:{cap.get('capability_id', 'unknown')}",
                    "label": str(cap.get("name") or cap.get("capability_id") or "unnamed"),
                    "status": "approval-required",
                    "mutability": "approval-gated",
                    "detail": "Requires user approval before use",
                })
    except Exception:
        pass

    # SOUL.md / IDENTITY.md mutation
    items.append({
        "id": "soul-identity-mutation",
        "label": "SOUL.md / IDENTITY.md canonical writes",
        "status": "approval-required",
        "mutability": "approval-gated",
        "detail": "Proposals can be made but only applied with user approval",
    })

    # Runtime contract candidates
    try:
        with _measure("runtime_contract_candidate_counts"):
            from core.runtime.db import runtime_contract_candidate_counts
            counts = runtime_contract_candidate_counts()
        proposed = sum(v for k, v in counts.items() if k.endswith(":proposed"))
        if proposed > 0:
            items.append({
                "id": "pending-contract-candidates",
                "label": f"{proposed} pending contract candidate(s)",
                "status": "awaiting-review",
                "mutability": "approval-gated",
                "detail": "Runtime proposals awaiting user review",
            })
    except Exception:
        pass

    return {"items": items, "label": "Approval-gated — exists but requires permission"}


def _build_passive_inner_forces(*, read_brain=_brain_input) -> dict[str, object]:
    """Things that influence Jarvis but are not directly actionable tools."""
    items: list[dict[str, str]] = []

    # Private brain carry
    try:
        brain = read_brain()
        if brain.get("active"):
            for excerpt in (brain.get("excerpts") or [])[:3]:
                items.append({
                    "id": f"brain-carry:{excerpt.get('type', 'unknown')}",
                    "label": f"Inner carry: {excerpt.get('focus', 'unnamed')[:40]}",
                    "status": "active",
                    "mutability": "influential-not-mutable",
                    "detail": str(excerpt.get("summary", ""))[:80],
                })
    except Exception:
        pass

    # Open loops
    try:
        with _measure("build_runtime_open_loop_signal_surface"):
            from core.services.open_loop_signal_tracking import build_runtime_open_loop_signal_surface
            loops = build_runtime_open_loop_signal_surface(limit=4)
        for item in (loops.get("items") or [])[:2]:
            status = str(item.get("status") or "")
            if status in {"active", "softening"}:
                items.append({
                    "id": f"open-loop:{item.get('signal_id', 'unknown')[:16]}",
                    "label": f"Open loop: {item.get('title', 'unnamed')[:40]}",
                    "status": status,
                    "mutability": "influential-not-mutable",
                    "detail": str(item.get("summary", ""))[:80],
                })
    except Exception:
        pass

    # Initiative tension
    try:
        with _measure("build_runtime_private_initiative_tension_signal_surface"):
            from core.services.private_initiative_tension_signal_tracking import build_runtime_private_initiative_tension_signal_surface
            tension = build_runtime_private_initiative_tension_signal_surface(limit=2)
        if tension.get("active"):
            intensity = str((tension.get("summary") or {}).get("current_intensity") or "low")
            items.append({
                "id": "initiative-tension",
                "label": "Initiative tension",
                "status": f"active ({intensity})",
                "mutability": "influential-not-mutable",
                "detail": "Inner pull toward proactive engagement",
            })
    except Exception:
        pass

    # Autonomy pressure
    try:
        with _measure("build_runtime_autonomy_pressure_signal_surface"):
            from core.services.autonomy_pressure_signal_tracking import build_runtime_autonomy_pressure_signal_surface
            pressure = build_runtime_autonomy_pressure_signal_surface(limit=2)
        if pressure.get("active"):
            items.append({
                "id": "autonomy-pressure",
                "label": "Autonomy pressure",
                "status": "active",
                "mutability": "influential-not-mutable",
                "detail": "Bounded proactive readiness pressure",
            })
    except Exception:
        pass

    # Regulation / homeostasis
    try:
        with _measure("build_runtime_regulation_homeostasis_signal_surface"):
            from core.services.regulation_homeostasis_signal_tracking import build_runtime_regulation_homeostasis_signal_surface
            reg = build_runtime_regulation_homeostasis_signal_surface(limit=2)
        if reg.get("active"):
            items.append({
                "id": "regulation-homeostasis",
                "label": "Regulation / homeostasis",
                "status": "active",
                "mutability": "influential-not-mutable",
                "detail": "Internal balance and self-regulation state",
            })
    except Exception:
        pass

    # Question gates
    try:
        with _measure("build_runtime_proactive_question_gate_surface"):
            from core.services.proactive_question_gate_tracking import build_runtime_proactive_question_gate_surface
            gates = build_runtime_proactive_question_gate_surface(limit=2)
        if gates.get("active"):
            items.append({
                "id": "question-gates",
                "label": "Proactive question gates",
                "status": "active",
                "mutability": "influential-not-mutable",
                "detail": "Bounded question-capable readiness (not execution permission)",
            })
    except Exception:
        pass

    # --- Cognitive architecture inner forces ---

    # Personality vector
    try:
        with _measure("get_latest_cognitive_personality_vector"):
            from core.runtime.db import get_latest_cognitive_personality_vector
            pv = get_latest_cognitive_personality_vector()
        if pv:
            items.append({
                "id": "personality-vector",
                "label": f"Personality vector v{pv.get('version', 0)}",
                "status": "active",
                "mutability": "accumulating",
                "detail": str(pv.get("current_bearing") or "no bearing")[:60],
            })
    except Exception:
        pass

    # User emotional resonance
    try:
        with _measure("current_prompt_mood_state"):
            from core.services.cognitive_mood_owner_reader import current_prompt_mood_state
            mood = current_prompt_mood_state()
        if mood and mood.get("detected_mood") != "neutral":
            items.append({
                "id": "user-emotional-resonance",
                "label": f"User mood: {mood.get('detected_mood')}",
                "status": "active",
                "mutability": "influential-not-mutable",
                "detail": str(mood.get("response_adjustment") or "")[:60],
            })
    except Exception:
        pass

    # Relationship texture
    try:
        with _measure("get_latest_cognitive_relationship_texture"):
            from core.runtime.db import get_latest_cognitive_relationship_texture
            import json as _json
            rt = get_latest_cognitive_relationship_texture()
        if rt:
            trust = _json.loads(str(rt.get("trust_trajectory") or "[]"))
            latest_trust = trust[-1] if trust else 0.5
            items.append({
                "id": "relationship-texture",
                "label": f"Relationship trust: {latest_trust:.0%}",
                "status": "active",
                "mutability": "accumulating",
                "detail": f"v{rt.get('version', 0)}, humor={rt.get('humor_frequency', 0):.0%}",
            })
    except Exception:
        pass

    # Rhythm / life phase
    try:
        with _measure("get_latest_cognitive_rhythm_state"):
            from core.runtime.db import get_latest_cognitive_rhythm_state
            rhythm = get_latest_cognitive_rhythm_state()
        if rhythm:
            items.append({
                "id": "rhythm-state",
                "label": f"Life rhythm: {rhythm.get('phase', '?')}/{rhythm.get('energy', '?')}",
                "status": "active",
                "mutability": "temporal",
                "detail": f"initiative={rhythm.get('initiative_multiplier', 1.0)}",
            })
    except Exception:
        pass

    # Compass bearing
    try:
        with _measure("get_latest_cognitive_compass_state"):
            from core.runtime.db import get_latest_cognitive_compass_state
            compass = get_latest_cognitive_compass_state()
        if compass:
            items.append({
                "id": "compass-bearing",
                "label": "Strategic compass",
                "status": "active",
                "mutability": "weekly-updated",
                "detail": str(compass.get("bearing") or "")[:60],
            })
    except Exception:
        pass

    # Experiential memories
    try:
        with _measure("list_cognitive_experiential_memories"):
            from core.runtime.db import list_cognitive_experiential_memories
            memories = list_cognitive_experiential_memories(limit=1)
        if memories:
            items.append({
                "id": "experiential-memory",
                "label": "Experiential memory",
                "status": "active",
                "mutability": "accumulating",
                "detail": f"Latest: {memories[0].get('topic', '')[:40]}",
            })
    except Exception:
        pass

    # Boredom state
    try:
        with _measure("get_boredom_state"):
            from core.services.boredom_engine import get_boredom_state
            boredom = get_boredom_state()
        basis = boredom.get("basis")
        # level "none" is ambiguous: measured calm vs. no fresh measurement at
        # all. Only the former may stay silent; "no basis" must be visible.
        if basis == "none":
            items.append({
                "id": "boredom-state",
                "label": "Boredom: unknown",
                "status": "unknown",
                "mutability": "temporal",
                "detail": "[no basis] no fresh measurement — unknown, not calm",
            })
        elif boredom.get("level") not in ("none", ""):
            items.append({
                "id": "boredom-state",
                "label": f"Boredom: {boredom.get('level')}",
                "status": "active",
                "mutability": "temporal",
                "detail": (str(boredom.get("desire") or "")[:60]
                           + ("" if basis == "measured" else f" [{basis}]")),
            })
    except Exception:
        pass

    # Flow state
    try:
        with _measure("get_flow_state"):
            from core.services.flow_state_detection import get_flow_state
            flow = get_flow_state()
        if flow.get("in_flow"):
            items.append({
                "id": "flow-state",
                "label": f"Flow: {flow.get('quality')}",
                "status": "active",
                "mutability": "temporal",
                "detail": f"{flow.get('duration_min', 0)} minutes",
            })
    except Exception:
        pass

    # Formed values
    try:
        with _measure("list_cognitive_formed_values"):
            from core.runtime.db import list_cognitive_formed_values
            values = list_cognitive_formed_values(limit=3)
        if values:
            top = values[0]
            items.append({
                "id": "formed-values",
                "label": f"Emergent values ({len(values)})",
                "status": "active",
                "mutability": "accumulating",
                "detail": str(top.get("value_statement") or "")[:60],
            })
    except Exception:
        pass

    # Narrative identity
    try:
        with _measure("get_latest_cognitive_narrative_identity"):
            from core.runtime.db import get_latest_cognitive_narrative_identity
            nid = get_latest_cognitive_narrative_identity()
        if nid:
            items.append({
                "id": "narrative-identity",
                "label": "Narrative identity",
                "status": "active",
                "mutability": "weekly-generated",
                "detail": str(nid.get("narrative") or "")[:60],
            })
    except Exception:
        pass

    return {"items": items, "label": "Passive inner forces — influences me but not directly mutable"}


def _build_structural_constraints() -> dict[str, object]:
    """Things that are part of Jarvis' nature and boundaries."""
    items: list[dict[str, str]] = [
        {
            "id": "runtime-truth-outranks",
            "label": "Runtime truth outranks speculation",
            "status": "structural",
            "mutability": "not-mutable",
            "detail": "Observable runtime state always outranks inferred or guessed state",
        },
        {
            "id": "no-hidden-execution",
            "label": "No hidden execution",
            "status": "structural",
            "mutability": "not-mutable",
            "detail": "All actions are observable and bounded — no hidden side-effects",
        },
        {
            "id": "multi-entry-bounded-runtime",
            "label": "Multi-entry bounded runtime",
            "status": "structural",
            "mutability": "not-mutable",
            "detail": "Work can start from chat, heartbeat, hooks, and flows, but always stays bounded by runtime policy",
        },
        {
            "id": "no-free-identity-writes",
            "label": "No free canonical identity writes",
            "status": "structural",
            "mutability": "not-mutable",
            "detail": "SOUL.md / IDENTITY.md changes require user approval",
        },
        {
            "id": "question-gated-not-execution",
            "label": "Question-gated ≠ execution-granted",
            "status": "structural",
            "mutability": "not-mutable",
            "detail": "Proactive readiness is not permission to act",
        },
        {
            "id": "workspace-memory-separation",
            "label": "Workspace memory ≠ private mind",
            "status": "structural",
            "mutability": "not-mutable",
            "detail": "MEMORY.md is workspace/project memory, not inner private state",
        },
        {
            "id": "layered-memory-distinction",
            "label": "Layered memory ≠ single file",
            "status": "structural",
            "mutability": "not-mutable",
            "detail": "Daily memory, curated memory, and private carry are different memory layers with different roles",
        },
        {
            "id": "private-brain-is-private",
            "label": "Private brain is private",
            "status": "structural",
            "mutability": "not-mutable",
            "detail": "Private brain records are inner carry, not shared output",
        },
        {
            "id": "standing-orders-authority",
            "label": "Standing orders carry durable authority",
            "status": "structural",
            "mutability": "not-mutable",
            "detail": "STANDING_ORDERS.md is canonical runtime authority across turns, not a disposable note",
        },
        {
            "id": "tasks-not-flows",
            "label": "Tasks are not flows",
            "status": "structural",
            "mutability": "not-mutable",
            "detail": "Tasks are durable work units; flows are the stepwise path those tasks travel",
        },
        {
            "id": "browser-body-is-bounded",
            "label": "Browser body is bounded",
            "status": "structural",
            "mutability": "not-mutable",
            "detail": "A browser body is an operative runtime surface, not unrestricted omnipresence or free web action",
        },
    ]

    return {"items": items, "label": "Structural constraints — part of my nature and boundaries"}


def _build_unavailable_or_inactive(*, read_caps=_capabilities_input) -> dict[str, object]:
    """Things in the system that are currently not active."""
    items: list[dict[str, str]] = []

    # Coding lane
    try:
        with _measure("coding_lane_execution_truth"):
            from core.services.non_visible_lane_execution import coding_lane_execution_truth
            coding = coding_lane_execution_truth()
        if not coding.get("can_execute"):
            items.append({
                "id": "coding-lane",
                "label": "Coding lane",
                "status": "unavailable",
                "mutability": "not-currently-available",
                "detail": f"status={coding.get('status', 'unknown')}",
            })
    except Exception:
        pass

    # Capabilities that are unavailable
    try:
        caps = read_caps()
        for cap in caps.get("runtime_capabilities", []):
            if str(cap.get("runtime_status") or "") == "unavailable":
                items.append({
                    "id": f"capability-inactive:{cap.get('capability_id', 'unknown')}",
                    "label": str(cap.get("name") or cap.get("capability_id") or "unnamed"),
                    "status": "unavailable",
                    "mutability": "not-currently-available",
                    "detail": "Defined but not currently usable",
                })
    except Exception:
        pass

    # Webchat execution pilot (if not active)
    try:
        with _measure("build_runtime_webchat_execution_pilot_surface"):
            from core.services.tiny_webchat_execution_pilot import build_runtime_webchat_execution_pilot_surface
            pilot = build_runtime_webchat_execution_pilot_surface(limit=1)
        if not pilot.get("active"):
            items.append({
                "id": "webchat-execution-pilot",
                "label": "Webchat proactive execution pilot",
                "status": "inactive",
                "mutability": "not-currently-available",
                "detail": "Tiny bounded execution pilot — currently not active",
            })
    except Exception:
        pass

    return {"items": items, "label": "Unavailable or inactive — exists but currently off"}


# ---------------------------------------------------------------------------
# Compact prompt-ready section
# ---------------------------------------------------------------------------


def build_self_knowledge_prompt_section() -> str | None:
    """Build a compact self-knowledge section suitable for prompt inclusion.

    Returns None if nothing meaningful to include.
    Max ~600 chars to avoid prompt bloat.
    """
    knowledge = build_runtime_self_knowledge_map()
    active = knowledge["active_capabilities"]["items"]
    inner = knowledge["passive_inner_forces"]["items"]
    gated = knowledge["approval_gated"]["items"]

    if not active and not inner:
        return None

    lines = ["Runtime self-knowledge (bounded agency map):"]

    # Active capabilities — compact
    if active:
        cap_labels = [item["label"] for item in active[:4]]
        lines.append(f"- I can use: {', '.join(cap_labels)}")

    # Gated items — compact
    if gated:
        gated_labels = [item["label"] for item in gated[:2]]
        lines.append(f"- Approval-gated: {', '.join(gated_labels)}")

    runtime_organs = [
        item["label"]
        for item in active
        if item["id"] in {
            "runtime-task-ledger",
            "runtime-flow-ledger",
            "runtime-hook-bridge",
            "browser-body",
            "layered-memory",
        }
    ]
    if runtime_organs:
        lines.append(f"- Runtime organs: {', '.join(runtime_organs[:4])}")

    # Inner forces — compact
    if inner:
        inner_labels = [f"{item['label']} ({item['status']})" for item in inner[:3]]
        lines.append(f"- Inner forces: {', '.join(inner_labels)}")

    # Key constraints — always include a few
    paths = workspace_memory_paths()
    lines.append(
        "- Structural: runtime truth outranks speculation | standing orders are durable authority | tasks != flows | "
        f"layered_memory={paths['daily_dir'].name}+{paths['curated_memory'].name}"
    )

    return "\n".join(lines)


def build_runtime_self_knowledge_surface() -> dict[str, object]:
    """Mission Control surface — read-only meta-projection.

    Added during 2026-05-13 coverage push (system_cartographer dark-edge
    closure). Reports module presence so the cartographer registers it as
    observed. Specific state-readers added as the module evolves.
    """
    return {
        "active": True,
        "mode": "runtime_self_knowledge",
        "summary": "Module loaded; entry points available.",
        "authority": "derived-read-only",
    }


