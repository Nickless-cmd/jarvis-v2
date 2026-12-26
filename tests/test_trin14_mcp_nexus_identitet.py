"""Trin 1.4 (25/12-2026): MCP-mandater og Nexus-principal under begge identitets-former (L = Discord-id, K = kanonisk principal)."""
from types import SimpleNamespace

import pytest

import core.services.inbox_identity as ii
from core.services import nexus_collaboration as nx

L, K = 'discord-ejer', 'kanon-ejer'
MIKKEL_L, MIKKEL_K = '238975101381378048', 'kanon-mikkel'
FREMMED_K = 'kanon-fremmed'
KORT = {L: K, K: K, MIKKEL_L: MIKKEL_K, MIKKEL_K: MIKKEL_K, FREMMED_K: FREMMED_K}


@pytest.fixture(autouse=True)
def resolver(monkeypatch):
    monkeypatch.setattr(ii, 'resolve_canonical_identity', lambda t: KORT.get(str(t)))
    ii.ryd_cache()


# ---- principal_mandate ---------------------------------------------------------------------------------------------------------

def test_et_eksplicit_mandat_findes_under_begge_id_former_og_et_medlem_faar_ikke_rollens_bredere_standard():
    from core.services import principal_mandate as pm
    # Mikkel (member): mandatet siger delegation=none. En KANONISK token må ikke falde tilbage på rollens «read-only».
    for uid in (MIKKEL_L, MIKKEL_K):
        m = pm.resolve(uid, 'member')
        assert m['delegation'] == 'none' and m['runtime_authority'] == 'ask', uid


def test_owner_faar_samme_mandat_under_l_og_k_og_et_mandat_udvider_aldrig(monkeypatch):
    from core.services import principal_mandate as pm
    monkeypatch.setitem(pm.PRINCIPAL_MANDATES, L, {'kind': 'human', 'runtime_authority': 'trust', 'delegation': 'any'})
    a, b = pm.resolve(L, 'owner'), pm.resolve(K, 'owner')
    assert {k: a[k] for k in ('runtime_authority', 'delegation', 'max_side_effect')} == {k: b[k] for k in ('runtime_authority', 'delegation', 'max_side_effect')}
    # et member med et «trust»-mandat forbliver member: rollen er loftet
    monkeypatch.setitem(pm.PRINCIPAL_MANDATES, MIKKEL_L, {'kind': 'human', 'runtime_authority': 'trust', 'delegation': 'any'})
    assert pm.resolve(MIKKEL_K, 'member')['runtime_authority'] == 'ask'


def test_fremmed_ukendt_og_tvetydig_principal_arver_ingen_andens_mandat():
    from core.services import principal_mandate as pm
    assert pm.resolve(FREMMED_K, 'member')['delegation'] == 'read-only'       # rollens standard, ikke Mikkels indsnævring
    assert pm.resolve('tvetydigt-alias', 'member')['delegation'] == 'read-only'
    assert pm.resolve('', 'member') is None and pm.resolve(K, 'ukendt-rolle') is None


def test_flere_poster_for_samme_ejer_giver_den_smalleste_pr_akse(monkeypatch):
    from core.services import principal_mandate as pm
    monkeypatch.setitem(pm.PRINCIPAL_MANDATES, MIKKEL_K, {'kind': 'human', 'runtime_authority': 'ask', 'delegation': 'read-only'})
    m = pm.resolve(MIKKEL_K, 'member')
    assert m['delegation'] == 'none' and m['runtime_authority'] == 'ask'          # L-posten (none) vinder over K-posten (read-only)
    # en post der ikke nævner en akse indsnævrer den ikke
    monkeypatch.setitem(pm.PRINCIPAL_MANDATES, MIKKEL_K, {'kind': 'human'})
    assert pm.resolve(MIKKEL_K, 'member')['delegation'] == 'none'


# ---- Nexus: registreret ejer og tilbagekaldelse ----------------------------------------------------------------------------------

@pytest.fixture()
def ejer(monkeypatch):
    from core.identity import users
    monkeypatch.setattr(users, 'get_owner', lambda: SimpleNamespace(discord_id=L, name='Ejer', role='owner'))
    monkeypatch.setattr(nx, '_revocations', lambda: frozenset())


def test_den_registrerede_ejer_faar_sit_nexus_mandat_under_begge_id_former_med_praecis_det_praesenterede_id(ejer):
    for uid in (L, K):
        m = nx.resolve_principal(uid)
        assert m is not None and m['principal_id'] == uid and m['kind'] == 'human'
        assert 'nexus.shared.read' in m['capabilities'] and '*' not in m['capabilities'] and m['runtime_authority'] == 'none'


def test_fremmede_workspace_navne_og_tvetydige_id_faar_intet_nexus_mandat(ejer):
    for uid in (FREMMED_K, MIKKEL_K, 'bjorn', 'tvetydigt-alias', 'owner', 'external:ukendt'):
        assert nx.resolve_principal(uid) is None, uid


@pytest.mark.parametrize('tilbagekaldt,forsoeg', [(L, K), (K, L), (L, L), (K, K)])
def test_tilbagekaldelse_af_en_id_form_gaelder_ogsaa_den_anden(ejer, monkeypatch, tilbagekaldt, forsoeg):
    monkeypatch.setattr(nx, '_revocations', lambda: frozenset({tilbagekaldt}))
    assert nx.resolve_principal(forsoeg) is None


def test_tilbagekaldelse_rammer_kun_den_samme_ejer_og_aendrer_ikke_eksterne_principaler(ejer, monkeypatch):
    monkeypatch.setattr(nx, '_revocations', lambda: frozenset({MIKKEL_L, 'external:chatgpt'}))
    assert nx.resolve_principal(L) is not None and nx.resolve_principal(K) is not None      # ejeren er ikke Mikkel
    assert nx._er_tilbagekaldt(MIKKEL_K, frozenset({MIKKEL_L})) is True
    assert nx._er_tilbagekaldt('external:chatgpt', frozenset({'external:chatgpt'})) is True
    assert nx._er_tilbagekaldt('external:dot', frozenset({'external:chatgpt'})) is False
    assert nx._er_tilbagekaldt('jarvis', frozenset({K})) is False                              # interne navne opløses aldrig


def test_ulaeselig_tilbagekaldelsesliste_er_stadig_fail_closed_men_ejer_beviset_gaelder_begge_former(ejer, monkeypatch):
    import core.services.security_guard as sg
    monkeypatch.setattr(nx, '_revocations', lambda: None)
    monkeypatch.setattr(sg, 'is_owner', lambda uid: str(uid) == L)
    assert nx._er_beviselig_ejer(L) is True and nx._er_beviselig_ejer(K) is False          # uden kontekst-opslag kendes K ikke som ejer
    import core.identity.user_db as udb
    import core.identity.users as users
    monkeypatch.setattr(users, 'find_user_by_discord_id', lambda t: object() if t == L else None)
    monkeypatch.setattr(udb, 'get_user', lambda uid: {'discord_id': L} if uid == K else None)
    assert nx._er_beviselig_ejer(K) is True and nx._er_beviselig_ejer(FREMMED_K) is False


# ---- MCP-session -----------------------------------------------------------------------------------------------------------------

def test_mcp_session_deles_af_l_og_k_men_aldrig_af_to_forskellige_principaler_og_konteksten_er_kontekst_id(monkeypatch):
    import core.identity.user_db as udb
    import core.identity.users as users
    from apps.api.jarvis_api import mcp_server as mcp
    from core.identity.workspace_context import current_user_id
    monkeypatch.setattr(users, 'find_user_by_discord_id', lambda t: object() if t == L else None)
    monkeypatch.setattr(udb, 'get_user', lambda uid: {'discord_id': L} if uid == K else None)
    set_ = []

    def opret(title):
        set_.append(current_user_id())
        return {'id': f'chat-{len(set_)}'}
    monkeypatch.setattr(mcp, 'create_chat_session', lambda title: opret(title))
    monkeypatch.setattr(mcp, 'get_chat_session', lambda sid: {'id': sid})
    mcp._MCP_SESSION_IDS.clear()
    a = mcp._get_or_create_mcp_session(K)
    b = mcp._get_or_create_mcp_session(L)
    c = mcp._get_or_create_mcp_session(FREMMED_K)
    assert a == b and a != c                                 # samme ejer → samme samtale; fremmed principal → egen
    assert set_[0] == L                                      # K-principalens kørsel binder KONTEKST-id'et (L), ikke rå K
    assert mcp._mcp_kontekst_id(K) == L and mcp._mcp_kontekst_id(FREMMED_K) == FREMMED_K
    mcp._MCP_SESSION_IDS.clear()
