/** Read-only Nexus transport shared by the standalone UI and future Desk plugin.
 * The server owns identity, capabilities and object ACLs. Credentials stay in RAM.
 */
export class NexusReadClient {
  #token; #session = ''; #cleanup = null; #id = 0; #abort = new AbortController(); #fetch;
  constructor({ baseUrl, token, external = false, fetchImpl = fetch }) {
    const base = new URL(baseUrl);
    if (base.protocol !== 'https:' && !(base.protocol === 'http:' && ['localhost', '127.0.0.1', '[::1]'].includes(base.hostname))) {
      throw new Error('Use HTTPS for the server connection.');
    }
    if (base.username || base.password) throw new Error('Credentials do not belong in the server address.');
    this.endpoint = new URL(external ? '/nexus/' : '/mcp/', base).href;
    this.#token = token; this.#fetch = (...args) => fetchImpl(...args);
  }
  close() {
    if (this.#abort.signal.aborted) return this.#cleanup ?? Promise.resolve();
    const session = this.#session, token = this.#token;
    this.#abort.abort(); this.#token = ''; this.#session = '';
    if (!session || !token) return Promise.resolve();
    // MCP 2025-03-26 session termination; bounded best effort, never delay local disposal.
    this.#cleanup = (async () => {
      try {
        const response = await this.#fetch(this.endpoint, { method: 'DELETE', redirect: 'error',
          headers: { Authorization: `Bearer ${token}`, 'Mcp-Session-Id': session, 'MCP-Protocol-Version': '2025-03-26' },
          signal: AbortSignal.timeout(3000) });
        await response.body?.cancel();
        if (!response.ok && response.status !== 404 && response.status !== 405)
          console.warn('Nexus session cleanup was not confirmed; the local client is closed.');
      } catch {
        console.warn('Nexus session cleanup was unavailable; the local client is closed.');
      }
    })();
    return this.#cleanup;
  }
  async #rpc(method, params, notification = false) {
    if (this.#abort.signal.aborted) throw new Error('Connection closed.');
    const id = notification ? undefined : ++this.#id;
    const headers = { 'Content-Type': 'application/json', Accept: 'application/json, text/event-stream',
      Authorization: `Bearer ${this.#token}`, 'MCP-Protocol-Version': '2025-03-26' };
    if (this.#session) headers['Mcp-Session-Id'] = this.#session;
    const response = await this.#fetch(this.endpoint, { method: 'POST', headers,
      signal: AbortSignal.any([this.#abort.signal, AbortSignal.timeout(30000)]), redirect: 'error',
      body: JSON.stringify({ jsonrpc: '2.0', method, params, ...(notification ? {} : { id }) }) });
    if (this.#abort.signal.aborted) { await response.body?.cancel(); throw new Error('Connection closed.'); }
    if (!response.ok) throw new Error(response.status === 401 || response.status === 403
      ? 'This identity is not authorised. Sign in again or contact the owner.' : `Connection failed (${response.status}).`);
    const session = response.headers.get('mcp-session-id');
    if (session) this.#session = session;
    const reader = response.body?.getReader(), decoder = new TextDecoder();
    let raw = '', size = 0;
    if (reader) {
      try {
        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          size += value.byteLength;
          if (size > 2_000_000) { await reader.cancel(); throw new Error('The response is too large to display.'); }
          raw += decoder.decode(value, { stream: true });
        }
        raw += decoder.decode();
      } finally { reader.releaseLock(); }
    }
    if (this.#abort.signal.aborted) throw new Error('Connection closed.');
    if (!raw.trim()) return {};
    let payload;
    try {
    if (response.headers.get('content-type')?.includes('text/event-stream')) {
      const messages = raw.split(/\r?\n\r?\n/).map(event => event.split(/\r?\n/)
        .filter(line => line.startsWith('data:')).map(line => line.slice(5).trimStart()).join('\n'));
      payload = messages.filter(Boolean).map(data => JSON.parse(data)).find(value => value.id === id);
    } else payload = JSON.parse(raw);
    } catch { throw new Error('Nexus returned an invalid response.'); }
    if (!payload || payload.id !== id || payload.error) throw new Error('Nexus could not complete this request.');
    return payload.result;
  }
  async #tool(name, args) {
    const result = await this.#rpc('tools/call', { name, arguments: args });
    if (!result || result.isError) throw new Error('Nexus refused this request.');
    let value = result.structuredContent?.result ?? result.content?.find(item => item.type === 'text')?.text;
    if (typeof value === 'string') {
      try { value = JSON.parse(value); } catch { throw new Error('Nexus returned an invalid tool response.'); }
    }
    if (!value || value.status === 'error') throw new Error('This information is not available to your identity.');
    return value;
  }
  async connect() {
    await this.#rpc('initialize', { protocolVersion: '2025-03-26', capabilities: {},
      clientInfo: { name: 'nexus-human-client', version: '0.1.0' } });
    await this.#rpc('notifications/initialized', {}, true);
    const identity = await this.verifyIdentity();
    if (!identity.principal) throw new Error('No verified Nexus identity was returned.');
    return identity;
  }
  async verifyIdentity() { return this.#tool('nexus_self', {}); }
  async read(operation, params = {}) {
    const envelope = await this.#tool('nexus_read', { operation, params });
    if (envelope.result?.status === 'error') throw new Error('This information is not available to your identity.');
    return envelope.result;
  }
}
