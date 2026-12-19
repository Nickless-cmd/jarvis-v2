"""Scenarie 82: adoption negative controls (18/12-2026)."""
from __future__ import annotations

from core.services import flade_adoption, flade_negativ_kontrol as nk


def test_holdout_er_mindst_60_balanceret_og_unikt():
    assert len(nk.HOLDOUT) >= nk.MIN_HOLDOUT
    assert len({p.id for p in nk.HOLDOUT}) == len(nk.HOLDOUT)
    antal = {k: sum(p.klasse == k for p in nk.HOLDOUT) for k in nk.KLASSER}
    assert min(antal.values()) >= 20 and max(antal.values()) - min(antal.values()) <= 2
    # der er både negative kontroller og positive i hver klasse hvor det giver mening
    assert sum(not p.forventer_flade for p in nk.HOLDOUT) >= 20


def test_produktionsvalget_giver_ingen_unoedvendige_visuelle_svar():
    r = nk.evaluer()
    assert r["unoedvendige_visuelle"] == []
    assert r["unoedvendige_visuelle_pct"] == 0.0
    assert r["praecision_pct"] >= 95.0
    assert r["manglende_visuelle"] == []


def test_kontrollen_fanger_en_flade_til_alt_politik_som_adoption_ikke_ser(monkeypatch, tmp_path):
    # En politik der altid vælger flade har 100 % adoption — men fejler kontrollen.
    monkeypatch.setattr(flade_adoption, "_LOG_PATH", tmp_path / "a.jsonl")
    monkeypatch.setattr(flade_adoption, "_dag_cache", None)
    for _ in nk.HOLDOUT:
        flade_adoption.noter_valg(opgave="x", valg="stats", bygget=True, flade="stats")
    adoption = flade_adoption.maal(1)
    assert adoption["adoption_pct"] == 100.0
    r = nk.evaluer(valg=lambda p: True)
    assert r["unoedvendige_visuelle_pct"] == 100.0
    assert r["praecision_pct"] < 70.0
    # …og kvalitetsrapporten bærer ingen adoptionstal
    assert r["adoption_indgaar_i_kvalitet"] is False
    assert not {"adoption_pct", "valg_bygget", "daekning_pct"} & set(r)


def test_maaling_roerer_ikke_adoptionsloggen(monkeypatch, tmp_path):
    log = tmp_path / "a.jsonl"
    monkeypatch.setattr(flade_adoption, "_LOG_PATH", log)
    monkeypatch.setattr(flade_adoption, "_dag_cache", None)
    nk.evaluer()
    assert not log.exists()
    assert flade_adoption.maal(1)["valg_i_alt"] == 0


def test_vaelg_flade_vaerktoej_afviser_negative_kontroller_selv_med_indhold(monkeypatch, tmp_path):
    from core.tools.surface_tools import _exec_vaelg_flade

    monkeypatch.setattr(flade_adoption, "_LOG_PATH", tmp_path / "a.jsonl")
    monkeypatch.setattr(flade_adoption, "_dag_cache", None)
    for args in (
        {"opgave": "none", "antal": 0, "indhold": {"title": "Støj", "items": [{"label": "A", "value": "1"}]}},
        {"opgave": "compare", "antal": 1, "delte_akser": 1, "indhold": {"columns": ["A", "B"], "rows": [{"label": "x", "values": ["1", "2"]}]}},
        {"opgave": "compare", "antal": 3, "delte_akser": 3, "allerede_vist": True},
    ):
        ud = _exec_vaelg_flade(args)
        assert ud["status"] == "ok"
        assert ud["valg"] == "prosa"
        assert ud["flade"] is None
        assert "blok" not in ud
