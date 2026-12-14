"""Bevis: et efterladt værtskald frigiver IKKE sin plads i ledgeren.

Bjørn 8/12-2026: «Verificér desuden din påstand om, at mutationsbarrieren ikke
frigives ved abandoned_inflight. Det skal bevises gennem ledgeren og den
faktiske execution-vej.»

Påstanden havde en unøjagtighed der skal navngives: der findes ingen
mutations-LÅS i koden. ``allow_mutations`` er et statisk flag på
``DispatchContext`` der afgør om et mutationskald overhovedet må slippe ind.
Det der FAKTISK holder igen, er ledger-rækken: et kald der er ``dispatched=1``
men ikke ``settled`` blokerer replay af samme logiske operation gennem
``reserver`` (port 3), uanset nyt call_id og ny round_key.

Denne test måler den kæde ende-til-ende med et rigtigt procesbarn og en rigtig
bro — ingen modelkald, ingen netværk. Den isolerer budget-DB'en, fordi en test
der skriver til drifts-ledgeren er en mutation med et grønt resultat.
"""

from __future__ import annotations

import os
import signal
import sqlite3
import subprocess
import sys
import time

import pytest

from core.services import execution_budget as eb
from core.services import ptc_bridge, ptc_runtime
from core.services import ptc_dispatch as pd
from core.services.ptc_bridge import Call

RUN = "run-abandon-1"
ROUND = "round-abandon-1"
_REAL_POPEN = subprocess.Popen

#: Barnet sender ét kald og sover derefter, så fristen rammer mens værten
#: stadig arbejder. Det er præcis det efterladte kald.
_CHILD = r"""
import json, os, sys, time

out, inp = int(sys.argv[1]), int(sys.argv[2])

def send(frame):
    os.write(out, json.dumps(frame, separators=(",", ":")).encode() + b"\n")

send({"call": 1, "tool": "write_file", "arguments": {"path": "/tmp/bevis", "content": "hej"}})
time.sleep(8)
"""


@pytest.fixture(autouse=True)
def _isoleret_db(tmp_path, monkeypatch):
    """Budget-DB'en skal være en tmp-fil, ikke drifts-ledgeren."""
    db = tmp_path / "budget.db"

    def _conn():
        c = sqlite3.connect(str(db))
        c.execute("PRAGMA busy_timeout = 5000")
        return c

    monkeypatch.setattr(eb, "_conn", _conn)
    eb.aabn_runde(RUN, ROUND, bestilt=10)
    return db


@pytest.fixture(autouse=True)
def _haard_deadline():
    """En hængende pumpe skal fejle testen, ikke hænge sættet."""
    previous = signal.getsignal(signal.SIGALRM)

    def _expired(_signum, _frame):
        raise AssertionError("PTC-broen returnerede ikke inden 12 sekunder")

    signal.signal(signal.SIGALRM, _expired)
    signal.setitimer(signal.ITIMER_REAL, 12.0)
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


def _pump(dispatch, *, deadline_s: float):
    """Start et rigtigt procesbarn og pump broen med en kort frist."""
    control_read, control_write = os.pipe()
    reply_read, reply_write = os.pipe()
    child = _REAL_POPEN(
        [sys.executable, "-c", _CHILD, str(control_write), str(reply_read)],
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
            max_parallel=8,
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


def _ctx(**over):
    base = dict(
        run_id=RUN, round_key=ROUND, session_id="s1", tool_scope="",
        role="owner", mandate="m1", target="server:chat",
        owner="bjorn", workspace="bjorn",
        parent_call_id="call-PARENT",
    )
    base.update(over)
    return pd.for_run(**base)


def _raekke(db, call_id: str) -> dict:
    conn = sqlite3.connect(str(db))
    conn.row_factory = sqlite3.Row
    try:
        r = conn.execute(
            "SELECT call_id, forsog, dispatched, settled, outcome_state, "
            "       operation_key, effect_class, reconciled "
            "FROM execution_budget_calls WHERE run_id = ? AND call_id = ?",
            (RUN, call_id),
        ).fetchone()
        return dict(r) if r is not None else {}
    finally:
        conn.close()


def test_efterladt_mutationskald_frigiver_ikke_sin_plads(tmp_path, monkeypatch):
    """Kæden ende-til-ende: dispatch → efterladt → ledger → replay afvist.

    Beviset har fire led, og alle fire skal holde for at påstanden gør:

    1. Kaldet NÅR værten (ellers måler vi ikke et efterladt kald).
    2. Broen erklærer det efterladt (``abandoned_inflight``).
    3. Ledger-rækken står ``dispatched=1, settled=0`` — pladsen er IKKE frigivet.
    4. En replay af samme logiske operation afvises af ``reserver``.
    """
    monkeypatch.setattr("core.tools.tool_scoping.is_tool_allowed", lambda **_: True)
    monkeypatch.setattr(eb, "effektklasse", lambda name, args=None: "non_idempotent_write")

    naaede_vaerten: list[str] = []

    def execute(name, args):
        naaede_vaerten.append(name)
        time.sleep(4.0)  # længere end fristen + ABANDON_GRACE_S
        return {"status": "ok", "skrevet": True}

    # Mutationer kræver ejer-tilladelse; ellers afviser port 2 før værten og
    # så måler vi ikke et efterladt kald.
    dispatch = pd.build_dispatch(_ctx(allow_mutations=True), execute=execute)

    outcome, elapsed = _pump(dispatch, deadline_s=0.3)

    # 1. Kaldet nåede værten.
    assert naaede_vaerten == ["write_file"], (
        f"kaldet skulle være nået værten, fik {naaede_vaerten!r}")

    # 2. Broen erklærer det efterladt — det forsvinder ikke tavst.
    assert outcome.timed_out is True
    assert outcome.abandoned_inflight == 1, (
        "kaldet var stadig i værten efter fristen og skal tælles")
    assert any("efter fristen" in g for g in outcome.dropped), (
        f"det efterladte kald skal navngives i dropped, fik {outcome.dropped!r}")
    assert elapsed < 3.0, f"pumpen ventede {elapsed:.2f}s — den skulle være afgrænset"

    # 3. Ledgeren: pladsen er IKKE frigivet. Rækken er dispatchet, ikke afregnet.
    raekke = _raekke(tmp_path / "budget.db", "call-PARENT-1")
    assert raekke, "kaldet skal have en række i ledgeren"
    assert raekke["dispatched"] == 1, "kaldet nåede værten og skal stå som dispatchet"
    assert raekke["settled"] == 0, (
        "et efterladt kald må IKKE stå som afregnet — så ville barrieren være frigivet "
        "uden at udfaldet er kendt")
    assert raekke["effect_class"] == "non_idempotent_write"

    # 4. Replay af samme logiske operation afvises — også som læsning.
    op_key = raekke["operation_key"]
    assert op_key, "rækken skal bære en operationsnøgle, ellers kan replay ikke spærres"
    gentaget = eb.reserver(
        RUN, ROUND, "call-PARENT-99",
        operation_key=op_key, effect_class="read_only",
        operation_scope={"owner": "bjorn", "workspace": "bjorn",
                         "target": "server:chat", "session_id": "s1",
                         "mandate": "m1", "tool_scope": ""},
    )
    assert gentaget is False, (
        "en uafklaret operation skal blokere replay — også når det nye kald "
        "klassificeres som read_only")


def test_efterladt_kald_gentages_ikke_automatisk(tmp_path, monkeypatch):
    """Broen må ikke selv sende det efterladte kald afsted igen.

    ``abandoned_inflight`` er en RAPPORTERING, ikke en genbestilling. Uden
    denne test kunne en fremtidig rettelse indføre en retry der så ud som
    oprydning.
    """
    monkeypatch.setattr("core.tools.tool_scoping.is_tool_allowed", lambda **_: True)
    monkeypatch.setattr(eb, "effektklasse", lambda name, args=None: "non_idempotent_write")

    antal: list[str] = []

    def execute(name, args):
        antal.append(name)
        time.sleep(4.0)
        return {"status": "ok"}

    dispatch = pd.build_dispatch(_ctx(allow_mutations=True), execute=execute)
    outcome, _ = _pump(dispatch, deadline_s=0.3)

    # Barnet sendte ÉT kald. Værten må have set præcis ét — ikke to.
    assert len(antal) == 1, (
        f"det efterladte kald blev sendt {len(antal)} gange; det må ikke gentages "
        "automatisk før udfaldet er afklaret")
    assert outcome.timed_out is True
    # Ingen svar til programmet: det efterladte kalds svar blev kasseret.
    svar_til_programmet = [r for r in outcome.replies if r.ok]
    assert svar_til_programmet == [], (
        f"et efterladt kalds svar må ikke sendes tilbage til programmet, "
        f"fik {svar_til_programmet!r}")
