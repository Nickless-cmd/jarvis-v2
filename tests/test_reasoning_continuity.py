"""MN-004: reasoning-kontinuitet er en tilstand der kan aflæses.

Krav (Bjoern 8/12-2026): kontinuitet skal ikke være en antagelse. Et tabt
eller oversat baand skal kunne ses — ikke forsvinde i en placeholder-streng.

Testene her laaser de tre tilstande og den vigtigste egenskab: at
``translated`` ALDRIG kan forveksles med ``preserved``.
"""

from __future__ import annotations

from core.services import reasoning_continuity as rc


def _assistant(content: str = "svar", reasoning: str = "") -> dict:
    m: dict = {"role": "assistant", "content": content}
    if reasoning:
        m["reasoning_content"] = reasoning
    return m


def test_bevaret_naar_turen_har_sit_eget_reasoning():
    msgs = [_assistant(reasoning="jeg taenkte mig om"), {"role": "user", "content": "ok"}]
    out, report = rc.ensure_continuity(msgs, model="deepseek-v4-pro")
    assert report.state == rc.PRESERVED
    assert report.complete is True
    assert out[0]["reasoning_content"] == "jeg taenkte mig om"


def test_tabt_naar_turen_mangler_reasoning():
    msgs = [_assistant(), {"role": "user", "content": "ok"}]
    out, report = rc.ensure_continuity(msgs, model="deepseek-v4-pro")
    assert report.state == rc.LOST
    assert report.complete is False
    assert report.lost == 1
    assert report.lost_turns == [0]
    # Feltet SKAL udfyldes, ellers afviser API'et requesten med 400.
    assert out[0]["reasoning_content"] == rc.MISSING_PLACEHOLDER


def test_oversat_er_ikke_bevaret():
    """En failover genbruger exchanges — baandet er oversat, ikke bevaret."""
    msgs = [_assistant(), {"role": "user", "content": "ok"}]
    out, report = rc.ensure_continuity(
        msgs, model="deepseek-v4-pro", translated=True,
    )
    assert report.state == rc.TRANSLATED
    assert report.complete is False
    assert report.translated == 1
    assert report.lost == 0
    assert out[0]["reasoning_content"] == rc.MISSING_PLACEHOLDER


def test_tab_vejer_tungere_end_oversaettelse():
    """Et tabt baand kan ikke opvejes af at andre ture blev oversat."""
    msgs = [_assistant(), _assistant()]
    _, report = rc.ensure_continuity(msgs, model="deepseek-v4-pro")
    assert report.state == rc.LOST
    _, report2 = rc.ensure_continuity(msgs, model="deepseek-v4-pro", translated=True)
    assert report2.state == rc.TRANSLATED


def test_ikke_thinking_model_roeres_ikke():
    """Uden for thinking-mode er feltets fravaer ikke et tab."""
    msgs = [_assistant(), {"role": "user", "content": "ok"}]
    out, report = rc.ensure_continuity(msgs, model="gpt-4o", provider="openai")
    assert report.state == rc.PRESERVED
    assert report.complete is True
    assert "reasoning_content" not in out[0]


def test_bruger_besked_roeres_ikke():
    msgs = [{"role": "user", "content": "hej"}]
    out, report = rc.ensure_continuity(msgs, model="deepseek-v4-pro")
    assert out == [{"role": "user", "content": "hej"}]
    assert report.lost == 0


def test_input_liste_muterer_ikke():
    msgs = [_assistant()]
    rc.ensure_continuity(msgs, model="deepseek-v4-pro")
    assert "reasoning_content" not in msgs[0]


def test_mark_translated_saetter_kun_assistant():
    msgs = [_assistant(), {"role": "user", "content": "ok"}]
    out = rc.mark_translated(msgs)
    assert out[0]["reasoning_translated"] is True
    assert "reasoning_translated" not in out[1]


def test_rapport_kan_serialiseres():
    _, report = rc.ensure_continuity([_assistant()], model="deepseek-v4-pro")
    d = report.as_dict()
    assert d["state"] == rc.LOST
    assert d["complete"] is False
    assert d["lost_turns"] == [0]
