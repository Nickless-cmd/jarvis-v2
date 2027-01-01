"""PT-002/PT-004: indhegnet kørsel af ét TypeScript-program (programmatic tool calling).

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

## Værktøjsbindinger

Uden ``dispatch`` kalder programmet intet — det er den oprindelige overflade.
Med ``dispatch`` åbnes en returkanal (fd 4), og programmet får ét globalt
objekt med de navne kalderen autoriserede. Programmet kan kun *bede* om et
kald; værten afgør om det må ske. Se ``ptc_bridge`` for protokollen.

Modulet ejer hverken loop, run-identitet eller budget (MN-001). Det kalder
aldrig et værktøj selv: ``dispatch`` er ejerens callback, og den håndhæver
scope, mandat, budget, cancellation og mutationsbarrierer.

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
from typing import Any, Callable, Sequence

from core.services import ptc_bridge

NODE_PATH = "/usr/bin/node"
BWRAP_PATH = "/usr/bin/bwrap"
PRLIMIT_PATH = "/usr/bin/prlimit"

#: Loft uanset hvad kalderen beder om.
MAX_TIMEOUT_S = 120.0
MAX_CODE_BYTES = 256 * 1024
#: Loft over hvor mange navne der må eksponeres som bindinger.
MAX_BINDINGS = 512

#: Node 22. Intet ``--allow-*`` ud over læsning af kaldets egen mappe.
_PERMISSION_FLAGS = ("--experimental-permission", "--allow-fs-read=/sandbox/*")

_BRIDGE_HELPERS = """\
const __pending = new Map();
let __seq = 0;
let __rx = { data: Buffer.alloc(0), pos: 0 };
//: Loft over én uafsluttet ramme fra vaerten — samme stoerrelsesorden som
//: vaertens eget svar-loft. Uden det voksede en frame uden newline ubegraenset.
const __MAX_RX_BYTES = 8 * 1024 * 1024;

const __failAll = (message) => {
  for (const slot of __pending.values()) slot.reject(new Error(message));
  __pending.clear();
};

const __drain = () => {
  for (;;) {
    const idx = __rx.data.indexOf(10, __rx.pos);
    if (idx < 0) return;
    const line = __rx.data.subarray(__rx.pos, idx).toString("utf8");
    __rx.pos = idx + 1;
    if (!line.length) continue;
    let frame;
    try { frame = JSON.parse(line); } catch (e) { continue; }
    if (!frame || typeof frame.reply !== "number") continue;
    const slot = __pending.get(frame.reply);
    if (slot === undefined) continue;
    __pending.delete(frame.reply);
    if (frame.ok) slot.resolve(frame.value);
    else slot.reject(new Error(typeof frame.error === "string" ? frame.error : "kaldet blev afvist"));
    if (__pending.size === 0) __poll.unref();
  }
};

// Svar-kanalen er sat i O_NONBLOCK af vaerten FOER spawn, saa readSync kaster
// EAGAIN i stedet for at blokere. Det er dét der goer at programmet kan afvente
// flere svar samtidigt: en blokerende laesning ville serialisere dem, og
// Promise.all ville vaere syntaks uden virkning.
const __pump = () => {
  for (;;) {
    const chunk = Buffer.alloc(65536);
    let n;
    try { n = readSync(__in, chunk, 0, chunk.length, null); }
    catch (e) {
      if (e && (e.code === "EAGAIN" || e.code === "EWOULDBLOCK")) return;
      __failAll("vaerktoejsbroen fejlede: " + (e && e.message ? e.message : "ukendt"));
      return;
    }
    if (typeof n !== "number") return;
    if (n <= 0) { __failAll("vaerktoejsbroen blev lukket"); return; }
    __rx.data = Buffer.concat([__rx.data.subarray(__rx.pos), chunk.subarray(0, n)]);
    __rx.pos = 0;
    // En frame der aldrig faar sin newline voksede foer ubegraenset. Loftet er
    // den samme stoerrelse som værten selv accepterer i ét svar.
    if (__rx.data.length > __MAX_RX_BYTES) {
      __failAll("vaerktoejsbroen sendte mere end " + __MAX_RX_BYTES + " bytes uden en afsluttet ramme");
      return;
    }
    __drain();
  }
};

// Timeren er unref'd naar intet venter, saa node afslutter af sig selv; den
// ref'es kun mens programmet faktisk afventer et svar.
const __poll = setInterval(__pump, 2);
__poll.unref();

const __call = (tool, args) => {
  const id = ++__seq;
  return new Promise((resolve, reject) => {
    // Argumenterne serialiseres FOER pladsen laegges i __pending: en cirkulaer
    // eller ikke-serialiserbar vaerdi kastede ellers efter pladsen fandtes, og
    // programmets promise ventede til timeout paa et svar der aldrig kom.
    let payload;
    try {
      payload = '{"call":' + id + ',"tool":' + JSON.stringify(tool)
        + ',"arguments":' + (JSON.stringify(args ?? {}) ?? "{}") + "}";
    } catch (e) {
      reject(new Error("argumenterne til '" + tool + "' kunne ikke serialiseres: "
                       + (e && e.message ? e.message : "ukendt")));
      return;
    }
    __pending.set(id, { resolve, reject });
    __poll.ref();
    try { send(payload); }
    catch (e) {
      __pending.delete(id);
      if (__pending.size === 0) __poll.unref();
      reject(new Error("kaldet til '" + tool + "' kunne ikke sendes: "
                       + (e && e.message ? e.message : "ukendt")));
    }
  });
};
// Only expose lines already returned by search. Keeping matches non-enumerable
// prevents inspect(result) from spending the output budget on the same text twice.
const __search = async (args) => {
  const result = await __call("search", args);
  if (result?.status === "ok" && !Object.hasOwn(result, "matches")
      && Number.isInteger(result.match_count) && typeof result.text === "string") {
    const lines = result.match_count === 0 ? [] : result.text.split("\\n");
    Object.defineProperty(result, "matches", {value: lines, enumerable: false});
  }
  return result;
};
const __tools = Object.create(null);
for (const name of __names) {
  __tools[name] = name === "search" ? __search : (args) => __call(name, args);
}
Object.defineProperty(globalThis, "tools", { value: __tools, enumerable: false });
"""


def _prelude(fd_out: int, fd_in: int | None = None,
             tools: Sequence[str] = ()) -> str:
    """Koden der kører før programmet, så programmets linjenumre bevares.

    ``ready``-rammen beviser at node faktisk startede: uden den er der ingen
    succes. Med ``fd_in`` tilføjes broen og det global objekt programmet ser.
    """
    head = (
        'import { writeSync, readSync } from "node:fs";\n'
        "const send = (frame) => {\n"
        "  const bytes = Buffer.from(frame + \"\\n\");\n"
        f"  for (let n = 0; n < bytes.length; ) n += writeSync({fd_out}, bytes, n);\n"
        "};\n"
        "send('{\"ready\":true}');\n"
        "Object.defineProperty(globalThis, \"inspect\", {\n"
        "  value: (value) => send('{\"value\":' + (JSON.stringify(value) ?? \"null\") + \"}\"),\n"
        "});\n"
    )
    if fd_in is None:
        return head
    return (
        head
        + f"const __in = {fd_in};\n"
        + "const __names = " + json.dumps(list(tools), ensure_ascii=False) + ";\n"
        + _BRIDGE_HELPERS
    )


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
    max_calls: int = ptc_bridge.MAX_CALLS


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
    #: Transportens facit. ``None`` når programmet ikke fik nogen bindinger.
    bridge: ptc_bridge.BridgeOutcome | None = None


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


def execute(
    code: str,
    *,
    limits: Limits | None = None,
    bindings: Sequence[str] | None = None,
    dispatch: Callable[[ptc_bridge.Call], ptc_bridge.DispatchResult] | None = None,
    er_afbrudt: Callable[[], bool] | None = None,
) -> Execution:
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

    names: tuple[str, ...] = ()
    if dispatch is not None:
        names = tuple(dict.fromkeys(str(n) for n in (bindings or ()) if str(n).strip()))
        if not names:
            return Execution(_result("denied", stderr="bindinger kræves når dispatch er sat"))
        if len(names) > MAX_BINDINGS:
            return Execution(_result("denied", stderr=f"flere end {MAX_BINDINGS} bindinger"))

    node = shutil.which(NODE_PATH)
    if node is None:
        return Execution(_result("error", stderr=f"node kan ikke startes: {NODE_PATH} findes ikke"))
    for tool in (BWRAP_PATH, PRLIMIT_PATH):
        if shutil.which(tool) is None:
            return Execution(_result("denied", stderr=f"isolation utilgængelig: {tool} findes ikke"))

    started = time.monotonic()
    try:
        with tempfile.TemporaryDirectory(prefix="ptc-") as workdir:
            return _execute_in(workdir, source, limits, timeout_s, os.path.realpath(node),
                               started, names, dispatch, er_afbrudt)
    except OSError as exc:  # sandkassen kunne ikke startes (bwrap/node/tmpdir); `execute` kaster ALDRIG — fejlen bæres i resultatet med sin aarsag
        return Execution(_result("error", stderr=f"runtime kunne ikke startes: {exc}", started=started))


def _execute_in(workdir: str, source: bytes, limits: Limits, timeout_s: float,
                node: str, started: float, names: Sequence[str],
                dispatch: Callable[[ptc_bridge.Call], ptc_bridge.DispatchResult] | None,
                er_afbrudt: Callable[[], bool] | None) -> Execution:
    bridged = dispatch is not None
    read_fd, write_fd = os.pipe()
    in_read_fd, in_write_fd = os.pipe() if bridged else (-1, -1)
    if bridged:
        # Barnet arver den samme open file description, saa flaget gaelder
        # ogsaa dets laesning af fd 4 — og skal derfor vaere sat FOER spawn.
        os.set_blocking(in_read_fd, False)
    proc = None
    try:
        Path(workdir, "main.mts").write_bytes(source)
        Path(workdir, "prelude.mjs").write_text(
            _prelude(write_fd, in_read_fd if bridged else None, names),
            encoding="utf-8",
        )
        pass_fds = (write_fd, in_read_fd) if bridged else (write_fd,)
        proc = subprocess.Popen(
            _argv(workdir, limits, timeout_s, node),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env={},
            pass_fds=pass_fds,
            start_new_session=True,  # egen procesgruppe
        )
        os.close(write_fd)
        write_fd = -1
        if bridged:
            os.close(in_read_fd)
            in_read_fd = -1
        out = _Capture(limits.max_stdout_bytes)
        err = _Capture(limits.max_stderr_bytes)
        # Kontrolkanalen beholder kun begyndelsen: halve rammer må ikke limes sammen.
        control = _Capture(limits.max_inspect_bytes, keep_tail=False)
        sinks = {proc.stdout.fileno(): out, proc.stderr.fileno(): err, read_fd: control}
        bridge_outcome = None
        try:
            if bridged:
                bridge_outcome = ptc_bridge.run_bridge(
                    proc, sinks,
                    control_fd=read_fd, in_fd=in_write_fd,
                    dispatch=dispatch, deadline=started + timeout_s,
                    er_afbrudt=er_afbrudt,
                )
                timed_out = bridge_outcome.timed_out
            else:
                timed_out = _pump(proc, sinks, started + timeout_s)
        finally:
            _kill_group(proc)
            proc.wait()
            proc.stdout.close()
            proc.stderr.close()
    finally:
        for fd in (read_fd, write_fd, in_read_fd, in_write_fd):
            if fd >= 0:
                try:
                    os.close(fd)
                except OSError:  # fd er allerede lukket i denne sti; at lukke igen er en no-op, ikke en fejl
                    pass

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
        bridge_outcome,
    )


def _bridged_pump(proc, sinks, in_fd: int, dispatch, deadline: float,
                  er_afbrudt) -> ptc_bridge.BridgeOutcome:
    """Transporten med svar-kanal. Adskilt så den uden-bro-sti er urørt."""
    control_sink = sinks[ptc_bridge.PROTOCOL_FD_OUT] if ptc_bridge.PROTOCOL_FD_OUT in sinks else None
    # Kontrolkanalen er den pipe vi selv oprettede; find den som den sink der er en _Capture
    # med keep_tail=False (samme objekt som `control` i `_execute_in`).
    targets: dict[int, Any] = {}
    for fd, sink in sinks.items():
        if sink is control_sink:
            continue
        targets[fd] = sink
    control_fd = next(fd for fd, sink in sinks.items() if sink is control_sink)
    return ptc_bridge.run_bridge(
        proc,
        {control_fd: bytearray(), **targets},
        in_fd,
        dispatch,
        deadline=deadline,
        er_afbrudt=er_afbrudt,
    )


def run_typescript(code: str, *, limits: Limits | None = None) -> dict:
    """Kun det kanoniske resultat."""
    return execute(code, limits=limits).result
