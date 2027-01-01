"""Unit tests for verification_gate (R2 of reasoning-layer rollout)."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from core.services.verification_gate import (
    _scan,
    _shell_targets,
    evaluate_verification_gate,
    verification_gate_section,
)


def _evt(tool: str, status: str = "ok", minutes_ago: float = 1.0, kind: str = "tool.completed", extra_payload: dict | None = None) -> dict:
    payload = {"tool": tool, "status": status}
    if extra_payload:
        payload.update(extra_payload)
    return {
        "kind": kind,
        "created_at": (datetime.now(UTC) - timedelta(minutes=minutes_ago)).isoformat(),
        "payload": payload,
    }


def test_scan_classifies_mutations_and_verifies():
    events = [
        _evt("write_file", "ok"),
        _evt("verify_file_contains", "ok"),
        _evt("read_file", "ok"),  # neither mutation nor verify
    ]
    s = _scan(events)
    assert len(s["mutations"]) == 1
    assert len(s["verifies"]) == 1
    assert len(s["failed_verifies"]) == 0


def test_failed_verify_counted():
    events = [
        _evt("verify_file_contains", "failed"),
    ]
    s = _scan(events)
    assert len(s["failed_verifies"]) == 1


def test_evaluate_returns_zero_on_empty():
    with patch("core.services.verification_gate._recent_events", return_value=[]):
        result = evaluate_verification_gate()
    assert result["mutation_count"] == 0
    assert result["verify_count"] == 0
    assert result["unverified_count"] == 0


def test_evaluate_unverified_signal():
    events = [_evt("write_file"), _evt("write_file"), _evt("edit_file")]
    with patch("core.services.verification_gate._recent_events", return_value=events):
        result = evaluate_verification_gate()
    assert result["mutation_count"] == 3
    assert result["unverified_count"] == 3
    assert result["suggestions"]
    assert any("verify_file_contains" in s for s in result["suggestions"])


def test_evaluate_balanced_no_warning():
    events = [_evt("write_file"), _evt("verify_file_contains")]
    with patch("core.services.verification_gate._recent_events", return_value=events):
        result = evaluate_verification_gate()
    assert result["mutation_count"] == 1
    assert result["verify_count"] == 1
    assert result["unverified_count"] == 0


def test_section_returns_none_when_clean():
    with patch("core.services.verification_gate._recent_events", return_value=[]):
        assert verification_gate_section() is None


def test_section_surfaces_failed_verify():
    events = [_evt("verify_file_contains", "failed")]
    with patch("core.services.verification_gate._recent_events", return_value=events):
        section = verification_gate_section()
    assert section is not None
    assert "fejlede" in section.lower() or "failed" in section.lower()


def test_section_surfaces_unverified():
    events = [_evt("write_file"), _evt("write_file"), _evt("write_file")]
    with patch("core.services.verification_gate._recent_events", return_value=events):
        section = verification_gate_section()
    assert section is not None
    assert "verify_file_contains" in section


def test_tool_exec_wrapper():
    from core.services.verification_gate import _exec_verification_status
    with patch("core.services.verification_gate._recent_events", return_value=[]):
        result = _exec_verification_status({"minutes": 5})
    assert result["status"] == "ok"
    assert result["window_minutes"] == 5


def test_tool_exec_clamps_minutes():
    from core.services.verification_gate import _exec_verification_status
    with patch("core.services.verification_gate._recent_events", return_value=[]):
        result = _exec_verification_status({"minutes": 9999})
    assert result["window_minutes"] == 120


# ── R2 noise-reduktion: shell-kommando-klassifikator (2026-06-13) ────────
import pytest
from core.services.verification_gate import shell_command_is_mutating, _scan


@pytest.mark.parametrize("cmd", [
    "grep -rn foo bar/", "cat file.py", "ls -la", "git status",
    "git log --oneline -5", "git diff", "systemctl status jarvis-api",
    "ps aux | grep python", "wc -l *.py", 'find . -name "*.py"', "echo hej",
    'sed -n "1,5p" f.py', "journalctl -u x", "ollama list", "head -40 x.md",
])
def test_readonly_shell_not_mutating(cmd):
    assert shell_command_is_mutating(cmd) is False


@pytest.mark.parametrize("cmd", [
    "rm -rf /tmp/x", "git commit -m x", "git push origin main",
    "sed -i s/a/b/ f", "echo x > file", "cat a >> b",
    "systemctl restart jarvis-api", "mv a b", "dpkg -i x.deb",
    "pip install foo", "python script.py", "sudo systemctl restart x",
    "mkdir newdir", "touch f", "curl -X POST url",
])
def test_mutating_shell_is_mutating(cmd):
    assert shell_command_is_mutating(cmd) is True


# ── python / pytest / curl: læsning vs mutation (2026-10-26) ──────────────
# Målt: fem beviseligt læsende kommandoer blev talt som mutation og brændte
# R2.5-loftet — så `bash` blev blokeret netop fordi jeg verificerede.
# Retningen er den samme som for `sed`, `sqlite3` og `ssh`: kun det der SELV
# er beviseligt læsning slipper igennem; alt andet er fortsat en mutation.
@pytest.mark.parametrize("cmd", [
    "python3 -m pytest tests/ -q",
    "/home/bs/miniconda3/envs/ai/bin/python3 -m pytest tests/test_x.py",
    "python3 -m unittest discover",
    "pytest tests/ -q",
    "python3 -c 'print(1)'",
    "python3 -c 'import sqlite3; print(sqlite3.connect(\"file:/x.db?mode=ro\", uri=True).execute(\"SELECT 1\").fetchall())'",
    "python3 - <<'PY'\nimport sqlite3\nprint(sqlite3.connect('file:/x.db?mode=ro', uri=True).execute('SELECT 1').fetchall())\nPY",
    "curl -s http://127.0.0.1:8080/health",
    "curl -s -X GET http://127.0.0.1:8080/health",
    "curl -sI https://example.com",
])
def test_readonly_python_pytest_curl_not_mutating(cmd):
    assert shell_command_is_mutating(cmd) is False


@pytest.mark.parametrize("cmd", [
    "python3 -c 'open(\"a.txt\",\"w\").write(\"x\")'",
    "python3 -c 'import os; os.remove(\"x\")'",
    "python3 -c 'import subprocess; subprocess.run([\"ls\"])'",
    "python3 -c 'import shutil; shutil.rmtree(\"x\")'",
    "python3 - <<'PY'\nimport sqlite3\nsqlite3.connect('x.db').execute('INSERT INTO t VALUES (1)')\nPY",
    "python3 script.py",
    "curl -s -X POST http://127.0.0.1:8080/x",
    "curl -s -d 'a=1' http://x",
    "curl -s -o out.txt http://x",
    "curl -s -T file http://x",
])
def test_mutating_python_curl_is_mutating(cmd):
    assert shell_command_is_mutating(cmd) is True


def test_empty_command_not_mutating():
    assert shell_command_is_mutating("") is False
    assert shell_command_is_mutating("   ") is False


def test_scan_skips_readonly_bash():
    # En read-only bash (mutating=False) tæller IKKE som mutation.
    events = [
        {"kind": "tool.completed", "created_at": "2026-06-13T00:00:00+00:00",
         "payload": {"tool": "bash", "status": "ok", "mutating": False}},
        {"kind": "tool.completed", "created_at": "2026-06-13T00:00:01+00:00",
         "payload": {"tool": "bash", "status": "ok", "mutating": True}},
    ]
    scan = _scan(events)
    assert len(scan["mutations"]) == 1  # kun den mutating bash


def test_scan_legacy_bash_without_flag_counts():
    # Gamle events uden "mutating"-flag → default True (sikkerhed/back-compat).
    events = [
        {"kind": "tool.completed", "created_at": "2026-06-13T00:00:00+00:00",
         "payload": {"tool": "bash", "status": "ok"}},
    ]
    assert len(_scan(events)["mutations"]) == 1


# ── §7.2: egress-frit Central-observe af gate-beslutningen ───────────────
import core.services.verification_gate as _vg_mod


def _capture_observe(monkeypatch):
    """Fang record_private-kald via central_private_observe (som gaten importerer lokalt)."""
    calls: list[dict] = []
    import core.services.central_private_observe as cpo

    def _fake(cluster, nerve, *, value=1.0, meta=None, reason=""):
        calls.append({"cluster": cluster, "nerve": nerve, "value": value,
                      "meta": meta or {}, "reason": reason})
        return True

    monkeypatch.setattr(cpo, "record_private", _fake)
    return calls


def test_section_observes_pass_when_clean(monkeypatch):
    calls = _capture_observe(monkeypatch)
    with patch("core.services.verification_gate._recent_events", return_value=[]):
        assert verification_gate_section() is None
    assert len(calls) == 1
    c = calls[0]
    assert c["cluster"] == "review"
    assert c["nerve"] == "verification_gate"
    assert c["value"] == 1.0
    assert c["meta"]["decision"] == "pass"


def test_section_observes_surface_when_unverified(monkeypatch):
    calls = _capture_observe(monkeypatch)
    events = [_evt("write_file"), _evt("write_file"), _evt("write_file")]
    with patch("core.services.verification_gate._recent_events", return_value=events):
        section = verification_gate_section()
    assert section is not None
    assert len(calls) == 1
    c = calls[0]
    assert c["value"] == 0.0
    assert c["meta"]["decision"] == "surface"
    assert c["meta"]["unverified"] == 3


def test_observe_never_touches_eventbus(monkeypatch):
    # Egress-frit: gate-observe må ALDRIG nå eventbus (§24.4).
    published: list = []
    import core.eventbus.bus as bus
    monkeypatch.setattr(bus.event_bus, "publish", lambda *a, **k: published.append((a, k)))
    with patch("core.services.verification_gate._recent_events", return_value=[]):
        verification_gate_section()
    assert published == []


def test_observe_failure_does_not_break_gate(monkeypatch):
    # Self-safe: observe-fejl må aldrig ændre gate-beslutningen.
    import core.services.central_private_observe as cpo
    monkeypatch.setattr(cpo, "record_private",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    with patch("core.services.verification_gate._recent_events", return_value=[]):
        assert verification_gate_section() is None  # gaten fungerer stadig


# ── record_surface er OPT-IN (10. sep 2026) ────────────────────────────────
# Maalt: funktionen har fire kaldere, men kun prompt_contract viser teksten.
# Shadow (post_output) og reasoning_detectors kasserede verdict'et og skrev
# alligevel heed-telemetri — 56 af 133 surfaces i doegnet (42 %) var advarsler
# ingen nogensinde saa, og de talte som «ignored» i heed-raten.

def test_section_does_not_record_by_default(monkeypatch):
    """En surface der IKKE injiceres i en prompt maa ikke taelle i heed-raten."""
    calls: list = []
    import core.services.verification_gate_telemetry as vgt
    monkeypatch.setattr(vgt, "record_surface", lambda **kw: calls.append(kw))
    events = [_evt("write_file"), _evt("write_file")]
    with patch("core.services.verification_gate._recent_events", return_value=events):
        assert verification_gate_section() is not None
    assert calls == []


def test_section_records_when_injected(monkeypatch):
    """Kaldestedet der FAKTISK viser teksten beder eksplicit om at faa den maalt."""
    calls: list = []
    import core.services.verification_gate_telemetry as vgt
    monkeypatch.setattr(vgt, "record_surface", lambda **kw: calls.append(kw))
    events = [_evt("write_file"), _evt("write_file")]
    with patch("core.services.verification_gate._recent_events", return_value=events):
        assert verification_gate_section(record=True) is not None
    assert len(calls) == 1
    assert calls[0]["unverified_count"] == 2


# ── Mutations-tælling: støj vs. ægte mutationer (19. sep 2026) ──────────────
# Målt: R2.5's tærskel (fast=8) blev aldrig nået i praksis, og en del af
# grunden var at read-only kald bag et indledende `cd` blev talt som
# mutationer. Samme tur havde 7 "mutationer" hvoraf 5 var `cd X && grep …`.

def test_cd_praefiks_er_read_only():
    """`cd` muterer kun shellens cwd — den må ikke tælle som mutation."""
    from core.services.verification_gate import shell_command_is_mutating
    assert not shell_command_is_mutating("cd /media/projects/jarvis-v2 && grep -rn x core/")
    assert not shell_command_is_mutating("cd /tmp && echo hej && cat fil.py")
    assert not shell_command_is_mutating("cd /tmp && sed -n '1,10p' f")


def test_redirect_og_ukendt_kommando_er_stadig_mutation():
    """Vigtigt: `cd`-reglen må IKKE svække gaten. Ægte skrivninger fanges."""
    from core.services.verification_gate import shell_command_is_mutating
    assert shell_command_is_mutating("cd /x && echo y > fil")
    assert shell_command_is_mutating("cd /x && systemctl restart foo")
    assert shell_command_is_mutating("rm -rf /tmp/x")
    assert shell_command_is_mutating("cd /x && sqlite3 db 'UPDATE t SET a=1'")


def test_sqlite3_SKRIVENDE_punkt_kommandoer_er_mutationer():
    """Strammet 20/9-2026. Første udgave sagde «starter den med et punktum, er
    det en læsning» — men `.import` skriver rækker, `.read` kører vilkårlig SQL
    fra en fil, og `.shell` kører kommandoer helt udenfor basen. De blev talt
    som kig tilbage.

    Det er ikke kun et telemetri-tal: `r2_5_haandhaevelse.er_mutation` bruger
    samme klassifikation, og den BLOKERER. En skrivning der ser ud som en
    læsning, ville slippe forbi en aktiv blok."""
    from core.services.verification_gate import shell_command_is_mutating
    assert shell_command_is_mutating('sqlite3 db ".import data.csv t"')
    assert shell_command_is_mutating('sqlite3 db ".read migrering.sql"')
    assert shell_command_is_mutating('sqlite3 db ".shell rm -rf /tmp/x"')
    assert shell_command_is_mutating('sqlite3 db ".restore sikkerhedskopi.db"')
    assert shell_command_is_mutating('sqlite3 db ".output ud.txt"')
    # De læsende punkt-kommandoer skal stadig slippe igennem.
    assert not shell_command_is_mutating('sqlite3 db ".schema events"')
    assert not shell_command_is_mutating('sqlite3 db ".tables"')


def test_sqlite3_ALLE_saetninger_skal_vaere_laesninger():
    """Første ord afgjorde hele kaldet. `sqlite3 db "select 1" "delete from t"`
    er en sletning, uanset hvad det første argument siger."""
    from core.services.verification_gate import shell_command_is_mutating
    assert shell_command_is_mutating('sqlite3 db "select 1" "delete from t"')
    assert shell_command_is_mutating('sqlite3 db "SELECT 1" ".import x.csv t"')
    assert not shell_command_is_mutating('sqlite3 db "SELECT 1" "SELECT 2"')


def test_sqlite3_PRAGMA_der_saetter_er_en_mutation():
    """`PRAGMA table_info(...)` læser. `PRAGMA journal_mode = WAL` ændrer
    basen — lighedstegnet er forskellen."""
    from core.services.verification_gate import shell_command_is_mutating
    assert shell_command_is_mutating('sqlite3 db "PRAGMA journal_mode=WAL"')
    assert shell_command_is_mutating('sqlite3 db "PRAGMA user_version = 5"')
    assert not shell_command_is_mutating('sqlite3 db "PRAGMA table_info(events)"')
    assert not shell_command_is_mutating('sqlite3 db "PRAGMA database_list"')


def test_sqlite3_WITH_kan_skjule_en_sletning():
    """SQLite tillader `WITH x AS (...) DELETE FROM ...`. Derfor står WITH ikke
    på listen over læsende sætninger — et ja på første ord ville være et ja til
    en sletning."""
    from core.services.verification_gate import shell_command_is_mutating
    assert shell_command_is_mutating('sqlite3 db "WITH x AS (SELECT 1) DELETE FROM t"')


def test_sqlite3_anfoerselstegn_overlever_tokeniseringen():
    """Med en naiv `split()` blev «sqlite3 db "SELECT 1"» til fire tokens, og
    SQL'en faldt fra hinanden midt i sin egen anførselstegns-gruppe."""
    from core.services.verification_gate import shell_command_is_mutating
    assert not shell_command_is_mutating(
        'cd /home/bs/.jarvis-v2/state && sqlite3 jarvis.db "SELECT kind FROM events"')
    assert not shell_command_is_mutating('sqlite3 -readonly db "select count(*) from t"')
    # Uafbalanceret: tvivl er en mutation.
    assert shell_command_is_mutating('sqlite3 db "SELECT 1')
    # Uden SQL overhovedet (interaktiv) — konservativt en mutation.
    assert shell_command_is_mutating("sqlite3 db")
    # Input fra en fil kan indeholde hvad som helst.
    assert shell_command_is_mutating("sqlite3 db < migrering.sql")


def test_sqlite3_er_kontekst_foelsom():
    """sqlite3 som `sed`: læsende SQL er et kig tilbage, skrivende er en
    mutation. Målt 20/9-2026: DB-research-queries blev talt som mutationer
    og forurenede heed-raten. Konservativt — tvivl tæller som mutation."""
    from core.services.verification_gate import shell_command_is_mutating
    assert not shell_command_is_mutating(
        "cd /home/bs/.jarvis-v2/state && sqlite3 jarvis.db \"SELECT kind FROM events\"")
    assert not shell_command_is_mutating("sqlite3 db 'PRAGMA table_info(events)'")
    assert not shell_command_is_mutating("sqlite3 db '.schema events'")
    # Skrivende SQL — stadig mutation.
    assert shell_command_is_mutating("sqlite3 db 'UPDATE t SET a=1'")
    assert shell_command_is_mutating("sqlite3 db 'DELETE FROM events'")
    assert shell_command_is_mutating("sqlite3 db 'DROP TABLE events'")
    # Uden genkendelig SQL: konservativt mutation.
    assert shell_command_is_mutating("sqlite3 db")


def test_fil_mutation_med_indbygget_readback_taeller_som_verify():
    """edit_file/write_file bærer siden cf2f6b3f8 selv filstumpen fra disken.
    Beviset ligger i samme kald — mutationen må ikke tælle som uverificeret.

    Feltet hedder `readback` og ligger direkte på payloaden. Testen brugte
    tidligere `{"result": {"readback": True}}` — en form `byg_completed_payload`
    aldrig har udgivet, så den var grøn uden at kunne fyre i drift.
    """
    events = [_evt("write_file", extra_payload={"readback": True})]
    s = _scan(events)
    assert len(s["mutations"]) == 0
    assert len(s["light_verifies"]) == 1
    with patch("core.services.verification_gate._recent_events", return_value=events):
        result = evaluate_verification_gate()
    assert result["file_mutation_count"] == 1
    assert result["file_heeded_count"] == 1
    assert result["file_unverified_count"] == 0


def test_fil_mutation_uden_readback_taeller_som_mutation():
    """Readback der AFVIGER (eller mangler) er ingen verifikation."""
    for payload in ({"readback": False}, {}):
        s = _scan([_evt("write_file", extra_payload=payload)])
        assert len(s["mutations"]) == 1, payload
        assert len(s["light_verifies"]) == 0, payload


def test_staged_proposal_is_not_a_file_mutation():
    for tool in ("stage_edit_file", "stage_write_file"):
        for status in ("staged", "ok"):
            s = _scan([_evt(tool, status, extra_payload={"path": "/tmp/a"})])
            assert s["mutations"] == []


def test_shell_mutation_med_exit_nul_er_et_kig_tilbage():
    """`bash` bærer sit eget bevis i exit_code — og gaten skal læse det.

    Målt 17/11-2026: 10.174 af 12.895 shell-mutationer havde exit_code=0, men
    gaten havde NUL referencer til feltet. `bash` er ugens største
    mutationstype (24.504 kald) og den eneste uden et verify_*-værktøj, så
    advarslen kunne sige «12× bash» uden at tilbyde nogen vej ud.

    Det er en LIGHT-verifikation: exit 0 beviser at kommandoen ikke fejlede,
    ikke at udfaldet er rigtigt. Den må derfor aldrig tælle som strict.
    """
    s = _scan([_evt("bash", extra_payload={"mutating": True, "exit_code": 0})])
    assert len(s["mutations"]) == 0
    assert len(s["light_verifies"]) == 1
    assert len(s["strict_verifies"]) == 0


def test_shell_exit_1_er_TVETYDIG_og_rejser_ikke_et_flag():
    """`exit 1` betyder ikke «kommandoen fejlede».

    Målt 17/11-2026 på 25.921 bash-events: 2.379 kald havde exit 1, og de er
    blandede — `grep`/`rg` uden match og `diff` med forskel returnerer 1 som
    et GYLDIGT svar, mens en python-heredoc der rejser giver samme kode. Et
    flag på alle dem ville være 3.005 advarsler om ugen hvoraf de 70 betyder
    noget. De tælles derfor i `nonzero_shell` og advares der ikke om.

    Mutation skal den stadig være: exit 1 er intet bevis for at den virkede.
    """
    s = _scan([_evt("bash", extra_payload={"mutating": True, "exit_code": 1})])
    assert len(s["mutations"]) == 1
    assert len(s["light_verifies"]) == 0
    assert len(s["failed_shell"]) == 0
    assert len(s["nonzero_shell"]) == 1


def test_shell_der_ikke_kunne_koere_rejser_et_flag():
    """Koderne der betyder «kommandoen kørte ALDRIG færdig» skal ses.

    `status` er 'ok' fordi værktøjet selv kørte fint, så frem til 17/11-2026
    forsvandt de i mutations-tallet. 127 = kommandoen findes ikke, 124 =
    timeout, 143 = dræbt. De giver tom output der ligner succes, og det er
    præcis dem advarslen skal pege på.
    """
    for kode in (124, 126, 127, 143, 255):
        s = _scan([_evt("bash", extra_payload={"mutating": True, "exit_code": kode})])
        assert len(s["mutations"]) == 1, f"exit {kode} skal stadig være en mutation"
        assert len(s["light_verifies"]) == 0
        assert len(s["failed_shell"]) == 1, f"exit {kode} skal rejse flaget"
        assert len(s["nonzero_shell"]) == 0
        assert s["failed_shell"][0]["payload"]["exit_code"] == kode


def test_shell_mutation_uden_exit_code_er_stadig_en_mutation():
    """Mangler feltet, er der intet bevis — konservativt en mutation.

    Producenten sætter kun `exit_code` når `result` er en dict og koden ikke
    er None. Et manglende felt må ikke læses som succes.
    """
    s = _scan([_evt("bash", extra_payload={"mutating": True})])
    assert len(s["mutations"]) == 1
    assert len(s["light_verifies"]) == 0
    assert len(s["failed_shell"]) == 0


def test_read_only_shell_er_light_uanset_exit_code():
    """Read-only-grenen kommer først: et `ls` er et kig tilbage, også når det
    fejler. Det må ikke blive et `failed_shell`-flag."""
    s = _scan([_evt("bash", extra_payload={"mutating": False, "exit_code": 2})])
    assert len(s["mutations"]) == 0
    assert len(s["light_verifies"]) == 1
    assert len(s["failed_shell"]) == 0


def test_producenten_udgiver_readback_saa_gaten_kan_se_det():
    """Ende-til-ende: den ÆGTE result-form fra file_tools_exec skal give et
    payload gaten tæller som verificeret.

    Målt 17/11-2026: `_exec_write_file` satte `result["readback"]` i 2.186
    kald, men `byg_completed_payload` løftede den ikke op, og gatens gren
    læste en `result`-nøgle der ikke fandtes. Hver skrivning blev derfor talt
    som uverificeret. Denne test binder de to ender sammen — uden den kan
    begge sider være grønne hver for sig mens forbindelsen er død.
    """
    from core.tools.tool_call_telemetry import byg_completed_payload

    payload = byg_completed_payload(
        "write_file",
        "ok",
        {"path": "/tmp/x.py"},
        {"status": "ok", "path": "/tmp/x.py", "readback": True},
    )
    assert payload["readback"] is True

    s = _scan(
        [
            {
                "kind": "tool.completed",
                "created_at": datetime.now(UTC).isoformat(),
                "payload": payload,
            }
        ]
    )
    assert len(s["mutations"]) == 0
    assert len(s["light_verifies"]) == 1


def test_force_vejen_baerer_samme_bevis_som_exec_vejen(tmp_path):
    """Force-handlerne er den vej 95,3 % af alle skrivninger tager.

    Målt 17/11-2026: 2.088 af 2.192 fil-skrivninger paa syv doegn gik gennem
    `_force_write_file`/`_force_edit_file` (simple_tool_executor, force=True),
    og de to handlere laeste ALDRIG filen tilbage — kun `_exec_write_file`
    gjorde, og den bruges i 4,7 % af kaldene. Gaten spurgte derfor forgaeves
    efter et bevis der kun fandtes paa den vej ingen gik.

    Testen kalder den AEGTE handler og foerer resultatet gennem den AEGTE
    payload-bygger ind i den AEGTE gate — tre led, som hver isaer kan vaere
    groenne mens forbindelsen mellem dem er doed.
    """
    from core.tools.force_handlers import _force_edit_file, _force_write_file
    from core.tools.tool_call_telemetry import byg_completed_payload

    fil = tmp_path / "bevis.txt"

    w = _force_write_file({"path": str(fil), "content": "oprindelig\n"})
    assert w["readback"] is True
    pw = byg_completed_payload("write_file", "ok", {"path": str(fil)}, w)
    assert pw["readback"] is True
    sw = _scan([{
        "kind": "tool.completed",
        "created_at": datetime.now(UTC).isoformat(),
        "payload": pw,
    }])
    assert len(sw["mutations"]) == 0
    assert len(sw["light_verifies"]) == 1

    e = _force_edit_file(
        {"path": str(fil), "old_text": "oprindelig", "new_text": "rettet"}
    )
    assert e["readback"] is True
    pe = byg_completed_payload("edit_file", "ok", {"path": str(fil)}, e)
    se = _scan([{
        "kind": "tool.completed",
        "created_at": datetime.now(UTC).isoformat(),
        "payload": pe,
    }])
    assert len(se["mutations"]) == 0
    assert len(se["light_verifies"]) == 1


def test_force_edit_der_ikke_kan_laeses_tilbage_er_ikke_verificeret(
    tmp_path, monkeypatch: pytest.MonkeyPatch
):
    """Kan filen ikke laeses tilbage, er editen ikke et bevis.

    `_safe_readback` returnerer None naar filen ikke kan laeses — det er det
    staerkeste faresignal vi har, og det maa ikke glide igennem som «ok».
    """
    from core.tools import force_handlers

    fil = tmp_path / "ulaeselig.txt"
    fil.write_text("noget\n", encoding="utf-8")

    monkeypatch.setattr(
        "core.tools.file_tools_exec._safe_readback", lambda _p: None
    )
    e = force_handlers._force_edit_file(
        {"path": str(fil), "old_text": "noget", "new_text": "andet"}
    )
    assert e["readback"] is False
#
# `_SEG_SPLIT` delte den RÅ streng på `|`, ogsaa inde i anfoerselstegn.
# `grep "a\\|b" fil` blev derfor laest som `grep "a\\` + `b" fil` — en ukendt
# kommando — og hele det laesende kald blev talt som mutation. To af mine egne
# grep-kald blev naegtet af den grund. Samme blindhed ramte redirect-tjekket:
# `grep "a > b" fil` saa ud som en skrivning.

def test_anfoerselstegn_skiller_ikke_segmenter():
    from core.services.verification_gate import shell_command_is_mutating
    assert shell_command_is_mutating('grep -rn "inbox_gate\\|inbox_done" core/') is False
    assert shell_command_is_mutating('grep "a\\|b" fil') is False
    assert shell_command_is_mutating('echo "foo | bar"') is False
    assert shell_command_is_mutating('grep "a > b" fil') is False
    assert shell_command_is_mutating("grep 'x;y' fil") is False
    # Escaped separator UDEN for quotes er ogsaa en literal.
    assert shell_command_is_mutating("grep a\\|b fil") is False


def test_aegte_separatorer_og_redirects_fanges_stadig():
    """Vagt mod at rettelsen sjaesker gaten: uden for quotes skiller de, og
    en redirect skriver uanset hvad der staar i quotes."""
    from core.services.verification_gate import shell_command_is_mutating
    assert shell_command_is_mutating("cat fil | grep x") is False
    assert shell_command_is_mutating("grep -c x fil | wc -l") is False
    assert shell_command_is_mutating("cd /x && grep -rn y core/") is False
    assert shell_command_is_mutating("echo hi > fil") is True
    assert shell_command_is_mutating('echo "a" > fil') is True
    assert shell_command_is_mutating('cat "a b" >> "c d"') is True
    assert shell_command_is_mutating("rm -rf /tmp/x && echo klaret") is True


# ── ssh: kontekst-følsom klassificering (24/10-2026) ────────────────────────
#
# `ssh` stod hverken i `_RO_CMDS` eller `_RO_SUBCMD`, så enhver
# værtsinspektion blev talt som mutation og brændte R2.5-loftet midt i en
# måling. Nu afgøres den som `sed` og `sqlite3`: kun en fjernkommando der selv
# er ren læsning slipper igennem.

def test_ssh_fjernlaesning_er_ikke_mutation():
    from core.services.verification_gate import shell_command_is_mutating
    assert shell_command_is_mutating(
        "ssh root@10.0.0.36 'grep -n Privileged /etc/pve/lxc/105.conf'") is False
    assert shell_command_is_mutating(
        "ssh root@10.0.0.36 'cat /etc/pve/lxc/105.conf'") is False
    assert shell_command_is_mutating("ssh root@host uptime") is False
    assert shell_command_is_mutating("ssh -p 2222 root@host 'ls /var/log'") is False
    assert shell_command_is_mutating("ssh -l root host 'df -h'") is False
    assert shell_command_is_mutating("ssh -i ~/.ssh/id host 'free -m'") is False
    assert shell_command_is_mutating("sudo ssh root@host 'uptime'") is False


def test_ssh_forwarding_er_altid_mutation():
    """Forwarding gør kaldet til noget andet end en fjernkommando. Det må ikke
    kunne snige sig ind bag en læsning — heller ikke som `-o`-direktiv."""
    from core.services.verification_gate import shell_command_is_mutating
    for cmd in (
        "ssh -L 8080:localhost:80 host",
        "ssh -R 9000:localhost:22 host",
        "ssh -D 1080 host",
        "ssh -W host:22 host",
        "ssh -O check host",
        "ssh -S /tmp/sock host",
        "ssh -M host",
        "ssh -A host",
        "ssh -f host",
        "ssh -N host",
        "ssh -o LocalForward=8080:localhost:80 host",
        "ssh -o ProxyCommand='nc %h %p' host",
        "ssh -o ControlMaster=auto host",
    ):
        assert shell_command_is_mutating(cmd) is True, cmd


def test_ssh_interaktiv_og_sammensat_er_mutation():
    from core.services.verification_gate import shell_command_is_mutating
    assert shell_command_is_mutating("ssh root@host") is True
    assert shell_command_is_mutating("ssh -- host") is True
    assert shell_command_is_mutating("ssh root@host 'rm -rf /'") is True
    assert shell_command_is_mutating("ssh root@host 'ls && rm -rf /'") is True
    assert shell_command_is_mutating("ssh root@host 'echo hej > /tmp/x'") is True


def test_ssh_skævt_input_kaster_aldrig():
    """En exception midt i et bash-kald er værre end en falsk mutation: den
    vælter kaldet i stedet for at blokere det. Målt 24/10-2026 kastede gaten
    `NameError` fordi to konstanter manglede — derfor denne vagt."""
    from core.services.verification_gate import shell_command_is_mutating
    for cmd in ("ssh", "ssh -", "ssh -o", 'ssh ""', "ssh 'ubalanceret",
                "ssh -p", "ssh --", "ssh -L", 'ssh -o ""', "ssh @", "ssh -p x"):
        assert shell_command_is_mutating(cmd) is True, cmd


# ── Konkrete stier i advarslen (10/12-2026) ──────────────────────────────────
# Målt før rettelsen: strict_heed_rate = 0,0 over 72 timer. Advarslen sagde
# «overvej verify_file_contains», men verify_file_contains kræver `path`, og
# gaten udtrak aldrig stien fra mutationseventet — anbefalingen var altså ikke
# eksekverbar ud fra det den oplyste. Disse tests værner udtrækket.


def test_unverified_paths_extracted_newest_first():
    events = [
        _evt("write_file", minutes_ago=5.0, extra_payload={"path": "/tmp/aeldre.md"}),
        _evt("edit_file", minutes_ago=1.0, extra_payload={"path": "/tmp/nyere.md"}),
    ]
    with patch("core.services.verification_gate._recent_events", return_value=events):
        result = evaluate_verification_gate()
    assert result["unverified_paths"] == ["/tmp/nyere.md", "/tmp/aeldre.md"]


def test_unverified_paths_deduped():
    events = [
        _evt("write_file", minutes_ago=3.0, extra_payload={"path": "/tmp/samme.md"}),
        _evt("edit_file", minutes_ago=1.0, extra_payload={"path": "/tmp/samme.md"}),
    ]
    with patch("core.services.verification_gate._recent_events", return_value=events):
        result = evaluate_verification_gate()
    assert result["unverified_paths"] == ["/tmp/samme.md"]


def test_verified_mutation_path_not_surfaced():
    """En mutation MED readback er ikke uverificeret og må ikke navngives."""
    events = [
        _evt("write_file", minutes_ago=2.0, extra_payload={"path": "/tmp/ok.md", "readback": True}),
    ]
    with patch("core.services.verification_gate._recent_events", return_value=events):
        result = evaluate_verification_gate()
    assert result["unverified_effective"] == 0
    assert result["unverified_paths"] == []


def test_parring_kraever_at_readback_kommer_efter_mutationen():
    """En readback der lå FØR mutationen er intet bevis for den.

    Målt 13/12-2026: `unverified_effective` var `max(0, mutationer - strict -
    light)` — en global pulje uden både rækkefølge og mål. Ordens-parring
    alene ændrede intet (0 i både 1 og 7 døgn), så rækkefølgen skal prøves
    eksplicit her, ellers kan den snige sig ind igen.
    """
    events = [
        _evt("read_file", minutes_ago=5.0, extra_payload={"path": "/tmp/foer.md"}),
        _evt("write_file", minutes_ago=1.0, extra_payload={"path": "/tmp/foer.md"}),
    ]
    with patch("core.services.verification_gate._recent_events", return_value=events):
        result = evaluate_verification_gate()
    assert result["unverified_effective"] == 1


def test_parring_kraever_at_readback_rammer_samme_maal():
    """En readback af en ANDEN fil verificerer ikke denne skrivning.

    Det var den gamle forms kernefejl: puljen var global, så en læsning af
    hvad som helst ophævede en skrivning til hvad som helst. Med 12x flere
    readbacks end mutationer blev tallet derfor altid 0.
    """
    events = [
        _evt("write_file", minutes_ago=3.0, extra_payload={"path": "/tmp/skrevet.md"}),
        _evt("read_file", minutes_ago=1.0, extra_payload={"path": "/tmp/anden.md"}),
    ]
    with patch("core.services.verification_gate._recent_events", return_value=events):
        result = evaluate_verification_gate()
    assert result["unverified_effective"] == 1
    assert "/tmp/skrevet.md" in result["unverified_paths"]


def test_parring_med_samme_maal_efter_mutationen_er_verificeret():
    """Den modsatte vej: samme fil, læst bagefter — så er der kigget tilbage."""
    events = [
        _evt("write_file", minutes_ago=3.0, extra_payload={"path": "/tmp/skrevet.md"}),
        _evt("read_file", minutes_ago=1.0, extra_payload={"path": "/tmp/skrevet.md"}),
    ]
    with patch("core.services.verification_gate._recent_events", return_value=events):
        result = evaluate_verification_gate()
    assert result["unverified_effective"] == 0


def test_advarsel_baerer_kun_maal_som_stadig_mangler_opfoelgning():
    events = [
        _evt("write_file", minutes_ago=3, extra_payload={"path": "/tmp/a"}),
        _evt("write_file", minutes_ago=2, extra_payload={"path": "/tmp/b"}),
        _evt("read_file", minutes_ago=1, extra_payload={"path": "/tmp/a"}),
    ]
    with patch("core.services.verification_gate._recent_events", return_value=events):
        result = evaluate_verification_gate()
    assert result["unverified_effective"] == 1
    assert result["unverified_paths"] == ["/tmp/b"]
    assert result["warned_targets"] == ["/tmp/b"]


def test_maalloes_mutation_kan_ikke_verificeres_af_vilkaarlig_laesning():
    """Uden et fælles mål kan en vilkårlig læsning ikke bevise opfølgning."""
    events = [
        _evt("bash", minutes_ago=2.0, extra_payload={"mutating": True, "exit_code": 1}),
        _evt("read_file", minutes_ago=1.0, extra_payload={"path": "/tmp/x.md"}),
    ]
    with patch("core.services.verification_gate._recent_events", return_value=events):
        result = evaluate_verification_gate()
    assert result["unverified_effective"] == 0
    assert result["shell_action_count"] == 1
    assert result["shell_unmeasurable_count"] == 1


def test_fil_og_shell_taelles_hver_for_sig():
    events = [
        _evt("write_file", extra_payload={"path": "/tmp/a"}),
        _evt("bash", extra_payload={"mutating": True, "command": "git commit 2>/dev/null"}),
        _evt("bash", extra_payload={"mutating": False, "command": "git status"}),
        _evt("memory_upsert_section", extra_payload={"path": "/tmp/memory"}),
    ]
    with patch("core.services.verification_gate._recent_events", return_value=events):
        result = evaluate_verification_gate()
    assert result["file_mutation_count"] == 2
    assert result["file_unverified_count"] == 2
    assert result["shell_action_count"] == 1


def test_fejlet_verify_er_ikke_opfoelgning():
    events = [
        _evt("write_file", minutes_ago=3, extra_payload={"path": "/tmp/a"}),
        _evt("verify_file_contains", status="failed", minutes_ago=1, extra_payload={"path": "/tmp/a"}),
    ]
    with patch("core.services.verification_gate._recent_events", return_value=events):
        result = evaluate_verification_gate()
    assert result["unverified_effective"] == 1
    assert result["file_unverified_count"] == 1


def test_section_names_path_and_correct_param():
    """Sektionen skal give den eksekverbare form — inkl. det RIGTIGE parameter-navn.

    `expected` findes ikke i verify_file_contains; det hedder `expected_substring`.
    Skrives det forkerte navn, falder værktøjet ærligt tilbage til «exists check
    only» — et svagere bevis end advarslen bad om.
    """
    events = [_evt("write_file", minutes_ago=1.0, extra_payload={"path": "/tmp/konkret.md"})]
    with patch("core.services.verification_gate._recent_events", return_value=events):
        section = verification_gate_section()
    assert section is not None
    assert "/tmp/konkret.md" in section
    assert "expected_substring" in section

def test_shell_mutation_faar_target_udledt_af_kommandoen():
    """Uden et mål kan R2 ikke måles (12/12-2026).

    `bash` bærer aldrig payload.path (målt: 0 af 14.148 kald over syv døgn), og
    efter readback- og exit_code-grenene er shell-mutationer den ENESTE klasse
    der når `mutations`. Stien skal derfor udledes af kommandoen — ellers er
    warned_targets tom pr. konstruktion og raten udefineret.
    """
    events = [
        _evt("bash", extra_payload={"command": "sed -i s/a/b/ /tmp/x.txt", "exit_code": 3}),
    ]
    with patch("core.services.verification_gate._recent_events", return_value=events):
        svar = evaluate_verification_gate()
    assert svar["warned_targets"] == ["/tmp/x.txt"]


def test_shell_mutation_uden_sti_giver_ingen_gaet():
    """En kommando uden sti må ikke producere et falsk mål.

    Værnet skal fejle mod det der standser: hellere en tom liste end en
    advarsel der peger på noget kommandoen ikke rørte.
    """
    events = [
        _evt("bash", extra_payload={"command": "echo hej; ls -la", "exit_code": 3}),
    ]
    with patch("core.services.verification_gate._recent_events", return_value=events):
        svar = evaluate_verification_gate()
    assert svar["warned_targets"] == []


def test_redirect_og_rm_giver_begge_stier():
    """To former i samme kommando skal begge fanges — ikke kun den første."""
    events = [
        _evt(
            "bash",
            extra_payload={"command": "echo a > /tmp/one.txt && rm -rf /tmp/to", "exit_code": 3},
        ),
    ]
    with patch("core.services.verification_gate._recent_events", return_value=events):
        svar = evaluate_verification_gate()
    assert svar["warned_targets"] == ["/tmp/one.txt", "/tmp/to"]


class TestShellTargets:
    """Mål udledt af bash-kommandoen — advarslen skal pege på en fil (12/12-2026)."""

    def test_redirect_til_enhed_er_ikke_et_maal(self) -> None:
        assert _shell_targets("rg -n foo bar.py 2>/dev/null") == []

    def test_heredoc_krop_laeses_ikke_som_kommando(self) -> None:
        cmd = "cat > /tmp/probe.mjs <<'EOF'\nif (a > b.type) { }\nEOF"
        assert _shell_targets(cmd) == ["/tmp/probe.mjs"]

    def test_rm_med_redirect_rest_giver_kun_filen(self) -> None:
        assert _shell_targets("rm -f /tmp/a.txt 2>/dev/null") == ["/tmp/a.txt"]

    def test_sed_i_giver_den_redigerede_fil(self) -> None:
        assert _shell_targets("sed -i 's/a/b/' core/x.py") == ["core/x.py"]

    def test_mv_giver_begge_stier(self) -> None:
        assert _shell_targets("mv a.txt b.txt") == ["a.txt", "b.txt"]

    def test_flag_og_shell_syntaks_er_ikke_maal(self) -> None:
        assert _shell_targets("touch -c $(pwd)/x") == []

    def test_glob_moenster_er_ikke_et_maal(self) -> None:
        """Et glob kan pr. konstruktion ikke læses tilbage (målt 1/1-2027)."""
        assert _shell_targets("rm -f apps/jarvis-desk/dist-web.bak-*") == []

    def test_klippet_kommando_giver_ikke_et_halvt_maal(self) -> None:
        """Sidste token i en gemt kommando kan være skåret midt over.

        Målt 1/1-2027: 2.983 af 10.815 bash-kommandoer i syv døgn er præcis
        COMMAND_GRAENSE tegn, og alle fem ikke-eksisterende targets i vinduet
        var halve ord fra netop sådan en kommando (``n``, ``t``, ``c``, ``a``).
        """
        from core.tools.tool_call_telemetry import COMMAND_GRAENSE

        prefix = "echo hi > /tmp/ok.txt && " + " " * 320 + "touch "
        hel = prefix + "tests/test_lower_transport_and_followup_field_continuity.py"
        assert len(hel) > COMMAND_GRAENSE
        klippet = hel[:COMMAND_GRAENSE]
        assert not klippet.endswith(".py")
        assert _shell_targets(klippet) == ["/tmp/ok.txt"]


def test_recent_events_henter_kun_tool_completed(monkeypatch):
    """Vinduet skal filtrere på kind i SQL, ikke bagefter.

    Målt 13/12-2026: 306 events i 10 minutter, hvoraf 17 var
    ``tool.completed``. De 200 rå rækker dækkede 6,7 minutter, så gaten
    vurderede et kortere vindue end det den bad om — uden at det var synligt.
    """
    kaldt: dict = {}

    class _Bus:
        def by_kind_since(self, kind, *, since):
            kaldt["kind"] = kind
            kaldt["since"] = since
            return [
                {
                    "kind": "tool.completed",
                    "created_at": datetime.now(UTC).isoformat(),
                    "payload": {"tool": "write_file", "status": "ok"},
                }
            ]

        def recent(self, limit=50):  # pragma: no cover - må ikke bruges
            kaldt["recent_kaldt"] = True
            return []

    monkeypatch.setattr("core.eventbus.bus.event_bus", _Bus())
    from core.services.verification_gate import _recent_events

    events = _recent_events(minutes=10)

    assert kaldt.get("kind") == "tool.completed"
    assert datetime.fromisoformat(kaldt["since"]) <= datetime.now(UTC) - timedelta(minutes=9)
    assert "recent_kaldt" not in kaldt
    assert len(events) == 1


def test_committed_staged_batch_tracks_each_file_until_read(tmp_path, monkeypatch):
    from core.services import staged_edits
    from core.tools.tool_call_telemetry import byg_completed_payload

    monkeypatch.setattr(staged_edits, "_STAGED_DIR", tmp_path / "state")
    monkeypatch.setattr("core.services.self_mutation_lineage.record_self_mutation", lambda **kw: None)
    files = [tmp_path / "a.py", tmp_path / "b.py"]
    for path in files:
        assert staged_edits.stage_write(session_id="test", path=str(path), content="x = 1\n")["status"] == "staged"
    result = staged_edits.commit_staged("test")
    assert result["status"] == "ok"
    payload = byg_completed_payload("commit_staged_edits", "ok", {}, result)
    events = [_evt("commit_staged_edits", minutes_ago=3, extra_payload=payload),
              _evt("read_file", minutes_ago=1, extra_payload={"path": str(files[0])})]
    with patch("core.services.verification_gate._recent_events", return_value=events):
        gate = evaluate_verification_gate()
    assert gate["file_mutation_count"] == 2
    assert gate["file_unverified_count"] == 1
    assert gate["warned_targets"] == [str(files[1])]


def test_empty_staged_commit_is_not_a_file_mutation():
    from core.tools.tool_call_telemetry import byg_completed_payload

    payload = byg_completed_payload("commit_staged_edits", "ok", {}, {"results": []})
    with patch("core.services.verification_gate._recent_events", return_value=[_evt("commit_staged_edits", extra_payload=payload)]):
        gate = evaluate_verification_gate()
    assert gate["file_mutation_count"] == 0


# ── Probe 10/12-2026: urelateret læsning må ikke neutralisere en mutation ────

def test_urelateret_search_neutraliserer_ikke_maalloes_mutation():
    """memory_upsert_section bærer intet mål. En `search` i vinduet — før eller
    efter, om noget helt andet — er intet bevis for den. Gammel form
    (mutationer - strict - light) gav 0 her."""
    events = [
        _evt("search", minutes_ago=4.0, extra_payload={"query": "noget andet"}),
        _evt("memory_upsert_section", minutes_ago=2.0),
        _evt("search", minutes_ago=1.0, extra_payload={"query": "stadig urelateret"}),
    ]
    with patch("core.services.verification_gate._recent_events", return_value=events):
        result = evaluate_verification_gate()
    assert result["mutation_count"] == 1
    assert result["unverified_effective"] == 1


def test_urelateret_light_verify_paa_anden_sti_neutraliserer_ikke_mutation():
    events = [
        _evt("edit_file", minutes_ago=3.0, extra_payload={"path": "/tmp/a.md"}),
        _evt("read_file", minutes_ago=2.0, extra_payload={"path": "/tmp/b.md"}),
        _evt("find_files", minutes_ago=1.0),
    ]
    with patch("core.services.verification_gate._recent_events", return_value=events):
        result = evaluate_verification_gate()
    assert result["unverified_effective"] == 1
    assert result["unverified_paths"] == ["/tmp/a.md"]


def test_staged_edit_taelles_bevidst_ikke_men_baerer_sin_sti_end_to_end():
    """Beslutning: et staged forslag er ikke en skrivning til målfilen (se
    `_MUTATION_TOOLS_FILE`), så det tæller ikke som uverificeret mutation —
    uanset status. Stien skal dog stå i completed-payloaden (args + result),
    så et senere apply kan navngives, og gaten må ikke ændre tal af den grund."""
    from core.tools.tool_call_telemetry import byg_completed_payload

    payload = byg_completed_payload(
        "stage_edit_file", "staged", {"path": "/tmp/jarvis/x.py"},
        {"status": "staged", "path": "/tmp/jarvis/x.py"},
    )
    assert payload["path"] == "/tmp/jarvis/x.py"
    events = [{"kind": "tool.completed", "created_at": datetime.now(UTC).isoformat(),
               "payload": payload}]
    with patch("core.services.verification_gate._recent_events", return_value=events):
        result = evaluate_verification_gate()
    assert result["mutation_count"] == 0
    assert result["unverified_effective"] == 0
    assert result["unverified_paths"] == []
