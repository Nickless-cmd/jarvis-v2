'use strict';
// Research prototype bootstrap (arm C). Runs INSIDE bwrap with `node --permission` (no fs, no child_process,
// no workers). Control channel: fds named in argv: argv[2] = host->child, argv[3] = child->host, newline-delimited JSON. stdout = the
// program's selected output (`inspect`) only. Never trusted: the host validates every frame.
const fs = require('fs');
const net = require('net');
const readline = require('readline');

const FD_IN = Number(process.argv[2]); const FD_OUT = Number(process.argv[3]);
const out = new net.Socket({ fd: FD_OUT, readable: false, writable: true });
const rl = readline.createInterface({ input: new net.Socket({ fd: FD_IN, readable: true, writable: false }) });
const pending = new Map();
let nextId = 0;
let program = null;
let started = false;

function send(frame) { out.write(JSON.stringify(frame) + '\n'); }

function call(tool, args) {
  const id = ++nextId;
  return new Promise((resolve, reject) => {
    pending.set(id, { resolve, reject, tool });
    send({ t: 'call', id, tool, args: args === undefined ? {} : args });
  });
}

const tools = new Proxy({}, { get: (_, tool) => (args) => call(String(tool), args) });
let outBytes = 0;
let truncated = false;
const OUT_CAP = 16384;
function inspect(...values) {
  for (const v of values) {
    if (truncated) return;
    const s = (typeof v === 'string' ? v : JSON.stringify(v, null, 1)) + '\n';
    if (outBytes + s.length > OUT_CAP) { truncated = true; process.stdout.write('[output truncated]\n'); return; }
    outBytes += s.length;
    process.stdout.write(s);
  }
}

class ToolCallError extends Error { constructor(tool, message) { super(message); this.toolName = tool; } }

rl.on('line', async (line) => {
  let f; try { f = JSON.parse(line); } catch { return; }
  if (f.t === 'program' && !started) {
    started = true;
    try {
      const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;
      await new AsyncFunction('tools', 'inspect', 'ToolCallError', f.code)(tools, inspect, ToolCallError);
      send({ t: 'done', ok: true });
    } catch (e) {
      send({ t: 'done', ok: false, error: String(e && e.message || e) });
    }
    process.exit(0);
  } else if (f.t === 'result') {
    const p = pending.get(f.id); if (!p) return;
    pending.delete(f.id);
    if (f.error) p.reject(new ToolCallError(p.tool, f.error)); else p.resolve(f.result);
  }
});
