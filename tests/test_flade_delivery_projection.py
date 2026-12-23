"""Tests for core/services/flade_delivery_projection.py — den kompakte,
autoritative leveranceprojektion mellem modelrunder (P2, 23/12-2026)."""
from __future__ import annotations

from core.services import flade_delivery_projection as fdp
from core.services.run_trailing import RAADGIVNING, RundeHale


class FakeTurn:
    def __init__(self, blocks=None, surface_ids=None, fallbacks=None):
        self._blocks = list(blocks or [])
        self.render_surface_ids = set(surface_ids or [])
        self.render_surface_fallbacks = dict(fallbacks or {})
        self.delivery_status = "work"
        self.delivery_source = "runtime"
        self.delivery_text = ""

    def arbejds_tekstblokke(self):
        return list(self._blocks)


def _blok(blok_id, text, phase="commentary", round_key="r1", delivery=None):
    b = {"type": "text", "blok_id": blok_id, "text": text, "phase": phase,
         "round_key": round_key}
    if delivery:
        b["delivery"] = delivery
    return b


class TestByg:
    def test_tom_tur_giver_tom_projektion_og_tom_tekst(self):
        proj = fdp.byg(FakeTurn(), round_index=2)
        assert proj["mode"] == fdp.MODE
        assert proj["round"] == 2
        assert proj["counts"]["blocks"] == 0
        assert proj["counts"]["surfaces"] == 0
        assert fdp.render_text(proj) == ""

    def test_tekstblokke_baerer_id_fase_og_laengde(self):
        turn = FakeTurn(blocks=[
            _blok("blk_a", "hej", phase="commentary"),
            _blok("blk_b", "svaret", phase="final_answer"),
        ])
        proj = fdp.byg(turn)
        assert proj["counts"]["blocks"] == 2
        assert proj["counts"]["commentary"] == 1
        assert proj["counts"]["final_answer"] == 1
        assert proj["blocks"][0]["blok_id"] == "blk_a"
        assert proj["blocks"][0]["chars"] == 3

    def test_terminal_blok_stemples(self):
        turn = FakeTurn(blocks=[_blok("blk_a", "svar", phase="final_answer",
                                      delivery="terminal")])
        proj = fdp.byg(turn)
        assert proj["blocks"][0]["terminal"] is True

    def test_flade_uden_eVIDENS_er_ukendt_ikke_succes(self):
        turn = FakeTurn(surface_ids={"surf-1"})
        proj = fdp.byg(turn)
        assert proj["surfaces"][0]["surface_id"] == "surf-1"
        assert proj["surfaces"][0]["revision"] == 1
        assert proj["surfaces"][0]["ack"] == "ukendt"

    def test_flade_fallback_markeres(self):
        turn = FakeTurn(surface_ids={"surf-1"}, fallbacks={"surf-1": "fakta"})
        proj = fdp.byg(turn)
        assert proj["surfaces"][0]["fallback"] is True

    def test_ack_fejl_og_bekraeftelse_laeses_read_only(self, monkeypatch):
        from core.services import flade_active_recovery as far

        monkeypatch.setattr(far, "observed_render_confirmation",
                            lambda run, turn: ("surf-1", 1))
        monkeypatch.setattr(far, "observed_render_failure",
                            lambda run, turn: None)
        turn = FakeTurn(surface_ids={"surf-1"})
        proj = fdp.byg(turn, run=object())
        assert proj["surfaces"][0]["ack"] == "bekraeftet"

    def test_ack_læsefejl_efterlader_ukendt(self, monkeypatch):
        from core.services import flade_active_recovery as far

        def boom(*a, **k):
            raise RuntimeError("connections utilgængelig")

        monkeypatch.setattr(far, "observed_render_confirmation", boom)
        monkeypatch.setattr(far, "observed_render_failure", boom)
        turn = FakeTurn(surface_ids={"surf-1"})
        proj = fdp.byg(turn, run=object())
        assert proj["surfaces"][0]["ack"] == "ukendt"

    def test_turn_uden_content_protokol_giver_tomme_blokke(self):
        class NoBlocks:
            render_surface_ids = set()
            render_surface_fallbacks = {}
            delivery_status = "work"
            delivery_source = "runtime"
            delivery_text = ""

            def arbejds_tekstblokke(self):
                raise RuntimeError("ingen protokol")

        proj = fdp.byg(NoBlocks())
        assert proj["blocks"] == []
        assert proj["counts"]["blocks"] == 0


class TestRenderText:
    def test_teksten_naevner_blok_id_og_ack_ukendt(self):
        turn = FakeTurn(blocks=[_blok("blk_a", "hej")], surface_ids={"surf-1"})
        tekst = fdp.render_text(fdp.byg(turn, round_index=3))
        assert "blk_a" in tekst
        assert "surf-1" in tekst
        assert "ack=ukendt" in tekst
        assert "runde 3" in tekst

    def test_flere_blokke_end_loftet_klippes_med_taeller(self):
        blocks = [_blok(f"blk_{i}", "x" * 5) for i in range(fdp._MAX_BLOKKE + 3)]
        tekst = fdp.render_text(fdp.byg(FakeTurn(blocks=blocks)))
        assert f"+3" in tekst

    def test_terminal_linje_vises(self):
        turn = FakeTurn(blocks=[_blok("blk_a", "hej")])
        turn.delivery_status = "completed"
        turn.delivery_text = "hej"
        tekst = fdp.render_text(fdp.byg(turn))
        assert "Terminal levering: completed" in tekst


class TestFlag:
    def test_default_er_slukket_uden_flag(self, monkeypatch):
        monkeypatch.delenv("JARVIS_FLADE_DELIVERY_PROJECTION", raising=False)
        import core.runtime.db_core as dbc

        monkeypatch.setattr(dbc, "get_runtime_state_value", lambda *a, **k: False)
        assert fdp.enabled() is False

    def test_env_false_slaar_fra(self, monkeypatch):
        monkeypatch.setenv("JARVIS_FLADE_DELIVERY_PROJECTION", "0")
        assert fdp.enabled() is False

    def test_env_true_slaar_til(self, monkeypatch):
        monkeypatch.setenv("JARVIS_FLADE_DELIVERY_PROJECTION", "1")
        assert fdp.enabled() is True


class TestOpdaterHale:
    def test_slukket_flag_laegger_intet(self, monkeypatch):
        monkeypatch.setattr(fdp, "enabled", lambda: False)
        hale = RundeHale()
        turn = FakeTurn(blocks=[_blok("blk_a", "hej")])
        assert fdp.opdater_hale(hale, turn) is False
        assert len(hale) == 0

    def test_taendt_flag_laegger_vedvarende_raadgivning(self, monkeypatch):
        monkeypatch.setattr(fdp, "enabled", lambda: True)
        hale = RundeHale()
        turn = FakeTurn(blocks=[_blok("blk_a", "hej")])
        assert fdp.opdater_hale(hale, turn, round_index=2) is True
        assert hale.antal_vedvarende == 1
        note = hale.som_liste()[0]
        assert note["art"] == RAADGIVNING
        assert "LEVERANCEPROJEKTION" in note["content"]

    def test_opdatering_er_en_blok_ikke_en_ophobning(self, monkeypatch):
        monkeypatch.setattr(fdp, "enabled", lambda: True)
        hale = RundeHale()
        turn = FakeTurn(blocks=[_blok("blk_a", "hej")])
        fdp.opdater_hale(hale, turn, round_index=1)
        turn._blocks.append(_blok("blk_b", "mere", phase="final_answer"))
        fdp.opdater_hale(hale, turn, round_index=2)
        assert hale.antal_vedvarende == 1
        assert "blk_b" in hale.som_liste()[0]["content"]

    def test_intet_leveret_giver_ingen_note(self, monkeypatch):
        monkeypatch.setattr(fdp, "enabled", lambda: True)
        hale = RundeHale()
        assert fdp.opdater_hale(hale, FakeTurn(), round_index=1) is False
        assert len(hale) == 0
