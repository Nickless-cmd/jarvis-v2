"""Fristen skal håndhæves gennem HELE kæden — ikke kun ved at returnere en status.

Bjørn 8/12-2026: «Deadline skal håndhæves gennem hele execution-kæden. At
returnere timeout er ikke tilstrækkeligt, hvis host-kald fortsætter
efterfølgende.»

Den gamle bro lukkede puljen med ``shutdown(wait=False, cancel_futures=True)``.
Et kald der allerede var inde i værten fortsatte derfor uhindret efter at
programmet var erklæret timet ud — og for et mutationskald betyder det en
sideeffekt uden for den frist der skulle have stoppet den.

Kontrakten der bevises her:

1. Et kald der allerede ER i værten tælles i ``abandoned_inflight`` og navngives
   i ``dropped`` — det forsvinder ikke tavst, og pumpen venter kun afgrænset.
2. Et kald der venter i puljen når fristen rammer, når ALDRIG værten, og det
   afvises EKSPLICIT frem for at blive fjernet tavst af ``cancel_futures`` —
   ellers ville programmet vente på et svar der aldrig kom.

Ingen modelkald, ingen netværk: barnet er et lokalt Python-program.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time

import pytest

from core.services import ptc_bridge, ptc_runtime

_REAL_POPEN = subprocess.Popen

#: Barnet sender ét kald; i "burst" sendes to med det samme, så det andet
#: ligger i puljen bag det første når fristen rammer.
_CHILD = r"""
import json, os, sys, time

out, inp = int(sys.argv[1]), int(sys.argv[2])
scenario = sys.argv[3]

def send(frame):
    os.write(out, json.dumps(frame, separators=(",", ":")).encode() + b"\n")

send({"call": 1, "tool": "slow", "arguments": {}})
if scenario == "burst":
    send({"call": 2, "tool": "late", "arguments": {}})
time.sleep(6)
"""


@pytest.fixture(autouse=True)
def _haard_deadline():
    """En hængende pumpe skal fejle testen, ikke hænge sættet."""
    previous = signal.getsignal(signal.SIGALRM)

    def _expired(_signum, _frame):
        raise AssertionError("PTC-broen returnerede ikke inden 8 sekunder")

    signal.signal(signal.SIGALRM, _expired)
    signal.setitimer(signal.ITIMER_REAL, 8.0)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def _luk(fd: int) -> None:
    try:
        os.close(fd)
    except OSError:
        pass


def _pump(scenario: str, dispatch, *, deadline_s: float, max_parallel: int = 8):
    """Start et rigtigt procesbarn og pump broen med en kort frist."""
    control_read, control_write = os.pipe()
    reply_read, reply_write = os.pipe()
    child = _REAL_POPEN(
        [sys.executable, "-c", _CHILD, str(control_write), str(reply_read), scenario],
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
            deadline=started + deadline_s,
            max_parallel=max_parallel,
        )
    finally:
        if child.poll() is None:
            os.killpg(child.pid, signal.SIGKILL)
            child.wait(timeout=2)
        child.stdout.close()
        child.stderr.close()
        _luk(control_read)
        _luk(reply_write)
    return outcome, time.monotonic() - started


def test_igangvaerende_vaertskald_rapporteres_naar_fristen_rammer():
    """Et kald inde i værten må ikke forsvinde tavst når fristen rammer.

    Det er præcis den gamle fejl: ``shutdown(wait=False)`` returnerede straks,
    og kaldet fortsatte uset. Nu skal det tælles og navngives — og pumpen må
    kun vente afgrænset på det.
    """
    naaede_vaerten: list[str] = []

    def dispatch(call):
        naaede_vaerten.append(call.tool)
        time.sleep(3.0)  # længere end fristen + ABANDON_GRACE_S på 2,0 s
        return ptc_bridge.DispatchResult(True, {"ok": True})

    outcome, elapsed = _pump("single", dispatch, deadline_s=0.3)

    assert outcome.timed_out is True
    assert naaede_vaerten == ["slow"], "første kald skal have nået værten"
    assert outcome.abandoned_inflight == 1, (
        "kaldet var stadig i værten efter fristen og skal tælles")
    assert any("efter fristen" in grund for grund in outcome.dropped), (
        f"det efterladte kald skal navngives i dropped, fik {outcome.dropped!r}")
    # Afgrænset ventetid: vi venter ABANDON_GRACE_S, ikke de 3 sekunder
    # dispatch sover. Returnerer vi først efter 3 s, hænger vi på kaldet.
    assert elapsed < 3.0, f"pumpen ventede {elapsed:.2f}s — den skulle være afgrænset"


def test_kald_efter_fristen_naar_aldrig_vaerten_og_afvises():
    """Et kald der venter i puljen når fristen rammer, må hverken udføres eller
    forsvinde.

    Barnet sender begge kald med det samme, og ``max_parallel=1`` lægger det
    andet bag det første. Fristen rammer mens det venter: det må ikke nå
    ``dispatch``, og det skal have et eksplicit afslag — ellers hænger
    programmet på et svar der aldrig kommer.
    """
    naaede_vaerten: list[str] = []

    def dispatch(call):
        naaede_vaerten.append(call.tool)
        time.sleep(1.0)
        return ptc_bridge.DispatchResult(True, {"ok": True})

    outcome, _elapsed = _pump("burst", dispatch, deadline_s=0.3, max_parallel=1)

    assert outcome.timed_out is True
    assert naaede_vaerten == ["slow"], (
        f"kun det første kald må nå værten, fik {naaede_vaerten!r}")
    afviste = [r for r in outcome.replies if not r.ok and "fristen" in r.error]
    assert afviste, (
        "det ventende kald skal være afvist med en frist-begrundelse, "
        f"fik {[r.error for r in outcome.replies]!r}")
