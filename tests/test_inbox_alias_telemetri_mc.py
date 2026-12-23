"""Alias-telemetrien set fra Mission Control: ægte tidsserie, ægte cross-proces-publicering (central_xproc/shared_cache), genstart og
korrekt aggregering på tværs af processer."""
from __future__ import annotations

import pytest

from core.runtime import db_inbox_alias as al
from core.services import central_timeseries as ts
from core.services import central_xproc as xp
from core.services import inbox_identity as ident

NERVE = "inbox:alias_identitet"
KAN, LEG = "cec46ec0-kanonisk", "1246415163-legacy"


@pytest.fixture
def mc(isolated_runtime, monkeypatch):
    monkeypatch.setattr(ident, "resolve_canonical_identity", lambda t: KAN if str(t) in (KAN, LEG) else None)
    monkeypatch.setattr(ident, "canonical_identity_aliases", lambda k: (KAN, LEG) if str(k) == KAN else (str(k),))
    monkeypatch.setattr(al, "aktiv", lambda: True)
    ident.ryd_cache()
    ts._reset_for_tests()
    al.ryd_til_test()
    yield monkeypatch
    ts._reset_for_tests()
    al.ryd_til_test()
    ident.ryd_cache()


def _som_proces(mc, rolle):
    """Skift til en ny «proces»: friske tællere og en tom in-memory tidsserie; shared_cache/kv er det fælles."""
    mc.setenv("JARVIS_ENABLE_RUNTIME_SERVICES", "0" if rolle == "api" else "1")
    ts._reset_for_tests()
    al.ryd_til_test()


def _koer(antal_kendt, antal_ukendt):
    for _ in range(antal_kendt):
        al.kandidater(KAN)
    for _ in range(antal_ukendt):
        al.kandidater("ukendt")
    al.flush_telemetri(tvungen=True)


def test_samplen_ses_i_mission_controls_merged_tidsserie(mc):
    _som_proces(mc, "api")
    _koer(3, 1)
    xp._publish_now()
    merged = xp.merged_timeseries()
    assert NERVE in merged and set(merged[NERVE]) == {"api"}
    meta = merged[NERVE]["api"]["meta"]
    assert (meta["resolver_kald"], meta["ukendt_ejer"], meta["kum_resolver_kald"]) == (4, 1, 4)
    assert {"alias_brugt", "tvetydig", "ukendt_ejer", "skrevet_kanonisk", "afvist_identitet", "resolver_p50_ms", "resolver_p95_ms",
            "resolver_p99_ms"} <= set(meta)


def test_to_processer_aggregeres_pr_proces_og_summeres_korrekt(mc):
    _som_proces(mc, "api")
    _koer(5, 2)
    xp._publish_now()
    _som_proces(mc, "runtime")
    _koer(7, 0)
    xp._publish_now()
    merged = xp.merged_timeseries()[NERVE]                            # læst som «runtime»: egen in-memory + api fra shared_cache
    assert set(merged) == {"api", "runtime"}
    per_proces = {r: merged[r]["meta"]["kum_resolver_kald"] for r in merged}
    assert per_proces == {"api": 7, "runtime": 7}
    assert sum(merged[r]["meta"]["kum_ukendt_ejer"] for r in merged) == 2          # kun api havde ukendte
    assert sum(merged[r]["meta"]["kum_resolver_kald"] for r in merged) == 14       # korrekt total på tværs af processer


def test_vinduesdeltaer_summerer_til_de_kumulative_totaler_i_en_proces(mc):
    _som_proces(mc, "api")
    _koer(3, 0)
    _koer(0, 2)
    _koer(4, 1)
    samples = ts.recent("inbox", "alias_identitet")
    assert sum(s.meta["resolver_kald"] for s in samples) == samples[-1].meta["kum_resolver_kald"] == 10
    assert sum(s.meta["ukendt_ejer"] for s in samples) == samples[-1].meta["kum_ukendt_ejer"] == 3


def test_genstart_nulstiller_taellerne_men_den_durable_serie_overlever(mc):
    _som_proces(mc, "api")
    _koer(6, 0)
    assert ts.persist_snapshot()["status"] == "ok"
    foer = ts.recent("inbox", "alias_identitet")[-1].meta["kum_resolver_kald"]
    # genstart: ny proces (tom hukommelse, nye tællere) → genindlæs den durable serie
    _som_proces(mc, "api")
    assert ts.recent("inbox", "alias_identitet") == []
    ts._load_durable()
    gendannet = ts.recent("inbox", "alias_identitet")
    assert len(gendannet) == 1 and gendannet[-1].meta["kum_resolver_kald"] == foer == 6      # historikken overlevede
    _koer(2, 0)
    efter = ts.recent("inbox", "alias_identitet")
    assert efter[-1].meta["kum_resolver_kald"] == 2 < foer             # total faldt = genstart (en læser tæller det som reset, ikke tab)
    assert sum(s.meta["resolver_kald"] for s in efter) == 8            # deltaerne bevarer den fulde historik på tværs af genstarten


def test_stille_proces_publicerer_ingen_alias_nerve(mc):
    _som_proces(mc, "api")
    xp._publish_now()
    assert NERVE not in xp.merged_timeseries()


def test_mission_control_ruten_leverer_nerven_til_ejeren_og_afviser_andre(mc):
    import asyncio

    from fastapi import HTTPException

    from apps.api.jarvis_api.routes import central as route
    from core.identity import workspace_context as wc
    _som_proces(mc, "api")
    _koer(2, 0)
    tok = wc.set_context(workspace_name="x", user_id="o", role="owner", channel="jarvisx-electron", session_id="")
    try:
        svar = asyncio.run(route.central_timeseries_merged())
        assert svar["series"][NERVE]["api"]["meta"]["kum_resolver_kald"] == 2
    finally:
        wc.reset_context(tok)
    tok = wc.set_context(workspace_name="x", user_id="m", role="member", channel="webchat", session_id="")
    try:
        with pytest.raises(HTTPException):
            asyncio.run(route.central_timeseries_merged())
    finally:
        wc.reset_context(tok)
