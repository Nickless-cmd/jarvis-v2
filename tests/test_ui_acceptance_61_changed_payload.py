"""Acceptscenarie 61 «changed payload invalidates approval» — ende-til-ende.

Kortet bygges af den ÆGTE kortbygger (`approval_runtime.build_request`), gemmes
i delt tilstand, nyttelasten ændres EFTER visning, og `resolve_pending_approval`
skal afvise uden at udføre. Dækker hullet mellem digest-enhedstests og
approval-kort -> resolve.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

import core.services.visible_runs as VR
import core.services.visible_runs_approvals as A
from core.services import approval_runtime as AR


@pytest.fixture
def run():
    return SimpleNamespace(run_id="r1", session_id="s1", user_id="bjorn",
                           autonomous=False)


def _fang(monkeypatch) -> list[tuple]:
    import core.tools.simple_tools as ST
    kaldt: list[tuple] = []
    monkeypatch.setattr(ST, "execute_tool_force",
                        lambda n, a, **k: (kaldt.append((n, dict(a))), {"status": "ok"})[1])
    monkeypatch.setattr(ST, "format_tool_result_for_model", lambda n, r: "ok")
    return kaldt


def _vis_kort(run, args):
    kort = AR.build_request(tool_name="bash", arguments=args,
                            result={"status": "approval_needed"}, run=run)
    assert kort["invocation_digest"]
    return kort


def test_61_aendrede_argumenter_i_delt_tilstand_afvises(isolated_runtime, monkeypatch, run):
    kaldt = _fang(monkeypatch)
    kort = _vis_kort(run, {"command": "ls"})
    VR.saet_godkendelse("a61", kort)
    # nyttelasten ændres i den delte tilstand EFTER kortet er vist
    delt = VR._get_visible_approval_state("a61") or VR.fjern_godkendelse("a61")
    delt = dict(delt)
    delt["arguments"] = {"command": "rm -rf /tmp/x"}
    VR.saet_godkendelse("a61", delt)

    ud = A.resolve_pending_approval("a61", approved=True, answered_by="bjorn")

    assert kaldt == []
    assert ud["status"] == "error"
    assert ud.get("outcome") == "rejected_before_execution"


def test_61_uaendret_kort_fra_aegte_bygger_udfoeres(isolated_runtime, monkeypatch, run):
    kaldt = _fang(monkeypatch)
    VR.saet_godkendelse("a61ok", _vis_kort(run, {"command": "ls"}))
    ud = A.resolve_pending_approval("a61ok", approved=True, answered_by="bjorn")
    assert ud["status"] == "ok"
    assert [k[0] for k in kaldt] == ["bash"]


def test_61_afvist_kort_kan_ikke_genbruges_efter_aendring(isolated_runtime, monkeypatch, run):
    kaldt = _fang(monkeypatch)
    kort = _vis_kort(run, {"command": "ls"})
    kort["arguments"] = {"command": "id"}
    VR.saet_godkendelse("a61b", kort)
    assert A.resolve_pending_approval("a61b", approved=True)["status"] == "error"
    again = A.resolve_pending_approval("a61b", approved=True)
    assert again["status"] == "error"
    assert kaldt == []
