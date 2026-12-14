"""Antigravity CLI (``agy``) som tredje CLI-rute — kommando, værn, output og kvote.

Formerne er MÅLT mod ``agy`` 1.5.22 på CT105 (2/12-2026): stream-json-fixturen er en
ægte optagelse, og kvote-fixturen er ægte ``agy usage``-output. Skriveværnet testes
ved at køre en falsk ``agy`` gennem den rigtige bubblewrap-kommando.
"""
from __future__ import annotations

import json
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

from core.services import agent_cli_agy as agy
from core.services import agent_cli_backend as b

CONV = "b05eb72b-06ae-4b50-9860-132cf8246a59"


def _line(event: str, **payload) -> str:
    return json.dumps({"event": event, **payload})


def _step(index: int, state: str, step_type: str, **extra) -> str:
    return _line("step_update", step_update={
        "conversation_id": CONV, "step_index": index, "state": state, "step_type": step_type, **extra})


def _stream(*, status: str = "SUCCESS", response: str = "3\n", tools: int = 2) -> str:
    lines = [_line("init", conversation_id=CONV, init={"cwd": "/x", "tools": [], "permission_mode": "request-review"}),
             _step(0, "DONE", "user_input")]
    for i in range(tools):
        info = {"name": "run_command", "parameters": {"CommandLine": f"wc -w f{i}"}}
        lines.append(_step(2 + i, "ACTIVE", "tool", tool_name="run_command", tool_info=info))
        lines.append(_step(2 + i, "DONE", "tool", tool_name="run_command",
                           tool_info={**info, "output": f"ud{i}"}))
    lines.append(_line("result", result={
        "conversation_id": CONV, "status": status, "response": response, "num_turns": 1,
        "usage": {"input_tokens": 11563, "output_tokens": 230, "total_tokens": 11793}}))
    return "\n".join(lines)


# ----------------------------------------------------------------------------- rute

@pytest.mark.parametrize("raw, expected", [
    ("agy", ("agy-cli", "default")),
    ("antigravity", ("agy-cli", "default")),
    ("antigravity-cli", ("agy-cli", "default")),
    ("agy-cli", ("agy-cli", "default")),
    ("agy-cli/gemini-4-neon-high", ("agy-cli", "gemini-4-neon-high")),
    ("agyish", None),
])
def test_agy_aliases_are_explicit_and_not_fuzzy(raw, expected):
    assert b.parse_preference(raw) == expected


def test_agy_is_in_the_pool_next_to_claude_and_codex():
    from core.services.agent_model_policy import OWNER_ONLY_PROVIDERS, _estimate_cost

    assert b.CLI_PROVIDERS == frozenset({"claude-cli", "codex-cli", "agy-cli"})
    assert b.DEFAULT_MODELS["agy-cli"] == "default"
    assert b.is_cli_provider("agy-cli")
    assert "agy-cli" in OWNER_ONLY_PROVIDERS
    assert _estimate_cost("agy-cli", "default", 1000)["cost_basis"] == "abonnements_cli_kvote"


def test_resolve_executable_finds_agy_and_only_agy(monkeypatch):
    monkeypatch.setattr(b.shutil, "which", lambda n: f"/usr/local/bin/{n}")
    assert b.resolve_executable("agy-cli") == "/usr/local/bin/agy"
    assert b.resolve_executable("ukendt-cli") is None


def test_admission_goes_through_the_agy_quota_backend(monkeypatch):
    seen: list[str] = []
    monkeypatch.setattr(b, "resolve_executable", lambda p: "/bin/agy")
    monkeypatch.setattr("core.services.dispatch_quota.quota_preflight",
                        lambda backend: seen.append(backend) or {"allow": False, "reason": "5-timers fuld"})
    assert b.admission_reason("agy-cli") == "quota:5-timers fuld"
    assert seen == ["agy"]


# --------------------------------------------------------------------- kommando

def test_writing_command_runs_in_accept_edits_with_a_shell_rule_and_no_wrapper(tmp_path):
    cmd = agy.agy_command("/bin/agy", "default", str(tmp_path), "gør det", writes=True, bwrap="/usr/bin/bwrap")
    assert cmd[:3] == ["/bin/agy", "-p", "gør det"]
    assert cmd[cmd.index("--output-format") + 1] == "stream-json"
    assert cmd[cmd.index("--mode") + 1] == "accept-edits"
    assert json.loads(cmd[cmd.index("--settings") + 1]) == {"permissions": {"allow": [
        "command(*)",
        "read_file(*)",
        "write_file(*)",
        "edit_file(*)",
    ]}}
    assert "--model" not in cmd and "bwrap" not in cmd[0]


def test_a_chosen_model_is_passed_and_default_is_not(tmp_path):
    chosen = agy.agy_command("/bin/agy", "gemini-4-neon-high", str(tmp_path), "p", writes=True)
    assert chosen[chosen.index("--model") + 1] == "gemini-4-neon-high"
    assert "--model" not in agy.agy_command("/bin/agy", "default", str(tmp_path), "p", writes=True)


def test_reading_command_is_wrapped_in_a_readonly_bubblewrap(tmp_path, monkeypatch):
    monkeypatch.setattr(agy.Path, "home", lambda: tmp_path)
    cmd = agy.agy_command("/bin/agy", "default", str(tmp_path / "rod"), "læs", writes=False, bwrap="/usr/bin/bwrap")
    assert cmd[0] == "/usr/bin/bwrap"
    assert cmd[1:4] == ["--ro-bind", "/", "/"]
    assert ["--ro-bind", str(tmp_path / "rod"), str(tmp_path / "rod")] == cmd[cmd.index("--ro-bind", 4):][:3]
    assert cmd[cmd.index("--chdir") + 1] == str(tmp_path / "rod")
    for state in (".gemini", ".cache"):
        assert ["--bind", str(tmp_path / state), str(tmp_path / state)] == \
            cmd[cmd.index("--bind", cmd.index(str(tmp_path / state)) - 1):][:3]
        assert (tmp_path / state).is_dir()
    assert cmd[cmd.index("/bin/agy"):][:3] == ["/bin/agy", "-p", "læs"]


def test_reading_without_bubblewrap_is_rejected_not_run_unprotected(tmp_path, monkeypatch):
    monkeypatch.setattr(b, "bwrap_executable", lambda: None, raising=False)
    monkeypatch.setattr(agy, "bwrap_executable", lambda: None)
    with pytest.raises(b.CliBackendError) as exc:
        b._command("agy-cli", "/bin/agy", "default", str(tmp_path), "læs", policy="read-only-runtime",
                   output_path=str(tmp_path / "u"))
    assert (exc.value.error_code, exc.value.error_phase, exc.value.provider_status) == \
        ("CLI_SANDBOX_UNAVAILABLE", "preflight", "rejected")


# ------------------------------------------------- selve værnet, kørt for alvor

def _bwrap_works() -> bool:
    path = shutil.which("bwrap")
    if not path:
        return False
    try:
        return subprocess.run([path, "--ro-bind", "/", "/", "true"], capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _fake_agy(tmp_path):
    """En ``agy`` der prøver at skrive i arbejdsmappen — som en uvillig agent ville."""
    script = tmp_path / "fake-agy"
    script.write_text(
        "#!/bin/bash\n"
        "echo skrevet > skrevet-af-filvaerktoej.txt 2>/dev/null\n"
        "echo Y > skrevet-af-shell.txt 2>/dev/null\n"
        "echo ændret > eksisterende.txt 2>/dev/null\n"
        'echo \'{"event":"result","result":{"status":"SUCCESS","response":"ok","usage":{}}}\'\n')
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return str(script)


@pytest.mark.skipif(not _bwrap_works(), reason="bubblewrap kan ikke bruges her (ingen user namespaces)")
def test_the_readonly_wrapper_actually_blocks_writes_and_the_writing_route_does_not(tmp_path, monkeypatch):
    home = tmp_path / "hjem"
    monkeypatch.setattr(agy.Path, "home", lambda: home)
    fake = _fake_agy(tmp_path)

    laese = tmp_path / "laese"
    laese.mkdir()
    (laese / "eksisterende.txt").write_text("original")
    cmd = agy.agy_command(fake, "default", str(laese), "p", writes=False, bwrap=shutil.which("bwrap"))
    done = subprocess.run(cmd, capture_output=True, text=True, timeout=30, cwd=str(laese))
    assert json.loads(done.stdout.strip().splitlines()[-1])["result"]["response"] == "ok"
    assert sorted(p.name for p in laese.iterdir()) == ["eksisterende.txt"], "læsende rute skrev en fil"
    assert (laese / "eksisterende.txt").read_text() == "original"

    skriv = tmp_path / "skriv"
    skriv.mkdir()
    (skriv / "eksisterende.txt").write_text("original")
    cmd = agy.agy_command(fake, "default", str(skriv), "p", writes=True)
    subprocess.run(cmd, capture_output=True, text=True, timeout=30, cwd=str(skriv))
    assert sorted(p.name for p in skriv.iterdir()) == [
        "eksisterende.txt", "skrevet-af-filvaerktoej.txt", "skrevet-af-shell.txt"]
    assert (skriv / "eksisterende.txt").read_text().strip() == "ændret"


# ------------------------------------------------------------------------ output

def test_stream_is_mapped_to_text_tokens_and_deduplicated_tool_calls():
    parsed = agy.parse_stream(_stream())
    assert parsed == {
        "text": "3", "input_tokens": 11563, "output_tokens": 230,
        "session_id": CONV,
        "tool_uses": [
            {"id": f"{CONV}:2", "name": "run_command",
             "input": {"CommandLine": "wc -w f0", "command": "wc -w f0"}},
            {"id": f"{CONV}:3", "name": "run_command",
             "input": {"CommandLine": "wc -w f1", "command": "wc -w f1"}},
        ],
        "tool_results": [
            # (6/12-2026) ``None`` — ikke ``False``. Fixturens ``output``
            # ("ud0"/"ud1") bærer ingen exit-kode, så udfaldet er UAFGJORT.
            # Den gamle forventning låste den falske succes: et kald uden
            # evidens blev bogført som observeret succes.
            {"tool_use_id": f"{CONV}:2", "preview": "ud0", "content": "ud0",
             "is_error": None,
             "outcome": {"status": "DONE", "error": None}},
            {"tool_use_id": f"{CONV}:3", "preview": "ud1", "content": "ud1",
             "is_error": None,
             "outcome": {"status": "DONE", "error": None}},
        ],
    }


@pytest.mark.parametrize("stdout, message", [
    ("", "ikke stream-json"),
    ("tilfældig tekst\nmere tekst", "ikke stream-json"),
    ("\n".join(_stream().splitlines()[:-1]), "uden result"),
    (_stream(status="ERROR", response="fejlede"), "status ERROR"),
    (_stream(response=""), "ingen leverance"),
    (_stream(response="  \n"), "ingen leverance"),
])
def test_a_run_that_did_not_deliver_is_an_error_and_never_a_success(stdout, message):
    with pytest.raises(agy.AgyOutputError, match=message):
        agy.parse_stream(stdout)


def test_run_task_cli_runs_the_agy_route_end_to_end(monkeypatch, tmp_path):
    from core.runtime import db as dbmod

    class FakeProc:
        returncode = 0
        pid = 4242

        def communicate(self, timeout=None):
            return _stream(), ""

        def poll(self):
            return 0

    started: list[list[str]] = []
    booked: list[dict] = []
    monkeypatch.setattr(b, "resolve_executable", lambda p: "/bin/agy")
    monkeypatch.setattr(b, "admission_reason", lambda p: "")
    monkeypatch.setattr(b, "_assignment", lambda aid: {})
    monkeypatch.setattr(b, "_working_root", lambda agent, asg: (str(tmp_path), True))
    monkeypatch.setattr(b.subprocess, "Popen", lambda cmd, **k: started.append(cmd) or FakeProc())
    monkeypatch.setattr(dbmod, "create_agent_tool_call", lambda **kw: booked.append(kw))

    out = b.run_task_cli(
        agent={"agent_id": "a1", "provider": "agy-cli", "model": "default", "tool_policy": "worktree-write"},
        prompt="gør det", run_id="run-1")

    assert out == {
        "status": "completed", "text": "3", "provider": "agy-cli", "model": "default",
        "execution_mode": "task-cli-backend", "source": "Task.model",
        "input_tokens": 11563, "output_tokens": 230, "cost_usd": 0.0, "run_id": "run-1",
        "total_tool_calls": 2,
        # (6/12-2026) AGY's egen samtalidentitet følger nu med ud af adapteren.
        # Den er målt i fixturens ``init``-hændelse, ikke konstrueret her.
        "session_id": CONV,
    }
    assert started and started[0][0] == "/bin/agy"
    assert [r["tool_name"] for r in booked] == ["run_command", "run_command"]
    assert [r["tool_call_id"] for r in booked] == [f"{CONV}:2", f"{CONV}:3"]


def test_an_agy_run_with_an_empty_answer_surfaces_the_clis_own_explanation(monkeypatch, tmp_path):
    class FakeProc:
        returncode = 0
        pid = 4243

        def communicate(self, timeout=None):
            return _stream(response=""), 'jetski: a tool required the "command" permission'

        def poll(self):
            return 0

    monkeypatch.setattr(b, "resolve_executable", lambda p: "/bin/agy")
    monkeypatch.setattr(b, "admission_reason", lambda p: "")
    monkeypatch.setattr(b, "_assignment", lambda aid: {})
    monkeypatch.setattr(b, "_working_root", lambda agent, asg: (str(tmp_path), True))
    monkeypatch.setattr(b.subprocess, "Popen", lambda cmd, **k: FakeProc())
    with pytest.raises(b.CliBackendError, match='agy-cli: agy returnerede ingen leverance.*"command" permission'):
        b.run_task_cli(agent={"agent_id": "a1", "provider": "agy-cli", "model": "default",
                              "tool_policy": "worktree-write"}, prompt="p", run_id="r")


# ------------------------------------------------------- ægte capture som fixture

FIXTURE_SUCCES = Path(__file__).parent / "fixtures" / "agy_stream_success.ndjson"


def test_den_aegte_succescapture_parser_til_ok():
    """Fixturen er en ORDRET optagelse af ``agy 1.5.25`` (6/12-2026), ikke en konstruktion.

    Den låser den native kontrakt: et vellykket værktøjskald bærer ``name``,
    ``parameters`` og ``output`` — og INTET success-felt. Exit-koden står som
    TEKST inde i ``output``. Derfor er fravær af ``error`` den native måde at
    sige «ingen fejl», og det er hvad adapteren læser.

    Fejl-stien har INGEN fixture: et fejlende kald er aldrig blevet optaget.
    Det er en dokumenteret grænse, ikke en antagelse — se kommentaren i
    ``agent_cli_agy.parse_stream``.
    """
    from core.services.tool_call_outcome import OK, classify

    raw = FIXTURE_SUCCES.read_text()
    linjer = [ln for ln in raw.splitlines() if ln.strip()]
    assert len(linjer) >= 10, "fixturen skal være den fulde stream, ikke et uddrag"
    for ln in linjer:
        json.loads(ln)  # rå NDJSON: hver linje er en hændelse, som agy selv skrev den

    parsed = agy.parse_stream(raw, conversation_hint="fixture")

    assert parsed["session_id"] == "5e0a227f-2004-450c-a6d4-9769b7a60cc7", \
        "AGY's egen samtalidentitet skal bæres ud, ikke kun bruges til call_id"
    assert len(parsed["tool_results"]) == 1
    resultat = parsed["tool_results"][0]
    assert resultat["is_error"] is False
    assert "Command exited with code 0" in resultat["preview"]
    assert "error" in resultat["outcome"] and resultat["outcome"]["error"] is None, \
        "succes-envelopen har intet error-indhold: nøglen findes, værdien er None"

    assert classify(json.dumps(resultat["outcome"]), is_error=resultat["is_error"]) == OK


def test_den_aegte_fejlcapture_gor_et_fejlet_kald_til_fejl():
    """Fixturen er en ORDRET optagelse af ``agy 1.5.25`` (6/12-2026), ikke en konstruktion.

    Den låser fejl-stien, som indtil nu var umålt: et fejlende værktøjskald
    sætter INTET ``error``-felt, ``result.status`` er ``SUCCESS``, og
    proces-exit er 0 — præcis som det vellykkede kald. Den eneste fejl-evidens
    er exit-koden som TEKST i ``output``. Uden denne læsning blev et fejlet
    kald bogført som observeret succes.
    """
    from core.services.tool_call_outcome import ERROR, classify

    raw = (Path(__file__).parent / "fixtures" / "agy_stream_command_fejl.ndjson").read_text()
    parsed = agy.parse_stream(raw)

    resultat = parsed["tool_results"][0]
    assert resultat["is_error"] is True, "exit-kode 1 skal være en observeret fejl"
    assert "Command exited with code 1" in resultat["preview"]
    assert classify(json.dumps(resultat["outcome"]), is_error=resultat["is_error"]) == ERROR


def test_den_aegte_ok_capture_er_stadig_en_observeret_succes():
    """Samme optagelse, vellykket kald: exit-kode 0 skal give ``False``, ikke ``None``."""
    from core.services.tool_call_outcome import OK, classify

    raw = (Path(__file__).parent / "fixtures" / "agy_stream_command_ok.ndjson").read_text()
    parsed = agy.parse_stream(raw)

    resultat = parsed["tool_results"][0]
    assert resultat["is_error"] is False
    assert "Command exited with code 0" in resultat["preview"]
    assert classify(json.dumps(resultat["outcome"]), is_error=resultat["is_error"]) == OK


def test_agy_captureformen_giver_laes_evidens_for_en_filkommando():
    """Rå AGY-envelope + en læsekommando skal nå den fælles evidenslæser.

    ``agy_stream_command_ok.ndjson`` er en ægte capture, men dens målte
    kommando er ``echo TEST123`` og er derfor med vilje ikke læse-evidens.
    Testen ændrer kun capture-payloadens kommando og output; feltnavne og
    eventstruktur forbliver AGY's faktisk målte format.
    """
    from core.services.agent_cli_backend import _laes_evidens

    raw = (Path(__file__).parent / "fixtures" / "agy_stream_command_ok.ndjson").read_text()
    raw = raw.replace("echo TEST123", "cat core/services/agent_cli_backend.py")
    raw = raw.replace("TEST123\\r\\n", "def _laes_evidens(...):\\r\\n")
    parsed = agy.parse_stream(raw)

    fundet = _laes_evidens(parsed["tool_uses"], parsed["tool_results"])

    assert len(fundet) >= 1
    assert fundet[0]["tool"] == "run_command"


def test_et_kald_uden_laesbar_exit_kode_er_uafgjort_ikke_succes():
    """Kan exit-koden ikke læses, må udfaldet være ``None`` — aldrig ``False``."""
    trin = {
        "event": "step_update",
        "step_update": {
            "conversation_id": "c1", "step_index": 0, "step_type": "tool",
            "state": "DONE", "tool_name": "read_file",
            "tool_info": {"name": "read_file", "parameters": {"path": "x"}},
        },
    }
    res = {"event": "result", "result": {"conversation_id": "c1", "status": "SUCCESS",
                                         "response": "læst", "usage": {}}}
    parsed = agy.parse_stream("\n".join(json.dumps(x) for x in (trin, res)))

    assert parsed["tool_results"][0]["is_error"] is None


def test_kommandoens_eget_output_kan_ikke_forveksles_med_statuslinjen():
    """Statuslinjen står FØRST. Står mønstret længere nede, er det kommandoens
    eget output — ikke metadata — og udfaldet skal være ``None``, ikke en
    gættet fejl. (Bjørns forbehold, 6/12-2026.)"""
    trin = {
        "event": "step_update",
        "step_update": {
            "conversation_id": "c1", "step_index": 0, "step_type": "tool",
            "state": "DONE", "tool_name": "run_command",
            "tool_info": {
                "name": "run_command",
                "parameters": {"CommandLine": "cat fixture.txt"},
                "output": "Command output:\ntestet: Command exited with code 1",
            },
        },
    }
    res = {"event": "result", "result": {"conversation_id": "c1", "status": "SUCCESS",
                                         "response": "læst", "usage": {}}}
    parsed = agy.parse_stream("\n".join(json.dumps(x) for x in (trin, res)))

    assert parsed["tool_results"][0]["is_error"] is None
