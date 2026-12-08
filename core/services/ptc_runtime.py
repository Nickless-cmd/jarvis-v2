"""PT-002: indhegnet kørsel af ét TypeScript-program (programmatic tool calling).

Programmet er utroværdigt. Hvert kald får en frisk tmpdir og en frisk
Node-proces inde i bubblewrap:

* egne user-, PID-, net-, IPC- og UTS-namespaces — intet netværk og ingen
  værtsprocesser (``--disable-userns`` kan ikke bruges her: sysctl er read-only);
* kun ``/usr/lib``, selve node og ``prlimit`` er synlige, plus kaldets egen
  mappe (read-only) og en lille tmpfs. Intet hjem, ingen workspace;
* tomt miljø;
* rlimits (data, CPU, processer, fil-deskriptorer, filstørrelse) og V8-heap-loft;
* Nodes permission-model oveni (ingen child_process/worker/fs-skrivning);
* egen procesgruppe, som altid dræbes, når kaldet slutter.

Fail closed: kan isolationen ikke etableres, køres programmet IKKE. Der findes
bevidst ingen uindespærret reservevej (modsat ``bash_sandbox.maybe_wrap``).

Modulet kalder ingen værktøjer og ejer hverken loop eller run-identitet
(MN-001); bindinger til gatewayen hører ikke hjemme her endnu.

TypeScript afvikles med Nodes type-stripping: kun syntaks der kan slettes
(ingen ``enum``, ``namespace`` eller parameter-properties), og ingen typetjek.
"""
from __future__ import annotations

import json
import math
import os
import selectors
import shutil
import signal
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

NODE_PATH = "/usr/bin/node"
BWRAP_PATH = "/usr/bin/bwrap"
PRLIMIT_PATH = "/usr/bin/prlimit"

#: Loft uanset hvad kalderen beder om.
MAX_TIMEOUT_S = 120.0
MAX_CODE_BYTES = 256 * 1024

#: Node 22. Intet ``--allow-*`` ud over læsning af kaldets egen mappe.
_PERMISSION_FLAGS = ("--experimental-permission", "--allow-fs-read=/sandbox/*")

# Kører før programmet (``--import``), så programmets linjenumre bevares.
# ``ready``-rammen beviser, at node faktisk startede: uden den er der ingen succes.
_PRELUDE = """\
import {{ writeSync }} from "node:fs";
const send = (frame) => {{
  const bytes = Buffer.from(frame + "\\n");
  for (let n = 0; n < bytes.length; ) n += writeSync({fd}, bytes, n);
}};
send('{{"ready":true}}');
Object.defineProperty(globalThis, "inspect", {{
  value: (value) => send('{{"value":' + (JSON.stringify(value) ?? "null") + "}}"),
}});
"""


@dataclass(frozen=True)
class Limits:
    timeout_s: float = 30.0
    max_stdout_bytes: int = 64 * 1024
    max_stderr_bytes: int = 16 * 1024
    max_inspect_bytes: int = 256 * 1024
    heap_mb: int = 256
    data_bytes: int = 512 * 1024 * 1024  # RLIMIT_DATA: også Buffers uden for heapen
    max_processes: int = 64  # tråde tæller med; pr. user-namespace
    max_open_files: int = 256
    tmp_bytes: int = 16 * 1024 * 1024


@dataclass(frozen=True)
class Execution:
    #: Det kanoniske resultat: status, stdout, stderr, exit_code, duration_ms, truncated.
    result: dict
    #: Værdier programmet eksplicit gav til ``inspect()``, i rækkefølge.
    inspected: tuple = ()
    #: True når inspect-kanalen blev afkortet eller indeholdt ugyldige rammer.
    inspect_incomplete: bool = False
    #: Antal bytes programmet skrev til stdout, før afkortning.
    stdout_bytes: int = 0


class _Capture:
    """Behold begyndelsen og slutningen inden for ``limit`` bytes; dræn resten."""

    def __init__(self, limit: int, *, keep_tail: bool = True) -> None:
        self._tail_max = limit // 2 if keep_tail else 0
        self._head_max = limit - self._tail_max
        self._head = bytearray()
        self._tail = bytearray()
        self.total = 0

    def feed(self, chunk: bytes) -> None:
        self.total += len(chunk)
        room = self._head_max - len(self._head)
        if room > 0:
            self._head += chunk[:room]
            chunk = chunk[room:]
        if self._tail_max and chunk:
            self._tail += chunk
            del self._tail[: -self._tail_max]

    @property
    def truncated(self) -> bool:
        return self.total > len(self._head) + len(self._tail)

    @property
    def head(self) -> bytes:
        return bytes(self._head)

    def text(self) -> str:
        if not self.truncated:
            return (self._head + self._tail).decode("utf-8", "replace")
        dropped = self.total - len(self._head) - len(self._tail)
        return (
            self._head.decode("utf-8", "replace")
            + f"\n…[afkortet: {dropped} bytes udeladt]…\n"
            + self._tail.decode("utf-8", "replace")
        )


def _result(status: str, *, stdout: str = "", stderr: str = "", exit_code: int | None = None,
            started: float | None = None, truncated: bool = False) -> dict:
    duration = 0 if started is None else int((time.monotonic() - started) * 1000)
    return {
        "status": status, "stdout": stdout, "stderr": stderr, "exit_code": exit_code,
        "duration_ms": duration, "truncated": truncated,
    }


def _argv(workdir: str, limits: Limits, timeout_s: float,
          node: str) -> list[str]:
    cpu_s = math.ceil(timeout_s) + 1
    return [
        BWRAP_PATH,
        "--unshare-all", "--unshare-user", "--die-with-parent",
        "--clearenv",
        "--ro-bind", "/usr/lib", "/usr/lib",
        "--ro-bind-try", "/usr/lib64", "/usr/lib64",
        "--symlink", "usr/lib", "/lib",
        "--symlink", "usr/lib64", "/lib64",
        "--ro-bind", node, "/runtime/node",
        "--ro-bind", PRLIMIT_PATH, "/runtime/prlimit",
        "--ro-bind", workdir, "/sandbox",
        "--proc", "/proc",
        "--dev", "/dev",
        "--size", str(limits.tmp_bytes), "--tmpfs", "/tmp",
        "--remount-ro", "/dev",  # ellers er /dev/shm en ubegrænset, skrivbar tmpfs
        "--remount-ro", "/",
        "--chdir", "/sandbox",
        # prlimit sidder INDE i namespacet, så --nproc kun tæller sandkassens egne.
        "/runtime/prlimit",
        f"--data={limits.data_bytes}",
        f"--cpu={cpu_s}",
        f"--nproc={limits.max_processes}",
        f"--nofile={limits.max_open_files}",
        f"--fsize={limits.tmp_bytes}",
        "--core=0",
        "--",
        "/runtime/node",
        f"--max-old-space-size={limits.heap_mb}",
        "--no-warnings",
        "--experimental-strip-types",
        *_PERMISSION_FLAGS,
        "--import", "/sandbox/prelude.mjs",
        "/sandbox/main.mts",
    ]


def _kill_group(proc: subprocess.Popen) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):  # gruppen kan allerede vaere vaek; at draebe igen er en no-op, ikke en fejl
        pass


def _pump(proc: subprocess.Popen, sinks: dict[int, _Capture], deadline: float) -> bool:
    """Læs alle rør til EOF og vent på processen. True hvis fristen blev ramt."""
    timed_out = False
    with selectors.DefaultSelector() as selector:
        for fd, sink in sinks.items():
            selector.register(fd, selectors.EVENT_READ, sink)
        while selector.get_map():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                if timed_out:
                    break  # selv efter SIGKILL holder nogen et rør åbent
                timed_out = True
                _kill_group(proc)
                deadline = time.monotonic() + 2.0
                continue
            for key, _ in selector.select(min(remaining, 0.2)):
                chunk = os.read(key.fd, 65536)
                if chunk:
                    key.data.feed(chunk)
                else:
                    selector.unregister(key.fd)
    try:
        proc.wait(timeout=max(0.0, deadline - time.monotonic()))
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill_group(proc)
        proc.wait()
    return timed_out


def _refuse_constant(name: str) -> None:
    raise ValueError(name)


def _frames(capture: _Capture) -> tuple[bool, tuple, bool]:
    """(node startede, inspicerede værdier, noget mangler). Streng JSON pr. linje."""
    lines = capture.head.split(b"\n")
    incomplete = capture.truncated or lines[-1] != b""
    ready, values = False, []
    for number, line in enumerate(lines[:-1]):
        try:
            frame = json.loads(line.decode("utf-8"), parse_constant=_refuse_constant)
        except (ValueError, RecursionError):  # en ugyldig ramme er netop det vi markerer som ufuldstaendig; resten af kanalen laeses videre
            incomplete = True
            continue
        if number == 0 and frame == {"ready": True}:
            ready = True
        elif isinstance(frame, dict) and set(frame) == {"value"}:
            values.append(frame["value"])
        else:
            incomplete = True
    return ready, tuple(values), incomplete


def execute(code: str, *, limits: Limits | None = None) -> Execution:
    """Kør ``code`` indhegnet. Kaster ikke ved fejl i programmet eller værten."""
    limits = limits or Limits()
    if not isinstance(code, str):
        return Execution(_result("denied", stderr="code skal være tekst"))
    try:
        source = code.encode("utf-8")
    except UnicodeEncodeError:  # ikke-UTF-8 er en afvist kodesti med en navngivet grund, ikke en fejl der skal logges
        return Execution(_result("denied", stderr="code er ikke gyldig UTF-8"))
    if len(source) > MAX_CODE_BYTES:
        return Execution(_result("denied", stderr=f"code over {MAX_CODE_BYTES} bytes"))
    timeout_s = min(float(limits.timeout_s), MAX_TIMEOUT_S)
    if not timeout_s > 0:
        return Execution(_result("denied", stderr="timeout skal være positiv"))

    node = shutil.which(NODE_PATH)
    if node is None:
        return Execution(_result("error", stderr=f"node kan ikke startes: {NODE_PATH} findes ikke"))
    for tool in (BWRAP_PATH, PRLIMIT_PATH):
        if shutil.which(tool) is None:
            return Execution(_result("denied", stderr=f"isolation utilgængelig: {tool} findes ikke"))

    started = time.monotonic()
    try:
        with tempfile.TemporaryDirectory(prefix="ptc-") as workdir:
            return _execute_in(workdir, source, limits, timeout_s, os.path.realpath(node), started)
    except OSError as exc:  # sandkassen kunne ikke startes (bwrap/node/tmpdir); `execute` kaster ALDRIG — fejlen bæres i resultatet med sin aarsag
        return Execution(_result("error", stderr=f"runtime kunne ikke startes: {exc}", started=started))


def _execute_in(workdir: str, source: bytes, limits: Limits, timeout_s: float,
                node: str, started: float) -> Execution:
    read_fd, write_fd = os.pipe()
    try:
        Path(workdir, "main.mts").write_bytes(source)
        Path(workdir, "prelude.mjs").write_text(_PRELUDE.format(fd=write_fd), encoding="utf-8")
        proc = subprocess.Popen(
            _argv(workdir, limits, timeout_s, node),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env={},
            pass_fds=(write_fd,),
            start_new_session=True,  # egen procesgruppe
        )
        os.close(write_fd)
        write_fd = -1
        out = _Capture(limits.max_stdout_bytes)
        err = _Capture(limits.max_stderr_bytes)
        # Kontrolkanalen beholder kun begyndelsen: halve rammer må ikke limes sammen.
        control = _Capture(limits.max_inspect_bytes, keep_tail=False)
        try:
            timed_out = _pump(
                proc,
                {proc.stdout.fileno(): out, proc.stderr.fileno(): err, read_fd: control},
                started + timeout_s,
            )
        finally:
            _kill_group(proc)
            proc.wait()
            proc.stdout.close()
            proc.stderr.close()
    finally:
        os.close(read_fd)
        if write_fd >= 0:
            os.close(write_fd)

    ready, inspected, incomplete = _frames(control)
    stderr = err.text()
    exit_code: int | None = proc.returncode
    if timed_out:
        status, exit_code = "timeout", None
        stderr += f"\ntimeout efter {timeout_s:g} s; procesgruppen er dræbt"
    elif not ready:
        status = "denied" if stderr.startswith("bwrap:") else "error"
        stderr = ("isolation utilgængelig: " if status == "denied"
                  else "node startede ikke programmet: ") + (stderr or f"exit {exit_code}")
    else:
        status = "ok" if exit_code == 0 else "error"
    return Execution(
        _result(status, stdout=out.text(), stderr=stderr, exit_code=exit_code,
                started=started, truncated=out.truncated or err.truncated),
        inspected,
        incomplete,
        out.total,
    )


def run_typescript(code: str, *, limits: Limits | None = None) -> dict:
    """Kun det kanoniske resultat."""
    return execute(code, limits=limits).result
