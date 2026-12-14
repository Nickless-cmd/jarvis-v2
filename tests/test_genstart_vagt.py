"""I code mode genstarter Jarvis kun sig selv udskudt (Bjørn 4/12-2026).

Kommandoerne i den første tabel er dem han faktisk kørte fra synlige runs på
CT105 3/12–4/12 (events `tool.completed`), forkortet men med samme form.
"""
from __future__ import annotations

import pytest

import core.tools.tool_call_observation as observation
import core.services.tool_lifecycle_hooks as lifecycle
from core.tools import genstart_vagt as vagt
from core.tools.owner_approval import ejer_godkendt_kald
from core.tools.tool_execution_gateway import execute_force_tool_call, execute_tool_call
from core.tools.tool_scoping import reset_tool_scope, set_tool_scope


@pytest.fixture
def scope():
    tokens = []

    def saet(navn: str) -> None:
        tokens.append(set_tool_scope(navn))

    yield saet
    for t in reversed(tokens):
        reset_tool_scope(t)


@pytest.mark.parametrize("cmd", [
    "sudo systemctl restart jarvis-runtime",
    "cd /media/projects/jarvis-v2 && sudo systemctl restart jarvis-runtime.service && sleep 4",
    "sudo systemd-run --on-active=90 --unit=jarvis-deploy-autonomy systemctl restart jarvis-api",
    "sudo setsid bash -c 'sleep 100; systemctl restart jarvis-api.service' >/dev/null 2>&1 &",
    "echo x\nsudo systemctl restart jarvis-runtime\nsleep 100",
    "systemctl stop jarvis-api",
    "sudo -n systemctl try-restart jarvis-runtime",
    "systemctl kill jarvis-api",
    "service jarvis-api restart",
    "pkill -f uvicorn",
    "killall jarvis-runtime",
    "kill $(systemctl show -p MainPID --value jarvis-api)",
    # Jarvis' review 4/12 (nxm_d93e517e): samme hensigt som `pkill -f uvicorn`.
    "kill -9 $(pgrep -f uvicorn)",
    "kill $(pgrep -f 'jarvis_api')",
    "sudo kill -TERM `pgrep -f jarvis-runtime`",
    # Hele maskinen dræber turen lige så sikkert.
    "reboot",
    "sudo reboot",
    "sudo -n reboot",
    "cd /x && reboot",
    "shutdown -r now",
    "sudo shutdown now",
    "shutdown -h +1",
    "systemctl reboot",
    "sudo systemctl --no-wall poweroff",
])
def test_genstarter_genkendes(cmd):
    assert vagt.er_jarvis_genstart(cmd) is True


@pytest.mark.parametrize("cmd", [
    "systemctl show jarvis-runtime.service -p MainPID -p ExecMainStartTimestamp --no-pager",
    "systemctl show jarvis-runtime -p MainPID -p NRestarts",
    "systemctl is-active jarvis-api",
    "systemctl status jarvis-api --no-pager | grep -i stop",
    "systemctl show jarvis-api; echo restart",
    "systemctl daemon-reload; echo stop jarvis-api",
    "systemctl daemon-reload && kill %1 && echo jarvis-api",
    "journalctl -u jarvis-runtime --since -10min | grep restart",
    "pgrep -af deferred_restart.py",
    "systemctl restart nginx",
    "kill %1",
    "kill $(pgrep -f pytest)",
    "pgrep -af uvicorn",
    "last reboot | head",
    "grep -i shutdown /var/log/syslog | tail",
    "systemctl status systemd-halt.service",
    "shutdown -c",
    "cat /etc/systemd/system/jarvis-api.service",
    "echo restart jarvis-api",
    "",
    # ── Omtale er ikke handling (målt 4/12-2026, side-e2fa275ade) ──────────
    # Den første version matchede rå tekst, så alt herunder blev afvist som
    # genstart: jeg kunne hverken dokumentere, teste eller committe vagten.
    'echo "sudo systemctl restart jarvis-api"',
    "echo reboot",
    "printf '%s\\n' reboot",
    "grep -E 'reboot|poweroff|halt' /tmp/x",
    "grep -rn 'systemctl restart jarvis-api' docs/",
    "rg 'kill \\$\\(pgrep -f uvicorn\\)' core/",
    "git commit -m 'fix: vagten fanger kill $(pgrep -f uvicorn) og reboot'",
    'git log --grep="systemctl restart jarvis-runtime"',
    "git show HEAD --stat | grep reboot",
    "# systemctl restart jarvis-api",
    "cd /x  # reboot senere",
    "cat <<'EOF' > /tmp/note.txt\nsystemctl restart jarvis-api\nreboot\nEOF",
    "journalctl -u jarvis-runtime --since -10min | grep -i 'restart\\|reboot'",
    "sed -n '/reboot/p' /var/log/syslog",
])
def test_andet_genkendes_ikke(cmd):
    assert vagt.er_jarvis_genstart(cmd) is False


@pytest.mark.parametrize("cmd", [
    # Omtale må ikke slippe en ÆGTE udførelse igennem: `$(…)` og `` `…` ``
    # kører, også når de står inde i et data-argument.
    "echo $(reboot)",
    "echo `reboot`",
    "printf '%s' \"$(systemctl restart jarvis-api)\"",
    # `bash -c '…'` er en kommando-position, ikke data.
    "bash -c 'reboot'",
    "sudo bash -lc 'sleep 5; systemctl restart jarvis-runtime'",
    "eval 'reboot'",
    # Præfikser må ikke skjule kommandoen.
    "nohup reboot &",
    "env FOO=1 reboot",
    "sudo -u root systemctl restart jarvis-api",
])
def test_omtale_slipper_ikke_udfoerelse_igennem(cmd):
    assert vagt.er_jarvis_genstart(cmd) is True


def _blokeret(grund: str, forslag: dict) -> dict:
    """Vagtens svar i den form den FAKTISK har.

    `gate_type`/`message` er den klient-synlige kontrakt som begge visningsstier
    læser; uden dem bliver et afvist kald vist som `[unknown] ` med tom besked
    (målt 10/12-2026). `gate`/`error`/`remedy` bevares for bagudkompatibilitet.
    """
    besked = f"{grund}. {vagt.RAAD}"
    return {"status": "gate_blocked", "gate_type": "genstart_kun_udskudt",
            "message": besked, "gate": "genstart_kun_udskudt",
            "error": besked, "remedy": vagt.RAAD, "brug_i_stedet": forslag}


_SHELL = "genstart af jarvis-api/jarvis-runtime via shell er lukket i code mode"
_SELF = "restart_self uden defer_until_idle er lukket i code mode"
_UDSKUDT = {"tool": "restart_self", "arguments": {"defer_until_idle": True}}


@pytest.mark.parametrize("navn, args, forventet", [
    ("bash", {"command": "sudo systemctl restart jarvis-api"}, _blokeret(_SHELL, _UDSKUDT)),
    ("bash_session_run", {"session_id": "s", "command": "systemctl restart jarvis-runtime"},
     _blokeret(_SHELL, _UDSKUDT)),
    ("restart_self", {}, _blokeret(_SELF, _UDSKUDT)),
    ("restart_self", {"force": True}, _blokeret(_SELF, _UDSKUDT)),
    ("restart_self", {"services": ["jarvis-api"], "defer_until_idle": False},
     _blokeret(_SELF, {"tool": "restart_self",
                       "arguments": {"defer_until_idle": True, "services": ["jarvis-api"]}})),
    ("restart_self", {"defer_until_idle": True}, None),
    ("restart_self", {"defer_until_idle": True, "force": True}, None),
    ("bash", {"command": "systemctl show jarvis-api"}, None),
    # Operator-shellen kører på Bjørns maskine, ikke i containeren.
    ("operator_bash", {"command": "sudo systemctl restart jarvis-api"}, None),
    ("read_file", {"path": "/x"}, None),
])
def test_afvisning_i_code_mode(scope, navn, args, forventet):
    scope("code")
    assert vagt.afvisning(navn, args) == forventet


@pytest.mark.parametrize("scope_navn", ["chat", "", "autonomous"])
def test_kun_code_mode(scope, scope_navn):
    scope(scope_navn)
    assert (vagt.afvisning("restart_self", {}),
            vagt.afvisning("bash", {"command": "systemctl restart jarvis-api"})) == (None, None)


def test_bjoerns_godkendte_kort_gaar_igennem(scope):
    scope("code")
    with ejer_godkendt_kald():
        assert (vagt.afvisning("restart_self", {}),
                vagt.afvisning("bash", {"command": "systemctl restart jarvis-api"})) == (None, None)


# ── Gatewayen: vagten står FØR værktøjet kører ─────────────────────────────


@pytest.fixture
def gateway(monkeypatch):
    kald = {"udfoert": [], "observeret": []}
    monkeypatch.setattr(observation, "observe_tool_call",
                        lambda n, a, r: kald["observeret"].append((n, r.get("status"))))
    monkeypatch.setattr(lifecycle, "execute_with_hooks", lambda n, a, ex: ex())
    return kald


@pytest.mark.parametrize("gw", [execute_tool_call, execute_force_tool_call])
def test_gateway_koerer_ikke_et_blokeret_kald(scope, gateway, gw):
    scope("code")

    def udfoer():
        gateway["udfoert"].append("restart_self")
        return {"status": "ok"}

    svar = gw("restart_self", {}, execute=udfoer, internal=False)
    assert (svar["status"], svar["gate"], gateway["udfoert"]) == (
        "gate_blocked", "genstart_kun_udskudt", [])


@pytest.mark.parametrize("gw", [execute_tool_call, execute_force_tool_call])
def test_gateway_koerer_det_udskudte_kald(scope, gateway, gw):
    scope("code")
    svar = gw("restart_self", {"defer_until_idle": True},
              execute=lambda: {"status": "ok", "deferred": True}, internal=False)
    assert svar == {"status": "ok", "deferred": True}


def test_systemets_interne_kald_roeres_ikke(scope, gateway):
    scope("code")
    svar = execute_tool_call("restart_self", {}, execute=lambda: {"status": "ok"},
                             internal=True)
    assert svar == {"status": "ok"}


def test_ende_til_ende_gennem_rigtig_bash(scope):
    """Uden vagten svarer bash `approval_needed` (mutationsklassen) — aldrig
    `gate_blocked`. Kommandoen er harmløs også hvis den skulle køre."""
    import core.tools.simple_tools as st
    scope("code")
    svar = st.execute_tool("bash", {
        "command": "systemctl --user restart jarvis-api-test-findes-ikke"})
    assert (svar["status"], svar.get("gate")) == ("gate_blocked", "genstart_kun_udskudt"), svar
