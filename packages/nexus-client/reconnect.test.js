import { test } from 'node:test';
import assert from 'node:assert/strict';
import { NexusReadClient } from './client.js';

function fixture({ changed = false, revisionChanged = false, denied = 0, expiresAgain = false } = {}) {
  let sessions = 0, expired = false;
  const calls = [];
  const client = new NexusReadClient({ baseUrl: 'https://example.test', token: 'fixture-only', // noqa: literal-credential — isolated test fixture
    fetchImpl: async (_url, opts) => {
      if (opts.method === 'DELETE') return new Response(null, { status: 204 });
      const body = JSON.parse(opts.body), session = opts.headers['Mcp-Session-Id'];
      calls.push({ method: body.method, tool: body.params.name, session });
      if (expired && session === 's1') return new Response(null, { status: denied || 404 });
      if (body.method === 'notifications/initialized') return new Response(null, { status: 202 });
      let result;
      if (body.method === 'initialize') { sessions++; result = { protocolVersion: '2025-03-26' }; }
      else if (body.params.name === 'nexus_self') result = { structuredContent: { result: {
        principal: changed && sessions > 1 ? 'human:other' : 'human:one', mandate_revision: revisionChanged && sessions > 1 ? 'r2' : 'r1' } } };
      else {
        if (sessions > 1 && expiresAgain) return new Response(null, { status: 404 });
        result = { structuredContent: { result: { status: 'ok', result: { messages: ['fresh'] } } } };
      }
      return new Response(JSON.stringify({ jsonrpc: '2.0', id: body.id, result }),
        { headers: { 'content-type': 'application/json', 'mcp-session-id': 's' + sessions } });
    } });
  return { client, calls, expire: () => { expired = true; }, sessions: () => sessions };
}
test('concurrent expired-session reads share one handshake and resync under the verified identity', async () => {
  const f = fixture(); await f.client.connect(); f.expire();
  const result = await Promise.all([f.client.read('inbox.list'), f.client.read('room.list')]);
  assert.deepEqual(result, [{ messages: ['fresh'] }, { messages: ['fresh'] }]);
  assert.equal(f.sessions(), 2);
  assert.equal(f.calls.filter(c => c.tool === 'nexus_self' && c.session === 's2').length, 1);
  const init = f.calls.filter(c => c.method === 'initialize');
  assert.ok(init.every(c => c.session === undefined));
  await f.client.close();
});
test('a different identity during recovery closes the client before any data replay', async () => {
  const f = fixture({ changed: true }); await f.client.connect(); f.expire();
  await assert.rejects(f.client.read('inbox.list'), /authority changed/i);
  assert.equal(f.calls.filter(c => c.tool === 'nexus_read' && c.session === 's2').length, 0);
  await assert.rejects(f.client.read('room.list'), /closed/i);
});
test('permission failures never initialize a replacement session', async () => {
  for (const denied of [401, 403]) {
    const f = fixture({ denied }); await f.client.connect(); f.expire();
    await assert.rejects(f.client.read('inbox.list'), /authorised/);
    assert.equal(f.sessions(), 1); await f.client.close();
  }
});
test('a replacement session that also expires is not retried indefinitely', async () => {
  const f = fixture({ expiresAgain: true }); await f.client.connect(); f.expire();
  await assert.rejects(f.client.read('inbox.list'), /404/);
  assert.equal(f.sessions(), 2); await f.client.close();
});

test('changed mandate revision also prevents replay', async () => {
  const f = fixture({ revisionChanged: true }); await f.client.connect(); f.expire();
  await assert.rejects(f.client.read('inbox.list'), /authority changed/i);
  assert.equal(f.calls.filter(c => c.tool === 'nexus_read' && c.session === 's2').length, 0);
});

test('closing during a replacement handshake prevents replay or revival', async () => {
  let initializes = 0, release, reads = 0;
  const client = new NexusReadClient({ baseUrl: 'https://example.test', token: 'fixture-only', // noqa: literal-credential — isolated test fixture
    fetchImpl: async (_url, opts) => {
      if (opts.method === 'DELETE') return new Response(null, { status: 204 });
      const body = JSON.parse(opts.body);
      if (body.method === 'initialize') {
        initializes++;
        if (initializes === 2) await new Promise(resolve => { release = resolve; });
      }
      if (body.method === 'notifications/initialized') return new Response(null, { status: 202 });
      if (body.params.name === 'nexus_read') { reads++; return new Response(null, { status: 404 }); }
      const result = body.method === 'initialize' ? { protocolVersion: '2025-03-26' }
        : { structuredContent: { result: { principal: 'human:one' } } };
      return new Response(JSON.stringify({ id: body.id, result }), { headers: { 'mcp-session-id': 's' + initializes } });
    } });
  await client.connect(); const pending = client.read('inbox.list');
  for (let i = 0; i < 20 && !release; i++) await new Promise(resolve => setImmediate(resolve));
  assert.ok(release); await client.close(); release();
  await assert.rejects(pending, /closed/i);
  assert.equal(reads, 1); await assert.rejects(client.read('room.list'), /closed/i);
});
