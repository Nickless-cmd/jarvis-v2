"""Tests for core/services/flade_delivery_projection.py — den kompakte,
autoritative leveranceprojektion mellem modelrunder (P2, 23/12-2026).

Dækker GPT-fundene 23/12: kill-switch først, per-flade ACK, adskilt autoritativ
og observeret revision, relationer fra bindinger, prioritetsvægtet afkortning,
ingen stale awareness og ingen lovning om ikke-eksisterende revisioner.
"""
from __future__ import annotations

from core.services import flade_delivery_projection as fdp
from core.services.run_trailing import RAADGIVNING, RundeHale


class FakeTurn:
    def __init__(self, blocks=None, surface_ids=None, fallbacks=None, levering=None):
        self._blocks = list(blocks or [])
        self.render_surface_ids = set(surface_ids or [])
        self.render_surface_fallbacks = dict(fallbacks or {})
        self.flade_bindinger_levering = list(levering or [])
        self.delivery_status = "work"
        self.delivery_source = "runtime"
        self.delivery_text = ""

    def arbejds_tekstblokke(self):
        return list(self._blocks)


def _blok(blok_id, text, phase="commentary", round_key="r1", delivery=None,
          bindinger=None):
    b = {"type": "text", "blok_id": blok_id, "text": text, "phase": phase,
         "round_key": round_key}
    if delivery:
        b["delivery"] = delivery
    if bindinger is not None:
        b["flade_bindinger"] = bindinger
    return b


def _fence(typ="table", title="Måling"):
    return "```jarvis-ui\n" + (
        '{"type":"%s","title":"%s","columns":["A"],"rows":[["1"]]}' % (typ, title)
    ) + "\n```"


def _no_kill(monkeypatch):
    from core.services import flade_ui_kill_switch as ks
    monkeypatch.setattr(ks, "is_active", lambda *a, **k: False)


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

    def test_flade_uden_evidens_er_ukendt_ikke_succes(self):
        turn = FakeTurn(surface_ids={"surf-1"})
        proj = fdp.byg(turn)
        assert proj["surfaces"][0]["surface_id"] == "surf-1"
        assert proj["surfaces"][0]["ack"] == "ukendt"
        assert proj["surfaces"][0]["ack_revision"] is None

    def test_autoritativ_revision_kommer_fra_binding_ikke_ack(self):
        """Manglende ACK må ikke få en nyere flade til at fremstå som revision 1."""
        turn = FakeTurn(
            blocks=[_blok("blk_a", _fence(), bindinger=[
                {"surface_id": "surf-1", "revision": 3, "nr": 0, "blok_id": "blk_a"},
            ])],
            surface_ids={"surf-1"},
        )
        proj = fdp.byg(turn)
        f = proj["surfaces"][0]
        assert f["revision"] == 3
        assert f["ack"] == "ukendt"
        assert f["ack_revision"] is None

    def test_uden_binding_er_revision_ukendt_ikke_1(self):
        turn = FakeTurn(surface_ids={"surf-1"})
        proj = fdp.byg(turn)
        assert proj["surfaces"][0]["revision"] is None

    def test_flade_fallback_markeres(self):
        turn = FakeTurn(surface_ids={"surf-1"}, fallbacks={"surf-1": "fakta"})
        proj = fdp.byg(turn)
        assert proj["surfaces"][0]["fallback"] is True

    def test_relationer_type_titel_og_blok_fra_binding(self):
        turn = FakeTurn(
            blocks=[_blok("blk_a", _fence("chart", "Tal over tid"), bindinger=[
                {"surface_id": "surf-1", "revision": 1, "nr": 0, "blok_id": "blk_a"},
            ])],
            surface_ids={"surf-1"},
        )
        f = fdp.byg(turn)["surfaces"][0]
        assert f["type"] == "chart"
        assert f["title"] == "Tal over tid"
        assert f["block"] == "blk_a"

    def test_flere_flader_og_revisioner_repraesenteres_hver_for_sig(self, monkeypatch):
        from core.services import flade_active_recovery as far
        monkeypatch.setattr(
            far, "observed_render_outcomes",
            lambda run, turn: {
                "surf-a": ("rendered", 2),
                "surf-b": ("render_failed", 1),
            },
        )
        turn = FakeTurn(
            blocks=[
                _blok("blk_a", _fence("table", "A"), bindinger=[
                    {"surface_id": "surf-a", "revision": 2, "nr": 0, "blok_id": "blk_a"},
                    {"surface_id": "surf-b", "revision": 1, "nr": 1, "blok_id": "blk_a"},
                ]),
            ],
            surface_ids={"surf-a", "surf-b", "surf-c"},
        )
        proj = fdp.byg(turn, run=object())
        by_id = {f["surface_id"]: f for f in proj["surfaces"]}
        assert by_id["surf-a"]["ack"] == "rendered"
        assert by_id["surf-a"]["ack_revision"] == 2
        assert by_id["surf-a"]["ack_current"] is True
        assert by_id["surf-a"]["revision"] == 2
        assert by_id["surf-b"]["ack"] == "render_failed"
        assert by_id["surf-b"]["ack_revision"] == 1
        assert by_id["surf-b"]["ack_current"] is True
        assert by_id["surf-c"]["ack"] == "ukendt"
        assert by_id["surf-c"]["ack_revision"] is None
        assert by_id["surf-c"]["ack_current"] is False

    def test_ack_læsefejl_efterlader_ukendt(self, monkeypatch):
        from core.services import flade_active_recovery as far

        def boom(*a, **k):
            raise RuntimeError("connections utilgængelig")

        monkeypatch.setattr(far, "observed_render_outcomes", boom)
        turn = FakeTurn(surface_ids={"surf-1"})
        proj = fdp.byg(turn, run=object())
        assert proj["surfaces"][0]["ack"] == "ukendt"

    def test_turn_uden_content_protokol_giver_tomme_blokke(self):
        class NoBlocks:
            render_surface_ids = set()
            render_surface_fallbacks = {}
            flade_bindinger_levering = []
            delivery_status = "work"
            delivery_source = "runtime"
            delivery_text = ""

            def arbejds_tekstblokke(self):
                raise RuntimeError("ingen protokol")

        proj = fdp.byg(NoBlocks())
        assert proj["blocks"] == []
        assert proj["counts"]["blocks"] == 0


class TestPrioritering:
    def test_aktuelle_svarblokke_og_nyeste_prioriteres_ved_afkortning(self):
        blocks = [_blok(f"blk_{i}", "x" * 5) for i in range(12)]
        blocks[2] = _blok("blk_svar", "svaret", phase="final_answer")
        tekst = fdp.render_text(fdp.byg(FakeTurn(blocks=blocks)))
        assert "blk_svar" in tekst
        assert "blk_11" in tekst  # nyeste
        assert "blk_0" not in tekst  # ældste commentary klippes
        assert "+4" in tekst

    def test_uloeste_fejl_og_seneste_flader_prioriteres(self):
        turn = FakeTurn(
            blocks=[_blok("blk_a", _fence(), bindinger=[
                {"surface_id": "s-old", "revision": 1, "nr": 0, "blok_id": "blk_a"},
                {"surface_id": "s-new", "revision": 1, "nr": 1, "blok_id": "blk_a"},
                {"surface_id": "s-fail", "revision": 1, "nr": 2, "blok_id": "blk_a"},
            ])],
            surface_ids={"s-old", "s-new", "s-fail"},
        )
        # 9 ekstra flader så loftet på 8 tvinger en afkortning
        for i in range(9):
            turn.render_surface_ids.add(f"s-extra-{i}")
        from core.services import flade_active_recovery as far
        orig = far.observed_render_outcomes

        def _fake(run, t):
            return {"s-fail": ("render_failed", 1)}
        far.observed_render_outcomes = _fake
        try:
            proj = fdp.byg(turn)
        finally:
            far.observed_render_outcomes = orig
        ids = [f["surface_id"] for f in proj["surfaces"]]
        assert ids[0] == "s-fail"
        assert "s-new" in ids[:4]


class TestRenderText:
    def test_teksten_naevner_blok_id_og_ack_ukendt(self):
        turn = FakeTurn(blocks=[_blok("blk_a", "hej")], surface_ids={"surf-1"})
        tekst = fdp.render_text(fdp.byg(turn, round_index=3))
        assert "blk_a" in tekst
        assert "surf-1" in tekst
        assert "ack=ukendt" in tekst
        assert "runde 3" in tekst

    def test_ingen_lovning_om_revisioner_naar_de_ikke_findes(self):
        turn = FakeTurn(blocks=[_blok("blk_a", "hej")], surface_ids={"surf-1"})
        tekst = fdp.render_text(fdp.byg(turn))
        assert "revideres" not in tekst
        assert "kan revideres" not in tekst

    def test_flere_blokke_end_loftet_klippes_med_taeller(self):
        blocks = [_blok(f"blk_{i}", "x" * 5) for i in range(fdp._MAX_BLOKKE + 3)]
        tekst = fdp.render_text(fdp.byg(FakeTurn(blocks=blocks)))
        assert "+3" in tekst

    def test_terminal_linje_vises(self):
        turn = FakeTurn(blocks=[_blok("blk_a", "hej")])
        turn.delivery_status = "completed"
        turn.delivery_text = "hej"
        tekst = fdp.render_text(fdp.byg(turn))
        assert "Terminal levering: completed" in tekst


class TestFlag:
    def test_default_er_slukket_uden_flag(self, monkeypatch):
        _no_kill(monkeypatch)
        monkeypatch.delenv("JARVIS_FLADE_DELIVERY_PROJECTION", raising=False)
        import core.runtime.db_core as dbc

        monkeypatch.setattr(dbc, "get_runtime_state_value", lambda *a, **k: False)
        assert fdp.enabled() is False

    def test_env_false_slaar_fra(self, monkeypatch):
        _no_kill(monkeypatch)
        monkeypatch.setenv("JARVIS_FLADE_DELIVERY_PROJECTION", "0")
        assert fdp.enabled() is False

    def test_env_true_slaar_til(self, monkeypatch):
        _no_kill(monkeypatch)
        monkeypatch.setenv("JARVIS_FLADE_DELIVERY_PROJECTION", "1")
        assert fdp.enabled() is True

    def test_kill_switch_slaar_env_true_fra(self, monkeypatch):
        from core.services import flade_ui_kill_switch as ks
        monkeypatch.setattr(ks, "is_active", lambda *a, **k: True)
        monkeypatch.setenv("JARVIS_FLADE_DELIVERY_PROJECTION", "1")
        assert fdp.enabled() is False

    def test_kill_switch_laesefejl_er_fail_closed(self, monkeypatch):
        from core.services import flade_ui_kill_switch as ks

        def boom(*a, **k):
            raise RuntimeError("db utilgængelig")

        monkeypatch.setattr(ks, "is_active", boom)
        monkeypatch.setenv("JARVIS_FLADE_DELIVERY_PROJECTION", "1")
        assert fdp.enabled() is False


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

    def test_flag_slukket_fjerner_eksisterende_note(self, monkeypatch):
        monkeypatch.setattr(fdp, "enabled", lambda: True)
        hale = RundeHale()
        turn = FakeTurn(blocks=[_blok("blk_a", "hej")])
        assert fdp.opdater_hale(hale, turn, round_index=1) is True
        monkeypatch.setattr(fdp, "enabled", lambda: False)
        assert fdp.opdater_hale(hale, turn, round_index=2) is False
        assert hale.antal_vedvarende == 0

    def test_tom_projektion_fjerner_eksisterende_note(self, monkeypatch):
        monkeypatch.setattr(fdp, "enabled", lambda: True)
        hale = RundeHale()
        turn = FakeTurn(blocks=[_blok("blk_a", "hej")])
        fdp.opdater_hale(hale, turn, round_index=1)
        turn._blocks = []
        assert fdp.opdater_hale(hale, turn, round_index=2) is False
        assert hale.antal_vedvarende == 0

    def test_terminal_leverancetilstand_fjerner_note(self, monkeypatch):
        monkeypatch.setattr(fdp, "enabled", lambda: True)
        hale = RundeHale()
        turn = FakeTurn(blocks=[_blok("blk_a", "hej")])
        fdp.opdater_hale(hale, turn, round_index=1)
        turn.delivery_status = "completed"
        assert fdp.opdater_hale(hale, turn, round_index=2) is False
        assert hale.antal_vedvarende == 0

    def test_historisk_ack_for_aeldre_revision_er_ikke_aktuelt(self, monkeypatch):
        """En bekræftelse af revision 1 må ikke fremstå som bekræftelse af revision 3."""
        from core.services import flade_active_recovery as far
        monkeypatch.setattr(
            far, "observed_render_outcomes",
            lambda run, turn: {"surf-1": ("rendered", 1)},
        )
        turn = FakeTurn(
            blocks=[_blok("blk_a", _fence(), bindinger=[
                {"surface_id": "surf-1", "revision": 3, "nr": 0, "blok_id": "blk_a"},
            ])],
            surface_ids={"surf-1"},
        )
        proj = fdp.byg(turn, run=object())
        f = proj["surfaces"][0]
        assert f["revision"] == 3
        assert f["ack"] == "rendered"
        assert f["ack_revision"] == 1
        assert f["ack_current"] is False
        tekst = fdp.render_text(proj)
        assert "historisk" in tekst
        assert "ack=rendered" in tekst

    def test_interactive_ready_bevares_og_blaandes_ikke_med_rendered(self, monkeypatch):
        from core.services import flade_active_recovery as far
        monkeypatch.setattr(
            far, "observed_render_outcomes",
            lambda run, turn: {"surf-1": ("interactive_ready", 1)},
        )
        turn = FakeTurn(
            blocks=[_blok("blk_a", _fence(), bindinger=[
                {"surface_id": "surf-1", "revision": 1, "nr": 0, "blok_id": "blk_a"},
            ])],
            surface_ids={"surf-1"},
        )
        proj = fdp.byg(turn, run=object())
        f = proj["surfaces"][0]
        assert f["ack"] == "interactive_ready"
        assert f["ack_current"] is True
        assert "ack=interactive_ready" in fdp.render_text(proj)

    def test_teksten_er_altid_under_kontekstbudgettet(self):
        blocks = [_blok(f"blk_{i}", "x") for i in range(30)]
        flader = []
        bindinger = []
        for i in range(30):
            bindinger.append({"surface_id": f"s{i}", "revision": 1, "nr": 0, "blok_id": "blk_0"})
        turn = FakeTurn(blocks=[_blok("blk_0", _fence("table", "T" * 400), bindinger=bindinger)],
                        surface_ids={f"s{i}" for i in range(30)})
        tekst = fdp.render_text(fdp.byg(FakeTurn(blocks=blocks + turn._blocks,
                                                  surface_ids=turn.render_surface_ids)))
        assert len(tekst) <= fdp._MAX_TEGN

    def test_metadata_renses_for_kontroltegn_og_afkortes(self):
        lang_titel = "Titel\nmed linjeskift " + "x" * 300
        turn = FakeTurn(
            blocks=[_blok("blk_a", _fence("table", lang_titel), bindinger=[
                {"surface_id": "surf-1", "revision": 1, "nr": 0, "blok_id": "blk_a"},
            ])],
            surface_ids={"surf-1"},
        )
        f = fdp.byg(turn)["surfaces"][0]
        assert "\n" not in f["title"]
        assert len(f["title"]) <= fdp._MAX_TITLE
        tekst = fdp.render_text(fdp.byg(turn))
        assert "\n" not in f["title"]
        assert len(tekst) <= fdp._MAX_TEGN

    def test_fjern_vedvarende_bevarer_andre_blokke_og_deres_index(self):
        hale = RundeHale()
        hale.opdater_vedvarende("agent_result_inbox", aktuel_status="A",
                                art=RAADGIVNING)
        hale.opdater_vedvarende("flade_delivery_projection", aktuel_status="B",
                                art=RAADGIVNING)
        hale.opdater_vedvarende("tredje", aktuel_status="C", art=RAADGIVNING)
        assert hale.fjern_vedvarende("flade_delivery_projection") is True
        assert hale.antal_vedvarende == 2
        # Den tredje blok skal stadig kunne opdateres på sit nye index.
        hale.opdater_vedvarende("tredje", aktuel_status="C2", art=RAADGIVNING)
        assert "C2" in hale.som_liste()[1]["content"]
        assert "A" in hale.som_liste()[0]["content"]
