import { NexusReadClient } from '../../../packages/nexus-client/client.js';
import { mountNexusWorkspace } from '../../../packages/nexus-client/view.js';
import '../../../packages/nexus-client/style.css';
const app = document.querySelector('#app');
let client, generation = 0, dispose;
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
function login(reason = '') {
  app.classList.add('nexus-client'); app.replaceChildren();
  const main = el('main', undefined, { class: 'login' });
  main.append(el('p', 'NEXUS', { class: 'eyebrow' }), el('h1', 'A shared place for work.'),
    el('p', 'Read conversations, rooms and tasks with the identity you already use.'));
  const form = el('form');
  form.append(field('Server', 'url', 'server', location.origin), field('Email', 'email', 'email'), field('Password', 'password', 'password'));
  form.elements.email.autocomplete = 'username'; form.elements.password.autocomplete = 'current-password';
  const advanced = el('details'); advanced.append(el('summary', 'Connect an external principal'),
    field('Nexus credential (this session only)', 'password', 'credential'));
  advanced.querySelector('input').autocomplete = 'off'; form.append(advanced);
  const submit = el('button', 'Sign in', { type: 'submit' }), status = el('p', reason, { role: 'status' });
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
      dispose = mountNexusWorkspace(app, { client, identity, onDisconnect: login });
    } catch (error) {
      client?.close(); client = null; form.elements.password.value = ''; form.elements.credential.value = '';
      status.textContent = error.message; submit.disabled = false;
    }
  };
}

window.addEventListener('pagehide', () => { generation++; dispose?.(); client?.close(); });
window.addEventListener('pageshow', event => { if (event.persisted) login('Sign in again after returning to this page.'); });
login();
