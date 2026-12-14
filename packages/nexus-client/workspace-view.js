/** Pure rendering of server-authorised workspace responses; all content stays inert text. */
export function renderWorkspace(target, operation, params, data, { el, button, open }) {
  const shared = operation.startsWith('shared.');
  if (operation === 'workspace.read' || operation === 'shared.file.read') {
    target.append(el('h3', data.path || data.file?.path || params.path || 'File'));
    const revision = data.revision?.revision;
    if (revision) target.append(el('p', 'Revision: ' + revision));
    target.append(el('p', 'SHA-256: ' + (data.sha256 || data.revision?.sha256 || 'unknown'), { class: 'muted' }));
    if (data.encoding === 'base64' || data.requires_http_download) {
      target.append(el('p', 'Binary or large file. Inline preview unavailable.'));
    } else target.append(el('pre', data.content ?? 'No content at this revision.', { class: 'body' }));
    if (data.truncated) target.append(el('p', 'Preview truncated by the server.'));
    return;
  }
  for (const prefix of data.folders ?? [])
    target.append(button('Open folder: ' + prefix, () => open('shared.file.list', { workspace_id: params.workspace_id, prefix })));
  const files = data.files ?? data.entries ?? [];
  if (!files.length) target.append(el('p', 'No files visible in this workspace.'));
  for (const row of files) {
    const card = el('article');
    card.append(el('h3', row.path || row.file_id || 'File'));
    if (Number.isFinite(row.size_bytes)) card.append(el('p', row.size_bytes + ' bytes'));
    const args = { workspace_id: params.workspace_id, path: row.path };
    if (row.type === 'directory') card.append(button('Open folder', () => open('workspace.list', { ...args, depth: 1 })));
    else {
      card.append(button('Read file', () => open(shared ? 'shared.file.read' : 'workspace.read', args)));
      if (shared) card.append(button('Revisions', () => open('shared.file.history', args)));
    }
    target.append(card);
  }
  if (data.truncated) target.append(el('p', 'Listing truncated by the server. Open a narrower folder.'));
  if (operation === 'shared.file.history') {
    target.replaceChildren(el('h3', 'File revisions'));
    for (const row of [...(data.revisions ?? [])].reverse()) {
      const card = el('article');
      card.append(el('h3', 'Revision ' + row.revision), el('p', row.message || ''),
        el('p', 'Author: ' + (row.author_principal || row.author || 'unknown')));
      card.append(button('Read this revision', () => open('shared.file.read', { ...params, revision: row.revision })));
      target.append(card);
    }
  }
}
