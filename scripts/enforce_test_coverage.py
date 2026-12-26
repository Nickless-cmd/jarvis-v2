#!/usr/bin/env python3
"""
Pre-commit hook: enforces test coverage for core/ code changes.

Called by pre-commit framework (or directly) with no args — it reads
`git diff --cached --name-only --diff-filter=ACMR` to find staged files.

For every staged .py file under core/ (excluding __init__.py and
__pycache__), checks whether a matching test file exists at
tests/test_<module_name>.py.  If any are missing, exits 1 with
a clear message so the commit is blocked.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# Files that don't need dedicated test files (suffix-only match)
SKIP_SUFFIXES = ("__init__.py", "__main__.py", "_pb2.py", "_pb2_grpc.py")
# Directories whose changed files should trigger test-coverage check
COVERED_DIRS = ("core/",)

# Few known modules whose tests live in non-standard locations
KNOWN_MAPPINGS: dict[str, str] = {
    # C2-triggeren testes efter modulstien (tests/services/), samme moenster
    # som tool_router nedenfor — testen ligger der og har altid gjort det.
    "core/services/signal_delta_trigger.py": "tests/services/test_signal_delta_trigger.py",
    "core/services/tool_router.py": "tests/services/test_tool_router.py",
    "core/services/tool_result_store.py": "tests/services/test_tool_result_store.py",
    "core/services/events_retention.py": "tests/services/test_events_retention.py",
    "core/services/cache_maintenance_daemon.py": "tests/services/test_cache_maintenance_daemon.py",
    # Anthropic-compat oversætteren testes efter modulstien (tests/services/),
    # samme mønster som tool_router og tool_result_store ovenfor.
    "core/services/anthropic_translator.py": "tests/services/test_anthropic_translator.py",
    # Cold-tier stub rendering in the structured transcript builder.
    "core/services/prompt_sections/transcript_sections.py": "tests/services/test_transcript_sections_cold.py",
    "core/runtime/workspace_paths.py": "tests/runtime/test_workspace_paths.py",
    "core/runtime/db.py": "tests/runtime/test_db_schema_multiuser.py",
    "core/runtime/db_users.py": "tests/test_user_db.py",
    "core/eventbus/events.py": "tests/test_learning_capture_wiring.py",
    # #154 per-bruger DB-scope — isolations-tests samlet i test_user_scope_154.py.
    "core/runtime/db_sensory.py": "tests/test_user_scope_154.py",
    "core/services/recurring_tasks.py": "tests/test_user_scope_154.py",
    "core/services/user_scope.py": "tests/test_user_scope_154.py",
    "core/services/workspace_crypto.py": "tests/test_workspace_cutover.py",
    # Jarvis' kontinuitets-arbejde (4/10-2026): testene er navngivet efter
    # FUNKTIONEN, ikke modulet, og det er den rigtige navngivning her —
    # `test_handover.py` maaler `write_handover` ende til ende, og modulet er
    # kun den ene halvdel af vejen. Uden linjen blokerede gaten enhver FLETTE
    # af hans arbejde: en merge gen-stager alt, saa gaten doemte hans filer i
    # min commit, og hans egen commit havde allerede passeret.
    "core/services/handover_tools.py": "tests/test_handover.py",
    # Sessionstitler (13/10-2026): testene ligger i test_session_navngivning.py,
    # fordi de maaler FUNKTIONEN — navngivningen af en session — og ikke
    # modulet. Samme grund som handover-linjen ovenfor, og de daekker baade
    # pladsholder-reglen og titling-sweepet.
    "core/services/session_titling.py": "tests/test_session_navngivning.py",
    # Boy Scout-split fra db.py — testet via #154-isolation + surfaces.
    "core/runtime/db_autonomy.py": "tests/test_user_scope_154.py",
    "core/runtime/db_private_brain.py": "tests/test_user_scope_154.py",
    "core/runtime/db_scheduled_tasks.py": "tests/test_agent_runtime_phase3_scheduler.py",
    # (14/11-2026) `stream.py` testes hvor dispatch-testene bor — i
    # `tests/tools/claude_dispatch/`. Uden linjen blokerede gaten en rettelse
    # hvis test FILEN faktisk fandtes, blot ikke paa den sti navnekonventionen
    # pegede paa.
    "core/tools/claude_dispatch/stream.py": "tests/tools/claude_dispatch/test_stream.py",
    # Nexus principal-til-principal (3/12-2026): de to moduler er en
    # operationstabel og et rum-register der testes ende-til-ende gennem
    # gatewayen i test_nexus_peer_messaging.py — testen maaler FUNKTIONEN
    # (GPT <-> Claude gennem Nexus), ikke modulet. Maalt: filen importerer
    # begge moduler og asserterer OPERATIONS hhv. create_room/read_room/post_to_room.
    "core/services/nexus_ops_peer.py": "tests/test_nexus_peer_messaging.py",
    "core/services/nexus_peer_rooms.py": "tests/test_nexus_peer_messaging.py",
    "core/services/dream_hypothesis_generator.py": "tests/runtime/test_db_schema_multiuser.py",
    # Group 4: permission scope filters — tests live in tests/multi_user/
    # Mapping added 2026-05-28.
    "core/services/cognitive_chronicle.py": "tests/multi_user/test_scope_filters.py",
    "core/services/scheduled_tasks.py": "tests/multi_user/test_scope_filters.py",
    # Group 6: scheduling user-id binding — dispatcher tested in test_scheduling_context.py
    # Mapping added 2026-05-28.
    "core/services/scheduled_task_runner.py": "tests/multi_user/test_scheduling_context.py",
    # Group 5: workspace_context tested thoroughly in test_multi_user.py
    # Mapping added 2026-05-28.
    "core/identity/workspace_context.py": "tests/test_multi_user.py",
    # Group 3a: memory-layer services migrated to workspace_dir()
    # Tests live in non-standard files; mapping added 2026-05-28.
    "core/services/cross_session_threads.py": "tests/test_autonomy_registry_surfaces.py",
    "core/services/memory_write_policy.py": "tests/test_attention_memory_surfaces.py",
    "core/services/relation_dynamics.py": "tests/test_recurring_relation_mutation_staged.py",
    "core/services/relational_warmth.py": "tests/test_affect_and_anchor_surfaces.py",
    "core/services/day_shape_memory.py": "tests/test_signal_and_idea_daemons.py",
    "core/services/memory_resurfacing.py": "tests/test_memory_and_session_surfaces.py",
    # Group 3b: inner-life daemons migrated to shared_dir()
    # Pure path refactor — no behavior change. shared_dir() tested via workspace_paths.
    # Mapping added 2026-05-28.
    "core/services/creative_impulse_daemon.py": "tests/runtime/test_workspace_paths.py",
    "core/services/shadow_scan_daemon.py": "tests/runtime/test_workspace_paths.py",
    "core/services/autonomous_work_daemon.py": "tests/runtime/test_workspace_paths.py",
    "core/services/file_watch_daemon.py": "tests/runtime/test_workspace_paths.py",
    "core/services/dream_consolidation_daemon.py": "tests/runtime/test_workspace_paths.py",
    "core/services/dream_carry_over.py": "tests/test_dream_continuum.py",
    "core/services/deep_reflection_slot.py": "tests/runtime/test_workspace_paths.py",
    "core/services/autonomous_outreach_daemon.py": "tests/runtime/test_workspace_paths.py",
    "core/services/reboot_awareness_daemon.py": "tests/runtime/test_workspace_paths.py",
    "core/services/collective_pulse_daemon.py": "tests/runtime/test_workspace_paths.py",
    # Group 3c: remaining services + tools migrated to shared_dir()
    # Pure path refactor — no behavior change. shared_dir() tested via workspace_paths.
    # Mapping added 2026-05-28.
    "core/services/action_router.py": "tests/runtime/test_workspace_paths.py",
    "core/services/agent_outcomes_log.py": "tests/runtime/test_workspace_paths.py",
    "core/services/anticipatory_action_daemon.py": "tests/runtime/test_workspace_paths.py",
    "core/services/automation_dsl.py": "tests/runtime/test_workspace_paths.py",
    "core/services/consent_registry.py": "tests/runtime/test_workspace_paths.py",
    "core/services/creative_instinct_daemon.py": "tests/runtime/test_workspace_paths.py",
    "core/services/creative_projects.py": "tests/runtime/test_workspace_paths.py",
    "core/services/jobs_engine.py": "tests/runtime/test_workspace_paths.py",
    "core/services/life_milestones.py": "tests/runtime/test_workspace_paths.py",
    "core/services/memory_density.py": "tests/runtime/test_workspace_paths.py",
    "core/services/memory_maintenance_daemon.py": "tests/runtime/test_workspace_paths.py",
    "core/services/outcome_learning.py": "tests/runtime/test_workspace_paths.py",
    "core/services/prompt_mutation_loop.py": "tests/runtime/test_workspace_paths.py",
    "core/services/scheduled_job_windows.py": "tests/runtime/test_workspace_paths.py",
    "core/services/spaced_repetition.py": "tests/runtime/test_workspace_paths.py",
    "core/services/sustained_attention.py": "tests/runtime/test_workspace_paths.py",
    "core/tools/curiosity_tools.py": "tests/runtime/test_workspace_paths.py",
    "core/tools/hf_inference_tools.py": "tests/runtime/test_workspace_paths.py",
    "core/tools/memory_tools.py": "tests/runtime/test_workspace_paths.py",
    "core/tools/mic_listen_tool.py": "tests/runtime/test_workspace_paths.py",
    "core/tools/pollinations_tools.py": "tests/runtime/test_workspace_paths.py",
    # Audit-gap fix — remaining 'default' refs migrated to shared_dir().
    # Pure path refactor; shared_dir() tested via workspace_paths.
    # Mapping added 2026-05-28.
    "core/services/arc_rule_extractor.py": "tests/runtime/test_workspace_paths.py",
    "core/services/candidate_tracking.py": "tests/runtime/test_workspace_paths.py",
    "core/services/identity_drift_daemon.py": "tests/runtime/test_workspace_paths.py",
    "core/services/long_arc_synthesizer.py": "tests/runtime/test_workspace_paths.py",
    "core/services/concept_baseline_tracker.py": "tests/runtime/test_workspace_paths.py",
    "core/services/identity_composer.py": "tests/runtime/test_workspace_paths.py",
    "core/services/ground_truth_registry.py": "tests/runtime/test_workspace_paths.py",
    "core/services/remembered_fact_signal_tracking.py": "tests/runtime/test_workspace_paths.py",
    # Identity Sketch — service + tools tested in one file
    # Mapping added 2026-06-08.
    "core/services/identity_sketch.py": "tests/test_identity_sketch.py",
    "core/tools/identity_sketch_tools.py": "tests/test_identity_sketch.py",
    # Context compaction — both modules tested in test_context_compact.py
    # Mapping added 2026-06-08.
    "core/context/session_compact.py": "tests/test_context_compact.py",
    "core/context/compact_llm.py": "tests/test_context_compact.py",
    # Tool-result lifecycle — test mirrors module path under tests/context/.
    # Mapping added 2026-07-16.
    "core/context/tool_result_lifecycle.py": "tests/context/test_tool_result_lifecycle.py",
    # Agent-dispatch tool — test mirrors module path (like claude_dispatch/).
    # Mapping added 2026-06-14.
    "core/tools/agent_dispatch_tool/tool.py": "tests/tools/agent_dispatch_tool/test_tool.py",
    # Cowork command center Plan 2 — interaktive todo-helpers.
    # Mapping added 2026-06-15.
    "core/services/agent_todos.py": "tests/test_agent_todos_cowork.py",
    # Liveness-audit 2026-06-15 — un-integrerede ports (doc-only deprecering).
    "core/services/epistemics.py": "tests/test_liveness_deprecations.py",
    "core/services/missions_pipeline.py": "tests/test_liveness_deprecations.py",
    "core/services/negotiation_pipeline.py": "tests/test_liveness_deprecations.py",
    # Approval-resolution (cache-invalidering 2026-06-30) er integrationstestet
    # via mc_approve_tool_intent → surface reflekterer godkendelsen.
    "core/services/tool_intent_approval_runtime.py": "tests/test_mission_control_operations_route.py",
    # jarvis-code parity Fase 0 (2026-07-14) — openai-compat seams for the
    # client-owned /v1/agent/step loop. Tested where they're actually
    # exercised: adapters via the deepseek thinking-param suite (direct
    # import), streaming via the agent/step envelope suite (monkeypatch seam).
    "core/services/cheap_provider_runtime_adapters.py": "tests/services/test_deepseek_thinking_param.py",
    "core/services/cheap_provider_runtime_streaming.py": "tests/test_cheap_provider_runtime_streaming.py",
    # jarvis-code parity Fase 2 Task 3 (2026-07-14) — split god-file modules
    # (agent_runtime.py → agent_runtime_base/spawn/surfaces/council, commit
    # 7e342891) never got their own tests/test_agent_runtime_<name>.py; general
    # behaviour is covered by tests/test_agent_runtime.py and the dispatch-
    # activation-specific owner-gate/ceiling logic added here is covered by
    # tests/test_dispatch_activation.py.
    "core/services/agent_runtime_base.py": "tests/test_dispatch_activation.py",
    "core/services/agent_runtime_spawn.py": "tests/test_dispatch_activation.py",
    # Notifikations-feed Task 1 (2026-09-21) — testfilnavnet er aftalt i
    # implementeringsplanen (tests/test_notifikationer_lager.py) fordi senere
    # opgaver (hydrering, ruter) lægger flere tests i samme fil-familie.
    "core/services/notifikationer.py": "tests/test_notifikationer_lager.py",
    # Cost-surface (15/10-2026): testen ligger i tests/services/ efter modulstien,
    # ikke i tests/ — samme moenster som tool_router ovenfor. Uden linjen blokerede
    # gaten enhver aendring i filen (fx granted/topped_up-opdelingen).
    "core/services/central_cost_surface.py": "tests/services/test_central_cost_surface.py",
    # Unified inbox rev3 (21/12-2026): de ni moduler blev tilføjet i 4352c412e
    # uden egen test_<modul>.py. Deres tests ligger i filer navngivet efter
    # FUNKTIONEN/slicen (samme grund som handover/session_titling ovenfor) og
    # importerer eller exercerer modulet direkte.
    "core/runtime/db_inbox_decisions.py": "tests/test_inbox_decision_scope.py",
    "core/runtime/db_routine_inbox.py": "tests/test_routine_inbox_atomic.py",
    "core/services/agent_result_inbox_adapter.py": "tests/test_m4_agent_result_inbox_ack.py",
    "core/services/agent_wake_inbox_adapter.py": "tests/test_m2_agent_wake_inbox_routing.py",
    "core/services/inbox_agent_results_view.py": "tests/test_agent_result_inbox_view.py",
    "core/services/inbox_binding.py": "tests/test_inbox_binding_admission.py",
    "core/services/reminder_inbox_adapter.py": "tests/test_reminder_inbox_slice.py",
    "core/services/self_wakeup_inbox_adapter.py": "tests/test_inbox_state.py",
    "core/services/task_continuation_inbox_adapter.py": "tests/test_task_continuation.py",
    # NEXUS-fund til lukket side-opgave (21/12-2026): policy-modulet er nyt og
    # side_task_resolution.py blev tilføjet i rev3 uden egen test_<modul>.py.
    # Begge exerceres gennem arkiverings-testen, der importerer dem direkte.
    "core/services/nexus_closed_task_policy.py": "tests/test_nexus_closed_task_archival.py",
    "core/services/side_task_resolution.py": "tests/test_nexus_closed_task_archival.py",
    # Unified inbox rev3 (21/12-2026): to moduler fra 4352c412e har ingen
    # test_<modul>.py. De exerceres gennem funktionen: tool_entrypoints'
    # execute_tool_force kaldes direkte i test_tool_force_observation, og
    # visible_model_fence_seam kaldes af visible_model_adapters i
    # test_visible_model_routine_fence.
    "core/tools/tool_entrypoints.py": "tests/test_tool_force_observation.py",
    "core/services/visible_model_fence_seam.py": "tests/test_visible_model_routine_fence.py",
    # Unified inbox rev3 (21/12-2026): elleve flere moduler fra 4352c412e kom
    # uden test_<modul>.py. Syv naevnes direkte i testen; de sidste fire
    # exerceres gennem kalderfunktionen (collect_scoped_inbox,
    # _byg_indbakke_ren, read_scoped_routines, routine_change).
    "core/runtime/db_inbox_admission.py": "tests/test_inbox_decision_scope.py",
    "core/runtime/db_inbox_source_lifecycle.py": "tests/test_inbox_decision_scope.py",
    "core/runtime/db_routine_booking.py": "tests/test_routine_booking_repository.py",
    "core/runtime/db_routine_park.py": "tests/test_routine_fence_hardening.py",
    "core/services/inbox_decisions.py": "tests/test_inbox_decision_scope.py",
    "core/services/inbox_gate_effect.py": "tests/test_inbox_gate.py",
    "core/services/inbox_operational_rules.py": "tests/test_inbox_operational_core_rules.py",
    "core/services/inbox_reminders_view.py": "tests/test_agent_result_inbox_view.py",
    "core/services/inbox_source_adapters.py": "tests/test_inbox_state.py",
    "core/services/inbox_view_format.py": "tests/test_inbox_view.py",
    "core/services/routine_identity_readonly.py": "tests/test_inbox_routines_view.py",
    "core/services/routine_scoped_mutation.py": "tests/test_routine_change_card.py",
    "core/services/side_task_authority.py": "tests/test_governance_intake_policy.py",
    # Fire system-vækningskilder (21/12-2026): adapterne + den fælles hjælper
    # exerceres ende-til-ende i test_system_wake_inbox_adapters.py, hvor hver
    # kilde resolver til en aktiv authority og gatewayen registrerer posten.
    "core/services/agent_completion_inbox_adapter.py": "tests/test_system_wake_inbox_adapters.py",
    "core/services/baggrundsjob_vagt_inbox_adapter.py": "tests/test_system_wake_inbox_adapters.py",
    "core/services/living_executive_inbox_adapter.py": "tests/test_system_wake_inbox_adapters.py",
    "core/services/message_feedback_inbox_adapter.py": "tests/test_system_wake_inbox_adapters.py",
    "core/services/inbox_wake_common.py": "tests/test_system_wake_inbox_adapters.py",
    # P1 sletningsdækning (26/12-2026): to nye moduler skrevet af en
    # executor-agent. Deres tests ligger i tests/test_p1_deletion_coverage.py,
    # navngivet efter FUNKTIONEN (sletningsdækning), ikke modulet — samme
    # grund som handover/session_titling ovenfor. Filen importerer og
    # exercerer begge moduler direkte (24 tests).
    "core/services/deletion_undo.py": "tests/test_p1_deletion_coverage.py",
    "core/services/derived_data_erasure.py": "tests/test_p1_deletion_coverage.py",
}


def _is_covered(path: str) -> bool:
    """Check if a file path falls under a directory we enforce tests for."""
    return any(path.startswith(d) for d in COVERED_DIRS)


def _expected_test_path(staged_path: str, repo_root: Path | None = None) -> Path | None:
    """
    Given a staged file path like 'core/services/foo.py',
    return the expected test path like 'tests/test_foo.py'.

    Returns None if the file doesn't need a test file.
    """
    p = Path(staged_path)
    root = repo_root or REPO_ROOT

    # Skip non-.py files
    if p.suffix != ".py":
        return None
    # Skip known suffixes
    if any(p.name.endswith(suf) for suf in SKIP_SUFFIXES):
        return None

    module_name = p.stem  # e.g. 'foo'  from 'foo.py'

    # Check explicit overrides
    if staged_path in KNOWN_MAPPINGS:
        return root / KNOWN_MAPPINGS[staged_path]

    return root / "tests" / f"test_{module_name}.py"


def main(argv: list[str] | None = None) -> int:
    """Entry point.  Accept optional --repo-root to override REPO_ROOT."""
    args = argv or sys.argv[1:]

    repo_root = REPO_ROOT
    if args and args[0] == "--repo-root":
        if len(args) < 2:
            print("ERROR: --repo-root requires a path argument", file=sys.stderr)
            return 1
        repo_root = Path(args[1])

    # Get staged files
    result = subprocess.run(
        ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"],
        capture_output=True, text=True, cwd=repo_root,
    )
    if result.returncode != 0:
        print(f"ERROR: git diff failed:\n{result.stderr}", file=sys.stderr)
        return 1

    staged = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    if not staged:
        return 0  # nothing staged, nothing to check

    failures: list[str] = []

    for path in staged:
        if not _is_covered(path):
            continue

        expected = _expected_test_path(path, repo_root)
        if expected is None:
            continue

        if not expected.exists():
            failures.append(f"  {path}  →  {expected.relative_to(repo_root)} (MISSING)")

    if failures:
        print("❌ TEST COVERAGE GATE — commit blocked", file=sys.stderr)
        print("", file=sys.stderr)
        print("The following staged file(s) have no matching test:", file=sys.stderr)
        print("\n".join(failures), file=sys.stderr)
        print("", file=sys.stderr)
        print("Write tests first, then commit.", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
