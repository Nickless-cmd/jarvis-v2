"""Scenarie 85: rollback / flag off retains prior stable UI (18/12-2026).

Baseline = hvad standardstien (flag aldrig sat) leverer for en fast
tur. Målingen: (a) flag ON ændrer outputtet (baseline er meningsfuld),
(b) efter ON → OFF er outputtet byte-identisk med baseline, (c) alle flag er
slukket for fravær/off/ulæseligt, og (d) flag-OFF-handlingsvejen er lukket.
Flagenes fail-retning dokumenteres: UI-feature-flag (render-ack, action-manifest)
falder TIL SLUKKET; sikkerheds-/scope-flag (revision-scope, tool-projektion)
falder TIL HÅNDHÆVELSE — begge er fail-closed i deres eget domæne.
"""
from __future__ import annotations

import json

import pytest

from core.services.flade_stream_gate import FladeReleaseGate

SURFACE = {"type": "stats", "items": [{"label": "A", "value": "1"}, {"label": "B", "value": "2"},
                                      {"label": "C", "value": "3"}]}
TEKST = "Her er tallene:\n```jarvis-ui\n" + json.dumps(SURFACE) + "\n```\nSlut."
CHUNKS = [TEKST[i:i + 7] for i in range(0, len(TEKST), 7)]


def _koer(identity: bool):
    gate = FladeReleaseGate(run_id="r85", fail_closed=True, identity_enabled=identity)
    ud, flader = "", []
    for c in CHUNKS:
        r = gate.feed_structured(c)
        ud += r.text
        flader += list(r.surfaces)
    r = gate.flush_structured()
    ud += r.text
    flader += list(r.surfaces)
    return ud, flader


def _produktions_levering():
    """Samme flagbinding som visible_delivery/visible_runs_sse_v2 bruger."""
    from core.services.flade_render_ack_state import enabled
    return _koer(enabled())


def _saet(key, value):
    from core.runtime.db import set_runtime_state_value
    set_runtime_state_value(key, value)


def test_flag_off_efter_on_leverer_byte_identisk_baseline(isolated_runtime):
    baseline_tekst, baseline_flader = _produktions_levering()  # flag aldrig sat
    assert baseline_flader == []
    assert "```jarvis-ui" in baseline_tekst

    _saet("flade_render_ack_pilot", "on")
    on_tekst, on_flader = _produktions_levering()
    assert on_flader, "flag ON skal faktisk give overflade-identitet (ellers måler baseline intet)"

    _saet("flade_render_ack_pilot", "off")  # rollback
    off_tekst, off_flader = _produktions_levering()
    assert (off_tekst, off_flader) == (baseline_tekst, baseline_flader)


def test_frossen_baseline_for_standardstien(isolated_runtime):
    tekst, flader = _produktions_levering()
    assert flader == []
    # Frosset: standardstien lader fladen stå ordret i teksten (ingen identitetsstempel)
    assert tekst == TEKST
    assert tekst.endswith("```\nSlut.")
    assert "surface_id" not in tekst and "revision" not in tekst


@pytest.mark.parametrize("vaerdi", [None, "off", "0", "false", "", "garbage", 0, False])
def test_render_ack_flag_er_slukket_for_alt_andet_end_eksplicit_on(isolated_runtime, vaerdi):
    from core.services import flade_render_ack_state as st
    if vaerdi is not None:
        _saet("flade_render_ack_pilot", vaerdi)
    assert st.enabled() is False


def test_render_ack_flag_ulaeseligt_er_slukket(monkeypatch):
    from core.services import flade_render_ack_state as st

    def boom():
        raise RuntimeError("db nede")
    monkeypatch.setattr(st, "_read_flag", boom)
    assert st.enabled() is False


def test_action_manifest_flag_slukket_eller_ulaeseligt_giver_ingen_handlingsvej(isolated_runtime, monkeypatch):
    from fastapi import HTTPException
    from core.services import flade_action_manifest as fam
    assert fam.enabled() is False                     # aldrig sat
    _saet("flade_action_manifest_pilot", True)
    assert fam.enabled() is True
    _saet("flade_action_manifest_pilot", False)       # rollback
    assert fam.enabled() is False
    _saet("flade_action_manifest_pilot", "maaske")    # ugyldigt: ingen tavs aktivering
    with pytest.raises(HTTPException) as exc:
        fam.enabled()
    assert exc.value.status_code == 503


def test_fail_retning_er_konsistent_pr_flagklasse(isolated_runtime, monkeypatch):
    """UI-flag falder slukket; sikkerhedsflag falder til håndhævelse (afklaring af 85)."""
    from core.services import flade_revision_authority as ra, tool_client_projection as tcp
    monkeypatch.setattr("core.runtime.db_core.connect",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("db nede")))
    # sikkerhedsflag: ulæseligt = håndhæv (True betyder «beskyt»)
    assert ra.enabled() is True
    assert tcp._enabled() is True
