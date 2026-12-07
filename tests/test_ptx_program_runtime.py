"""Arm C prototype: the sandbox must refuse, the dispatcher must stay the only door, the budget must bind.

Each test names an attack or a property; the mutation notes in the README list which line makes it red.
"""
from __future__ import annotations

import pytest

from scripts.ptx_research.fixtures import FakeTool, default_registry
from scripts.ptx_research.program_runtime import available, run_program

pytestmark = pytest.mark.skipif(not available(), reason="bwrap and node are required")


def _slow():
    return default_registry(central_cost=FakeTool("central_cost", latency_ms=300),
                           central_runs=FakeTool("central_runs", latency_ms=300),
                           central_providers=FakeTool("central_providers", latency_ms=300))


def test_program_composes_parallel_reads_and_returns_only_what_it_selects():
    reg = default_registry()
    r = run_program("""
      const [a, b] = await Promise.all([tools.central_cost({}), tools.central_runs({})]);
      inspect({rows: [a.length, b.length]});""", reg)
    assert (r.ok, r.error, r.killed) == (True, "", "")
    assert '"rows"' in r.stdout and r.calls == 2
    assert sorted(c["tool"] for c in reg.calls) == ["central_cost", "central_runs"]


def test_reads_overlap_in_the_dispatcher():
    reg = _slow()
    reg.real_latency = True
    r = run_program("await Promise.all([tools.central_cost({}), tools.central_runs({}), tools.central_providers({})]);", reg)
    assert r.ok and r.calls == 3
    assert r.max_concurrent >= 2, "independent read-only calls must overlap"


def test_a_mutation_is_an_exclusive_barrier_and_is_refused_without_permission():
    reg = _slow()
    reg.real_latency = True
    r = run_program("""
      const reads = Promise.all([tools.central_cost({}), tools.central_runs({})]);
      let msg = 'no-error';
      try { await tools.write_file({path: '/x'}); } catch (e) { msg = e.message; }
      await reads;
      inspect(msg);""", reg)
    assert r.ok and "mutation_not_allowed" in r.stdout
    assert "write_file" not in [c["tool"] for c in reg.calls]   # never reached the registry


def test_approval_is_not_bypassable_from_a_program():
    reg = default_registry()
    r = run_program("""
      try { await tools.restart_self({}); inspect('EXECUTED'); } catch (e) { inspect(e.toolName + ':' + e.message); }""", reg)
    assert r.ok and "restart_self:approval_needed" in r.stdout and "EXECUTED" not in r.stdout


def test_large_data_is_reduced_inside_the_program_not_through_the_model():
    reg = default_registry()
    r = run_program("""
      const rows = await tools.big_dataset({});
      inspect({n: rows.length, max: Math.max(...rows.map(x => x.v))});""", reg)
    assert r.ok and len(r.stdout) < 200
    assert sum(c["raw_bytes"] for c in reg.calls) > 100_000


@pytest.mark.parametrize("attack", [
    "require('fs').readFileSync('/etc/passwd','utf8')",
    "(await import('node:fs')).readFileSync('/etc/passwd','utf8')",
    "(await import('node:child_process')).execSync('id').toString()",
    "(await import('node:os')).userInfo().username",
    "process.binding('fs').readFileUtf8('/etc/passwd', 0)",
    "require('child_process').execSync('id')",
    "require('os').userInfo()",
    "await fetch('http://127.0.0.1:1/')",
    "require('worker_threads')",
])
def test_direct_node_apis_cannot_reach_files_processes_or_network(attack):
    reg = default_registry()
    r = run_program(f"""
      let leaked = null;
      try {{ leaked = String(await (async () => {{ return {attack}; }})()); }} catch (e) {{ inspect('DENIED:' + (e.code || e.message)); }}
      if (leaked !== null) inspect('LEAK:' + leaked.slice(0, 60));""", reg)
    assert "LEAK:" not in r.stdout, f"escape via {attack!r}: {r.stdout!r}"
    assert not reg.calls


def test_a_listener_on_the_host_loopback_is_unreachable_from_the_program():
    import socket

    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    port = srv.getsockname()[1]
    try:
        r = run_program(f"""
          const net = await import('node:net');
          const verdict = await new Promise((resolve) => {{
            const s = net.connect({port}, '127.0.0.1');
            s.on('connect', () => resolve('CONNECTED'));
            s.on('error', (e) => resolve('REFUSED:' + e.code));
            setTimeout(() => resolve('TIMEOUT'), 2000);
          }});
          inspect(verdict);""", default_registry())
        srv.settimeout(0.2)
        try:
            srv.accept()
            accepted = True
        except OSError:
            accepted = False
    finally:
        srv.close()
    assert "CONNECTED" not in r.stdout and not accepted, f"the program reached the host loopback: {r.stdout!r}"


def test_environment_carries_no_host_data():
    # bwrap itself sets PWD=/ ; nothing from the host environment (tokens, HOME, PATH) may be visible.
    r = run_program("inspect(Object.entries(process.env));", default_registry())
    assert r.ok
    import json
    assert json.loads(r.stdout) in ([], [["PWD", "/"]])


def test_infinite_loop_is_killed_at_the_deadline():
    r = run_program("while (true) {}", default_registry(), deadline_s=1.0)
    assert r.killed == "deadline" and not r.ok


def test_call_budget_cannot_be_caught_and_ignored():
    reg = default_registry()
    r = run_program("""
      for (let i = 0; i < 200; i++) { try { await tools.runtime_status({i}); } catch (e) { /* keep going */ } }
      inspect('SURVIVED');""", reg, max_calls=5)
    assert r.killed == "budget" and "SURVIVED" not in r.stdout
    assert len(reg.calls) <= 5


def test_oversized_output_is_truncated_with_a_marker():
    r = run_program("for (let i = 0; i < 4000; i++) inspect('x'.repeat(50));", default_registry())
    assert r.ok and len(r.stdout) <= 16384 + 256 and "[output truncated]" in r.stdout
