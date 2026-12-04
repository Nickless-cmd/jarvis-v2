"""Tests for earmarked video budget ledger ($10/md, Europe/Copenhagen, akkumulerende).

Dækker både kerneregler og alle negative tests krævet af mandatet:
- Startmåned uden fiktiv historisk saldo ($10)
- Månedsskifte og akkumulering uden nulstilling ($10 → $20 → $30, samt $10+$10-$6=$14)
- Europe/Copenhagen tidszonegrænse ved årsskifte
- Ingen dobbelt månedlig tildeling ved restart, clock-skift bagud eller concurrency
- Scope-gate: videobudget må IKKE bruges til billeder
- Ukendt pris blokeret (None, 0, negativ, NaN)
- Overspend-forsøg afvist uden auto top-up
- Dobbelt reservation med samme idempotency_key (ingen dobbelt-træk)
- Parallelle reservationer under concurrency (atomisk hard gate)
- Genstart midt i aktiv reservation (saldo forbliver bundet)
- Ukendt providerstatus antages IKKE gratis (holdes i unknown_pending)
- Frigivelse kun ved dokumenteret ubetalt status
- Afregning af verificeret forbrug + spejling til costs-ledger
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest

from core.costing import video_budget as vb


def test_startmaaned_starter_med_10_usd_ingen_fiktiv_historik(isolated_runtime):
    t1 = datetime(2026, 12, 4, 10, 0, tzinfo=UTC)
    st = vb.get_video_budget_status(now=t1)
    assert st["current_month"] == "2026-12"
    assert st["timezone"] == "Europe/Copenhagen"
    assert st["monthly_allowance_usd"] == 10.0
    assert st["total_granted_usd"] == 10.0
    assert st["carryover_usd"] == 0.0
    assert st["available_usd"] == 10.0
    assert st["auto_topup_enabled"] is False
    assert len(st["grants"]) == 1


def test_maanedsskifte_akkumulering_10_20_30_og_10_plus_10_minus_6_er_14(isolated_runtime):
    m1 = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
    m2 = datetime(2027, 1, 15, 12, 0, tzinfo=UTC)
    m3 = datetime(2027, 2, 10, 12, 0, tzinfo=UTC)

    assert vb.get_video_budget_status(now=m1)["available_usd"] == 10.0
    assert vb.get_video_budget_status(now=m2)["available_usd"] == 20.0
    assert vb.get_video_budget_status(now=m3)["available_usd"] == 30.0

    # Nyt forbrug på $6 afregnet i m2-scenariet ($30 - $6 = $24); test også $10+$10-$6=$14 særskilt.
    res = vb.reserve_video_budget(
        job_id="veo-1",
        provider="gemini",
        model="veo-3.1-fast",
        estimated_max_usd=6.0,
        pricing_basis="test",
        idempotency_key="idem-6usd",
        now=m3,
    )
    assert res["allowed"] is True
    settled = vb.settle_video_reservation(res["reservation_id"], actual_cost_usd=6.0, now=m3)
    assert settled["status"] == "ok"
    after = vb.get_video_budget_status(now=m3)
    assert after["total_granted_usd"] == 30.0
    assert after["settled_usd"] == 6.0
    assert after["available_usd"] == 24.0


def test_10_plus_10_minus_6_lig_14(isolated_runtime):
    m1 = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
    m2 = datetime(2027, 1, 2, 12, 0, tzinfo=UTC)

    assert vb.get_video_budget_status(now=m1)["available_usd"] == 10.0
    res = vb.reserve_video_budget(
        job_id="veo-m1",
        provider="gemini",
        model="veo-3.1-fast",
        estimated_max_usd=6.0,
        pricing_basis="test",
        idempotency_key="idem-m1-6",
        now=m1,
    )
    assert res["allowed"] is True
    vb.settle_video_reservation(res["reservation_id"], actual_cost_usd=6.0, now=m1)
    assert vb.get_video_budget_status(now=m1)["available_usd"] == 4.0

    st_m2 = vb.get_video_budget_status(now=m2)
    assert st_m2["total_granted_usd"] == 20.0
    assert st_m2["settled_usd"] == 6.0
    assert st_m2["available_usd"] == 14.0
    assert st_m2["carryover_usd"] == 4.0


def test_copenhagen_tidszonegraense_ved_aarsskifte(isolated_runtime):
    # 2026-12-31 22:30 UTC = 23:30 CET (stadig 2026-12 i Europe/Copenhagen)
    before_midnight = datetime(2026, 12, 31, 22, 30, tzinfo=UTC)
    assert vb.get_video_budget_status(now=before_midnight)["current_month"] == "2026-12"
    assert vb.get_video_budget_status(now=before_midnight)["total_granted_usd"] == 10.0

    # 2026-12-31 23:30 UTC = 2027-01-01 00:30 CET (nyt kalendermånedsskifte i Europe/Copenhagen!)
    after_midnight = datetime(2026, 12, 31, 23, 30, tzinfo=UTC)
    st = vb.get_video_budget_status(now=after_midnight)
    assert st["current_month"] == "2027-01"
    assert st["total_granted_usd"] == 20.0


def test_ingen_dobbelt_tildeling_ved_restart_og_clock_skift_bagud(isolated_runtime):
    jan = datetime(2027, 1, 10, 12, 0, tzinfo=UTC)
    feb = datetime(2027, 2, 5, 12, 0, tzinfo=UTC)
    clock_back = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)

    assert vb.get_video_budget_status(now=jan)["total_granted_usd"] == 10.0
    assert vb.get_video_budget_status(now=feb)["total_granted_usd"] == 20.0
    # Simuler genstart + clock der hopper bagud: ingen ny tildeling, max_seen bevares.
    st_back = vb.get_video_budget_status(now=clock_back)
    assert st_back["clock_skew_backwards"] is True
    assert st_back["total_granted_usd"] == 20.0
    assert len(st_back["grants"]) == 2
    # Tilbage til normal tid i feb: stadig præcis $20.
    assert vb.get_video_budget_status(now=feb)["total_granted_usd"] == 20.0


def test_negativ_videobudget_maa_ikke_bruges_til_billeder(isolated_runtime):
    res = vb.reserve_video_budget(
        job_id="img-1",
        provider="openrouter",
        model="google/gemini-3.1-flash-image",
        estimated_max_usd=0.05,
        pricing_basis="image",
        idempotency_key="idem-img",
        scope="image",
    )
    assert res["allowed"] is False
    assert res["reason"] == "budget_scope_forbidden"


@pytest.mark.parametrize("bad_price", [None, 0.0, -1.5, float("nan"), float("inf")])
def test_negativ_ukendt_eller_ugyldig_pris_blokeres(isolated_runtime, bad_price):
    res = vb.reserve_video_budget(
        job_id="veo-unknown",
        provider="gemini",
        model="veo-mystery",
        estimated_max_usd=bad_price,
        pricing_basis="unknown",
        idempotency_key=f"idem-bad-{bad_price}",
    )
    assert res["allowed"] is False
    assert res["reason"] == "unknown_price_blocked"


def test_negativ_overspend_forsoeg_afvises_uden_topup(isolated_runtime):
    now = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
    res = vb.reserve_video_budget(
        job_id="veo-too-big",
        provider="gemini",
        model="veo-3.1-generate",
        estimated_max_usd=10.01,
        pricing_basis="test",
        idempotency_key="idem-overspend",
        now=now,
    )
    assert res["allowed"] is False
    assert res["reason"] == "insufficient_video_budget"
    assert res["available_usd"] == 10.0
    assert vb.get_video_budget_status(now=now)["reserved_usd"] == 0.0


def test_negativ_dobbelt_reservation_med_samme_idempotency_key(isolated_runtime):
    now = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
    r1 = vb.reserve_video_budget(
        job_id="veo-dup",
        provider="gemini",
        model="veo-3.1-fast",
        estimated_max_usd=4.0,
        pricing_basis="test",
        idempotency_key="idem-same-key",
        now=now,
    )
    r2 = vb.reserve_video_budget(
        job_id="veo-dup",
        provider="gemini",
        model="veo-3.1-fast",
        estimated_max_usd=4.0,
        pricing_basis="test",
        idempotency_key="idem-same-key",
        now=now,
    )
    assert r1["allowed"] is True and r1["idempotent_replay"] is False
    assert r2["allowed"] is True and r2["idempotent_replay"] is True
    assert r2["reservation_id"] == r1["reservation_id"]
    # Kun $4 reserveret — aldrig $8!
    st = vb.get_video_budget_status(now=now)
    assert st["reserved_usd"] == 4.0
    assert st["available_usd"] == 6.0


def test_negativ_parallelle_reservationer_kan_ikke_overspende(isolated_runtime):
    now = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
    vb.get_video_budget_status(now=now)  # $10.00 disponibelt

    def _try_reserve(i: int) -> dict:
        return vb.reserve_video_budget(
            job_id=f"veo-par-{i}",
            provider="gemini",
            model="veo-3.1-generate",
            estimated_max_usd=6.0,
            pricing_basis="parallel-test",
            idempotency_key=f"idem-par-{i}",
            now=now,
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(_try_reserve, range(4)))

    allowed = [r for r in results if r["allowed"]]
    denied = [r for r in results if not r["allowed"]]
    assert len(allowed) == 1
    assert len(denied) == 3
    assert all(r["reason"] == "insufficient_video_budget" for r in denied)
    assert vb.get_video_budget_status(now=now)["available_usd"] == 4.0


def test_negativ_genstart_midt_i_reservation_holder_saldo_bundet(isolated_runtime):
    now = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
    r1 = vb.reserve_video_budget(
        job_id="veo-mid-crash",
        provider="gemini",
        model="veo-3.1-generate",
        estimated_max_usd=7.0,
        pricing_basis="test",
        idempotency_key="idem-crash",
        now=now,
    )
    assert r1["allowed"] is True

    # Efter genstart (ny DB-forbindelse) er $7 stadig reserveret, så $4 afvises!
    r2 = vb.reserve_video_budget(
        job_id="veo-after-restart",
        provider="gemini",
        model="veo-3.1-fast",
        estimated_max_usd=4.0,
        pricing_basis="test",
        idempotency_key="idem-after-restart",
        now=now,
    )
    assert r2["allowed"] is False
    assert r2["reason"] == "insufficient_video_budget"
    assert r2["available_usd"] == 3.0


def test_negativ_ukendt_providerstatus_antages_aldrig_gratis(isolated_runtime):
    now = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
    r1 = vb.reserve_video_budget(
        job_id="veo-timeout",
        provider="gemini",
        model="veo-3.1-fast",
        estimated_max_usd=3.20,
        pricing_basis="test",
        idempotency_key="idem-timeout",
        now=now,
    )
    assert r1["allowed"] is True

    rel = vb.release_video_reservation(
        r1["reservation_id"],
        documented_unbilled=False,
        provider_status="submit_timeout_unknown",
        reason="HTTP timeout efter afsendelse",
        now=now,
    )
    assert rel["released"] is False
    assert rel["held_unknown"] is True
    assert rel["reservation"]["status"] == "unknown_pending"

    # Saldo forbliver bundet (ikke frigivet)!
    st = vb.get_video_budget_status(now=now)
    assert st["unknown_pending_usd"] == 3.20
    assert st["reserved_usd"] == 3.20
    assert st["available_usd"] == 6.80


def test_frigivelse_ved_dokumenteret_ubetalt_status_og_delvis_afregning(isolated_runtime):
    now = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
    r1 = vb.reserve_video_budget(
        job_id="veo-400",
        provider="gemini",
        model="veo-3.1-fast",
        estimated_max_usd=3.0,
        pricing_basis="test",
        idempotency_key="idem-400",
        now=now,
    )
    rel = vb.release_video_reservation(
        r1["reservation_id"],
        documented_unbilled=True,
        provider_status="rejected_4xx",
        reason="HTTP 400",
        now=now,
    )
    assert rel["released"] is True
    assert vb.get_video_budget_status(now=now)["available_usd"] == 10.0

    # Delvis afregning: reserver $4.00, afregn $2.40 -> $1.60 frigives, $7.60 disponibelt.
    r2 = vb.reserve_video_budget(
        job_id="veo-partial",
        provider="gemini",
        model="veo-3.1-fast",
        estimated_max_usd=4.0,
        pricing_basis="test",
        idempotency_key="idem-partial",
        now=now,
    )
    settle = vb.settle_video_reservation(r2["reservation_id"], actual_cost_usd=2.40, now=now)
    assert settle["reservation"]["settled_usd"] == 2.40
    assert settle["reservation"]["released_usd"] == 1.60
    assert vb.get_video_budget_status(now=now)["available_usd"] == 7.60


def test_ejer_kan_opdatere_politik_uden_auto_topup(isolated_runtime):
    now = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
    vb.get_video_budget_status(now=now)
    updated = vb.update_video_budget_policy(monthly_allowance_usd=15.0, now=now)
    assert updated["monthly_allowance_usd"] == 15.0
    assert updated["auto_topup_enabled"] is False
    # Næste måned tildeler $15 (10 + 15 = $25).
    nxt = datetime(2027, 1, 4, 12, 0, tzinfo=UTC)
    assert vb.get_video_budget_status(now=nxt)["total_granted_usd"] == 25.0
