from __future__ import annotations

import json

import pytest


def test_cli_aliases_are_explicit_and_not_fuzzy():
    from core.services.agent_cli_backend import parse_preference

    assert parse_preference("claude-code") == ("claude-cli", "default")
    assert parse_preference("codex-cli/gpt-5.4") == ("codex-cli", "gpt-5.4")
    assert parse_preference("claudish") is None


def test_codex_command_uses_task_root_and_native_sandbox(tmp_path):
    from core.services.agent_cli_backend import _command

    out = str(tmp_path / "out")
    cmd = _command("codex-cli", "/bin/codex", "default", str(tmp_path), "gør det",
                   policy="worktree-write", output_path=out)
    assert cmd[:2] == ["/bin/codex", "exec"]
    assert cmd[cmd.index("-C") + 1] == str(tmp_path)
    assert cmd[cmd.index("--sandbox") + 1] == "workspace-write"
    assert "--json" in cmd
    # (6/12-2026) Testen krævede tidligere `--ephemeral` og låste dermed fejlen
    # fast: en flygtig FØRSTE kørsel efterlader ingen session, så
    # `codex exec resume` har intet at genoptage. Flaget må ikke være med.
    assert "--ephemeral" not in cmd, "første kørsel skal persistere sin session"
    assert "--model" not in cmd


def test_claude_command_is_restricted_and_writing_routes_have_shell(tmp_path):
    """Skrivende CLI-ruter har shell; læsende har den ikke.

    Denne test hed tidligere ``..._has_no_shell`` og krævede ``Bash not in tools``
    for ``worktree-write``. Den var skrevet før 14/11-2026 og fæstnede et forbud
    Bjørn aldrig havde givet: ``dec_6a234cd30460`` handler om *researcher til
    git-historik* og er ``revoked`` — den blev læst som et bredere forbud.

    Bjørn ophævede begrænsningen 14/11-2026 («giv claude wt_bash»). Prisen for
    den var målt: to agenter afleverede kode uden at køre én test, og en tredje
    skrev 19 filer med typecheck-fejl som ingen kunne se. En skrivende agent uden
    shell kan ikke verificere sit eget arbejde — dens «færdig» dækker kun over at
    den skrev noget.

    ``--restricted`` er ikke i sig selv en shell-grænse: den fjerner Bash KUN når
    ``--tools`` ikke nævner det. Derfor skal fraværet fæstnes eksplicit for de
    læsende ruter (se ``tests/test_agent_cli_policy.py``), ikke opnås ved at
    fjerne værktøjet fra de skrivende.
    """
    from core.services.agent_cli_backend import _command

    cmd = _command("claude-cli", "/bin/claude", "sonnet", str(tmp_path), "gør det",
                   policy="worktree-write", output_path=str(tmp_path / "unused"))
    assert "--restricted" in cmd and "--permission-prompts" in cmd
    tools = cmd[cmd.index("--tools") + 1]
    assert "Edit" in tools and "Write" in tools
    # Skrivende rute: shell er med, ellers kan agenten ikke køre sine egne tests.
    assert "Bash" in tools, (
        "den skrivende rute mistede shell — så kan dens agent ikke køre de tests "
        "den selv skrev, og dens «færdig» dækker kun over at den skrev noget"
    )
    # `--tools` giver værktøjet, `--allowedTools` giver tilladelsen. Uden den
    # anden afvises hvert Bash-kald uden for CLI'ens egen sikre liste — målt
    # 14/11-2026: agenten kunne køre `echo` men ikke `&&` eller vitest.
    assert cmd[cmd.index("--allowedTools") + 1] == "Bash"
    assert cmd[cmd.index("--permission-mode") + 1] == "acceptEdits"
    assert cmd[cmd.index("--model") + 1] == "sonnet"

    # Læsende rute: shell er MED (rettet 24/11-2026), men skriveforbuddet bæres
    # af `--permission-mode plan` i stedet for af en manglende værktøjsliste.
    # Uden flaget ville ruten være reelt skrivende i hovedrepoet, fordi
    # `_working_root` peger på PROJECT_ROOT for alle ikke-skrivende ruter.
    læsende = _command("claude-cli", "/bin/claude", "sonnet", str(tmp_path), "vurdér",
                       policy="read-only-runtime", output_path=str(tmp_path / "unused"))
    læsende_tools = læsende[læsende.index("--tools") + 1]
    assert "Bash" in læsende_tools, (
        "læsende rute mistede shell — så kan en researcher ikke måle noget, mens "
        "en codex-researcher med samme rolle kan (--sandbox read-only)"
    )
    assert læsende[læsende.index("--permission-mode") + 1] == "plan"
    assert "--allowedTools" not in læsende


def test_cli_prompt_translates_the_workers_virtual_work_path():
    from core.services.agent_cli_backend import _prompt

    result = _prompt(
        "Runtime boundary: your workspace root is /work. Use absolute paths inside that root; done.",
        writes=True,
    )
    assert "workspace root is /work" not in result
    assert "current working directory" in result


def test_claude_json_result_is_mapped_to_runtime_shape():
    from core.services.agent_cli_backend import _claude_text

    text, inp, out = _claude_text(json.dumps({
        "result": "færdig", "usage": {"input_tokens": 12, "output_tokens": 3},
    }))
    assert (text, inp, out) == ("færdig", 12, 3)


def test_cli_quota_failure_is_typed_and_explicit():
    from core.services.agent_cli_backend import _cli_failure

    exc = _cli_failure(
        "codex-cli", 1, "", "You've hit your usage limit. Try again later.")
    assert exc.error_code == "CLI_QUOTA_EXHAUSTED"
    assert exc.error_phase == "provider"
    assert exc.provider_status == "quota_exhausted"
    assert "kvote" in str(exc)


def test_cli_non_quota_failure_stays_a_backend_failure():
    from core.services.agent_cli_backend import _cli_failure

    exc = _cli_failure("claude-cli", 2, "", "invalid command line option")
    assert exc.error_code == "CLI_BACKEND_FAILED"
    assert exc.provider_status == "failed"


def test_codex_failure_prefers_terminal_error_over_stderr():
    from core.services.agent_cli_backend import _cli_failure

    stdout = json.dumps({"type": "turn.failed", "error": {
        "message": "model_not_found: gpt-5.4 is not supported"}})
    exc = _cli_failure("codex-cli", 1, stdout, "WARNING: unrelated startup warning")
    assert "model_not_found" in str(exc)
    assert exc.error_code == "CLI_BACKEND_FAILED"


def test_codex_failure_preserves_stderr_when_no_terminal_error():
    from core.services.agent_cli_backend import _cli_failure

    exc = _cli_failure("codex-cli", 1, '{"type":"thread.started"}', "invalid option")
    assert "invalid option" in str(exc)


def test_codex_rejects_account_unsupported_model_before_quota(monkeypatch):
    import core.services.agent_cli_backend as b

    monkeypatch.setattr(b, "resolve_executable", lambda p: "/bin/codex")
    monkeypatch.setattr("core.services.dispatch_quota.quota_preflight",
                        lambda backend, model: {"allow": True, "reason": ""})
    assert b.admission_reason("codex-cli", "gpt-5.4") == "model:ikke_understoettet_af_chatgpt_konto"
    assert b.admission_reason("codex-cli", "default") == ""
    assert b.admission_reason("agy-cli", "gpt-5.4") == ""


def test_spawn_env_baerer_det_levende_claude_token(monkeypatch):
    """Headless `claude -p` autentificerer via CLAUDE_CODE_OAUTH_TOKEN, ikke credentials-filen.

    Målt 9/11-2026: spawn'en arvede `os.environ` uden variablen, faldt tilbage på
    `~/.claude/.credentials.json` (udløbet 20/5-2026) og svarede
    `401 OAuth access token is invalid` — mens tokenet i `claude_dispatch.env`
    virkede (samme kommando svarede `hej`, exit 0). Uden denne linje er lane'en
    død uanset hvad preflighten siger.
    """
    import core.services.agent_cli_backend as b
    import core.services.dispatch_quota as q

    monkeypatch.delenv("CLAUDE_CODE_OAUTH_TOKEN", raising=False)
    monkeypatch.setattr(q, "_claude_token", lambda: ("sk-ant-oat01-live", "env_file"))
    env = b._claude_spawn_env("claude-cli")
    assert env["CLAUDE_CODE_OAUTH_TOKEN"] == "sk-ant-oat01-live"


def test_spawn_env_foelger_kaeden_ikke_miljoeet_blindt(monkeypatch):
    """Kæden afgør, ikke det arvede miljø.

    MÅLT 6/12-2026: miljøets token var udløbet (401), env-filen revoked (401)
    og `~/.claude/.credentials.json` levende (200). Fordi spawn'en returnerede
    det arvede miljø så snart variablen fandtes, fik `claude -p` et dødt token
    selv om et levende lå lige ved siden af. Et token i miljøet er en KANDIDAT,
    ikke en afgørelse — `_claude_token()` har målt hvilken der lever.
    """
    import core.services.agent_cli_backend as b
    import core.services.dispatch_quota as q

    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "sk-ant-oat01-doedt-i-miljoe")
    monkeypatch.setattr(q, "_claude_token", lambda: ("sk-ant-oat01-levende", "credentials_file"))
    assert b._claude_spawn_env("claude-cli")["CLAUDE_CODE_OAUTH_TOKEN"] == "sk-ant-oat01-levende"


def test_spawn_env_fjerner_et_doedt_miljoeetoken_naar_ingen_kilde_lever(monkeypatch):
    """Uden en levende kilde må spawn'en ikke sende det arvede token videre.

    En manglende variabel lader CLI'en falde tilbage til sin egen credentials-
    fil, som kan være fornyet siden målingen. Et dødt token gør det modsatte:
    det tvinger 401 uanset hvad filen indeholder.
    """
    import core.services.agent_cli_backend as b
    import core.services.dispatch_quota as q

    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "sk-ant-oat01-doedt")
    monkeypatch.setattr(q, "_claude_token", lambda: ("", "ingen levende Claude-token"))
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in b._claude_spawn_env("claude-cli")


def test_codex_spawn_env_roerer_ikke_claude_tokenet(monkeypatch):
    """Codex autentificerer selv; den skal ikke have Claudes token ind i miljøet."""
    import core.services.agent_cli_backend as b
    import core.services.dispatch_quota as q

    monkeypatch.delenv("CLAUDE_CODE_OAUTH_TOKEN", raising=False)
    monkeypatch.setattr(q, "_claude_token", lambda: ("sk-ant-oat01-live", "env_file"))
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in b._claude_spawn_env("codex-cli")


def test_admission_slipper_igennem_naar_preflight_tillader(monkeypatch):
    """Dommen om et dødt token ligger i quota_preflight, ikke i en lokal kopi.

    Den tidligere kontrol læste `.credentials.json` og erklærede en lane død der
    faktisk svarede (målt 9/11-2026). Preflighten bruger `_claude_token()`s fulde
    kæde og er derfor den eneste dommer.
    """
    import core.services.agent_cli_backend as b

    monkeypatch.setattr(b, "resolve_executable", lambda p: "/bin/claude")
    monkeypatch.setattr("core.services.dispatch_quota.quota_preflight",
                        lambda backend: {"allow": True, "reason": ""})
    assert b.admission_reason("claude-cli") == ""


def test_admission_afviser_naar_preflight_blokerer(monkeypatch):
    import core.services.agent_cli_backend as b

    monkeypatch.setattr(b, "resolve_executable", lambda p: "/bin/claude")
    monkeypatch.setattr("core.services.dispatch_quota.quota_preflight",
                        lambda backend: {"allow": False, "reason": "tokenet blev afvist (HTTP 401)"})
    assert b.admission_reason("claude-cli").startswith("quota:")




# ── Værktøjskaldene skal MED ud af subprocessen (14/11-2026) ────────────────
# Målt 13/11-2026: to agenter kørte gennem `claude-cli`, læste filer og kørte
# grep, og efterlod NUL rækker i `agent_tool_calls`. Årsagen var ikke at de
# ikke kaldte værktøjer — det var at `--output-format json` kun giver
# slutresultatet, så kaldene aldrig forlod subprocessen. Den tomme tabel blev
# derefter læst som «agenten kan ikke kalde værktøjer», hvilket var en målefejl.

#: Ægte uddrag af `--output-format stream-json --verbose` fra CLI 2.1.318.
_STREAM_PROVE = "\n".join([
    '{"type":"system","subtype":"init","session_id":"s1"}',
    '{"type":"assistant","message":{"content":[{"type":"tool_use",'
    '"id":"toolu_01TyeCBEwwaTT1x6eN5dANmA","name":"Read",'
    '"input":{"file_path":"/media/projects/jarvis-v2/README.md"}}],'
    '"usage":{"input_tokens":2,"output_tokens":16}}}',
    '{"type":"user","message":{"content":[{"type":"tool_result",'
    '"tool_use_id":"toolu_01TyeCBEwwaTT1x6eN5dANmA","is_error":false,'
    '"content":"1\\t<h1 align=\\"center\\">J.A.R.V.I.S.</h1>"}]}}',
    '{"type":"result","subtype":"success","is_error":false,"num_turns":2,'
    '"result":"README.md er på 148 linjer.","total_cost_usd":0.0826,'
    '"usage":{"input_tokens":4,"output_tokens":120}}',
])


def test_claude_command_beder_om_stream_json(tmp_path):
    """Formatet er hele pointen: `json` giver kun slutresultatet.

    Uden `stream-json` findes værktøjskaldene ikke uden for subprocessen, og så
    kan ingen bogføring — uanset hvor mange kaldere `create_agent_tool_call`
    end har — se dem.
    """
    from core.services.agent_cli_backend import _command

    cmd = _command("claude-cli", "/bin/claude", "default", str(tmp_path), "gør det",
                   policy="read-only-runtime", output_path=str(tmp_path / "u"))
    assert cmd[cmd.index("--output-format") + 1] == "stream-json"
    assert "--verbose" in cmd
    # Sikkerhedsflagene må ikke være faldet af i samme hug.
    assert "--restricted" in cmd
    assert cmd[cmd.index("--permission-prompts") + 1] == "none"


def test_stream_json_udtraekker_vaerktoejskaldet():
    """Kaldet skal ud med navn, id og de faktiske argumenter."""
    from core.services.agent_cli_backend import _claude_parse

    p = _claude_parse(_STREAM_PROVE)
    assert [t["name"] for t in p["tool_uses"]] == ["Read"]
    assert p["tool_uses"][0]["id"] == "toolu_01TyeCBEwwaTT1x6eN5dANmA"
    assert p["tool_uses"][0]["input"]["file_path"].endswith("README.md")
    assert p["tool_results"][0]["content"].startswith("1\t<h1")
    assert p["tool_results"][0]["is_error"] is False
    assert p["text"] == "README.md er på 148 linjer."
    assert (p["input_tokens"], p["output_tokens"]) == (4, 120)


def test_stream_uden_result_haendelse_er_ikke_en_leverance():
    """En afbrudt stream må ikke returneres som «completed».

    MÅLT 6/12-2026: uden ``result``-hændelsen faldt parseren tilbage til
    assistant-blokkene og returnerede en halv sætning som en leverance. Det er
    præcis den tavshed funktionen findes for at undgå — en CLI der dør midt i
    turen skal fejle, ikke svare halvt.
    """
    import pytest

    from core.services.agent_cli_backend import CliBackendError, _claude_parse

    afbrudt = "\n".join([
        '{"type":"system","subtype":"init","session_id":"s1"}',
        '{"type":"assistant","message":{"content":[{"type":"text",'
        '"text":"Jeg starter med at læse filen og"}],'
        '"usage":{"input_tokens":2,"output_tokens":9}}}',
    ])

    with pytest.raises(CliBackendError) as exc:
        _claude_parse(afbrudt)

    assert "uden en result-hændelse" in str(exc.value)


def test_vaerktoejskaldet_bogfoeres_i_agent_tool_calls(monkeypatch, tmp_path):
    """Rækken skal faktisk lande i basen — ikke bare kaldes.

    Beviser koblingen hele vejen: stream → parser → `create_agent_tool_call`.
    Uden denne test kan bogføringen fjernes igen uden at nogen ser det.
    """
    import sqlite3

    import core.runtime.db_agent_runtime as rt
    from core.services.agent_cli_backend import _bogfoer_cli_vaerktoejskald, _claude_parse

    db = tmp_path / "prove.db"

    def _connect():
        # Produktionens `connect()` saetter `row_factory = sqlite3.Row`; uden
        # det fejler genlaesningen med «tuple indices must be integers», og
        # `create_agent_tool_call` sluger den og returnerer {}. En noegen
        # forbindelse maaler derfor ikke det produktionskoden goer.
        c = sqlite3.connect(db)
        c.row_factory = sqlite3.Row
        return c

    monkeypatch.setattr(rt, "connect", _connect)

    p = _claude_parse(_STREAM_PROVE)
    n = _bogfoer_cli_vaerktoejskald({"agent_id": "agent-x"}, "run-x",
                                    p["tool_uses"], p["tool_results"])
    assert n == 1

    conn = sqlite3.connect(db)
    try:
        row = conn.execute(
            "SELECT tool_call_id, run_id, agent_id, tool_name, status, arguments_json "
            "FROM agent_tool_calls"
        ).fetchone()
    finally:
        conn.close()
    assert row is not None, "bogføringen skrev ingen række"
    assert row[1] == "run-x" and row[2] == "agent-x" and row[3] == "Read"
    assert row[4] == "ok"
    assert "file_path" in row[5]


def test_en_fejlblob_er_ikke_en_leverance():
    """`is_error` er gyldig JSON. Uden tjek ville fejlen blive returneret som svar."""
    import pytest

    from core.services.agent_cli_backend import CliBackendError, _claude_parse

    with pytest.raises(CliBackendError):
        _claude_parse(json.dumps({
            "type": "result", "is_error": True, "result": "kvoten er brugt op",
            "usage": {}, "total_cost_usd": 0,
        }))


def test_tom_kaldliste_skriver_ingen_raekke(monkeypatch):
    """En agent der ikke kaldte noget må ikke efterlade en tom række som bevis."""
    from core.services.agent_cli_backend import _bogfoer_cli_vaerktoejskald

    kaldt = []
    import core.runtime.db as dbmod
    monkeypatch.setattr(dbmod, "create_agent_tool_call", lambda **kw: kaldt.append(kw))
    assert _bogfoer_cli_vaerktoejskald({"agent_id": "a"}, "r", [], []) == 0
    assert kaldt == []


def test_run_task_cli_bogfoerer_kaldene_gennem_hele_ruten(monkeypatch, tmp_path):
    """Ende-til-ende: `run_task_cli` skal selv kalde bogføringen.

    De øvrige tests beviser at parseren kan og at bogføringen kan. Denne beviser
    at nogen faktisk RÅBER op. Uden den kan koblingen fjernes fra
    `run_task_cli` uden at en eneste test rører sig — og så er de andre grønne
    af den forkerte grund.
    """
    import core.runtime.db as dbmod
    import core.services.agent_cli_backend as b

    class FakeProc:
        returncode = 0
        pid = 12345

        def communicate(self, timeout=None):
            return _STREAM_PROVE, ""

        def poll(self):
            return 0

        def wait(self, timeout=None):
            return 0

    monkeypatch.setattr(b, "resolve_executable", lambda p: "/bin/true")
    monkeypatch.setattr(b, "admission_reason", lambda p: "")
    monkeypatch.setattr(b, "_assignment", lambda aid: {})
    monkeypatch.setattr(b, "_working_root", lambda agent, asg: (str(tmp_path), False))
    monkeypatch.setattr(b.subprocess, "Popen", lambda *a, **k: FakeProc())

    skrevet = []
    monkeypatch.setattr(dbmod, "create_agent_tool_call", lambda **kw: skrevet.append(kw))

    ud = b.run_task_cli(
        agent={"agent_id": "agent-x", "provider": "claude-cli", "model": "sonnet",
               "tool_policy": "read-only-runtime"},
        prompt="læs README", run_id="run-x",
    )

    assert ud["status"] == "completed"
    assert ud["total_tool_calls"] == 1
    assert len(skrevet) == 1, "run_task_cli kaldte ikke bogfoeringen"
    assert skrevet[0]["tool_name"] == "Read"
    assert skrevet[0]["run_id"] == "run-x"
    assert skrevet[0]["agent_id"] == "agent-x"


def test_et_fejlet_vaerktoejskald_bogfoeres_som_error(monkeypatch, tmp_path):
    """Et kald der fejlede må ikke stå som `ok`.

    Mutationen `status="ok"` slap gennem hele suiten, fordi den eneste fixture
    havde `is_error: false`. Uden denne test er parringen dekoration: rækken
    findes, men den lyver om udfaldet.
    """
    import sqlite3

    import core.runtime.db_agent_runtime as rt
    from core.services.agent_cli_backend import _bogfoer_cli_vaerktoejskald

    db = tmp_path / "fejl.db"

    def _connect():
        c = sqlite3.connect(db)
        c.row_factory = sqlite3.Row
        return c

    monkeypatch.setattr(rt, "connect", _connect)

    n = _bogfoer_cli_vaerktoejskald(
        {"agent_id": "agent-x"}, "run-x",
        [{"id": "toolu_fejl", "name": "Read", "input": {"file_path": "/findes/ikke"}}],
        [{"tool_use_id": "toolu_fejl", "is_error": True, "preview": "No such file"}],
    )
    assert n == 1
    conn = sqlite3.connect(db)
    try:
        row = conn.execute(
            "SELECT status, result_preview FROM agent_tool_calls WHERE tool_call_id='toolu_fejl'"
        ).fetchone()
    finally:
        conn.close()
    assert row[0] == "error", f"fejlet kald stod som {row[0]!r}"
    assert "No such file" in row[1]


def test_codex_item_uden_exit_evidens_bliver_unknown_i_db(monkeypatch, tmp_path):
    """En Codex-item uden positiv evidens må ikke blive ``ok`` i DB.

    Review 6/12-2026: adapteren svarede ``is_error=False`` for
    ``exit_code: null`` + ukendt status — et item UDEN evidens blev dermed
    observeret succes. Testen på ``total_tool_calls`` tæller kun kald og ser
    slet ikke udfaldet, så hullet kunne stå åbent gennem en grøn suite.
    Denne test går hele kæden: parser → bogføring → DB.
    """
    import sqlite3

    import core.runtime.db_agent_runtime as rt
    from core.services.agent_cli_backend import (
        _bogfoer_cli_vaerktoejskald,
        _codex_tool_items,
    )

    # ``exit_code`` findes, men er ``null``; status er en streng vi ikke kender.
    # Der er altså intet signal der siger at kommandoen lykkedes.
    raa = "\n".join([
        '{"type":"thread.started","thread_id":"t"}',
        '{"type":"item.completed","item":{"id":"item_0","type":"command_execution",'
        '"command":"/bin/bash -lc pwd","aggregated_output":"","exit_code":null,'
        '"status":"weird_state"}}',
    ])
    uses, results = _codex_tool_items(raa)

    assert results[0]["is_error"] is None, (
        f"adapteren svarede {results[0]['is_error']!r} uden evidens — "
        "fravær af fejl er ikke en observeret succes"
    )

    db = tmp_path / "ukendt.db"

    def _connect():
        c = sqlite3.connect(db)
        c.row_factory = sqlite3.Row
        return c

    monkeypatch.setattr(rt, "connect", _connect)

    _bogfoer_cli_vaerktoejskald({"agent_id": "agent-x"}, "run-x", uses, results)

    noegle = str(uses[0]["id"])
    conn = sqlite3.connect(db)
    try:
        row = conn.execute(
            "SELECT status FROM agent_tool_calls WHERE tool_call_id=?", (noegle,)
        ).fetchone()
    finally:
        conn.close()
    assert row is not None, "kaldet blev slet ikke bogført"
    assert row[0] == "unknown", f"kald uden evidens stod som {row[0]!r}"


# Ægte stdout fra `codex-cli 0.166.0 exec --json` målt 20/11-2026. Samme
# command_execution udsendes både som started og completed; kun completed må
# tælles, ellers bliver hvert værktøjskald fordoblet.
_CODEX_JSONL_PROVE = "\n".join([
    '{"type":"thread.started","thread_id":"01a1f6a2-53e4-7911-8c11-eedde4311120"}',
    '{"type":"turn.started"}',
    '{"type":"item.started","item":{"id":"item_0","type":"command_execution",'
    '"command":"/bin/bash -lc pwd","aggregated_output":"","exit_code":null,'
    '"status":"in_progress"}}',
    '{"type":"item.completed","item":{"id":"item_0","type":"command_execution",'
    '"command":"/bin/bash -lc pwd","aggregated_output":"/work\\n","exit_code":0,'
    '"status":"completed"}}',
    '{"type":"item.completed","item":{"id":"item_1","type":"agent_message",'
    '"text":"done"}}',
    '{"type":"turn.completed","usage":{"input_tokens":35062,'
    '"cached_input_tokens":28672,"output_tokens":167}}',
])


def test_codex_cat_item_bliver_faelles_laes_evidens():
    """Målt Codex-eventform skal normaliseres helt frem til evidenslæseren."""
    from core.services.agent_cli_backend import _codex_tool_items, _laes_evidens

    raw = "\n".join([
        '{"type":"thread.started","thread_id":"t"}',
        '{"type":"item.completed","item":{"id":"item_0",'
        '"type":"command_execution","command":"/bin/bash -lc \'cat core/x.py\'",'
        '"aggregated_output":"SOURCE = true\\n","exit_code":0,"status":"completed"}}',
        '{"type":"turn.completed","usage":{}}',
    ])

    uses, results = _codex_tool_items(raw)

    assert len(_laes_evidens(uses, results)) == 1


def test_codex_json_events_udfylder_total_tool_calls(monkeypatch, tmp_path):
    """Codex-feltet kommer fra målte JSON-events, ikke en hardcodet nulværdi."""
    import core.services.agent_cli_backend as b

    class FakeProc:
        returncode = 0
        pid = 12345

        def communicate(self, timeout=None):
            return _CODEX_JSONL_PROVE, ""

        def poll(self):
            return 0

        def wait(self, timeout=None):
            return 0

    def fake_popen(cmd, **kwargs):
        output_path = cmd[cmd.index("--output-last-message") + 1]
        from pathlib import Path
        Path(output_path).write_text("done", encoding="utf-8")
        return FakeProc()

    monkeypatch.setattr(b, "resolve_executable", lambda p: "/bin/codex")
    monkeypatch.setattr(b, "admission_reason", lambda p: "")
    monkeypatch.setattr(b, "_assignment", lambda aid: {})
    monkeypatch.setattr(b, "_working_root", lambda agent, asg: (str(tmp_path), False))
    monkeypatch.setattr(b.subprocess, "Popen", fake_popen)

    ud = b.run_task_cli(
        agent={"agent_id": "agent-x", "provider": "codex-cli", "model": "default",
               "tool_policy": "read-only-runtime"},
        prompt="kør pwd", run_id="run-x",
    )

    assert ud["status"] == "completed"
    assert ud["total_tool_calls"] == 1


def test_codex_item_id_kolliderer_ikke_paa_tvaers_af_runs(monkeypatch, tmp_path):
    """Codex' item-id'er er sekventielle PER RUN; tabellens nøgle er GLOBAL.

    Målt mod codex-cli 0.166.0: hvert run starter ved ``item_0``. Skrives det rå
    id som ``tool_call_id``, rammer to runs samme primærnøgle, og upserten
    (``ON CONFLICT(tool_call_id) DO UPDATE``) lader den anden runs status og
    resultat overskrive den førstes række — som beholder sit gamle ``run_id`` og
    dermed påstår at tilhøre et run hvis kald det ikke beskriver. Testen kører
    to runs med samme stdout og kræver én række hver.
    """
    import core.services.agent_cli_backend as b
    from core.runtime.db import list_agent_tool_calls

    class FakeProc:
        returncode = 0
        pid = 12345

        def communicate(self, timeout=None):
            return _CODEX_JSONL_PROVE, ""

        def poll(self):
            return 0

        def wait(self, timeout=None):
            return 0

    def fake_popen(cmd, **kwargs):
        output_path = cmd[cmd.index("--output-last-message") + 1]
        from pathlib import Path
        Path(output_path).write_text("done", encoding="utf-8")
        return FakeProc()

    monkeypatch.setattr(b, "resolve_executable", lambda p: "/bin/codex")
    monkeypatch.setattr(b, "admission_reason", lambda p: "")
    monkeypatch.setattr(b, "_assignment", lambda aid: {})
    monkeypatch.setattr(b, "_working_root", lambda agent, asg: (str(tmp_path), False))
    monkeypatch.setattr(b.subprocess, "Popen", fake_popen)

    for run_id in ("run-alfa", "run-beta"):
        b.run_task_cli(
            agent={"agent_id": "agent-x", "provider": "codex-cli", "model": "default",
                   "tool_policy": "read-only-runtime"},
            prompt="kør pwd", run_id=run_id,
        )

    alfa = list_agent_tool_calls(run_id="run-alfa")
    beta = list_agent_tool_calls(run_id="run-beta")
    assert len(alfa) == 1, f"run-alfa fik {len(alfa)} rækker"
    assert len(beta) == 1, f"run-beta fik {len(beta)} rækker"
    assert alfa[0]["tool_call_id"] != beta[0]["tool_call_id"], "samme nøgle på tværs af runs"


def test_codex_missing_terminal_rejects_exit_zero_and_nonempty_output(monkeypatch, tmp_path):
    """Process success and an output file do not prove a completed CLI turn."""
    import pytest
    import core.services.agent_cli_backend as b

    class FakeProc:
        returncode = 0
        pid = 12345

        def communicate(self, timeout=None):
            return "advarsel: denne version leverer ikke JSON-events", ""

        def poll(self):
            return 0

        def wait(self, timeout=None):
            return 0

    def fake_popen(cmd, **kwargs):
        output_path = cmd[cmd.index("--output-last-message") + 1]
        from pathlib import Path
        Path(output_path).write_text("done", encoding="utf-8")
        return FakeProc()

    monkeypatch.setattr(b, "resolve_executable", lambda p: "/bin/codex")
    monkeypatch.setattr(b, "admission_reason", lambda p: "")
    monkeypatch.setattr(b, "_assignment", lambda aid: {})
    monkeypatch.setattr(b, "_working_root", lambda agent, asg: (str(tmp_path), False))
    monkeypatch.setattr(b.subprocess, "Popen", fake_popen)

    checkpoints = []
    monkeypatch.setattr(b, "_skriv_abort_checkpoint", lambda **kw: checkpoints.append(kw))
    with pytest.raises(b.CliBackendError, match="turn.completed"):
        b.run_task_cli(
            agent={"agent_id": "agent-x", "provider": "codex-cli", "model": "default",
                   "tool_policy": "read-only-runtime"},
            prompt="svar", run_id="run-x",
        )
    assert checkpoints[-1]["grund"] == "terminal_failure"


def _extract_codex_config_overrides(cmd: list[str]) -> dict[str, object]:
    """Parse alle ``-c key=value`` flag fra en codex-kommando som TOML."""
    import tomllib

    overrides: dict[str, object] = {}
    i = 0
    while i < len(cmd):
        if cmd[i] == "-c" and i + 1 < len(cmd):
            key, sep, raw_val = cmd[i + 1].partition("=")
            assert sep == "=", f"ugyldigt -c argument: {cmd[i + 1]!r}"
            overrides[key] = tomllib.loads(f"v = {raw_val}")["v"]
            i += 2
        else:
            i += 1
    return overrides


def _make_repo_with_worktree(tmp_path):
    """Opret et minimalt git-repo + worktree + privat gitdir som i runtime."""
    import os
    import subprocess
    from core.services import agent_worktree_git as g, agent_worktree_gitdir as agd

    repo = tmp_path / "repo"
    wt = tmp_path / "wt-asg1"
    repo.mkdir()
    git_env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "test@example.com",
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_CONFIG_NOSYSTEM": "1",
    }
    subprocess.run(["git", "init", "-b", "main"], cwd=repo, env=git_env, check=True, capture_output=True)
    (repo / "hello.txt").write_text("base\n", encoding="utf-8")
    subprocess.run(["git", "add", "hello.txt"], cwd=repo, env=git_env, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo, env=git_env, check=True, capture_output=True)
    base = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, env=git_env, text=True).strip()
    g.add_worktree(str(repo), str(wt), "agent/asg1", base)
    gd = agd.create(str(repo), str(wt), "agent/asg1", base)
    return repo, wt, gd, base


def test_codex_worktree_command_sends_writable_gitdir_and_shell_env_overrides(tmp_path):
    """Målt 3/12-2026: ``codex exec`` skal både åbne den private gitdir og injicere
    ``GIT_*`` via ``shell_environment_policy.set.*``, ellers stripper ``inherit = "core"``
    variablerne og agenten rammer hovedrepoets read-only ``.git`` med ``commits=0``.
    """
    import os
    import subprocess
    from core.services import agent_cli_backend as b, agent_worktree_gitdir as agd
    from core.services.attributed_git_commit import commit_with_attribution
    from core.services.commit_attribution import CommitAttribution

    repo, wt, gd, base = _make_repo_with_worktree(tmp_path)
    out = str(tmp_path / "out.txt")

    cmd = b._command(
        "codex-cli", "/bin/codex", "default", str(wt), "commit ændring",
        policy="worktree-write", output_path=out,
    )
    overrides = _extract_codex_config_overrides(cmd)
    expected_git_env = b._codex_git_env("codex-cli", str(wt), writes=True)
    assert expected_git_env["GIT_DIR"] == gd
    assert overrides["sandbox_workspace_write.writable_roots"] == [gd]
    assert str(repo / ".git") not in overrides["sandbox_workspace_write.writable_roots"]
    for key, val in expected_git_env.items():
        assert overrides[f"shell_environment_policy.set.{key}"] == val

    # Read-only rute må hverken åbne gitdir eller injicere skrivende git-env.
    ro_cmd = b._command(
        "codex-cli", "/bin/codex", "default", str(wt), "læs kun",
        policy="read-only-runtime", output_path=out,
    )
    ro_overrides = _extract_codex_config_overrides(ro_cmd)
    assert ro_cmd[ro_cmd.index("--sandbox") + 1] == "read-only"
    assert "sandbox_workspace_write.writable_roots" not in ro_overrides
    assert not any(k.startswith("shell_environment_policy.set.GIT_") for k in ro_overrides)
    assert b._codex_git_env("codex-cli", str(wt), writes=False) == {}

    # Simulér en shell under `inherit = "core"`: kun core-variabler + de `-c` overrides `_command` sendte.
    core_env = {k: os.environ[k] for k in ("PATH", "HOME", "USER", "SHELL", "TERM", "LANG") if k in os.environ}
    for key in expected_git_env:
        core_env[key] = str(overrides[f"shell_environment_policy.set.{key}"])

    (wt / "hello.txt").write_text("base\nchanged\n", encoding="utf-8")
    subprocess.run(["git", "add", "--", "hello.txt"], cwd=str(wt), env=core_env, check=True, capture_output=True)

    # Kør commit_with_attribution med det strippet-plus-set miljø (via env-patch på subprocess.run).
    orig_env = os.environ.copy()
    try:
        for k, v in core_env.items():
            os.environ[k] = v
        res = commit_with_attribution(
            repo=wt,
            message="test: worktree commit fra codex",
            attribution=CommitAttribution(
                actor="codex",
                actor_type="agent",
                run_id="run-codex-test",
                session_id="none",
                origin="interactive",
                approved_by="bjorn",
            ),
            paths=("hello.txt",),
        )
    finally:
        for k in list(os.environ):
            if k not in orig_env:
                del os.environ[k]
        os.environ.update(orig_env)

    assert res.returncode == 0, f"commit fejlede: {res.stderr}"
    assert res.sha and res.sha != base

    tip = agd.import_agent_work(str(repo), str(wt), "agent/asg1", "asg1")
    assert tip == res.sha
    assert agd.commits_since(str(repo), base, "asg1") == [res.sha]
    # Hovedrepoets grene er urørte (importen landede i refs/agent-work/asg1).
    main_head = subprocess.check_output(["git", "rev-parse", "refs/heads/main"], cwd=repo, text=True).strip()
    branch_head = subprocess.check_output(["git", "rev-parse", "refs/heads/agent/asg1"], cwd=repo, text=True).strip()
    assert main_head == base and branch_head == base


def test_codex_sandbox_allows_worktree_commit_under_core_inherit_and_blocks_main_repo(tmp_path):
    """Beviser mod den ægte ``codex``-binær (offline via ``codex sandbox``, nul API-kald) at:
    1) med ``shell_environment_policy.inherit = "core"`` og KUN parent-env fejler ``git add``
       med ``Read-only file system`` på hovedrepoets worktree-metadata (0 commits),
    2) med de ``-c``-flag som ``_command`` producerer lykkes ``git add`` + ``git commit`` i
       worktree'ets private gitdir, ``commits_since`` tæller committen, og hovedrepoets
       ``.git`` forbliver read-only.
    """
    import os
    import subprocess
    import pytest
    from core.services import agent_cli_backend as b, agent_worktree_gitdir as agd

    codex_bin = b.resolve_executable("codex-cli")
    if not codex_bin:
        pytest.skip("codex-cli er ikke installeret i testmiljøet")

    repo, wt, gd, base = _make_repo_with_worktree(tmp_path)
    cmd = b._command(
        "codex-cli", codex_bin, "default", str(wt), "opgave",
        policy="worktree-write", output_path=str(tmp_path / "out.txt"),
    )
    overrides = _extract_codex_config_overrides(cmd)
    writable_roots = overrides["sandbox_workspace_write.writable_roots"]
    assert writable_roots == [gd]

    # Samme skriveflade som workspace-write + writable_roots: alt RO, kun worktree + writable_roots RW.
    rw_entries = ", ".join(f"{json.dumps(p)} = \"write\"" for p in [str(wt), *writable_roots])
    fs_profile = f'permissions.wt.filesystem={{ "/" = "read", {rw_entries} }}'

    # 1. Regression: kun parent-env GIT_* under inherit="core" -> codex stripper dem, git rammer RO .git.
    parent_env = {**os.environ, **b._codex_git_env("codex-cli", str(wt), writes=True)}
    (wt / "hello.txt").write_text("base\nline2\n", encoding="utf-8")
    blocked = subprocess.run(
        [codex_bin, "sandbox", "-C", str(wt),
         "-c", 'shell_environment_policy.inherit="core"',
         "-c", fs_profile, "-P", "wt",
         "--", "sh", "-c", "git add hello.txt"],
        cwd=str(wt), env=parent_env, capture_output=True, text=True, timeout=30,
    )
    assert blocked.returncode != 0
    # Locale-uafhængigt (review 7/12-2026, R6): testen asserterede den ENGELSKE tekst
    # «Read-only file system» og var rød med dansk locale («Filsystem med kun
    # læseadgang»). Git nævner i begge sprog den lås-fil sandboxen nægtede at oprette
    # — det er præcis det regressionen handler om (RO .git når GIT_* er strippet).
    assert "index.lock" in blocked.stderr, blocked.stderr
    assert agd.commits_since(str(repo), base, "asg1") == []

    # 2. Rettelsen: videresend præcis de `-c shell_environment_policy.set.*` flag `_command` byggede.
    set_flags: list[str] = []
    i = 0
    while i < len(cmd):
        if cmd[i] == "-c" and i + 1 < len(cmd) and cmd[i + 1].startswith("shell_environment_policy.set."):
            set_flags += ["-c", cmd[i + 1]]
            i += 2
        else:
            i += 1
    assert set_flags, "_command udsendte ingen shell_environment_policy.set.*-overrides"

    ok = subprocess.run(
        [codex_bin, "sandbox", "-C", str(wt),
         "-c", 'shell_environment_policy.inherit="core"',
         "-c", fs_profile, *set_flags, "-P", "wt",
         "--", "sh", "-c",
         f"git add hello.txt && git commit -m 'codex sandbox commit' && git rev-parse HEAD && "
         f"(! touch {repo}/.git/should_not_exist 2>/dev/null) && "
         f"(! touch {repo}/should_not_exist 2>/dev/null)"],
        cwd=str(wt), env=parent_env, capture_output=True, text=True, timeout=30,
    )
    assert ok.returncode == 0, f"codex sandbox commit fejlede: stdout={ok.stdout!r} stderr={ok.stderr!r}"
    sha = ok.stdout.strip().splitlines()[-1]
    assert len(sha) == 40 and sha != base
    assert not (repo / ".git" / "should_not_exist").exists()
    assert not (repo / "should_not_exist").exists()

    tip = agd.import_agent_work(str(repo), str(wt), "agent/asg1", "asg1")
    assert tip == sha
    assert agd.commits_since(str(repo), base, "asg1") == [sha]


# ── Sessionsidentiteten skal UD af adapteren (6/12-2026) ───────────────────
# Uden den kan et afbrudt run ikke genoptages: ``codex exec resume``,
# ``claude --resume`` og ``agy --conversation`` har alle brug for en native
# identitet, og de tre CLI'er lægger den hver sit sted. Før denne ændring blev
# alle tre kastet væk efter parsing — så recovery-ruten havde intet at
# genoptage til, uanset at flagene findes i binærerne.


def test_claude_session_id_baeres_ud_af_stream():
    """Claudes identitet står i ``system/init`` og gentages i ``result``."""
    from core.services.agent_cli_backend import _claude_parse

    p = _claude_parse(_STREAM_PROVE)
    assert p["session_id"] == "s1", "session-identiteten blev kastet væk"


def test_claude_session_id_baeres_ud_af_json_formen():
    """Den gamle JSON-form bærer den også — begge former skal virke."""
    from core.services.agent_cli_backend import _claude_parse

    p = _claude_parse(json.dumps({
        "result": "svar", "session_id": "sess-json",
        "usage": {"input_tokens": 1, "output_tokens": 1},
    }))
    assert p["session_id"] == "sess-json"


def test_claude_uden_session_id_er_tom_streng_ikke_gaet():
    """Fravær er «ikke fundet», ikke en konstrueret identitet."""
    from core.services.agent_cli_backend import _claude_parse

    p = _claude_parse("\n".join([
        '{"type":"assistant","message":{"content":[{"type":"text","text":"hej"}]}}',
        '{"type":"result","result":"hej","usage":{"input_tokens":1,"output_tokens":1}}',
    ]))
    assert p["session_id"] == ""


def test_codex_thread_id_laeses_fra_thread_started():
    """``thread_id`` er feltet i OpenAI's ``exec_events.rs``.

    EVIDENSNIVEAU: DOKUMENTERET af producenten — der findes ingen ægte capture
    med ``thread.started`` i repoet, så formen er ikke live-verificeret her.
    Testen låser kontrakten som den er dokumenteret; E2E-verifikationen mod den
    installerede codex-cli er det niveau der mangler.
    """
    from core.services.agent_cli_backend import _codex_session_id

    stream = "\n".join(json.dumps(e) for e in (
        {"type": "thread.started", "thread_id": "th_abc123"},
        {"type": "turn.started"},
        {"type": "turn.completed"},
    ))
    assert _codex_session_id(stream) == "th_abc123"


def test_codex_uden_thread_started_giver_tom_streng():
    """En strøm uden ``thread.started`` må ikke opfinde en identitet."""
    from core.services.agent_cli_backend import _codex_session_id

    assert _codex_session_id('{"type":"turn.completed"}') == ""
    assert _codex_session_id("ikke json\nmere tekst") == ""


def test_codex_thread_id_laeses_ogsaa_pakket_i_thread_objekt():
    """Codex har pakket item-data før; en anden indpakning må ikke skjule den."""
    from core.services.agent_cli_backend import _codex_session_id

    assert _codex_session_id(
        '{"type":"thread.started","thread":{"thread_id":"th_pakket"}}'
    ) == "th_pakket"


def test_run_task_cli_baerer_session_id_videre(monkeypatch, tmp_path):
    """Identiteten skal overleve helt ud i resultatformen, ikke kun i parseren.

    Uden dette led er parser-arbejdet dødt: spawn-laget modtager resultatet, og
    er identiteten ikke i det, findes den ikke for recovery.
    """
    from core.runtime import db as dbmod
    from core.services import agent_cli_backend as b

    class FakeProc:
        returncode = 0
        pid = 4242

        def communicate(self, timeout=None):
            return "\n".join([
                '{"type":"system","subtype":"init","session_id":"sess-e2e"}',
                '{"type":"assistant","message":{"content":[{"type":"text","text":"ok"}]}}',
                '{"type":"result","result":"ok","session_id":"sess-e2e",'
                '"usage":{"input_tokens":3,"output_tokens":2}}',
            ]), ""

        def poll(self):
            return 0

    monkeypatch.setattr(b, "resolve_executable", lambda p: "/bin/claude")
    monkeypatch.setattr(b, "admission_reason", lambda p: "")
    monkeypatch.setattr(b, "_assignment", lambda aid: {})
    monkeypatch.setattr(b, "_working_root", lambda agent, asg: (str(tmp_path), True))
    monkeypatch.setattr(b.subprocess, "Popen", lambda cmd, **k: FakeProc())
    monkeypatch.setattr(dbmod, "create_agent_tool_call", lambda **kw: None)

    out = b.run_task_cli(
        agent={"agent_id": "a1", "provider": "claude-cli", "model": "default",
               "tool_policy": "worktree-write"},
        prompt="gør det", run_id="run-9")

    assert out["session_id"] == "sess-e2e", "identiteten døde i adapteren"


def test_tool_use_uden_matchende_resultat_bliver_ikke_ok_i_db(monkeypatch, tmp_path):
    """Sti (c): et tool_use hvis tool_use_id ingen resultat har må ikke stå som ``ok``.

    Et resultat for et ANDET id må heller ikke kunne låne sin dom til kaldet.
    """
    import sqlite3

    import core.runtime.db_agent_runtime as rt
    from core.services.agent_cli_backend import _bogfoer_cli_vaerktoejskald

    db = tmp_path / "uparret.db"

    def _connect():
        c = sqlite3.connect(db)
        c.row_factory = sqlite3.Row
        return c

    monkeypatch.setattr(rt, "connect", _connect)

    uses = [
        {"id": "toolu_uparret", "name": "Bash", "input": {"command": "pwd"}},
        {"id": "toolu_besvaret", "name": "Bash", "input": {"command": "ls"}},
    ]
    results = [{"tool_use_id": "toolu_besvaret", "is_error": False, "preview": "ok"}]
    _bogfoer_cli_vaerktoejskald({"agent_id": "agent-x"}, "run-x", uses, results)

    conn = sqlite3.connect(db)
    try:
        rows = dict(conn.execute("SELECT tool_call_id, status FROM agent_tool_calls").fetchall())
    finally:
        conn.close()
    assert rows.get("toolu_uparret") == "unknown", rows
    assert rows.get("toolu_uparret") != "ok"
    assert rows.get("toolu_besvaret") == "ok", rows


@pytest.mark.parametrize("provider,stdout", [
    ("claude-cli", '\n'.join([
        '{"type":"system","subtype":"init","session_id":"native-session"}',
        '{"type":"assistant","message":{"content":[{"type":"text","text":"partial"}]}}',
    ])),
    ("claude-cli", '{"type":"result","is_error":true,"result":"turn failed"}'),
    ("claude-cli", '\n'.join([
        '{"type":"assistant","message":{"content":[{"type":"text","text":"partial"}]}}',
        '{"type":"result","subtype":"error_max_turns","is_error":false,"errors":["turn limit"]}',
    ])),
    ("agy-cli", '{"event":"init","conversation_id":"native-session"}'),
    ("agy-cli", '{"event":"result","result":{"status":"ERROR","error":"turn failed"}}'),
])
def test_failed_cli_parser_preserves_recovery_checkpoint(monkeypatch, tmp_path, provider, stdout):
    """Exit-zero rejected output must retain the same recovery evidence as Codex."""
    import core.services.agent_cli_backend as b
    import core.services.cli_stream as stream

    class FinishedProc:
        returncode = 0
        pid = 12345

    monkeypatch.setattr(b, "resolve_executable", lambda p: "/bin/true")
    monkeypatch.setattr(b, "admission_reason", lambda p: "")
    monkeypatch.setattr(b, "_assignment", lambda aid: {"assignment_id": "asg-recovery"})
    monkeypatch.setattr(b, "_working_root", lambda agent, asg: (str(tmp_path), False))
    monkeypatch.setattr(b, "_claude_spawn_env", lambda p: {})
    monkeypatch.setattr(b.subprocess, "Popen", lambda *a, **k: FinishedProc())
    monkeypatch.setattr(stream, "stream_process", lambda *a, **k: {
        "stdout": stdout, "stderr": "", "session_id": "native-session",
        "cancelled": False, "timed_out": False, "still_running": False,
    })
    checkpoints = []
    monkeypatch.setattr(b, "_skriv_abort_checkpoint", lambda **kw: checkpoints.append(kw))
    with pytest.raises(b.CliBackendError):
        b.run_task_cli(
            agent={"agent_id": "agent-x", "provider": provider, "model": "default",
                   "tool_policy": "read-only-runtime"},
            prompt="inspect the original requirement", run_id="run-recovery",
        )
    assert len(checkpoints) == 1
    saved = checkpoints[0]
    assert saved["grund"] == "terminal_failure"
    assert saved["session_id"] == "native-session"
    assert saved["assignment_id"] == "asg-recovery"
    assert saved["run_id"] == "run-recovery"
    assert saved["stdout"] == stdout
    assert "inspect the original requirement" in saved["mandate"]


@pytest.mark.parametrize('artifact_state', ['missing', 'invalid_utf8'])
def test_codex_unreadable_final_artifact_preserves_checkpoint(monkeypatch, tmp_path, artifact_state):
    """A completed stream cannot replace an unreadable final delivery file."""
    from pathlib import Path
    import core.services.agent_cli_backend as b
    import core.services.cli_stream as stream

    class FinishedProc:
        returncode = 0
        pid = 12345

    def popen(cmd, **kwargs):
        path = Path(cmd[cmd.index('--output-last-message') + 1])
        if artifact_state == 'missing':
            path.unlink()
        else:
            path.write_bytes(b'\xff\xfe')
        return FinishedProc()

    stdout = '\n'.join([
        '{"type":"thread.started","thread_id":"native-codex-session"}',
        '{"type":"turn.completed"}',
    ])
    monkeypatch.setattr(b, 'resolve_executable', lambda p: '/bin/true')
    monkeypatch.setattr(b, 'admission_reason', lambda p: '')
    monkeypatch.setattr(b, '_assignment', lambda aid: {'assignment_id': 'asg-final-artifact'})
    monkeypatch.setattr(b, '_working_root', lambda agent, asg: (str(tmp_path), False))
    monkeypatch.setattr(b, '_claude_spawn_env', lambda p: {})
    monkeypatch.setattr(b.subprocess, 'Popen', popen)
    monkeypatch.setattr(stream, 'stream_process', lambda *a, **k: {
        'stdout': stdout, 'stderr': '', 'session_id': 'native-codex-session',
        'cancelled': False, 'timed_out': False, 'still_running': False,
    })
    saved = []
    monkeypatch.setattr(b, '_skriv_abort_checkpoint', lambda **kw: saved.append(kw))
    with pytest.raises(b.CliBackendError, match='slutfil') as caught:
        b.run_task_cli(agent={'agent_id': 'agent-output', 'provider': 'codex-cli',
                             'model': 'default', 'tool_policy': 'read-only-runtime'},
                       prompt='original task', run_id='run-output')
    assert isinstance(caught.value.__cause__, (OSError, UnicodeError))
    assert len(saved) == 1
    assert saved[0]['grund'] == 'no_delivery'
    assert saved[0]['session_id'] == 'native-codex-session'
    assert saved[0]['assignment_id'] == 'asg-final-artifact'
    assert saved[0]['stdout'] == stdout
    assert saved[0]['mandate'] == 'original task'
