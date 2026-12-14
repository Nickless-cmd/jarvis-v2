import assert from 'node:assert/strict';
import { Context } from '@deepseek-ai/cordis';
import { PtcToolRegistry } from '@deepseek-ai/dsh-tool-registry-ptc';
import Tools, { defineTool } from '@deepseek-ai/dsh-tools';
import { NativeToolRegistry } from '@deepseek-ai/dsh-tools/pipeline';
import SystemPrompt from '@deepseek-ai/dsh-system-prompt';
import PersistedSessionDataService from '@deepseek-ai/dsh-session-data-persisted';
import { createRequire } from 'node:module';
const require = createRequire(process.cwd() + '/probe.cjs');
const runtimeRoot = '/home/bs/refs/deepseek-harness/packages/ptc-runtime/ptc-runtime-node/';
const runtimeRequire = createRequire(runtimeRoot + 'package.json');
const ctx = new Context();
try {
  await ctx.plugin(PersistedSessionDataService);
  for (const name of ['session-projection', 'fs-local', 'subprocess-local', 'sandbox-local']) {
    const plugin = await import(runtimeRequire.resolve('@deepseek-ai/dsh-' + name));
    await ctx.plugin(plugin.default, {});
  }
  await ctx.plugin(SystemPrompt);
  await ctx.plugin(Tools);
  const {default: Policy} = await import(runtimeRequire.resolve('@deepseek-ai/dsh-sandbox-policy'));
  const {NodePtcRuntime} = await import(runtimeRequire.resolve('@deepseek-ai/dsh-ptc-runtime-node'));
  await ctx.plugin(Policy, {mode: 'read-only'});
  await ctx.plugin(NodePtcRuntime, {executionMode: 'per-call', timeoutMs: 10000});
  const registry = new PtcToolRegistry(ctx, {name: 'run_code', runtime: ctx.ptcRuntime});
  const releaseNative = ctx.tools.setRoot(new NativeToolRegistry());
  let calls = 0;
  ctx.tools.register(defineTool({
    name: 'double', description: 'Double a synthetic number',
    parameters: {n: {type: 'number'}},
    output: {schema: {type: 'number'}, render: (_args, value) => [{type: 'text', text: String(value)}]},
    async execute({n}) { calls++; return n * 2; },
  }));
  const runtimeOnlyExposed = ctx.tools.getAll().map(t => t.name);
  assert.deepEqual(runtimeOnlyExposed, ['double']);
  releaseNative();
  registry.mountRoot();
  const exposed = ctx.tools.getAll().map(t => t.name);
  assert.deepEqual(exposed, ['run_code']);
  assert.equal(ctx.tools.get('double'), undefined);
  const result = await registry.get('run_code').execute(
    {code: 'const answer: number = await tools.double({n: 21}); inspect(answer);', description: 'Offline registry smoke'},
    {name: 'run_code', callId: 'offline', rootCallId: 'offline', token: Symbol('offline'), signal: new AbortController().signal, deferContext() {}, concludeTurn() {}},
  );
  assert.equal(calls, 1);
  assert(result.logs.some(x => x.trim() === '42'));
  console.log(JSON.stringify({runtimeOnlyExposed, exposed, direct_binding_hidden: true, nested_calls: calls, result, inference_calls: 0, mode: 'actual Node runtime, deterministic program; not model benchmark'}));
} finally { await ctx.fiber.dispose(); }
