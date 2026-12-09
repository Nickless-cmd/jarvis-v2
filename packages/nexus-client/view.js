import { renderAccess } from './access-view.js';
import { watchInboxChanges } from './activity.js';
import { renderReviewEvidence } from './review-view.js';
import { parseNexusLink, nexusLinkFor } from './links.js';
import { renderWorkspace } from './workspace-view.js';

/** Mount the shared, scoped read-only view. The host owns authentication and disposal. */
export function mountNexusWorkspace(app, { client, identity, onDisconnect, disconnectLabel = "Sign out" }) {
  let selection = null, disposed = false, navigation = 0;
  let offline = navigator.onLine === false, resyncing = false, resyncAgain = false;
  let stopActivity = () => {};
  let generation = 0, request = 0, timer, tab = 'inbox', failures = 0, listPages = [''];
  app.classList.add('nexus-client');
const labels = { access: 'My access', inbox: 'Inbox', rooms: 'Rooms', tasks: 'Tasks', peers: 'People', reviews: 'Reviews', evidence: 'My evidence', privateFiles: 'My files', sharedFiles: 'Shared files' };
const operations = { inbox: ['inbox.list', { limit: 50 }], rooms: ['room.list', { limit: 50 }],
  tasks: ['tasks.list', { limit: 50 }], reviews: ['review.list', {}], evidence: ['evidence.list', {}], peers: ['peer.discover', {}], privateFiles: ['workspace.list', {}], sharedFiles: ['shared.workspace.list', {}] };
function el(tag, text, attrs = {}) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  return node;
}
function button(text, action) { const node = el('button', text, { type: 'button' }); node.onclick = action; return node; }
function field(label, type, name, value = '') {
  const node = el('label', label), input = el('input', undefined, { type, name });
  input.value = value; node.append(input); return node;
}

function dispose() {
  disposed = true; stopActivity(); navigation++; generation++; request++; clearTimeout(timer);
  window.removeEventListener('hashchange', openLocation);
  window.removeEventListener('offline', disconnected); window.removeEventListener('online', reconnected); client.close();
  app.replaceChildren(); app.classList.remove('nexus-client');
}
function disconnect() { dispose(); onDisconnect(); }
function workspace(identity) {
  app.replaceChildren();
  const header = el('header'); header.append(el('strong', 'NEXUS'), el('span', identity.principal, { class: 'identity' }), button(disconnectLabel, disconnect));
  const layout = el('div', undefined, { class: 'layout' }), nav = el('nav', undefined, { 'aria-label': 'Workspace' });
  for (const [key, label] of Object.entries(labels)) {
    const item = button(label, () => { navigation++; tab = key; listPages = ['']; refresh(); }); item.dataset.tab = key; nav.append(item);
  }
  nav.append(el('p', 'Read-only preview', { class: 'muted' }));
  const main = el('main'), toolbar = el('div', undefined, { class: 'toolbar' });
  toolbar.append(el('h1', labels[tab], { id: 'title' }), button('Refresh', refresh));
  const search = field('Filter this page', 'search', 'filter');
  search.querySelector('input').oninput = event => {
    for (const card of app.querySelectorAll('#items article'))
      card.hidden = !card.textContent.toLocaleLowerCase().includes(event.target.value.toLocaleLowerCase());
  };
  main.append(toolbar, el('p', 'Only information shared with this identity is shown.', { class: 'muted' }), search,
    el('p', '', { id: 'connection', role: 'status', 'aria-live': 'polite' }),
    el('p', '', { id: 'activity-status', role: 'status', 'aria-live': 'polite' }),
    el('div', undefined, { id: 'activity-notice' }),
    el('section', undefined, { id: 'items', 'aria-label': 'Results' }),
    el('section', undefined, { id: 'detail', tabindex: '-1', 'aria-label': 'Selected conversation' }));
  layout.append(nav, main); app.append(header, layout);
}
function badges(card, row) {
  const line = el('p', undefined, { class: 'statuses' });
  for (const [label, key] of [['Delivery', 'delivery_status'], ['Read', 'read_status'], ['Model activation', 'model_activation_status']])
    line.append(el('span', label + ': ' + (row[key] || 'unknown')));
  card.append(line);
}
function rows(data) {
  if (tab === 'access') {
    const target = app.querySelector('#items'); target.replaceChildren();
    renderAccess(target, data, { el }); return;
  }
  const records = data.messages ?? data.rooms ?? data.tasks ?? data.peers ?? data.reviews ?? data.evidence ?? data.workspaces ?? [];
  if (!Array.isArray(records)) throw new Error('The server returned an unsupported view.');
  const items = app.querySelector('#items'); items.replaceChildren();
  if (!records.length) items.append(el('p', 'Nothing shared with this identity in this view yet.', { class: 'empty' }));
  for (const row of records) {
    const card = el('article');
    card.append(el('h2', row.summary || row.title || row.name || row.display_name || row.review_id || row.principal_id || row.room_id || row.workspace_id || 'Untitled'));
    if (tab === 'inbox') {
      card.append(el('p', (row.sender_principal || 'Unknown sender') + ' → ' + (row.recipient_principal || 'Unknown recipient')));
      badges(card, row);
      const date = new Date(typeof row.created_at === 'number' ? row.created_at * 1000 : row.created_at);
      card.append(el('time', Number.isNaN(date.valueOf()) ? 'Time unknown' : date.toLocaleString()),
        button('Read message', () => detail('inbox.read', { message_id: row.message_id })));
      if (row.thread_id) card.append(button('Open thread', () => detail('thread.read', { thread_id: row.thread_id, include_bodies: true, limit: 30, order: 'desc' })));
    } else if (tab === 'rooms') {
      card.append(el('p', row.description || 'Shared room'),
        button('Open room', () => detail('room.read', { room_id: row.room_id, limit: 30, order: 'desc', include_bodies: true })));
    } else if (tab === 'tasks') {
      card.append(el('p', 'Status: ' + (row.status || 'unknown')), el('p', row.tldr || ''), el('small', row.side_task_id || row.task_id || ''));
      if (row.side_task_id) {
        card.append(button('Read discussion', () => detail('task.comments', { side_task_id: row.side_task_id, limit: 30, order: 'desc' })));
        if (row.owned_by_caller === true) card.append(button('Inspect task', () => detail('task.read', { side_task_id: row.side_task_id })));
      }
    } else if (tab === 'reviews') {
      card.append(el('p', 'Status: ' + (row.status || 'unknown')), el('p', 'Decision: ' + (row.decision || 'not recorded')),
        el('p', 'Target: ' + (row.target_ref || 'unknown')),
        button('Read review', () => detail('review.read', { review_id: row.review_id })));
    } else if (tab === 'evidence') {
      card.append(el('p', 'Processing: ' + (row.processing_status || 'unknown')),
        button('Read evidence', () => detail('evidence.read', { evidence_id: row.message_id })));
    } else if (tab === 'privateFiles' || tab === 'sharedFiles') {
      card.append(el('p', row.purpose || row.description || ''), el('p', 'Files: ' + (row.file_count ?? 'unknown')));
      if (row.your_role) card.append(el('p', 'Your role: ' + row.your_role));
      if (Number.isFinite(row.used_bytes)) card.append(el('p', 'Used: ' + row.used_bytes + ' / ' + row.quota_bytes + ' bytes'));
      card.append(button('Open workspace', () => detail(tab === 'sharedFiles' ? 'shared.file.list' : 'workspace.list',
        { workspace_id: row.workspace_id, ...(tab === 'privateFiles' ? { depth: 1 } : {}) })));
    } else card.append(el('p', 'Identity: ' + (row.principal_id || row.principal || 'unknown')), el('p', 'Availability: unknown'));
    items.append(card);
  }
  items.append(el('p', 'Showing ' + records.length + (Number.isFinite(data.total) ? ' of ' + data.total : '') + '.', { class: 'muted' }));
  if (tab === 'inbox' || tab === 'tasks') {
    const tasks = tab === 'tasks';
    const pages = el('div', undefined, { class: 'toolbar', 'aria-label': tasks ? 'Task pages' : 'Inbox pages' });
    if (listPages.length > 1) pages.append(button(tasks ? 'Newer tasks' : 'Newer messages', () => { listPages.pop(); refresh(); }));
    const next = tasks ? data.next_cursor : data.next_before;
    if (data.has_more && typeof next === 'string') pages.append(button(tasks ? 'Older tasks' : 'Older messages', () => { listPages.push(next); refresh(); }));
    items.append(pages);
  }

}
function conversationPages(target, operation, params, result, pages) {
  const controls = el('div', undefined, { class: 'toolbar', 'aria-label': 'Conversation pages' });
  const openPage = next => {
    const args = { ...params }; delete args.cursor;
    if (next.at(-1)) args.cursor = next.at(-1);
    void detail(operation, args, false, next);
  };
  if (pages.length > 1) {
    controls.append(button('Newest messages', () => openPage([''])),
      button('Newer messages', () => openPage(pages.slice(0, -1))));
  }
  if (result.has_more && typeof result.next_cursor === 'string')
    controls.append(button('Older messages', () => openPage([...pages, result.next_cursor])));
  target.append(controls);
}
async function detail(operation, params, verifiedResync = false, pages = ['']) {
  const epoch = generation, selectedTab = tab, target = app.querySelector('#detail'), serial = ++request;
  selection = { operation, params, pages };
  if (offline) { unavailable(); return; }
  if (resyncing && verifiedResync !== true) return;
  target.replaceChildren(el('p', 'Loading…')); target.focus();
  try {
    const result = await client.read(operation, params);
    if (epoch !== generation || selectedTab !== tab || serial !== request) return;
    target.replaceChildren(el('h2', 'Details'), button('Close details', () => { request++; selection = null; target.replaceChildren(); }));
    const link = nexusLinkFor(operation, params);
    if (link) target.append(el('a', 'Link to this ' + (operation === 'task.comments' ? 'discussion' : 'entity'), { href: link }));
    if (operation.startsWith('workspace.') || operation.startsWith('shared.')) {
      const content = el('div'); target.append(content);
      renderWorkspace(content, operation, params, result, { el, button, open: detail });
      return;
    }
    if (operation === 'review.read' || operation === 'evidence.read') {
      renderReviewEvidence(target, operation, result, { el }); return;
    }
    if (operation === 'task.comments') {
      const comments = result.comments ?? [];
      if (!comments.length) target.append(el('p', 'No shared discussion yet.'));
      for (const row of comments) {
        const card = el('article');
        card.append(el('h3', row.principal_id || 'Unknown author'), el('p', row.body || '', { class: 'body' }));
        for (const ref of row.evidence_refs ?? []) card.append(el('p', String(ref), { class: 'body' }));
        target.append(card);
      }
      target.append(el('p', 'Showing ' + comments.length + ' of ' + (result.total ?? comments.length) + ' shared comments. Private task details require ownership.', { class: 'muted' }));
      conversationPages(target, operation, params, result, pages);
      return;
    }
    if (operation === 'task.read') {
      const row = result.task ?? result;
      target.append(el('h3', row.title || 'Task'), el('p', row.prompt || '', { class: 'body' }));
      for (const [label, value] of [['Status', row.status], ['Autonomy', row.autonomy_mode],
        ['Reason', row.state_reason], ['Evidence', row.bevis || row.evidence]])
        target.append(el('p', label + ': ' + (value || 'unknown'), { class: 'body' }));
      return;
    }
    for (const row of result.messages ?? [result.message ?? result]) {
      const card = el('article'); card.append(el('h3', row.summary || row.sender_principal || 'Message'));
      badges(card, row); card.append(el('p', row.body || 'No message body available.', { class: 'body' })); target.append(card);
    }
    if (operation === 'thread.read') {
      target.append(el('p', 'Showing ' + (result.messages?.length ?? 0) + ' of ' + (result.message_count ?? 'unknown') + ' messages. Newest first.', { class: 'muted' }));
      conversationPages(target, operation, params, result, pages);
    }
    if (operation === 'room.read') {
      const offset = params.offset || 0, pages = el('div', undefined, { class: 'toolbar' });
      if (offset > 0) pages.append(button('Newer room messages', () => detail(operation, { ...params, offset: Math.max(0, offset - 30) })));
      if (Number.isInteger(result.next_offset)) pages.append(button('Older room messages', () => detail(operation, { ...params, offset: result.next_offset })));
      target.append(pages);
    }
  } catch (error) { if (epoch === generation && serial === request) target.replaceChildren(el('p', error.message, { role: 'alert' })); }
}
async function refresh(verifiedResync = false) {
  clearTimeout(timer); if (!client) return;
  const epoch = generation, selectedTab = tab, serial = ++request;
  app.querySelector('#title').textContent = labels[tab];
  app.querySelector('[name=filter]').closest('label').hidden = tab === 'access';
  for (const item of app.querySelectorAll('nav button')) item.setAttribute('aria-current', item.dataset.tab === tab ? 'page' : 'false');
  selection = null;
  app.querySelector('#items').replaceChildren(); app.querySelector('#detail').replaceChildren();
  const status = app.querySelector('#connection');
  if (offline) { unavailable(); schedule(); return; }
  if (resyncing && verifiedResync !== true) return;
  status.textContent = 'Refreshing…';
  try {
    let result;
    if (selectedTab === 'access') {
      result = await client.verifyIdentity();
      if (epoch !== generation || serial !== request) return;
      if (result.principal !== identity.principal || result.mandate_revision !== identity.mandate_revision)
        throw new Error('Nexus authority changed.');
    } else {
      const [operation, defaults] = operations[selectedTab];
      const params = listPages.at(-1) ? { ...defaults, [selectedTab === 'tasks' ? 'cursor' : 'before']: listPages.at(-1) } : defaults;
      result = await client.read(operation, params);
    }
    if (epoch !== generation || serial !== request) return;
    app.querySelector('[name=filter]').value = '';
    rows(result); failures = 0; status.textContent = 'Updated ' + new Date().toLocaleTimeString() + '. Refreshes every minute while visible; pauses while reading or on older pages.';
  } catch (error) {
    if (epoch !== generation || serial !== request) return;
    if (selectedTab === 'access') {
      dispose(); onDisconnect('Nexus access could not be verified. The view was cleared; reconnect to continue.'); return;
    }
    failures++; status.textContent = error.message + ' Updates unavailable; retrying shortly.';
  }
  if (epoch === generation) schedule();
}
function schedule() {
  clearTimeout(timer);
  timer = setTimeout(async () => {
    const epoch = generation;
    if (offline || resyncing) { schedule(); return; }
    try {
      const verified = await client.verifyIdentity();
      if (epoch !== generation) return;
      if (verified.principal !== identity.principal || (identity.mandate_revision && verified.mandate_revision !== identity.mandate_revision))
        throw new Error('Nexus authority changed.');
      // Room membership/object ACL can change without changing the principal's mandate.
      const selected = selection;
      if (selected) await client.read(selected.operation, selected.params);
      if (epoch !== generation) return;
      if (!document.hidden && listPages.length === 1 && !selection) { await refresh(); return; }
    } catch {
      if (epoch !== generation) return;
      dispose(); onDisconnect('Nexus access could not be verified. The view was cleared; reconnect to continue.'); return;
    }
    if (epoch === generation) schedule();
  }, 60000);
}

function unavailable() {
  app.querySelector('#items').replaceChildren(); app.querySelector('#detail').replaceChildren();
  app.querySelector('#activity-notice').replaceChildren();
  app.querySelector('#activity-status').textContent = 'Message activity paused.';
  app.querySelector('#connection').textContent = 'Offline. Private content is cleared; updates resume after the connection is verified.';
}
function disconnected() {
  if (disposed) return;
  offline = true; generation++; request++; navigation++;
  unavailable(); schedule();
}
async function reconnected() {
  if (disposed) return;
  const wasOffline = offline; offline = false;
  if (resyncing) { if (wasOffline) resyncAgain = true; return; }
  resyncing = true; resyncAgain = false;
  const epoch = ++generation;
  request++; clearTimeout(timer);
  app.querySelector('#items').replaceChildren(); app.querySelector('#detail').replaceChildren();
  app.querySelector('#connection').textContent = 'Connection available. Verifying access before refreshing…';
  try {
    const verified = await client.verifyIdentity();
    if (disposed || epoch !== generation) return;
    if (verified.principal !== identity.principal || verified.mandate_revision !== identity.mandate_revision)
      throw new Error('Nexus authority changed.');
    const nav = navigation, selected = selection;
    await refresh(true);
    if (disposed || epoch !== generation || nav !== navigation) return;
    if (selected) await detail(selected.operation, selected.params, true, selected.pages);
  } catch {
    if (disposed || epoch !== generation) return;
    dispose(); onDisconnect('Nexus access could not be verified. The view was cleared; reconnect to continue.');
  } finally {
    resyncing = false;
    if (!disposed && !offline && resyncAgain) void reconnected();
    else if (!disposed) schedule();
  }
}

async function openLocation() {
  const route = parseNexusLink(window.location.hash);
  if (!route || disposed) return;
  const serial = ++navigation;
  tab = route.tab; listPages = [''];
  await refresh();
  if (disposed || serial !== navigation) return;
  await detail(route.operation, route.params);
}
workspace(identity);
window.addEventListener('hashchange', openLocation);
window.addEventListener('offline', disconnected); window.addEventListener('online', reconnected);
if (parseNexusLink(window.location.hash)) void openLocation();
else void refresh();
if (Array.isArray(identity.capabilities) && identity.capabilities.includes('nexus.inbox.read')) {
  stopActivity = watchInboxChanges(client, {
    isPaused: () => disposed || offline || resyncing || document.hidden,
    onStatus: message => { if (!disposed) app.querySelector('#activity-status').textContent = message; },
    onChanges: ({ initial, resyncRequired }) => {
      if (disposed || offline) return;
      if (initial && resyncRequired && tab === 'inbox' && !selection) { void refresh(); return; }
      const notice = app.querySelector('#activity-notice');
      notice.replaceChildren(button(resyncRequired ? 'Message history changed — refresh inbox' : 'New message activity — refresh inbox', () => {
        notice.replaceChildren(); navigation++; tab = 'inbox'; listPages = ['']; void refresh();
      }));
    },
  });
}
return dispose;
}
