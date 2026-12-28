"""Tests for daemon_manager — registry, state persistence, tick recording."""
from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch


def test_registry_contains_all_daemons():
    from core.services import daemon_manager
    names = daemon_manager.get_daemon_names()
    expected = {
        "somatic", "surprise", "aesthetic_taste", "irony", "thought_stream",
        "thought_action_proposal", "conflict", "reflection_cycle", "curiosity",
        "meta_reflection", "experienced_time", "development_narrative",
        "absence", "creative_drift", "existential_wonder", "dream_insight",
        "code_aesthetic", "memory_decay", "user_model", "desire",
    }
    # 7/10-2026: `autonomous_council` og `council_memory` stod her. Begge er
    # fjernet fra registret med den blinde indkaldelse — se
    # test_raads_daemonerne_er_HELT_ude_af_registret nedenfor, der pinner
    # fraværet i stedet for tilstedevaerelsen.
    # System has grown beyond the original 22 daemons (43+ as of 2026-05-15).
    # Test intent: verify the 22 known/core daemons are registered. New
    # daemons shouldn't make this test fail — they're additive.
    assert expected.issubset(names), f"missing core daemons: {expected - names}"


def test_get_all_daemon_states_returns_correct_fields(tmp_path):
    from core.services import daemon_manager
    with patch.object(daemon_manager, "_state_file", return_value=tmp_path / "DAEMON_STATE.json"):
        states = daemon_manager.get_all_daemon_states()
    # System has grown to 43+ daemons; assert membership/shape, not count.
    assert len(states) >= 22
    for s in states:
        assert "name" in s
        assert "enabled" in s
        assert "default_cadence_minutes" in s
        assert "effective_cadence_minutes" in s
        assert "interval_minutes_override" in s
        assert "last_run_at" in s
        assert "hours_since_last_run" in s
        assert "last_result_summary" in s


def test_enable_disable_persists(tmp_path):
    from core.services import daemon_manager
    state_file = tmp_path / "DAEMON_STATE.json"
    with patch.object(daemon_manager, "_state_file", return_value=state_file):
        daemon_manager.set_daemon_enabled("curiosity", False)
        assert not daemon_manager.is_enabled("curiosity")
        daemon_manager.set_daemon_enabled("curiosity", True)
        assert daemon_manager.is_enabled("curiosity")
        data = json.loads(state_file.read_text())
        assert data["curiosity"]["enabled"] is True


def test_record_daemon_tick_updates_state(tmp_path):
    from core.services import daemon_manager
    with patch.object(daemon_manager, "_state_file", return_value=tmp_path / "DAEMON_STATE.json"):
        daemon_manager.record_daemon_tick("curiosity", {"generated": True, "curiosity": "why?"})
        states = daemon_manager.get_all_daemon_states()
        c = next(s for s in states if s["name"] == "curiosity")
        assert c["last_run_at"] != ""
        assert c["hours_since_last_run"] is not None
        assert "generated: True" in c["last_result_summary"]


def test_event_trigger_shadow_registered_and_records(tmp_path):
    """2026-07-14: event_trigger_shadow flyttet fra aktivitets-gated _build_influence_trace
    til den ubetingede daemon-sektion. Den SKAL være i registry, ellers er
    record_daemon_tick en no-op (name not in _REGISTRY → return) og cadencen er blind."""
    from core.services import daemon_manager
    assert "event_trigger_shadow" in daemon_manager.get_daemon_names()
    with patch.object(daemon_manager, "_state_file", return_value=tmp_path / "DAEMON_STATE.json"):
        assert daemon_manager.is_enabled("event_trigger_shadow")  # default ON for θ-kalibrering
        assert daemon_manager.get_effective_cadence("event_trigger_shadow") == 3
        daemon_manager.record_daemon_tick(
            "event_trigger_shadow", {"recorded": True, "would_dispatch": False},
        )
        states = daemon_manager.get_all_daemon_states()
        e = next(s for s in states if s["name"] == "event_trigger_shadow")
        assert e["last_run_at"] != ""
        assert "recorded: True" in e["last_result_summary"]


def test_unknown_daemon_raises(tmp_path):
    import pytest
    from core.services import daemon_manager
    with patch.object(daemon_manager, "_state_file", return_value=tmp_path / "DAEMON_STATE.json"):
        with pytest.raises(ValueError, match="unknown daemon"):
            daemon_manager.set_daemon_enabled("nonexistent", True)


def test_set_interval_persists(tmp_path):
    from core.services import daemon_manager
    with patch.object(daemon_manager, "_state_file", return_value=tmp_path / "DAEMON_STATE.json"):
        daemon_manager.control_daemon("curiosity", "set_interval", interval_minutes=15)
        assert daemon_manager.get_effective_cadence("curiosity") == 15
        data = json.loads((tmp_path / "DAEMON_STATE.json").read_text())
        assert data["curiosity"]["interval_minutes_override"] == 15


def test_set_interval_below_one_raises(tmp_path):
    import pytest
    from core.services import daemon_manager
    with patch.object(daemon_manager, "_state_file", return_value=tmp_path / "DAEMON_STATE.json"):
        with pytest.raises(ValueError, match="interval_minutes must be"):
            daemon_manager.control_daemon("curiosity", "set_interval", interval_minutes=0)


def test_restart_clears_state_var(tmp_path):
    from core.services import daemon_manager
    from core.services import curiosity_daemon
    curiosity_daemon._last_tick_at = datetime.now(UTC)
    with patch.object(daemon_manager, "_state_file", return_value=tmp_path / "DAEMON_STATE.json"):
        daemon_manager.control_daemon("curiosity", "restart")
    assert curiosity_daemon._last_tick_at is None


def test_retired_daemons_default_disabled(tmp_path):
    """Fase 6/7 + Lag 6: code_aesthetic og current_pull er pensioneret —
    registreret (kode + motor bevaret) men ikke taendt som standard.

    `autonomous_council` stod her indtil 7/10-2026. Den er ikke laengere
    «pensioneret men registreret» — den er ude af registret, og det pinnes af
    test_raads_daemonerne_er_HELT_ude_af_registret."""
    from core.services import daemon_manager
    retired = ("code_aesthetic", "current_pull")
    for name in retired:
        assert name in daemon_manager.get_daemon_names()
        assert daemon_manager._REGISTRY[name].get("default_enabled") is False, name
    with patch.object(daemon_manager, "_state_file", return_value=tmp_path / "DAEMON_STATE.json"):
        for name in retired:
            assert daemon_manager.is_enabled(name) is False, name


def test_provider_daemons_registered_with_correct_cadence(tmp_path):
    """Spec §5.5 Fase C: provider_autodiscovery + provider_self_heal skal være registreret,
    ellers er record_daemon_tick en no-op og cadencen blind."""
    from core.services import daemon_manager
    names = daemon_manager.get_daemon_names()
    assert "provider_autodiscovery" in names
    assert "provider_self_heal" in names
    # autodiscovery: dagligt (1440min), governed → default OFF (stager pending, manuel promotion)
    assert daemon_manager._REGISTRY["provider_autodiscovery"]["default_cadence_minutes"] == 1440
    assert daemon_manager._REGISTRY["provider_autodiscovery"].get("default_enabled") is False
    # self_heal: 60min, sikkert (kun eskalering/de-eskalering) → default ON
    assert daemon_manager._REGISTRY["provider_self_heal"]["default_cadence_minutes"] == 60
    assert daemon_manager._REGISTRY["provider_self_heal"].get("default_enabled") is True
    with patch.object(daemon_manager, "_state_file", return_value=tmp_path / "DAEMON_STATE.json"):
        assert daemon_manager.is_enabled("provider_self_heal") is True
        assert daemon_manager.is_enabled("provider_autodiscovery") is False
        assert daemon_manager.get_effective_cadence("provider_autodiscovery") == 1440
        assert daemon_manager.get_effective_cadence("provider_self_heal") == 60


def test_provider_daemon_ticks_self_gate_cadence():
    """Tick-funktionerne self-throttler: andet kald i træk skippes på cadence."""
    from core.services import provider_autodiscovery as pad
    from core.services import provider_self_heal as psh
    pad._last_discovery_at = None
    psh._last_heal_at = None
    # autodiscovery: første kald scanner (ingen providers-registry i test → 0), andet skippes
    r1 = pad.tick_provider_autodiscovery_daemon()
    assert r1.get("skipped") != "cadence"
    r2 = pad.tick_provider_autodiscovery_daemon()
    assert r2.get("skipped") == "cadence"
    # self_heal: undgå netværks-ping ved at stubbe down-providers
    psh._current_down_providers = lambda: []
    h1 = psh.tick_provider_self_heal_daemon()
    assert h1.get("skipped") != "cadence"
    h2 = psh.tick_provider_self_heal_daemon()
    assert h2.get("skipped") == "cadence"


def test_provider_self_heal_escalates_on_three_down(monkeypatch):
    """3+ providers nede samtidig → eskalering fyrer via tick'et."""
    from core.services import provider_self_heal as psh
    psh._last_heal_at = None
    monkeypatch.setattr(psh, "_current_down_providers", lambda: ["groq", "nebius", "together"])
    sent = []
    monkeypatch.setattr(psh, "_notify_bjorn", lambda msg: sent.append(msg))
    monkeypatch.setattr(psh, "_observe_central", lambda payload: None)
    res = psh.tick_provider_self_heal_daemon()
    assert res["down_count"] == 3
    assert res["escalated"] is True
    assert sent  # Bjørn notified


def test_unknown_daemon_control_raises(tmp_path):
    import pytest
    from core.services import daemon_manager
    with patch.object(daemon_manager, "_state_file", return_value=tmp_path / "DAEMON_STATE.json"):
        with pytest.raises(ValueError, match="unknown daemon"):
            daemon_manager.control_daemon("ghost_daemon", "enable")


def test_set_interval_requires_minutes_param(tmp_path):
    import pytest
    from core.services import daemon_manager
    with patch.object(daemon_manager, "_state_file", return_value=tmp_path / "DAEMON_STATE.json"):
        with pytest.raises(ValueError, match="interval_minutes required"):
            daemon_manager.control_daemon("curiosity", "set_interval")


# ---------------------------------------------------------------------------
# Ingen tavse forældreløse
#
# 15/7-2026 blev 55 daemons pensioneret og foldet ind i 11 cluster-familier. Fire
# af dem blev aldrig samlet op af nogen familie, og det opdagede ingen — evnen var
# væk, koden lå tilbage, og kortet så komplet ud. Denne test lukker den dør:
# en pensioneret daemon skal enten NAVNGIVE sin efterfølger eller stå på listen
# over dem der bevidst er slået fra.
# ---------------------------------------------------------------------------

# Bevidst slået fra, ikke afløst. Hver post skal bære sin begrundelse i registret.
# 2026-09-05: decision_review er tændt igen — selv-bias'en er lukket med et
# eksternt regnskab (decision_evidence.py), så den hører ikke længere til her.
#
# 2026-09-15: autonomous_council var den FOERSTE post her — bevidst slukket, ikke
# afloest. Den koerte ubetinget i cognition-familien og samlede 35 raad paa 11
# dage, tre per nat, paa gratis smaa-modeller, med konklusioner der aldrig blev
# laest. Bjoern 15/9: "council er spildt tokens".
#
# 2026-10-07: posten er TAGET UD af listen, fordi daemonen ikke laengere findes i
# registret. Listen er for dem der staar der og er slukket; en daemon der er
# slettet hoerer ikke paa den, og
# `test_bevidst_slukkede_baerer_deres_begrundelse` kraever netop at posten HAR en
# spec. Fraværet pinnes nu af test_raads_daemonerne_er_HELT_ude_af_registret.
#
# At listen er tom er en gyldig tilstand: det betyder at hver pensioneret daemon
# har navngivet sin efterfoelger. Bliver den tom OG en daemon staar uden hjem,
# faar `test_hver_pensioneret_daemon_har_en_efterfoelger` fat i den.
# agentring_wake: slukket efter review 24/12-2026 (se daemon_manager.py) til binding-stien er koblet og vækningens rolle/tillid er rettet.
_BEVIDST_SLUKKEDE: set[str] = {"agentring_wake"}


def test_raads_daemonerne_er_HELT_ude_af_registret():
    """7/10-2026: den blinde indkaldelse er fjernet, ikke slukket.

    En slukket daemon kan taendes igen med ét flag. Det er praecis hvad der
    skete 5/9: `autonomous_council` blev GENINDSAT i cognition-familien efter
    daekningsrevisionen, og samlede saa 35 raad paa 11 dage. Derfor pinner denne
    test fravaeret i registret, ikke bare `default_enabled is False` — en ny
    post med samme navn skal brække noget.
    """
    from core.services import daemon_manager as dm

    navne = dm.get_daemon_names()
    # Forudsaetning foerst: en test der kun kan bekraefte et FRAVAER bestaar
    # ogsaa hvis opslaget holder op med at virke. Et navn der SKAL vaere der
    # beviser at listen er rigtig foer vi tjekker hvad der ikke er i den.
    assert "somatic" in navne, "registret svarer tomt — fravaeret nedenfor beviser intet"

    for navn in ("autonomous_council", "council_memory"):
        assert navn not in navne, (
            "%s er tilbage i daemon-registret. Den blinde raads-indkaldelse blev "
            "fjernet 7/10-2026 sammen med sine fire vaerktoejer; motoren "
            "(agent_runtime_council, council_deliberation_controller) er bevaret "
            "og naas via run-round-ruten. Skal raadet vaekkes, skal det bygges "
            "som en komposition oven paa agent-runtimen — ikke som en timer." % navn
        )
        assert navn not in dm._REGISTRY, "%s har stadig en spec i _REGISTRY" % navn


def test_hver_pensioneret_daemon_har_en_efterfoelger():
    from core.services import daemon_manager as dm

    uden_hjem = []
    for navn, spec in dm._REGISTRY.items():
        if spec.get("default_enabled", True):
            continue
        if navn in _BEVIDST_SLUKKEDE:
            continue
        beskrivelse = str(spec.get("description") or "")
        if "cluster_" not in beskrivelse:
            uden_hjem.append(navn)

    assert not uden_hjem, (
        "pensionerede daemons uden efterfølger: %s — enten sæt dem ind i en "
        "cluster-familie og skriv «→ cluster_X» i description, eller føj dem til "
        "_BEVIDST_SLUKKEDE med en begrundelse" % ", ".join(sorted(uden_hjem))
    )


def test_bevidst_slukkede_baerer_deres_begrundelse():
    """En daemon må kun stå på undtagelseslisten hvis registret siger hvorfor."""
    from core.services import daemon_manager as dm

    for navn in _BEVIDST_SLUKKEDE:
        spec = dm._REGISTRY.get(navn)
        assert spec is not None, "%s står på listen men findes ikke i registret" % navn
        beskrivelse = str(spec.get("description") or "")
        assert "DEAKTIVERET" in beskrivelse or "PENSIONERET" in beskrivelse, (
            "%s mangler en begrundelse i sin description" % navn
        )


def test_de_fire_genindsatte_peger_paa_deres_familie():
    """Vagt mod at 5/9-genindsættelsen stille bliver rullet tilbage.

    Bemaerk 15/9-2026: autonomous_council STOD ogsaa paa denne liste, men er
    taget ud igen — den blinde trigger var spildt arbejde (35 raad / 11 dage,
    konklusioner der aldrig blev laest). Motoren er intakt; kun triggeren er
    vaek. Den er derfor fjernet fra denne liste, ikke fra registret."""
    from core.services import daemon_manager as dm

    forventet = {
        "provider_autodiscovery": "cluster_infra",
        "current_pull": "cluster_affect",
        "code_aesthetic": "cluster_aesthetic",
    }
    for navn, familie in forventet.items():
        beskrivelse = str((dm._REGISTRY.get(navn) or {}).get("description") or "")
        assert familie in beskrivelse, "%s peger ikke på %s" % (navn, familie)


def test_familierne_koerer_faktisk_de_genindsatte():
    """Teksten i registret er ikke nok — medlemmet skal ligge i familiens liste."""
    from core.services import cluster_daemon as C
    from core.services import cluster_daemon_families as F

    assert "provider_autodiscovery" in [n for n, _fn in F._INFRA_UNCONDITIONAL]
    assert "code_aesthetic" in [n for n, _fn in F._AESTHETIC_UNCONDITIONAL]

    # 15/9-2026: autonomous_council blev TAGET UD af listen; 7/10-2026 er selve
    # daemonen slettet. Assertionen staar alligevel: den vender den gamle vagt,
    # saa et nyt medlem med det navn ikke kan snige sig ind i familiens liste
    # uden at braekke noget.
    assert "autonomous_council" not in [n for n, _fn in C._COGNITION_UNCONDITIONAL]
    # current_pull køres inline i affect-familiens non-LLM-runner, ikke fra en liste.
    import inspect
    assert "current_pull" in inspect.getsource(C._run_affect_nonllm_members)


def test_alle_levende_daemons_har_ejer_og_destination():
    """Hver levende dæmon skal bære owner + destination, så supervisor-adapteren
    kan eskalere til nogen og vide hvor beviset for udført arbejde findes."""
    from core.services import daemon_manager as dm

    levende = {k: v for k, v in dm._REGISTRY.items() if not v.get("retired")}
    assert levende
    mangler = [k for k, v in levende.items() if not v.get("owner") or not v.get("destination")]
    assert not mangler, f"mangler owner/destination: {mangler}"


def test_get_all_daemon_states_eksponerer_ejer_og_destination(tmp_path):
    from core.services import daemon_manager as dm

    with patch.object(dm, "_state_file", return_value=tmp_path / "DAEMON_STATE.json"):
        states = dm.get_all_daemon_states()
    levende_navne = {k for k, v in dm._REGISTRY.items() if not v.get("retired")}
    levende = [s for s in states if s["name"] in levende_navne]
    assert len(levende) == len(levende_navne)
    for s in levende:
        assert s.get("owner"), s["name"]
        assert s.get("destination"), s["name"]


def test_record_daemon_tick_feji_når_daemon_health(tmp_path):
    """En fejl i et tick-resultat skal nå Centralen gennem daemon_health.note_error."""
    from core.services import daemon_health, daemon_manager as dm

    noted = []
    with patch.object(dm, "_state_file", return_value=tmp_path / "DAEMON_STATE.json"):
        with patch.object(daemon_health, "note_error", lambda d, e, **k: noted.append((d, e))):
            dm.record_daemon_tick("user_hensyn", {"status": "error", "error": "boom"})
        # Bogføringen skal stadig være intakt når fejlen rapporteres
        states = dm.get_all_daemon_states()
        u = next(s for s in states if s["name"] == "user_hensyn")
        assert u["last_run_at"] != ""
    assert noted == [("user_hensyn", "boom")]


def test_record_daemon_tick_ren_tick_kalder_ikke_note_error(tmp_path):
    from core.services import daemon_health, daemon_manager as dm

    noted = []
    with patch.object(dm, "_state_file", return_value=tmp_path / "DAEMON_STATE.json"):
        with patch.object(daemon_health, "note_error", lambda d, e, **k: noted.append((d, e))):
            dm.record_daemon_tick("curiosity", {"generated": True, "curiosity": "why?"})
            dm.record_daemon_tick("ambient_sound", {"ok": True})
    assert noted == []


def test_tick_fejl_udleder_alle_tre_fejlformer():
    from core.services import daemon_manager as dm

    assert dm._tick_fejl({"error": "x"}) == "x"
    assert dm._tick_fejl({"status": "error"}) == "status=error"
    assert dm._tick_fejl({"ok": False}) == "ok=False"
    assert dm._tick_fejl({"member_errors": {"a": "b"}}).startswith("member_errors")
    assert dm._tick_fejl({}) == ""
    assert dm._tick_fejl(None) == ""
    assert dm._tick_fejl({"ok": True}) == ""

