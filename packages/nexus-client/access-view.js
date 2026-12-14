/** Explicit allowlist of public self metadata. Never dump a credential or arbitrary server fields. */
export function renderAccess(target, identity, { el }) {
  const text = value => typeof value === 'string' && value.length <= 512 && value ? value : 'Not reported';
  const field = (label, value) => target.append(el('p', label + ': ' + text(value), { class: 'body' }));
  const date = value => {
    if (typeof value !== 'string' || value.length > 64 || !/^\d{4}-\d{2}-\d{2}T/.test(value)) return 'Not reported';
    const parsed = new Date(value);
    return Number.isNaN(parsed.valueOf()) ? 'Not reported' : parsed.toLocaleString();
  };
  target.append(el('h2', 'Verified identity and current mandate'));
  field('Acting principal', identity.principal);
  field('Mandate state', identity.state);
  field('Mandate expiry', date(identity.mandate_expires_at ?? identity.expires_at));
  target.append(el('p', 'A missing expiry is unknown, not a promise of permanent access. Access is checked again by the server for every object and operation.', { class: 'muted' }));
  const credential = identity.credential;
  target.append(el('h2', 'Sign-in validity'));
  // nexus_self already binds this projection to its verified top-level principal.
  // Older/current servers omit a nested principal; reject a conflicting one if supplied.
  if (credential?.status === 'verified'
      && (!Object.hasOwn(credential, 'principal') || credential.principal === identity.principal)) {
    field('Credential type', credential.kind);
    field('Issued', date(credential.issued_at));
    field('Expires', date(credential.expires_at));
  } else target.append(el('p', 'Verified credential lifetime is not available in this session.'));
  target.append(el('p', 'No token is displayed. Credential validity and mandate validity are separate.', { class: 'muted' }));
  const list = (title, values) => {
    const section = el('details'); section.append(el('summary', title));
    const items = el('ul');
    const safe = Array.isArray(values) ? [...new Set(values.filter(v => typeof v === 'string' && v.length <= 256))].slice(0, 500).sort() : [];
    if (!safe.length) section.append(el('p', 'None reported.'));
    for (const value of safe) items.append(el('li', value));
    section.append(items); target.append(section);
  };
  list('Capabilities in this mandate', identity.capabilities);
  list('Allowed message recipients', identity.allowed_recipients);
  const revisions = el('details'); revisions.append(el('summary', 'Contract revisions'));
  for (const [label, value] of [['Mandate', identity.mandate_revision], ['Operation registry', identity.registry_revision]])
    revisions.append(el('p', label + ': ' + text(value), { class: 'body' }));
  target.append(revisions);
  target.append(el('p', 'Capabilities do not grant access to every workspace or approve an action. Organizational roles and delegation are not managed in this view.', { class: 'muted' }));
}
