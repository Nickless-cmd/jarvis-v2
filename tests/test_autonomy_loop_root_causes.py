"""Regressionstests og negative kontroller for Centralens autonomy «loopede 3×».

Målt i live drift 2.-3. dec 2026 (jarvis.db + journalctl -u jarvis-runtime):
`central_learning.assess_autonomy()` meldte «ikke_moden / loopede 3× — ustabil»
ud fra tre `autonomous/supervision`-incidents (#18598, #18630 ×3, #18645 ×2 —
seks runs i alt). Fem af seks runs (plus 3/3 runs 2/12 og 6+ runs 20/11) var
IKKE ægte loops, men blev skåret ned eller kørt ind i `loop_control` RED af to
konkrete runtime-fejl:

1. `in_flight_runs.interrupted_for_session()` manglede både `kind == "visible"`-
   filteret og «samtalen er kommet videre»-tjekket (som `stopped_for_session()`
   allerede har). Én `api-nedlukning` på et autonomt run i en delt session
   (`chat-nexus-peer`, `auto-work-YYYYMMDD`) forgiftede ALLE efterfølgende runs
   i 24 timer med `resume_context=True` → `max_rounds` 45→18, `max_tool_only`
   24→12, `max_empty` 20→10.
2. `visible_followup.stream_visible_followup()` smed `tool_choice="none"` væk
   på `OllamaFollowupAdapter` uden at fjerne `tool_definitions`. Dermed blev
   `synth-pause` (efter 8 tavse tool-runder) en tavs no-op på `ollama`
   (målt på `autonomous-adc638cc`, `autonomous-ffae3871`, `autonomous-bd00b1f5`),
   så tællerne aldrig blev nulstillet og runde 11 ramte `loop_control` RED.

Negative kontroller dokumenterer at hverken synlig genoptagelse, DeepSeeks
cache-præfiks, normal ollama-tool-kald eller selve loop-vagten/supervisionen
er blevet blinde.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from core.services import affect_modulation as am
from core.services import autonomous_supervisor as sup
from core.services import central_learning as cl
from core.services import in_flight_runs as ifr
from core.services import visible_followup as vf
from core.services.gate_kernel import Decision
from core.services.gate_loop import loop_gate


@pytest.fixture
def _isoleret_in_flight(monkeypatch):
    lager: dict = {}
    monkeypatch.setattr(ifr, "_load", lambda: lager)
    monkeypatch.setattr(ifr, "_save", lambda d: lager.update(d))
    return lager


def _iso_ago(hours: float) -> str:
    return (datetime.now(UTC) - timedelta(hours=hours)).isoformat()


# ── Rod-årsag 1: interrupted_for_session forgiftede delte/fortsatte sessioner ──


def test_afbrudt_autonom_tur_forgifter_ikke_efterfoelgende_budget(
    _isoleret_in_flight, monkeypatch
):
    """Fejlede på gammel kode: en `api-nedlukning` på `kind='autonomous'` i
    `chat-nexus-peer` gav `resume_context=True` → `max_rounds=18` i 24 timer."""
    _isoleret_in_flight["autonomous-31f376c5"] = {
        "run_id": "autonomous-31f376c5",
        "session_id": "chat-nexus-peer",
        "status": "interrupted",
        "kind": "autonomous",
        "interruption_reason": "api-nedlukning",
        "started_at": _iso_ago(2.0),
        "interrupted_at": _iso_ago(1.9),
    }
    monkeypatch.setattr(am, "body_pressure", lambda: (0.0, "low"))
    monkeypatch.setattr(
        "core.services.emotional_controls.read_emotional_snapshot",
        lambda: None,
    )

    afbrudt = ifr.interrupted_for_session("chat-nexus-peer")
    assert afbrudt is None

    budget = am.compute_agentic_loop_budget(
        resume_context=bool(afbrudt),
        afbrudt_grund=(afbrudt or {}).get("interruption_reason"),
    )
    assert budget["max_rounds"] == am.AGENTIC_BUDGET_DEFAULTS["max_rounds"]
    assert budget["max_tool_only_rounds"] == am.AGENTIC_BUDGET_DEFAULTS["max_tool_only_rounds"]
    assert budget["max_empty_text_rounds"] == am.AGENTIC_BUDGET_DEFAULTS["max_empty_text_rounds"]


def test_senere_afsluttet_synlig_tur_rydder_afbrudt_resume_context(
    _isoleret_in_flight,
):
    """Fejlede på gammel kode: selv når en senere synlig tur i samme samtale
    var gennemført, hang den ældre `interrupted`-post ved i 24 timer."""
    _isoleret_in_flight["v-afbrudt"] = {
        "run_id": "v-afbrudt",
        "session_id": "chat-1",
        "status": "interrupted",
        "kind": "visible",
        "interruption_reason": "api-nedlukning",
        "started_at": _iso_ago(2.0),
        "interrupted_at": _iso_ago(1.9),
    }
    _isoleret_in_flight["v-senere"] = {
        "run_id": "v-senere",
        "session_id": "chat-1",
        "status": "completed",
        "kind": "visible",
        "started_at": _iso_ago(1.1),
        "settled_at": _iso_ago(1.0),
    }
    assert ifr.interrupted_for_session("chat-1") is None


def test_negativ_kontrol_frisk_synlig_afbrydelse_bevarer_resume_context(
    _isoleret_in_flight, monkeypatch
):
    """Negativ kontrol: en frisk afbrudt SYNLIG tur må stadig give resume_context,
    også hvis der ligger en ældre afsluttet synlig tur eller en nyere autonom
    baggrundsvækning i samme session."""
    _isoleret_in_flight["v-gammel-ok"] = {
        "run_id": "v-gammel-ok",
        "session_id": "chat-1",
        "status": "completed",
        "kind": "visible",
        "started_at": _iso_ago(3.0),
        "settled_at": _iso_ago(2.9),
    }
    _isoleret_in_flight["v-afbrudt"] = {
        "run_id": "v-afbrudt",
        "session_id": "chat-1",
        "status": "interrupted",
        "kind": "visible",
        "interruption_reason": "api-nedlukning",
        "started_at": _iso_ago(1.0),
        "interrupted_at": _iso_ago(0.9),
    }
    _isoleret_in_flight["auto-baggrund"] = {
        "run_id": "auto-baggrund",
        "session_id": "chat-1",
        "status": "completed",
        "kind": "autonomous",
        "started_at": _iso_ago(0.5),
        "settled_at": _iso_ago(0.4),
    }
    monkeypatch.setattr(am, "body_pressure", lambda: (0.0, "low"))
    monkeypatch.setattr(
        "core.services.emotional_controls.read_emotional_snapshot",
        lambda: None,
    )

    afbrudt = ifr.interrupted_for_session("chat-1")
    assert afbrudt is not None and afbrudt["run_id"] == "v-afbrudt"

    budget = am.compute_agentic_loop_budget(
        resume_context=True,
        afbrudt_grund=afbrudt["interruption_reason"],
    )
    assert budget["max_rounds"] == 18


# ── Rod-årsag 2: tool_choice="none" blev tavst droppet på ollama ─────────────


def test_tool_choice_none_paa_ollama_fjerner_vaerktoejer_fysisk(monkeypatch):
    """Fejlede på gammel kode: `stream_visible_followup` sendte alle tools til
    `OllamaFollowupAdapter` og smed `tool_choice='none'` væk → synth-pause var
    en no-op."""
    captured: list[dict] = []

    def _spy(**kwargs):
        captured.append(kwargs)
        return iter(())

    monkeypatch.setattr(vf._ADAPTERS["ollama"], "stream_followup", _spy)
    tools = [{"type": "function", "function": {"name": "read_file"}}]

    list(
        vf.stream_visible_followup(
            provider="ollama",
            model="deepseek-v4.1-flash:cloud",
            base_messages=[{"role": "user", "content": "tjek"}],
            exchanges=[],
            tool_definitions=tools,
            tool_choice="none",
        )
    )
    assert len(captured) == 1
    assert captured[0]["tool_definitions"] is None
    assert "tool_choice" not in captured[0]


def test_negativ_kontrol_ollama_beholder_vaerktoejer_ved_auto_og_none(monkeypatch):
    """Negativ kontrol: normale runder på `ollama` (auto / None) må stadig få
    hele værktøjslisten."""
    captured: list[dict] = []

    def _spy(**kwargs):
        captured.append(kwargs)
        return iter(())

    monkeypatch.setattr(vf._ADAPTERS["ollama"], "stream_followup", _spy)
    tools = [{"type": "function", "function": {"name": "read_file"}}]

    for choice in ("auto", None):
        list(
            vf.stream_visible_followup(
                provider="ollama",
                model="deepseek-v4.1-flash:cloud",
                base_messages=[{"role": "user", "content": "tjek"}],
                exchanges=[],
                tool_definitions=tools,
                tool_choice=choice,
            )
        )
    assert len(captured) == 2
    assert captured[0]["tool_definitions"] == tools
    assert captured[1]["tool_definitions"] == tools


def test_negativ_kontrol_deepseek_beholder_vaerktoejer_ved_tool_choice_none(
    monkeypatch,
):
    """Negativ kontrol: DeepSeek er hvidlistet til `tool_choice='none'` så
    præfiks-cachen forbliver varm."""
    captured: list[dict] = []

    def _spy(**kwargs):
        captured.append(kwargs)
        return iter(())

    monkeypatch.setattr(vf._ADAPTERS["deepseek"], "stream_followup", _spy)
    tools = [{"type": "function", "function": {"name": "read_file"}}]

    list(
        vf.stream_visible_followup(
            provider="deepseek",
            model="deepseek-v4-flash",
            base_messages=[{"role": "user", "content": "tjek"}],
            exchanges=[],
            tool_definitions=tools,
            tool_choice="none",
        )
    )
    assert len(captured) == 1
    assert captured[0]["tool_definitions"] == tools
    assert captured[0]["tool_choice"] == "none"


# ── Negativ kontrol 3: selve loop-vagten og autonomy-vurderingen er uændret ──


def test_negativ_kontrol_aegte_loop_fanges_stadig_som_ikke_moden(monkeypatch):
    """Rettelsen ændrer IKKE tærsklen i `assess_autonomy` og blinder IKKE
    `loop_gate` eller `autonomous_supervisor`: ægte loop-udtømning fanges
    fortsat og giver `ikke_moden` ved >2 hændelser på 24t."""
    assert loop_gate({"round": 44, "max_rounds": 45}).decision is Decision.RED
    assert (
        loop_gate(
            {
                "round": 1,
                "max_rounds": 45,
                "consecutive_tool_only": 23,
                "max_tool_only": 24,
            }
        ).decision
        is Decision.RED
    )

    recorded: list[dict] = []
    monkeypatch.setattr(
        "core.services.central_correlate.correlate",
        lambda rid: {
            "timeline": [
                {"cluster": "loop", "nerve": "loop_control", "decision": "red"}
            ],
            "break_point": {"cluster": "loop", "nerve": "loop_control"},
        },
    )
    import core.services.central_core as cc

    monkeypatch.setattr(
        cc, "central", lambda: type("C", (), {"observe": lambda self, e: None})()
    )
    monkeypatch.setattr(
        "core.runtime.db_central_incidents.record_central_incident",
        lambda **k: recorded.append(k),
    )

    for i in range(3):
        rep = sup.supervise(f"autonomous-loop-{i}", "completed")
        assert rep["verdict"] == "looped" and rep["looped"] is True

    assert len(recorded) == 3
    now_iso = datetime.now(UTC).isoformat()
    incidents = [
        {
            "cluster": r["cluster"],
            "nerve": r["nerve"],
            "kind": r["kind"],
            "severity": r["severity"],
            "ts": now_iso,
        }
        for r in recorded
    ]
    verdict = cl.assess_autonomy(hours=24, incidents=incidents)
    assert verdict["verdict"] == "ikke_moden"
    assert verdict["reason"] == "loopede 3× — ustabil"
    assert verdict["dishonest"] is True
