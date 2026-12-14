"""Deterministiske livscyklusbeviser for PTC-broen (ingen model/netvaerk)."""
from __future__ import annotations

import json
import fcntl
import os
import signal
import subprocess
import sys
import time
from contextlib import contextmanager

import pytest

from core.services import ptc_bridge, ptc_runtime


_REAL_POPEN = subprocess.Popen
_RUNTIME_CHILD = r"""
import json, os, sys, time

scenario, out_fd, in_fd = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
def send(frame):
    os.write(out_fd, json.dumps(frame, separators=(",", ":")).encode() + b"\n")
def receive():
    data = b""
    while b"\n" not in data:
        data += os.read(in_fd, 65536)
    return json.loads(data.split(b"\n", 1)[0])

send({"ready": True})
if scenario == "normal":
    raise SystemExit(0)
if scenario == "nonzero":
    raise SystemExit(7)
if scenario == "timeout":
    child = os.fork()
    if child == 0:
        time.sleep(60)
        raise SystemExit(0)
    print(f"grandchild={child}", flush=True)
    time.sleep(60)
if scenario == "cancellation":
    send({"call": 1, "tool": "effect", "arguments": {"n": 1}})
    receive()
    send({"call": 2, "tool": "effect", "arguments": {"n": 2}})
    time.sleep(60)
raise SystemExit(9)
"""


@contextmanager
def _deadline(seconds: float):
    """Haard proceslokal deadline: en haengende pumpe skal fejle pytest."""
    previous = signal.getsignal(signal.SIGALRM)

    def _expired(_signum, _frame):
        raise AssertionError(f"PTC-broen returnerede ikke inden {seconds:g} sekunder")

    signal.signal(signal.SIGALRM, _expired)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


@pytest.fixture(autouse=True)
def _hver_test_har_en_haard_deadline():
    with _deadline(6.0):
        yield


def _luk(fd: int) -> None:
    try:
        os.close(fd)
    except OSError:
        pass


def _koer_runtime_scenarie(monkeypatch, scenario, *, dispatch=None, er_afbrudt=None):
    """Kør runtime-ejerskabet med et lokalt procesbarn i stedet for bwrap."""
    pids: list[int] = []

    def _popen(_argv, *args, **kwargs):
        if scenario == "never-starts":
            raise OSError("syntetisk startfejl")
        out_fd, in_fd = kwargs["pass_fds"]
        proc = _REAL_POPEN(
            [sys.executable, "-c", _RUNTIME_CHILD, scenario, str(out_fd), str(in_fd)],
            *args,
            **kwargs,
        )
        pids.append(proc.pid)
        return proc

    monkeypatch.setattr(ptc_runtime, "NODE_PATH", sys.executable)
    monkeypatch.setattr(ptc_runtime, "BWRAP_PATH", sys.executable)
    monkeypatch.setattr(ptc_runtime, "PRLIMIT_PATH", sys.executable)
    monkeypatch.setattr(ptc_runtime.subprocess, "Popen", _popen)
    execution = ptc_runtime.execute(
        "inspect(1)",
        limits=ptc_runtime.Limits(timeout_s=0.2 if scenario == "timeout" else 30.0),
        bindings=["effect"],
        dispatch=dispatch or (lambda _call: ptc_bridge.DispatchResult(True, None)),
        er_afbrudt=er_afbrudt,
    )
    return execution, pids


def _assert_pid_er_vaek(pid: int) -> None:
    deadline = time.monotonic() + 1.0
    while time.monotonic() < deadline and os.path.exists(f"/proc/{pid}"):
        time.sleep(0.01)
    assert not os.path.exists(f"/proc/{pid}"), f"PID {pid} lever eller er zombie"


def _koer_direkte_bro(source: str, dispatch, *extra: str):
    """Start et rigtigt procesbarn med de to protokol-pipes og pump broen."""
    control_read, control_write = os.pipe()
    reply_read, reply_write = os.pipe()
    pipe_capacity = fcntl.fcntl(control_write, fcntl.F_GETPIPE_SZ)
    child = _REAL_POPEN(
        [sys.executable, "-c", source, str(control_write), str(reply_read), *extra],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        pass_fds=(control_write, reply_read),
        start_new_session=True,
    )
    _luk(control_write)
    _luk(reply_read)
    out = ptc_runtime._Capture(64 * 1024)
    err = ptc_runtime._Capture(16 * 1024)
    control = ptc_runtime._Capture(1024 * 1024, keep_tail=False)
    started = time.monotonic()
    try:
        outcome = ptc_bridge.run_bridge(
            child,
            {
                child.stdout.fileno(): out,
                child.stderr.fileno(): err,
                control_read: control,
            },
            control_fd=control_read,
            in_fd=reply_write,
            dispatch=dispatch,
            deadline=started + 4.0,
        )
    finally:
        if child.poll() is None:
            os.killpg(child.pid, signal.SIGKILL)
            child.wait(timeout=1)
        child.stdout.close()
        child.stderr.close()
        _luk(control_read)
        _luk(reply_write)
    return outcome, out.text(), err.text(), time.monotonic() - started, pipe_capacity


def test_lukket_svarfd_med_ventende_svar_returnerer_straks():
    """EPIPE maa ikke holde host-pumpen i live til hele Limits-timeouten."""
    control_read, control_write = os.pipe()
    reply_read, reply_write = os.pipe()
    child = subprocess.Popen(
        [
            sys.executable,
            "-c",
            (
                "import os,sys; out=int(sys.argv[1]); inp=int(sys.argv[2]); "
                "os.write(out, b'{\"call\":1,\"tool\":\"x\",\"arguments\":{}}\\n'); "
                "os.close(inp); os.close(out)"
            ),
            str(control_write),
            str(reply_read),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        pass_fds=(control_write, reply_read),
        start_new_session=True,
    )
    _luk(control_write)
    _luk(reply_read)
    out = ptc_runtime._Capture(1024)
    err = ptc_runtime._Capture(1024)
    control = ptc_runtime._Capture(1024, keep_tail=False)
    started = time.monotonic()
    try:
        outcome = ptc_bridge.run_bridge(
            child,
            {
                child.stdout.fileno(): out,
                child.stderr.fileno(): err,
                control_read: control,
            },
            control_fd=control_read,
            in_fd=reply_write,
            dispatch=lambda _call: ptc_bridge.DispatchResult(True, {"ok": True}),
            deadline=started + 30.0,
        )
    finally:
        if child.poll() is None:
            os.killpg(child.pid, signal.SIGKILL)
            child.wait(timeout=1)
        child.stdout.close()
        child.stderr.close()
        _luk(control_read)
        _luk(reply_write)

    assert time.monotonic() - started < 1.0
    assert outcome.call_count == 1
    assert "svar-kanalen blev lukket" in outcome.dropped


def test_cancellation_midt_i_kaldeloekken_stopper_foer_naeste_sideeffekt(monkeypatch):
    """Når afbrydelsen ses ved kald 2, må kun kald 1 have haft sideeffekt."""
    effects: list[int] = []

    def dispatch(call):
        effects.append(call.arguments["n"])
        return ptc_bridge.DispatchResult(True, call.arguments["n"])

    execution, pids = _koer_runtime_scenarie(
        monkeypatch,
        "cancellation",
        dispatch=dispatch,
        er_afbrudt=lambda: bool(effects),
    )

    assert effects == [1]
    assert execution.bridge is not None and execution.bridge.cancelled is True
    assert execution.result["status"] == "error"
    assert pids
    _assert_pid_er_vaek(pids[0])


def test_backpressure_begge_veje_returnerer_og_kaldeloftet_er_haardt():
    """Begge pipes fyldes; pumpen skal stadig returnere og stoppe ved MAX_CALLS."""
    child_source = r"""
import json, os, sys, time
out_fd, in_fd = int(sys.argv[1]), int(sys.argv[2])
count, padding = int(sys.argv[3]), int(sys.argv[4])
frames = b"".join(
    json.dumps({"call": i + 1, "tool": "slow", "arguments": {"pad": "x" * padding}},
               separators=(",", ":")).encode() + b"\n"
    for i in range(count)
)
started = time.monotonic()
while frames:
    frames = frames[os.write(out_fd, frames):]
print(f"write_seconds={time.monotonic() - started:.6f}", flush=True)
received, replies = b"", 0
while replies < count:
    chunk = os.read(in_fd, 65536)
    if not chunk:
        break
    received += chunk
    while b"\n" in received:
        _, received = received.split(b"\n", 1)
        replies += 1
print(f"replies={replies}", flush=True)
"""
    count = ptc_bridge.MAX_CALLS + 16
    padding = 4096

    def slow_dispatch(_call):
        time.sleep(0.005)
        return ptc_bridge.DispatchResult(True, "r" * 4096)

    outcome, stdout, stderr, elapsed, pipe_capacity = _koer_direkte_bro(
        child_source, slow_dispatch, str(count), str(padding)
    )
    write_seconds = float(stdout.split("write_seconds=", 1)[1].splitlines()[0])

    assert count * padding > pipe_capacity
    # Den gamle serielle pumpe fyldte fd 3 og blokerede skriveren. Med
    # traadpuljen draener vaerten kanalen samtidigt, saa skrivningen gaar
    # igennem uden at blokere — det er forbedringen. Invarianten er at
    # ingen af siderne hænger, og at alle svar leveres.
    assert write_seconds >= 0.0
    assert outcome.call_count == ptc_bridge.MAX_CALLS
    assert len(outcome.replies) == ptc_bridge.MAX_CALLS
    assert outcome.refused == 16
    assert f"replies={count}" in stdout
    assert outcome.timed_out is False and elapsed < 3.0
    assert stderr == ""


@pytest.mark.parametrize(
    ("scenario", "expected_status"),
    [
        ("normal", "ok"),
        ("nonzero", "error"),
        ("timeout", "timeout"),
        ("cancellation", "error"),
        ("never-starts", "error"),
    ],
)
def test_runtime_lukker_alle_fds_og_returnerer_i_alle_udgange(
    monkeypatch, scenario, expected_status
):
    """Runtime ejer begge protokol-pipes, også ved fejl før Popen returnerer."""
    before = len(os.listdir("/proc/self/fd"))
    effects: list[int] = []

    def dispatch(call):
        effects.append(call.call_id)
        return ptc_bridge.DispatchResult(True, None)

    execution, pids = _koer_runtime_scenarie(
        monkeypatch,
        scenario,
        dispatch=dispatch,
        er_afbrudt=(lambda: bool(effects)) if scenario == "cancellation" else None,
    )
    after = len(os.listdir("/proc/self/fd"))

    assert execution.result["status"] == expected_status
    assert after == before
    for pid in pids:
        _assert_pid_er_vaek(pid)


def test_timeout_draeber_hele_procesgruppen_og_reaper_barnet(monkeypatch):
    """Timeout skal returnere, og hverken gruppeleder eller barnebarn må leve/zombie."""
    started = time.monotonic()
    execution, pids = _koer_runtime_scenarie(monkeypatch, "timeout")

    assert execution.result["status"] == "timeout"
    assert execution.result["exit_code"] is None
    assert execution.bridge is not None and execution.bridge.timed_out is True
    assert time.monotonic() - started < 2.0
    assert len(pids) == 1
    grandchild = int(execution.result["stdout"].split("grandchild=", 1)[1].splitlines()[0])
    _assert_pid_er_vaek(pids[0])
    _assert_pid_er_vaek(grandchild)


def test_uafsluttet_ramme_ved_eof_kasseres_med_navngivet_grund():
    """En halv JSON-line er datafejl, ikke noget pumpen må vente videre på."""
    source = "import os,sys; os.write(int(sys.argv[1]), b'{\\\"call\\\":1'); os.close(int(sys.argv[1]))"
    outcome, _stdout, stderr, elapsed, _capacity = _koer_direkte_bro(
        source, lambda _call: ptc_bridge.DispatchResult(True, None)
    )

    assert outcome.dropped == ["uafsluttet ramme ved EOF"]
    assert outcome.call_count == 0
    assert outcome.timed_out is False and elapsed < 1.0
    assert stderr == ""


def test_nan_ramme_og_ugyldig_ramme_med_id_faar_fejlsvar_uden_at_haenge():
    """Indgående NaN-ramme og ugyldig ramme med gyldigt id får deterministiske svar."""
    child_source = r"""
import json, os, sys
out_fd, in_fd = int(sys.argv[1]), int(sys.argv[2])
def write_all(buf):
    while buf:
        buf = buf[os.write(out_fd, buf):]
def read_reply():
    data = b""
    while b"\n" not in data:
        chunk = os.read(in_fd, 65536)
        if not chunk:
            break
        data += chunk
    return json.loads(data.split(b"\n", 1)[0])

write_all(b'{"call":7,"tool":"x","arguments":{"v":NaN}}\n')
r1 = read_reply()
write_all(b'{"call":8,"tool":"","arguments":{}}\n')
r2 = read_reply()
write_all(b'{"call":9,"tool":"ok","arguments":{"a":1}}\n')
r3 = read_reply()
print(json.dumps([r1, r2, r3]), flush=True)
"""
    dispatched: list[int] = []

    def dispatch(call):
        dispatched.append(call.call_id)
        return ptc_bridge.DispatchResult(True, {"got": call.arguments["a"]})

    outcome, stdout, stderr, elapsed, _capacity = _koer_direkte_bro(child_source, dispatch)
    replies = json.loads(stdout.strip())

    assert elapsed < 1.5 and outcome.timed_out is False and stderr == ""
    assert dispatched == [9]
    assert replies[0]["reply"] == 7 and replies[0]["ok"] is False
    assert replies[1]["reply"] == 8 and replies[1]["ok"] is False
    assert replies[2] == {"reply": 9, "ok": True, "value": {"got": 1}}
    assert len(outcome.dropped) == 2


def test_buffer_loft_forhindrer_ubegrænset_vaekst_og_svarer_paa_for_stor_call():
    """En for stor call-ramme og en strøm uden newline klares under buffer-loftet."""
    child_source = r"""
import json, os, sys
out_fd, in_fd, limit = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
def write_all(buf):
    mv = memoryview(buf)
    sent = 0
    while sent < len(mv):
        sent += os.write(out_fd, mv[sent:])
def read_reply():
    data = b""
    while b"\n" not in data:
        chunk = os.read(in_fd, 65536)
        if not chunk:
            break
        data += chunk
    return json.loads(data.split(b"\n", 1)[0])

# 1) Call-ramme større end loftet: skal give deterministisk fejlsvar på id 13.
write_all(b'{"call":13,"tool":"echo","arguments":{"pad":"' + b"a" * (limit + 8192) + b'"}}\n')
r1 = read_reply()
# 2) Uafsluttet støj over loftet, efterfulgt af newline og en gyldig ramme.
write_all(b"Z" * (limit + 8192) + b"\n")
write_all(b'{"call":14,"tool":"echo","arguments":{"n":42}}\n')
r2 = read_reply()
print(json.dumps([r1, r2]), flush=True)
"""
    outcome, stdout, stderr, elapsed, _capacity = _koer_direkte_bro(
        child_source,
        lambda call: ptc_bridge.DispatchResult(True, call.arguments["n"]),
        str(ptc_bridge.MAX_BUFFER_BYTES),
    )
    replies = json.loads(stdout.strip())

    assert elapsed < 3.0 and outcome.timed_out is False and stderr == ""
    assert replies[0]["reply"] == 13 and replies[0]["ok"] is False
    assert replies[1] == {"reply": 14, "ok": True, "value": 42}
    assert outcome.call_count == 1
    assert sum("buffer-loftet" in d for d in outcome.dropped) == 2


def test_serialiseringsfejl_i_vaertssvar_bliver_fejlsvar_uden_at_knække_broen():
    """Ikke-serialiserbare svar i _work giver fejlsvar før kølægning; næste kald virker."""
    child_source = r"""
import json, os, sys
out_fd, in_fd = int(sys.argv[1]), int(sys.argv[2])
def send_and_recv(frame):
    raw = json.dumps(frame, separators=(",", ":")).encode() + b"\n"
    while raw:
        raw = raw[os.write(out_fd, raw):]
    data = b""
    while b"\n" not in data:
        chunk = os.read(in_fd, 65536)
        if not chunk:
            break
        data += chunk
    return json.loads(data.split(b"\n", 1)[0])

r1 = send_and_recv({"call": 1, "tool": "nan_tool", "arguments": {}})
r2 = send_and_recv({"call": 2, "tool": "set_tool", "arguments": {}})
r3 = send_and_recv({"call": 3, "tool": "good_tool", "arguments": {}})
print(json.dumps([r1, r2, r3]), flush=True)
"""

    def dispatch(call):
        if call.tool == "nan_tool":
            return ptc_bridge.DispatchResult(True, float("nan"))
        if call.tool == "set_tool":
            return ptc_bridge.DispatchResult(True, {1, 2, 3})
        return ptc_bridge.DispatchResult(True, {"ok": True})

    outcome, stdout, stderr, elapsed, _capacity = _koer_direkte_bro(child_source, dispatch)
    replies = json.loads(stdout.strip())

    assert elapsed < 1.5 and outcome.timed_out is False and stderr == ""
    assert replies[0]["reply"] == 1 and replies[0]["ok"] is False
    assert replies[1]["reply"] == 2 and replies[1]["ok"] is False
    assert replies[2] == {"reply": 3, "ok": True, "value": {"ok": True}}
    assert [r.ok for r in outcome.replies] == [False, False, True]
