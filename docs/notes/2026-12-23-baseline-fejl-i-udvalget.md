# Baseline-fejl i miljøet (23/12-2026) — særskilt evidens, ikke løst her

Udvalg: `pytest tests -k "inbox or erasure or routine or wake or scheduled or nexus or identity or reminder"` på 4bc38d75a: 3.027 bestået, 142 fejlet, 41 fejl.
De 183 fejlende id'er blev kørt igen på 413ba8431 (FØR alle inbox-commits fra 22/12): 141 fejlet + 41 fejl + 1 bestået — dvs. samme fejl uden mine ændringer.
Det ene afvigende id, `test_wakeup_ticker[poster1-forventet1]`, var en testfejl (parametre beregnet ved indsamling mod rigtig tid; rettet i test_wakeup_ticker.py med frosset ur).

Fordeling pr. fil (antal fejlende id'er):

- `tests/test_routine_attachment_authority.py`: 45
- `tests/routines/test_runner_reconciliation.py`: 16
- `tests/test_routine_dispatch.py`: 13
- `tests/routines/test_lifecycle.py`: 12
- `tests/test_task_continuation_e2e.py`: 11
- `tests/test_task_continuation.py`: 11
- `tests/routines/test_trigger_cutover.py`: 8
- `tests/routines/test_projections_delivery.py`: 8
- `tests/test_scheduled_task_tools.py`: 5
- `tests/routines/test_api.py`: 5
- `tests/e2e/test_wakeup_guard_e2e.py`: 5
- `tests/test_g2_agent_identity_production.py`: 4
- `tests/test_db_routine_reconciliation.py`: 4
- `tests/routines/test_e2e.py`: 4
- `tests/routines/test_classification.py`: 4
- `tests/test_scheduled_tasks.py`: 3
- `tests/test_routine_rename_tool.py`: 3
- `tests/test_visible_delivery_runtime.py`: 2
- `tests/test_scheduled_kollision.py`: 2
- `tests/test_muse_proactive_delivery.py`: 2
- `tests/test_attachment_scope_security.py`: 2
- `tests/test_agent_approval_notify.py`: 2
- `tests/test_wakeup_ticker.py`: 1
- `tests/test_unattended_approval.py`: 1
- `tests/test_session_bound_process_restart.py`: 1
- `tests/test_session_binding.py`: 1
- `tests/test_routine_pause_producer.py`: 1
- `tests/test_routine_inbox_adapter.py`: 1
- `tests/test_nexus_processing.py`: 1
- `tests/test_nexus_ops_brain.py`: 1
- `tests/test_identity_drift_standing_orders_path.py`: 1
- `tests/test_db_routine_schema.py`: 1
- `tests/multi_user/test_scope_filters.py`: 1
- `tests/multi_user/test_scheduling_context.py`: 1

Årsagerne er ikke undersøgt; de bevares som baseline så en senere kørsel kan skelne nye fejl fra disse.
