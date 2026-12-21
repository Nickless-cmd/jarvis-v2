# Inbox Source Decision Adapter Contract (`source_decision`)

Contract for server-owned source adapters registered in `core.services.inbox_source_adapters.BUILTINS` (including `self_wakeup_inbox_adapter`, `side_task_inbox_adapter`, `routine_inbox_adapter`, `nexus_inbox_adapter`).

## Signature

```python
def source_decision(
    post: dict[str, Any],
    action: str,
    *,
    reason: str = "",
    bevis: str = "",
) -> dict[str, Any]:
    ...
```

- `post`: Freshly reserved `inbox_items` row dictionary containing immutable `binding`, `binding_version`, `claim_token` (`decision:<action>:<uuid>`), `claim_epoch`, `admission_state='accepting'`, `admission_reason='decision_pending:<action>'`, and `admitted_run_id=''`.
- `action`: `'done'` or `'drop'`.
- `reason`: Non-empty justification for `'drop'`.
- `bevis`: Evidence string for `'done'` (when required by the source).

## Concurrency & Lock Discipline

1. `inbox_decisions` commits and closes its SQLite `BEGIN IMMEDIATE` reservation (`ClosingConnection`) **before** calling `source_decision`. The SQLite writer lock is NOT held while `source_decision` executes.
2. `source_decision` MUST acquire its own source state-file/table lock (e.g., `med_laas`) before reading or mutating source state.
3. Never open a SQLite writer transaction while holding a source file lock.

## Action-Time Authorization (Under Source Lock)

Inside the source lock, every adapter MUST verify:

1. `expected = inbox_binding.authority_from_dict(post['binding'])`.
2. `scope, durable_role = db_inbox_decisions.capture_verified_decision_scope()` — confirms fresh canonical principal, exact current Chat/Code session & workspace, AND durable `users.role == current_role()`.
3. `scope == expected.scope`.
4. Idempotent receipt check: `receipt = f"decision:{post['claim_token']}:{post['claim_epoch']}:{post['binding_version']}:{action}"` (or target state) stored durably in the source record (e.g. `record.setdefault('inbox_receipts', [])`). If already present, return `{'status': 'ok'}`.
5. Fresh authority reconstruction under lock: `current = authority_for(record, expected.occurrence_id)`; require `current == expected`, `current.active`, and `inbox_binding.validate_scope(expected.scope)`.
6. Source lifecycle validation + cleanup (reusing the source's canonical transition/consume/cancel logic, never a weaker shortcut) followed by verified durable save.

## Return Contract

- **Committed with receipt**: `{'status': 'ok'}` (or `{'status': 'already'}`). `inbox_decisions` commits `status='done'|'drop'`, `admission_state='terminal'`, `source_terminal_ack=1`.
- **Definite pre-effect refusal (zero mutation/save occurred)**:
  ```python
  {
      'status': 'rejected',
      'reason': '<authority_changed|source_missing|scope_or_role_revoked|role_revoked|validation_failed|source_transition_rejected>',
      'error': '<diagnostic>',
      'definite_no_effect': True,
  }
  ```
  `inbox_decisions` releases the fence back to `'bound'` and denies/fails without mutating the inbox status.
- **Uncertain / post-write / save failure (or raised exception)**:
  ```python
  {
      'status': 'error',
      'reason': '<source_save_failed|...>',
      'error': '<diagnostic>',
      'definite_no_effect': False,
  }
  ```
  `inbox_decisions` parks the row in `admission_state='needs_reconcile'` (status stays `'aaben'`, never `'ok'`, never replayed).

## `self_wakeup` Specific Notes

- Until `self_wakeup_inbox_adapter.source_decision` is registered in `inbox_source_adapters.BUILTINS`, production `self_wakeup` `done` fails closed (`self_wakeup_source_decision_unavailable`) instead of faking closed.
- On `'done'`: verify action-time authority under `self_wakeup`'s state lock and mark the exact occurrence consumed with durable receipt.
- On `'drop'`: verify action-time authority under `self_wakeup`'s state lock and cancel/dismiss the exact wakeup occurrence with `reason` and durable receipt (never touching wakeups belonging to other homes).
