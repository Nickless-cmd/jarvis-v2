import { NexusReadClient } from '../../../packages/nexus-client/client.js';
import './style.css';
import { renderWorkspace } from './workspace-view.js';

const app = document.querySelector('#app');
let client, generation = 0, request = 0, timer, tab = 'inbox', failures = 0, inboxPages = [''];
const labels = { inbox: 'Inbox', rooms: 'Rooms', tasks: 'Tasks', peers: 'People', privateFiles: 'My files', sharedFiles: 'Shared files' };
const operations = { inbox: ['inbox.list', { limit: 50 }], rooms: ['room.list', { limit: 50 }],
  tasks: ['tasks.list', { limit: 50 }], peers: ['peer.discover', {}], privateFiles: ['workspace.list', {}], sharedFiles: ['shared.workspace.list', {}] };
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
function disconnect() {
  generation++; request++; clearTimeout(timer); client?.close(); client = null; failures = 0; inboxPages = ['']; tab = 'inbox'; login();
}
function login() {
  app.replaceChildren();
  const main = el('main', undefined, { class: 'login' });
  main.append(el('p', 'NEXUS', { class: 'eyebrow' }), el('h1', 'A shared place for work.'),
    el('p', 'Read conversations, rooms and tasks with the identity you already use.'));
  const form = el('form');
  form.append(field('Server', 'url', 'server', location.origin), field('Email', 'email', 'email'), field('Password', 'password', 'password'));
  form.elements.email.autocomplete = 'username'; form.elements.password.autocomplete = 'current-password';
  const advanced = el('details'); advanced.append(el('summary', 'Connect an external principal'),
    field('Nexus credential (this session only)', 'password', 'credential'));
  advanced.querySelector('input').autocomplete = 'off'; form.append(advanced);
  const submit = el('button', 'Sign in', { type: 'submit' }), status = el('p', '', { role: 'status' });
  form.append(submit, status); main.append(form, el('p', 'Read-only preview. Credentials stay in this tab’s memory.', { class: 'muted' })); app.append(main);
  form.onsubmit = async event => {
    event.preventDefault(); submit.disabled = true; status.textContent = 'Connecting…';
    const epoch = ++generation;
    try {
      const base = new URL(form.elements.server.value);
      if (base.protocol !== 'https:' && !(base.protocol === 'http:' && ['localhost', '127.0.0.1', '[::1]'].includes(base.hostname)))
        throw new Error('Use HTTPS for the server connection.');
      if (base.username || base.password) throw new Error('Remove credentials from the server address.');
      let token = form.elements.credential.value.trim(); const external = Boolean(token);
      if (!token) {
        const response = await fetch(new URL('/api/auth/login', base), { method: 'POST', redirect: 'error',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ email: form.elements.email.value.trim(), password: form.elements.password.value }) });
        if (!response.ok) throw new Error('Sign-in failed. Check your account and try again.');
        token = (await response.json()).token;
        if (!token) throw new Error('Sign-in did not return a session.');
      }
      form.elements.password.value = ''; form.elements.credential.value = '';
      if (epoch !== generation) return;
      client = new NexusReadClient({ baseUrl: base.href, token, external }); token = '';
      const identity = await client.connect();
      if (epoch !== generation) return;
      workspace(identity); await refresh();
    } catch (error) {
      client?.close(); client = null; form.elements.password.value = ''; form.elements.credential.value = '';
      status.textContent = error.message; submit.disabled = false;
    }
  };
}
function workspace(identity) {
  app.replaceChildren();
  const header = el('header'); header.append(el('strong', 'NEXUS'), el('span', identity.principal, { class: 'identity' }), button('Sign out', disconnect));
  const layout = el('div', undefined, { class: 'layout' }), nav = el('nav', undefined, { 'aria-label': 'Workspace' });
  for (const [key, label] of Object.entries(labels)) {
    const item = button(label, () => { tab = key; inboxPages = ['']; refresh(); }); item.dataset.tab = key; nav.append(item);
  }
  nav.append(el('p', 'Read-only preview', { class: 'muted' }));
  const main = el('main'), toolbar = el('div', undefined, { class: 'toolbar' });
  toolbar.append(el('h1', labels[tab], { id: 'title' }), button('Refresh', refresh));
  const search = field('Filter this page', 'search', 'filter');
  search.querySelector('input').oninput = event => {
    for (const card of document.querySelectorAll('#items article'))
      card.hidden = !card.textContent.toLocaleLowerCase().includes(event.target.value.toLocaleLowerCase());
  };
  main.append(toolbar, el('p', 'Only information shared with this identity is shown.', { class: 'muted' }), search,
    el('p', '', { id: 'connection', role: 'status', 'aria-live': 'polite' }),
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
  const records = data.messages ?? data.rooms ?? data.tasks ?? data.peers ?? data.workspaces ?? [];
  if (!Array.isArray(records)) throw new Error('The server returned an unsupported view.');
  const items = document.querySelector('#items'); items.replaceChildren();
  if (!records.length) items.append(el('p', 'Nothing shared with this identity in this view yet.', { class: 'empty' }));
  for (const row of records) {
    const card = el('article');
    card.append(el('h2', row.summary || row.title || row.name || row.display_name || row.principal_id || row.room_id || row.workspace_id || 'Untitled'));
    if (tab === 'inbox') {
      card.append(el('p', (row.sender_principal || 'Unknown sender') + ' → ' + (row.recipient_principal || 'Unknown recipient')));
      badges(card, row);
      const date = new Date(typeof row.created_at === 'number' ? row.created_at * 1000 : row.created_at);
      card.append(el('time', Number.isNaN(date.valueOf()) ? 'Time unknown' : date.toLocaleString()),
        button('Read message', () => detail('inbox.read', { message_id: row.message_id })));
      if (row.thread_id) card.append(button('Open thread', () => detail('thread.read', { thread_id: row.thread_id, include_bodies: true })));
    } else if (tab === 'rooms') {
      card.append(el('p', row.description || 'Shared room'),
        button('Open room', () => detail('room.read', { room_id: row.room_id, limit: 30, order: 'desc', include_bodies: true })));
    } else if (tab === 'tasks') {
      card.append(el('p', 'Status: ' + (row.status || 'unknown')), el('p', row.tldr || ''), el('small', row.side_task_id || row.task_id || ''));
      if (row.side_task_id) card.append(button('Inspect task', () => detail('task.read', { side_task_id: row.side_task_id })));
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
  if (tab === 'inbox') {
    const pages = el('div', undefined, { class: 'toolbar', 'aria-label': 'Inbox pages' });
    if (inboxPages.length > 1) pages.append(button('Newer messages', () => { inboxPages.pop(); refresh(); }));
    if (data.has_more && data.next_before) pages.append(button('Older messages', () => { inboxPages.push(data.next_before); refresh(); }));
    items.append(pages);
  }

}
async function detail(operation, params) {
  const epoch = generation, selectedTab = tab, target = document.querySelector('#detail'), serial = ++request;
  target.replaceChildren(el('p', 'Loading…')); target.focus();
  try {
    const result = await client.read(operation, params);
    if (epoch !== generation || selectedTab !== tab || serial !== request) return;
    target.replaceChildren(el('h2', 'Details'), button('Close details', () => { request++; target.replaceChildren(); }));
    if (operation.startsWith('workspace.') || operation.startsWith('shared.')) {
      const content = el('div'); target.append(content);
      renderWorkspace(content, operation, params, result, { el, button, open: detail });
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
    if (operation === 'room.read') {
      const offset = params.offset || 0, pages = el('div', undefined, { class: 'toolbar' });
      if (offset > 0) pages.append(button('Newer room messages', () => detail(operation, { ...params, offset: Math.max(0, offset - 30) })));
      if (Number.isInteger(result.next_offset)) pages.append(button('Older room messages', () => detail(operation, { ...params, offset: result.next_offset })));
      target.append(pages);
    }
  } catch (error) { if (epoch === generation && serial === request) target.replaceChildren(el('p', error.message, { role: 'alert' })); }
}
async function refresh() {
  clearTimeout(timer); if (!client) return;
  const epoch = generation, selectedTab = tab, serial = ++request;
  document.querySelector('#title').textContent = labels[tab];
  for (const item of document.querySelectorAll('nav button')) item.setAttribute('aria-current', item.dataset.tab === tab ? 'page' : 'false');
  document.querySelector('#items').replaceChildren(); document.querySelector('#detail').replaceChildren();
  const status = document.querySelector('#connection'); status.textContent = 'Refreshing…';
  try {
    const [operation, defaults] = operations[selectedTab];
    const params = selectedTab === 'inbox' && inboxPages.at(-1) ? { ...defaults, before: inboxPages.at(-1) } : defaults;
    const result = await client.read(operation, params);
    if (epoch !== generation || serial !== request) return;
    document.querySelector('[name=filter]').value = '';
    rows(result); failures = 0; status.textContent = 'Updated ' + new Date().toLocaleTimeString() + '. Refreshes every minute while visible; pauses while reading or on older pages.';
  } catch (error) {
    if (epoch !== generation || serial !== request) return;
    failures++; status.textContent = error.message + ' Updates unavailable; retrying shortly.';
  }
  if (epoch === generation) schedule();
}
function schedule() {
  clearTimeout(timer);
  timer = setTimeout(() => { if (!document.hidden && inboxPages.length === 1 && !document.querySelector('#detail')?.childElementCount) refresh(); else schedule(); }, Math.min(120000, 60000 * (failures + 1)));
}
window.addEventListener('pagehide', () => { clearTimeout(timer); client?.close(); });
login();
