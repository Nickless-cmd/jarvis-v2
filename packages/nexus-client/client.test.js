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
