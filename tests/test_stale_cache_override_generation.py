"""Override-GENERATION: enhver aendring af autoriteten under et build maa opdages.

Codex (PR 62, 28/12-2026): ved inaktiv → aktiv under bygning → inaktiv inden publicering
endte en kontekstmarkoer fra mellemtilstanden i den oprindelige post. Start og slut er
ens (begge «inaktiv»), saa en sammenligning af to oejebliksbilleder — baade et boolean og
en epoke — ser ingen aendring. Det der er aendret er HISTORIEN. Derfor en per-session
generation i override_store: bumpes af hver grant og revoke (ikke af touch), og
bindingen sammenligner (aktiv, generation) foer og efter buildet.
"""
from __future__ import annotations

from core.identity.workspace_context import override_generation, reset_context, set_context
from core.services import override_store
from core.services import prompt_section_stale_cache as sc

M = "1313522677369143429"
SID = "sess-gen"


def _ctx(role: str = "member", sid: str = SID):
    return set_context(workspace_name="w", user_id=M, role=role, session_id=sid)


def test_generation_bumpes_af_grant_og_revoke_men_ikke_af_fornyelse(isolated_runtime) -> None:
    assert override_store.generation(SID) == 0
    override_store.grant(SID)
    g1 = override_store.generation(SID)
    assert g1 > 0
    assert override_store.touch(SID)                   # aktivitet fornyer vinduet
    assert override_store.generation(SID) == g1        # ... men aendrer ikke historien
    override_store.revoke(SID)
    g2 = override_store.generation(SID)
    assert g2 > g1
    override_store.grant(SID)
    assert override_store.generation(SID) > g2
    override_store.revoke(SID)


def test_generation_er_none_for_native_ejer_og_uden_session(isolated_runtime) -> None:
    tok = _ctx(role="owner")
    try:
        override_store.grant(SID)
        assert override_generation() is None           # owner er ikke override-elevet
    finally:
        reset_context(tok)
        override_store.revoke(SID)
    tok = set_context(workspace_name="w", user_id=M, role="member", session_id="")
    try:
        assert override_generation() is None           # ingen session, ingen override
    finally:
        reset_context(tok)


def test_noeglen_er_stabil_uden_override_og_ved_fornyelse(isolated_runtime) -> None:
    sc.clear()
    tok = _ctx()
    try:
        k0 = sc.context_key("s", session_id=SID)
        assert sc.context_key("s", session_id=SID) == k0
        override_store.grant(SID)
        k1 = sc.context_key("s", session_id=SID)
        assert k1 != k0
        override_store.touch(SID)
        assert sc.context_key("s", session_id=SID) == k1       # cache-hit bevares ved aktivitet
    finally:
        reset_context(tok)
        override_store.revoke(SID)
        sc.clear()


def test_inaktiv_aktiv_inaktiv_midt_i_et_build_publiceres_ikke(isolated_runtime) -> None:
    """Codex' tilfaelde: start og slut er begge «inaktiv»."""
    sc.clear()
    tok = _ctx()
    try:
        noegle = sc.context_key("sektion", session_id=SID)

        def bygger() -> str:
            override_store.grant(SID)                  # mellemtilstand: aktiv
            override_store.revoke(SID)                 # og tilbage til inaktiv
            return "MELLEMTILSTANDS-MARKOER"

        assert sc.get_or_refresh(noegle, bygger) == "MELLEMTILSTANDS-MARKOER"
        # Samme to-tilstands-snapshot (inaktiv) men en ny historik: ingen post under den gamle noegle.
        assert sc.get_or_refresh(noegle, lambda: "FRISK") == "FRISK"
    finally:
        reset_context(tok)
        override_store.revoke(SID)
        sc.clear()


def test_aktiv_inaktiv_aktiv_midt_i_et_build_publiceres_ikke(isolated_runtime) -> None:
    sc.clear()
    override_store.grant(SID)
    tok = _ctx()
    try:
        noegle = sc.context_key("sektion", session_id=SID)

        def bygger() -> str:
            override_store.revoke(SID)
            override_store.grant(SID)
            return "PRIVAT"

        assert sc.get_or_refresh(noegle, bygger) == "PRIVAT"
        assert sc.get_or_refresh(noegle, lambda: "FRISK") == "FRISK"
    finally:
        reset_context(tok)
        override_store.revoke(SID)
        sc.clear()


def test_asynkron_refresh_inaktiv_aktiv_inaktiv_publiceres_ikke(isolated_runtime) -> None:
    sc.clear()
    tok = _ctx()
    try:
        noegle = sc.context_key("sektion", session_id=SID)
        sc._store(noegle, "GAMMEL", stored_at=0.0)
        senere: list = []

        def bygger() -> str:
            override_store.grant(SID)
            override_store.revoke(SID)
            return "NYT-MED-MELLEMTILSTAND"

        assert sc.get_or_refresh(noegle, bygger, now=100.0, spawn=senere.append) == "GAMMEL"
        senere[0]()
        assert sc.get_or_refresh(noegle, lambda: "X", now=101.0) == "GAMMEL"
    finally:
        reset_context(tok)
        override_store.revoke(SID)
        sc.clear()


def test_uaendret_autoritet_publiceres_stadig(isolated_runtime) -> None:
    """Positiv kontrol: uden aendring under buildet gemmes det byggede som foer."""
    sc.clear()
    tok = _ctx()
    try:
        noegle = sc.context_key("sektion", session_id=SID)
        assert sc.get_or_refresh(noegle, lambda: "FOERSTE") == "FOERSTE"
        assert sc.get_or_refresh(noegle, lambda: "ANDET") == "FOERSTE"
    finally:
        reset_context(tok)
        sc.clear()


def test_ulaeselig_override_store_giver_ingen_generation_og_logges(
    isolated_runtime, monkeypatch, caplog
) -> None:
    """En fejl i store maa ikke vaere tavs (hook verify-silent-except)."""
    def _boom(_sid, **_kw):
        raise RuntimeError("store utilgaengelig")

    monkeypatch.setattr(override_store, "generation", _boom)
    tok = _ctx()
    try:
        with caplog.at_level("WARNING", logger="core.identity.workspace_context"):
            assert override_generation() is None
    finally:
        reset_context(tok)
    assert any("override_generation" in r.getMessage() and r.exc_info for r in caplog.records)


def test_korrupt_generation_i_storen_behandles_som_nul_og_logges(
    isolated_runtime, caplog
) -> None:
    """En ikke-taal 'gen' i runtime_state maa ikke forsvinde stille: 0, men en warning."""
    from core.runtime.db import set_runtime_state_value

    set_runtime_state_value(
        override_store._key(SID),
        {"level": "help", "granted_at": 1.0, "expires_at": 0.0, "gen": "ikke-et-tal"},
    )
    with caplog.at_level("WARNING", logger="core.services.override_store"):
        assert override_store.generation(SID) == 0
    assert any("korrupt" in r.getMessage() for r in caplog.records)
