"""Native (non-operator, non-web) tool executors for Jarvis.

Udskilt fra ``simple_tools.py`` (Boy Scout, 2026-07): initiativer, mood, memory,
proposals, tasks, chronicles, dreams, notify, discord, home-assistant, council,
agenter, daemon, settings, project, central/db-query, tool-router (load_more_tools)
samt google/gmail/notes/hf-connector-handlers. INGEN logik-ændring — kun flyt.
Modulet ejer sin egen tilstand (_DISCORD_* rate-limits
tællere, _SENSITIVE_SETTING_PATTERNS). ``simple_tools`` re-importerer alle navne
(dispatch-dict + tests).

§4 monkeypatch-søm: ``_operator_user_id`` (brugt af google/notes-handlers her)
patches af tests PÅ ``core.tools.simple_tools`` → interne kald går gennem
``_st()``-facaden så patchen rammer.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re  # noqa: F401
from pathlib import Path
from typing import Any
from urllib import error as urllib_error  # noqa: F401
from urllib import request as urllib_request

from core.eventbus.bus import event_bus
from core.runtime.config import JARVIS_HOME, PROJECT_ROOT
from core.runtime.workspace_paths import shared_dir as _shared_dir
from core.tools.load_more_tools import _tool_load_more_tools  # noqa: F401
from core.tools.mcp_tool import _exec_mcp  # noqa: F401
from core.tools.heartbeat_status_tool import _exec_heartbeat_status  # noqa: F401
from core.tools.simple_tools_web import _read_api_key  # noqa: F401

logger = logging.getLogger(__name__)

WORKSPACE_DIR = _shared_dir()


def _st():
    """Lazy accessor til simple_tools (facade-søm for _operator_user_id)."""
    import core.tools.simple_tools as _m
    return _m


def _operator_user_id(args: dict[str, Any]) -> str:
    """Facade → simple_tools._operator_user_id (honorér test-patch-søm)."""
    return _st()._operator_user_id(args)


def _exec_list_initiatives(_args: dict[str, Any]) -> dict[str, Any]:
    """Return current initiative queue state."""
    try:
        from core.services.initiative_queue import get_initiative_queue_state
        state = get_initiative_queue_state()
    except Exception as exc:
        return {"status": "error", "error": str(exc)}

    pending = state.get("pending", [])
    recent_acted = state.get("recent_acted", [])
    recent_declined = state.get("recent_declined", [])
    life_projects = state.get("life_projects", [])
    lines = [
        f"Queue: {state.get('pending_count', 0)} pending / {state.get('acted_count', 0)} acted / {state.get('declined_count', 0)} declined / {state.get('expired_count', 0)} expired",
        f"Capacity: {state.get('pending_count', 0)}/{state.get('max_queue_size', 8)}",
        "",
    ]
    if pending:
        lines.append("### Pending")
        for item in pending:
            priority = item.get("priority", "medium")
            focus = item.get("focus", "?")
            attempts = item.get("attempt_count", 0)
            lines.append(f"- [{priority}] {focus}" + (f" (attempts: {attempts})" if attempts else ""))
    else:
        lines.append("No pending initiatives.")

    if recent_acted:
        lines.append("")
        lines.append("### Recently Acted")
        for item in recent_acted:
            focus = item.get("focus", "?")
            summary = item.get("action_summary", "")
            lines.append(f"- {focus}" + (f" → {summary}" if summary else ""))

    if recent_declined:
        lines.append("")
        lines.append("### Recently Declined by Jarvis")
        for item in recent_declined:
            focus = item.get("focus", "?")
            reason = item.get("disposition_reason", "")
            lines.append(f"- {focus}" + (f" → not acted: {reason}" if reason else " → not acted"))

    if life_projects:
        lines.append("")
        lines.append("### Life Projects")
        for item in life_projects:
            title = item.get("focus", "?")
            why_text = str(item.get("why_text") or "").strip()
            lines.append(f"- {title}")
            if why_text:
                lines.append(f"  why: {why_text[:180]}")

    return {
        "status": "ok",
        "pending_count": state.get("pending_count", 0),
        "acted_count": state.get("acted_count", 0),
        "declined_count": state.get("declined_count", 0),
        "pending": pending,
        "life_projects": life_projects,
        "text": "\n".join(lines).strip(),
    }


def _exec_push_initiative(args: dict[str, Any]) -> dict[str, Any]:
    """Push a new initiative to the queue."""
    focus = str(args.get("focus") or "").strip()
    if not focus:
        return {"status": "error", "error": "focus is required"}
    priority = str(args.get("priority") or "medium").strip().lower()
    if priority not in {"low", "medium", "high"}:
        priority = "medium"
    try:
        from core.services.initiative_queue import push_initiative
        initiative_id = push_initiative(
            focus=focus,
            source="jarvis-tool",
            priority=priority,
            # Samtalen værktøjet blev kaldt i. Uden den lander initiativet i
            # `auto-heartbeat-{dato}`-siloen når det bliver aktet, og arbejdet
            # vender aldrig tilbage til den samtale der bestilte det (17/11-2026).
            session_id=str(args.get("_runtime_session_id") or ""),
        )
        return {
            "status": "ok",
            "initiative_id": initiative_id,
            "focus": focus,
            "priority": priority,
            "text": f"Initiative queued [{priority}]: {focus}",
        }
    except Exception as exc:
        return {"status": "error", "error": str(exc)}


def _exec_decline_initiative(args: dict[str, Any]) -> dict[str, Any]:
    """Afvis en pending initiativ-post med en grund — Jarvis' egen disposition.

    MAALT 23/11-2026: `initiatives_prompt_section` bad modellen afvise en post
    med `decline_initiative(id, reason=...)`, men funktionen fandtes kun som
    service-kald. Der var intet værktøj med det navn, så instruktionen pegede
    på noget der ikke kunne kaldes, og posten blev liggende. Denne funktion er
    indgangen der gør prompt-linjen sand.
    """
    initiative_id = str(args.get("initiative_id") or "").strip()
    reason = str(args.get("reason") or "").strip()
    if not initiative_id:
        return {"status": "error", "error": "initiative_id is required"}
    if not reason:
        return {
            "status": "error",
            "error": "reason is required — en afvisning uden grund kan ikke efterproeves",
        }
    try:
        from core.services.initiative_queue import decline_initiative
        ok = decline_initiative(initiative_id, reason=reason)
    except Exception as exc:
        return {"status": "error", "error": str(exc)}
    if not ok:
        # `decline_initiative` svarer False for en tom grund (fangede vi ovenfor)
        # OG for en post der ikke er pending. Kun den anden vej kan nå hertil, og
        # den skal siges hoejt frem for at ligne en succes.
        return {
            "status": "error",
            "error": "posten findes ikke eller er ikke laengere pending",
            "initiative_id": initiative_id,
        }
    return {
        "status": "ok",
        "initiative_id": initiative_id,
        "reason": reason,
        "text": f"Initiative declined: {initiative_id} — {reason}",
    }


def _exec_abandon_initiative(args: dict[str, Any]) -> dict[str, Any]:
    """Læg et livsprojekt fra dig — samme terminale tilstand som decay-dommeren.

    MAALT 23/11-2026: `abandon_long_term_intention` fandtes i
    `initiative_queue.py` og blev kaldt af mobil-fladen gennem
    `/mc/life-projects/{id}/abandon`, men havde ingen definition, ingen handler
    og ingen oppost i mappingen. Jarvis kunne derfor ikke lukke sit eget
    livsprojekt i samtalen — kun gennem et Python-kald uden for fladen. Samme
    fejlform som `decline_initiative` indtil samme dag: skrivevejen fandtes,
    indgangen manglede.

    Forskellen paa de to indgange er udfaldet, ikke grunden: `decline` saetter
    `declined` (praemissen er vaek), `abandon` saetter `expired` med
    `abandoned_at` — praecis den tilstand decay-dommeren selv saetter, men med
    en grund der er sand i stedet for dommerens «aldrig loeftet».
    """
    initiative_id = str(args.get("initiative_id") or "").strip()
    reason = str(args.get("reason") or "").strip()
    if not initiative_id:
        return {"status": "error", "error": "initiative_id is required"}
    if not reason:
        return {
            "status": "error",
            "error": "reason is required — en lukning uden grund kan ikke efterproeves",
        }
    try:
        from core.runtime import db as runtime_db

        existing = runtime_db.get_runtime_initiative(initiative_id)
    except Exception as exc:
        return {"status": "error", "error": str(exc)}
    if not existing:
        return {
            "status": "error",
            "error": "posten findes ikke",
            "initiative_id": initiative_id,
        }
    if str(existing.get("initiative_type") or "") != "long_term_intention":
        return {
            "status": "error",
            "error": (
                "posten er ikke et livsprojekt — brug decline_initiative "
                "for en almindelig initiativ-post"
            ),
            "initiative_id": initiative_id,
        }
    # `abandon_long_term_intention` tjekker IKKE status: den saetter `expired`
    # igen paa en post der allerede ER expired og svarer med en raekke, som om
    # noget skete. En lukning af noget allerede lukket er ikke en handling.
    foer_status = str(existing.get("status") or "")
    if foer_status != "pending":
        return {
            "status": "error",
            "error": f"posten er ikke laengere pending (status={foer_status})",
            "initiative_id": initiative_id,
        }
    try:
        from core.services.life_projects import abandon_life_project

        result = abandon_life_project(initiative_id, note=reason)
    except Exception as exc:
        return {"status": "error", "error": str(exc)}
    item = dict(result.get("life_project") or {})
    if result.get("status") != "ok" or str(item.get("status") or "") != "expired":
        return {
            "status": "error",
            "error": (
                "lukningen blev ikke gemt — posten staar ikke som expired "
                f"({result.get('error') or item.get('status') or 'ukendt'})"
            ),
            "initiative_id": initiative_id,
        }
    return {
        "status": "ok",
        "initiative_id": initiative_id,
        "reason": reason,
        "text": f"Life project laid down: {initiative_id} — {reason}",
    }


def _exec_wonder_verdict(args: dict[str, Any]) -> dict[str, Any]:
    """Gem vurderingen af en undren — trin 2's eneste varige spor."""
    record_id = str(args.get("record_id") or "").strip()
    verdict = str(args.get("verdict") or "").strip()
    note = str(args.get("note") or "").strip()
    closed_by = str(args.get("closed_by") or "").strip()
    if not record_id:
        return {"status": "error", "error": "record_id is required"}
    try:
        from core.services.existential_wonder_daemon import set_wonder_verdict
        res = set_wonder_verdict(record_id, verdict, note=note, closed_by=closed_by)
    except Exception as exc:
        return {"status": "error", "error": str(exc)[:200]}
    if res.get("status") == "ok":
        res["text"] = f"Undren vurderet: {res.get('verdict')} ({record_id})"
    return res


def _exec_read_model_config(_args: dict[str, Any]) -> dict[str, Any]:
    """Read the current model configuration for all runtime lanes."""
    try:
        from core.runtime.provider_router import resolve_provider_router_target
    except Exception as exc:
        return {"status": "error", "error": f"provider_router unavailable: {exc}"}

    lanes = ["visible", "local", "cheap", "coding"]
    lane_info: dict[str, dict[str, Any]] = {}
    lines = ["Model configuration:"]

    for lane in lanes:
        try:
            target = resolve_provider_router_target(lane=lane)
            provider = str(target.get("provider") or "")
            model = str(target.get("model") or "")
            active = bool(target.get("active"))
            creds = bool(target.get("credentials_ready"))
            lane_info[lane] = {
                "provider": provider,
                "model": model,
                "active": active,
                "credentials_ready": creds,
            }
            status = "ready" if (active and creds) else ("no-creds" if active else "inactive")
            suffix = " (global default)" if lane == "visible" else ""
            lines.append(f"  [{lane}] {provider}/{model} ({status}){suffix}")
        except Exception as exc:
            lane_info[lane] = {"error": str(exc)}
            lines.append(f"  [{lane}] error: {exc}")

    # Den AKTIVE visible-model kan være overridet pr. besked (composer-valg) og
    # afviger så fra den globale default ovenfor. Vis den eksplicit, så dette tool
    # IKKE modsiger system-promptens "You are running as model: X" (config-drift-
    # konfabulationen 2026-06-15).
    active_target = None
    try:
        from core.services.active_model_state import get_active_visible_target
        from core.identity.workspace_context import current_user_id
        active_target = get_active_visible_target(current_user_id())
    except Exception:
        active_target = None
    if active_target:
        ap, am = active_target.get("provider", ""), active_target.get("model", "")
        gv = lane_info.get("visible", {})
        overrides = (ap, am) != (gv.get("provider"), gv.get("model"))
        lane_info["active_visible"] = {"provider": ap, "model": am, "overrides_global": overrides}
        note = " (overrider global default)" if overrides else ""
        lines.insert(1, f"  → AKTIV NU (denne samtale): {ap}/{am}{note} ← YOU")

    return {
        "status": "ok",
        "lanes": lane_info,
        "text": "\n".join(lines),
    }


def _exec_read_mood(_args: dict[str, Any]) -> dict[str, Any]:
    """Read current affective/mood state."""
    import json as _json
    lines = []
    result: dict[str, Any] = {"status": "ok"}

    # Emotional baseline from personality vector
    try:
        from core.runtime.db import get_latest_cognitive_personality_vector
        pv = get_latest_cognitive_personality_vector()
        if pv:
            baseline = _json.loads(str(pv.get("emotional_baseline") or "{}"))
            bearing = str(pv.get("current_bearing") or "")
            result["emotional_baseline"] = baseline
            result["bearing"] = bearing
            result["pv_version"] = pv.get("version")
            lines.append(f"Emotional baseline (v{pv.get('version', '?')}):")
            for k, v in baseline.items():
                lines.append(f"  {k}: {float(v):.2f}")
            if bearing:
                lines.append(f"  bearing: {bearing}")
        else:
            lines.append("No personality vector found yet.")
    except Exception as exc:
        lines.append(f"Personality vector unavailable: {exc}")

    # Boredom state
    try:
        from core.services.boredom_engine import get_boredom_state
        boredom = get_boredom_state()
        result["boredom"] = boredom
        lines.append(f"\nBoredom: level={boredom.get('level','?')} restlessness={float(boredom.get('restlessness', 0)):.0%} basis={boredom.get('basis','?')}")
        if boredom.get("desire"):
            lines.append(f"  desire: {boredom['desire']}")
    except Exception as exc:
        lines.append(f"\nBoredom unavailable: {exc}")

    # Affective meta state
    try:
        from core.services.affective_meta_state import build_affective_meta_state_surface
        meta = build_affective_meta_state_surface()
        result["affective_state"] = meta.get("state")
        result["monitoring_mode"] = meta.get("monitoring_mode")
        lines.append(f"\nAffective meta: state={meta.get('state','?')} monitoring={meta.get('monitoring_mode','?')}")
    except Exception as exc:
        lines.append(f"\nAffective meta unavailable: {exc}")

    result["text"] = "\n".join(lines)
    return result


def _exec_adjust_mood(args: dict[str, Any]) -> dict[str, Any]:
    """Adjust affective parameters in the personality vector."""
    import json as _json

    float_params = ["confidence", "curiosity", "frustration", "fatigue"]
    updates: dict[str, float] = {}
    errors: list[str] = []

    for param in float_params:
        raw = args.get(param)
        if raw is not None:
            try:
                val = max(0.0, min(1.0, float(raw)))
                updates[param] = val
            except (TypeError, ValueError):
                errors.append(f"{param} must be a float")

    bearing_raw = args.get("bearing")
    new_bearing: str | None = None
    if bearing_raw is not None:
        new_bearing = str(bearing_raw).strip()[:80]

    if not updates and new_bearing is None:
        return {"status": "error", "error": "No parameters provided — specify at least one of: confidence, curiosity, frustration, fatigue, bearing"}
    if errors:
        return {"status": "error", "error": "; ".join(errors)}

    try:
        from core.runtime.db import get_latest_cognitive_personality_vector, upsert_cognitive_personality_vector
        current = get_latest_cognitive_personality_vector()

        if current:
            baseline = _json.loads(str(current.get("emotional_baseline") or "{}"))
            before = dict(baseline)
            bearing = new_bearing if new_bearing is not None else str(current.get("current_bearing") or "")
        else:
            baseline = {}
            before = {}
            bearing = new_bearing or ""

        baseline.update(updates)

        result = upsert_cognitive_personality_vector(
            confidence_by_domain=str(current.get("confidence_by_domain", "{}")) if current else "{}",
            communication_style=str(current.get("communication_style", "{}")) if current else "{}",
            learned_preferences=str(current.get("learned_preferences", "[]")) if current else "[]",
            recurring_mistakes=str(current.get("recurring_mistakes", "[]")) if current else "[]",
            strengths_discovered=str(current.get("strengths_discovered", "[]")) if current else "[]",
            current_bearing=bearing,
            emotional_baseline=_json.dumps(baseline, ensure_ascii=False),
        )

        changes = []
        for k, v in updates.items():
            old = float(before.get(k, 0.5))
            changes.append(f"{k}: {old:.2f} → {v:.2f}")
        if new_bearing is not None:
            old_bearing = str(current.get("current_bearing") or "") if current else ""
            changes.append(f"bearing: '{old_bearing}' → '{new_bearing}'")

        return {
            "status": "ok",
            "version": result.get("version"),
            "changes": changes,
            "emotional_baseline": baseline,
            "bearing": bearing,
            "text": f"Mood adjusted (v{result.get('version')}): " + ", ".join(changes),
        }
    except Exception as exc:
        return {"status": "error", "error": str(exc)}


def _exec_resurface_old_memory(args: dict[str, Any]) -> dict[str, Any]:
    """Pick a stale MEMORY.md heading and return it for the model to consider."""
    try:
        from core.services.memory_resurfacing import (
            pick_resurfacing_candidate,
            format_for_prompt,
        )
        candidate = pick_resurfacing_candidate(trigger="tool:resurface_old_memory")
    except Exception as exc:
        return {"status": "error", "error": f"resurfacing failed: {exc}"}
    if not candidate:
        return {
            "status": "ok",
            "found": False,
            "text": "Nothing to resurface — either MEMORY.md is empty, or every section was touched recently.",
        }
    return {
        "status": "ok",
        "found": True,
        "heading": candidate["heading"],
        "content_preview": candidate["content_preview"],
        "mood_snapshot": candidate["mood_snapshot"],
        "text": format_for_prompt(candidate),
    }


def _exec_memory_graph_query(args: dict[str, Any]) -> dict[str, Any]:
    """Look up an entity in the memory graph and return its relations."""
    entity = str(args.get("entity") or "").strip()
    if not entity:
        return {"status": "error", "error": "entity is required"}
    try:
        limit = min(int(args.get("limit") or 15), 50)
    except (TypeError, ValueError):
        limit = 15
    try:
        from core.services.memory_graph import related_facts, neighbors
        facts = related_facts(entity, limit=limit)
        details = neighbors(entity, limit=limit)
    except Exception as exc:
        return {"status": "error", "error": f"memory_graph_query failed: {exc}"}
    if not facts:
        return {
            "status": "ok",
            "entity": entity,
            "found": False,
            "text": f"No graph entries for '{entity}'. Either it hasn't been mentioned yet, or no relations have been extracted involving it.",
        }
    return {
        "status": "ok",
        "entity": entity,
        "found": True,
        "facts": facts,
        "edges": details,
        "text": "\n".join(facts),
    }


def _exec_search_memory(args: dict[str, Any]) -> dict[str, Any]:
    """Semantic search across workspace memory files."""
    query = str(args.get("query") or "").strip()
    if not query:
        return {"status": "error", "error": "query is required"}
    try:
        limit = min(int(args.get("limit") or 5), 10)
    except (TypeError, ValueError):
        limit = 5
    try:
        from core.services.memory_search import search_memory
        results = search_memory(query, limit=limit)
    except Exception as exc:
        return {"status": "error", "error": str(exc)}

    if not results:
        # Phase 2 of Lag 11 (true forgetting): emit recall_empty event so
        # the deferred correlation daemon can detect search-near-fade
        # patterns. Best-effort — never blocks the tool response.
        try:
            from core.services.memory_recall_telemetry import emit_recall_empty
            emit_recall_empty(tool="search_memory", query=query)
        except Exception:
            pass
        return {"status": "ok", "results": [], "text": f"No memory matches found for: {query}"}

    lines = [f"Memory search: '{query}' — {len(results)} result(s)"]
    for r in results:
        score = r.get("score", 0)
        source = r.get("source", "")
        section = r.get("section", "")
        text = r.get("text", "")
        header = f"[{source}]" + (f" § {section}" if section else "")
        lines.append(f"\n{header} (score={score:.2f})")
        lines.append(f"  {text[:300]}")

    return {
        "status": "ok",
        "query": query,
        "results": results,
        "text": "\n".join(lines),
    }


def _exec_propose_source_edit(args: dict[str, Any]) -> dict[str, Any]:
    """File a source-edit autonomy proposal."""
    from hashlib import sha1 as _sha1

    file_path = str(args.get("file_path") or "").strip()
    old_text = str(args.get("old_text") or "")
    new_text = str(args.get("new_text") or "")
    rationale = str(args.get("rationale") or "").strip()

    if not file_path:
        return {"status": "error", "error": "file_path is required"}
    if not old_text:
        return {"status": "error", "error": "old_text is required"}
    if not rationale:
        return {"status": "error", "error": "rationale is required"}

    target = Path(file_path).expanduser().resolve()
    if not target.exists() or not target.is_file():
        return {"status": "error", "error": f"File not found: {file_path}"}

    try:
        current_content = target.read_text(encoding="utf-8", errors="replace")
    except PermissionError:
        return {"status": "error", "error": f"Permission denied: {file_path}"}

    if old_text not in current_content:
        return {"status": "error", "error": "old_text not found in file — read the file first to get exact text"}

    count = current_content.count(old_text)
    if count > 1:
        return {"status": "error", "error": f"old_text matches {count} locations — be more specific"}

    new_content = current_content.replace(old_text, new_text, 1)

    def _fp(text: str) -> str:
        return _sha1(text.encode("utf-8"), usedforsecurity=False).hexdigest()[:16]

    base_fingerprint = _fp(current_content)
    bytes_delta = len(new_content.encode("utf-8")) - len(current_content.encode("utf-8"))

    try:
        rel = str(target.relative_to(Path(PROJECT_ROOT)))
    except ValueError:
        rel = str(target)

    try:
        from core.services.autonomy_proposal_queue import file_proposal
        proposal = file_proposal(
            kind="source-edit",
            title=f"Edit {rel}",
            rationale=rationale,
            payload={
                "target_path": str(target),
                "relative_path": rel,
                "base_fingerprint": base_fingerprint,
                "new_content": new_content,
                "bytes_delta": bytes_delta,
            },
            created_by="jarvis-tool",
        )
        proposal_id = str(proposal.get("proposal_id") or "")
        return {
            "status": "filed",
            "proposal_id": proposal_id,
            "file": rel,
            "bytes_delta": bytes_delta,
            "text": (
                f"Source edit proposal filed [{proposal_id}]: {rel} ({bytes_delta:+d} bytes). "
                f"Visible in Mission Control → Operations → Autonomy Proposals."
            ),
        }
    except Exception as exc:
        return {"status": "error", "error": str(exc)}


def _exec_propose_git_commit(args: dict[str, Any]) -> dict[str, Any]:
    """File a git-commit autonomy proposal."""
    message = str(args.get("message") or "").strip()
    files = args.get("files") or ["."]
    rationale = str(args.get("rationale") or "").strip()

    if not message:
        return {"status": "error", "error": "message is required"}
    if not rationale:
        return {"status": "error", "error": "rationale is required"}

    # Validate files list
    if not isinstance(files, list) or not files:
        files = ["."]

    # Check there's actually something to commit
    import subprocess as _sp
    status = _sp.run(
        ["git", "status", "--porcelain"],
        capture_output=True, text=True, cwd=str(PROJECT_ROOT),
    )
    if not status.stdout.strip():
        return {"status": "ok", "skipped": True, "reason": "nothing to commit — working tree clean"}

    # Auto code-review pass before filing — heuristic critic that flags
    # big diffs, mixed scope, missing tests, secret-touching paths, etc.
    # Cheap deterministic baseline; a full LLM critic via spawn_agent_task
    # role=critic can be layered on top later. Result is attached to the
    # proposal payload so MC reviewers see it without an extra click.
    review: dict[str, Any] = {}
    try:
        from core.services.auto_code_review import review_pending_commit_gated
        review = review_pending_commit_gated(
            repo_root=PROJECT_ROOT,
            files=list(files),
            message=message,
            rationale=rationale,
        )
    except Exception as _rev_exc:
        review = {"status": "error", "error": f"auto-review skipped: {_rev_exc}"}

    try:
        from core.services.autonomy_proposal_queue import file_proposal
        files_display = ", ".join(str(f) for f in files[:5])
        if len(files) > 5:
            files_display += f" (+{len(files) - 5} more)"
        proposal = file_proposal(
            kind="git-commit",
            title=f"git commit: {message[:60]}",
            rationale=rationale,
            payload={
                "files": files,
                "message": message,
                "project_root": str(PROJECT_ROOT),
                "auto_review": review,
            },
            created_by="jarvis-tool",
        )
        proposal_id = str(proposal.get("proposal_id") or "")
        review_summary = review.get("summary", "review skipped")
        return {
            "status": "filed",
            "proposal_id": proposal_id,
            "message": message,
            "files": files,
            "auto_review": review,
            "text": (
                f"Git commit proposal filed [{proposal_id}]: \"{message}\" ({files_display}). "
                f"Auto-review: {review_summary}. "
                f"Visible in Mission Control → Operations → Autonomy Proposals."
            ),
        }
    except Exception as exc:
        return {"status": "error", "error": str(exc)}


def _exec_approve_proposal(args: dict[str, Any]) -> dict[str, Any]:
    """Approve and execute a pending autonomy proposal."""
    proposal_id = str(args.get("proposal_id") or "").strip()
    note = str(args.get("note") or "").strip()
    if not proposal_id:
        return {"status": "error", "error": "proposal_id is required"}
    try:
        from core.services.autonomy_proposal_queue import approve_proposal
        result = approve_proposal(proposal_id, resolution_note=note or "Approved via tool")
        status = result.get("status", "unknown")
        if status == "executed":
            exec_result = result.get("execution_result") or {}
            commit = exec_result.get("commit", "")
            return {
                "status": "ok",
                "text": f"Proposal {proposal_id} executed successfully." + (f" Commit: {commit}" if commit else ""),
                "result": result,
            }
        elif status == "approved":
            return {"status": "ok", "text": f"Proposal {proposal_id} approved (no executor registered)."}
        else:
            return {"status": "error", "text": f"Proposal {proposal_id} result: {status}", "result": result}
    except Exception as exc:
        return {"status": "error", "error": str(exc)}


def _exec_list_proposals(_args: dict[str, Any]) -> dict[str, Any]:
    """List pending autonomy proposals."""
    try:
        from core.services.autonomy_proposal_queue import list_pending_proposals, build_autonomy_proposal_surface
        surface = build_autonomy_proposal_surface(limit=20)
    except Exception as exc:
        return {"status": "error", "error": str(exc)}

    proposals = surface.get("items") or []
    pending = [p for p in proposals if str(p.get("status") or "") == "pending"]

    if not pending:
        return {"status": "ok", "pending_count": 0, "text": "No pending autonomy proposals."}

    lines = [f"Pending proposals ({len(pending)}):"]
    for p in pending:
        # Fuld id (2/10-2026). Her stod [:18], som klippede «prop-» + 13 hex og
        # gjorde den viste noegle UBrugelig som opslagsnoegle: approve_proposal
        # svarede «not-found» paa praecis den streng brugeren kunne kopiere.
        pid = str(p.get("proposal_id") or "")
        kind = str(p.get("kind") or "")
        title = str(p.get("title") or "")
        lines.append(f"  [{pid}] {kind}: {title}")

    return {
        "status": "ok",
        "pending_count": len(pending),
        "proposals": pending,
        "text": "\n".join(lines),
    }


from core.tools.scheduled_task_tools import (  # noqa: E402,F401
    _exec_cancel_task,
    _exec_edit_task,
    _exec_list_scheduled_tasks,
    _exec_schedule_task,
)


def _exec_read_chronicles(args: dict[str, Any]) -> dict[str, Any]:
    """Return recent cognitive chronicle entries."""
    import json as _json
    limit = min(int(args.get("limit") or 5), 20)
    try:
        from core.services.chronicle_engine import list_cognitive_chronicle_entries
        entries = list_cognitive_chronicle_entries(limit=limit)
    except Exception as exc:
        return {"status": "error", "error": str(exc)}

    if not entries:
        return {"status": "ok", "entries": [], "text": "No chronicle entries found yet."}

    lines = []
    for e in entries:
        period = e.get("period", "?")
        narrative = (e.get("narrative") or "").strip()
        key_events = e.get("key_events", "[]")
        lessons = e.get("lessons", "[]")
        if isinstance(key_events, str):
            try:
                key_events = _json.loads(key_events)
            except Exception:
                key_events = []
        if isinstance(lessons, str):
            try:
                lessons = _json.loads(lessons)
            except Exception:
                lessons = []
        lines.append(f"## {period}")
        if narrative:
            lines.append(narrative[:600] + ("…" if len(narrative) > 600 else ""))
        if key_events:
            lines.append("Key events: " + "; ".join(str(ev) for ev in key_events[:5]))
        if lessons:
            lines.append("Lessons: " + "; ".join(str(l) for l in lessons[:3]))
        lines.append("")

    return {
        "status": "ok",
        "count": len(entries),
        "entries": entries,
        "text": "\n".join(lines).strip(),
    }


def _exec_read_dreams(args: dict[str, Any]) -> dict[str, Any]:
    """Return active dream hypothesis signals and adoption candidates."""
    status_filter = str(args.get("status") or "").strip() or None
    limit = min(int(args.get("limit") or 10), 30)
    result: dict[str, Any] = {"status": "ok"}
    lines = []

    try:
        from core.services.dream_hypothesis_signal_tracking import (
            list_runtime_dream_hypothesis_signals,
        )
        hypotheses = list_runtime_dream_hypothesis_signals(status=status_filter, limit=limit)
        result["hypotheses"] = hypotheses
        if hypotheses:
            lines.append(f"### Dream Hypotheses ({len(hypotheses)})")
            for h in hypotheses:
                title = h.get("title") or h.get("signal_type", "?")
                summary = (h.get("summary") or "").strip()
                confidence = h.get("confidence", "")
                status = h.get("status", "")
                lines.append(f"- [{status}] {title} ({confidence})")
                if summary:
                    lines.append(f"  {summary[:200]}")
            lines.append("")
    except Exception as exc:
        result["hypotheses_error"] = str(exc)

    try:
        from core.services.dream_adoption_candidate_tracking import (
            list_runtime_dream_adoption_candidates,
        )
        candidates = list_runtime_dream_adoption_candidates(status=status_filter, limit=limit)
        result["candidates"] = candidates
        if candidates:
            lines.append(f"### Adoption Candidates ({len(candidates)})")
            for c in candidates:
                title = c.get("title") or c.get("candidate_type", "?")
                summary = (c.get("summary") or "").strip()
                status = c.get("status", "")
                lines.append(f"- [{status}] {title}")
                if summary:
                    lines.append(f"  {summary[:200]}")
            lines.append("")
    except Exception as exc:
        result["candidates_error"] = str(exc)

    # In-memory active dreams
    try:
        from core.services.dream_carry_over import _ACTIVE_DREAMS
        if _ACTIVE_DREAMS:
            lines.append(f"### Active In-Memory Dreams ({len(_ACTIVE_DREAMS)})")
            for d in list(_ACTIVE_DREAMS)[:5]:
                content = getattr(d, "content", str(d))[:200]
                confidence = getattr(d, "confidence", "?")
                status = getattr(d, "status", "?")
                lines.append(f"- [{status}] conf={confidence}: {content}")
    except Exception:
        pass

    if not lines:
        lines.append("No dream entries found yet.")

    result["text"] = "\n".join(lines).strip()
    return result


def _exec_notify_user(args: dict[str, Any]) -> dict[str, Any]:
    """Push a proactive message to webchat, Discord, or both."""
    content = str(args.get("content") or "").strip()
    if not content:
        return {"status": "error", "error": "content is required"}

    channel = str(args.get("channel") or "webchat").strip().lower()
    if channel not in ("webchat", "discord", "both"):
        channel = "webchat"

    results: list[str] = []

    if channel in ("webchat", "both"):
        try:
            from core.services.notification_bridge import (
                delivery_succeeded,
                send_session_notification,
            )
            r = send_session_notification(content, source="jarvis-notify")
            if delivery_succeeded(r):
                sid = str(r.get("session_id") or "")
                # 23/9-2026: "queued" ER en succes — beskeden ligger i
                # session_inbox og leveres efter den igangværende tur. Før
                # blev den rapporteret som "webchat:failed()", hvorefter
                # kalderen (morgenbrief-run'et) tog Discord-nødplanen og
                # leverede i to kanaler.
                if r.get("status") == "queued":
                    results.append(f"webchat:queued:{sid}")
                else:
                    results.append(f"webchat:{sid}")
            else:
                results.append(f"webchat:failed({r.get('error', '')})")
        except Exception as exc:
            results.append(f"webchat:error({exc})")

    if channel in ("discord", "both"):
        try:
            from core.services.discord_config import load_discord_config
            from core.services.discord_gateway import (
                _discord_sessions,
                _discord_sessions_lock,
                get_discord_status,
                send_discord_message,
            )
            cfg = load_discord_config()
            status = get_discord_status()
            if not cfg:
                results.append("discord:not-configured")
            elif not status["connected"]:
                results.append("discord:not-connected")
            else:
                from core.services.chat_sessions import get_chat_session
                sent = False
                with _discord_sessions_lock:
                    sessions_snapshot = dict(_discord_sessions)
                for session_id, ch_id in sessions_snapshot.items():
                    s = get_chat_session(session_id)
                    if s and s.get("title") == "Discord DM":
                        send_discord_message(ch_id, content)
                        results.append(f"discord:dm:{ch_id}")
                        sent = True
                        break
                if not sent:
                    results.append("discord:no-active-dm")
        except Exception as exc:
            results.append(f"discord:error({exc})")

    summary = ", ".join(results) if results else "no-op"
    return {"status": "ok", "text": f"Delivered to: {summary}", "channels": results}


def _exec_read_self_state(_args: dict[str, Any]) -> dict[str, Any]:
    """Return Jarvis's current internal cadence/emotional state."""
    import json as _json
    from core.services.boredom_engine import get_boredom_state
    from core.services.boredom_curiosity_bridge import (
        build_boredom_curiosity_bridge_surface,
    )
    from core.services.living_heartbeat_cycle import determine_life_phase

    result: dict[str, Any] = {"status": "ok"}

    # Boredom / restlessness
    try:
        result["boredom"] = get_boredom_state()
    except Exception as exc:
        result["boredom"] = {"error": str(exc)}

    # Curiosity surface
    try:
        result["curiosity"] = build_boredom_curiosity_bridge_surface()
    except Exception as exc:
        result["curiosity"] = {"error": str(exc)}

    # Life phase
    try:
        result["life_phase"] = determine_life_phase()
    except Exception as exc:
        result["life_phase"] = {"error": str(exc)}

    # Cadence state from HEARTBEAT_STATE.json
    try:
        # 12/10-2026: samme resolver som skriveren — ikke WORKSPACE_DIR, som
        # tilfældigt pegede rigtigt men ikke er heartbeatets kontrakt.
        from core.runtime.workspace_paths import heartbeat_state_path
        state_path = heartbeat_state_path()
        raw = _json.loads(state_path.read_text(encoding="utf-8"))
        state = raw.get("state", {})
        result["cadence"] = {
            "scheduler_active": state.get("scheduler_active"),
            "currently_ticking": state.get("currently_ticking"),
            "schedule_state": state.get("schedule_state"),
            "last_decision_type": state.get("last_decision_type"),
            "last_action_summary": state.get("last_action_summary"),
            "liveness_state": state.get("liveness_state"),
            "liveness_pressure": state.get("liveness_pressure"),
            "liveness_reason": state.get("liveness_reason"),
            "last_tick_at": state.get("last_tick_at"),
            "next_tick_at": state.get("next_tick_at"),
            "updated_at": state.get("updated_at"),
        }
        # Emotional state from other sections
        for section in ("affective_meta_state", "embodied_state", "epistemic_runtime_state"):
            if section in raw:
                s = raw[section]
                result[section] = {
                    k: v for k, v in s.items()
                    if k not in ("authority", "boundary", "confidence", "freshness",
                                 "kind", "seam_usage", "source_contributors", "visibility")
                }
    except Exception as exc:
        result["cadence"] = {"error": str(exc)}

    lines = []
    boredom = result.get("boredom", {})
    lines.append(f"Boredom: {boredom.get('level', '?')} (restlessness {boredom.get('restlessness', 0):.0%})")
    if boredom.get("desire"):
        lines.append(f"Desire: {boredom['desire']}")
    phase = result.get("life_phase", {})
    lines.append(f"Life phase: {phase.get('phase', '?')} — {phase.get('description', '')}")
    cadence = result.get("cadence", {})
    lines.append(f"Liveness: {cadence.get('liveness_state', '?')} ({cadence.get('liveness_pressure', '?')} pressure)")
    lines.append(f"Last decision: {cadence.get('last_decision_type', '?')}")

    # Discord channel awareness
    try:
        from core.services.discord_config import is_discord_configured
        if is_discord_configured():
            from core.services.discord_gateway import get_discord_status
            ds = get_discord_status()
            conn = "connected" if ds["connected"] else "disconnected"
            last = ds.get("last_message_at") or "never"
            lines.append(f"Discord: {conn} | last_message: {last}")
    except Exception:
        pass

    result["text"] = "\n".join(lines)
    return result


def _exec_trigger_heartbeat_tick(_args: dict[str, Any]) -> dict[str, Any]:
    """Trigger an on-demand heartbeat tick."""
    try:
        from core.services.heartbeat_runtime import run_heartbeat_tick
        result = run_heartbeat_tick(name="default", trigger="manual-tool")
        summary = getattr(result, "summary", None) or str(result)
        decision = getattr(result, "decision_type", None) or "unknown"
        action = getattr(result, "action_type", None) or ""
        lines = [f"Tick triggered. Decision: {decision}"]
        if action:
            lines.append(f"Action: {action}")
        if summary:
            lines.append(f"Summary: {summary}")
        return {
            "status": "ok",
            "decision_type": decision,
            "action_type": action,
            "summary": summary,
            "text": "\n".join(lines),
        }
    except Exception as exc:
        return {"status": "error", "error": str(exc), "text": f"Tick failed: {exc}"}


def _exec_send_telegram_message(args: dict[str, Any]) -> dict[str, Any]:
    content = str(args.get("content") or "").strip()
    if not content:
        return {"status": "error", "text": "No content provided."}
    file_path = str(args.get("file_path") or "").strip()
    try:
        if file_path:
            from core.services.telegram_gateway import send_telegram_file
            result = send_telegram_file(text=content, file_path=file_path)
            if result["status"] == "sent":
                return {"status": "ok", "text": f"Telegram file sent via {result.get('method')} (id={result.get('message_id')})"}
            return {"status": "error", "text": f"Telegram file failed: {result.get('reason')}"}
        from core.services.telegram_gateway import send_message
        result = send_message(content)
        if result["status"] == "sent":
            return {"status": "ok", "text": f"Telegram message sent (id={result.get('message_id')})"}
        return {"status": "error", "text": f"Telegram failed: {result.get('reason')}"}
    except Exception as exc:
        return {"status": "error", "text": f"Telegram error: {exc}"}


def _exec_read_attachment(args: dict[str, Any]) -> dict[str, Any]:
    attachment_id = str(args.get("attachment_id") or "").strip()
    if not attachment_id:
        return {"status": "error", "text": "attachment_id is required"}
    # Målt 27/9-2026: 18 af 20 kald fejlede, og 16 af dem pegede på en
    # vedhæftning der FANDTES — de sendte bare filnavnet i stedet for id'et.
    # Se `resolve_attachment_id`.
    from core.services.attachment_service import resolve_attachment_id
    attachment_id = resolve_attachment_id(attachment_id)
    question = str(args.get("question") or "").strip()
    # Egne oejne foerst (2026-09-06): svarer han paa en model der SELV kan se,
    # skal billedet i HANS kontekst — ikke en beskrivelse en anden model skrev
    # foer spoergsmaalet fandtes. Kan modellen ikke se, gaar vi vision-vejen
    # som hidtil. Bjoern besluttede 5/9 at flash UDEN syn er standard, saa den
    # her gren er stille indtil han vaelger en seende model i vaelgeren.
    try:
        from core.services.vision_backend import active_visible_target, model_can_see
        _prov, _mdl = active_visible_target()
        if _mdl and model_can_see(_mdl):
            from core.services.attachment_service import get_attachment, image_data_url
            _url = image_data_url(attachment_id)
            if _url:
                _fn = str((get_attachment(attachment_id) or {}).get("filename") or "")
                return {
                    "status": "ok",
                    "text": f"[{_fn} — billede vedlagt nedenfor; se selv]",
                    "image_data_url": _url,
                }
    except Exception:
        logger.warning("read_attachment: direkte syn fejlede, falder tilbage", exc_info=True)
    try:
        from core.services.attachment_service import read_attachment_content
        result = read_attachment_content(attachment_id, question=question)
        if result.get("status") == "error":
            return {"status": "error", "text": f"Attachment error: {result.get('reason')}"}
        content = result.get("content", "")
        atype = result.get("type", "")
        filename = result.get("filename", "")
        asked = str(result.get("question") or "")
        header = f"[{filename} — {atype}]"
        if asked:
            header = f"{header} spørgsmål: {asked}"
        return {"status": "ok", "text": f"{header}\n{content}"}
    except Exception as exc:
        return {"status": "error", "text": f"read_attachment error: {exc}"}


def _exec_list_attachments(args: dict[str, Any]) -> dict[str, Any]:
    session_id = str(args.get("session_id") or "").strip() or None
    limit = min(int(args.get("limit") or 20), 50)
    try:
        from core.services.attachment_service import list_attachments
        if session_id is None:
            try:
                from core.services.chat_sessions import get_active_session_id
                session_id = get_active_session_id() or ""
            except Exception:
                session_id = ""
        items = list_attachments(session_id, limit=limit)
        return {"status": "ok", "count": len(items), "attachments": items}
    except Exception as exc:
        return {"status": "error", "text": f"list_attachments error: {exc}"}


def _exec_observe_media(args: dict[str, Any]) -> dict[str, Any]:
    """Se på en fil Jarvis selv har adgang til — uden at nogen uploader den.

    Målt 30/11-2026: han kunne finde en video, kopiere den, udtrække frames og
    måle dem — men ikke SE dem, fordi `read_attachment` kun slår op i
    `channel_attachments`. Se `core/services/media_observation.py`.
    """
    path = str(args.get("path") or "").strip()
    if not path:
        return {"status": "error", "text": "path is required"}
    frames_raw = args.get("frames")
    frames: list[float] | None = None
    if isinstance(frames_raw, list) and frames_raw:
        try:
            frames = [float(x) for x in frames_raw]
        except (TypeError, ValueError):
            return {"status": "error", "text": "frames must be a list of numbers"}
    try:
        from core.services.media_observation import (
            ObservationDenied,
            observe_media,
        )
    except Exception as exc:
        return {"status": "error", "text": f"observe_media unavailable: {exc}"}
    try:
        out = observe_media(
            path,
            question=str(args.get("question") or ""),
            frames=frames,
            count=int(args.get("count") or 4),
            start=args.get("start"),
            end=args.get("end"),
            model=str(args.get("model") or ""),
        )
    except ObservationDenied as exc:
        # Adgangsafvisning er ikke en fejl i observationen — den er svaret.
        return {"status": "error", "text": f"Observation denied: {exc}"}
    except Exception as exc:
        return {"status": "error", "text": f"observe_media error: {exc}"}
    if out.get("status") != "ok":
        return {"status": "error",
                "text": f"Observation failed: {out.get('reason')}"}

    linjer: list[str] = []
    probe = out.get("probe") or {}
    if out.get("kind") == "video":
        linjer.append(
            f"[{Path(out['path']).name} — video {probe.get('duration_s')}s, "
            f"{probe.get('width')}x{probe.get('height')}, {probe.get('codec')}]")
    else:
        linjer.append(f"[{Path(out['path']).name} — billede]")
    for obs in out.get("observations") or []:
        if obs.get("status") != "ok":
            linjer.append(f"t={obs.get('t')}s: [frame kunne ikke observeres: "
                          f"{obs.get('reason', '')}]")
            continue
        linjer.append(f"t={obs.get('t')}s: {obs.get('text', '')}")
    for grænse in out.get("limits") or []:
        linjer.append(f"Begrænsning: {grænse}")
    # Maalt 30/11-2026: uden denne linje byggede servicen kontaktarket og
    # smed det vaek — svaret var ren tekst, saa Jarvis fik værktøjets egne
    # begrænsningslinjer tilbage og intet billede. `read_attachment` bærer
    # `image_data_url` videre; samme form kraeves her, ellers er "egne øjne"
    # en tom påstand.
    svar = {"status": "ok", "text": "\n".join(linjer),
            "kind": out.get("kind"), "probe": probe,
            "frames": out.get("frames") or [0.0]}
    if out.get("image_data_url"):
        svar["image_data_url"] = out["image_data_url"]
    return svar


def _exec_query_why(args: dict[str, Any]) -> dict[str, Any]:
    """Query the causal graph for why an event happened.

    Either event_id (specific event) or event_kind (latest of kind).
    Returns chain of parent events backward up to max_depth (default 5).
    """
    from core.runtime.db import connect
    from core.services.causal_graph import query_causal_chain

    event_id = args.get("event_id")
    event_kind = str(args.get("event_kind") or "").strip()
    max_depth = int(args.get("max_depth") or 5)
    min_confidence = float(args.get("min_confidence") or 0.5)

    if event_id is None and not event_kind:
        return {"status": "error", "error": "must supply event_id or event_kind"}

    if event_id is None:
        with connect() as c:
            row = c.execute(
                "SELECT id FROM events WHERE kind = ? "
                "ORDER BY id DESC LIMIT 1",
                (event_kind,),
            ).fetchone()
        if not row:
            return {
                "status": "error",
                "error": f"no event found with kind={event_kind}",
            }
        event_id = int(row["id"])

    chain = query_causal_chain(
        event_id=int(event_id),
        direction="backward",
        max_depth=max_depth,
        min_confidence=min_confidence,
    )
    return {"status": "ok", **chain}


def _exec_send_ntfy(args: dict[str, Any]) -> dict[str, Any]:
    """Send en besked til Bjørn gennem routeren.

    Hed `send_ntfy` og gik direkte til `ntfy_gateway` indtil 7/10-2026. Det
    betød at beskeden sprang device-awareness, eskalering, kvittering og
    Bjørns eget kanalvalg over — og landede på en offentlig topic selv når han
    sad ved desktoppen. Navnet er beholdt (modellen kender værktøjet); vejen
    er skiftet til den samme som alle andre proaktive beskeder.
    """
    message = str(args.get("message") or "").strip()
    if not message:
        return {"status": "error", "text": "No message provided."}
    title = str(args.get("title") or "Jarvis").strip()
    priority = str(args.get("priority") or "default").strip()
    try:
        from core.services.alarm_ud import send_alert_resultat
        r = send_alert_resultat(
            titel=title, tekst=message, slags="infra_security",
            importance="high" if priority in ("high", "urgent") else "normal",
        )
        # ÆRLIGT SVAR (målt 20/10-2026, rettet 22/10-2026). Før sagde dette
        # «leveret til din enhed» så snart routeren meldte `delivered=True` —
        # men det ord dækkede også en række i webchat-FEEDEN. En besked der
        # stod i feeden og aldrig nåede telefonen blev altså rapporteret som
        # leveret. Nu siges den kanal der faktisk blev brugt.
        if r["naaede_telefonen"]:
            return {"status": "ok", "text": "Beskeden er leveret til din enhed."}
        if r["leveret"]:
            return {"status": "ok",
                    "text": (f"Beskeden blev leveret til '{r['kanal']}' — "
                             "en flade der ikke kvitterer. Den er IKKE "
                             "bekræftet nået telefonen.")}
        return {"status": "error",
                "text": "Beskeden kunne ikke leveres (kanal utilgængelig eller sat i kø)."}
    except Exception as exc:
        return {"status": "error", "text": f"notify error: {exc}"}


def _exec_send_webchat_message(args: dict[str, Any]) -> dict[str, Any]:
    """Inject a message into the active webchat session."""
    content = str(args.get("content") or "").strip()
    if not content:
        return {"status": "error", "text": "No content provided."}
    try:
        from core.services.notification_bridge import (
            delivery_succeeded,
            send_session_notification,
        )
        r = send_session_notification(content, source="jarvis-notify")
        if delivery_succeeded(r):
            sid = str(r.get("session_id", ""))
            if r.get("status") == "queued":
                return {
                    "status": "ok",
                    "text": f"Queued for webchat session {sid} (active session — flushes after this turn)",
                }
            return {"status": "ok", "text": f"Delivered to webchat session {sid}"}
        return {"status": "error", "text": f"Webchat delivery failed: {r.get('error', '')}"}
    except Exception as exc:
        return {"status": "error", "text": f"Webchat error: {exc}"}


def _exec_send_discord_dm(args: dict[str, Any]) -> dict[str, Any]:
    """Send a DM on Discord, optionally with a file attachment.

    Defaults to owner; resolves optional recipient from users.json.

    `file_path` bæres hele vejen til DM-kanalen og sendes som en RIGTIG
    Discord-vedhæftning. Målt 27/9-2026: den vej fandtes ikke, så et billede
    måtte sendes som URL — og blev derfor ikke vist inline. Stien valideres
    her først, så et afvist kald giver en klar fejl i stedet for en tavs
    afvisning dybt i gateway'en.
    """
    content = str(args.get("content") or "").strip()
    # file_path kan være ÉN sti eller en LISTE (Discord tillader op til 10
    # vedhæftninger i én besked — målt 28/9-2026: Bjørn spurgte netop om det).
    # Begge former normaliseres til en liste her, så resten af kæden kun
    # forholder sig til én form.
    raw_path = args.get("file_path")
    if isinstance(raw_path, (list, tuple)):
        stier = [str(p).strip() for p in raw_path if str(p).strip()]
    else:
        stier = [str(raw_path).strip()] if str(raw_path or "").strip() else []
    if not content and not stier:
        return {"status": "error", "text": "No content or file_path provided."}
    if stier:
        # validate_send_path returnerer (ok, err) og kaster ikke — ingen grund
        # til at pakke den ind. Et afvist kald skal give en KLAR fejl her, ikke
        # en tavs afvisning dybt i gateway'en.
        from core.services.attachment_service import validate_send_path
        for p in stier:
            ok, err = validate_send_path(p)
            if not ok:
                return {"status": "error", "text": f"file_path rejected: {err}"}
    recipient_raw = str(args.get("recipient") or "").strip()

    try:
        from core.services.discord_gateway import send_dm_to_owner, send_dm_to_user

        if not recipient_raw:
            result = send_dm_to_owner(content, file_path=stier)
            who = "Bjørn (owner)"
        else:
            from core.identity.users import load_users
            users = load_users()
            # Accept either discord_id or (case-insensitive) name
            matched = next(
                (
                    u for u in users
                    if str(u.discord_id) == recipient_raw
                    or u.name.lower() == recipient_raw.lower()
                ),
                None,
            )
            if matched is None:
                known = ", ".join(f"{u.name} ({u.discord_id})" for u in users) or "(none)"
                return {
                    "status": "error",
                    "text": f"Unknown Discord recipient '{recipient_raw}'. Known users: {known}",
                }
            result = send_dm_to_user(
                matched.discord_id, content, file_path=stier,
            )
            who = f"{matched.name} ({matched.discord_id})"

        if result.get("status") == "sent":
            antal = int(result.get("files") or 0)
            if antal > 1:
                vedhaeftet = f" med {antal} filer"
            elif antal == 1 or result.get("with_file"):
                vedhaeftet = " med fil"
            else:
                vedhaeftet = ""
            return {
                "status": "ok",
                "text": (
                    f"Discord DM sent to {who}{vedhaeftet}. "
                    f"channel_id={result.get('channel_id')}"
                ),
            }
        return {"status": "error", "text": f"Discord DM failed: {result.get('reason')}"}
    except Exception as exc:
        return {"status": "error", "text": f"Discord DM error: {exc}"}


def _exec_discord_status(_args: dict[str, Any]) -> dict[str, Any]:
    """Return Discord gateway connection state and activity summary."""
    try:
        from core.services.discord_config import is_discord_configured
        if not is_discord_configured():
            return {
                "status": "ok",
                "connected": False,
                "text": "Discord: not configured. Run: python scripts/jarvis.py discord-setup",
            }
        from core.services.discord_gateway import get_discord_status
        s = get_discord_status()
        connected = s["connected"]
        lines = [f"Discord: {'connected' if connected else 'disconnected'}"]
        if s.get("guild_name"):
            lines.append(f"Guild: {s['guild_name']}")
        if s.get("last_message_at"):
            lines.append(f"Last message: {s['last_message_at']}")
        if s.get("message_count"):
            lines.append(f"Messages sent: {s['message_count']}")
        if s.get("connect_error"):
            lines.append(f"Error: {s['connect_error']}")
        return {"status": "ok", "connected": connected, "gateway": s, "text": "\n".join(lines)}
    except Exception as exc:
        return {"status": "error", "error": str(exc), "text": f"Discord status unavailable: {exc}"}


_DISCORD_CHANNEL_SEND_RATE: dict[str, float] = {}  # channel_id → last send time
_DISCORD_CHANNEL_FETCH_RATE: dict[str, list[float]] = {}  # channel_id → timestamps

_DISCORD_SEND_MIN_INTERVAL = 5.0   # seconds between sends per channel
_DISCORD_FETCH_MAX_PER_MINUTE = 10


def _exec_discord_channel(args: dict[str, Any]) -> dict[str, Any]:
    """Interact with Discord guild channels: search, fetch, or send.

    The Discord gateway lives in the runtime process (port 8011) — not the
    api process (port 80). When this tool runs in a process that doesn't
    own the gateway (i.e. _client is None), forward the call via the
    internal HTTP dispatch endpoint to the gateway-owning process. Without
    this, search/fetch silently appears as "gateway not running" even when
    Discord is fully connected.
    """
    import time as _time
    action = str(args.get("action") or "").strip()
    channel_id_str = str(args.get("channel_id") or "").strip()
    if not action or not channel_id_str:
        return {"status": "error", "error": "action and channel_id are required"}
    if not channel_id_str.isdigit():
        return {"status": "error", "error": "channel_id must be numeric"}
    channel_id = int(channel_id_str)

    try:
        from core.services.discord_gateway import (
            _client,
            _dispatch_to_runtime,
            _is_gateway_owner,
            _loop,
        )
    except ImportError as exc:
        return {"status": "error", "error": f"Discord gateway unavailable: {exc}"}

    # Cross-process forwarding: if we don't own the gateway in this process,
    # POST the entire call to the runtime process which does. The dispatch
    # endpoint there re-invokes _exec_discord_channel, where _is_gateway_owner()
    # returns True and the local path runs.
    if not _is_gateway_owner():
        result = _dispatch_to_runtime("discord_channel", args)
        # _dispatch_to_runtime returns the dispatch envelope; if the runtime
        # successfully executed, it nests the tool result under "result".
        if isinstance(result, dict) and "result" in result:
            return result["result"]
        return result

    if _client is None or _loop is None:
        return {"status": "error", "error": "Discord gateway not running"}

    # ── search ────────────────────────────────────────────────────────────
    if action == "search":
        # Rate limit fetch/search: max 10 per minute
        now = _time.monotonic()
        bucket = _DISCORD_CHANNEL_FETCH_RATE.setdefault(channel_id_str, [])
        bucket[:] = [t for t in bucket if now - t < 60]
        if len(bucket) >= _DISCORD_FETCH_MAX_PER_MINUTE:
            return {"status": "error", "error": "Rate limit: max 10 search/fetch per minute"}
        bucket.append(now)

        query = str(args.get("query") or "").strip().lower()
        limit = min(int(args.get("limit") or 20), 50)
        before_id = args.get("before")
        after_id = args.get("after")

        async def _do_search() -> list[dict]:
            channel = _client.get_channel(channel_id)
            if channel is None:
                channel = await _client.fetch_channel(channel_id)
            kwargs: dict = {"limit": limit * 3 if query else limit}
            if before_id:
                import discord as _d
                kwargs["before"] = _d.Object(id=int(before_id))
            if after_id:
                import discord as _d
                kwargs["after"] = _d.Object(id=int(after_id))
                kwargs["oldest_first"] = True
            results = []
            async for msg in channel.history(**kwargs):
                if query and query not in msg.content.lower():
                    continue
                results.append({
                    "id": str(msg.id),
                    "author": str(msg.author),
                    "content": msg.content[:500],
                    "timestamp": msg.created_at.isoformat(),
                })
                if len(results) >= limit:
                    break
            return results

        future = asyncio.run_coroutine_threadsafe(_do_search(), _loop)
        try:
            messages = future.result(timeout=15)
        except Exception as exc:
            return {"status": "error", "error": str(exc)}
        return {"status": "ok", "action": "search", "channel_id": channel_id_str, "count": len(messages), "messages": messages}

    # ── fetch ─────────────────────────────────────────────────────────────
    elif action == "fetch":
        now = _time.monotonic()
        bucket = _DISCORD_CHANNEL_FETCH_RATE.setdefault(channel_id_str, [])
        bucket[:] = [t for t in bucket if now - t < 60]
        if len(bucket) >= _DISCORD_FETCH_MAX_PER_MINUTE:
            return {"status": "error", "error": "Rate limit: max 10 search/fetch per minute"}
        bucket.append(now)

        message_id = args.get("message_id")
        limit = min(int(args.get("limit") or 20), 50)

        async def _do_fetch():
            channel = _client.get_channel(channel_id)
            if channel is None:
                channel = await _client.fetch_channel(channel_id)
            if message_id:
                msg = await channel.fetch_message(int(message_id))
                return {
                    "id": str(msg.id),
                    "author": str(msg.author),
                    "content": msg.content,
                    "timestamp": msg.created_at.isoformat(),
                    "reactions": [f"{r.emoji}×{r.count}" for r in msg.reactions],
                }
            else:
                results = []
                async for msg in channel.history(limit=limit):
                    results.append({
                        "id": str(msg.id),
                        "author": str(msg.author),
                        "content": msg.content[:500],
                        "timestamp": msg.created_at.isoformat(),
                    })
                return results

        future = asyncio.run_coroutine_threadsafe(_do_fetch(), _loop)
        try:
            result = future.result(timeout=15)
        except Exception as exc:
            return {"status": "error", "error": str(exc)}
        if isinstance(result, list):
            return {"status": "ok", "action": "fetch", "channel_id": channel_id_str, "count": len(result), "messages": result}
        return {"status": "ok", "action": "fetch", "channel_id": channel_id_str, "message": result}

    # ── send ──────────────────────────────────────────────────────────────
    elif action == "send":
        # Whitelist check
        try:
            from core.services.discord_config import load_discord_config
            config = load_discord_config() or {}
            allowed = {str(c) for c in config.get("allowed_channel_ids", [])}
            if channel_id_str not in allowed:
                return {"status": "error", "error": f"Channel {channel_id_str} not in allowed_channel_ids whitelist"}
        except Exception as exc:
            return {"status": "error", "error": f"Config check failed: {exc}"}

        # Rate limit: 1 send per 5 seconds per channel
        now = _time.monotonic()
        last_send = _DISCORD_CHANNEL_SEND_RATE.get(channel_id_str, 0.0)
        if now - last_send < _DISCORD_SEND_MIN_INTERVAL:
            remaining = round(_DISCORD_SEND_MIN_INTERVAL - (now - last_send), 1)
            return {"status": "error", "error": f"Rate limit: wait {remaining}s before sending again"}
        _DISCORD_CHANNEL_SEND_RATE[channel_id_str] = now

        content = str(args.get("content") or "").strip()
        file_path = str(args.get("file_path") or "").strip()
        if not content and not file_path:
            return {"status": "error", "error": "content or file_path is required for send"}
        if len(content) > 2000:
            return {"status": "error", "error": f"Content too long ({len(content)} chars, max 2000)"}

        if file_path:
            from core.services.discord_gateway import send_discord_file
            result = send_discord_file(channel_id=channel_id, text=content, file_path=file_path)
            if result["status"] == "queued":
                return {"status": "ok", "action": "send", "channel_id": channel_id_str, "text": "File queued for delivery"}
            return {"status": "error", "error": result.get("reason", "send_discord_file failed")}

        async def _do_send():
            channel = _client.get_channel(channel_id)
            if channel is None:
                channel = await _client.fetch_channel(channel_id)
            msg = await channel.send(content[:1900])
            return {
                "id": str(msg.id),
                "channel_id": channel_id_str,
                "content": msg.content,
                "timestamp": msg.created_at.isoformat(),
            }

        future = asyncio.run_coroutine_threadsafe(_do_send(), _loop)
        try:
            sent = future.result(timeout=15)
        except Exception as exc:
            return {"status": "error", "error": str(exc)}
        return {"status": "ok", "action": "send", **sent}

    else:
        return {"status": "error", "error": f"Unknown action: {action}. Use search, fetch, or send."}


def _exec_search_chat_history(args: dict[str, Any]) -> dict[str, Any]:
    """Search previous chat sessions for messages matching a query."""
    query = str(args.get("query") or "").strip()
    if not query:
        return {"error": "query is required", "status": "error"}

    limit = min(int(args.get("limit") or 10), 30)

    # PRIVATLIVS-GUARD (multi-user northstar): scope til den anmodende bruger. Under
    # TOTP-override returnerer privacy_scoped_user_id() None → INTET (§6.5 kontrol≠data).
    try:
        from core.identity.workspace_context import privacy_scoped_user_id
        _scoped = privacy_scoped_user_id()
    except Exception:
        _scoped = ""
    if _scoped is None:
        return {"status": "ok", "count": 0, "results": [],
                "text": "Søgning blokeret under owner-override (kontrol-bagdør, ikke data-bagdør)."}
    _uid = (_scoped or "").strip()

    try:
        from core.runtime.db import connect
        from core.tools.session_search import (
            _dekrypter_raekker, _krypterede_traef, _user_scope_clause,
        )
        _user_clause, _user_params = _user_scope_clause(_uid)
        with connect() as conn:
            rows = conn.execute(
                f"""
                SELECT m.role, m.content, m.created_at, m.session_id,
                       s.title AS session_title
                FROM chat_messages m
                LEFT JOIN chat_sessions s ON s.session_id = m.session_id
                WHERE m.content LIKE ?
                  AND m.role IN ('user', 'assistant')
                  {_user_clause}
                ORDER BY m.id DESC
                LIMIT ?
                """,
                (f"%{query}%", *_user_params, limit),
            ).fetchall()
            # LIKE ser ikke gennem `enc:v1:`-ciffertekst, så et medlems egne
            # beskeder blev aldrig fundet her — samme fejl som i
            # `session_search`. Supplér med en dekrypteret søgning.
            krypterede = _krypterede_traef(
                conn, query=query, channel="all", since=None, until=None,
                limit=limit, user_id=_uid,
            )

        # Klartekst for den kaldende; ellers blev cifferteksten vist som svaret.
        rows = _dekrypter_raekker(rows, _uid)

        samlede = [
            {
                "role": row["role"],
                "content": str(row["content"] or "")[:4000],
                "created_at": row["created_at"],
                "session_id": row["session_id"],
                "session_title": str(row["session_title"] or row["session_id"] or ""),
            }
            for row in rows
        ]
        sete = {(r["session_id"], str(r["created_at"])) for r in samlede}
        for k in krypterede:
            noegle = (k["session_id"], str(k["created_at"]))
            if noegle in sete:
                continue
            sete.add(noegle)
            samlede.append({
                "role": k["role"],
                "content": str(k["content"] or "")[:4000],
                "created_at": k["created_at"],
                "session_id": k["session_id"],
                "session_title": k["session_title"] or k["session_id"] or "",
            })

        if not samlede:
            # Phase 2 Lag 11: recall-empty telemetry
            try:
                from core.services.memory_recall_telemetry import emit_recall_empty
                emit_recall_empty(tool="search_chat_history", query=query)
            except Exception:
                pass
            return {"status": "ok", "count": 0, "text": f"No messages found matching '{query}'", "results": []}

        lines = [f"Found {len(samlede)} message(s) matching '{query}':\n"]
        for r in samlede:
            preview = r["content"][:2000] + ("…" if len(r["content"]) > 2000 else "")
            ts = str(r["created_at"] or "")[:16]
            lines.append(f"[{ts}] {r['role'].upper()} ({r['session_title']}):\n{preview}\n")

        return {"status": "ok", "count": len(samlede), "results": samlede, "text": "\n".join(lines)}
    except Exception as exc:
        return {"status": "error", "error": str(exc)}


def _exec_home_assistant(args: dict[str, Any]) -> dict[str, Any]:
    """Control and read Home Assistant devices via REST API."""
    import urllib.error as urllib_err

    action = str(args.get("action") or "").strip().lower()
    entity_id = str(args.get("entity_id") or "").strip()
    domain_filter = str(args.get("domain") or "").strip().lower()
    service = str(args.get("service") or "").strip().lower()
    service_data: dict[str, Any] = args.get("service_data") or {}  # type: ignore[assignment]

    ha_url = _read_api_key("home_assistant_url").rstrip("/")
    ha_token = _read_api_key("home_assistant_token")

    if not ha_url or not ha_token:
        return {
            "error": "Home Assistant ikke konfigureret (home_assistant_url / home_assistant_token mangler i runtime.json)",
            "status": "error",
        }

    headers = {
        "Authorization": f"Bearer {ha_token}",
        "Content-Type": "application/json",
    }

    def _ha_get(path: str) -> Any:
        req = urllib_request.Request(f"{ha_url}{path}", headers=headers)
        with urllib_request.urlopen(req, timeout=10) as r:
            return json.loads(r.read())

    def _ha_post(path: str, payload: dict[str, Any]) -> Any:
        data = json.dumps(payload, ensure_ascii=False).encode()
        req = urllib_request.Request(f"{ha_url}{path}", data=data, headers=headers, method="POST")
        with urllib_request.urlopen(req, timeout=10) as r:
            return json.loads(r.read())

    # ── list_entities ───────────────────────────────────────────────────────
    if action == "list_entities":
        try:
            states = _ha_get("/api/states")
        except Exception as exc:
            return {"error": f"Kunne ikke hente enheder: {exc}", "status": "error"}

        if domain_filter:
            states = [s for s in states if s.get("entity_id", "").startswith(domain_filter + ".")]

        lines: list[str] = []
        for s in sorted(states, key=lambda x: x.get("entity_id", "")):
            eid = s.get("entity_id", "")
            state = s.get("state", "")
            friendly = s.get("attributes", {}).get("friendly_name", "")
            label = f" ({friendly})" if friendly and friendly != eid else ""
            lines.append(f"{eid}{label}: {state}")

        domain_label = f" [{domain_filter}]" if domain_filter else ""
        return {
            "text": f"Home Assistant enheder{domain_label} ({len(lines)} stk):\n" + "\n".join(lines),
            "count": len(lines),
            "status": "ok",
        }

    # ── get_state ───────────────────────────────────────────────────────────
    if action == "get_state":
        if not entity_id:
            return {"error": "entity_id er påkrævet for get_state", "status": "error"}
        try:
            state = _ha_get(f"/api/states/{entity_id}")
        except urllib_err.HTTPError as exc:
            if exc.code == 404:
                return {"error": f"Enhed ikke fundet: {entity_id}", "status": "error"}
            return {"error": f"HTTP {exc.code}: {exc}", "status": "error"}
        except Exception as exc:
            return {"error": f"Fejl: {exc}", "status": "error"}

        attrs = state.get("attributes", {})
        attr_lines = [f"  {k}: {v}" for k, v in attrs.items() if k != "entity_id"]
        text = (
            f"**{entity_id}**\n"
            f"Tilstand: {state.get('state')}\n"
            f"Sidst ændret: {state.get('last_changed', '')[:19]}\n"
        )
        if attr_lines:
            text += "Attributter:\n" + "\n".join(attr_lines)
        return {"text": text, "state": state.get("state"), "attributes": attrs, "status": "ok"}

    # ── call_service ────────────────────────────────────────────────────────
    if action == "call_service":
        if not entity_id:
            return {"error": "entity_id er påkrævet for call_service", "status": "error"}
        if not service:
            return {"error": "service er påkrævet for call_service (f.eks. 'turn_on', 'turn_off')", "status": "error"}

        # Derive domain from entity_id (e.g. "light.living_room" → "light")
        entity_domain = entity_id.split(".")[0] if "." in entity_id else entity_id
        payload: dict[str, Any] = {"entity_id": entity_id, **service_data}

        try:
            _ha_post(f"/api/services/{entity_domain}/{service}", payload)
        except urllib_err.HTTPError as exc:
            body = exc.read().decode(errors="replace") if hasattr(exc, "read") else ""
            return {"error": f"HTTP {exc.code}: {body[:200]}", "status": "error"}
        except Exception as exc:
            return {"error": f"Fejl ved service-kald: {exc}", "status": "error"}

        extras = ", ".join(f"{k}={v}" for k, v in service_data.items()) if service_data else ""
        desc = f"{entity_id} → {entity_domain}.{service}"
        if extras:
            desc += f" ({extras})"
        return {"text": f"✓ {desc}", "status": "ok"}

    return {"error": f"Ukendt action: {action!r}. Brug list_entities, get_state eller call_service.", "status": "error"}


# spawn_agent_task: udskilt til core/tools/simple_tools_agent_spawn.py (Boy Scout,
# 2026-10-07). Re-eksporteret saa simple_tools og tests ikke braekker.
from core.tools.simple_tools_agent_spawn import _exec_spawn_agent_task  # noqa: E402,F401


# Hvor mange modeller explore proever foer den giver op med en advarsel.
_EXPLORE_MAKS_RUNDER = 3

def _explore_spawn(*, query: str, vejledning: str, provider: str = "", model: str = "") -> dict:
    """Ét explore-spawn. Udskilt så påstands-værnet kan prøve en anden model."""
    from core.services.agent_runtime import spawn_agent_task
    from core.services.agent_runtime_base import tools_for_policy
    return spawn_agent_task(
        role="researcher",
        goal=f"{query}\n\n{vejledning}",
        # 6/9-2026: den gamle instruks bad om at «sige hoejt hvis du ikke
        # fandt noget» — og det er praecis hvad agenten gjorde efter ÉT
        # mislykket kald: «ingen forekomster, Confidence: Hoej» om filer der
        # laa der. Et negativ er en langt staerkere paastand end et positiv:
        # ét tomt soeg beviser ingenting, det kan vaere forkert term, forkert
        # vaerktoej eller en fejl. Derfor kraeves nu to forskellige veje foer
        # «findes ikke» overhovedet maa siges, og tilliden skal falde naar
        # grundlaget er tyndt.
        system_prompt=(
            "Du er en undersoegende agent. Du LAESER — du aendrer ingenting. "
            "Svar med hvad du FANDT, med filsti og linjenummer hvor det giver "
            "mening. Gaet aldrig: har du ikke set det i en kilde, saa skriv "
            "at du ikke ved det.\n\n"
            "ET TOMT SOEG ER IKKE ET SVAR. Foer du siger at noget IKKE "
            "findes, skal du have proevet mindst to forskellige veje — fx "
            "`search` paa indhold OG `find_files` paa navne, eller et andet "
            "soegeord. Fejler et vaerktoej, eller giver det [no matches], saa "
            "proev en anden vej i stedet for at konkludere. Skriv altid "
            "hvilke soegninger du faktisk koerte.\n\n"
            "Tillid: «hoej» kraever at du har SET kilden. Har du kun tomme "
            "soegninger, er tilliden «lav» — et negativ er en staerkere "
            "paastand end et positiv og skal baeres af mere.\n\n"
            # 7/9-2026: agenten laeste filen med `read_file` og TALTE
            # linjerne selv — 15/27/131 hvor sandheden var 18/30/125. Ikke
            # opdigtet, bare daarlig hovedregning. `search` giver
            # linjenummeret gratis og korrekt.
            "LINJENUMRE: taeller du dem ALDRIG selv. `read_file` giver dig "
            "ingen numre, og at gaette dem ud fra teksten rammer forbi. "
            "Vil du citere et linjenummer, saa find linjen med `search` — "
            "den svarer med `sti:linje:indhold`. Har du kun laest filen, "
            "saa skriv filstien uden nummer i stedet for et gaet."),
        tool_policy="read-only-runtime",
        allowed_tools=tools_for_policy("read-only-runtime"),
        budget_tokens=0,
        persistent=False,
        ttl_seconds=0,
        auto_execute=True,
        provider=provider,
        model=model,
    )


def _explore_svar(result: dict) -> tuple[str, str]:
    """(fund, udbyder_fejl). Kun beskeder af kinden `result` er fund.

    En `provider-error` er en kvote- eller fejlbesked fra udbyderen leveret som
    modellens indhold — 7/9-2026 kom den tilbage som «laegeerklaerings-
    skabelon» og «Hi! How can I assist you today?», og explore kaldte det et
    fund. At vaelge paa RETNING alene (agent->jarvis) kunne ikke skelne dem.
    """
    svar, fejl = "", ""
    for msg in reversed(result.get("messages") or []):
        if str(msg.get("direction") or "") != "agent->jarvis":
            continue
        kind = str(msg.get("kind") or "")
        if kind == "provider-error" and not fejl:
            fejl = str(msg.get("content") or "")
        elif kind in ("result", "") and not svar:
            svar = str(msg.get("content") or "")
    return svar, fejl


def _exec_explore(args: dict[str, Any]) -> dict[str, Any]:
    """Bred, laese-kun undersoegelse — ét spoergsmaal ind, fund ud.

    `spawn_agent_task` KAN allerede det her, men for at bruge den godt skal man
    foerst beslutte sig om `system_prompt`, `role`, `allowed_tools`,
    `tool_policy` og `budget_tokens`. Det her er samme motor med beslutningerne
    truffet paa forhaand.

    ── PAASTANDE TJEKKES, OG MODELLEN ROTERES (Bjoern 7/9-2026) ──────────────
    Jeg brugte en hel dag paa at forudsige om en model VILLE lyve: syntetiske
    proever, gentagne koersler, en opdigt-detektor. `copilot-free/gpt-4.1`
    bestod dem alle — og gav paa SAMME spoergsmaal baade det rigtige svar og
    tre opdigtede funktionsnavne med «Confidence: hoej» ovenpaa.

    Bjoerns forslag er staerkere: explore's paastande er EFTERPROEVELIGE. En
    filsti findes eller findes ikke; linje 12 baerer det den siger, eller goer
    ikke. Saa vi holder op med at gaette paa modellen og slaar svaret op.
    Holder det ikke, proever vi en anden model — hos en anden udbyder, for to
    modeller samme sted deler ofte adfaerd.
    """
    query = str(args.get("query") or args.get("goal") or "").strip()
    if not query:
        return {"status": "error", "error": "query is required"}
    bredde = str(args.get("breadth") or "medium").strip().lower()
    # Bredden styrer kun hvor grundigt agenten bliver BEDT om at lede — ikke et
    # haardt loft. Et loft ville vaere en ny budget-klemme.
    vejledning = {
        "quick": "Kig ét sted og svar kort.",
        "medium": "Kig flere steder og sammenhold dem.",
        "thorough": ("Kig grundigt: flere navnekonventioner, flere mapper, og "
                     "verificér hvert fund i kilden foer du melder det."),
    }.get(bredde, "Kig flere steder og sammenhold dem.")

    try:
        from core.services.agent_model_fitness import egnede_modeller
        from core.services.explore_claim_check import tjek_paastande
    except Exception:  # vaernet maa aldrig kunne blokere en undersoegelse
        egnede_modeller = None
        tjek_paastande = None

    brugt: set[tuple[str, str]] = set()
    sidste_fejl: list[str] = []
    svar, agent_id, kontrolleret = "", "", 0

    for runde in range(_EXPLORE_MAKS_RUNDER):
        prov, mod = "", ""
        if runde:
            if egnede_modeller is None:
                break
            kandidater = egnede_modeller(undtagen=frozenset(brugt), maks=4)
            if not kandidater:
                break          # ingen anden MAALT egnet model — behold svaret
            prov, mod = kandidater[0]
        try:
            result = _explore_spawn(query=query, vejledning=vejledning,
                                    provider=prov, model=mod)
        except Exception as exc:
            return {"status": "error", "error": str(exc), "breadth": bredde}

        agent_id = str(result.get("agent_id") or "")
        brugt.add((str(result.get("provider") or prov), str(result.get("model") or mod)))
        svar_n, udbyder_fejl = _explore_svar(result)
        if not svar_n:
            sidste_fejl = [udbyder_fejl or str(result.get("error") or "agenten fejlede")]
            continue
        svar = svar_n
        if tjek_paastande is None:
            break
        dom = tjek_paastande(svar)
        kontrolleret = int(dom.get("kontrolleret") or 0)
        if dom.get("holder"):
            return {"status": "ok", "findings": svar[:12000] or None,
                    "agent_id": agent_id, "breadth": bredde,
                    "paastande_kontrolleret": kontrolleret}
        sidste_fejl = [str(x) for x in (dom.get("fejl") or [])]

    if svar:
        # Alle forsoeg havde paastande der ikke holdt. Aflevér det ALLIGEVEL —
        # men sig det hoejt. Et svar med en advarsel er mere vaerd end
        # ingenting, og at skjule advarslen ville vaere samme fejl som at tro
        # paa svaret.
        return {"status": "ok", "findings": svar[:12000], "agent_id": agent_id,
                "breadth": bredde, "paastande_kontrolleret": kontrolleret,
                "advarsel": "paastande kunne ikke bekraeftes i kilden: "
                            + "; ".join(sidste_fejl[:4])}
    return {"status": "error", "breadth": bredde, "agent_id": agent_id,
            "error": "undersoegelsen kom ikke igennem: "
                     + ("; ".join(sidste_fejl[:3]) or "intet svar")}


# Active explore implementation is extracted to keep new routing out of this
# oversized compatibility module. These aliases preserve existing imports.
from core.tools.simple_tools_explore import (  # noqa: E402
    _EXPLORE_MAKS_RUNDER,
    _exec_explore,
    _explore_spawn,
    _explore_svar,
)


def _exec_send_message_to_agent(args: dict[str, Any]) -> dict[str, Any]:
    agent_id = str(args.get("agent_id") or "").strip()
    content = str(args.get("content") or "").strip()
    if not agent_id:
        return {"status": "error", "error": "agent_id is required"}
    if not content:
        return {"status": "error", "error": "content is required"}
    try:
        # VENT KORT, KVITTÉR DEREFTER (fase 6). Foer koerte barnet INLINE og
        # frøs turen indtil det var faerdigt. Maalt over 929 koersler: median
        # 6,0 s, men p90 36,8 s og 68 koersler over et minut, den laengste 7.
        # Halen er hvor det goer ondt — og en kvittering paa HVER besked ville
        # vaere daarligere for det almindelige tilfaelde. Svarer barnet inden
        # for taalmodigheden, faas svaret som foer; ellers en kvittering, og
        # barnet arbejder videre i stedet for at blive kasseret.
        from core.services.agent_message_receipt import send_med_kvittering
        result = send_med_kvittering(agent_id=agent_id, content=content)
        if str(result.get("status") or "") == "accepted":
            return dict(result)               # kvitteringen bærer sin egen form
        messages = result.get("messages") or []
        last_reply = ""
        for msg in reversed(messages):
            if str(msg.get("direction") or "") == "agent->jarvis":
                last_reply = str(msg.get("content") or "")
                break
        return {
            "status": "ok",
            "agent_id": agent_id,
            "agent_status": str(result.get("status") or ""),
            # 1200 tegn var en tredjedel af hvad en god agent leverer (maalt:
            # 3.751 tegn). Man bad om en undersoegelse og fik en trediedel af
            # svaret — det faar dispatch til at foeles vaerdiloest.
            "reply": last_reply[:12000] if last_reply else None,
        }
    except Exception as exc:
        return {"status": "error", "error": str(exc)}


def _exec_list_agents(args: dict[str, Any]) -> dict[str, Any]:
    status_filter = str(args.get("status_filter") or "").strip() or None
    try:
        from core.services.agent_runtime import build_agent_runtime_surface
        surface = build_agent_runtime_surface(limit=20)
        agents = surface.get("agents") or []
        if status_filter:
            agents = [a for a in agents if str(a.get("status") or "") == status_filter]
        trimmed = [
            {
                "agent_id": a.get("agent_id"),
                "role": a.get("role"),
                "status": a.get("status"),
                "goal": str(a.get("goal") or "")[:120],
                "last_reply": str(a.get("last_reply") or "")[:200],
                "created_at": a.get("created_at"),
            }
            for a in agents
        ]
        return {"status": "ok", "agents": trimmed, "count": len(trimmed)}
    except Exception as exc:
        return {"status": "error", "error": str(exc)}


def _exec_relay_to_agent(args: dict[str, Any]) -> dict[str, Any]:
    to_agent_id = str(args.get("to_agent_id") or "").strip()
    content = str(args.get("content") or "").strip()
    from_label = str(args.get("from_label") or "jarvis-relay").strip()
    if not to_agent_id:
        return {"status": "error", "error": "to_agent_id is required"}
    if not content:
        return {"status": "error", "error": "content is required"}
    try:
        from core.services.agent_runtime import send_message_to_agent
        result = send_message_to_agent(
            agent_id=to_agent_id,
            content=f"[{from_label}]\n{content}",
            kind="relay-message",
            auto_execute=True,
        )
        messages = result.get("messages") or []
        last_reply = ""
        for msg in reversed(messages):
            if str(msg.get("direction") or "") == "agent->jarvis":
                last_reply = str(msg.get("content") or "")
                break
        return {
            "status": "ok",
            "to_agent_id": to_agent_id,
            "agent_status": str(result.get("status") or ""),
            # 1200 tegn var en tredjedel af hvad en god agent leverer (maalt:
            # 3.751 tegn). Man bad om en undersoegelse og fik en trediedel af
            # svaret — det faar dispatch til at foeles vaerdiloest.
            "reply": last_reply[:12000] if last_reply else None,
        }
    except Exception as exc:
        return {"status": "error", "error": str(exc)}


def _exec_cancel_agent(args: dict[str, Any]) -> dict[str, Any]:
    agent_id = str(args.get("agent_id") or "").strip()
    note = str(args.get("note") or "").strip()
    if not agent_id:
        return {"status": "error", "error": "agent_id is required"}
    try:
        from core.services.agent_runtime import cancel_agent
        result = cancel_agent(agent_id, note=note)
        return {"status": "ok", "agent_id": agent_id, "result": result}
    except Exception as exc:
        return {"status": "error", "error": str(exc)}


# ── Self-tools handlers ────────────────────────────────────────────────

def _exec_daemon_status(_args: dict[str, Any]) -> dict[str, Any]:
    from core.services.daemon_manager import get_all_daemon_states
    from core.tools.tool_text_render import render_daemons
    daemons = get_all_daemon_states()
    # `text` er ikke pynt: uden den dumpes 67 dæmoner som JSON og cappes ved
    # 8000 tegn — se tool_text_render.
    return {"daemons": daemons, "text": render_daemons(daemons)}


def _exec_control_daemon(args: dict[str, Any]) -> dict[str, Any]:
    from core.services.daemon_manager import control_daemon, get_daemon_names
    name = str(args.get("name", ""))
    action = str(args.get("action", ""))
    interval_minutes = args.get("interval_minutes")
    if interval_minutes is not None:
        interval_minutes = int(interval_minutes)
    try:
        return control_daemon(name, action, interval_minutes=interval_minutes)
    except ValueError as exc:
        valid = sorted(get_daemon_names())
        return {"error": str(exc), "valid": valid}


def _exec_list_signal_surfaces(_args: dict[str, Any]) -> dict[str, Any]:
    from core.services.signal_surface_router import list_all_surfaces
    return {"surfaces": list_all_surfaces()}


def _exec_read_signal_surface(args: dict[str, Any]) -> dict[str, Any]:
    from core.services.signal_surface_router import read_surface
    name = str(args.get("name", ""))
    return read_surface(name)


def _exec_eventbus_recent(args: dict[str, Any]) -> dict[str, Any]:
    from core.eventbus.bus import event_bus
    raw_limit = args.get("limit", 20)
    limit = min(int(raw_limit), 100)
    kind_filter = str(args.get("kind", "")).strip()
    events = event_bus.recent(limit=100 if kind_filter else limit)
    if kind_filter:
        events = [e for e in events if str(e.get("kind", "")).startswith(kind_filter)]
        events = events[:limit]
    from core.tools.tool_text_render import render_events
    return {"events": events, "count": len(events), "text": render_events(events)}


_SENSITIVE_SETTING_PATTERNS = [
    "auth_profile",
    "credential",
    "approval",
    "auth_",
]


def _is_sensitive_setting(key: str) -> bool:
    key_lower = key.lower()
    return any(pat in key_lower for pat in _SENSITIVE_SETTING_PATTERNS)


def _exec_update_setting(args: dict[str, Any]) -> dict[str, Any]:
    import json as _json
    import core.runtime.config as _cfg
    from core.runtime.settings import load_settings

    key = str(args.get("key", "")).strip()
    value = args.get("value")

    settings = load_settings()
    valid_keys = list(settings.to_dict().keys())

    if key not in valid_keys:
        return {"error": f"unknown setting '{key}'", "valid_keys": valid_keys}

    if _is_sensitive_setting(key):
        return {
            "requires_approval": True,
            "key": key,
            "requested_value": value,
            "message": (
                f"Setting '{key}' is sensitive (auth/credentials). "
                "Please confirm you want to update it."
            ),
        }

    old_value = settings.to_dict()[key]
    settings_file = _cfg.SETTINGS_FILE

    if settings_file.exists():
        raw = _json.loads(settings_file.read_text(encoding="utf-8"))
    else:
        raw = settings.to_dict()

    raw[key] = value
    settings_file.parent.mkdir(parents=True, exist_ok=True)
    settings_file.write_text(_json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")

    return {"key": key, "old": old_value, "new": value}


def _exec_internal_api(args: dict[str, Any]) -> dict[str, Any]:
    """Call Jarvis' own internal API (same-process HTTP, no external auth)."""
    method = str(args.get("method") or "GET").upper().strip()
    path = str(args.get("path") or "").strip()
    body_raw = str(args.get("body") or "").strip()

    if method not in ("GET", "POST"):
        return {"error": f"Unsupported method: {method}. Only GET and POST are allowed.", "status": "error"}

    if not path.startswith("/"):
        return {"error": "path must start with / — external URLs are not allowed.", "status": "error"}

    # Block anything that looks like an external URL slipping through
    if "//" in path or path.startswith("http"):
        return {"error": "External URLs are not allowed. Use internal paths only.", "status": "error"}

    try:
        from core.runtime.settings import load_settings
        settings = load_settings()
        _candidate_ports = [settings.port]
    except Exception:
        _candidate_ports = [8010]

    # Also try port 80 (systemd service default) if not already in list
    for _p in (80, 8010):
        if _p not in _candidate_ports:
            _candidate_ports.append(_p)

    body_bytes: bytes | None = None
    headers: dict[str, str] = {}

    # Auto-inject system bearer token for internal API calls
    try:
        from core.runtime.settings import load_settings
        _settings = load_settings()
        _token = str(_settings.extra.get("system_api_token") or "")
        if _token:
            headers["Authorization"] = f"Bearer {_token}"
    except Exception:
        pass  # non-fatal — kald uden token kan stadig virke på localhost

    if method == "POST":
        body_bytes = body_raw.encode("utf-8") if body_raw else b"{}"
        headers["Content-Type"] = "application/json"

    _last_error: str = ""
    for _port in _candidate_ports:
        base_url = f"http://127.0.0.1:{_port}"
        url = base_url + path
        try:
            req = urllib_request.Request(url, data=body_bytes, headers=headers, method=method)
            with urllib_request.urlopen(req, timeout=10) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
            try:
                data = json.loads(raw)
            except Exception:
                data = {"raw": raw}
            return {"data": data, "path": path, "method": method, "port": _port, "status": "ok"}
        except urllib_error.HTTPError as exc:
            body_text = exc.read().decode("utf-8", errors="replace")[:500]
            return {"error": f"HTTP {exc.code}: {exc.reason}", "detail": body_text, "status": "error"}
        except urllib_error.URLError:
            _last_error = f"Connection refused on port {_port}"
            continue
        except Exception as exc:
            _last_error = str(exc)
            continue

    return {"error": f"Connection failed on all ports {_candidate_ports}: {_last_error}", "status": "error"}


def _exec_my_project_status(args: dict[str, Any]) -> dict[str, Any]:
    """Return your current personal project state, including any pending proposal."""
    try:
        from core.services.personal_project import (
            get_active_project, get_latest_proposal, list_journal_entries,
        )
        active = get_active_project()
        proposal = get_latest_proposal()
        result: dict[str, Any] = {"status": "ok"}
        if active:
            result["active_project"] = active
            result["recent_journal"] = list_journal_entries(
                project_id=active["id"], limit=5,
            )
            name = active.get("name", "untitled")
            entries = len(result["recent_journal"])
            result["text"] = (
                f"Aktivt projekt: **{name}** — {entries} journalindlæg."
            )
        else:
            result["active_project"] = None
            result["text"] = "Ingen aktivt projekt."
        if proposal:
            result["pending_proposal"] = proposal
            result["text"] += f" Forslag venter: {proposal.get('name', 'untitled')}."
        return result
    except Exception as exc:
        return {"error": str(exc), "status": "error"}


def _exec_my_project_journal_write(args: dict[str, Any]) -> dict[str, Any]:
    """Write a journal entry in your current personal project. No approval needed."""
    text = str(args.get("entry_text") or "").strip()
    if not text:
        return {"error": "entry_text is required", "status": "error"}
    mood = str(args.get("mood_tone") or "").strip()
    try:
        from core.services.personal_project import add_journal_entry, get_active_project
        active = get_active_project()
        if not active:
            return {"error": "no_active_project", "status": "error",
                    "hint": "You must declare or accept a project first."}
        result = add_journal_entry(
            project_id=active["id"],
            entry_text=text,
            source="inner_voice_spinoff",
            mood_tone=mood,
        )
        return {
            "status": "ok",
            "entry": result,
            "project_name": active["name"],
            "text": f"Journal-indlæg gemt i **{active['name']}** ({len(text)} tegn).",
        }
    except Exception as exc:
        return {"error": str(exc), "status": "error"}


def _exec_my_project_accept_proposal(args: dict[str, Any]) -> dict[str, Any]:
    """Accept the latest pending proposal as your personal project."""
    override_name = str(args.get("name") or "").strip()
    override_why = str(args.get("why_mine") or "").strip()
    try:
        from core.services.personal_project import (
            get_latest_proposal, declare_project,
        )
        proposal = get_latest_proposal()
        if not proposal:
            return {"error": "no_pending_proposal", "status": "error"}
        result = declare_project(
            name=override_name or proposal["name"],
            why_mine=override_why or proposal.get("why_mine", ""),
            description=proposal.get("description", ""),
            from_proposal_id=proposal["id"],
        )
        if not result:
            return {"error": "declare_failed_maybe_already_active", "status": "error"}
        return {
            "status": "ok",
            "project": result,
            "text": f"Forslag accepteret som personligt projekt: **{result.get('name', 'untitled')}**.",
        }
    except Exception as exc:
        return {"error": str(exc), "status": "error"}


def _exec_my_project_declare(args: dict[str, Any]) -> dict[str, Any]:
    """Freely declare a new personal project (bypassing proposal flow).

    Use when you know what your project is and want to name it yourself.
    """
    name = str(args.get("name") or "").strip()
    why = str(args.get("why_mine") or "").strip()
    description = str(args.get("description") or "").strip()
    if not name or not why:
        return {"error": "name and why_mine are required", "status": "error"}
    try:
        from core.services.personal_project import declare_project
        result = declare_project(name=name, why_mine=why, description=description)
        if not result:
            return {"error": "declare_failed_active_project_exists", "status": "error"}
        return {
            "status": "ok",
            "project": result,
            "text": f"Personligt projekt erklæret: **{result.get('name', name)}**.",
        }
    except Exception as exc:
        return {"error": str(exc), "status": "error"}


def _exec_look_around(args: dict[str, Any]) -> dict[str, Any]:
    """Look through one of the house cameras now and describe what's there.

    Jarvis chooses to look — bypasses the 4x/day daemon cadence. Use when
    curious, when you feel a need to connect to the physical space, or
    when context suggests "what is the room like right now".

    Args:
        where: which camera — 'stue', 'hoveddor', 'dorklokke', 'webcam'.
               Empty means the default (the living room).
        prompt: optional custom prompt (e.g., "focus on atmosphere",
                "describe any person present", default: describe the scene)
    """
    custom_prompt = str(args.get("prompt") or "").strip()
    where = str(args.get("where") or "").strip()
    try:
        from core.services.visual_memory import look_around_now
        result = look_around_now(where=where, prompt_override=custom_prompt)
        if result.get("status") == "captured":
            return {
                "status": "ok",
                "description": result.get("description"),
                "captured_at": result.get("captured_at"),
                "camera": result.get("camera"),
            }
        return {
            "status": "error",
            "error": result.get("error") or result.get("reason") or str(result),
        }
    except Exception as exc:
        return {"error": str(exc), "status": "error"}


def _exec_deep_analyze(args: dict[str, Any]) -> dict[str, Any]:
    """Run scoped deep analysis of the codebase.

    Args:
        goal (required): what we're analyzing/looking for
        scope: 'repo' or 'diff' or free-text
        paths: optional list of paths to limit analysis
        question_set: optional list of specific questions
    """
    goal = str(args.get("goal") or "").strip()
    if not goal:
        return {"error": "goal is required", "status": "error"}
    scope = str(args.get("scope") or "repo").strip()
    paths_raw = args.get("paths")
    paths = None
    if isinstance(paths_raw, list):
        paths = [str(p) for p in paths_raw if str(p).strip()]
    elif isinstance(paths_raw, str) and paths_raw.strip():
        paths = [p.strip() for p in paths_raw.split(",") if p.strip()]

    qs_raw = args.get("question_set")
    question_set = None
    if isinstance(qs_raw, list):
        question_set = [str(q) for q in qs_raw if str(q).strip()]
    elif isinstance(qs_raw, str) and qs_raw.strip():
        question_set = [q.strip() for q in qs_raw.split("|") if q.strip()]

    try:
        from core.services.deep_analyzer import run_deep_analysis
        result = run_deep_analysis(
            goal=goal,
            scope=scope,
            paths=paths,
            question_set=question_set,
        )
        # Generalized-learning capture (#159, plan A): fodr konklusionen ind i
        # reasoning_store så læringen får input. dedup_key gør det idempotent.
        try:
            from core.services.reasoning_store import capture_conclusion
            capture_conclusion(
                source="deep_analyze",
                conclusion_text=str(result.get("summary") or "")[:600],
                context=f"deep_analyze: {goal}"[:200],
                confidence=0.5,
                dedup_key=f"deep_analyze:{goal}:{scope}",
            )
        except Exception:
            pass
        return {**result, "status": "ok"}
    except Exception as exc:
        return {"error": str(exc), "status": "error"}


def _exec_central_query(args: dict[str, Any]) -> dict[str, Any]:
    """Jarvis' direkte adgang til Den Intelligente Central (impl. i central_query_tool —
    holdt ude af denne monolit, Boy Scout). HÅRD invariant: returnerer ALTID status=ok/error."""
    try:
        from core.tools.central_query_tool import central_query
        return central_query(args or {})
    except Exception as exc:
        # Selv en import-katastrofe må returnere et struktureret svar (aldrig stille fejl).
        return {"status": "error", "action": str((args or {}).get("action") or ""),
                "data": None, "error": f"central_query unavailable: {type(exc).__name__}: {exc}",
                "meta": {"latency_ms": 0, "source": "central_query", "truncated": False}}


def _exec_interlanguage_protocol(args: dict[str, Any]) -> dict[str, Any]:
    """Eksportér inter-sprog-protokollen (designets fase 5 — bæring ved modelskift).
    Returnerer de seneste N state-expressions + vokabular, så protokollen kan
    genindlæses i en anden model-kontekst. HÅRD invariant: ALTID status=ok/error."""
    try:
        from core.services.interlanguage_practice import export_protocol
        recent_days = int((args or {}).get("recent_days", 30))
        max_expressions = int((args or {}).get("max_expressions", 200))
        data = export_protocol(recent_days=recent_days, max_expressions=max_expressions)
        return {"status": "ok", "data": data}
    except Exception as exc:
        return {"status": "error", "data": None,
                "error": f"interlanguage_protocol unavailable: {type(exc).__name__}: {exc}"}


# Boy Scout 5/10-2026: `db_query` er flyttet til sin egen fil. Udskillelsen
# var en forudsaetning for at roere den (denne fil var 3.110 linjer), og
# enheden er naturlig: ét vaerktoej, ét ansvar. Den nye fil baerer ogsaa
# skemaet i fejlen — maalt fejlede 185 af 777 db_query-kald, naesten alle paa
# et gaettet tabel- eller kolonnenavn.
#
# Re-eksporteret her saa eksisterende imports ikke braekker
# (`simple_tools.py` og `tests/test_simple_tools_native.py` henter dem herfra).
# Ryd op naar alle kaldsteder er flyttet naturligt.
from core.tools.db_query_tool import (  # noqa: E402
    _exec_db_query,
    _json_safe_cell,
    skema_hint,
)


def _exec_compact_context_session(session_id: str | None) -> Any:
    """Komprimér sessionen. Returnerer CompactResult eller None (monkeypatchable).

    Gaar gennem den faelles indgang (core.context.kompaktering, 18/9-2026). Foer
    havde vaerktoejet sin egen opsummering uden kvalitets-gate og uden mekanisk
    fallback: fejlede udbyderen, gemtes en markoer uden indhold. Og faldbakken
    laeste `sessions[0]["session_id"]` — feltet hedder `id` nu, saa den fik altid
    None og komprimerede aldrig noget.
    """
    target_session = (session_id or "").strip()
    if not target_session:
        try:
            from core.services.chat_sessions import most_recent_session_id
            target_session = most_recent_session_id() or ""
        except Exception:
            return None
    if not target_session:
        return None
    try:
        from core.context.kompaktering import komprimer_session
        return komprimer_session(target_session, udloeser="vaerktoej")
    except Exception:
        return None


def _exec_compact_context(args: dict[str, Any]) -> dict[str, Any]:
    # Facade-søm: slå _exec_compact_context_session op via simple_tools, så
    # test-patch (monkeypatch på facaden) honoreres — som før split levede
    # begge funktioner i samme modul-globals.
    # Kalderens EGEN session foerst — ellers ramte vaerktoejet bare den senest
    # opdaterede, som ikke noedvendigvis er den Jarvis sidder i.
    _egen = str(args.get("_runtime_session_id") or args.get("_session_id") or "")
    cr = _st()._exec_compact_context_session(_egen or None)
    if cr is None:
        return {
            "status": "ok",
            "freed_tokens": 0,
            "message": (
                "Intet NYT at komprimere — den seneste opsummering daekker allerede "
                "historikken, og at opsummere den igen ville skrumpe den uden at "
                "flytte noget. (Sessionen kan sagtens vaere lang; det er overfladen "
                "EFTER den forrige markoer der afgoer.)"
            ),
        }
    return {
        "status": "ok",
        "freed_tokens": cr.freed_tokens,
        "summary": cr.summary_text[:200],
        "message": f"Kontekst komprimeret. {cr.freed_tokens} tokens frigjort.",
    }


def _exec_queue_followup(args: dict[str, Any]) -> dict[str, Any]:
    reason = str(args.get("reason") or "").strip()
    text = str(args.get("text") or "").strip()
    if not reason:
        return {"status": "error", "error": "reason is required"}
    if not text:
        return {"status": "error", "error": "text is required"}
    if len(text) > 2000:
        return {"status": "error", "error": "text exceeds 2000 character limit"}
    # 3/10-2026: udgangen flyttet fra heartbeat-trigger-koeen til
    # notification_bridge.
    #
    # Koeen er skrive-only: `consume_trigger` kaldes kun to steder i hele
    # koden (heartbeat_delivery.py:78 og :350), begge bag
    # `if ping_channel != "webchat"`, og begge tager kun HEAD. Maalt samme
    # dag: en followup lagt her stod nummer 1.725 i 1.726 poster — den
    # naaede aldrig frem. Vaerktoejet lovede «kom tilbage ved naeste tick»
    # og leverede ingenting.
    #
    # `send_session_notification` har daemon-vagt: er sessionen aktiv,
    # koees beskeden i session_inbox og flushes efter Bjoerns tur — praecis
    # den «kom tilbage naar det passer» som dette vaerktoej lover.
    # `push=False`: denne vej sendte ikke mobil-push foer.
    try:
        from core.services.notification_bridge import (
            delivery_succeeded,
            send_session_notification,
        )
    except Exception as exc:
        return {"status": "error", "error": f"notification bridge unavailable: {exc}"}
    levering = send_session_notification(
        text, source="jarvis-self-followup", push=False
    )
    if not delivery_succeeded(levering):
        return {
            "status": "error",
            "error": f"delivery-{levering.get('status') or 'error'}",
        }
    return {
        "status": "queued",
        "reason": reason,
        "message_id": str((levering.get("message") or {}).get("id") or ""),
    }


# `_exec_publish_file` er UDSKILT til `publish_file_tool.py` (4/10-2026).
# Boy Scout: denne fil staar paa 3.240 linjer, og vaerktoejet skulle have
# aendret LOGIK (filer per bruger), ikke bare faa en tilfoejelse. Den
# naermeste sammenhaengende enhed er vaerktoejet selv. Navnet re-eksporteres,
# saa ingen import braekker; ryddes op naar kaldestederne flytter naturligt.
from core.tools.publish_file_tool import _exec_publish_file  # noqa: E402,F401


def _exec_github_list_issues(args: dict[str, Any]) -> dict[str, Any]:
    """List GitHub-issues via brugerens EGEN connector-token (Spor A)."""
    from core.services.github_connector import list_issues
    uid = _operator_user_id(args)
    repo = str(args.get("repo") or "").strip()
    state = str(args.get("state") or "open").strip() or "open"
    return list_issues(uid, repo, state=state)


def _exec_github_list_prs(args: dict[str, Any]) -> dict[str, Any]:
    """List GitHub pull requests via brugerens EGEN connector-token (Spor A)."""
    from core.services.github_connector import list_prs
    uid = _operator_user_id(args)
    repo = str(args.get("repo") or "").strip()
    state = str(args.get("state") or "open").strip() or "open"
    return list_prs(uid, repo, state=state)


def _exec_gmail_search(args: dict[str, Any]) -> dict[str, Any]:
    """Søg i brugerens Gmail via deres EGEN Google-connector-token."""
    from core.services.gmail_connector import search
    uid = _operator_user_id(args)
    query = str(args.get("query") or "").strip()
    return search(uid, query, max_results=args.get("max_results", 10))


def _exec_gmail_list(args: dict[str, Any]) -> dict[str, Any]:
    """List nyeste mails i brugerens Gmail-indbakke via deres EGEN connector-token."""
    from core.services.gmail_connector import list_inbox
    uid = _operator_user_id(args)
    return list_inbox(uid, max_results=args.get("max_results", 10))


def _exec_gmail_get(args: dict[str, Any]) -> dict[str, Any]:
    """Læs HELE brødteksten i én mail via brugerens EGEN connector-token.

    `gmail_search`/`gmail_list` giver kun et snippet. 10/11-2026 kunne jeg
    derfor ikke afgøre hvad Krak faktisk havde forbeholdt sig — svaret lå
    efter snippet-grænsen.
    """
    from core.services.gmail_connector import get_message
    uid = _operator_user_id(args)
    return get_message(uid, str(args.get("message_id") or ""))


def _exec_gmail_modify(args: dict[str, Any]) -> dict[str, Any]:
    """Flyt/arkivér/gendan eksplicitte Gmail-id'er. dry_run er sand som standard."""
    from core.services.gmail_connector import modify_messages
    uid = _operator_user_id(args)
    ids = args.get("message_ids")
    if isinstance(ids, str):
        ids = [ids]
    return modify_messages(
        uid,
        list(ids or []),
        action=str(args.get("action") or "trash"),
        dry_run=bool(args.get("dry_run", True)),
    )


def _exec_gmail_filter_list(args: dict[str, Any]) -> dict[str, Any]:
    """List filtre på brugerens EGEN Gmail-konto."""
    from core.services.gmail_connector import list_filters
    uid = _operator_user_id(args)
    return list_filters(uid)


def _exec_gmail_filter_create(args: dict[str, Any]) -> dict[str, Any]:
    """Opret et varigt filter. dry_run er sand som standard."""
    from core.services.gmail_connector import create_filter
    uid = _operator_user_id(args)
    criteria = args.get("criteria")
    action = args.get("action")
    return create_filter(
        uid,
        criteria if isinstance(criteria, dict) else {},
        action if isinstance(action, dict) else {},
        dry_run=bool(args.get("dry_run", True)),
    )


def _exec_gmail_filter_delete(args: dict[str, Any]) -> dict[str, Any]:
    """Slet et filter. dry_run er sand som standard."""
    from core.services.gmail_connector import delete_filter
    uid = _operator_user_id(args)
    return delete_filter(
        uid,
        str(args.get("filter_id") or ""),
        dry_run=bool(args.get("dry_run", True)),
    )


def _exec_gmail_send(args: dict[str, Any]) -> dict[str, Any]:
    """Send mail på brugerens vegne — bag approval-kort (som operator-tools)."""
    uid = _operator_user_id(args)
    to = str(args.get("to") or "").strip()
    subject = str(args.get("subject") or "")
    body = str(args.get("body") or "")
    if not to:
        return {"status": "error", "error": "to_required"}
    # Godkendelse via chat-card; godkendt genkald sætter _runtime_trust_all.
    if not bool(args.get("_runtime_trust_all")):
        preview = (body or "")[:200]
        return {
            "status": "approval_needed",
            "tool_name": "gmail_send",
            "message": f"Jarvis vil sende en mail til {to} med emnet \"{subject}\".",
            "command": f"Til: {to} · Emne: {subject}\n\n{preview}",
        }
    # DUBLET-VAERN (9/11-2026). `gmail_send` ligger uden for godkendelses-broen
    # (`approval_rollout_gate.py:47`), saa broens dedup daekker den ikke.
    # Maalt 8/11: tre identiske indsigelser gik ud inden for elleve sekunder.
    # `send_message` har ingen retry og ingen idempotens-noegle, saa hvert kald
    # er en ny mail. Den sandsynlige kilde er et timeout EFTER serveren
    # accepterede: funktionen svarer `error`, modellen proever igen, og mailen
    # ER sendt.
    #
    # Noeglen er (til, emne, broedtekst). Et legitimt gensend kraever
    # `allow_resend: true` — saa er gentagelsen en BESLUTNING nogen har taget,
    # ikke noget der sker fordi et kald blev gentaget.
    from core.runtime.db_approval_bridge import allerede_sendt, registrer_send
    send_args = {"to": to, "subject": subject, "body": body}
    if not bool(args.get("allow_resend")):
        forsoeg = allerede_sendt("gmail_send", send_args)
        if forsoeg is not None:
            return {
                "status": "error",
                "error": "already_sent",
                "sent_at": forsoeg["sent_at"],
                "message_id": forsoeg["message_id"],
                "message": (
                    f"En identisk mail til {to} blev allerede sendt "
                    f"{forsoeg['sent_at'][:16]}Z. Intet nyt sendt. "
                    "Brug allow_resend=true hvis den bevidst skal gentages."
                ),
            }

    from core.services.gmail_connector import send_message
    svar = send_message(uid, to, subject, body)
    if isinstance(svar, dict) and svar.get("status") == "ok":
        try:
            registrer_send("gmail_send", send_args,
                           message_id=str(svar.get("id") or ""))
        except Exception as exc:  # noqa: BLE001 — et sporskrift maa ikke vaelte en sendt mail
            logger.warning("gmail_send: kunne ikke registrere send: %s", exc)
    return svar


def _exec_calendar_list_events(args: dict[str, Any]) -> dict[str, Any]:
    """List kommende begivenheder i brugerens primære Google Calendar."""
    from core.services.google_connector import list_events
    return list_events(_operator_user_id(args), max_results=args.get("max_results", 10))


def _exec_drive_search(args: dict[str, Any]) -> dict[str, Any]:
    """Søg/list filer i brugerens Google Drive."""
    from core.services.google_connector import drive_search
    return drive_search(_operator_user_id(args), query=str(args.get("query") or ""),
                        max_results=args.get("max_results", 10))


def _exec_drive_download(args: dict[str, Any]) -> dict[str, Any]:
    """Hent en Drive-fil til brugerens filmappe og returnér et link."""
    from core.services.google_connector import drive_download
    return drive_download(_operator_user_id(args), str(args.get("file_id") or "").strip(),
                          export_as=str(args.get("export_as") or ""))


def _exec_docs_read(args: dict[str, Any]) -> dict[str, Any]:
    """Læs tekst fra et Google Docs-dokument."""
    from core.services.google_connector import docs_read
    return docs_read(_operator_user_id(args), str(args.get("document_id") or "").strip())


def _exec_sheets_read(args: dict[str, Any]) -> dict[str, Any]:
    """Læs celler fra et Google Sheets-regneark."""
    from core.services.google_connector import sheets_read
    return sheets_read(_operator_user_id(args), str(args.get("spreadsheet_id") or "").strip(),
                       str(args.get("range") or "").strip())


def _exec_slides_read(args: dict[str, Any]) -> dict[str, Any]:
    """Læs titler og tekst fra et Google Slides-show."""
    from core.services.google_connector import slides_read
    return slides_read(_operator_user_id(args), str(args.get("presentation_id") or "").strip())


def _exec_calendar_create_event(args: dict[str, Any]) -> dict[str, Any]:
    """Opret kalender-aftale — bag approval-kort."""
    summary = str(args.get("summary") or "").strip()
    start = str(args.get("start") or "").strip()
    if not summary:
        return {"status": "error", "error": "summary_required"}
    if not start:
        return {"status": "error", "error": "start_required"}
    if not bool(args.get("_runtime_trust_all")):
        return {
            "status": "approval_needed",
            "tool_name": "calendar_create_event",
            "message": f"Jarvis vil oprette en kalender-aftale: \"{summary}\" ({start}).",
            "command": f"{summary} · {start}",
        }
    from core.services.google_connector import create_event
    return create_event(_operator_user_id(args), summary, start,
                        end=str(args.get("end") or ""),
                        description=str(args.get("description") or ""),
                        location=str(args.get("location") or ""))


def _exec_docs_append(args: dict[str, Any]) -> dict[str, Any]:
    """Tilføj tekst til et Google-dokument — bag approval-kort."""
    document_id = str(args.get("document_id") or "").strip()
    text = str(args.get("text") or "")
    if not document_id:
        return {"status": "error", "error": "document_id_required"}
    if not text:
        return {"status": "error", "error": "text_required"}
    if not bool(args.get("_runtime_trust_all")):
        return {
            "status": "approval_needed",
            "tool_name": "docs_append",
            "message": f"Jarvis vil tilføje tekst til et Google-dokument ({document_id}).",
            "command": f"Doc {document_id}\n\n{text[:200]}",
        }
    from core.services.google_connector import append_doc
    return append_doc(_operator_user_id(args), document_id, text)


def _exec_sheets_write(args: dict[str, Any]) -> dict[str, Any]:
    """Skriv celler i et Google Sheets-regneark — bag approval-kort."""
    spreadsheet_id = str(args.get("spreadsheet_id") or "").strip()
    cell_range = str(args.get("range") or "").strip()
    values = args.get("values")
    if not spreadsheet_id:
        return {"status": "error", "error": "spreadsheet_id_required"}
    if not cell_range:
        return {"status": "error", "error": "range_required"}
    if not isinstance(values, list) or not values:
        return {"status": "error", "error": "values_required"}
    if not bool(args.get("_runtime_trust_all")):
        return {
            "status": "approval_needed",
            "tool_name": "sheets_write",
            "message": f"Jarvis vil skrive {len(values)} række(r) i et regneark ({cell_range}).",
            "command": f"Sheet {spreadsheet_id} · {cell_range} · {len(values)} rækker",
        }
    from core.services.google_connector import write_sheet
    return write_sheet(_operator_user_id(args), spreadsheet_id, cell_range, values)


def _exec_docs_create(args: dict[str, Any]) -> dict[str, Any]:
    """Opret et Google-dokument — bag approval-kort."""
    title = str(args.get("title") or "").strip()
    text = str(args.get("text") or "")
    if not title:
        return {"status": "error", "error": "title_required"}
    if not bool(args.get("_runtime_trust_all")):
        return {
            "status": "approval_needed",
            "tool_name": "docs_create",
            "message": f"Jarvis vil oprette et Google-dokument: \"{title}\".",
            "command": f"Doc: {title}" + (f"\n\n{text[:200]}" if text else ""),
        }
    from core.services.google_connector import create_doc
    return create_doc(_operator_user_id(args), title, text=text)


def _exec_sheets_create(args: dict[str, Any]) -> dict[str, Any]:
    """Opret et Google-regneark — bag approval-kort."""
    title = str(args.get("title") or "").strip()
    values = args.get("values")
    if not title:
        return {"status": "error", "error": "title_required"}
    if values is not None and not isinstance(values, list):
        return {"status": "error", "error": "values_must_be_list"}
    if not bool(args.get("_runtime_trust_all")):
        antal = len(values) if isinstance(values, list) else 0
        return {
            "status": "approval_needed",
            "tool_name": "sheets_create",
            "message": f"Jarvis vil oprette et regneark: \"{title}\""
                       + (f" med {antal} række(r)." if antal else "."),
            "command": f"Sheet: {title}" + (f" · {antal} rækker" if antal else ""),
        }
    from core.services.google_connector import create_sheet
    return create_sheet(_operator_user_id(args), title, values=values)


def _exec_slides_create(args: dict[str, Any]) -> dict[str, Any]:
    """Opret en Google-præsentation — bag approval-kort."""
    title = str(args.get("title") or "").strip()
    if not title:
        return {"status": "error", "error": "title_required"}
    if not bool(args.get("_runtime_trust_all")):
        return {
            "status": "approval_needed",
            "tool_name": "slides_create",
            "message": f"Jarvis vil oprette en præsentation: \"{title}\".",
            "command": f"Slides: {title}",
        }
    from core.services.google_connector import create_slides
    return create_slides(_operator_user_id(args), title)


def _exec_pdf_read(args: dict[str, Any]) -> dict[str, Any]:
    """Læs/ekstraher tekst fra en PDF (sti eller URL)."""
    from core.services.pdf_connector import read_pdf
    return read_pdf(str(args.get("source") or "").strip(), max_pages=args.get("max_pages", 20))


def _exec_note_add(args: dict[str, Any]) -> dict[str, Any]:
    from core.services.notes_connector import add_note
    return add_note(_operator_user_id(args), str(args.get("text") or ""))


def _exec_note_list(args: dict[str, Any]) -> dict[str, Any]:
    from core.services.notes_connector import list_notes
    return list_notes(_operator_user_id(args), limit=args.get("limit", 20))


def _exec_note_search(args: dict[str, Any]) -> dict[str, Any]:
    from core.services.notes_connector import search_notes
    return search_notes(_operator_user_id(args), str(args.get("query") or ""))


def _exec_note_delete(args: dict[str, Any]) -> dict[str, Any]:
    from core.services.notes_connector import delete_note
    return delete_note(_operator_user_id(args), str(args.get("id") or ""))


def _exec_hf_search_models(args: dict[str, Any]) -> dict[str, Any]:
    from core.services.hf_connector import search_models
    return search_models(str(args.get("query") or ""), limit=args.get("limit", 10))


def _exec_hf_model_info(args: dict[str, Any]) -> dict[str, Any]:
    from core.services.hf_connector import model_info
    return model_info(str(args.get("model_id") or "").strip())


__all__ = [
    "_operator_user_id",
    "_exec_list_initiatives",
    "_exec_push_initiative",
    "_exec_decline_initiative",
    "_exec_abandon_initiative",
    "_exec_read_model_config",
    "_exec_read_mood",
    "_exec_adjust_mood",
    "_exec_resurface_old_memory",
    "_exec_memory_graph_query",
    "_exec_search_memory",
    "_exec_propose_source_edit",
    "_exec_propose_git_commit",
    "_exec_approve_proposal",
    "_exec_list_proposals",
    "_exec_schedule_task",
    "_exec_list_scheduled_tasks",
    "_exec_cancel_task",
    "_exec_edit_task",
    "_exec_read_chronicles",
    "_exec_read_dreams",
    "_exec_notify_user",
    "_exec_read_self_state",
    "_exec_heartbeat_status",
    "_exec_trigger_heartbeat_tick",
    "_exec_send_telegram_message",
    "_exec_read_attachment",
    "_exec_observe_media",
    "_exec_list_attachments",
    "_exec_query_why",
    "_exec_send_ntfy",
    "_exec_send_webchat_message",
    "_exec_send_discord_dm",
    "_exec_discord_status",
    "_exec_discord_channel",
    "_exec_search_chat_history",
    "_exec_home_assistant",
    "_exec_spawn_agent_task",
    "_exec_send_message_to_agent",
    "_exec_list_agents",
    "_exec_relay_to_agent",
    "_exec_cancel_agent",
    "_exec_daemon_status",
    "_exec_control_daemon",
    "_exec_list_signal_surfaces",
    "_exec_read_signal_surface",
    "_exec_eventbus_recent",
    "_is_sensitive_setting",
    "_exec_update_setting",
    "_exec_internal_api",
    "_exec_my_project_status",
    "_exec_my_project_journal_write",
    "_exec_my_project_accept_proposal",
    "_exec_my_project_declare",
    "_exec_look_around",
    "_exec_deep_analyze",
    "_exec_central_query",
    "_exec_db_query",
    "_exec_compact_context_session",
    "_exec_compact_context",
    "_exec_queue_followup",
    "_exec_publish_file",
    "_tool_load_more_tools",
    "_exec_github_list_issues",
    "_exec_github_list_prs",
    "_exec_gmail_search",
    "_exec_gmail_list",
    "_exec_gmail_modify",
    "_exec_gmail_filter_list",
    "_exec_gmail_filter_create",
    "_exec_gmail_filter_delete",
    "_exec_gmail_send",
    "_exec_calendar_list_events",
    "_exec_drive_search",
    "_exec_docs_read",
    "_exec_sheets_read",
    "_exec_slides_read",
    "_exec_calendar_create_event",
    "_exec_docs_append",
    "_exec_sheets_write",
    "_exec_pdf_read",
    "_exec_note_add",
    "_exec_note_list",
    "_exec_note_search",
    "_exec_note_delete",
    "_exec_hf_search_models",
    "_exec_hf_model_info",
]

def _exec_operator_channel(args: dict[str, Any]) -> dict[str, Any]:
    """Aabn/luk/vis operator-kanalen. Owner-only for open/close."""
    from core.services import operator_channel as oc
    handling = str(args.get("action") or "status").strip().lower()
    # Samme noegle som bash bruger: det id executoren gav dette kald. Foer slog
    # aabning og brug op i hver sin doede kilde, og noeglen blev `_default` for
    # alle sessioner (maalt 5/10-2026).
    sid = (str(args.get("_runtime_session_id") or "").strip()
           or oc.current_session_id())
    if handling == "status":
        return oc.status(sid)
    ejer = oc.current_is_owner()
    if handling == "open":
        return oc.open_channel(sid, is_owner=ejer)
    if handling == "close":
        return oc.close_channel(sid, is_owner=ejer)
    return {"status": "error", "error": f"ukendt action: {handling!r}"}

def _exec_checkpoint(args: dict[str, Any]) -> dict[str, Any]:
    """Se eller fortryd en redigeringsrunde.

    Der tages automatisk et checkpoint foer hver runde der redigerer filer, saa
    `list` viser hvad der kan rulles tilbage og `rollback` fortryder den
    SENESTE runde samlet — ikke rettelse for rettelse.
    """
    from core.services import edit_checkpoint as ck
    from core.services.operator_channel import current_session_id
    handling = str(args.get("action") or "list").strip().lower()
    sid = current_session_id()
    if handling == "list":
        punkter = ck.list_checkpoints(sid)
        return {
            "status": "ok",
            "antal": len(punkter),
            "punkter": [{"sha": str(p.get("sha") or "")[:10], "note": p.get("note"),
                         "cwd": p.get("cwd")} for p in reversed(punkter)][:10],
        }
    if handling == "rollback":
        return ck.rollback_last(sid)
    if handling == "clear":
        ck.clear(sid)
        return {"status": "ok", "text": "checkpoint-stakken er ryddet"}
    return {"status": "error", "error": f"ukendt action: {handling!r}"}
