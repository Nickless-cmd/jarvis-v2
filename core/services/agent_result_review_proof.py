"""Exclude acknowledged independent reviews only after a proven integration.

Each read checks the pinned source message and replays the journal joins in
one SQLite statement. Missing or ambiguous evidence keeps the follow-up open.
"""
from __future__ import annotations

from datetime import datetime
import json
import re
import sqlite3

from core.services.agent_review_landing import landing_detail

# Keep all joins within a single SQLite snapshot. No Git, remote or model I/O.
_ROWS = """
WITH history AS (
    SELECT j.approval_id,
           max(CASE WHEN event='requested' THEN audit_id END) AS req,
           max(CASE WHEN event='approved' THEN audit_id END) AS approved,
           max(CASE WHEN event='consumed' THEN audit_id END) AS spent,
           max(CASE WHEN event='integrated' THEN audit_id END) AS terminal,
           max(CASE WHEN event='review_landed' THEN audit_id END) AS receipt
    FROM agent_approvals d CROSS JOIN agent_approval_audit j ON d.approval_id=j.approval_id
    WHERE d.origin_session_id=?1 AND d.owner_user_id=?2 AND d.kind='integration'
      AND d.status='consumed' AND instr(d.decision_note,' source=')>0
    GROUP BY j.approval_id HAVING count(*)=5 OR (count(*)=6 AND sum(j.event='review_confirmed')=1)
)
SELECT a.assignment_id, a.agent_id, a.terminal_at, a.source_binding_json,
       o.message_id, o.last_run_id, o.payload_json, f.acknowledged_at, o.updated_at AS outbox_at,
       run.created_at AS reviewer_created, run.finished_at AS reviewer_finished,
       br.created_at AS builder_created, br.finished_at AS builder_finished,
       b.assignment_id AS builder, b.agent_id AS builder_agent, b.terminal_at AS builder_terminal,
       b.outcome_json AS builder_outcome, basis.diff_sha256 AS diff, basis.created_at AS frozen,
       basis.builder_run_id, basis.requirements_sha256, basis.builder_assignment_id, basis.diff_sha256,
       p.created_at AS requested, req.at AS req_audit, audit.at AS approval_audit, spent.at AS spent_audit,
       receipt.at AS observed, receipt.detail AS receipt_detail,
       confirm.at AS confirmed, confirm.detail AS proof,
       rev.review_id, rev.created_at AS reviewed, p.approval_id, p.arguments_json,
       p.target, p.args_digest, p.decided_by, p.decision_note, p.decided_at,
       p.consumed_at, w.worktree_id, w.decided_at AS landed, x.integrate_commit,
       x.target_ref, x.target_commit, x.repo_path, x.consumed_at AS applied,
       terminal.at AS merged, run.output_payload_json, run.output_summary
FROM agent_assignments a
JOIN agent_registry g ON g.agent_id=a.agent_id AND g.role='reviewer'
JOIN agent_result_outbox o ON o.assignment_id=a.assignment_id AND o.result_type='agent_result'
 AND o.message_kind='terminal' AND o.sender_agent_id=a.agent_id
 AND o.owner_user_id=a.owner_user_id AND o.origin_session_id=a.origin_session_id
 AND o.payload_json=a.outcome_json
 AND o.delivery_status='acknowledged' AND o.created_at=a.terminal_at
 AND o.recipient_agent_id='jarvis' AND o.parent_run_id=a.parent_run_id
JOIN agent_feed_refs f ON f.ref_kind='agent' AND f.ref_id=a.assignment_id
 AND f.agent_id=a.agent_id AND f.owner_user_id=a.owner_user_id
 AND f.origin_session_id=a.origin_session_id AND f.acknowledged_at!=''
JOIN agent_runs run ON run.run_id=o.last_run_id AND run.assignment_id=a.assignment_id
 AND run.status='completed' AND run.agent_id=a.agent_id
JOIN agent_review_basis basis ON basis.reviewer_assignment_id=a.assignment_id
JOIN agent_integration_reviews rev ON rev.reviewer_assignment_id=a.assignment_id
 AND rev.builder_assignment_id=basis.builder_assignment_id
 AND rev.diff_sha256=basis.diff_sha256 AND rev.verdict='approved'
 AND rev.rowid=(SELECT r2.rowid FROM agent_integration_reviews r2
     WHERE r2.builder_assignment_id=rev.builder_assignment_id AND r2.diff_sha256=rev.diff_sha256
     ORDER BY r2.created_at DESC, r2.rowid DESC LIMIT 1)
JOIN agent_assignments b ON b.assignment_id=rev.builder_assignment_id
 AND b.owner_user_id=a.owner_user_id AND b.origin_session_id=a.origin_session_id
 AND b.agent_id!=a.agent_id AND b.parent_agent_id='jarvis' AND b.status='completed'
JOIN agent_runs br ON br.run_id=basis.builder_run_id AND basis.builder_run_id!=''
 AND br.assignment_id=b.assignment_id AND br.agent_id=b.agent_id AND br.status='completed'
 AND NOT EXISTS (SELECT 1 FROM agent_runs newer WHERE newer.assignment_id=b.assignment_id
                 AND newer.run_id!=br.run_id AND newer.attempt_no>=br.attempt_no)
JOIN agent_approvals p ON p.assignment_id=b.assignment_id AND p.agent_id=b.agent_id
 AND p.owner_user_id=b.owner_user_id AND p.origin_session_id=b.origin_session_id
 AND p.parent_agent_id='jarvis' AND p.requested_by='jarvis' AND p.kind='integration'
 AND p.tool_name='integrate_worktree' AND p.status='consumed' AND p.target=b.target
JOIN history h ON h.approval_id=p.approval_id AND h.req<h.approved AND h.approved<h.spent
 AND h.spent<h.terminal AND h.terminal<h.receipt
JOIN agent_approval_audit req ON req.audit_id=h.req AND req.actor='jarvis'
 AND req.detail='integrate_worktree ' || substr(p.args_digest,1,12)
JOIN agent_approval_audit receipt ON receipt.audit_id=h.receipt AND receipt.actor='runtime:reconcile'
LEFT JOIN agent_approval_audit confirm ON confirm.approval_id=p.approval_id
 AND confirm.audit_id>h.receipt AND confirm.event='review_confirmed' AND confirm.actor='runtime:late-ack'
JOIN agent_approval_audit audit ON audit.audit_id=h.approved
 AND audit.event='approved' AND audit.actor=p.decided_by AND audit.detail=p.decision_note
JOIN agent_approval_audit spent ON spent.audit_id=h.spent
 AND spent.event='consumed' AND spent.actor='runtime' AND spent.detail=substr(p.args_digest,1,12)
JOIN agent_approval_audit terminal ON terminal.audit_id=h.terminal
 AND terminal.event='integrated' AND terminal.actor='runtime'
JOIN agent_integration_authorizations x ON x.assignment_id=b.assignment_id
 AND x.approval_id=p.approval_id AND x.diff_sha256=basis.diff_sha256
 AND x.integrate_commit=terminal.detail AND x.consumed_at IS NOT NULL
JOIN agent_worktrees w ON w.assignment_id=b.assignment_id AND w.agent_id=b.agent_id
 AND w.owner_user_id=b.owner_user_id AND w.repo_path=x.repo_path
 AND w.status IN ('decided','removed') AND w.decision='integrated'
WHERE a.origin_session_id=?1 AND a.owner_user_id=?2
 AND a.status='completed' AND a.parent_agent_id='jarvis'
 AND NOT EXISTS (SELECT 1 FROM agent_worktrees t WHERE t.assignment_id=a.assignment_id)
 AND NOT EXISTS (SELECT 1 FROM agent_runs newer WHERE newer.assignment_id=a.assignment_id
                 AND newer.run_id!=run.run_id AND newer.attempt_no>=run.attempt_no)
"""


def _confirmation(row):
    return json.dumps([row['receipt_detail'], row['message_id'], row['acknowledged_at'], row['outbox_at']],
                      separators=(",", ":"))


def _ack_times(row):
    # The feed can have been acknowledged separately before the outbox.
    # A later outbox update may require fresh proof, never earlier settlement.
    return (datetime.fromisoformat(row['acknowledged_at']), datetime.fromisoformat(row['outbox_at']))


def _proven(r, auth, *, before_confirmation=False):
    from core.runtime import db_agent_approvals as approvals
    from core.services.agent_integration_policy import _source_pin, _verdict_from_delivery

    try:
        binding = json.loads(r['source_binding_json'])
        if binding.get('lineage') != auth.lineage or binding.get("role") != "owner":
            return False
        if not re.fullmatch(r'policy:standing-integration:man_[a-f0-9]{16}', r['decided_by']):
            return False
        mandate = r['decided_by'].split(':')[-1]
        text = json.loads(r['output_payload_json']).get('text') or r['output_summary']
        if not isinstance(text, str) or _verdict_from_delivery(text) != 'approved':
            return False
        prefix = (f"mandate={mandate} review={r['review_id']} diff={r['diff'][:12]} "
                  f"source={_source_pin(r, text)} tests[exit=0 ")
        if (not re.fullmatch(r'rev-[a-f0-9]{14}', r['review_id'])
                or not re.fullmatch(r'[a-f0-9]{64}', r['diff'])
                or not re.fullmatch(r'(?:[a-f0-9]{40}|[a-f0-9]{64})', r['integrate_commit'])
                or not r['decision_note'].startswith(prefix)
                or r['receipt_detail'] != landing_detail(r, r['landed'])):
            return False
        # The 300-character journal bound can truncate only the repository suffix.
        suffix = r['decision_note'][len(prefix):]
        if not any((prefix + suffix[:n] + "] repo=" + r['repo_path'])[:300] == r['decision_note']
                   for n in range(min(120, len(suffix)) + 1) if suffix.startswith("] repo=", n)):
            return False
        args = json.loads(r['arguments_json'])
        if (any(args.get(k) != r[k] for k in ('worktree_id', 'target_ref', 'target_commit'))
                or args.get('diff_sha256') != r['diff'] or args.get('repo') != r['repo_path']
                or approvals.invocation_digest(tool_name='integrate_worktree', arguments=args,
                                               target=r['target'], assignment_id=r['builder']) != r['args_digest']):
            return False
        payload = json.loads(r['payload_json'])
        if (payload.get('status') != 'completed'
                or any(payload.get(k) != r[k] for k in ('assignment_id', 'agent_id', 'last_run_id'))):
            return False
        # Dispatch derives the reviewed run from the terminal builder outcome.
        # Missing or superseded evidence keeps an acknowledged result visible.
        builder = json.loads(r['builder_outcome'])
        if (not re.fullmatch(r'[a-f0-9]{64}', r['requirements_sha256'])
                or builder.get('status') != 'completed'
                or builder.get('assignment_id') != r['builder']
                or builder.get('agent_id') != r['builder_agent']
                or builder.get('last_run_id') != r['builder_run_id']):
            return False
        times = [datetime.fromisoformat(r[k]) for k in (
            'frozen', 'terminal_at', 'reviewed', 'decided_at', 'approval_audit', 'consumed_at',
            'spent_audit', 'merged', 'applied', 'landed', 'observed')]
        request = [datetime.fromisoformat(r[k]) for k in ('requested', 'req_audit', 'decided_at')]
        acks = _ack_times(r)
        # Assignment timestamps alone cannot establish that the reviewed version
        # existed when the reviewer finished. Require both completed run records.
        build = [datetime.fromisoformat(r[k]) for k in (
            'builder_created', 'builder_finished', 'builder_terminal', 'frozen')]
        created = datetime.fromisoformat(r['reviewer_created'])
        finished = datetime.fromisoformat(r['reviewer_finished'])
        if (not all(t.tzinfo for t in [*build, *times, *request, created, finished, *acks])
                or build != sorted(build) or times != sorted(times) or request != sorted(request)
                or not max(created, times[0]) <= finished <= times[1] <= min(acks)):
            return False
        ack = max(acks)
        if ack > times[-1] and not before_confirmation:
            return (r['proof'] == _confirmation(r) and bool(r['confirmed'])
                    and datetime.fromisoformat(r['confirmed']) >= ack)
        return True
    except (ValueError, KeyError, TypeError, AttributeError, IndexError):  # Ugyldigt bevis skal bevare opfølgningen.
        return False


def without_integrated_reviews(scope, followups):
    """Revalidate all candidates in one scoped read, without touching mutation gates."""
    from core.services import agent_result_inbox_adapter as agent

    if scope.domain != "code" or not followups:
        return followups
    candidates = {(item['assignment_id'], item['message_id']): item['authority']
                  for item in followups if item['status'] == 'completed'}
    if not candidates:
        return followups
    seen, settled = set(), set()
    try:
        if agent._authenticated_code_context() != (scope, "owner"):
            return followups
        with agent._read_conn() as db:
            for row in db.execute(_ROWS, (scope.session_id, scope.owner_id)):
                key = row['assignment_id'], row['message_id']
                if key in seen:
                    settled.discard(key)
                    continue
                seen.add(key)
                auth = candidates.get(key)
                if auth and not auth.active and auth.scope == scope and _proven(row, auth):
                    settled.add(key)
    except sqlite3.Error:  # Ældre databaser uden journalen skal stadig vise opfølgninger.
        # Earlier schemas can lack any of the approval, audit or integration tables.
        return followups
    return [item for item in followups if (item['assignment_id'], item['message_id']) not in settled]


def confirm_late_ack(scope, assignment_id, message_id):
    """Check a previously landed review after ACK commits. No Git under a DB lock."""
    from core.runtime.db_agent_contract import _conn, _now_iso
    from core.services import agent_result_inbox_adapter as agent, agent_worktree_git as git

    with agent._read_conn() as db:
        if not db.execute("SELECT 1 FROM agent_review_basis WHERE reviewer_assignment_id=?",
                          (assignment_id,)).fetchone():
            return
        rows = db.execute(_ROWS + " AND a.assignment_id=?3 AND o.message_id=?4 LIMIT 2",
                          (scope.session_id, scope.owner_id, assignment_id, message_id)).fetchall()
    if len(rows) != 1:
        return
    row = rows[0]
    auth = agent.resolve_authority(assignment_id, message_id)
    if not auth or auth.active or auth.scope != scope or not _proven(row, auth, before_confirmation=True):
        return
    if max(_ack_times(row)) <= datetime.fromisoformat(row['observed']):
        return
    observed = _now_iso()
    if not git.is_ancestor(row['repo_path'], row['integrate_commit'], row['target_ref']):
        return
    with _conn() as db:
        db.execute(
            "INSERT INTO agent_approval_audit(approval_id,event,actor,detail,at) "
            "SELECT ?, 'review_confirmed', 'runtime:late-ack', ?, ? WHERE NOT EXISTS ("
            "SELECT 1 FROM agent_approval_audit WHERE approval_id=? AND event='review_confirmed')",
            (row['approval_id'], _confirmation(row), observed, row['approval_id']),
        )
