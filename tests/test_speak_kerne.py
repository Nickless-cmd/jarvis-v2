"""Speak er en kerne-evne i begge modes — og play_audio falder til ALSA.

Målt 19/12-2026: `speak` stod i katalog-importen i simple_tools.py, men var
aldrig lagt i TOOL_DEFINITIONS, i _TOOL_HANDLERS eller i nogen scope-liste —
og `play_audio` fejlede på både paplay og ffplay i containeren (ingen Pulse/
PipeWire), mens ALSA `aplay` virkede.
"""
from __future__ import annotations

import subprocess

import pytest


def test_speak_er_registreret_og_i_begge_scopes():
    from core.tools.simple_tools import TOOL_DEFINITIONS, _TOOL_HANDLERS
    from core.tools.tool_scoping import (
        CHAT_MODE_TOOLS_BASE,
        CODE_MODE_TOOLS_BASE,
        allowed_tool_names,
    )

    navne = [
        (d.get("function") or {}).get("name")
        for d in TOOL_DEFINITIONS
        if isinstance(d, dict)
    ]
    assert navne.count("speak") == 1, "speak skal stå præcis én gang i kataloget"
    assert "speak" in _TOOL_HANDLERS, "annonceret uden executor"
    assert "speak" in CHAT_MODE_TOOLS_BASE
    assert "speak" in CODE_MODE_TOOLS_BASE
    for scope in ("chat", "code"):
        assert "speak" in allowed_tool_names(
            role="owner", scope=scope, all_names=navne
        ), f"speak mangler i {scope}-scope"


def test_speak_staar_i_kerne_kataloget():
    from core.services.tool_catalog import _CORE_TOOL_GROUPS

    navne = [t for _gruppe, tools in _CORE_TOOL_GROUPS for t in tools]
    assert "speak" in navne, "katalogteksten peger ikke på speak"


def test_play_audio_falder_til_alsa_naar_pulse_og_sdl_fejler(monkeypatch, tmp_path):
    """paplay og ffplay giver exit 1 i containeren; aplay er vejen der virker."""
    from core.skills.voice import tts

    kald: list[str] = []

    def fake_run(argv, **kw):
        kald.append(str(argv[0]))
        if str(argv[0]).endswith(("paplay", "ffplay")):
            raise subprocess.CalledProcessError(1, argv)

        class _R:
            returncode = 0

        return _R()

    monkeypatch.setattr(tts.subprocess, "run", fake_run)
    kilde = tmp_path / "a.mp3"
    kilde.write_bytes(b"x")

    tts.play_audio(str(kilde))

    assert any(k.endswith("paplay") for k in kald)
    assert any(k.endswith("ffplay") for k in kald)
    assert any(k.endswith("aplay") for k in kald), "ALSA-fallbacket blev ikke prøvet"


def test_play_audio_fejler_hoejt_naar_ingen_afspiller_kan(monkeypatch, tmp_path):
    from core.skills.voice import tts

    def fake_run(argv, **kw):
        if str(argv[0]).endswith(("paplay", "ffplay", "aplay")):
            raise subprocess.CalledProcessError(1, argv)

        class _R:
            returncode = 0

        return _R()

    monkeypatch.setattr(tts.subprocess, "run", fake_run)
    kilde = tmp_path / "a.mp3"
    kilde.write_bytes(b"x")

    with pytest.raises(RuntimeError):
        tts.play_audio(str(kilde))
