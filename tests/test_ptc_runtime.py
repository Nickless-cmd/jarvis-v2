"""PT-001/PT-002: indhegnet TypeScript-runtime og ``run_code``."""
from __future__ import annotations

import os
import socket
import time
from pathlib import Path

import pytest

from core.services import ptc_runtime
from core.services.ptc_runtime import Limits, run_typescript

KEYS = {"status", "stdout", "stderr", "exit_code", "duration_ms", "truncated"}


def _processes_with(marker: str) -> list[int]:
    found = []
    for entry in Path("/proc").iterdir():
        if entry.name.isdigit():
            try:
                if marker.encode() in (entry / "cmdline").read_bytes():
                    found.append(int(entry.name))
            except OSError:
                pass
    return found


def _run(code: str, **limits) -> dict:
    result = run_typescript(code, limits=Limits(**limits))
    assert set(result) == KEYS
    return result


def test_typescript_runs():
    result = _run("const n: number = await Promise.resolve(41); console.log(n + 1)")
    assert (result["status"], result["stdout"], result["exit_code"]) == ("ok", "42\n", 0)
    assert result["truncated"] is False


def test_exit_code_and_errors_propagate():
    result = _run("process.exit(7)")
    assert (result["status"], result["exit_code"]) == ("error", 7)
    thrown = _run("throw new Error('bang')")
    assert thrown["status"] == "error" and thrown["exit_code"] != 0
    assert "bang" in thrown["stderr"]


def test_timeout_kills_process_and_descendants(monkeypatch):
    # Positiv kontrol: tillad child_process, så der FINDES et barnebarn at dræbe.
    monkeypatch.setattr(ptc_runtime, "_PERMISSION_FLAGS", ())
    marker = f"ptc-marker-{os.getpid()}-{time.monotonic_ns()}"
    code = f"""
    import {{ spawn }} from "node:child_process";
    spawn("/runtime/node", ["-e", "setInterval(()=>{{}},1000)", "{marker}"],
          {{ detached: true, stdio: "ignore" }}).on("spawn", () => console.log("spawned"));
    for (;;) await new Promise(r => setTimeout(r, 100));
    """
    started = time.monotonic()
    result = _run(code, timeout_s=2.0)
    assert (result["status"], result["exit_code"]) == ("timeout", None)
    assert "spawned" in result["stdout"]
    assert time.monotonic() - started < 5
    time.sleep(0.2)
    assert _processes_with(marker) == []


def test_busy_loop_times_out():
    assert _run("for (;;) {}", timeout_s=1.0)["status"] == "timeout"


def test_large_output_is_truncated_not_discarded():
    result = _run(
        "process.stdout.write('A' + 'x'.repeat(5_000_000) + 'Z'); process.stderr.write('e'.repeat(50_000))",
        max_stdout_bytes=1000, max_stderr_bytes=500,
    )
    assert result["status"] == "ok" and result["truncated"] is True
    assert result["stdout"].startswith("Axxx") and result["stdout"].endswith("xxxZ")
    assert "afkortet" in result["stdout"]
    assert len(result["stdout"]) < 1100 and len(result["stderr"]) < 600


@pytest.mark.parametrize("attribute,status", [
    ("NODE_PATH", "error"), ("BWRAP_PATH", "denied"), ("PRLIMIT_PATH", "denied"),
])
def test_missing_binary_fails_closed(monkeypatch, attribute, status):
    monkeypatch.setattr(ptc_runtime, attribute, "/nonexistent/binary")
    result = _run("console.log(1)")
    assert result["status"] == status and result["stderr"]
    assert result["stdout"] == "" and result["exit_code"] is None


def test_node_that_does_nothing_is_not_success(monkeypatch):
    monkeypatch.setattr(ptc_runtime, "NODE_PATH", "/usr/bin/true")
    result = _run("console.log(1)")
    assert result["status"] == "error" and "startede ikke" in result["stderr"]


def test_environment_is_not_inherited(monkeypatch):
    monkeypatch.setenv("PTC_SECRET", "hemmelig")
    result = _run("console.log(JSON.stringify(Object.keys(process.env)))")
    assert "PTC_SECRET" not in result["stdout"]
    assert result["stdout"].strip() in ('[]', '["PWD"]')


def test_host_files_are_invisible_even_without_node_permissions(monkeypatch, tmp_path):
    monkeypatch.setattr(ptc_runtime, "_PERMISSION_FLAGS", ())
    secret = tmp_path / "secret"
    secret.write_text("x")
    code = f"""
    import {{ existsSync, writeFileSync }} from "node:fs";
    console.log([{str(secret)!r}, {str(Path.home())!r}, "/etc/passwd", "/sandbox/main.mts"].map(p => existsSync(p)).join());
    try {{ writeFileSync("/sandbox/x", "x"); console.log("wrote"); }} catch (e) {{ console.log(e.code); }}
    """
    assert _run(code)["stdout"] == "false,false,false,true\nEROFS\n"


def test_network_is_unreachable(monkeypatch):
    monkeypatch.setattr(ptc_runtime, "_PERMISSION_FLAGS", ())
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        port = server.getsockname()[1]
        socket.create_connection(("127.0.0.1", port), timeout=1).close()  # positiv kontrol
        code = f"""
        import net from "node:net";
        net.connect({port}, "127.0.0.1").on("connect", () => {{ console.log("connected"); process.exit(0); }})
          .on("error", (e) => console.log(e.code));
        """
        assert _run(code)["stdout"] == "ECONNREFUSED\n"


@pytest.mark.parametrize("code", [
    'import { execSync } from "node:child_process"; execSync("true")',
    'import { Worker } from "node:worker_threads"; new Worker("1", { eval: true })',
    'const fs = await import("node:fs"); fs.readFileSync("/proc/self/status")',
])
def test_node_permission_model_denies(code):
    result = _run(code)
    assert result["status"] == "error" and "ERR_ACCESS_DENIED" in result["stderr"]


def test_memory_outside_v8_heap_is_bounded():
    code = "const keep = []; for (let i = 0; i < 64; i++) keep.push(Buffer.alloc(32 * 1024 * 1024, 1)); console.log('2GB')"
    result = _run(code)
    assert result["status"] == "error" and "2GB" not in result["stdout"]


def test_only_the_sized_tmp_is_writable(monkeypatch):
    monkeypatch.setattr(ptc_runtime, "_PERMISSION_FLAGS", ())
    code = """
    import { writeFileSync } from "node:fs";
    for (const p of ["/tmp/a", "/dev/shm/a", "/dev/a", "/a"]) {
      try { writeFileSync(p, "x"); console.log("ok"); } catch (e) { console.log(e.code); }
    }
    writeFileSync("/dev/null", "x");
    """
    result = _run(code)
    assert (result["status"], result["stdout"]) == ("ok", "ok\nEROFS\nEROFS\nEROFS\n")
