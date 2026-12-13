from core.services import tool_router_runtime as trr


def test_compute_threshold_adjustment_high_load_more_increases():
    new_t = trr._adjust_threshold(current=0.55, load_more_rate_7d=0.20)
    assert new_t > 0.55


def test_compute_threshold_adjustment_low_load_more_decreases():
    new_t = trr._adjust_threshold(current=0.55, load_more_rate_7d=0.02)
    assert new_t < 0.55


def test_threshold_bounded_high():
    assert trr._adjust_threshold(current=0.85, load_more_rate_7d=0.50) <= 0.85


def test_threshold_bounded_low():
    assert trr._adjust_threshold(current=0.30, load_more_rate_7d=0.0) >= 0.30


def test_threshold_unchanged_in_neutral_band():
    assert trr._adjust_threshold(current=0.55, load_more_rate_7d=0.10) == 0.55


def test_run_once_returns_summary(monkeypatch):
    monkeypatch.setattr("core.services.tool_embeddings.warmup_all", lambda: 42)
    monkeypatch.setattr(trr, "_read_load_more_rate", lambda: 0.07)
    out = trr.run_once()
    assert out.get("embeddings_warmed") == 42
    assert "threshold_proposed" in out
    assert "started_at" in out
    assert "finished_at" in out


# ── Tærsklen må ikke kobles til load-more-raten uden en målt retning ────────
# Målt 13/12-2026 mod 4.545 beslutninger og 613 load_more-hændelser (14 d):
#
#   kerne-only-runs havde 7,1 % load_more · fuldt-sæt-runs 10,4 %
#   → den antagede årsagskæde (kerne-only ⇒ mere load_more) findes ikke.
#
# Og reglen ratchet'er forbi det, der kan passere: ved de faktiske 7d-rater og
# 6-timers kadence gik tærsklen 0,38 → 0,68 på 14 dage. Max confidence i data
# er 0,588, så enhver tærskel over 0,59 giver 100 % kerne-only.
# Analysen ligger i docs/architecture/router-taerskel-loadmore-analyse.md.
#
# Disse to tests er KARAKTERISERINGER af den kendte fare — ikke ønsket adfærd.
# Ændres klemmen eller anvendelsen, skal analysen opdateres med vilje.


def test_ratchet_kan_overstige_den_opnaaelige_confidence():
    from core.services.tool_router import _CONFIDENCE_CEILING

    t = 0.38
    for _ in range(6):  # seks kørsler = 36 timer ved 6-timers kadence
        t = trr._adjust_threshold(current=t, load_more_rate_7d=0.20)

    assert t > _CONFIDENCE_CEILING, (
        f"tærskel {t:.2f} overstiger loftet {_CONFIDENCE_CEILING:.2f} — "
        "så kan intet værktøjssæt passere. Er klemmen ændret, opdatér "
        "docs/architecture/router-taerskel-loadmore-analyse.md."
    )


def test_daemonen_foreslaar_men_anvender_ikke_taersklen(monkeypatch):
    """Forslaget må ikke skrives til settings uden en målt retning."""
    from core.runtime.settings import RuntimeSettings

    monkeypatch.setattr("core.services.tool_embeddings.warmup_all", lambda: 1)
    monkeypatch.setattr(trr, "_read_load_more_rate", lambda: 0.30)  # ville give +0.05

    foer = RuntimeSettings().tool_router_threshold
    out = trr.run_once()
    efter = RuntimeSettings().tool_router_threshold

    assert out["threshold_proposed"] > out["threshold_current"]
    assert efter == foer, "run_once må ikke anvende tærsklen — kun foreslå den"
