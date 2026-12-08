"""MN-004: reasoning-kontinuitet er en tilstand der kan aflæses.

Krav (Bjoern 8/12-2026, skaerpet 9/12-2026): kontinuitet skal ikke vaere en
antagelse, og tilstanden skal vaere VEDVARENDE og bundet til faktisk
provenance — ikke til om feltet tilfaeldigt er tomt.

To konkrete fejl i den foerste version laases her, saa de ikke kan komme
tilbage:

1. En placeholder indsat i ét gennemloeb blev i det naeste laest som aegte
   reasoning. Tabet forsvandt ved replay.
2. ``mark_translated`` skrev en markering som ``ensure_continuity`` ikke
   laeste. En oversat tur blev ``preserved``.
"""

from __future__ import annotations

from core.services import reasoning_continuity as rc


def _assistant(content: str = "svar", reasoning: str = "", **extra) -> dict:
    m: dict = {"role": "assistant", "content": content}
    if reasoning:
        m["reasoning_content"] = reasoning
    m.update(extra)
    return m


def test_bevaret_naar_turen_har_sit_eget_reasoning():
    msgs = [_assistant(reasoning="jeg taenkte mig om"), {"role": "user", "content": "ok"}]
    out, report = rc.ensure_continuity(msgs, model="deepseek-v4-pro")
    assert report.state == rc.PRESERVED
    assert report.complete is True
    assert out[0]["reasoning_content"] == "jeg taenkte mig om"
    assert out[0][rc.PROVENANCE_KEY] == rc.PRESERVED


def test_tabt_naar_turen_mangler_reasoning():
    msgs = [_assistant(), {"role": "user", "content": "ok"}]
    out, report = rc.ensure_continuity(msgs, model="deepseek-v4-pro")
    assert report.state == rc.LOST
    assert report.complete is False
    assert report.lost == 1
    assert report.lost_turns == [0]
    # Feltet SKAL udfyldes, ellers afviser API'et requesten med 400.
    assert out[0]["reasoning_content"] == rc.MISSING_PLACEHOLDER
    assert out[0][rc.PROVENANCE_KEY] == rc.LOST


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
    # Oversat og tabt faar HVER sin streng, saa tilstanden kan laeses tilbage
    # fra beskeden selv efter en DB-tur.
    assert out[0]["reasoning_content"] == rc.TRANSLATED_PLACEHOLDER
    assert out[0][rc.PROVENANCE_KEY] == rc.TRANSLATED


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
    assert rc.PROVENANCE_KEY not in msgs[0]


def test_mark_translated_saetter_kun_assistant():
    msgs = [_assistant(), {"role": "user", "content": "ok"}]
    out = rc.mark_translated(msgs)
    assert out[0]["reasoning_translated"] is True
    assert out[0][rc.PROVENANCE_KEY] == rc.TRANSLATED
    assert "reasoning_translated" not in out[1]


def test_rapport_kan_serialiseres():
    _, report = rc.ensure_continuity([_assistant()], model="deepseek-v4-pro")
    d = report.as_dict()
    assert d["state"] == rc.LOST
    assert d["complete"] is False
    assert d["lost_turns"] == [0]
    assert d["conflicts"] == []


# ── de to fejl Bjoern fandt i 71f3786d5 ──────────────────────────────────


def test_placeholder_bliver_ikke_bevaret_ved_replay():
    """FEJL 1: en indsat placeholder maa ikke blive 'bevaret' naeste gang."""
    msgs = [_assistant()]  # ingen reasoning -> faar placeholder + provenance=lost
    foerste, r1 = rc.ensure_continuity(msgs, model="deepseek-v4-pro")
    assert r1.state == rc.LOST

    # Samme liste gennem endnu et gennemloeb (replay / retry / formattering).
    andet, r2 = rc.ensure_continuity(foerste, model="deepseek-v4-pro")
    assert r2.state == rc.LOST, "tabet forsvandt ved replay"
    assert r2.lost == 1
    assert r2.preserved == 0
    assert andet[0][rc.PROVENANCE_KEY] == rc.LOST


def test_placeholder_uden_markering_er_et_tab():
    """En kendt placeholder er kompatibilitets-fyld, ikke reasoning."""
    msgs = [_assistant(reasoning=rc.MISSING_PLACEHOLDER)]
    _, report = rc.ensure_continuity(msgs, model="deepseek-v4-pro")
    assert report.state == rc.LOST
    assert report.preserved == 0


def test_legacy_placeholder_er_et_tab():
    msgs = [_assistant(reasoning=rc.LEGACY_PLACEHOLDER)]
    _, report = rc.ensure_continuity(msgs, model="deepseek-v4-pro")
    assert report.state == rc.LOST


def test_mark_translated_laeses_af_ensure_continuity():
    """FEJL 2: markeringen skal faktisk laeses — ikke kun skrives."""
    msgs = [_assistant(reasoning="taenkning fra en anden provider")]
    markeret = rc.mark_translated(msgs)
    _, report = rc.ensure_continuity(markeret, model="deepseek-v4-pro")
    assert report.state == rc.TRANSLATED
    assert report.preserved == 0


def test_mark_translated_nedgraderer_ikke_bevaret_tur():
    """En turs eget spor er stadig dens eget — ogsa i en oversat liste."""
    msgs = [_assistant(reasoning="mit eget spor", reasoning_provenance=rc.PRESERVED)]
    markeret = rc.mark_translated(msgs)
    assert markeret[0][rc.PROVENANCE_KEY] == rc.PRESERVED


def test_provenance_overlever_genopbygget_liste():
    """Transcript-byggeren laver en frisk dict — markeringen skal baeres over."""
    kilde = [
        {"role": "assistant", "content": "a", "created_at": "t1",
         rc.PROVENANCE_KEY: rc.LOST},
        {"role": "assistant", "content": "b", "created_at": "t2",
         rc.PROVENANCE_KEY: rc.PRESERVED},
    ]
    genopbygget = [
        {"role": "assistant", "content": "a", "created_at": "t1"},
        {"role": "assistant", "content": "b", "created_at": "t2"},
    ]
    baaret = rc.carry_provenance(kilde, genopbygget)
    assert baaret[0][rc.PROVENANCE_KEY] == rc.LOST
    assert baaret[1][rc.PROVENANCE_KEY] == rc.PRESERVED
    # Og den genopbyggede liste klassificeres nu korrekt.
    _, report = rc.ensure_continuity(baaret, model="deepseek-v4-pro")
    assert report.lost == 1
    assert report.preserved == 1


def test_genopbygning_uden_par_giver_ingen_gaettet_markering():
    genopbygget = [{"role": "assistant", "content": "x", "created_at": "ukendt"}]
    baaret = rc.carry_provenance([], genopbygget)
    assert rc.PROVENANCE_KEY not in baaret[0]


def test_signatur_og_tool_calls_bevares_uaendret():
    """Providerens eget spor maa ikke transformeres."""
    msgs = [_assistant(
        reasoning="mit spor",
        signature="sig-abc",
        tool_calls=[{"id": "call_1", "type": "function"}],
    )]
    out, _ = rc.ensure_continuity(msgs, model="deepseek-v4-pro")
    assert out[0]["reasoning_content"] == "mit spor"
    assert out[0]["signature"] == "sig-abc"
    assert out[0]["tool_calls"] == [{"id": "call_1", "type": "function"}]


def test_konflikt_mellem_markering_og_indhold_rapporteres():
    """Markeringen vinder — men uenigheden skal kunne ses."""
    msgs = [_assistant(reasoning="aegte spor", reasoning_provenance=rc.LOST)]
    out, report = rc.ensure_continuity(msgs, model="deepseek-v4-pro")
    assert report.state == rc.LOST
    assert report.conflicts == [0]
    # Det aegte spor overskrives ikke af en placeholder.
    assert out[0]["reasoning_content"] == "aegte spor"


def test_oversat_liste_roerer_ikke_eksplicit_bevaret_tur():
    msgs = [
        _assistant(reasoning="mit spor", reasoning_provenance=rc.PRESERVED),
        _assistant(),
    ]
    out, report = rc.ensure_continuity(msgs, model="deepseek-v4-pro", translated=True)
    assert out[0][rc.PROVENANCE_KEY] == rc.PRESERVED
    assert out[1][rc.PROVENANCE_KEY] == rc.TRANSLATED
    assert report.preserved == 1
    assert report.translated == 1


# ── tilstanden skal overleve at provenance-feltet ikke gemmes ────────────────


def test_oversat_tilstand_overlever_db_tur():
    """Kun reasoning_content overlever lagringen — teksten ER markeringen."""
    msgs = [_assistant()]
    out, _ = rc.ensure_continuity(msgs, model="deepseek-v4-pro", translated=True)
    fra_db = [{
        "role": "assistant",
        "content": "svar",
        "reasoning_content": out[0]["reasoning_content"],
    }]
    assert rc.PROVENANCE_KEY not in fra_db[0]
    _, report = rc.ensure_continuity(fra_db, model="deepseek-v4-pro")
    assert report.state == rc.TRANSLATED
    assert report.preserved == 0


def test_tabt_tilstand_overlever_db_tur():
    msgs = [_assistant()]
    out, _ = rc.ensure_continuity(msgs, model="deepseek-v4-pro")
    fra_db = [{
        "role": "assistant",
        "content": "svar",
        "reasoning_content": out[0]["reasoning_content"],
    }]
    _, report = rc.ensure_continuity(fra_db, model="deepseek-v4-pro")
    assert report.state == rc.LOST
    assert report.preserved == 0


def test_ollama_thinking_felt_taelles_som_bevaret():
    """Ollama baerer sporet i ``thinking`` — ikke i ``reasoning_content``."""
    msgs = [{"role": "assistant", "content": "svar", "thinking": "mit spor"}]
    _, report = rc.ensure_continuity(msgs, model="deepseek-v4-pro")
    assert report.state == rc.PRESERVED
    assert report.lost == 0
