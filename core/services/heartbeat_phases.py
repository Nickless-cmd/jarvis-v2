"""Heartbeat phases — explicit Sense / Reflect / Act structure on top of existing tick.

Existing run_heartbeat_tick is monolithic (~600 lines of merged
behaviour). Rather than rewriting that, this module adds an EXPLICIT
3-phase structure as a wrapper/companion:

  Sense:    Gather all relevant signals (mood, goals, events, sensory)
  Reflect:  Generate inner reflection on state + priorities (cheap LLM)
  Act:      Either dispatch to existing tick OR run productive idle work

Productive idle is the key insight — when there's no obvious action,
don't just wait. Use the time for consolidation, dream generation,
self-review, sensory recording. Idle ticks are NOT wasted ticks.

Adaptive cadence: track recent activity level, suggest next interval.
- High activity → 5 min
- Normal → 15 min
- Idle → 30 min (with productive work)

Design choice: this module DOES NOT replace run_heartbeat_tick. It
calls it as part of act_phase when action is warranted. Existing
behaviour preserved; new phase-explicit observability layered on top.
"""
from __future__ import annotations

import logging
import time
from datetime import UTC, datetime, timedelta
from typing import Any
from core.identity.samtale_scope import aktuel_samtale_workspace

logger = logging.getLogger(__name__)


_HIGH_ACTIVITY_TICK_THRESHOLD = 8     # tools/min in last hour
_LOW_ACTIVITY_TICK_THRESHOLD = 1
_PRODUCTIVE_IDLE_BUDGET_SECONDS = 30   # cap for idle work


def _user_active_recently(*, window_minutes: int = 10) -> bool:
    """Cheap check: has any user-role chat message landed in the last N minutes?

    Defensive copy of heartbeat_runtime._user_recently_active that doesn't
    require an import from the heavy module. Returns False on any error
    (fail-open — we'd rather burn the dispatch than skip a needed tick).
    """
    try:
        from core.runtime.db import connect
        cutoff = (datetime.now(UTC) - timedelta(minutes=max(1, int(window_minutes)))).isoformat()
        with connect() as c:
            row = c.execute(
                # LÆKKEN 26/9-2026: «har brugeren sagt noget for nylig?»
                # var sandt hvis en HELT ANDEN bruger havde skrevet.
                """SELECT 1 FROM chat_messages
                   WHERE role = 'user' AND workspace_name = ?
                     AND created_at >= ?
                   LIMIT 1""",
                (aktuel_samtale_workspace(), cutoff),
            ).fetchone()
        return row is not None
    except Exception:
        return False


def _inner_tick_during_chat_enabled() -> bool:
    """Skal de indre daemoner køre mens brugeren aktivt chatter (hans sind vågent mens I
    taler)? Default True (Bjørn 18. aug 2026 — hele eksperimentets ånd). Runtime-toggle
    ``heartbeat_inner_tick_during_chat`` så svar-hastighed kan beskyttes uden redeploy hvis
    den tunge tick sløver svarene."""
    try:
        from core.runtime.db_core import get_runtime_state_bool
        return get_runtime_state_bool("heartbeat_inner_tick_during_chat", default=True)
    except Exception:
        return True


def _aktive_maal(*, limit: int = 5) -> list[dict[str, Any]]:
    """Aktive mål fra BEGGE mål-butikker — de kan ikke være usynlige for sansningen.

    MÅLT 29/10-2026: `sense_phase` læste kun `autonomous_goals`. Den butik er en
    JSON-fil med **3.691 mål, alle i `pending`, nul i `active`** — og der findes
    ingen kode der promoverer et mål fra pending til active (`update_goal_status`
    findes, men kaldes kun manuelt). `advance_goals`-grenen i
    `_identify_priorities` kunne derfor ALDRIG fyre, uanset hvor meget arbejde
    der lå: hjerteslaget stod på `productive_idle` seks tik i træk (90 minutter)
    med 5 ventende initiativer i køen.

    Den butik der FAKTISK har aktive mål er `long_horizon_goals` — DB-tabellen
    som `goal_create`/`goal_update` skriver til (målt: 1 aktiv). Den blev aldrig
    læst her. Det er samme fejlform som guard-emitteren og Smiths Trin 2: en gren
    der ser rigtig ud i koden og hvis indgangsbetingelse intet kan opfylde.

    Læser begge og dedup'er på goal_id, så et aktivt mål ikke kan forsvinde ved
    at bo i den forkerte butik.
    """
    maal: list[dict[str, Any]] = []
    sete: set[str] = set()

    def _tilfoej(rows: Any) -> None:
        for g in rows or []:
            if not isinstance(g, dict):
                continue
            gid = str(g.get("goal_id") or g.get("id") or "")
            if gid and gid in sete:
                continue
            if gid:
                sete.add(gid)
            maal.append({
                "goal_id": g.get("goal_id") or g.get("id"),
                "title": g.get("title"),
                "priority": g.get("priority"),
            })

    try:
        from core.services.autonomous_goals import list_goals
        _tilfoej(list_goals(status="active", parent_id="any", limit=limit))
    except Exception:  # butikken kan mangle eller kaste — den anden skal stadig læses
        logger.debug("_aktive_maal: autonomous_goals kunne ikke læses", exc_info=True)
    try:
        from core.services.long_horizon_goals import list_active_goals
        _tilfoej(list_active_goals(limit=limit))
    except Exception:  # samme: én brækkende butik må ikke gøre sansningen blind
        logger.debug("_aktive_maal: long_horizon_goals kunne ikke læses", exc_info=True)
    return maal[:limit]


# ── Phase 1: Sense ─────────────────────────────────────────────────────


def sense_phase(*, name: str = "default") -> dict[str, Any]:
    """Gather signals for this tick. Pure-read — no side effects."""
    signals: dict[str, Any] = {
        "captured_at": datetime.now(UTC).isoformat(),
        "name": name,
    }

    # Mood + temperature
    try:
        from core.services.mood_oscillator import get_current_mood, get_mood_intensity
        signals["mood_name"] = str(get_current_mood() or "")
        signals["mood_intensity"] = float(get_mood_intensity() or 0.0)
    except Exception:  # humøret er en berigelse af signalet, ikke en forudsætning for ticket
        pass
    try:
        from core.services.affective_meta_state import current_temperature_field
        signals["temperature_field"] = str(current_temperature_field() or "")
    except Exception:  # samme: et manglende temperaturfelt må ikke vælte sansningen
        pass

    # Active goals — fra BEGGE butikker. Se `_aktive_maal`: den ene butik havde
    # 3.691 mål i `pending` og nul i `active`, så denne linje var altid tom.
    signals["active_goals"] = _aktive_maal(limit=5)

    # Recent eventbus activity (last hour)
    try:
        from core.eventbus.bus import event_bus
        events = event_bus.recent(limit=300)
        cutoff = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
        recent = [e for e in events if str(e.get("created_at", "")) >= cutoff]
        signals["events_last_hour"] = len(recent)
        signals["tool_invocations_last_hour"] = sum(
            1 for e in recent if str(e.get("kind", "")) == "tool.invoked"
        )
        signals["errors_last_hour"] = sum(
            1 for e in recent
            if str(e.get("kind", "")) == "tool.completed"
            and str((e.get("payload") or {}).get("status", "")) == "error"
        )
    except Exception:
        signals.update({
            "events_last_hour": 0,
            "tool_invocations_last_hour": 0,
            "errors_last_hour": 0,
        })

    # Open questions / curiosity
    try:
        from core.services.curiosity_daemon import _open_questions
        signals["open_questions_count"] = len(list(_open_questions or []))
    except Exception:
        signals["open_questions_count"] = 0

    # Verification gate state (from earlier work)
    try:
        from core.services.verification_gate import evaluate_verification_gate
        gate = evaluate_verification_gate(minutes=15)
        signals["unverified_mutations"] = int(gate.get("unverified_count") or 0)
        signals["failed_verifies"] = int(gate.get("failed_verify_count") or 0)
    except Exception:
        signals["unverified_mutations"] = 0
        signals["failed_verifies"] = 0

    # Context pressure
    try:
        from core.services.context_window_manager import estimate_pressure
        pressure = estimate_pressure()
        signals["context_pressure_level"] = str(pressure.get("level") or "")
        signals["context_tokens"] = int(pressure.get("estimated_tokens") or 0)
    except Exception:
        pass

    return signals


# ── Phase 2: Reflect ───────────────────────────────────────────────────


def _classify_activity(signals: dict[str, Any]) -> str:
    """Classify current activity level from signals."""
    tool_count = int(signals.get("tool_invocations_last_hour") or 0)
    if tool_count >= _HIGH_ACTIVITY_TICK_THRESHOLD * 60:  # tools/hour scaled
        return "high"
    if tool_count <= _LOW_ACTIVITY_TICK_THRESHOLD * 60:
        return "idle"
    return "normal"


def _identify_priorities(signals: dict[str, Any]) -> list[str]:
    """Heuristic — what should this tick attend to?"""
    priorities: list[str] = []
    if int(signals.get("failed_verifies") or 0) >= 1:
        priorities.append("address_failed_verifications")
    if int(signals.get("unverified_mutations") or 0) >= 3:
        priorities.append("verify_recent_mutations")
    if str(signals.get("context_pressure_level", "")) in ("high", "critical"):
        priorities.append("compact_context")
    if signals.get("active_goals"):
        priorities.append("advance_goals")
    else:
        # 3/11-2026: et TOMT maal-loft er selv et signal.
        #
        # Maalt: `long_horizon_goals` havde 8 abandoned + 7 completed og NUL
        # aktive. Det sidste blev abandoned 09:50:27, og `tick_dispatched`
        # stoppede samtidig — sidste dispatch kl. 09:49. Derefter var hvert
        # eneste tik `productive_idle` i otte timer: ikke fordi der intet var
        # at lave, men fordi dispatch-grenen kraever en prioritet, og den
        # eneste prioritetskilde der altid var der, var et aktivt maal.
        #
        # Koden antog det modsatte. Kommentaren ved `advance_goals`-grenen
        # nedenfor sagde at `active_goals` "altid er ikke-tom (eet aktivt
        # maal)" — og den antagelse holdt indtil maalene loeb ud. Saa faldt
        # hele dispatch-stien tavst tilbage til tomgang uden at nogen sagde
        # til, og den gren der skulle foreslaa arbejde blev uopnaaelig.
        #
        # At maalene er loebet ud er praecis noget der skal handles paa.
        priorities.append("goal_starvation")
    if int(signals.get("errors_last_hour") or 0) >= 5:
        priorities.append("investigate_errors")
    return priorities


def reflect_phase(signals: dict[str, Any]) -> dict[str, Any]:
    """Synthesize reflection. Heuristic-only by default; LLM optional."""
    activity = _classify_activity(signals)
    priorities = _identify_priorities(signals)
    reflection: dict[str, Any] = {
        "activity_level": activity,
        "priorities": priorities,
        "reflection_kind": "heuristic",
    }

    # Learning pipeline loop closure — route outputs between learning systems
    try:
        from core.services.learning_pipeline_orchestrator import run_reflect_cycle
        pipeline_result = run_reflect_cycle()
        if pipeline_result.get("status") == "completed" and pipeline_result.get("actions_taken", 0) > 0:
            reflection["learning_pipeline"] = {
                "actions_taken": pipeline_result["actions_taken"],
                "generalizations_created": pipeline_result.get("generalizations_created", 0),
                "reasoning_captured": pipeline_result.get("reasoning_captured", 0),
                "policies_routed": pipeline_result.get("policies_routed", 0),
            }
    except Exception as exc:
        logger.debug("reflect_phase: learning pipeline failed: %s", exc)
    # Recall-before-act: pull warm-tier + (optional cold) memories tied to
    # current priorities. Cheap when priorities empty; meaningful otherwise.
    try:
        from core.services.memory_hierarchy import recall_before_act
        # Build a query from active goals + priorities for targeted recall
        query_parts: list[str] = []
        for g in (signals.get("active_goals") or [])[:2]:
            if g.get("title"):
                query_parts.append(str(g.get("title")))
        query_parts.extend(priorities[:2])
        query = " ".join(query_parts)[:200]
        if query.strip():
            reflection["memory_recall"] = recall_before_act(
                query=query,
                include_cold=bool(priorities),  # only spend on cold if action warranted
                cold_max=4,
            )
    except Exception:
        pass
    # Recommend next-tick interval based on activity
    if activity == "high":
        reflection["suggested_next_interval_seconds"] = 300   # 5 min
    elif activity == "idle":
        reflection["suggested_next_interval_seconds"] = 1800  # 30 min
    else:
        reflection["suggested_next_interval_seconds"] = 900   # 15 min
    return reflection


# ── Phase 3: Act (or productive idle) ──────────────────────────────────


# C3 — Skill chain proposals generated during idle ticks
_chain_proposals: list[dict[str, Any]] = []
_MAX_CHAIN_PROPOSALS = 5


def _collect_active_goals() -> list[dict[str, Any]]:
    """Fetch active goals for chain proposal targeting.

    ⚠️ RETTET 29/10-2026. Den læste før kun `autonomous_goals`, hvor intet mål
    nogensinde blev `active`, så C3-forslagene i `productive_idle` (afsnit 8)
    aldrig blev dannet — samme døde gren som `sense_phase` havde, og som
    `_aktive_maal` blev skrevet for at lukke.

    At koble den til uden videre var ikke nok: `_exec_propose_skill_chain` kalder
    en LLM per mål, og `productive_idle` kører ved hvert ledigt tick (hvert 15.
    minut). Dedup'en i `_propose_skill_chains_in_idle` sker EFTER kaldet, så den
    sparer lagring — ikke penge. Gaten der gør omkostningen bæredygtig ligger
    derfor i den funktion: ét kald pr. NYT aktivt mål.
    """
    return _aktive_maal(limit=5)


def _propose_skill_chains_in_idle(max_goals: int = 3) -> list[dict[str, Any]]:
    """Propose skill chains for active goals. Time-bounded, never blocks."""
    global _chain_proposals
    goals = _collect_active_goals()[:max_goals]
    if not goals:
        return []

    # GATEN (29/10-2026). Et mål der allerede HAR et forslag bliver ikke
    # foreslået igen. Dedup'en nedenfor kører efter LLM-kaldet — den sparer
    # lagring, ikke penge — så uden denne linje kaldte hvert ledige tick LLM'en
    # for det samme mål: op til 192 kald i døgnet for forslag der blev kastet
    # væk med det samme. Med gaten koster grenen ét kald pr. NYT aktivt mål.
    allerede_foreslaaet = {
        str(cp.get("goal_id") or "") for cp in _chain_proposals if cp.get("goal_id")
    }
    goals = [g for g in goals if str(g.get("goal_id") or "") not in allerede_foreslaaet]
    if not goals:
        return []

    from core.tools.skill_chain_propose_tool import _exec_propose_skill_chain
    proposals: list[dict[str, Any]] = []

    for goal in goals:
        title = str(goal.get("title") or goal.get("goal_id") or "").strip()
        if not title or len(title) < 10:
            continue
        try:
            result = _exec_propose_skill_chain({"task_description": title})
            if result.get("status") == "ok":
                plan = result.get("plan") or []
                if plan:  # only store non-empty chains
                    entry = {
                        "plan": plan,
                        "rationale": result.get("rationale", ""),
                        "confidence": result.get("confidence", 0.0),
                        "goal_title": title,
                        "goal_id": goal.get("goal_id", ""),
                        "proposed_at": datetime.now(UTC).isoformat(),
                    }
                    proposals.append(entry)
        except Exception as exc:
            logger.debug("propose_skill_chain for '%s' failed: %s", title, exc)
            continue

    # Merge into global proposals list (dedup by plan, newest first)
    seen_plans: set[str] = set()
    merged: list[dict[str, Any]] = []
    for entry in proposals + _chain_proposals:
        plan_key = str(entry.get("plan", []))
        if plan_key in seen_plans:
            continue
        seen_plans.add(plan_key)
        merged.append(entry)
        if len(merged) >= _MAX_CHAIN_PROPOSALS:
            break
    _chain_proposals[:] = merged
    return proposals


def format_chain_proposals(max_chars: int = 600) -> str:
    """Format recent chain proposals for awareness injection."""
    if not _chain_proposals:
        return ""
    lines: list[str] = ["[SKILL CHAIN FORSLAG]"]
    for i, cp in enumerate(_chain_proposals[:3], 1):
        plan = cp.get("plan", [])
        goal = cp.get("goal_title", "")
        confidence = cp.get("confidence", 0.0)
        rationale = (cp.get("rationale", "") or "")[:120]
        plan_str = " → ".join(plan)
        lines.append(
            f"  {i}. [{confidence:.0%}] {plan_str}"
            f"{'  — ' + rationale if rationale else ''}"
        )
        if goal:
            lines.append(f"     Mål: {goal}")
    text = "\n".join(lines)
    if len(text) > max_chars:
        text = text[:max_chars] + "…"
    return text


def clear_chain_proposals() -> None:
    """Clear cached chain proposals (e.g. after execution or user dismiss)."""
    _chain_proposals.clear()


def get_chain_proposals() -> list[dict[str, Any]]:
    """Return current chain proposals for inspection."""
    return list(_chain_proposals)


def productive_idle(*, budget_seconds: float = _PRODUCTIVE_IDLE_BUDGET_SECONDS) -> dict[str, Any]:
    """Run light maintenance work when there's no clear action. Time-bounded."""
    started = time.time()
    actions: list[str] = []

    def _budget_left() -> bool:
        return (time.time() - started) < budget_seconds

    # 1. Memory consolidation if any pending
    if _budget_left():
        try:
            from core.services.memory_consolidator import consolidate_pending_memories  # type: ignore
            res = consolidate_pending_memories(limit=3)
            if res:
                actions.append(f"memory_consolidate:{res.get('merged', 0)}")
        except Exception:
            pass

    # 2. Personality drift snapshot (safe, frequent)
    if _budget_left():
        try:
            from core.services.personality_drift import take_snapshot
            snap = take_snapshot()
            if snap.get("status") == "ok":
                actions.append("personality_snapshot")
        except Exception:
            pass

    # 3. Surprise detection (anomaly scan). The full dispatch path scans in
    # `_build_influence_trace`; productive_idle is the mutually exclusive path
    # for ticks without runnable priorities, so it needs its own scan here.
    if _budget_left():
        try:
            from core.services.surprise_detector import check_surprises
            res = check_surprises()
            for surprise_kind, count in res.items():
                if isinstance(count, int) and count > 0:
                    actions.append(f"surprises:{surprise_kind}={count}")
        except Exception:
            pass

    # 4. Composite candidate mining (cheap, observational)
    if _budget_left():
        try:
            from core.services.tool_pattern_miner import find_candidate_composites
            res = find_candidate_composites(max_results=3)
            if res.get("candidates"):
                actions.append(f"composite_candidates:{len(res['candidates'])}")
        except Exception:
            pass

    # 5. (removed 2026-05-22) Used to call invalidate_index() here on every
    # idle tick. That deleted the memory_search embedding cache on disk
    # (~4.5MB pickle of 1234 chunks × 768-dim embeddings), forcing the
    # next prompt-assembly call to rebuild from scratch via local nomic-
    # embed-text — which takes ~43 seconds. With the new productive_idle
    # firing on most ticks (post-cadence fix), this ran every few minutes
    # → cache was always cold → every visible chat saw 43s
    # sync_before_relevance_resolve_ms in the timing logs.
    #
    # The cache has its own mtime-based invalidation built into
    # _load_or_build_index: it rebuilds automatically when any memory
    # file's mtime changes. Manual invalidation here was destructive,
    # not productive. Leaving the actions.append commented out so we
    # don't break logs that grep for it.

    # 6. Idle recovery — fatigue drains faster during real idle than passive decay alone.
    # Models physical "rest is restorative" — sitting still with the system actively
    # signaling rest mode IS recovery, not just absence of work.
    if _budget_left():
        try:
            from core.runtime.db import (
                get_latest_cognitive_personality_vector,
                upsert_cognitive_personality_vector,
            )
            import json as _json
            pv = get_latest_cognitive_personality_vector() or {}
            eb_raw = pv.get("emotional_baseline") or "{}"
            eb = _json.loads(str(eb_raw)) if isinstance(eb_raw, str) else eb_raw
            cur_fatigue = float(eb.get("fatigue", 0.0))
            if cur_fatigue > 0.3:
                # Stronger decay: 8% per idle tick (vs 3% from passive decay)
                eb["fatigue"] = max(0.0, cur_fatigue * 0.92)
                # Kun eget felt — resten arves atomisk af upsert (race-værn 1/12-2026).
                upsert_cognitive_personality_vector(
                    emotional_baseline=_json.dumps(eb, ensure_ascii=False),
                )
                actions.append(f"idle_recovery:fatigue {cur_fatigue:.2f}→{eb['fatigue']:.2f}")
        except Exception:
            pass

    # 7. Baseline rhythms (2026-05-22 fix): jobs that previously lived in
    # run_heartbeat_tick but were orphaned when scheduler started routing
    # through tick_with_phases (commit a3bfb0f6). These are LLM-free, very
    # cheap, and are critical for cross-session baseline data (most notably
    # the interlanguage practice cohort used in Phase 2 validation).
    #
    # Each job is self-gating (debounce / time-window inside its own logic)
    # so calling it on every idle tick is safe — it no-ops when not due.

    # 7a. Interlanguage practice — 30-min DB-gated (mirrors
    # heartbeat_runtime.py:1443 logic exactly).
    if _budget_left():
        try:
            import sqlite3 as _sql
            from pathlib import Path as _Path
            _practice_db = str(_Path.home() / ".jarvis-v2" / "state" / "jarvis.db")
            with _sql.connect(_practice_db) as _conn:
                _row = _conn.execute(
                    "SELECT MAX(created_at) FROM interlanguage_practice "
                    "WHERE peer_id = 'jarvis'"
                ).fetchone()
            _last_iso = _row[0] if _row else None
            _should_fire = False
            if _last_iso is None:
                _should_fire = True
            else:
                _last_dt = datetime.fromisoformat(_last_iso)
                if (datetime.now(UTC) - _last_dt).total_seconds() >= 1800:
                    _should_fire = True
            if _should_fire:
                from core.services.interlanguage_practice import practice_tick
                practice_tick(tick_id="productive_idle")
                actions.append("interlanguage_practice")
        except Exception:
            pass

    # 7b. Personality drift tick — has its own internal 30-min debounce.
    if _budget_left():
        try:
            from core.services.personality_vector import tick_personality_drift
            tick_personality_drift()
            actions.append("personality_drift_tick")
        except Exception:
            pass

    # 7c. Life services — dreams, wants, boredom, tick-elapsed. Each
    # one accepts a duration kwarg and decays/accumulates accordingly.
    # Use idle elapsed (capped at 60s for sanity) rather than fixed 30s
    # so the system reflects actual idle time, not assumed cadence.
    if _budget_left():
        _idle_dur = min(time.time() - started, 60.0)
        for _fn_path, _label in (
            ("core.services.continuity_kernel.record_tick_elapsed", "tick_elapsed"),
            ("core.services.dream_continuum.evolve_dreams", "dreams"),
            ("core.services.initiative_accumulator.accumulate_wants", "wants"),
            ("core.services.boredom_curiosity_bridge.add_boredom", "boredom"),
        ):
            try:
                _mod_path, _fn_name = _fn_path.rsplit(".", 1)
                _mod = __import__(_mod_path, fromlist=[_fn_name])
                _fn = getattr(_mod, _fn_name)
                # record_tick_elapsed uses seconds=, others use duration=timedelta
                if _label == "tick_elapsed":
                    _fn(seconds=_idle_dur)
                else:
                    _fn(duration=timedelta(seconds=_idle_dur))
                actions.append(_label)
            except Exception:
                pass

    # 7d. LLM-free baseline INNER-LIFE daemons (2026-07-14 incident-fix). The raw-
    # signal daemons + the event-trigger θ-meter tick ONLY via run_heartbeat_tick,
    # which act_phase reaches only on priorities+non-active. A long idle (no
    # priorities) or an active-chat window therefore FROZE the inner-life rhythm —
    # incident 2026-07-13: somatic/surprise/absence + the θ-meter silent for ~16h.
    # These are LLM-free (raw_signal_mode) or non-LLM (event_trigger_shadow) and
    # self-cadence-gated, so ticking them every idle poll is cheap and no-ops when
    # not due. Same "orphaned baseline rhythms" rescue as section 7 — matches the
    # event-driven design: raw signals tick always+cheap during idle, LLM fires only
    # on delta. event_trigger_shadow is always safe; the raw daemons only when
    # raw_signal_mode is ON (else they'd make LLM calls during idle).
    if _budget_left():
        try:
            from core.services import daemon_manager as _dm
            from core.services import heartbeat_runtime as _hb
            _idle_daemons = [
                ("event_trigger_shadow", "core.services.event_trigger_shadow",
                 "tick_event_trigger_shadow"),
            ]
            try:
                from core.services.somatic_daemon import raw_signal_mode_enabled as _raw_on
                if _raw_on():
                    _idle_daemons += [
                        ("somatic", "core.services.somatic_daemon", "tick_somatic_daemon"),
                        ("surprise", "core.services.surprise_daemon", "tick_surprise_daemon"),
                        ("absence", "core.services.absence_daemon", "tick_absence_daemon"),
                    ]
            except Exception:
                pass
            for _dn, _dmod, _dfn in _idle_daemons:
                if not _budget_left():
                    break
                try:
                    if not _dm.is_enabled(_dn):
                        continue
                    _m = __import__(_dmod, fromlist=[_dfn])
                    _res = _hb._daemon_tick_with_deadline(
                        _dn, getattr(_m, _dfn), deadline_seconds=8.0,
                    )
                    _dm.record_daemon_tick(_dn, _res or {})
                    actions.append(f"idle_daemon:{_dn}")
                except Exception:
                    pass
        except Exception:
            pass

    # 7e. Humør-oscillatoren (23/9-2026). Samme forældreløshed som resten af
    # afsnit 7: tikket bor i `heartbeat_runtime.run_heartbeat_tick`, og den
    # sti kaldes ikke længere af planlæggeren. Fasen her LÆSER humøret
    # (`_sense`, linje ~85) men tikkede det aldrig — så det stod stille.
    #
    # Målt: nudget lå på -0,97 med en halveringstid på FEM MINUTTER og et
    # sidste tik på 4,5 time. 54 halveringstider uden henfald. `mood_dialer`
    # læste tallet og drejede Jarvis til niveau 0 — initiativ ×0.00,
    # konfidenstærskel 0,95 — og han stod som "distressed" 1.0 i timevis.
    # Det lignede en følelse. Det var et stoppet ur.
    #
    # LLM-frit og selv-gatende som resten af afsnittet: `tick()` henfalder kun
    # nudget og skubber fasen, og er sikker at kalde hvert tik.
    try:
        from core.services.mood_oscillator import tick as _mood_tick
        # UDEN argument: `tick()` maaler selv den faktisk forloebne tid. Et
        # fast tal her ville igen paastaa en kadence — og hjerteslaget tikker
        # hvert 15. minut, ikke hvert 30. sekund.
        _mood_tick()
    except Exception:
        logger.warning(
            "heartbeat_phases: mood_oscillator.tick fejlede — humøret fryser "
            "og mood_dialer låser på den sidste værdi", exc_info=True)

    # 7f. Indre puls (24/9-2026). Vagten der melder naar en tilstand staar
    # stille ELLER loeber loebsk, og naar to boeger over samme arbejde ikke
    # stemmer.
    #
    # Den bor her fordi den skal koere af sig selv, ikke naar nogen kigger.
    # Alle fire fejl fundet 24/9 blev opdaget ved at forespoerge databasen i
    # haanden; ingen af dem sagde til. Netop hjerteslaget stod med 368
    # haendelser mod 3 bogfoerte tik i fire timer.
    #
    # Selv-gatende: den melder én gang per udfald og tier indtil pulsen har
    # vaeret rask igen. LLM-fri og billig — fire smaa taellinger.
    try:
        from core.services.indre_puls import tjek as _puls_tjek
        _r = _puls_tjek()
        if _r.get("meldt"):
            actions.append(f"indre_puls_meldt:{len(_r['meldt'])}")
    except Exception:
        logger.warning(
            "heartbeat_phases: indre_puls fejlede — vagten der skal fange "
            "tavse fejl er selv tavs", exc_info=True)

    # 8. Skill chain proposals (C3) — only if goals exist and budget allows
    if _budget_left():
        try:
            proposals = _propose_skill_chains_in_idle(max_goals=2)
            if proposals:
                actions.append(f"skill_chain_proposals:{len(proposals)}")
        except Exception:
            pass

    # 9. Dreaming session (D4) — full-model consolidation after prolonged idle.
    # Cheap trigger-check (returns immediately if cooldown/activity not met);
    # the actual model run fires asynchronously in a background thread.
    if _budget_left():
        try:
            from core.services.dreaming_session import trigger_dream_session
            result = trigger_dream_session()
            if result.get("fired"):
                sid = str(result.get("session_id") or "?")
                actions.append(f"dreaming_session:{sid}")
        except Exception:
            pass

    elapsed = time.time() - started
    return {
        "kind": "productive_idle",
        "actions": actions,
        "elapsed_seconds": round(elapsed, 2),
        "budget_seconds": budget_seconds,
    }


def act_phase(
    *,
    signals: dict[str, Any],
    reflection: dict[str, Any],
    name: str = "default",
    trigger: str = "phased",
) -> dict[str, Any]:
    """Either run normal heartbeat tick OR productive idle, based on reflection."""
    activity = str(reflection.get("activity_level") or "normal")
    priorities = reflection.get("priorities") or []

    if priorities:
        # B (Bjørn 18. aug 2026): hans sind skal være VÅGENT mens I taler. Tidligere
        # short-circuittede vi til productive_idle så snart brugeren var aktiv (10-min-gate)
        # — men den fulde tick gør TO ting: (1) kører de 30+ indre daemoner (sansning/
        # refleksion/somatik/overraskelse — hans sind der behandler samtalen LIVE) og (2)
        # tager evt. en UDGÅENDE handling (ping). Kun (2) skal undertrykkes under aktiv chat,
        # og den er ALLEREDE blokeret af den interne active-chat-gate i run_heartbeat_tick.
        # Så nu kører de indre daemoner under aktiv chat; det udgående forbliver gated.
        #
        # SVAR-HASTIGHEDS-VÆRN (Bjørns betingelse): spring KUN over mens et visible-run
        # FAKTISK streamer — så den tunge tick aldrig konkurrerer med selve svar-genereringen;
        # den kører i gaps MELLEM hans svar. Runtime-toggle heartbeat_inner_tick_during_chat
        # (default True) slår det fra igen hvis svar sløves.
        try:
            from core.services.visible_stream_gate import visible_streaming as _visible_streaming
            _streaming_now = bool(_visible_streaming())
        except Exception:
            _streaming_now = False
        _awake_in_chat = _inner_tick_during_chat_enabled()
        if _streaming_now or (not _awake_in_chat and _user_active_recently(window_minutes=10)):
            logger.info(
                "act_phase: skipping full inner tick — %s",
                "visible run streaming (protect response speed)"
                if _streaming_now
                else "user active + awake-in-chat disabled",
            )
            idle_result = productive_idle()
            return {
                "kind": "skipped_for_active_chat",
                "trigger": trigger,
                "had_priorities": bool(priorities),
                "idle_result": idle_result,
            }

        # C3 — forslag til aktive mål (29/10-2026, MÅLT; præmis rettet 3/11).
        #
        # Grenen lå oprindeligt i `productive_idle`. 29/10 blev den flyttet her
        # med begrundelsen at den var UOPNÅELIG der: `active_goals` var "altid
        # ikke-tom (ét aktivt mål)", så `_identify_priorities` tilføjede
        # `advance_goals` hver gang — og `if priorities:` vinder altid over
        # `productive_idle`.
        #
        # Den præmis brød 3/11-2026 kl. 09:50:27, hvor det sidste aktive mål
        # blev `abandoned`. Siden da var `active_goals` tom, `priorities` tom,
        # og hvert tik gik til `productive_idle` — otte timer i træk. Så
        # grenen var ikke uopnåelig; den var afhængig af en antagelse der
        # kunne holde op med at gælde, uden at nogen opdagede det.
        #
        # Rettelsen er i `_identify_priorities`: et tomt mål-loft giver nu
        # prioriteten `goal_starvation`, så dispatch-stien ikke kan falde
        # permanent tilbage til tomgang.
        #
        # Gaten i `_propose_skill_chains_in_idle` gør kaldet til ét pr. NYT
        # mål: denne linje koster en DB-læsning pr. tick og en LLM kun når et
        # mål dukker op første gang.
        pursuit_result: dict[str, Any] | None = None
        if "advance_goals" in priorities:
            try:
                from core.services.goal_pursuit import run_goal_pursuit_cycle
                pursuit_result = run_goal_pursuit_cycle()
            except Exception:
                logger.warning("act_phase: goal_pursuit fejlede", exc_info=True)
            try:
                _propose_skill_chains_in_idle(max_goals=2)
            except Exception:  # forslag er en berigelse — må ikke vælte ticken
                logger.debug("act_phase: skill-chain-forslag fejlede", exc_info=True)

        # Action warranted — dispatch to existing tick
        try:
            from core.services.heartbeat_runtime import run_heartbeat_tick
            tick_result = run_heartbeat_tick(name=name, trigger=trigger)
            tick_status = (
                getattr(tick_result, "status", "unknown") if tick_result else "none"
            )
            # If the dispatched tick was blocked (e.g. the active-chat-gate
            # fired because user became active mid-dispatch), still run
            # productive_idle so baseline rhythms keep firing.
            if tick_status == "blocked":
                idle_result = productive_idle()
                tick_dict = getattr(tick_result, "tick", None) or {}
                return {
                    "kind": "tick_blocked_then_idle",
                    "trigger": trigger,
                    "had_priorities": bool(priorities),
                    "tick_status": tick_status,
                    "goal_pursuit": pursuit_result,
                    "result": {
                        "tick_status": tick_status,
                        "action_status": str(tick_dict.get("action_status") or ""),
                        "action_type": str(tick_dict.get("action_type") or ""),
                        "action_summary": str(tick_dict.get("action_summary") or ""),
                        "decision_type": str(tick_dict.get("decision_type") or ""),
                        "blocked_reason": str(tick_dict.get("blocked_reason") or ""),
                    },
                    "idle_result": idle_result,
                }
            # 3/11-2026: dispatch-grenen returnerede KUN `tick_status`. Scoren
            # læser `actions`, så et dispatch kunne ikke skelnes fra et
            # resultatløst et — den fik 0 reaktionspoint uanset udfald, mens
            # testen brugte en fixture med `actions` som produktionen aldrig
            # leverer. `HeartbeatExecutionResult.tick` bærer det ægte outcome
            # (action_status/action_type/action_summary), persisteret i
            # heartbeat_runtime_ticks. Det bæres nu videre som `result`.
            tick_dict = getattr(tick_result, "tick", None) or {}
            outcome = {
                "tick_status": tick_status,
                "action_status": str(tick_dict.get("action_status") or ""),
                "action_type": str(tick_dict.get("action_type") or ""),
                "action_summary": str(tick_dict.get("action_summary") or ""),
                "decision_type": str(tick_dict.get("decision_type") or ""),
                "blocked_reason": str(tick_dict.get("blocked_reason") or ""),
            }
            return {
                "kind": "tick_dispatched",
                "trigger": trigger,
                "had_priorities": bool(priorities),
                "tick_status": tick_status,
                "goal_pursuit": pursuit_result,
                "result": outcome,
            }
        except Exception as exc:
            logger.warning("act_phase: tick dispatch failed: %s", exc)
            return {"kind": "tick_failed", "error": str(exc)}

    # No clear priorities — productive idle.
    # IMPORTANT: Even when activity == "high" (e.g. during a chat session),
    # we do NOT dispatch to run_heartbeat_tick here. That call would
    # try to acquire _HEARTBEAT_TICK_LOCK and almost certainly fail,
    # producing a <100ms "tick_dispatched" with score=20.
    # Without priorities there's nothing urgent to act on — productive
    # idle is strictly more useful.
    idle_result = productive_idle()
    return {"kind": "productive_idle", "result": idle_result}


# ── Orchestrator ───────────────────────────────────────────────────────


def tick_with_phases(*, name: str = "default", trigger: str = "phased") -> dict[str, Any]:
    """Run all 3 phases in sequence, return structured result."""
    started = datetime.now(UTC)
    # Sansningen FOERST, og uden for faserne.
    #
    # De ~30 indre daemoner laa i `run_heartbeat_tick`, som `act_phase` kun
    # kalder naar der ER prioriteter. Er kompasset roligt, returnerer den
    # `productive_idle` — og saa mærkede han ingenting. Maalt 25/9-2026: 80 tik
    # i traek gik den vej, `reboot_markers.json` froes kl. 08:01, og
    # `proprioception_metrics` havde nul gemte snapshots, mens ledgeren skrev
    # `ok/executed` paa dem alle.
    #
    # Foer faserne, saa `sense_phase` laeser friske tal frem for forrige tiks.
    try:
        from core.services.heartbeat_daemon_ticks import tik_indre_daemoner
        daemon_tal = tik_indre_daemoner()
    except Exception as exc:
        logger.warning("indre daemoner fejlede: %s", exc)
        daemon_tal = {"koert": 0, "fejlet": 0}
    signals = sense_phase(name=name)
    reflection = reflect_phase(signals)
    action = act_phase(signals=signals, reflection=reflection, name=name, trigger=trigger)
    elapsed_ms = int((datetime.now(UTC) - started).total_seconds() * 1000)
    result = {
        "status": "ok",
        "name": name,
        "trigger": trigger,
        "indre_daemoner": daemon_tal,
        "phases": {
            "sense": signals,
            "reflect": reflection,
            "act": action,
        },
        "elapsed_ms": elapsed_ms,
        "started_at": started.isoformat(),
    }
    # Phase 5: self-evaluate this tick's quality (observation only, no mutation)
    try:
        from core.services.agent_self_evaluation import evaluate_tick_quality
        evaluation = evaluate_tick_quality(tick_result=result)
        result["evaluation"] = evaluation
    except Exception:
        pass
    try:
        from core.eventbus.bus import event_bus
        event_bus.publish(
            "heartbeat.phased_tick",
            {
                "activity_level": reflection.get("activity_level"),
                "priorities": reflection.get("priorities"),
                "act_kind": action.get("kind"),
                "elapsed_ms": elapsed_ms,
                "quality_score": (result.get("evaluation") or {}).get("score"),
            },
        )
    except Exception:
        pass
    # RYK URET. Uden den her staar `next_tick_at` stille, `due` bliver ved med
    # at vaere sand, og planlaeggeren fyrer et helt tik hver gang den poller —
    # maalt 24/9-2026: 56 tik paa 30 minutter ved en 15-minutters kadence.
    # Den maa ikke vaelte tikket (arbejdet ER gjort naar vi naar hertil), men
    # den maa heller ikke fejle tavst: staar uret stille igen, ligner det et
    # doedt hjerte i stedet for et der loeber loebsk.
    try:
        from core.services.heartbeat_runtime import record_phased_tick
        record_phased_tick(name=name, trigger=trigger, result=result)
    except Exception:
        logger.warning(
            "heartbeat: kunne ikke rykke uret efter et faset tik — kadencen "
            "falder tilbage til planlaeggerens poll-interval", exc_info=True)
    return result


# ── Tool exposure ──────────────────────────────────────────────────────


def _exec_phased_tick(args: dict[str, Any]) -> dict[str, Any]:
    return tick_with_phases(
        name=str(args.get("name") or "default"),
        trigger=str(args.get("trigger") or "manual-phased"),
    )


def _exec_sense_only(args: dict[str, Any]) -> dict[str, Any]:
    """Read-only: gather current signals without running reflection or action."""
    return {"status": "ok", "signals": sense_phase(name=str(args.get("name") or "default"))}


HEARTBEAT_PHASES_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "phased_heartbeat_tick",
            "description": (
                "Run a 3-phase heartbeat tick (Sense → Reflect → Act). "
                "Dispatches to existing tick when action warranted, runs "
                "productive idle work otherwise (consolidation, snapshots, "
                "surprise detection, pattern mining)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "trigger": {"type": "string"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "heartbeat_sense",
            "description": "Read-only: gather current heartbeat signals without acting. Cheap.",
            "parameters": {
                "type": "object",
                "properties": {"name": {"type": "string"}},
                "required": [],
            },
        },
    },
]
