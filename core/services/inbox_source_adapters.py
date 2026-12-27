"""Fixed server-owned source integrations; no caller-injected lifecycle code."""
from importlib import import_module

# Each entry is reviewed with its producer. Source policy still lives in
# inbox_binding; a module name itself confers no authority.
BUILTINS = {'self_wakeup': 'core.services.self_wakeup_inbox_adapter',
            'agent_result': 'core.services.agent_result_inbox_adapter',
            'task_continuation': 'core.services.task_continuation_inbox_adapter',
            'side_task': 'core.services.side_task_inbox_adapter',
            'nexus': 'core.services.nexus_inbox_adapter',
            'routine': 'core.services.routine_inbox_adapter',
            'reminder': 'core.services.reminder_inbox_adapter',
            'recurring': 'core.services.recurring_inbox_adapter',
            'agent_completion': 'core.services.agent_completion_inbox_adapter',
            'living_executive': 'core.services.living_executive_inbox_adapter',
            'message_feedback': 'core.services.message_feedback_inbox_adapter',
            'baggrundsjob_vagt': 'core.services.baggrundsjob_vagt_inbox_adapter'}

# Historical, unbound rows can expose source evidence for review. These hooks
# cannot authorize a closure or create active execution authority.
LEGACY_CLOSURE = {
    'vaekning': 'core.services.agent_wake_inbox_adapter',
    'nexus': 'core.services.nexus_inbox_adapter',
    'digest': 'core.services.autonomous_run_digest',
    'worktree_decision': 'core.services.inbox_legacy_evidence',
    'scheduled': 'core.services.inbox_legacy_evidence',
}


def adapter(kind):
    module = BUILTINS.get(kind)
    return import_module(module) if module else None


def resolver(kind):
    module = adapter(kind)
    return module.resolve_authority if module else None


def closure_assessor(kind):
    """Optional read-only historical evidence hook; never grants run authority."""
    module = adapter(kind)
    return getattr(module, 'assess_closure', None) if module else None


def legacy_closure_assessor(kildetype):
    module = LEGACY_CLOSURE.get(kildetype)
    return getattr(import_module(module), 'assess_legacy_closure', None) if module else None


def source_event(post, event):
    module = adapter((post.get('binding') or {}).get('source_kind'))
    if module is None:
        raise LookupError('source_adapter_unavailable')
    # Each fixed adapter rechecks current cancellation/authority and commits
    # its exact claim/run receipt with the effect. Missing is not a no-op.
    return module.source_event(post, event) is True
