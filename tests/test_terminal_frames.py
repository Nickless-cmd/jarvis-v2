"""Terminale frames for et synligt run — udskilt fra visible_runs (Boy Scout).

To ting pinnes: (1) frames og events er de samme som før flytningen, og
(2) en patch af ``visible_runs.<navn>`` rammer stadig, fordi funktionerne slår
deres afhængigheder op ved kald (``vr.<navn>``). Det andet er hele grunden til at
udskilningen ikke bruger ``from visible_runs import _sse``, som binder en kopi.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.services import visible_runs as vr
from core.services.visible_runs_sections import terminal_frames as tf


@pytest.fixture
def optaget(monkeypatch):
    log = {"frames": [], "events": [], "trace": []}
    monkeypatch.setattr(vr, "_sse", lambda event, payload: log["frames"].append((event, payload)) or f"{event}")
    monkeypatch.setattr(vr, "_set_orb_phase", lambda _p: None)
    monkeypatch.setattr(vr, "_visible_trace_payload", lambda run: {"run_id": run.run_id})
    monkeypatch.setattr(vr, "get_visible_run_controller", lambda rid: None)
    monkeypatch.setattr(vr, "_get_visible_run_control", lambda rid: {})
    monkeypatch.setattr(vr, "get_last_visible_execution_trace", lambda: {})
    monkeypatch.setattr(vr, "_update_visible_execution_trace", lambda run, upd: log["trace"].append(upd))
    monkeypatch.setattr(vr.event_bus, "publish", lambda kind, payload: log["events"].append((kind, payload)))
    return log


RUN = SimpleNamespace(run_id="r1", lane="primary", provider="p", model="m")


def test_fejlet_run_sender_trace_delvis_tekst_failed_og_done(optaget):
    frames = list(tf._fail_visible_run(RUN, "boom", partial_text=" delvist "))
    assert frames == ["trace", "delta", "failed", "done"]
    assert [e for e, _ in optaget["frames"]] == ["trace", "delta", "failed", "done"]
    assert optaget["frames"][1][1]["delta"] == "delvist"
    assert optaget["frames"][2][1] == {"type": "failed", "run_id": "r1", "status": "failed",
                                       "error": "boom"}
    assert optaget["trace"][0]["final_status"] == "failed"
    kind, payload = optaget["events"][0]
    assert kind == "runtime.visible_run_failed"
    assert payload["status"] == "failed" and payload["run_id"] == "r1"


def test_annulleret_run_sender_trace_cancelled_og_done(optaget):
    frames = list(tf._cancel_visible_run(RUN))
    assert frames == ["trace", "cancelled", "done"]
    assert optaget["trace"][0]["final_status"] == "cancelled"
    kind, payload = optaget["events"][0]
    assert kind == "runtime.visible_run_cancelled"
    assert payload["status"] == "cancelled"


@pytest.mark.parametrize("navn", ["_fail_visible_run", "_cancel_visible_run"])
def test_de_gamle_navne_er_re_eksporteret_som_samme_objekt(navn):
    assert getattr(vr, navn) is getattr(tf, navn)
