import { test } from 'node:test';
import assert from 'node:assert/strict';
import { NexusReadClient } from './client.js';

const response = (id, value, sse = false) => new Response(sse
  ? 'event: message\ndata: ' + JSON.stringify({ jsonrpc: '2.0', id, result: value }) + '\n\n'
  : JSON.stringify({ jsonrpc: '2.0', id, result: value }),
{ headers: { 'content-type': sse ? 'text/event-stream' : 'application/json' } });
const tool = value => ({ content: [{ type: 'text', text: JSON.stringify(value) }] });
test('both MCP gates preserve identity and operation boundaries', async () => {
  const calls = [];
  const c = new NexusReadClient({ baseUrl: 'https://example.test', token: 'fixture-only', external: true,
    fetchImpl: async (url, opts) => {
      const body = JSON.parse(opts.body); calls.push({ url, ...body });
      assert.equal(opts.headers.Authorization, 'Bearer fixture-only');
      if (body.method === 'notifications/initialized') return new Response(null, { status: 202 });
      if (body.method === 'initialize') return response(body.id, { protocolVersion: '2025-03-26' });
      return response(body.id, tool(body.params.name === 'nexus_self' ? { principal: 'external:fixture' }
        : { status: 'ok', result: { status: 'ok', messages: [] } }), true);
    } });
  assert.equal((await c.connect()).principal, 'external:fixture');
  assert.deepEqual(await c.read('inbox.list', { limit: 3 }), { status: 'ok', messages: [] });
  assert.equal(calls.at(-1).params.name, 'nexus_read');
  assert.equal(calls.at(-1).url, 'https://example.test/nexus/');
  assert.equal(c.act, undefined);
});
test('simultaneous SSE reads match their own request ids', async () => {
  const pending = [];
  const c = new NexusReadClient({ baseUrl: 'https://example.test', token: 'fixture', // noqa: literal-credential — isolated test fixture
    fetchImpl: (url, opts) => new Promise(resolve => pending.push({ resolve, body: JSON.parse(opts.body) })) });
  const a = c.read('room.list'), b = c.read('inbox.list');
  for (const p of pending.reverse()) p.resolve(response(p.body.id, tool({ result: { operation: p.body.params.arguments.operation } }), true));
  assert.deepEqual(await a, { operation: 'room.list' }); assert.deepEqual(await b, { operation: 'inbox.list' });
});
test('401 and nested ACL refusals never become successful empty lists', async () => {
  for (const reply of [new Response(null, { status: 401 }), response(1, tool({ status: 'ok', result: { status: 'error', code: 'not_found' } }))]) {
    const c = new NexusReadClient({ baseUrl: 'https://example.test', token: 'fixture', fetchImpl: async () => reply }); // noqa: literal-credential — isolated test fixture
    await assert.rejects(c.read('room.read', { room_id: 'private' }));
  }
});
test('closing aborts outstanding requests and cannot reuse credentials', async () => {
  let signal;
  const c = new NexusReadClient({ baseUrl: 'https://example.test', token: 'fixture', // noqa: literal-credential — isolated test fixture
    fetchImpl: async (url, opts) => { signal = opts.signal; return response(1, tool({ result: {} })); } });
  await c.read('inbox.list'); c.close(); assert.equal(signal.aborted, true);
  await assert.rejects(c.read('inbox.list'), /closed/);
});
test('insecure remote origins and URL credentials are refused', () => {
  for (const baseUrl of ['http://example.test', 'https://user:password@example.test']) // pragma: allowlist secret — URL rejection fixture
    assert.throws(() => new NexusReadClient({ baseUrl, token: 'fixture' })); // noqa: literal-credential — isolated test fixture
});
test('malformed payloads and unrelated JSON ids are rejected without reflecting body', async () => {
  for (const reply of [new Response('private-invalid-payload'),
    response(999, tool({result:{messages:[]}})), response(1, {content:[{type:'text',text:'private-invalid-tool'}]})]) {
    const c = new NexusReadClient({baseUrl:'https://example.test',token:'fixture',fetchImpl:async()=>reply}); // noqa: literal-credential — isolated test fixture
    await assert.rejects(c.read('inbox.list'), e => !e.message.includes('private-invalid'));
  }
});
test('response stream is cancelled at the byte limit before consuming the rest', async () => {
  let cancelled = false, produced = 0;
  const stream = new ReadableStream({
    pull(controller) { produced++; controller.enqueue(new Uint8Array(1_000_001)); },
    cancel() { cancelled = true; }
  });
  const c = new NexusReadClient({baseUrl:'https://example.test',token:'fixture',fetchImpl:async()=>new Response(stream)}); // noqa: literal-credential — isolated test fixture
  await assert.rejects(c.read('inbox.list'), /too large/);
  assert.equal(cancelled,true); assert.ok(produced<=3);
});

test('close deletes only its negotiated MCP session once, with bounded authenticated cleanup', async () => {
  for (const status of [204, 404, 405]) {
    const calls = [];
    const c = new NexusReadClient({ baseUrl: 'https://example.test', token: 'fixture-only', // noqa: literal-credential — isolated test fixture
      fetchImpl: async (url, opts) => {
        calls.push({ url, opts });
        if (opts.method === 'DELETE') return new Response(null, { status });
        const body = JSON.parse(opts.body);
        const r = response(body.id, tool({ result: {} })); r.headers.set('mcp-session-id', 'fixture-session-a'); return r;
      } });
    await c.read('inbox.list'); await c.close(); await c.close();
    const deletes = calls.filter(c => c.opts.method === 'DELETE');
    assert.equal(deletes.length, 1);
    assert.equal(deletes[0].url, 'https://example.test/mcp/');
    assert.equal(deletes[0].opts.headers['Mcp-Session-Id'], 'fixture-session-a');
    assert.equal(deletes[0].opts.headers.Authorization, 'Bearer fixture-only');
    assert.equal(deletes[0].opts.redirect, 'error');
    assert.equal(deletes[0].opts.signal.aborted, false);
    await assert.rejects(c.read('inbox.list'), /closed/);
  }
});
test('a response arriving after close cannot establish or revive a session', async () => {
  let release;
  const calls = [];
  const c = new NexusReadClient({ baseUrl: 'https://example.test', token: 'fixture-only', // noqa: literal-credential — isolated test fixture
    fetchImpl: (url, opts) => { calls.push(opts); return new Promise(resolve => { release = resolve; }); } });
  const pending = c.read('inbox.list'); await c.close();
  const late = response(1, tool({ result: { private: 'late content' } })); late.headers.set('mcp-session-id', 'late-session');
  release(late);
  await assert.rejects(pending, /closed/);
  await c.close(); assert.equal(calls.length, 1);
});
test('cleanup failures never expose credentials, response bodies or transport error messages', async () => {
  const original = console.warn, messages = []; console.warn = (...args) => messages.push(args.join(' '));
  try {
    const c = new NexusReadClient({ baseUrl: 'https://example.test', token: 'fixture-only', // noqa: literal-credential — isolated test fixture
      fetchImpl: async (_url, opts) => {
        if (opts.method === 'DELETE') throw new Error('private-transport-error');
        const r = response(1, tool({ result: {} })); r.headers.set('mcp-session-id', 'private-session-id'); return r;
      } });
    await c.read('inbox.list'); await c.close();
    assert.equal(messages.length, 1);
    assert.ok(!messages.join().includes('private-')); assert.ok(!messages.join().includes('fixture-only'));
  } finally { console.warn = original; }
});
