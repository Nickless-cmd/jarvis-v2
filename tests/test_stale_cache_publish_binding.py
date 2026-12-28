"""Stale-cachen maa ikke PUBLICERE indhold bygget under en anden autoritet end noeglen.

ChatGPTs review af PR 61 (28/12-2026): get_or_refresh bygger (asynkront) og gemmer under
den ORIGINALE noegle bagefter. Aendres override/identitet mens builderen koerer — fx
override udloeber — blev indhold bygget under en anden autoritet publiceret under en
noegle der siger «override». «Reautorisér ved laesning» er ikke nok; autoriteten skal
bindes ogsaa ved publicering.
"""
from __future__ import annotations

from core.identity.workspace_context import reset_context, set_context
from core.services import override_store
from core.services import prompt_section_stale_cache as sc

M = "1313522677369143429"
SID = "sess-publish"


def _ctx():
    return set_context(workspace_name="w", user_id=M, role="member", session_id=SID)


def test_indhold_bygget_efter_override_udloeb_publiceres_ikke_under_override_noeglen(
    isolated_runtime,
) -> None:
    sc.clear()
    override_store.grant(SID)
    tok = _ctx()
    try:
        noegle = sc.context_key("privat-sektion", session_id=SID)

        def bygger_og_override_udloeber() -> str:
            override_store.revoke(SID)          # override udloeber MIDT i buildet
            return "PRIVAT-INDHOLD"

        assert sc.get_or_refresh(noegle, bygger_og_override_udloeber) == "PRIVAT-INDHOLD"

        # Override gives igen: en NY grant har en ny epoke, saa noeglen er en anden
        # (et boolean ville give samme noegle). Intet maa vaere publiceret under nogen af dem.
        override_store.grant(SID)
        ny_noegle = sc.context_key("privat-sektion", session_id=SID)
        assert ny_noegle != noegle
        assert sc.get_or_refresh(ny_noegle, lambda: "TOM") == "TOM"
        assert sc.get_or_refresh(noegle, lambda: "TOM2") == "TOM2"
    finally:
        reset_context(tok)
        override_store.revoke(SID)
        sc.clear()


def test_uforandret_autoritet_publiceres_som_foer(isolated_runtime) -> None:
    sc.clear()
    tok = _ctx()
    try:
        noegle = sc.context_key("sektion", session_id=SID)
        assert sc.get_or_refresh(noegle, lambda: "FOERSTE") == "FOERSTE"
        assert sc.get_or_refresh(noegle, lambda: "ANDET") == "FOERSTE"   # varm, frisk
    finally:
        reset_context(tok)
        sc.clear()


def test_asynkron_refresh_publicerer_ikke_efter_override_skifte(isolated_runtime) -> None:
    """Stale-hit med forsinket refresh: gammel vaerdi serveres straks, refresh bygger
    bagefter — og override aendres inden builderen er faerdig."""
    sc.clear()
    override_store.grant(SID)
    tok = _ctx()
    try:
        noegle = sc.context_key("sektion", session_id=SID)
        sc._store(noegle, "GAMMEL", stored_at=0.0)     # gammel, men inden for stale-TTL
        senere: list = []

        def bygger() -> str:
            override_store.revoke(SID)                 # autoriteten skifter under refresh
            return "NYT-PRIVAT"

        # now=100 s: forbi FRESH (30 s), inden for STALE (300 s) → stale-hit + refresh
        assert sc.get_or_refresh(noegle, bygger, now=100.0, spawn=senere.append) == "GAMMEL"
        senere[0]()                                    # refresh koerer nu, efter skiftet
        override_store.grant(SID)
        # Det byggede maa ikke vaere publiceret: den gamle post staar, ikke NYT-PRIVAT.
        assert sc.get_or_refresh(noegle, lambda: "X", now=101.0) == "GAMMEL"
    finally:
        reset_context(tok)
        override_store.revoke(SID)
        sc.clear()


def test_asynkron_refresh_publicerer_naar_autoriteten_er_uaendret(isolated_runtime) -> None:
    sc.clear()
    tok = _ctx()
    try:
        noegle = sc.context_key("sektion", session_id=SID)
        sc._store(noegle, "GAMMEL", stored_at=0.0)
        senere: list = []
        assert sc.get_or_refresh(noegle, lambda: "NYT", now=100.0, spawn=senere.append) == "GAMMEL"
        senere[0]()
        assert sc.get_or_refresh(noegle, lambda: "X", now=101.0) == "NYT"   # positiv kontrol
    finally:
        reset_context(tok)
        sc.clear()
