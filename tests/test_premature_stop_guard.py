"""Tests for core/services/premature_stop_guard.py — vagten for ture der
slutter midt i arbejdet med finish_reason=stop.

Baggrund (23/12-2026): DeepSeek afslutter nogle gange med én kort sætning uden
værktøjskald. Exit-grunden stod som «completed» — samme ord som en færdig tur.
Maalt i chat-63e67f8c: 92 ture, 9 under 400 tegn, alle med 1–4 værktøjskald
tidligere i turen.
"""
from __future__ import annotations

from core.services import premature_stop_guard as psg


class TestErPrematureStop:
    def test_kort_svar_efter_vaerktoejskald_er_premature(self):
        assert psg.er_premature_stop(
            finish_reason="stop",
            final_text="Jeg går i koden nu. Først læser jeg exit-grenen.",
            tool_calls_in_turn=3,
        ) is True

    def test_langt_svar_er_ikke_premature(self):
        assert psg.er_premature_stop(
            finish_reason="stop",
            final_text="x" * 400,
            tool_calls_in_turn=3,
        ) is False

    def test_finish_reason_length_er_trunkering_ikke_premature(self):
        """`length` er afkortning og har sin egen grund (completed-truncated)."""
        assert psg.er_premature_stop(
            finish_reason="length",
            final_text="kort",
            tool_calls_in_turn=3,
        ) is False

    def test_tom_finish_reason_er_ikke_premature(self):
        assert psg.er_premature_stop(
            finish_reason="",
            final_text="kort",
            tool_calls_in_turn=3,
        ) is False

    def test_nul_vaerktoejskald_i_turen_er_ikke_premature(self):
        """Et kort svar på et kort spørgsmål er ikke et stop midt i arbejdet."""
        assert psg.er_premature_stop(
            finish_reason="stop",
            final_text="Ja, det er rigtigt.",
            tool_calls_in_turn=0,
        ) is False

    def test_sidste_runde_er_tvunget_ikke_modellens_valg(self):
        assert psg.er_premature_stop(
            finish_reason="stop",
            final_text="kort",
            tool_calls_in_turn=3,
            is_last_round=True,
        ) is False

    def test_spoergsmaal_hale_er_stop_detector_ikke_premature(self):
        """«?» til sidst er `stopped_with_question`-nerverne."""
        assert psg.er_premature_stop(
            finish_reason="stop",
            final_text="Skal jeg grave i de to anomalier?",
            tool_calls_in_turn=3,
        ) is False

    def test_tom_tekst_er_ikke_premature(self):
        assert psg.er_premature_stop(
            finish_reason="stop",
            final_text="   ",
            tool_calls_in_turn=3,
        ) is False


class TestFlag:
    def test_env_false_slaar_fra(self, monkeypatch):
        monkeypatch.setenv("JARVIS_PREMATURE_STOP_GUARD", "0")
        assert psg.premature_stop_guard_enabled() is False

    def test_env_true_slaar_til(self, monkeypatch):
        monkeypatch.setenv("JARVIS_PREMATURE_STOP_GUARD", "1")
        assert psg.premature_stop_guard_enabled() is True


class TestRecord:
    def test_record_er_self_safe_ved_fejl(self, monkeypatch):
        """Fejl i incident-skrivningen må aldrig vælte turen."""
        import core.runtime.db_central_incidents as dci

        def boom(*a, **k):
            raise RuntimeError("db locked")

        monkeypatch.setattr(dci, "record_central_incident", boom)
        assert psg.record_premature_stop(run_id="r1", session_id="s1") is None
