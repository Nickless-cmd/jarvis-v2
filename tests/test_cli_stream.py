"""Den fælles CLI-stream: linjer mens de ankommer, og identitet gemt undervejs.

Hvorfor filen findes
--------------------
Indtil 6/12-2026 læste ``run_task_cli`` sin subprocess med ``communicate()`` i en
løkke. Den frigør først stdout når processen er død. Konsekvensen var ikke
kosmetisk: session-identiteten var implementeret, men kunne ikke reddes i det
øjeblik et run blev afbrudt — altså netop når recovery skulle bruge den.

Testene her bevæger sig derfor på tre niveauer, og de bliver ikke blandet:

1. **Formen** — hvilken linje bærer identiteten, pr. CLI.
2. **Streamingen** — kommer linjen ud før røret lukkes.
3. **Persistensen** — ligger bindingen der MENS processen stadig kører.

Niveau 3 er det egentlige krav. En test der kun kigger på 1 eller 2 kan være grøn
mens recovery stadig er umulig.
"""
from __future__ import annotations

import json
import os
import threading
import time

import pytest

from core.services import agentic_checkpoints as cp
from core.services import cli_stream as cs


@pytest.fixture(autouse=True)
def _ingen_model_dom(monkeypatch):
    """Ruten må ikke kalde en model i en test der ikke tester dommen.

    Leverance-dommeren (fase E) er en efterbehandling. I en test uden netværk
    venter den bare på provider-timeouts — målt: de fire rute-tests her løftede
    hele filen fra ~1,5 s til 33 s. Testene her handler om genoptag, checkpoint
    og streaming; dommen prøves i ``test_delivery_verdict.py``.
    """
    from core.services import delivery_verdict as _dv

    monkeypatch.setattr(
        _dv, "judge_delivery",
        lambda *a, **k: {"verdict": "unverifiable", "reason": "test_no_model"},
    )


# ── test-doubles: rør der kan holde igen ────────────────────────────────────


class _Pipe:
    """Et stdout/stderr-rør med et fast indhold, lukket ved EOF."""

    def __init__(self, tekst: str = "") -> None:
        self._linjer = tekst.splitlines(keepends=True)
        self._i = 0

    def readline(self) -> str:
        if self._i >= len(self._linjer):
            return ""
        linje = self._linjer[self._i]
        self._i += 1
        return linje


class _BlokerendePipe:
    """Giver første linje straks, holder derefter røret åbent til ``slip``.

    Det er denne der gør niveau 3 mål bart: så længe røret er åbent, kører
    processen. Kan bindingen læses imens, blev den skrevet undervejs.
    """

    def __init__(self, første: str, slip: threading.Event, resten: str = "") -> None:
        self._første = første
        self._slip = slip
        self._resten = resten.splitlines(keepends=True)
        self._i = 0
        self._sendt = False

    def readline(self) -> str:
        if not self._sendt:
            self._sendt = True
            return self._første
        self._slip.wait(timeout=10)
        if self._i < len(self._resten):
            linje = self._resten[self._i]
            self._i += 1
            return linje
        return ""


class _FakeProc:
    def __init__(self, stdout, stderr=None) -> None:
        self.stdout = stdout
        self.stderr = stderr if stderr is not None else _Pipe("")
        self.pid = 4242
        self.returncode = 0

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        return self.returncode

    def communicate(self, timeout=None):
        return "", ""


class _UdenRør:
    """En proces-double uden ``stdout`` — falder tilbage til ``communicate``."""

    pid = 1
    returncode = 0

    def communicate(self, timeout=None):
        return "hele-blob'en", "fejl"

    def poll(self):
        return 0

    def wait(self, timeout=None):
        return 0


@pytest.fixture(autouse=True)
def _isoleret_state(tmp_path, monkeypatch):
    """Bindingerne skrives til en midlertidig sti, ikke til den levende state."""
    from core.runtime import state_store

    monkeypatch.setattr(state_store, "_path", lambda name: tmp_path / f"{name}.json")
    return tmp_path


# ── niveau 1: formen ───────────────────────────────────────────────────────


def test_codex_thread_id_laeses_fra_thread_started():
    linje = json.dumps({"type": "thread.started", "thread_id": "th_abc"})
    assert cs.session_id_from_line("codex-cli", linje) == "th_abc"


def test_codex_pakkede_thread_form_laeses_ogsaa():
    linje = json.dumps({"type": "thread.started", "thread": {"id": "th_pakket"}})
    assert cs.session_id_from_line("codex-cli", linje) == "th_pakket"


def test_claude_session_id_laeses_fra_init_og_result():
    init = json.dumps({"type": "system", "subtype": "init", "session_id": "s-1"})
    result = json.dumps({"type": "result", "session_id": "s-1", "result": "hej"})
    assert cs.session_id_from_line("claude-cli", init) == "s-1"
    assert cs.session_id_from_line("claude-cli", result) == "s-1"


def test_agy_conversation_id_laeses_kun_fra_init():
    init = json.dumps({"event": "init", "conversation_id": "c-9", "init": {}})
    andet = json.dumps({"event": "step_update", "conversation_id": "c-9"})
    assert cs.session_id_from_line("agy-cli", init) == "c-9"
    assert cs.session_id_from_line("agy-cli", andet) == "", (
        "kun init bærer identiteten — ellers ville hvert step se ud som en ny session"
    )


@pytest.mark.parametrize(
    "linje",
    ["", "ikke json", "[1,2,3]", json.dumps({"type": "item.completed"})],
)
def test_en_linje_uden_identitet_giver_tom_streng_aldrig_et_gaet(linje):
    assert cs.session_id_from_line("codex-cli", linje) == ""


def test_streamens_laeser_og_backendens_laeser_er_enige():
    """To læsere af samme kontrakt må ikke divergere.

    ``agent_cli_backend`` har sine egne læsere fra før streamen fandtes. Denne
    vagt kræver at de svarer det samme på de linjer der bærer identiteten — en
    divergens ville betyde at et run blev bundet til en anden session end den
    adapteren rapporterer.
    """
    from core.services import agent_cli_backend as b

    codex = json.dumps({"type": "thread.started", "thread_id": "th_same"})
    assert b._codex_session_id(codex) == cs.session_id_from_line("codex-cli", codex)

    claude = json.dumps({"type": "system", "subtype": "init", "session_id": "s_same"})
    assert b._claude_parse(claude)["session_id"] == cs.session_id_from_line("claude-cli", claude)


# ── niveau 2: streamingen ──────────────────────────────────────────────────


def test_linjer_leveres_foer_roeret_lukkes():
    """Callbacken skal fyre mens processen stadig kører.

    Røret holdes åbent efter første linje. Kommer callbacken alligevel, er
    linjen leveret undervejs og ikke hentet bagefter — det er hele forskellen
    på ``communicate()`` og en stream.
    """
    slip = threading.Event()
    set_line = threading.Event()
    linje = json.dumps({"type": "thread.started", "thread_id": "th_live"}) + "\n"
    proc = _FakeProc(_BlokerendePipe(linje, slip, resten=""))

    set_undervejs = []

    def on_line(text: str) -> None:
        if "th_live" in text:
            set_undervejs.append(time.monotonic())
            set_line.set()

    ud = {}
    tråd = threading.Thread(
        target=lambda: ud.update(cs.stream_process(proc, provider="codex-cli", on_line=on_line))
    )
    tråd.start()
    try:
        assert set_line.wait(timeout=5), "callbacken fyrede ikke mens røret var åbent"
        assert tråd.is_alive(), "streamen var færdig — så blev linjen ikke leveret undervejs"
    finally:
        slip.set()
        tråd.join(timeout=10)
    assert ud["session_id"] == "th_live"
    assert ud["streamed"] is True


def test_stderr_laeses_samtidig_saa_et_fyldt_roer_ikke_laaser():
    """Et stort stderr må ikke blokere stdout-læsningen.

    Det er den dødlås ``communicate()`` findes for at undgå, og den skal stadig
    undgås nu hvor læsningen er delt op.
    """
    mange = "".join(f"advarsel {i}\n" for i in range(500))
    proc = _FakeProc(_Pipe('{"type":"thread.started","thread_id":"th_x"}\n'), _Pipe(mange))
    ud = cs.stream_process(proc, provider="codex-cli", timeout_s=10)
    assert ud["streamed"] is True
    assert ud["stderr"].count("advarsel") == 500
    assert ud["session_id"] == "th_x"


def test_en_proces_uden_roer_siger_at_den_ikke_blev_streamet():
    """Fald-tilbage må ikke se ud som streaming.

    En double uden ``stdout`` hentes med ``communicate``. ``streamed: False``
    findes så ingen kan tro at identiteten blev persisteret undervejs.
    """
    ud = cs.stream_process(_UdenRør(), provider="codex-cli", timeout_s=5)
    assert ud["streamed"] is False
    assert ud["stdout"] == "hele-blob'en"
    assert ud["session_id"] == ""


# ── niveau 3: persistensen under kørsel ────────────────────────────────────


def test_binding_skrives_og_kan_laeses():
    assert cp.bind_cli_session("run-1", provider="codex-cli", session_id="th_1") is True
    post = cp.cli_session_for_run("run-1")
    assert post is not None
    assert post["session_id"] == "th_1"
    assert post["provider"] == "codex-cli"


def test_tom_identitet_er_ikke_en_binding():
    """«Ingen identitet» må ikke se ud som et run der kan genoptages."""
    assert cp.bind_cli_session("run-2", provider="codex-cli", session_id="") is False
    assert cp.bind_cli_session("", provider="codex-cli", session_id="th") is False
    assert cp.cli_session_for_run("run-2") is None


def test_samme_binding_to_gange_er_no_op():
    assert cp.bind_cli_session("run-3", provider="claude-cli", session_id="s") is True
    assert cp.bind_cli_session("run-3", provider="claude-cli", session_id="s") is False


def test_run_task_cli_binder_sessionen_mens_processen_koerer(tmp_path, monkeypatch):
    """Kernebeviset for fase F's første halvdel.

    ``run_task_cli`` køres i en tråd mod en proces der holder røret åbent efter
    den linje der bærer identiteten. Kan bindingen læses mens tråden stadig
    kører, blev den persisteret undervejs — og ikke bagefter, hvor en afbrudt
    proces aldrig ville have efterladt den.
    """
    from core.runtime import db as dbmod
    from core.services import agent_cli_backend as b

    slip = threading.Event()
    linje = json.dumps({"type": "thread.started", "thread_id": "th_kører"}) + "\n"
    resten = "\n".join(
        json.dumps(e)
        for e in (
            {
                "type": "item.completed",
                "item": {
                    "id": "item_0",
                    "type": "command_execution",
                    "command": "true",
                    "aggregated_output": "ok",
                    "exit_code": 0,
                    "status": "completed",
                },
            },
            {"type": "turn.completed"},
        )
    ) + "\n"
    proc = _FakeProc(_BlokerendePipe(linje, slip, resten=resten))

    out_fil = tmp_path / "leverance.txt"
    out_fil.write_text("leverance", encoding="utf-8")

    monkeypatch.setattr(b, "resolve_executable", lambda p: "/bin/true")
    monkeypatch.setattr(b, "admission_reason", lambda p: "")
    monkeypatch.setattr(b, "_assignment", lambda aid: {})
    monkeypatch.setattr(b, "_working_root", lambda agent, asg: (str(tmp_path), False))
    monkeypatch.setattr(b, "_cancelled", lambda aid: False)
    monkeypatch.setattr(b.subprocess, "Popen", lambda *a, **k: proc)
    monkeypatch.setattr(
        b.tempfile, "mkstemp",
        lambda **kw: (os.open(str(out_fil), os.O_RDWR), str(out_fil)),
    )
    monkeypatch.setattr(dbmod, "create_agent_tool_call", lambda **kw: None)

    ud = {}
    tråd = threading.Thread(
        target=lambda: ud.update(
            b.run_task_cli(
                agent={"agent_id": "a1", "provider": "codex-cli", "model": "default",
                       "tool_policy": "worktree-write"},
                prompt="gør noget", run_id="run-kører",
            )
        )
    )
    tråd.start()
    try:
        frist = time.monotonic() + 5
        post = None
        while time.monotonic() < frist:
            post = cp.cli_session_for_run("run-kører")
            if post:
                break
            time.sleep(0.05)
        assert post is not None, "identiteten blev ikke bundet mens processen kørte"
        assert post["session_id"] == "th_kører"
        assert tråd.is_alive(), "processen var allerede slut — så beviser testen intet"
    finally:
        slip.set()
        tråd.join(timeout=15)
    assert ud["status"] == "completed"
    assert ud["session_id"] == "th_kører"


# ── niveau 4: de tre sandheder der ikke må gættes (6/12-2026) ───────────────
#
# Reviewet pegede på tre steder hvor strømmen svarede noget den ikke vidste:
# en binding uden krav, et lukket rør læst som en død proces, og en slugt
# persistens-fejl der stadig blev rapporteret som en gemt identitet.


class _LevendeProc(_FakeProc):
    """Røret lukker, men processen svarer ``None`` på ``poll`` — den lever."""

    def __init__(self, stdout) -> None:
        super().__init__(stdout)
        self.returncode = None

    def poll(self):
        return None

    def wait(self, timeout=None):
        raise TimeoutError("processen afsluttede ikke")


def test_en_aeldre_lease_kan_ikke_overskrive_en_nyere_binding():
    """To processer kan dele et run_id. Den ældste må ikke vinde tilbage.

    Uden dette kunne en gammel kørsel der vågner op flytte et levende run til
    en død sessions identitet — og recovery ville genoptage det forkerte.
    """
    assert cp.bind_cli_session(
        "run-l", provider="codex-cli", session_id="gammel",
        lease="L1", lease_started_at="2026-12-06T10:00:00+00:00",
    ) is True
    assert cp.bind_cli_session(
        "run-l", provider="codex-cli", session_id="ny",
        lease="L2", lease_started_at="2026-12-06T10:05:00+00:00",
    ) is True, "en nyere kørsel skal kunne overtage — ellers kan et genstartet run ikke fortsætte"
    assert cp.bind_cli_session(
        "run-l", provider="codex-cli", session_id="gammel-igen",
        lease="L1", lease_started_at="2026-12-06T10:00:00+00:00",
    ) is False, "efternøleren overskrev en nyere kørsel"
    post = cp.cli_session_for_run("run-l")
    assert post is not None
    assert post["session_id"] == "ny"
    assert post["lease"] == "L2"


def test_en_efternoeler_kan_ikke_slette_en_levende_binding():
    cp.bind_cli_session(
        "run-c", provider="codex-cli", session_id="s1",
        lease="L2", lease_started_at="2026-12-06T10:05:00+00:00",
    )
    cp.clear_cli_session("run-c", lease="L1")
    assert cp.cli_session_for_run("run-c") is not None, "efternøleren slettede en levende binding"
    cp.clear_cli_session("run-c", lease="L2")
    assert cp.cli_session_for_run("run-c") is None


# ── niveau 5: ÉN lease, ikke to (6/12-2026) ─────────────────────────────────
#
# Reviewet fangede at ruten opfandt sin egen nøgle (``run_id#pid#monotonic``)
# mens ``db_agent_lease`` allerede førte regnskab med hvem der ejer et run.
# To systemer der uafhængigt afgør ejerskab er værre end ét svagt: de kan
# svare hver sit, og så ved recovery ikke hvilken det skal tro på.


def test_fencing_token_er_den_autoritative_dom():
    """Et lavere token er en ældre kørsel — uanset hvad tidsstemplet siger."""
    assert cp.bind_cli_session(
        "run-t", provider="codex-cli", session_id="s-ny",
        lease="asg1#7", fencing_token=7,
        lease_started_at="2026-12-06T10:00:00+00:00",
    ) is True
    # Efternøler med et ÆLDRE token, men et NYERE tidsstempel: tidsstemplet må
    # ikke kunne vinde over tokenet, for det er ruten selv der satte det.
    assert cp.bind_cli_session(
        "run-t", provider="codex-cli", session_id="s-gammel",
        lease="asg1#5", fencing_token=5,
        lease_started_at="2026-12-06T23:00:00+00:00",
    ) is False, "et lavere fencing-token overskrev en nyere kørsel"
    post = cp.cli_session_for_run("run-t")
    assert post is not None
    assert post["session_id"] == "s-ny"
    assert post["fencing_token"] == 7


def test_et_hoejere_fencing_token_overtager():
    """En genstartet kørsel skal kunne fortsætte — ellers er bindingen en fælde."""
    cp.bind_cli_session(
        "run-o", provider="codex-cli", session_id="s1",
        lease="asg1#3", fencing_token=3,
    )
    assert cp.bind_cli_session(
        "run-o", provider="codex-cli", session_id="s2",
        lease="asg1#4", fencing_token=4,
    ) is True
    post = cp.cli_session_for_run("run-o")
    assert post is not None
    assert post["session_id"] == "s2"
    assert post["fencing_token"] == 4


def test_ruten_binder_med_den_autoritative_lease(tmp_path, monkeypatch):
    """Bindingen skal bære assignmentets token — ikke en nøgle ruten fandt på."""
    from core.runtime import db_agent_lease as lease_mod
    from core.services import agent_cli_backend as b
    from core.services import cli_stream

    monkeypatch.setattr(
        lease_mod, "current_lease",
        lambda: {"assignment_id": "asg-9", "holder": "w1", "token": 12, "current": True},
    )
    fanget: dict = {}

    def _falsk_stream(proc, **kw):
        kw["on_session"]("th_ægte")
        return {
            "stdout": "", "stderr": "", "streamed": True, "timed_out": False,
            "cancelled": False, "session_id": "th_ægte", "session_persisted": True,
            "still_running": False,
        }

    monkeypatch.setattr(b, "resolve_executable", lambda p: "/bin/true")
    monkeypatch.setattr(b, "admission_reason", lambda p: "")
    monkeypatch.setattr(b, "_assignment", lambda aid: {"assignment_id": "asg-9"})
    monkeypatch.setattr(b, "_working_root", lambda agent, asg: (str(tmp_path), False))
    monkeypatch.setattr(b, "_command", lambda *a, **k: ["/bin/true"])
    monkeypatch.setattr(b, "_codex_tool_items", lambda s: ([], []))
    monkeypatch.setattr(b, "_codex_terminal_failure", lambda s: None)
    monkeypatch.setattr(b.subprocess, "Popen", lambda *a, **k: _FakeProc(_Pipe("")))
    monkeypatch.setattr(cli_stream, "stream_process", _falsk_stream)
    monkeypatch.setattr(
        "core.services.agentic_checkpoints.bind_cli_session",
        lambda rid, **kw: fanget.update(kw) or True,
    )
    (tmp_path / "out.txt").write_text("leverance", encoding="utf-8")
    ægte_fd = os.open(str(tmp_path / "out.txt"), os.O_WRONLY)
    monkeypatch.setattr(b.tempfile, "mkstemp", lambda **k: (ægte_fd, str(tmp_path / "out.txt")))

    b.run_task_cli(
        agent={"agent_id": "a1", "provider": "codex-cli", "model": "default",
               "tool_policy": "default"},
        prompt="p", run_id="r-lease",
    )

    assert fanget["fencing_token"] == 12, "tokenet fra den autoritative lease blev ikke båret"
    assert fanget["lease"] == "asg-9#12", "bindingen peger på en nøgle ruten selv fandt på"


def test_et_tabt_lease_maa_ikke_binde_en_session(tmp_path, monkeypatch):
    """Er leasen tabt, ejer en anden kørsel assignmentet — så må vi ikke skrive."""
    from core.runtime import db_agent_lease as lease_mod
    from core.services import agent_cli_backend as b

    monkeypatch.setattr(
        lease_mod, "current_lease",
        lambda: {"assignment_id": "asg-9", "holder": "w1", "token": 12, "current": False},
    )
    monkeypatch.setattr(b, "resolve_executable", lambda p: "/bin/true")
    monkeypatch.setattr(b, "admission_reason", lambda p: "")
    monkeypatch.setattr(b, "_assignment", lambda aid: {"assignment_id": "asg-9"})
    monkeypatch.setattr(b, "_working_root", lambda agent, asg: (str(tmp_path), False))
    monkeypatch.setattr(b, "_command", lambda *a, **k: ["/bin/true"])
    monkeypatch.setattr(b.subprocess, "Popen", lambda *a, **k: _FakeProc(_Pipe("")))
    (tmp_path / "o.txt").write_text("x", encoding="utf-8")
    ægte_fd = os.open(str(tmp_path / "o.txt"), os.O_WRONLY)
    monkeypatch.setattr(b.tempfile, "mkstemp", lambda **k: (ægte_fd, str(tmp_path / "o.txt")))

    with pytest.raises(b.CliBackendError) as failure:
        b.run_task_cli(
            agent={"agent_id": "a1", "provider": "codex-cli", "model": "default",
                   "tool_policy": "default"},
            prompt="p", run_id="r-tabt",
        )
    assert failure.value.error_code == "LEASE_LOST"


def test_lukket_roer_uden_afsluttet_proces_baeres_ud_som_still_running():
    """Et lukket stdout-rør er ikke en afsluttet proces.

    Blev det læst som «færdig», frigav kalderen et run der stadig skrev, og en
    ``None``-returnkode blev tolket som en fejlet kørsel.
    """
    proc = _LevendeProc(_Pipe('{"type":"thread.started","thread_id":"th_l"}\n'))
    ud = cs.stream_process(proc, provider="codex-cli", timeout_s=5)
    assert ud["streamed"] is True
    assert ud["still_running"] is True


def test_en_normal_afsluttet_proces_er_ikke_still_running():
    proc = _FakeProc(_Pipe('{"type":"thread.started","thread_id":"th_n"}\n'))
    ud = cs.stream_process(proc, provider="codex-cli", timeout_s=5)
    assert ud["still_running"] is False


def test_identitet_laest_men_ikke_gemt_er_ikke_en_gemt_identitet():
    proc = _FakeProc(_Pipe('{"type":"thread.started","thread_id":"th_p"}\n'))
    ud = cs.stream_process(
        proc, provider="codex-cli", timeout_s=5, on_session=lambda sid: False
    )
    assert ud["session_id"] == "th_p", "identiteten blev læst"
    assert ud["session_persisted"] is False, "men den blev IKKE gemt — og det skal siges"


def test_en_persistensfejl_skjules_ikke_bag_et_sessions_id():
    proc = _FakeProc(_Pipe('{"type":"thread.started","thread_id":"th_f"}\n'))

    def _kaster(sid: str) -> bool:
        raise RuntimeError("state_store nede")

    ud = cs.stream_process(proc, provider="codex-cli", timeout_s=5, on_session=_kaster)
    assert ud["session_id"] == "th_f"
    assert ud["session_persisted"] is False, "en kastet persistens må ikke se ud som en gemt binding"


def test_en_gemt_identitet_rapporteres_som_gemt():
    proc = _FakeProc(_Pipe('{"type":"thread.started","thread_id":"th_g"}\n'))
    ud = cs.stream_process(
        proc, provider="codex-cli", timeout_s=5, on_session=lambda sid: True
    )
    assert ud["session_id"] == "th_g"
    assert ud["session_persisted"] is True


def test_run_task_cli_afviser_et_run_hvis_roeret_lukkede_men_processen_lever(
    tmp_path, monkeypatch
):
    """Kalderen må ikke frigive et run der stadig skriver."""
    from core.services import agent_cli_backend as b
    from core.services import cli_stream

    proc = _LevendeProc(_Pipe(""))
    monkeypatch.setattr(b, "resolve_executable", lambda p: "/bin/true")
    monkeypatch.setattr(b, "admission_reason", lambda p: "")
    monkeypatch.setattr(b, "_assignment", lambda aid: {})
    monkeypatch.setattr(b, "_working_root", lambda agent, asg: (str(tmp_path), False))
    monkeypatch.setattr(b, "_command", lambda *a, **k: ["/bin/true"])
    monkeypatch.setattr(b, "_stop", lambda p: None)
    monkeypatch.setattr(b.subprocess, "Popen", lambda *a, **k: proc)
    monkeypatch.setattr(
        cli_stream, "stream_process",
        lambda *a, **k: {
            "stdout": "", "stderr": "", "streamed": True, "timed_out": False,
            "cancelled": False, "session_id": "", "session_persisted": False,
            "still_running": True,
        },
    )
    with pytest.raises(b.CliBackendError, match="koerer stadig"):
        b.run_task_cli(
            agent={"agent_id": "a1", "provider": "codex-cli", "model": "default",
                   "tool_policy": "default"},
            prompt="p", run_id="r",
        )


# ── niveau 5: native genoptag (6/12-2026) ───────────────────────────────────
#
# Fase C's åbne divergens var præcis denne: vi bad om en persisteret session
# samtidig med at vi sendte ``--ephemeral``/``--no-session-persistence``, som
# forbyder CLI'en at persistere den. Identiteten blev derfor gemt uden at der
# fandtes noget at genoptage. Testene her fæstner begge sider: at genoptaget
# bruger binærens EGEN resume-form (målt 6/12-2026), og at flaget der gør
# sessionen flygtig forsvinder i samme hug.


def test_codex_resume_bruger_subkommando_og_ikke_ephemeral(tmp_path):
    """``codex exec resume <id>`` — og ``--ephemeral`` må ikke være med.

    Målt mod codex-cli 0.166.0: resume er en SUBKOMMANDO, ikke et flag, og den
    har hverken ``-C`` eller ``--sandbox``. Arbejdsmappen sættes derfor af
    Popen's ``cwd``, og sandboxen af ``-c sandbox_mode=…``.
    """
    from core.services import agent_cli_backend as b

    cmd = b._command("codex-cli", "/bin/codex", "gpt-5.4", str(tmp_path), "gør det",
                     policy="read-only-runtime", output_path=str(tmp_path / "o"),
                     resume_id="th_abc")
    assert cmd[1:4] == ["exec", "resume", "th_abc"], f"resume-formen er brudt: {cmd[:5]}"
    assert "--ephemeral" not in cmd, "en flygtig session kan ikke genoptages igen"
    assert "-C" not in cmd, "resume-subkommandoen kender ikke -C"
    assert "--sandbox" not in cmd, "resume-subkommandoen kender ikke --sandbox"
    assert any("sandbox_mode=" in a for a in cmd), "sandboxen skal sættes via -c"
    assert "read-only" in " ".join(cmd)


def test_claude_resume_erstatter_no_session_persistence(tmp_path):
    """``--resume <id>`` skal stå i stedet for ``--no-session-persistence``."""
    from core.services import agent_cli_backend as b

    cmd = b._command("claude-cli", "/bin/claude", "sonnet", str(tmp_path), "gør det",
                     policy="default", output_path=str(tmp_path / "o"),
                     resume_id="sess-42")
    assert "--resume" in cmd and cmd[cmd.index("--resume") + 1] == "sess-42"
    assert "--no-session-persistence" not in cmd, (
        "flaget gør den fortsatte session flygtig og dræber næste genoptag"
    )


def test_agy_resume_sender_conversation(tmp_path):
    """AGY's egen samtalidentitet gives som ``--conversation <id>``."""
    from core.services import agent_cli_agy as agy

    cmd = agy.agy_command("agy", "default", str(tmp_path), "gør det", writes=True,
                          resume_id="conv-7")
    assert "--conversation" in cmd and cmd[cmd.index("--conversation") + 1] == "conv-7"


def test_binding_paa_assignment_finder_nyeste_for_provider():
    """Et genoptag har et NYT run_id — derfor slås identiteten op på assignmentet."""
    cp.bind_cli_session("run-gammel", provider="codex-cli", session_id="th_1",
                        assignment_id="asg-77")
    post = cp.cli_session_for_assignment("asg-77", provider="codex-cli")
    assert post is not None and post["session_id"] == "th_1"
    # En anden CLI må ikke arve identiteten: `--resume th_1` til claude er meningsløst.
    assert cp.cli_session_for_assignment("asg-77", provider="claude-cli") is None
    # Ukendt assignment giver intet opslag — ikke en tilfældig binding.
    assert cp.cli_session_for_assignment("asg-ukendt") is None


def test_ruten_genoptager_assignmentets_session(tmp_path, monkeypatch):
    """Ruten skal både SLÅ OP på assignmentet og BÆRE genoptaget ud i resultatet."""
    from core.services import agent_cli_backend as b
    from core.services import cli_stream

    from core.runtime import db_agent_lease as _lease_mod
    # (6/12-2026) Genoptag kræver MÅLT bevis: både rod og lease. I drift kalder
    # spawn-laget ruten inde i ``agent_lease_scope``; her sættes begge eksplicit,
    # så testen måler genoptag og ikke et ubesvaret spørgsmål.
    monkeypatch.setattr(
        _lease_mod, "current_lease",
        lambda: {"assignment_id": "asg-55", "holder": "test", "token": 7, "current": True},
    )
    cp.bind_cli_session("run-tidligere", provider="codex-cli", session_id="th_9",
                        root=str(tmp_path), fencing_token=5, assignment_id="asg-55")
    set_kald: dict = {}

    def _fang_command(*a, **k):
        set_kald.update(k)
        return ["/bin/true"]

    monkeypatch.setattr(b, "resolve_executable", lambda p: "/bin/true")
    monkeypatch.setattr(b, "admission_reason", lambda p: "")
    monkeypatch.setattr(b, "_assignment", lambda aid: {"assignment_id": "asg-55"})
    monkeypatch.setattr(b, "_working_root", lambda agent, asg: (str(tmp_path), False))
    monkeypatch.setattr(b, "_command", _fang_command)
    monkeypatch.setattr(b, "_codex_tool_items", lambda s: ([], []))
    monkeypatch.setattr(b, "_codex_terminal_failure", lambda s: None)
    monkeypatch.setattr(b.subprocess, "Popen", lambda *a, **k: _FakeProc(_Pipe("")))
    monkeypatch.setattr(
        cli_stream, "stream_process",
        lambda *a, **k: {"stdout": "", "stderr": "", "streamed": True, "timed_out": False,
                         "cancelled": False, "session_id": "th_9", "session_persisted": True},
    )
    (tmp_path / "out.txt").write_text("leverance", encoding="utf-8")
    ægte_fd = os.open(str(tmp_path / "out.txt"), os.O_WRONLY)
    monkeypatch.setattr(b.tempfile, "mkstemp", lambda **k: (ægte_fd, str(tmp_path / "out.txt")))

    ud = b.run_task_cli(
        agent={"agent_id": "a1", "provider": "codex-cli", "model": "default",
               "tool_policy": "default"},
        prompt="p", run_id="run-nyt",
    )

    assert set_kald.get("resume_id") == "th_9", "ruten genoptog ikke assignmentets session"
    assert ud.get("resumed_from_session") == "th_9", "genoptaget skal kunne ses i resultatet"


def test_hele_sessionlivscyklussen_forste_afbrudt_koersel_bliver_genoptaget(tmp_path, monkeypatch):
    """Første kørsel → afbrydelse → ny kørsel → genoptagelse.

    Reviewet 6/12-2026: resume-flaget alene var virkningsløst så længe FØRSTE
    kørsel var flygtig. Identiteten blev gemt, men pegede på en session der
    ikke fandtes bagefter, fordi ``--ephemeral`` sad på den kørsel der skulle
    have efterladt den. Testen går hele kæden gennem ruten: kørsel 1 persisterer
    sin native identitet, kørsel 2 (nyt run_id, samme assignment) genoptager den.
    """
    from core.services import agent_cli_backend as b
    from core.services import cli_stream
    from core.services.agent_cli_backend import _command as ægte_command

    # Unikt assignment pr. kørsel: en binding fra en tidligere testkørsel må
    # ikke gøre kørsel 1 til et genoptag og dermed gøre testen falsk grøn.
    asg = f"asg-life-{os.getpid()}-{time.monotonic_ns()}"
    kommandoer: list[list[str]] = []

    def _fang_command(provider, executable, model, root, prompt, **k):
        kommandoer.append(ægte_command(provider, executable, model, root, prompt, **k))
        return ["/bin/true"]

    def _stream_med_identitet(*a, **k):
        on_session = k.get("on_session")
        if on_session is not None:
            on_session("th_life")
        return {"stdout": "", "stderr": "", "streamed": True, "timed_out": False,
                "cancelled": False, "session_id": "th_life", "session_persisted": True}

    monkeypatch.setattr(b, "resolve_executable", lambda p: "/bin/true")
    monkeypatch.setattr(b, "admission_reason", lambda p: "")
    monkeypatch.setattr(b, "_assignment", lambda aid: {"assignment_id": asg})
    monkeypatch.setattr(b, "_working_root", lambda agent, asg_: (str(tmp_path), False))
    monkeypatch.setattr(b, "_command", _fang_command)
    monkeypatch.setattr(b, "_codex_tool_items", lambda s: ([], []))
    monkeypatch.setattr(b, "_codex_terminal_failure", lambda s: None)
    monkeypatch.setattr(b.subprocess, "Popen", lambda *a, **k: _FakeProc(_Pipe("")))
    monkeypatch.setattr(cli_stream, "stream_process", _stream_med_identitet)
    # (6/12-2026) Leasen skal være MÅLT for at et genoptag overhovedet må ske. I
    # drift kalder spawn-laget ruten inde i ``agent_lease_scope``, så tokenet
    # findes; her sættes det eksplicit. Uden den ville dommen svare
    # ``insufficient`` — og det er rigtig adfærd, ikke en test-genvej.
    from core.runtime import db_agent_lease as _lease_mod
    monkeypatch.setattr(
        _lease_mod, "current_lease",
        lambda: {"assignment_id": asg, "holder": "test", "token": 7, "current": True},
    )

    # Hvert kald skal have sin EGEN descriptor: run_task_cli lukker den, og en
    # genbrugt fd giver `EBADF` på anden kørsel — samme fejlform som tidligere,
    # hvor attrappen var forkert og ikke koden.
    def _mkstemp(**k):
        p = tmp_path / f"out-{len(kommandoer)}.txt"
        p.write_text("leverance", encoding="utf-8")
        return os.open(str(p), os.O_WRONLY), str(p)

    monkeypatch.setattr(b.tempfile, "mkstemp", _mkstemp)

    agent = {"agent_id": "a1", "provider": "codex-cli", "model": "default",
             "tool_policy": "default"}

    # ── 1. kørsel: sessionen skal kunne gemmes, ellers er der intet at genoptage
    b.run_task_cli(agent=agent, prompt="p", run_id="run-1")
    assert "--ephemeral" not in kommandoer[0], (
        "første kørsel var flygtig — så findes der ingen session at genoptage bagefter"
    )
    post = cp.cli_session_for_assignment(asg, provider="codex-cli")
    assert post is not None and post["session_id"] == "th_life", (
        "kørsel 1 gemte ikke sin native identitet på assignmentet"
    )

    # ── 2. kørsel (nyt run_id, samme assignment): den SKAL genoptage
    b.run_task_cli(agent=agent, prompt="p", run_id="run-2")
    assert kommandoer[1][1:4] == ["exec", "resume", "th_life"], (
        f"anden kørsel genoptog ikke den gemte session: {kommandoer[1][:5]}"
    )


# ── niveau 6: genoptag er en DOM, ikke et opslag (6/12-2026) ────────────────
#
# `cli_session_for_assignment` svarer «hvilken binding findes der». Det er ikke
# det samme som «må jeg bruge den». Tre former gør en binding ubrugelig, og alle
# tre var usynlige da opslaget filtrerede på provider alene.


def test_genoptag_afvises_naar_worktreet_er_et_andet(tmp_path):
    """En session skrevet i en mappe der ikke findes længere må ikke genoptages."""
    asg = f"asg-rod-{os.getpid()}-{time.monotonic_ns()}"
    gammel, ny = tmp_path / "gammelt-worktree", tmp_path / "nyt-worktree"
    gammel.mkdir()
    ny.mkdir()
    cp.bind_cli_session(
        "run-g", provider="codex-cli", session_id="th_g", root=str(gammel),
        fencing_token=5, assignment_id=asg,
    )
    dom = cp.cli_resume_decision(asg, provider="codex-cli", root=str(ny), fencing_token=6)
    assert dom["session_id"] == "", "en session fra et andet worktree blev genoptaget"
    assert dom["reason"] == "worktree_mismatch"


def test_genoptag_afvises_naar_et_nyere_run_ejer_leasen():
    """Lavere token = ældre kørsel. Den må ikke låne den nyeres session."""
    asg = f"asg-lease-{os.getpid()}-{time.monotonic_ns()}"
    cp.bind_cli_session(
        "run-ny", provider="codex-cli", session_id="th_ny", fencing_token=5,
        assignment_id=asg,
    )
    dom = cp.cli_resume_decision(asg, provider="codex-cli", fencing_token=3)
    assert dom["session_id"] == "", "en efternøler genoptog den nyere kørsels session"
    assert dom["reason"] == "lease_superseded"


def test_hoejere_token_genoptager_fordi_det_er_den_nye_koersel(tmp_path):
    """Den normale genoptagelse: det nye run har netop erhvervet leasen."""
    asg = f"asg-token-{os.getpid()}-{time.monotonic_ns()}"
    cp.bind_cli_session(
        "run-1", provider="codex-cli", session_id="th_1", fencing_token=5,
        root=str(tmp_path), assignment_id=asg,
    )
    dom = cp.cli_resume_decision(
        asg, provider="codex-cli", root=str(tmp_path), fencing_token=7,
    )
    assert dom["decision"] == "resume"
    assert dom["session_id"] == "th_1"
    assert dom["reason"] == ""


def test_tom_rod_er_utilstraekkeligt_bevis_ikke_en_tilladelse():
    """Ved ejerskab må tavshed ikke læses som ja — «unknown» er eget udfald.

    Reviewet 6/12-2026 vendte præmissen: en binding uden målt rod er ikke «ikke
    en anden mappe», den er UBEVIST. Et native genoptag hviler da på et
    ubesvaret spørgsmål, og vejen videre er checkpoint-recovery under et
    gyldigt mandat — ikke en frisk session der ser ud som en fortsættelse.
    """
    asg = f"asg-tom-{os.getpid()}-{time.monotonic_ns()}"
    cp.bind_cli_session(
        "run-t", provider="codex-cli", session_id="th_t", fencing_token=5,
        assignment_id=asg,
    )
    dom = cp.cli_resume_decision(asg, provider="codex-cli", root="", fencing_token=7)
    assert dom["decision"] == "insufficient", "en ubevist rod blev læst som tilladelse"
    assert dom["reason"] == "worktree_unmeasured"
    assert dom["session_id"] == ""


def test_afvist_genoptag_baeres_ud_i_resultatet(monkeypatch, tmp_path):
    """Et afvist genoptag skal kunne ses — ellers ligner det en fortsættelse."""
    from core.services import agent_cli_backend as b
    from core.services import cli_stream

    asg = f"asg-syn-{os.getpid()}-{time.monotonic_ns()}"
    andet = tmp_path / "andet-worktree"
    andet.mkdir()
    cp.bind_cli_session(
        "run-x", provider="codex-cli", session_id="th_x", root=str(andet),
        assignment_id=asg,
    )
    kommandoer: list[list[str]] = []
    # Den ÆGTE bygger skal fanges FØR monkeypatchen: hentes den inde i
    # attrappen, læses det allerede patchede modul-attribut, og attrappen kalder
    # sig selv i det uendelige. (Samme fejlform er ramt før i denne fil.)
    from core.services.agent_cli_backend import _command as ægte_command

    def _fang_command(provider, executable, model, root, prompt, **k):
        kommandoer.append(ægte_command(provider, executable, model, root, prompt, **k))
        return ["/bin/true"]

    def _mkstemp(**k):
        p = tmp_path / f"ud-{len(kommandoer)}.txt"
        p.write_text("leverance", encoding="utf-8")
        return os.open(str(p), os.O_WRONLY), str(p)

    monkeypatch.setattr(b, "resolve_executable", lambda p: "/bin/true")
    monkeypatch.setattr(b, "admission_reason", lambda p: "")
    monkeypatch.setattr(b, "_assignment", lambda aid: {"assignment_id": asg})
    monkeypatch.setattr(b, "_working_root", lambda agent, asg_: (str(tmp_path), False))
    monkeypatch.setattr(b, "_command", _fang_command)
    monkeypatch.setattr(b, "_codex_tool_items", lambda s: ([], []))
    monkeypatch.setattr(b, "_codex_terminal_failure", lambda s: None)
    monkeypatch.setattr(b.tempfile, "mkstemp", _mkstemp)
    monkeypatch.setattr(b.subprocess, "Popen", lambda *a, **k: _FakeProc(_Pipe("")))
    monkeypatch.setattr(
        cli_stream, "stream_process",
        lambda *a, **k: {"stdout": "", "stderr": "", "streamed": True, "timed_out": False,
                         "cancelled": False, "session_id": "", "session_persisted": False},
    )

    # (6/12-2026) Afvisningen er ikke længere et felt på et run der kørte
    # friskt alligevel. Den standser kørslen: et run der tavst starter forfra
    # ser ud som et run der fortsatte, og konflikten kræver en afgørelse.
    with pytest.raises(b.CliBackendError) as fejl:
        b.run_task_cli(
            agent={"agent_id": "a1", "provider": "codex-cli", "model": "default",
                   "tool_policy": "default"},
            prompt="p", run_id="run-syn",
        )
    assert fejl.value.error_code == "CLI_RESUME_CONFLICT"
    assert "worktree_mismatch" in str(fejl.value)
    assert kommandoer == [], "et afvist genoptag startede alligevel en proces"


def test_ubevist_genoptag_udskydes_i_stedet_for_at_gaettes(monkeypatch, tmp_path):
    """Utilstrækkeligt bevis er hverken en tilladelse eller et afslag.

    Reviewet 6/12-2026: tre udfald, ikke to. En binding hvis lease ikke kunne
    måles er ikke gyldig og ikke modstridende — native resume ville hvile på et
    ubesvaret spørgsmål. Ruten skal derfor starte friskt OG bære grunden ud, så
    checkpoint-recovery kan tage over under et gyldigt mandat.
    """
    from core.services import agent_cli_backend as b
    from core.services import cli_stream
    from core.services.agent_cli_backend import _command as ægte_command

    asg = f"asg-ubi-{os.getpid()}-{time.monotonic_ns()}"
    # Roden er målt og stemmer — det er LEASEN der ikke findes.
    cp.bind_cli_session(
        "run-u", provider="codex-cli", session_id="th_u", root=str(tmp_path),
        assignment_id=asg,
    )
    kommandoer: list[list[str]] = []

    def _fang_command(provider, executable, model, root, prompt, **k):
        kommandoer.append(ægte_command(provider, executable, model, root, prompt, **k))
        return ["/bin/true"]

    def _mkstemp(**k):
        p = tmp_path / f"ubi-{len(kommandoer)}.txt"
        p.write_text("leverance", encoding="utf-8")
        return os.open(str(p), os.O_WRONLY), str(p)

    monkeypatch.setattr(b, "resolve_executable", lambda p: "/bin/true")
    monkeypatch.setattr(b, "admission_reason", lambda p: "")
    monkeypatch.setattr(b, "_assignment", lambda aid: {"assignment_id": asg})
    monkeypatch.setattr(b, "_working_root", lambda agent, asg_: (str(tmp_path), False))
    monkeypatch.setattr(b, "_command", _fang_command)
    monkeypatch.setattr(b, "_codex_tool_items", lambda s: ([], []))
    monkeypatch.setattr(b, "_codex_terminal_failure", lambda s: None)
    monkeypatch.setattr(b.tempfile, "mkstemp", _mkstemp)
    monkeypatch.setattr(b.subprocess, "Popen", lambda *a, **k: _FakeProc(_Pipe("")))
    monkeypatch.setattr(
        cli_stream, "stream_process",
        lambda *a, **k: {"stdout": "", "stderr": "", "streamed": True, "timed_out": False,
                         "cancelled": False, "session_id": "", "session_persisted": False},
    )

    # (6/12-2026) Ubevist er ikke tilladelse — og nu heller ikke en frisk
    # session med en note. Der findes ingen checkpoint for denne session, så
    # recovery kan ikke bære konteksten videre; runnet standser i stedet for at
    # starte forfra som om intet var sket.
    with pytest.raises(b.CliBackendError) as fejl:
        b.run_task_cli(
            agent={"agent_id": "a1", "provider": "codex-cli", "model": "default",
                   "tool_policy": "default"},
            prompt="p", run_id="run-ubi",
        )
    assert fejl.value.error_code == "CLI_RESUME_UNRECOVERABLE"
    assert "lease_unmeasured" in str(fejl.value)
    assert "no_checkpoint" in str(fejl.value)
    assert kommandoer == [], "et ubevist genoptag startede alligevel en proces"


def test_ubevist_genoptag_genoptages_fra_checkpoint_naar_den_findes(monkeypatch, tmp_path):
    """``insufficient`` med et durable spor er en fortsættelse, ikke et stop.

    Kæden er assignment → binding → ``session_id`` → runde-checkpoint. Findes
    den, skal ruten lægge tilstanden foran opgaven og køre en frisk native
    session — og bære ``recovered_from_checkpoint`` ud, så ingen bagefter tror
    svaret byggede på en native fortsættelse der aldrig fandt sted.
    """
    from core.services import agent_cli_backend as b
    from core.services import cli_stream
    from core.services.agent_cli_backend import _command as ægte_command

    asg = f"asg-rec-{os.getpid()}-{time.monotonic_ns()}"
    sid = f"th_rec_{os.getpid()}_{time.monotonic_ns()}"
    cp.bind_cli_session(
        "run-rec", provider="codex-cli", session_id=sid, root=str(tmp_path),
        assignment_id=asg,
    )
    cp.save_checkpoint(
        run_id="run-rec-runde", session_id=sid, user_message="den oprindelige opgave",
        provider="codex-cli", model="default", round_index=4, phase="tools",
        exchanges=[{
            "role": "assistant", "content": "jeg naaede at laese filen",
            "tool_calls": [{"name": "read_file"}],
            "results": [{"content": "filens indhold"}],
        }],
        partial_text="delvist svar",
    )
    kommandoer: list[dict] = []

    def _fang_command(provider, executable, model, root, prompt, **k):
        kommandoer.append({
            "argv": ægte_command(provider, executable, model, root, prompt, **k),
            "prompt": prompt,
        })
        return ["/bin/true"]

    def _mkstemp(**k):
        p = tmp_path / f"rec-{len(kommandoer)}.txt"
        p.write_text("leverance", encoding="utf-8")
        return os.open(str(p), os.O_WRONLY), str(p)

    monkeypatch.setattr(b, "resolve_executable", lambda p: "/bin/true")
    monkeypatch.setattr(b, "admission_reason", lambda p: "")
    monkeypatch.setattr(b, "_assignment", lambda aid: {"assignment_id": asg})
    monkeypatch.setattr(b, "_working_root", lambda agent, asg_: (str(tmp_path), False))
    monkeypatch.setattr(b, "_command", _fang_command)
    monkeypatch.setattr(b, "_codex_tool_items", lambda s: ([], []))
    monkeypatch.setattr(b, "_codex_terminal_failure", lambda s: None)
    monkeypatch.setattr(b.tempfile, "mkstemp", _mkstemp)
    monkeypatch.setattr(b.subprocess, "Popen", lambda *a, **k: _FakeProc(_Pipe("")))
    monkeypatch.setattr(
        cli_stream, "stream_process",
        lambda *a, **k: {"stdout": "", "stderr": "", "streamed": True, "timed_out": False,
                         "cancelled": False, "session_id": "", "session_persisted": False},
    )

    ud = b.run_task_cli(
        agent={"agent_id": "a1", "provider": "codex-cli", "model": "default",
               "tool_policy": "default"},
        prompt="p", run_id="run-rec-nyt",
    )
    # Ingen native fortsættelse: leasen kunne ikke måles, så resume_id er tom.
    assert kommandoer[0]["argv"][1] != "resume", "et ubevist genoptag blev gennemført"
    # Men den durable tilstand er båret ind i opgaven.
    assert "Seneste agentic checkpoint" in kommandoer[0]["prompt"]
    assert "den oprindelige opgave" in kommandoer[0]["prompt"]
    assert ud.get("recovered_from_checkpoint") == "run-rec-runde"
    assert "resumed_from_session" not in ud


# ── niveau 6: skrivesiden — et afbrudt run efterlader et målt spor (6/12-2026) ─
#
# Læsesiden fandtes, men ingen skrev. Testen her går gennem en ÆGTE lokal
# subprocess der dør med exit 3: rigtig Popen, rigtig strøm, rigtig exit-kode.
# Den måler at sporet bagefter indeholder det der FAKTISK skete — ikke det
# agenten påstod — og at et nyt run kan genoptage fra det.


def test_afbrudt_subprocess_efterlader_et_maal_arbejdscheckpoint(tmp_path, monkeypatch):
    """Afbrudt run → målt checkpoint → nyt run genoptager fra det."""
    import subprocess

    from core.services import agent_cli_backend as b
    from core.services import cli_stream
    from core.services.agent_cli_backend import _command as ægte_command

    # Et rigtigt git-worktree med én ændret fil: målingen skal have noget at
    # finde, ellers beviser testen kun at git kan svare «rent».
    repo = tmp_path / "worktree"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=str(repo), check=True)
    (repo / "ændret.py").write_text("x = 1\n", encoding="utf-8")

    asg = f"asg-abort-{os.getpid()}-{time.monotonic_ns()}"
    sid = f"th_abort_{os.getpid()}_{time.monotonic_ns()}"
    mandat = "ret knækket i parseren og kør testene"

    # Ægte subprocess: skriver sin native identitet på første linje og dør med 3.
    døende = [
        "/bin/sh", "-c",
        f"echo '{{\"type\": \"thread.started\", \"thread_id\": \"{sid}\"}}'; exit 3",
    ]
    monkeypatch.setattr(b, "resolve_executable", lambda p: "/bin/true")
    monkeypatch.setattr(b, "admission_reason", lambda p: "")
    monkeypatch.setattr(b, "_assignment", lambda aid: {"assignment_id": asg})
    monkeypatch.setattr(b, "_working_root", lambda agent, asg_: (str(repo), True))
    monkeypatch.setattr(b, "_command", lambda *a, **k: døende)
    out1 = tmp_path / "out1.txt"
    out1.write_text("", encoding="utf-8")

    def _mkstemp1(**k):
        return os.open(str(out1), os.O_WRONLY), str(out1)

    monkeypatch.setattr(b.tempfile, "mkstemp", _mkstemp1)

    with pytest.raises(b.CliBackendError):
        b.run_task_cli(
            agent={"agent_id": "a1", "provider": "codex-cli", "model": "default",
                   "tool_policy": "worktree-write"},
            prompt=mandat, run_id=f"run-abort-{os.getpid()}",
        )

    post = cp.latest_for_session(sid)
    assert post is not None, "det afbrudte run efterlod intet checkpoint"
    ev = post.get("evidence") or {}
    assert post["phase"] == "aborted"
    assert ev.get("abort_reason") == "exit_3"
    # Mandatet er bevaret ORDRET — kravet er ikke verificeret opfyldt, og
    # checkpointet må ikke antyde at det er.
    assert post["user_message"] == mandat
    # Filerne er MÅLT i worktreen, ikke refereret fra agentens tekst.
    assert ev.get("files_measured") is True
    assert any("ændret.py" in f for f in ev.get("changed_files") or []), (
        f"worktreens ændring blev ikke målt: {ev.get('changed_files')!r}"
    )
    # Strømmen kunne læses (thread.started), så sporet er målt — ikke tomt.
    assert ev.get("stream_parsed") is True

    # ── kørsel 2: nyt run_id, samme assignment → recovery fra sporet ─────────
    kommandoer: list[str] = []

    def _fang_command(provider, executable, model, root, prompt, **k):
        kommandoer.append(prompt)
        return ["/bin/true"]

    out2 = tmp_path / "out2.txt"
    out2.write_text("leverance", encoding="utf-8")

    def _mkstemp2(**k):
        return os.open(str(out2), os.O_WRONLY), str(out2)

    monkeypatch.setattr(b, "_command", _fang_command)
    monkeypatch.setattr(b.tempfile, "mkstemp", _mkstemp2)
    monkeypatch.setattr(b, "_codex_tool_items", lambda s: ([], []))
    monkeypatch.setattr(b, "_codex_terminal_failure", lambda s: None)
    monkeypatch.setattr(b.subprocess, "Popen", lambda *a, **k: _FakeProc(_Pipe("")))
    monkeypatch.setattr(
        cli_stream, "stream_process",
        lambda *a, **k: {"stdout": "", "stderr": "", "streamed": True, "timed_out": False,
                         "cancelled": False, "session_id": "", "session_persisted": False},
    )

    ud = b.run_task_cli(
        agent={"agent_id": "a1", "provider": "codex-cli", "model": "default",
               "tool_policy": "worktree-write"},
        prompt="p", run_id=f"run-efter-{os.getpid()}",
    )
    # Ingen native fortsættelse: leasen kunne ikke måles i testen.
    assert kommandoer, "ruten byggede ingen kommando"
    assert not kommandoer[0].startswith("p"), "prompten blev ikke udvidet med sporet"
    # Men det målte spor er båret ind i opgaven.
    assert "Seneste agentic checkpoint" in kommandoer[0]
    assert mandat in kommandoer[0]
    assert "ændrede filer (målt)" in kommandoer[0], (
        f"de målte filer nåede ikke ind i genoptaget: {kommandoer[0][:400]!r}"
    )
    assert ud.get("recovered_from_checkpoint"), "genoptaget blev ikke båret ud i resultatet"



def test_newer_fence_can_take_over_same_session_and_old_owner_cannot_clear(monkeypatch):
    """The same native session may be continued under a newer assignment lease."""
    state = {}
    monkeypatch.setattr(cp, "load_json", lambda key, default: state.get(key, default))
    monkeypatch.setattr(cp, "save_json", lambda key, value: state.__setitem__(key, value))
    assert cp.bind_cli_session("run-same", provider="codex-cli", session_id="thread-1",
                               assignment_id="asg-1", lease="asg-1#3", fencing_token=3)
    assert cp.bind_cli_session("run-same", provider="codex-cli", session_id="thread-1",
                               assignment_id="asg-1", lease="asg-1#4", fencing_token=4)
    binding = cp.cli_session_for_run("run-same")
    assert binding["fencing_token"] == 4 and binding["lease"] == "asg-1#4"
    cp.clear_cli_session("run-same", lease="asg-1#3")
    assert cp.cli_session_for_run("run-same")["fencing_token"] == 4


@pytest.mark.parametrize("override", [
    {"assignment_id": "asg-other"}, {"provider": "claude-cli"}, {"root": "/other"},
    {"fencing_token": 2}, {"lease": ""},
])
def test_same_session_rejects_wrong_scope_or_stale_fence(monkeypatch, override):
    state = {}
    monkeypatch.setattr(cp, "load_json", lambda key, default: state.get(key, default))
    monkeypatch.setattr(cp, "save_json", lambda key, value: state.__setitem__(key, value))
    first = {"provider": "codex-cli", "session_id": "thread-1", "root": "/work",
             "assignment_id": "asg-1", "lease": "asg-1#3", "fencing_token": 3}
    assert cp.bind_cli_session("run-scope", **first)
    second = {**first, "lease": "asg-1#4", "fencing_token": 4, **override}
    assert cp.bind_cli_session("run-scope", **second) is False
    assert cp.cli_session_for_run("run-scope")["lease"] == "asg-1#3"
