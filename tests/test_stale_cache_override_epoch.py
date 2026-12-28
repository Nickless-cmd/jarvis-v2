"""Override-EPOKE i noeglen og i publicerings-bindingen (ChatGPT, PR 62, 28/12-2026).

ChatGPT: «override fra inaktiv til aktiv og tilbage under én forsinket refresh, da en
boolesk værdi kan ende uændret». Et boolean kan ikke skelne grant → revoke → grant: begge
ender «aktiv», men det er to forskellige autoriteter, og indhold bygget i vinduet
mellem dem (hvor privat data var tilladt) maa ikke publiceres under den foerstes noegle.
Noeglen og fingeraftrykket bruger derfor override-EPOKEN (granted_at), som er stabil
ved fornyelse (touch) men ny ved hver ny grant.
"""
from __future__ import annotations

from core.identity.workspace_context import override_epoch, reset_context, set_context
from core.services import override_store
from core.services import prompt_section_stale_cache as sc

M = "1313522677369143429"
SID = "sess-epoch"


def _ctx(role: str = "member", sid: str = SID):
    return set_context(workspace_name="w", user_id=M, role=role, session_id=sid)


def test_epoke_er_none_uden_override_og_et_tal_med(isolated_runtime) -> None:
    tok = _ctx()
    try:
        assert override_epoch() is None
        override_store.grant(SID)
        assert isinstance(override_epoch(), float)
        override_store.revoke(SID)
        assert override_epoch() is None
    finally:
        reset_context(tok)
        override_store.revoke(SID)


def test_epoke_er_stabil_ved_fornyelse_men_ny_ved_ny_grant(isolated_runtime) -> None:
    tok = _ctx()
    try:
        override_store.grant(SID)
        e1 = override_epoch()
        assert override_store.touch(SID)               # aktivitet fornyer vinduet
        assert override_epoch() == e1                  # samme epoke → cache-hit bevares
        override_store.revoke(SID)
        override_store.grant(SID)                      # NY grant
        assert override_epoch() != e1
    finally:
        reset_context(tok)
        override_store.revoke(SID)


def test_native_ejer_er_ikke_en_override(isolated_runtime) -> None:
    tok = _ctx(role="owner")
    try:
        override_store.grant(SID)                      # selv med en post i store
        assert override_epoch() is None                # owner er ikke override-elevet
    finally:
        reset_context(tok)
        override_store.revoke(SID)


def test_override_fra_til_fra_midt_i_et_build_publiceres_ikke(isolated_runtime) -> None:
    """grant → (build: revoke, grant) → samme boolean, ny epoke: skal IKKE publiceres."""
    sc.clear()
    override_store.grant(SID)
    tok = _ctx()
    try:
        noegle = sc.context_key("privat-sektion", session_id=SID)

        def bygger() -> str:
            override_store.revoke(SID)
            override_store.grant(SID)                  # tilbage til «aktiv» — ny epoke
            return "PRIVAT-INDHOLD"

        assert sc.get_or_refresh(noegle, bygger) == "PRIVAT-INDHOLD"
        # Samme boolean, men en ny autoritet: noeglen er en anden, og intet er publiceret.
        ny_noegle = sc.context_key("privat-sektion", session_id=SID)
        assert ny_noegle != noegle
        assert sc.get_or_refresh(ny_noegle, lambda: "TOM") == "TOM"
        assert sc.get_or_refresh(noegle, lambda: "TOM2") == "TOM2"   # gamle noegle: ikke publiceret
    finally:
        reset_context(tok)
        override_store.revoke(SID)
        sc.clear()


def test_asynkron_refresh_override_fra_til_fra_publiceres_ikke(isolated_runtime) -> None:
    sc.clear()
    override_store.grant(SID)
    tok = _ctx()
    try:
        noegle = sc.context_key("sektion", session_id=SID)
        sc._store(noegle, "GAMMEL", stored_at=0.0)
        senere: list = []

        def bygger() -> str:
            override_store.revoke(SID)
            override_store.grant(SID)                  # inaktiv → aktiv under refresh
            return "NYT-PRIVAT"

        assert sc.get_or_refresh(noegle, bygger, now=100.0, spawn=senere.append) == "GAMMEL"
        senere[0]()
        assert sc.get_or_refresh(noegle, lambda: "X", now=101.0) == "GAMMEL"   # ikke NYT-PRIVAT
    finally:
        reset_context(tok)
        override_store.revoke(SID)
        sc.clear()


def test_ulaeselig_override_store_giver_ingen_epoke_og_logges(
    isolated_runtime, monkeypatch, caplog
) -> None:
    """En fejl i store maa ikke vaere tavs (hook verify-silent-except): ingen epoke,
    men en warning med traceback, saa «ingen override» kan skelnes fra «kunne ikke laese»."""
    def _boom(_sid, **_kw):
        raise RuntimeError("store utilgaengelig")

    monkeypatch.setattr(override_store, "epoch", _boom)
    tok = _ctx()
    try:
        with caplog.at_level("WARNING", logger="core.identity.workspace_context"):
            assert override_epoch() is None
    finally:
        reset_context(tok)
    assert any("override_epoch" in r.getMessage() and r.exc_info for r in caplog.records)
