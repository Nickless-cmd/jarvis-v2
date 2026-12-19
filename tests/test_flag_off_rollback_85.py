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


def test_samlet_kill_switch_slukker_alle_ui_piloter_og_bevarer_baseline(isolated_runtime):
    """Ét skift på intelligent_ui_kill_switch slukker samtlige UI-feature-piloter samtidig."""
    from core.services import (
        flade_action_manifest as fam,
        flade_render_ack_state as ack,
        flade_ui_kill_switch as ks,
        routine_pause_reconciliation as pause_rec,
        routine_pause_run_scope as pause_scope,
    )
    from core.tools import routine_readonly_tool as rot, routine_rename_tool as rrt

    baseline_tekst, baseline_flader = _produktions_levering()
    assert baseline_flader == []
    assert ks.is_active() is False

    # Tænd samtlige UI-feature-piloter (plus projektionsflaget som pause-piloten kræver).
    _saet("flade_render_ack_pilot", "on")
    _saet("flade_action_manifest_pilot", True)
    _saet("routine_card_pilot", True)
    _saet("routine_pause_approval_pilot", True)
    _saet("tool_client_projection_pilot", True)

    assert ack.enabled() is True
    assert fam.enabled() is True
    assert rot.enabled() is True
    assert pause_scope.enabled() is True
    on_tekst, on_flader = _produktions_levering()
    assert on_flader, "med piloter tændt skal FladeReleaseGate udsende overfladeidentitet"

    # Ét enkelt skift på master kill-switchen — ingen individuelle pilotflag røres.
    _saet(ks.KEY, True)
    assert ks.is_active() is True
    assert ack.enabled() is False
    assert fam.enabled() is False
    assert rot.enabled() is False
    assert pause_scope.enabled() is False
    assert rot.list_routines({})["status"] == "error"
    assert rrt.rename_routine({"routine_id": "r1", "name": "Ny"})["status"] == "error"
    assert pause_rec.reconcile_batch() == ("", 0)

    killed_tekst, killed_flader = _produktions_levering()
    assert (killed_tekst, killed_flader) == (baseline_tekst, baseline_flader)

    # Reversibel: slukkes kill-switchen igen, vender de individuelle pilotflag tilbage.
    _saet(ks.KEY, False)
    assert ks.is_active() is False
    assert ack.enabled() is True
    assert fam.enabled() is True
    assert rot.enabled() is True
    assert pause_scope.enabled() is True


def test_kill_switch_stopper_nye_registrerede_vaerktoejskort(isolated_runtime, monkeypatch):
    """Når kill-switchen er aktiv må remember_native ikke danne nye kort, selv med projektion ON."""
    from core.services import flade_ui_kill_switch as ks, registered_tool_cards as rtc
    from core.tools.tool_scoping import reset_tool_scope, set_tool_scope

    _saet("tool_client_projection_pilot", True)
    raw = {"status": "ok", "side_tasks": [{"title": "T1", "status": "open"}], "count": 1}

    run_id = "visible-" + "a" * 32
    monkeypatch.setattr(rtc, "_scope", lambda sid: ("owner", "ws", 1, b"k" * 32))
    token = set_tool_scope("chat")
    try:
        # Positiv kontrol: med kill-switch slukket dannes kortet faktisk (ikke vakuumtest).
        _saet(ks.KEY, False)
        monkeypatch.setattr("core.services.tool_execution_trace.current_execution_scope",
                            lambda: (run_id, "s1", "call-85-on", "list_side_tasks"))
        rtc.remember_native("list_side_tasks", raw)
        assert rtc.lookup_native(session_id="s1", run_id=run_id, call_id="call-85-on") is not None

        # Med kill-switch tændt dannes intet nyt kort, selvom projektion er ON.
        _saet(ks.KEY, True)
        monkeypatch.setattr("core.services.tool_execution_trace.current_execution_scope",
                            lambda: (run_id, "s1", "call-85-off", "list_side_tasks"))
        rtc.remember_native("list_side_tasks", raw)
        assert rtc.lookup_native(session_id="s1", run_id=run_id, call_id="call-85-off") is None
    finally:
        reset_tool_scope(token)


def test_kill_switch_svaekker_aldrig_sikkerhedsflag(isolated_runtime):
    """UI-kill-switchen må aldrig slå sikkerheds-/scope-håndhævelsesflag fra."""
    from core.services import (
        flade_revision_authority as ra,
        flade_ui_kill_switch as ks,
        routine_classified_producer as rcp,
        tool_client_projection as tcp,
        widget_live_authority as wla,
    )

    _saet("tool_client_projection_pilot", True)
    _saet("flade_revision_scope_pilot", True)
    _saet("widget_live_scope_pilot", True)
    _saet("routine_classified_source_pilot", True)
    _saet(ks.KEY, True)

    assert ks.is_active() is True
    assert tcp._enabled() is True
    assert ra.enabled() is True
    assert wla.enabled() is True
    assert rcp._enabled() is True


@pytest.mark.parametrize("vaerdi", [None, False, 0, "off", "0", "false", "no", ""])
def test_kill_switch_inaktive_vaerdier(isolated_runtime, vaerdi):
    from core.services import flade_ui_kill_switch as ks
    if vaerdi is not None:
        _saet(ks.KEY, vaerdi)
    assert ks.is_active() is False
    assert ks.is_active_strict() is False


@pytest.mark.parametrize("vaerdi", [True, 1, "on", "1", "true", "yes"])
def test_kill_switch_aktive_vaerdier(isolated_runtime, vaerdi):
    from core.services import flade_ui_kill_switch as ks
    _saet(ks.KEY, vaerdi)
    assert ks.is_active() is True
    assert ks.is_active_strict() is True


@pytest.mark.parametrize("vaerdi", ["garbage", "maaske", 42, ["on"]])
def test_kill_switch_ugyldig_vaerdi_er_fail_closed(isolated_runtime, vaerdi):
    """Korrupt kill-switch holder UI-piloter slukkede og giver 503 på streng handlingssti."""
    from fastapi import HTTPException
    from core.services import (
        flade_action_manifest as fam,
        flade_render_ack_state as ack,
        flade_ui_kill_switch as ks,
        routine_pause_run_scope as pause_scope,
    )
    from core.tools import routine_readonly_tool as rot

    _saet("flade_render_ack_pilot", "on")
    _saet("flade_action_manifest_pilot", True)
    _saet("routine_card_pilot", True)
    _saet("routine_pause_approval_pilot", True)
    _saet("tool_client_projection_pilot", True)
    _saet(ks.KEY, vaerdi)

    assert ks.is_active() is True
    assert ack.enabled() is False
    assert rot.enabled() is False
    assert pause_scope.enabled() is False
    with pytest.raises(HTTPException) as exc:
        fam.enabled()
    assert exc.value.status_code == 503


def test_kill_switch_ulaeselig_db_er_fail_closed(isolated_runtime, monkeypatch):
    from fastapi import HTTPException
    from core.services import (
        flade_action_manifest as fam,
        flade_render_ack_state as ack,
        flade_ui_kill_switch as ks,
    )
    from core.tools import routine_readonly_tool as rot

    monkeypatch.setattr("core.runtime.db_core.connect",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("db nede")))
    assert ks.is_active() is True
    assert ack.enabled() is False
    assert rot.enabled() is False
    with pytest.raises(HTTPException) as exc:
        fam.enabled()
    assert exc.value.status_code == 503
