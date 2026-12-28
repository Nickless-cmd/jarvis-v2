-- Only pass authorized (assignment_id, message_id) pairs from one Code scope.
-- Exact raw owner, no alias expansion. All counts are observations, never a resolution.
WITH asked AS (
  SELECT DISTINCT json_extract(value,'$[0]') AS aid, json_extract(value,'$[1]') AS mid
  FROM json_each(:pairs_json)
), matched AS (
  SELECT a.assignment_id AS aid, o.message_id AS mid, a.status, g.role,
    NOT EXISTS (SELECT 1 FROM agent_worktrees t WHERE t.assignment_id=a.assignment_id) AS no_tree
  FROM asked k
  JOIN agent_assignments a ON a.assignment_id=k.aid
  JOIN agent_result_outbox o ON o.assignment_id=k.aid AND o.message_id=k.mid
    AND o.owner_user_id=a.owner_user_id AND o.origin_session_id=a.origin_session_id
    AND o.sender_agent_id=a.agent_id AND o.recipient_agent_id='jarvis'
    AND o.result_type='agent_result' AND o.message_kind='terminal'
    AND o.delivery_status='acknowledged'
  LEFT JOIN agent_registry g ON g.agent_id=a.agent_id
  WHERE a.owner_user_id=:owner_id AND a.origin_session_id=:session_id
    AND EXISTS (SELECT 1 FROM agent_feed_refs f WHERE f.ref_kind='agent' AND f.ref_id=k.aid
      AND f.owner_user_id=a.owner_user_id AND f.origin_session_id=a.origin_session_id
      AND f.agent_id=a.agent_id AND f.acknowledged_at!='')
), standalone AS (
  SELECT aid,mid FROM matched WHERE role='reviewer' AND status='completed' AND no_tree
), links AS (
  SELECT s.aid,s.mid,
         max(p.approval_id IS NOT NULL) AS policy_link,
         max(coalesce(instr(p.decision_note,'mandate=' || substr(p.decided_by,length('policy:standing-integration:')+1) ||
             ' review=' || r.review_id || ' diff=' || substr(r.diff_sha256,1,12) || ' source=')=1,0))
           AS has_marker
  FROM standalone s
  JOIN agent_review_basis d ON d.reviewer_assignment_id=s.aid
  JOIN agent_integration_reviews r ON r.reviewer_assignment_id=s.aid
    AND r.builder_assignment_id=d.builder_assignment_id AND r.diff_sha256=d.diff_sha256
    AND r.verdict='approved'
  JOIN agent_assignments b ON b.assignment_id=r.builder_assignment_id
    AND b.owner_user_id=:owner_id AND b.origin_session_id=:session_id
  LEFT JOIN agent_approvals p ON p.assignment_id=b.assignment_id
    AND p.owner_user_id=b.owner_user_id AND p.origin_session_id=b.origin_session_id
    AND p.kind='integration' AND p.status='consumed'
    AND p.decided_by GLOB 'policy:standing-integration:man_*'
    AND instr(p.decision_note,'mandate=' || substr(p.decided_by,length('policy:standing-integration:')+1) ||
              ' review=' || r.review_id || ' diff=' || substr(r.diff_sha256,1,12) || ' ')=1
  GROUP BY s.aid,s.mid
)
SELECT (SELECT count(*) FROM asked) AS scoped_pairs,
       (SELECT count(*) FROM matched) AS matched_acks,
       (SELECT count(*) FROM standalone) AS solo_reviewers,
       count(*) AS approved_basis_links,
       coalesce(sum(policy_link),0) AS policy_links,
       coalesce(sum(has_marker),0) AS source_markers
FROM links;
