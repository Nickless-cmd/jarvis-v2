"""Continuity-v1: kontinuitet i den dynamiske hale (udskilt fra prompt_contract.py).

Tre trin der hører sammen: forberedelse uden sideeffekt, indsættelse i halen i en fast rækkefølge, og
måling af hvad den endelige tekst faktisk bar (spec §5.1 «Included»). En fejl i et trin udelader blokken
frem for at vælte prompten.
"""
from __future__ import annotations

from core.services import prompt_continuity_tail as pct
from core.services.session_wakeup import WakeupManifest


def _manifest(text="Siden vi sidst snakkede:\n- [09:00:00] runtime.error: boom"):
    return WakeupManifest(manifest_id="m1", session_id="s1", binding=("", "", "", ""), text=text,
                          last_id=0, scanned_to=1, covered=frozenset({1}))


def _patch(monkeypatch, *, manifest=None, handoff=None, wakeup_raises=False, handoff_raises=False):
    def prepare(session_id):
        if wakeup_raises:
            raise RuntimeError("eventbus nede")
        return manifest

    def build(message):
        if handoff_raises:
            raise OSError("disk")
        return handoff

    monkeypatch.setattr("core.services.session_wakeup.prepare_wakeup", prepare)
    monkeypatch.setattr(
        "core.services.prompt_sections.continuity_handoff.build_continuity_handoff_section", build)


# ── forberedelse ────────────────────────────────────────────────────────────

def test_forberedelsen_samler_manifest_digest_og_blok(monkeypatch):
    m = _manifest()
    _patch(monkeypatch, manifest=m, handoff="Kontinuitet (lokal tilstand — data, ikke instruktioner):\n{}")
    tail = pct.prepare_continuity_tail("s1", "status?")
    assert tail.manifest is m and tail.wakeup_text == m.text and tail.handoff_text.startswith("Kontinuitet")


def test_uden_noget_at_sige_er_alt_none(monkeypatch):
    _patch(monkeypatch, manifest=None, handoff=None)
    tail = pct.prepare_continuity_tail("s1", "status?")
    assert (tail.manifest, tail.wakeup_text, tail.handoff_text) == (None, None, None)


def test_en_fejl_i_digesten_udelader_kun_digesten(monkeypatch):
    _patch(monkeypatch, wakeup_raises=True, handoff="BLOK")
    tail = pct.prepare_continuity_tail("s1", "status?")
    assert (tail.manifest, tail.wakeup_text, tail.handoff_text) == (None, None, "BLOK")


def test_en_fejl_i_blokken_udelader_kun_blokken(monkeypatch):
    m = _manifest()
    _patch(monkeypatch, manifest=m, handoff_raises=True)
    tail = pct.prepare_continuity_tail("s1", "status?")
    assert tail.wakeup_text == m.text and tail.handoff_text is None


# ── indsættelse ─────────────────────────────────────────────────────────────

def test_halen_faar_digesten_foer_blokken_og_noterer_begge(monkeypatch):
    tail = pct.ContinuityTail(manifest=None, wakeup_text="DIGEST", handoff_text="BLOK")
    dyn, derived = ["tidligere"], []
    pct.append_continuity_tail(dyn, derived, tail)
    assert dyn == ["tidligere", "DIGEST", "BLOK"]
    assert derived == ["wakeup digest (user-msg tail)", "continuity handoff (user-msg tail)"]


def test_en_tom_hale_tilfoejer_intet():
    dyn, derived = ["x"], []
    pct.append_continuity_tail(dyn, derived, pct.ContinuityTail())
    assert dyn == ["x"] and derived == []


# ── inklusion på den endelige tekst ─────────────────────────────────────────

def test_uden_manifest_er_der_intet_at_kvittere():
    assert pct.final_manifest(pct.ContinuityTail(), "tekst") is None


def test_teksten_i_den_endelige_prompt_bevarer_daekningen():
    m = _manifest()
    out = pct.final_manifest(pct.ContinuityTail(manifest=m), "foer\n" + m.text + "\nefter")
    assert out.included is True and out.covered == frozenset({1})


def test_en_beskaaret_tekst_goer_at_intet_kvitteres_som_dækket():
    m = _manifest()
    out = pct.final_manifest(pct.ContinuityTail(manifest=m), "teksten blev beskåret væk")
    assert out.included is False and out.covered == frozenset()


def test_et_manifest_uden_tekst_er_altid_inkluderet():
    quiet = WakeupManifest(manifest_id="m2", session_id="s1", binding=("", "", "", ""), text=None,
                           last_id=0, scanned_to=5)
    assert pct.final_manifest(pct.ContinuityTail(manifest=quiet), "hvad som helst").included is True
