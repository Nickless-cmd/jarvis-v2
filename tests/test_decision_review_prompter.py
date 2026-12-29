"""Anmelderen skal kunne se ALLE aktive direktiver — ikke de første 20.

Målt 7/9-2026: der var **45 aktive** behavioral_decisions, og
`list_active_decisions(limit=20)` gjorde de sidste 25 usynlige.

Sorteringen er `priority DESC, updated_at DESC`, så afskæringen **flytter
sig**: et opdateret direktiv rykker op og skubber et andet ud, uden at nogen
kan se hvilke der faldt ud af syne.

Hvad der lå i halen:

    #25  adherence 0,125  "Brug curiosity-værktøjerne aktivt"   ← 933 brud
    #32  adherence 0,025  "tjek mails ved ny session"           ← dårligst af alle
    #33  adherence None   "Spørg altid: har du lavet andre ændringer siden?"

Systemets to dårligst efterlevede direktiver kunne hverken genmåles,
eskaleres eller pensioneres. Og efter de første 20 var anmeldt, sprang
24-timers-porten dem over — så de følgende tik anmeldte ingenting.
"""

from __future__ import annotations


def test_anmelderen_henter_alle_aktive(monkeypatch):
    """Selve fejlen: grænsen skal dække mere end de 45 der fandtes."""
    from core.services import decision_review_prompter as P

    set_limit: list[int] = []
    monkeypatch.setattr(
        "core.services.behavioral_decisions.list_active_decisions",
        lambda *, limit: set_limit.append(limit) or [],
    )
    P.review_pending_decisions()
    assert set_limit and set_limit[0] >= 100, (
        "anmelderen henter kun %s aktive — halen bliver usynlig igen" % set_limit
    )


def test_loftet_pr_tik_er_uroert():
    """`_MAX_REVIEW_PER_TICK` er bremsen på LLM-belastning, ikke på synlighed.

    De to blev blandet sammen: fordi listen var afkortet til 20, så det ud som
    om loftet virkede. Loftet skal blive — det er 24-timers-porten der skal
    rotere gennem hele listen.
    """
    from core.services.decision_review_daemon import _MAX_REVIEW_PER_TICK

    assert 1 <= _MAX_REVIEW_PER_TICK <= 10


def test_graensen_er_et_TAL_ikke_uendelig():
    """_db_list kræver en grænse, og en uendelig ville bare flytte problemet
    til den dag nogen har 10.000 direktiver."""
    from core.services.decision_review_prompter import _ALL_ACTIVE

    assert isinstance(_ALL_ACTIVE, int) and _ALL_ACTIVE >= 100


# ---------------------------------------------------------------------------
# Dommen skal navngive sin kanal (26/9-2026)
# ---------------------------------------------------------------------------


def test_dommeren_svarer_med_kanal_og_kan_sige_unknown():
    """Uden kanalen i svaret kan porten ikke vide hvad dommen hviler på."""
    from core.services import decision_review_prompter as P

    assert P._parse_review(
        "VERDICT: unknown\nCHANNEL: none\nREASONING: kanalen findes ikke"
    ) == ("unknown", "none", "kanalen findes ikke")
    assert P._parse_review(
        "VERDICT: broken\nCHANNEL: signals\nREASONING: fyrede, greb den ikke"
    ) == ("broken", "signals", "fyrede, greb den ikke")
    assert P._parse_review(
        "VERDICT: kept\nCHANNEL: words\nREASONING: skrev det højt"
    ) == ("kept", "words", "skrev det højt")


def test_gamle_to_linjers_svar_taales_stadig():
    """Ældre modelsvar har ingen CHANNEL-linje — de må ikke kaste."""
    from core.services import decision_review_prompter as P

    assert P._parse_review("VERDICT: kept\nREASONING: gjorde det") == (
        "kept", "", "gjorde det")


def test_prompten_naevner_kanalerne_og_tillader_unknown():
    """Reglen «tavshed i et tomt regnskab er ikke et brud» skal stå i prompten —
    ellers dømmer modellen på et hul i instrumentet som om det var et brud."""
    from core.services import decision_review_prompter as P

    p = P._build_review_prompt(
        {"directive": "sig uroen højt", "reason": "fordi den tynger"},
        {"summary": "…", "window_hours": 24,
         "channels": {"tools": True, "words": True, "inner": False}},
    )
    assert "CHANNEL:" in p
    assert "unknown" in p
    assert "words" in p, "kanalerne med data skal nævnes i prompten"


def test_review_requires_observed_trigger_before_scoring():
    from core.services import decision_review_prompter as P

    prompt = P._build_review_prompt(
        {"directive": "Citér ved rettelse", "rationale": "Læs først", "trigger_cue": "Bjørn retter mig"},
        {"summary": "Beskeder observeret", "window_hours": 24, "channels": {"messages": True}},
    )
    assert "Læs først" in prompt
    assert "Bjørn retter mig" in prompt
    assert "ingen relevant anledning" in prompt


def test_prompten_kender_messages_kanalen():
    """`messages` skal kunne vælges som CHANNEL — ellers kan en dom om at
    citere nogen ikke navngive den kanal den hviler på, og porten tvinger den
    til `unknown` selv når beviset står lige foran den (målt 26/9-2026)."""
    from core.services import decision_review_prompter as P

    p = P._build_review_prompt(
        {"directive": "citér hans ord", "reason": "fordi han rettede mig"},
        {"summary": "…", "window_hours": 24,
         "channels": {"tools": True, "messages": True}},
    )
    assert "messages" in p, "kanalen findes i regnskabet men ikke i dommerens valg"
    assert P._parse_review(
        "VERDICT: kept\nCHANNEL: messages\nREASONING: citerede hans besked"
    ) == ("kept", "messages", "citerede hans besked")


# ---------------------------------------------------------------------------
# Nedre grænse ved oprettelsen (29/12-2026)
# ---------------------------------------------------------------------------

def test_vinduet_starter_ved_beslutningens_oprettelse():
    """Målt 29/12-2026: dec_3266ea0f49e6 blev oprettet 14:42:04 og reviewet
    14:50:04 med et 24-timers vindue — 10.487 kald og 65 commits fra FØR
    forpligtelsen blev brugt som bevis for at den blev holdt."""
    from datetime import UTC, datetime, timedelta

    from core.services import decision_review_prompter as P

    now = datetime.now(UTC)
    created = now - timedelta(hours=3)
    d = {"created_at": created.isoformat()}
    assert P._vindue_start(d, now) == created


def test_vinduet_kan_ikke_gaa_foran_en_revision():
    from datetime import UTC, datetime, timedelta

    from core.services import decision_review_prompter as P

    now = datetime.now(UTC)
    created = now - timedelta(hours=40)
    revised = now - timedelta(hours=3)
    d = {"created_at": created.isoformat(),
         "directive_revised_at": revised.isoformat()}
    assert P._vindue_start(d, now) == revised


def test_ung_beslutning_uden_review_bliver_ikke_doemt(monkeypatch):
    """8 minutter er ikke en vurderbar periode."""
    from datetime import UTC, datetime, timedelta
    from unittest import mock

    import core.services.decision_review_prompter as drp

    now = datetime.now(UTC)
    active = [{"decision_id": "d_ung"}]
    full = {"d_ung": {
        "decision_id": "d_ung", "directive": "x",
        "created_at": (now - timedelta(minutes=8)).isoformat(),
    }}
    calls = []

    def fake_llm(*a, **k):
        calls.append(1)
        return "VERDICT: kept\nCHANNEL: tools\nANCHOR: bash×2\nREASONING: x"

    with mock.patch.object(drp, "_dedup_gate_enabled", return_value=True), \
         mock.patch("core.services.behavioral_decisions.list_active_decisions",
                    return_value=active), \
         mock.patch("core.services.behavioral_decisions.get_decision_with_reviews",
                    side_effect=lambda did: full.get(did)), \
         mock.patch("core.services.behavioral_decisions.review_decision",
                    return_value={"decision_id": "x"}), \
         mock.patch("core.services.daemon_llm.quality_daemon_llm_call",
                    side_effect=fake_llm):
        res = drp.review_pending_decisions()
    assert calls == [], "en 8 minutter gammel beslutning er ikke due"
    assert res["reviewed"] == 0


def test_anker_parses_og_sendes_til_porten():
    from core.services import decision_review_prompter as P

    text = ("VERDICT: kept\nCHANNEL: tools\n"
            "ANCHOR: bash×2\nREASONING: kaldte værktøjet i samme tur")
    assert P._parse_anchor(text) == "bash×2"
    assert P._parse_anchor("VERDICT: kept\nREASONING: x") == ""
