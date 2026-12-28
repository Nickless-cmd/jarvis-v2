"""Override-TILSTAND som ét sammenhaengende oejebliksbillede + gendannelse/genbrug.

Codex (PR 62): «Ikke målt med samtidige skrivere til generationen. Jeg ville holde læsning
og opdatering samlet i én transaktion.» To adskilte laesninger (is_active og generation) kan give et FLAAET par — aktiv fra foer en skrivning, generation fra
efter. override_store.state() / workspace_context.override_state() laeser posten EN gang.

ChatGPT (PR 62): «test at en genbrugt session eller gendannelse ikke genbruger generation 0
mod en aeldre cache».
"""
from __future__ import annotations

from core.identity.workspace_context import override_state, reset_context, set_context
from core.runtime.db import set_runtime_state_value
from core.services import override_store
from core.services import prompt_section_stale_cache as sc

M = "1313522677369143429"
ANDEN = "1246415163603816499"
SID = "sess-snapshot"


def _ctx(user: str = M, role: str = "member", sid: str = SID):
    return set_context(workspace_name="w", user_id=user, role=role, session_id=sid)


def test_state_giver_aktiv_og_generation_fra_samme_post(isolated_runtime) -> None:
    assert override_store.state(SID) == (False, 0)
    override_store.grant(SID)
    aktiv, g1 = override_store.state(SID)
    assert aktiv is True and g1 > 0
    override_store.touch(SID)
    assert override_store.state(SID) == (True, g1)      # fornyelse aendrer ikke historikken
    override_store.revoke(SID)
    inaktiv, g2 = override_store.state(SID)
    assert inaktiv is False and g2 > g1


def test_override_state_laeser_storen_praecis_een_gang(isolated_runtime, monkeypatch) -> None:
    """Et flaaet par kan kun undgaas ved EN laesning (ikke to adskilte kald)."""
    laesninger: list[str] = []
    rigtig = override_store._read

    def tael(session_id):
        laesninger.append(session_id)
        return rigtig(session_id)

    monkeypatch.setattr(override_store, "_read", tael)
    override_store.grant(SID)
    forventet = override_store.state(SID)
    laesninger.clear()
    tok = _ctx()
    try:
        resultat = override_state()
        antal = list(laesninger)          # tael FOER oprydningen (revoke laeser ogsaa posten)
    finally:
        reset_context(tok)
        override_store.revoke(SID)
    assert resultat == forventet
    assert antal == [SID]


def test_override_state_er_false_none_for_native_ejer_og_uden_session(isolated_runtime) -> None:
    tok = _ctx(role="owner")
    try:
        override_store.grant(SID)
        assert override_state() == (False, None)
    finally:
        reset_context(tok)
        override_store.revoke(SID)
    tok = set_context(workspace_name="w", user_id=M, role="member", session_id="")
    try:
        assert override_state() == (False, None)
    finally:
        reset_context(tok)


def test_gendannet_store_genbruger_aldrig_en_post_bygget_under_aktiv_override(
    isolated_runtime,
) -> None:
    """Gendannelse til generation 0 (posten vaek) maa ikke ramme en post bygget under override."""
    sc.clear()
    override_store.grant(SID)
    tok = _ctx()
    try:
        under_override = sc.context_key("sektion", session_id=SID)
        assert sc.get_or_refresh(under_override, lambda: "BYGGET-UNDER-OVERRIDE") == "BYGGET-UNDER-OVERRIDE"
        set_runtime_state_value(override_store._key(SID), None)    # «gendannet»: posten er vaek
        assert override_store.state(SID) == (False, 0)
        efter = sc.context_key("sektion", session_id=SID)
        assert efter != under_override
        assert sc.get_or_refresh(efter, lambda: "FRISK") == "FRISK"
    finally:
        reset_context(tok)
        override_store.revoke(SID)
        sc.clear()


def test_genbrugt_session_id_hos_anden_bruger_deler_aldrig_noegle(isolated_runtime) -> None:
    """Samme session-id, begge generation 0: bruger er stadig en del af noeglen."""
    sc.clear()
    tok = _ctx(user=M)
    try:
        noegle_m = sc.context_key("sektion", session_id=SID)
        assert sc.get_or_refresh(noegle_m, lambda: "M-INDHOLD") == "M-INDHOLD"
    finally:
        reset_context(tok)
    tok = _ctx(user=ANDEN)
    try:
        noegle_a = sc.context_key("sektion", session_id=SID)
        assert noegle_a != noegle_m
        assert sc.get_or_refresh(noegle_a, lambda: "ANDEN-INDHOLD") == "ANDEN-INDHOLD"
    finally:
        reset_context(tok)
        sc.clear()


def test_ny_grant_efter_slettet_post_genbruger_aldrig_en_tidligere_levetid(isolated_runtime) -> None:
    """Workplace 0.3 CLA1 (maalt 28/12): wipe + regrant gav SAMME noegle og ramte den gamle post."""
    sc.clear()
    override_store.grant(SID)
    tok = _ctx()
    try:
        foer = sc.context_key("sektion", session_id=SID)
        assert sc.get_or_refresh(foer, lambda: "BYGGET-UNDER-GRANT-1") == "BYGGET-UNDER-GRANT-1"
        override_store.revoke(SID)
        set_runtime_state_value(override_store._key(SID), None)      # posten slettet/gendannet
        override_store.grant(SID)                                     # ny levetid
        efter = sc.context_key("sektion", session_id=SID)
        assert efter != foer
        assert sc.get_or_refresh(efter, lambda: "FRISK") == "FRISK"
    finally:
        reset_context(tok)
        override_store.revoke(SID)
        sc.clear()


def test_generation_er_monoton_ogsaa_naar_posten_slettes(isolated_runtime) -> None:
    override_store.grant(SID)
    g1 = override_store.generation(SID)
    set_runtime_state_value(override_store._key(SID), None)
    override_store.grant(SID)
    assert override_store.generation(SID) > g1
    override_store.revoke(SID)
