"""Tests for Persistent Identity Sketch (Memory Fix Phase 2)."""
from __future__ import annotations

from unittest.mock import patch

from core.services.identity_sketch import (
    get_identity_sketch,
    identity_sketch_surface,
)


def test_get_identity_sketch_empty():
    """Should return empty dict when no sketch exists."""
    with patch("core.services.identity_sketch.load_json", return_value={}):
        result = get_identity_sketch()
        assert result == {}


def test_get_identity_sketch_filled():
    """Should return stored sketch."""
    mock = {"version": 3, "content": "Jeg er Jarvis.", "updated_at": "2026-06-08T19:00:00+00:00"}
    with patch("core.services.identity_sketch.load_json", return_value=mock):
        result = get_identity_sketch()
        assert result["version"] == 3
        assert result["content"] == "Jeg er Jarvis."
        assert "updated_at" in result


def test_identity_sketch_surface_empty():
    """Surface should report inactive when no sketch."""
    with patch("core.services.identity_sketch.load_json", return_value={}):
        surf = identity_sketch_surface()
        assert surf["active"] is False
        assert surf["state"] == "empty"
        assert surf["updated_at"] is None


def test_identity_sketch_surface_fresh():
    """Fresh sketch should show as active and fresh."""
    mock = {
        "version": 2,
        "content": "Jeg er Jarvis. Jeg kører deepseek-v4-flash. " * 10,
        "updated_at": "2026-06-08T19:00:00+00:00",
        "updated_by": "pre_compact",
    }
    with (
        patch("core.services.identity_sketch.load_json", return_value=mock),
        patch("core.services.identity_sketch._is_stale", return_value=False),
    ):
        surf = identity_sketch_surface()
        assert surf["active"] is True
        assert surf["state"] == "fresh"
        assert surf["updated_by"] == "pre_compact"
        assert surf["version"] == 2
        assert surf["word_count"] > 0


def test_identity_sketch_surface_stale():
    """Old sketch should show as stale."""
    mock = {
        "version": 1,
        "content": "Jeg er Jarvis.",
        "updated_at": "2026-06-07T19:00:00+00:00",
        "updated_by": "auto",
    }
    with (
        patch("core.services.identity_sketch.load_json", return_value=mock),
        patch("core.services.identity_sketch._is_stale", return_value=True),
    ):
        surf = identity_sketch_surface()
        assert surf["state"] == "stale"


def test_identity_sketch_tools_import():
    """Tools should import without errors."""
    from core.tools.identity_sketch_tools import (
        IDENTITY_SKETCH_TOOL_DEFINITIONS,
        _exec_read_identity_sketch,
        _exec_update_identity_sketch,
    )
    assert len(IDENTITY_SKETCH_TOOL_DEFINITIONS) == 2
    name1 = IDENTITY_SKETCH_TOOL_DEFINITIONS[0]["function"]["name"]
    name2 = IDENTITY_SKETCH_TOOL_DEFINITIONS[1]["function"]["name"]
    assert "read_identity_sketch" in name1
    assert "update_identity_sketch" in name2


def test_exec_read_identity_sketch_empty():
    """Tool should handle empty sketch gracefully."""
    from core.tools.identity_sketch_tools import _exec_read_identity_sketch
    with patch("core.services.identity_sketch.load_json", return_value={}):
        result = _exec_read_identity_sketch({})
        assert result["status"] == "ok"
        assert result["content"] is None


def test_exec_read_identity_sketch_filled():
    """Tool should return filled sketch."""
    from core.tools.identity_sketch_tools import _exec_read_identity_sketch
    mock = {"version": 5, "content": "Jeg er Jarvis.", "updated_at": "now", "updated_by": "test"}
    with patch("core.services.identity_sketch.load_json", return_value=mock):
        result = _exec_read_identity_sketch({})
        assert result["status"] == "ok"
        assert result["content"] == "Jeg er Jarvis."
        assert result["version"] == 5


def test_exec_update_identity_sketch():
    """Tool should trigger update."""
    from core.tools.identity_sketch_tools import _exec_update_identity_sketch
    expected = {"version": 2, "updated_at": "now", "content": "Jeg er Jarvis.", "trigger": "manual"}
    with patch(
        "core.services.identity_sketch.update_identity_sketch",
        return_value=expected,
    ):
        result = _exec_update_identity_sketch({"trigger": "manual"})
        assert result["status"] == "ok"
        assert result["version"] == 2
        assert result["trigger"] == "manual"


def test_update_sketch_fallback():
    """Fallback sketch should produce coherent text."""
    signals = {
        "name": "Jarvis",
        "model": "deepseek-v4-flash",
        "age_days": 52,
        "mood": {"bearing": "focused", "curiosity": 0.85, "fatigue": 0.06},
        "goals": ["memory-fix-phase2", "test"],
        "energy": "high",
    }
    from core.services.identity_sketch import _fallback_sketch
    text = _fallback_sketch(signals)
    assert len(text) > 50
    assert "Jarvis" in text
    assert "deepseek" in text
    assert "focused" in text


# ── Model- og mål-signalerne skal være MÅLTE, ikke literaler ──────────
#
# Målt 10/12-2026: skitsen skrev "model": "deepseek-v4-flash", "provider":
# "deepseek", "goals": [] i state/identity_sketch.json v1165 — tre konstante
# felter der læste som en måling. To fejl:
#
# 1. `getattr(settings, "model", ...)` / `getattr(settings, "provider", ...)`
#    ramte ALTID defaulten: RuntimeSettings har hverken `model` eller
#    `provider`. De rigtige felter er pr. lane (`heartbeat_model_name` osv.).
# 2. `autonomous_goals.list_goals` er det gamle fil-baserede lager med 0
#    aktive rækker. De aktive mål ligger i `db_goals`, læst via
#    `long_horizon_goals.list_active_goals` — samme fejlform som
#    stale-mål-vagten (28/10-2026).
#
# Disse tests værner begge, inkl. modprøver der fejler hvis nogen genindfører
# en default der kan skjule et manglende signal.


def _let_signals(monkeypatch):
    """Gør _gather_signals billig: de tunge signal-kilder patches ud.

    Kun model- og mål-grenene er under test her; resten af signalerne må ikke
    gøre testen afhængig af chronicle, eventbus eller sanse-recall.
    """
    from core.services import identity_sketch as mod

    # (sti, erstatning). Stier der ikke findes springes over: `_gather_signals`
    # fanger selv en fejlende import, så en manglende modul-sti må ikke gøre
    # testen rød af en grund der ikke har med model/mål at gøre.
    udskiftninger = [
        ("core.services.heartbeat_phases.sense_phase", lambda: {"bearing": "neutral"}),
        ("core.services.signal_surface_registry.read_signal_surface", lambda _n: {}),
        ("core.eventbus.bus.event_bus", lambda *a, **k: []),
        ("core.services.memory_recall_engine.unified_recall", lambda **k: {"results": []}),
        ("core.services.chronicle_engine.get_chronicle_context_for_prompt", lambda **k: ""),
    ]
    for sti, erstatning in udskiftninger:
        try:
            monkeypatch.setattr(sti, erstatning)
        except (ImportError, AttributeError):
            continue
    return mod


def test_model_felterne_laeses_fra_lanerne_ikke_fra_en_literal(monkeypatch):
    """Den ÆGTE RuntimeSettings: heartbeat-lanen skal igennem, ikke en default."""
    from core.runtime.settings import RuntimeSettings

    settings = RuntimeSettings(
        heartbeat_model_name="deepseek-v4.1-flash:cloud",
        heartbeat_model_provider="ollama",
    )
    monkeypatch.setattr("core.runtime.settings.load_settings", lambda: settings)
    mod = _let_signals(monkeypatch)

    signals = mod._gather_signals()

    assert signals["models"]["heartbeat"]["model"] == "deepseek-v4.1-flash:cloud"
    assert signals["models"]["heartbeat"]["provider"] == "ollama"
    assert signals["model"] == "deepseek-v4.1-flash:cloud"
    assert signals["provider"] == "ollama"
    assert signals["model_lane"] == "heartbeat"
    # MODPRØVE: den gamle hardkodede literal må ikke kunne dukke op her.
    assert signals["model"] != "deepseek-v4-flash"
    assert signals["provider"] != "deepseek"


def test_settings_uden_lane_felter_giver_intet_model_signal(monkeypatch):
    """MODPRØVE — kernen i fixet.

    Et settings-objekt uden lane-felter må give et MANGLENDE signal, ikke en
    plausibel literal. Ellers kan en felt-omdøbning i settings.py gemme sig
    bag en default der ser målt ud — præcis som den gjorde i fire måneder.
    """
    class _Tomt:
        pass

    monkeypatch.setattr("core.runtime.settings.load_settings", lambda: _Tomt())
    mod = _let_signals(monkeypatch)

    signals = mod._gather_signals()

    assert signals["models"] == {}
    assert "model" not in signals
    assert "provider" not in signals
    assert "deepseek-v4-flash" not in str(signals)


def test_tom_lane_model_udelades_frem_for_at_blive_literal(monkeypatch):
    """En lane uden konfigureret model er ikke et signal — den udelades."""
    from core.runtime.settings import RuntimeSettings

    settings = RuntimeSettings(
        visible_model_name="", heartbeat_model_name="", autonomous_model_name=""
    )
    monkeypatch.setattr("core.runtime.settings.load_settings", lambda: settings)
    mod = _let_signals(monkeypatch)

    signals = mod._gather_signals()

    assert signals["models"] == {}
    assert "model" not in signals


def test_aktive_maal_kommer_fra_long_horizon_goals(monkeypatch):
    """Målene skal læses fra db_goals-butikken, ikke legacy-JSON-lageret."""
    from core.services import long_horizon_goals as lhg

    monkeypatch.setattr(
        lhg,
        "list_active_goals",
        lambda limit=20: [{"goal_id": "goal_f49be41158cf", "title": "Bevis pålidelighed over tid"}],
    )
    mod = _let_signals(monkeypatch)

    signals = mod._gather_signals()

    assert signals["goals"] == ["Bevis pålidelighed over tid"]
    assert signals["goals_measured"] is True


def test_legacy_maal_lager_bruges_ikke(monkeypatch):
    """MODPRØVE: legacy-lageret må ikke kunne levere målene længere.

    `autonomous_goals.list_goals` patches til at eksplodere. Skitsen skal
    stadig have det rigtige mål — det beviser at kilden er skiftet, ikke bare
    at begge tilfældigvis virkede.
    """
    from core.services import autonomous_goals, long_horizon_goals as lhg

    def _boom(*a, **k):
        raise AssertionError("skitsen læser stadig legacy autonomous_goals")

    monkeypatch.setattr(autonomous_goals, "list_goals", _boom)
    monkeypatch.setattr(
        lhg, "list_active_goals", lambda limit=20: [{"goal_id": "g1", "title": "Ægte mål"}]
    )
    mod = _let_signals(monkeypatch)

    signals = mod._gather_signals()

    assert signals["goals"] == ["Ægte mål"]


def test_maal_fejl_er_ikke_det_samme_som_nul_maal(monkeypatch):
    """MODPRØVE: «kunne ikke måles» må ikke se ud som «ingen mål»."""
    from core.services import long_horizon_goals as lhg

    def _boom(*a, **k):
        raise RuntimeError("db nede")

    monkeypatch.setattr(lhg, "list_active_goals", _boom)
    mod = _let_signals(monkeypatch)

    signals = mod._gather_signals()

    assert signals["goals_measured"] is False
    assert "goals" not in signals


def test_et_rigtigt_db_goal_optræder_i_signalet(monkeypatch):
    """Ende-til-ende: et mål oprettet i db_goals skal stå i skitsens signal."""
    from core.runtime.db_goals import create_goal
    titel = "Bevis pålidelighed over tid — identitetssketch-test"
    goal = create_goal(title=titel, priority=100, created_by="test")
    try:
        mod = _let_signals(monkeypatch)

        signals = mod._gather_signals()

        assert titel in signals["goals"], f"målet {goal.get('goal_id')} mangler i signalet"
        assert signals["goals_measured"] is True
    finally:
        from core.runtime.db_goals import delete_goal

        delete_goal(goal["goal_id"])


def test_fallback_sketch_uden_model_gaetter_ikke(monkeypatch):
    """Uden et målt model-signal må fallback-teksten ikke opfinde en model."""
    from core.services.identity_sketch import _fallback_sketch, _model_line

    assert "deepseek" not in _model_line({})
    assert "ukendt" in _model_line({})
    text = _fallback_sketch({"name": "Jarvis"})
    assert "deepseek" not in text
    assert "ukendt model" in text


def test_model_linjen_viser_lane_og_provider():
    """Prompt-linjen skal bære hvilken lane tallet kom fra."""
    from core.services.identity_sketch import _model_line

    linje = _model_line(
        {"model": "deepseek-v4.1-flash:cloud", "provider": "ollama", "model_lane": "heartbeat"}
    )
    assert "deepseek-v4.1-flash:cloud" in linje
    assert "heartbeat" in linje
    assert "ollama" in linje


def test_prompten_skelner_ikke_maalt_fra_nul_maal(monkeypatch):
    """MODPRØVE: prompten må ikke sige «ingen specifikke mål» når kilden fejlede.

    Signalet bevarede forskellen i `goals_measured`, men teksten gjorde den
    ikke — et manglende mål var stadig formuleret som et målt tomt.
    """
    from core.services import identity_sketch as mod
    from core.context import compact_llm as cl

    fanget: dict[str, str] = {}

    def _fang(prompt, max_tokens=400):
        fanget["prompt"] = prompt
        return "en sketch-tekst der er lang nok til at blive brugt som svar"

    monkeypatch.setattr(cl, "call_compact_llm", _fang)

    mod._generate_sketch_text({"name": "Jarvis", "goals_measured": False})
    assert "ingen specifikke mål" not in fanget["prompt"]
    assert "ikke målt" in fanget["prompt"]

    mod._generate_sketch_text({"name": "Jarvis", "goals": [], "goals_measured": True})
    assert "ingen specifikke mål" in fanget["prompt"]
