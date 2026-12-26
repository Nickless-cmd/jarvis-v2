"""Fælles ur: simuleret tid er kun aktiv i det hermetiske evalueringsmiljø."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from core.runtime import clock


def test_now_utc_er_vaeggens_ur_uden_eval_miljoe(monkeypatch):
    monkeypatch.delenv("JARVIS_EVAL_MODE", raising=False)
    monkeypatch.setenv("JARVIS_SIMULATED_NOW", "2026-12-22T09:10:00+01:00")
    before = datetime.now(timezone.utc)
    now = clock.now_utc()
    after = datetime.now(timezone.utc)
    assert before - timedelta(seconds=1) <= now <= after + timedelta(seconds=1)


def test_simuleret_tid_kraever_eval_mode(monkeypatch):
    monkeypatch.setenv("JARVIS_EVAL_MODE", "hermetic")
    monkeypatch.setenv("JARVIS_SIMULATED_NOW", "2026-12-22T09:10:00+01:00")
    assert clock.now_utc().isoformat() == "2026-12-22T09:10:00+01:00"
    monkeypatch.setenv("JARVIS_EVAL_MODE", "production")
    assert clock.simulated_now() is None


def test_simuleret_tid_fra_fil_laeses_pr_kald(monkeypatch, tmp_path):
    fil = tmp_path / "simulated_now.txt"
    fil.write_text("2026-12-23T10:00:00+00:00", encoding="utf-8")
    monkeypatch.setenv("JARVIS_EVAL_MODE", "hermetic")
    monkeypatch.delenv("JARVIS_SIMULATED_NOW", raising=False)
    monkeypatch.setenv("JARVIS_SIMULATED_NOW_FILE", str(fil))
    assert clock.now_utc().isoformat() == "2026-12-23T10:00:00+00:00"
    fil.write_text("2026-12-24T10:00:00+00:00", encoding="utf-8")
    assert clock.now_utc().isoformat() == "2026-12-24T10:00:00+00:00"


def test_time_pin_bruger_simuleret_tid(monkeypatch):
    from core.services.prompt_sections.tail_section_builders import _time_pin_section

    monkeypatch.setenv("JARVIS_EVAL_MODE", "hermetic")
    monkeypatch.setenv("JARVIS_SIMULATED_NOW", "2026-12-22T09:10:00+00:00")
    tekst = _time_pin_section()
    assert "2026" in tekst
    assert "22. December 2026" in tekst or "22. december 2026" in tekst
    assert "10:10" in tekst  # CET (UTC+1) i december


def test_hermetic_uden_simuleret_tid_stopper_eksplicit(monkeypatch):
    monkeypatch.setenv("JARVIS_EVAL_MODE", "hermetic")
    monkeypatch.delenv("JARVIS_SIMULATED_NOW", raising=False)
    monkeypatch.delenv("JARVIS_SIMULATED_NOW_FILE", raising=False)
    with pytest.raises(clock.SimulatedTimeError):
        clock.now_utc()


def test_hermetic_ugyldig_iso_stopper_eksplicit(monkeypatch):
    monkeypatch.setenv("JARVIS_EVAL_MODE", "hermetic")
    monkeypatch.setenv("JARVIS_SIMULATED_NOW", "ikke-en-tid")
    monkeypatch.delenv("JARVIS_SIMULATED_NOW_FILE", raising=False)
    with pytest.raises(clock.SimulatedTimeError):
        clock.simulated_now()


def test_hermetic_ulaeselig_tidsfil_stopper_eksplicit(monkeypatch, tmp_path):
    monkeypatch.setenv("JARVIS_EVAL_MODE", "hermetic")
    monkeypatch.delenv("JARVIS_SIMULATED_NOW", raising=False)
    monkeypatch.setenv("JARVIS_SIMULATED_NOW_FILE", str(tmp_path / "findes-ikke.txt"))
    with pytest.raises(clock.SimulatedTimeError):
        clock.simulated_now()
