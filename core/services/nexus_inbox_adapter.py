"""Message-specific Nexus reply origins, backed by authenticated local task work."""
import hashlib
import json
import time
from dataclasses import asdict, replace
from core.services import inbox_binding as binding


def assess_legacy_closure(conn, row, identity):
    """Keep old Nexus rows visible until their separate stores can be fenced.

    SQLite delivery/view fields cannot attest to message treatment. Reading the
    JSON message and response gate here would mix three unsynchronized snapshots.
    """
    message_id = str(row.get('kilde_id') or '')
    if not message_id.startswith('nxm_') or len(message_id) <= len('nxm_'):
        return {'disposition': 'review', 'reason_code': 'nexus_message_identity_unverified',
                'obligations': ['identify_message', 'treatment', 'reply_or_followup'],
                'remaining_work': 'Resolve the exact Nexus message and owner'}
    return {'disposition': 'review', 'source_kind': 'nexus_legacy',
            'source_id': message_id, 'occurrence_id': message_id,
            'reason_code': 'nexus_cross_store_snapshot_required',
            'obligations': ['message_delivery', 'read', 'treatment', 'reply_or_followup'],
            'evidence_refs': [f'nexus_messages:{message_id}',
                              f'nexus_response_gate:{message_id}'],
            'remaining_work': 'Fence the exact message, response gate, owner and home '
                              'before evaluating treatment'}


def _routing_record(record):
    fields = {key: record.get(key) for key in (
        'recipient_principal', 'reply_to', 'task_id', 'run_id', 'assignment_id',
        'thread_id', 'inbox_origin')}
    return {'sender_principal': record.get('sender_principal'),
            'message_id': record.get('message_id'), 'created_at': record.get('created_at'),
            'content_hash': hashlib.sha256(json.dumps(fields, sort_keys=True,
                separators=(',', ':'), ensure_ascii=False).encode()).hexdigest()}


def stamp_routing(record):
    """Use the existing signing implementation for this immutable routing proof.

    Old messages lacking receive/booking proof remain unassigned. Thread IDs
    and caller-supplied task/run fields alone never become a delivery scope.
    """
    from core.services import nexus_sender_proof
    proof = _routing_record(record)
    nexus_sender_proof.sign_record(proof)
    record['inbox_routing_proof'] = {key: proof[key] for key in ('sender_signature', 'sender_key_id')}


def verified_routing(record):
    from core.services import nexus_sender_proof
    if nexus_sender_proof.verify_record(record)['state'] != 'verified':
        return False
    proof = record.get('inbox_routing_proof')
    return bool(isinstance(proof, dict) and set(proof) == {'sender_signature', 'sender_key_id'}
        and nexus_sender_proof.verify_record(
        {**_routing_record(record), **proof})['state'] == 'verified')


def capture_outbound_origin(fields):
    from core.services import side_tasks, side_task_inbox_adapter
    from core.services.run_autonomy_context import current_run_id
    scope = binding.capture_authenticated_scope()
    task = side_tasks.get(str(fields.get('task_id') or ''))
    if not scope or not task:
        return None
    auth = side_task_inbox_adapter.authority_for(task, side_task_inbox_adapter.occurrence(task))
    if not auth or auth.scope != scope or not auth.active or not auth.wake_allowed:
        return None
    run = str(current_run_id() or '')
    if fields.get('run_id') and fields['run_id'] != run:
        return None
    if task.get('arbejds_run_id') and task['arbejds_run_id'] != run:
        return None
    if fields.get('assignment_id') and fields['assignment_id'] != task.get('assignment_id'):
        return None
    return {'schema_version': 1, 'task_authority': binding.authority_dict(auth),
            'authenticated_scope': asdict(scope), 'outbound_run_id': run}


def _resolve(data, source_id, occurrence_id):
    from core.services import side_tasks, side_task_inbox_adapter
    record = data.get(source_id)
    if not record or occurrence_id != source_id or not verified_routing(record):
        return None
    if record.get('recipient_principal') != 'jarvis' or record.get('automatic'):
        return None
    outbound = data.get(str(record.get('reply_to') or ''))
    if (not outbound or outbound.get('sender_principal') != 'jarvis'
            or outbound.get('recipient_principal') != record.get('sender_principal')
            or not verified_routing(outbound)):
        return None
    origin = outbound.get('inbox_origin') or {}
    if origin.get('schema_version') != 1:
        return None
    parent = binding.authority_from_dict(origin['task_authority'])
    if origin.get('authenticated_scope') != asdict(parent.scope):
        return None
    task = side_tasks.get(parent.source_id)
    current = side_task_inbox_adapter.authority_for(task, parent.occurrence_id,
        require_occurrence=False) if task else None
    if current != parent or not current.active or not current.wake_allowed:
        return None
    if outbound.get('task_id') != parent.source_id:
        return None
    for field in ('task_id', 'run_id', 'assignment_id'):
        if record.get(field) and record[field] != outbound.get(field):
            return None
    # One verified message-specific reply, not one shared room/thread batch.
    return replace(parent, source_kind='nexus', source_id=source_id,
        occurrence_id=source_id, authority_ref='nexus-reply:' + outbound['message_id'] + ':' + parent.authority_ref,
        active=record.get('processing_status') == 'pending',
        lineage=parent.lineage + '/outbound:' + outbound['message_id'])


def resolve_authority(source_id, occurrence_id):
    from core.services import nexus_inbox
    return _resolve(nexus_inbox._load(), source_id, occurrence_id)


def wake_gate(authority):
    from core.services import nexus_inbox_routine as routine
    from core.runtime.db_core import get_runtime_state_value
    cfg = routine._config()
    if not routine._inaktiv_i(cfg['idle_minutes']):
        return False, 'source_not_idle'
    state = get_runtime_state_value(routine.STATE_KEY, {}) or {}
    key = authority.scope.owner_id + ':' + authority.scope.session_id
    local = (state.get('scopes') or {}).get(key, {})
    now = time.time()
    if now - float(local.get('last_start_ts') or 0) < cfg['cooldown_minutes'] * 60:
        return False, 'source_cooldown'
    if local.get('day') == routine._dag(now) and int(local.get('count') or 0) >= cfg['daily_cap']:
        return False, 'source_daily_cap'
    return True, ''


def submit(record, *, owner):
    from core.services import nexus_inbox, nexus_inbox_routine as routine
    from core.services.wake_gateway import anmod_om_vaekning
    source_id = record['message_id']
    post = {'kilde_id': source_id, '_record': record,
            'beskrivelse': nexus_inbox._description(record.get('sender_principal', ''), record)}
    auth = resolve_authority(source_id, source_id)
    return anmod_om_vaekning(kilde='nexus', sag=source_id, tekst=routine._direktiv([post]),
        source_kind='nexus', source_id=source_id, occurrence_id=source_id,
        bruger_id=auth.scope.owner_id if auth else owner,
        task_id=str(record.get('task_id') or ''), origin='nexus-inbox-routine')


def source_event(post, event):
    from core.services import nexus_inbox, nexus_inbox_routine as routine
    from core.runtime import state_store
    expected = binding.authority_from_dict(post['binding'])
    receipt = ':'.join([post['claim_token'], str(post['claim_epoch']),
                        str(post['binding_version']), post['admitted_run_id'], event])
    with state_store.med_laas(nexus_inbox.STORE):
        data = nexus_inbox._load()
        record = data.get(expected.source_id)
        if record is None:
            return False
        receipts = record.setdefault('inbox_receipts', [])
        if receipt in receipts:
            return True
        if event == 'accepted':
            if (_resolve(data, expected.source_id, expected.occurrence_id) != expected
                    or not binding.validate_scope(expected.scope) or not wake_gate(expected)[0]):
                return False
            state = routine._state()
            key = expected.scope.owner_id + ':' + expected.scope.session_id
            local = state.setdefault('scopes', {}).setdefault(key, {})
            now = time.time()
            count = int(local.get('count') or 0) if local.get('day') == routine._dag(now) else 0
            local.update(day=routine._dag(now), count=count + 1, last_start_ts=now)
            routine._save_state(state)
            record['inbox_admitted_run_id'] = post['admitted_run_id']
        elif event == 'terminal':
            if record.get('inbox_admitted_run_id') != post['admitted_run_id']:
                return False
            # Existing reply/read/processing services own those independent
            # receipts. This callback records only the admitted turn's outcome.
            record['inbox_turn_outcome'] = post['afgjort_grund']
        else:
            return False
        receipts.append(receipt)
        nexus_inbox._save(data)
    return True
