"""Første brudte invariant i release-kæden, målt live (24/12-2026; spec §17.2–17.3, §17.9 punkt 3)."""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

from core.services import flade_release_trace as t
from core.services import flade_surface_release_binding as b

EMIT = (0, 0, "tekst", True)          # (blok, start, tekst, svartekst) — som `_emit_model_text`
REL = [{"surface_id": "s", "revision": 1, "start": 0, "end": 4}]


def kald(**o):
    basis = dict(flag=True, kilde="```jarvis-ui {}```", payload={"flade_release": REL}, marker_clean=True, emitted=EMIT, bind_grund="", mapped=True)
    return t.foerste_brudte(**{**basis, **o})


@pytest.mark.parametrize("aendring,forventet", [
    ({}, "release_udsendt"),
    ({"flag": False}, "flag_fra"),
    ({"payload": {}, "kilde": "```jarvis-ui {\"a\""}, "gate_afventer_fence"),            # fencen er åben: gaten har ikke frigivet endnu
    ({"payload": {}, "kilde": "plain tekst"}, "gate_ingen_release"),
    ({"payload": {"flade_degradation": REL}}, "gate_degraderet"),
    ({"marker_clean": False}, "markoer_ikke_ren"),
    ({"emitted": None}, "ikke_svartekst"),
    ({"emitted": (0, 0, "x", False)}, "ikke_svartekst"),
    ({"bind_grund": "mapping_tom", "mapped": False}, "mapping_tom"),
    ({"bind_grund": "provenance_bind_afvist", "mapped": False}, "provenance_bind_afvist"),
    ({"mapped": False}, "mapping_tom"),
])
def test_foerste_brudte_invariant_tabel(aendring, forventet):
    assert kald(**aendring) == forventet


def test_rækkefølgen_er_kontrakten_den_foerste_brudte_vinder():
    assert kald(flag=False, marker_clean=False, emitted=None, bind_grund="mapping_tom") == "flag_fra"
    assert kald(marker_clean=False, emitted=None, bind_grund="mapping_tom") == "markoer_ikke_ren"
    assert kald(emitted=None, bind_grund="mapping_tom") == "ikke_svartekst"


def test_flaget_gaar_foer_gaten_og_gaten_foer_markoeren():
    assert kald(flag=False, payload={}, kilde="plain tekst") == "flag_fra"               # uden flag er der ingen gate at vente på
    assert kald(payload={}, kilde="```jarvis-ui {", marker_clean=False) == "gate_afventer_fence"   # gaten kommer før markør-tjekket
    assert kald(payload={"flade_degradation": REL}, marker_clean=False) == "gate_degraderet"


def test_maalingen_kaster_aldrig():
    assert kald(payload=object(), kilde=None) == "gate_ingen_release"
    assert t.foerste_brudte(flag=True, kilde=1 / 1, payload="ikke-dict", marker_clean=True, emitted="x", bind_grund="", mapped=False) == "gate_ingen_release"


@pytest.mark.parametrize("kilde,payload,forventet", [
    ("```jarvis-ui {}```", {}, True), ("tekst", {"flade_release": REL}, True), ("tekst", {"flade_degradation": REL}, True),
    ("helt almindelig tekst", {}, False), ("", None, False), (None, "x", False),
])
def test_kandidat_er_en_mulig_flade_leverance(kilde, payload, forventet):
    assert t.kandidat(kilde, payload) is forventet


@pytest.fixture()
def central_log(monkeypatch):
    seen = []

    class C:
        def observe(self, ev):
            seen.append(ev)
    import core.services.central_core as cc
    monkeypatch.setattr(cc, "central", lambda: C())
    t._RUNS.clear()
    return seen


def test_noter_kandidat_logger_og_sender_til_centralen_med_identitet(central_log, caplog):
    import logging
    caplog.set_level(logging.INFO)
    n = t.taell_delta("wire-1")
    t.noter_kandidat(run="wire-1", producer_run="prod-1", delta=n, stadie="gate_ingen_release", tegn=12, levering="terminal", fase="final", terminal=True, marker_clean=True)
    assert "render-ack: release-spor stadie=gate_ingen_release run=wire-1 producer_run=prod-1 delta=1" in caplog.text
    (ev,) = central_log
    assert ev["cluster"] == "flade_ack" and ev["nerve"] == "render_ack" and ev["run_id"] == "wire-1"
    assert ev["event"] == "release-spor" and ev["reason"] == "gate_ingen_release" and ev["producer_run"] == "prod-1" and ev["delta"] == 1
    assert ev["levering"] == "terminal" and ev["terminal"] is True


def test_afslut_opsummerer_foerste_brudte_og_ignorerer_en_aaben_fence(central_log, caplog):
    import logging
    caplog.set_level(logging.INFO)
    for stadie in ("gate_afventer_fence", "gate_afventer_fence", "markoer_ikke_ren", "mapping_tom"):
        t.noter_kandidat(run="r", delta=t.taell_delta("r"), stadie=stadie)
    t.afslut("r")
    slut = [e for e in central_log if e["event"] == "release-spor-slut"]
    assert slut and slut[0]["reason"] == "markoer_ikke_ren" and slut[0]["foerste_brudte"] == "markoer_ikke_ren"
    assert slut[0]["deltaer"] == 4 and slut[0]["kandidater"] == 4 and slut[0]["udsendt"] is False
    assert "foerste_brudte=markoer_ikke_ren" in caplog.text
    assert "r" not in t._RUNS


def test_afslut_siger_release_udsendt_selv_efter_et_tidligere_brud(central_log):
    t.noter_kandidat(run="r2", delta=1, stadie="gate_ingen_release")
    t.noter_kandidat(run="r2", delta=2, stadie="release_udsendt")
    t.afslut("r2")
    assert [e for e in central_log if e["event"] == "release-spor-slut"][0]["reason"] == "release_udsendt"


def test_afslut_er_tavs_for_runs_uden_flade_kandidater(central_log):
    t.taell_delta("ingen"); t.taell_delta("ingen")
    t.afslut("ingen")
    assert central_log == []


def test_en_fejlende_central_aendrer_ikke_noget(monkeypatch):
    import core.services.central_core as cc

    def brudt():
        raise RuntimeError("centralen er nede")
    monkeypatch.setattr(cc, "central", brudt)
    t._RUNS.clear()
    t.noter_kandidat(run="x", delta=1, stadie="flag_fra"); t.afslut("x")


def test_run_tilstanden_er_afgraenset():
    t._RUNS.clear()
    for i in range(t._MAX_RUNS + 50):
        t.taell_delta(f"run-{i}")
    t.noter_kandidat(run="run-x", delta=1, stadie="flag_fra")
    assert len(t._RUNS) <= t._MAX_RUNS + 2


# ---- binding med årsag: samme adfærd som bind_release, men siger hvilket trin der afviste -----------------------------------------------

class _Reg:
    def __init__(self, ok): self.ok, self.kald = ok, 0
    def bind(self, *a, **k): self.kald += 1; return self.ok


def _bind(monkeypatch, mapped, reg_ok):
    monkeypatch.setattr(b, "map_terminal_release", lambda *a, **k: mapped)
    reg = _Reg(reg_ok)
    return reg, dict(block_index=0, start=0, text="x", registry=reg)


@pytest.mark.parametrize("mapped,reg_ok,forventet", [([], True, ([], "mapping_tom")), ([{"a": 1}], False, ([], "provenance_bind_afvist")),
                                                     ([{"a": 1}], True, ([{"a": 1}], ""))])
def test_bind_release_med_aarsag_og_bind_release_er_samme_afgoerelse(monkeypatch, mapped, reg_ok, forventet):
    reg, kw = _bind(monkeypatch, mapped, reg_ok)
    assert b.bind_release_med_aarsag("p", "w", "src", [], **kw) == forventet
    reg2, kw2 = _bind(monkeypatch, mapped, reg_ok)
    assert b.bind_release("p", "w", "src", [], **kw2) == forventet[0]              # uændret kontrakt
    assert reg.kald == reg2.kald == (0 if not mapped else 1)                         # samme bivirkning: ét bind-kald, kun hvis mappet


# ---- strukturelt: streamen bruger sporet og afslutter det ----------------------------------------------------------------------------------

def test_streamen_kalder_sporet_pr_delta_og_afslutter_det_i_finally():
    kilde = (Path(__file__).resolve().parents[1] / "core/services/visible_runs_sse_v2.py").read_text(encoding="utf-8")
    traer = ast.parse(kilde)
    kald = {getattr(n.func, "attr", getattr(n.func, "id", "")) for n in ast.walk(traer) if isinstance(n, ast.Call)}
    assert {"taell_delta", "noter_kandidat", "foerste_brudte", "kandidat", "afslut", "bind_release_med_aarsag"} <= kald
    finally_afslut = any(isinstance(n, ast.Try) and any(isinstance(c, ast.Call) and getattr(c.func, "attr", "") == "afslut"
                                                       for st in n.finalbody for c in ast.walk(st)) for n in ast.walk(traer))
    assert finally_afslut, "sporet skal afsluttes i generatorens finally, ellers mistes opsummeringen ved afbrudte runs"


def test_maaling_kan_ikke_vaelte_streamen(monkeypatch):
    """En fejl inde i målingen giver fallback, ikke en undtagelse i svarets varme sti."""
    from core.services import flade_release_trace as t

    monkeypatch.setattr(t, "_RUNS", None)  # enhver brug af tilstanden kaster nu
    assert t.taell_delta("r") == 0
    assert t.noter_kandidat(run="r", stadie="flag_fra", delta=1) is None
    assert t.afslut("r") is None


def test_gate_ud_og_fjernet_logger_og_kan_ikke_vaelte(caplog):
    import logging
    from core.services import flade_release_trace as t

    with caplog.at_level(logging.INFO):
        t.noter_gate_ud("r1", "```jarvis-ui\n{}\n```", [object()], [])
        t.noter_gate_ud("r1", "almindelig tekst", [], [])          # hverken markør eller afgivelse: intet
        t.noter_fjernet("r1", "wire", pending_foer=False, pending_efter=True, dele=2, uaendret=False)
    tekst = caplog.text
    assert "gate-ud run=r1 surfaces=1 degradations=0" in tekst and tekst.count("gate-ud") == 1
    assert "release-fjernet sted=wire run=r1 pending_foer=False pending_efter=True dele=2 uaendret=False" in tekst
    assert t.noter_gate_ud("r1", None, None, None) is None          # tomme input vælter ikke
