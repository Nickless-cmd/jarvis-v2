"""Arm C research prototype: a model-written JavaScript program calling SYNTHETIC read-only tools.

Isolation (defence in depth, none of it a claim of multi-tenant safety — see README section 6):
  * bwrap: all namespaces unshared (no network), read-only minimal root, nothing of the repo or $HOME mounted,
    a private tmpfs, die-with-parent;
  * node --permission: no filesystem, no child processes, no workers, no addons;
  * empty environment, address-space limit, wall-clock deadline, output cap;
  * tool calls cross a dedicated pipe pair and are dispatched ONLY through ``Registry.invoke`` (the same seam
    the declarative executor uses), so mutation and approval stay refused there. There is no second dispatch path.

Budget exhaustion kills the process: a program cannot ``catch`` its way past the limit (DSH does the same).
"""
from __future__ import annotations

import json
import os
import resource
import shutil
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from scripts.ptx_research.fixtures import READ, Registry

BOOTSTRAP = Path(__file__).with_name("bootstrap.js")
MAX_CALLS = 24
MAX_PARALLEL = 10
DEADLINE_S = 10.0
OUT_CAP = 16384
MEM_BYTES = 1 << 30


@dataclass
class ProgramResult:
    stdout: str
    ok: bool
    error: str = ""
    killed: str = ""           # "", "deadline", "budget", "protocol"
    calls: int = 0
    max_concurrent: int = 0
    stderr: str = ""
    sandbox: dict[str, Any] = field(default_factory=dict)


def available() -> bool:
    return shutil.which("bwrap") is not None and shutil.which("node") is not None


def _argv(fd_in: int, fd_out: int) -> list[str]:
    node = os.path.realpath(shutil.which("node") or "node")
    return ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
            "--ro-bind", "/usr", "/usr", "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
            "--symlink", "usr/bin", "/bin", "--tmpfs", "/tmp", "--dev", "/dev",
            "--ro-bind", str(BOOTSTRAP), "/sandbox/bootstrap.js",
            node, "--permission", "--allow-fs-read=/sandbox/bootstrap.js", "/sandbox/bootstrap.js", str(fd_in), str(fd_out)]


def run_program(code: str, registry: Registry, *, max_calls: int = MAX_CALLS, deadline_s: float = DEADLINE_S,
                allow_mutation: bool = False) -> ProgramResult:
    h2c_r, h2c_w = os.pipe()     # host -> child 
    c2h_r, c2h_w = os.pipe()     # child -> host 

    def preexec() -> None:
        resource.setrlimit(resource.RLIMIT_AS, (MEM_BYTES * 4, MEM_BYTES * 4))

    proc = subprocess.Popen(_argv(h2c_r, c2h_w), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            pass_fds=(h2c_r, c2h_w), preexec_fn=preexec, env={}, start_new_session=True)
    os.close(h2c_r)
    os.close(c2h_w)
    to_child = os.fdopen(h2c_w, "w", buffering=1)
    from_child = os.fdopen(c2h_r, "r")
    state = {"calls": 0, "inflight": 0, "max": 0, "killed": "", "done": None}
    lock = threading.Lock()
    exclusive = threading.RLock()   # a non-read call drains in-flight reads: they hold it shared via the counter
    cond = threading.Condition(lock)
    pool = ThreadPoolExecutor(max_workers=MAX_PARALLEL)

    def kill(why: str) -> None:
        state["killed"] = state["killed"] or why
        try:
            os.killpg(proc.pid, 9)
        except ProcessLookupError:  # the process already exited; killing it twice is not an error
            pass

    def reply(frame: dict[str, Any]) -> None:
        try:
            to_child.write(json.dumps(frame) + "\n")
        except (BrokenPipeError, ValueError):  # the child was killed (budget/deadline); a late reply has no reader
            pass

    def serve(frame: dict[str, Any]) -> None:
        tool = registry.tools.get(str(frame.get("tool")))
        safe = tool is not None and tool.effect == READ
        with cond:
            if safe:
                while exclusive_active[0]:
                    cond.wait()
            else:
                while exclusive_active[0] or state["inflight"] > 0:
                    cond.wait()
                exclusive_active[0] = True
            state["inflight"] += 1
            state["max"] = max(state["max"], state["inflight"])
        try:
            if tool is not None and tool.effect != READ and not allow_mutation and tool.effect != "approval":
                res: dict[str, Any] = {"status": "error", "error": "mutation_not_allowed"}
            else:
                res = registry.invoke(str(frame.get("tool")), frame.get("args") or {})
        finally:
            with cond:
                state["inflight"] -= 1
                if not safe:
                    exclusive_active[0] = False
                cond.notify_all()
        if res.get("status") == "ok":
            reply({"t": "result", "id": frame["id"], "result": res["data"]})
        else:
            reply({"t": "result", "id": frame["id"], "error": str(res.get("error") or res.get("status"))})

    exclusive_active = [False]

    def pump() -> None:
        for line in from_child:
            try:
                f = json.loads(line)
            except ValueError:
                kill("protocol")
                return
            if f.get("t") == "call":
                with lock:
                    state["calls"] += 1
                    over = state["calls"] > max_calls
                if over:
                    kill("budget")   # abort path: no reply, the program cannot catch and continue
                    return
                pool.submit(serve, f)
            elif f.get("t") == "done":
                state["done"] = f
                return
            else:
                kill("protocol")
                return

    reply({"t": "program", "code": code})
    t = threading.Thread(target=pump, daemon=True)
    t.start()
    timer = threading.Timer(deadline_s, kill, args=("deadline",))
    timer.start()
    try:
        out, err = proc.communicate(timeout=deadline_s + 2)
    except subprocess.TimeoutExpired:
        kill("deadline")
        out, err = proc.communicate()
    finally:
        timer.cancel()
        pool.shutdown(wait=True, cancel_futures=True)
        to_child.close()
        from_child.close()
    done = state["done"] or {}
    killed = state["killed"]
    # +256: headroom so the child's own truncation marker survives the host-side cap.
    return ProgramResult(
        stdout=out.decode(errors="replace")[:OUT_CAP + 256], ok=bool(done.get("ok")) and not killed,
        error=str(done.get("error") or ("" if not killed else f"killed:{killed}")), killed=killed,
        calls=state["calls"], max_concurrent=state["max"], stderr=err.decode(errors="replace")[:2000],
        sandbox={"bwrap": "unshare-all", "node": "--permission", "env": "empty", "memory_bytes": MEM_BYTES * 4,
                 "deadline_s": deadline_s, "max_calls": max_calls},
    )
