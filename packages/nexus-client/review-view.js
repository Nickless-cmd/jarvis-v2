/** Read-only review/evidence projection. Never render server HTML or infer approval. */
export function renderReviewEvidence(target, operation, data, { el }) {
  const field = (label, value) => target.append(el('p', label + ': ' + (value || 'unknown'), { class: 'body' }));
  if (operation === 'evidence.read') {
    const row = data.evidence;
    if (!row) { target.append(el('p', 'Evidence unavailable to this identity.')); return; }
    target.append(el('h3', row.summary || 'Evidence'));
    field('Processing', row.processing_status);
    field('Submitted by', row.sender_principal);
    target.append(el('p', row.body_available === false ? 'Evidence body unavailable.' : (row.body || 'No evidence body recorded.'), { class: 'body' }));
    for (const ref of row.evidence_refs ?? []) field('Evidence reference', String(ref));
    for (const ref of row.response_refs ?? []) field('Response reference', String(ref));
    target.append(el('p', 'Submitted evidence is not proof of acceptance or model activation.', { class: 'muted' }));
    return;
  }
  if (data.found === false || !data.review) { target.append(el('p', 'Review unavailable to this identity.')); return; }
  const row = data.review;
  target.append(el('h3', 'Review ' + (row.review_id || '')));
  for (const [label, value] of [['Status', row.status], ['Decision', row.decision], ['Requested by', row.requested_by],
    ['Target kind', row.target_kind], ['Target reference', row.target_ref], ['Base commit', row.base_commit],
    ['Rationale', row.rationale]]) field(label, value);
  const delivery = data.delivery;
  if (!delivery || delivery.found !== true) field('Delivery verification', delivery?.reason || 'not available');
  else {
    field('Artifact integrity', delivery.artifact_integrity);
    field('Artifact status', delivery.artifact_status);
    field('Assignment status', delivery.assignment?.found === false ? 'not available' : delivery.assignment?.status);
  }
  target.append(el('p', 'Only an explicit accepted decision is positive. Blocked, insufficient evidence and an unfinished review are not approval. This view cannot submit decisions.', { class: 'muted' }));
}
