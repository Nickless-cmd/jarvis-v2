"""Trin 1.1: Desk-broens registre bruger ÉN kanonisk nøgle (L og K er samme ejer), uden at røre rå kontekstidentitet. 25/12-2026."""
import asyncio
import threading

import pytest

import core.services.inbox_identity as ii
from core.services import bridge_identity as bi
from core.services.jarvisx_bridge import BridgeConnection, bridge_registry

L, K = 'discord-owner', 'kanon-owner'
ANDEN_L, ANDEN_K = 'discord-anden', 'kanon-anden'
TVETYDIG = 'tvetydigt-alias'
KORT = {L: K, K: K, ANDEN_L: ANDEN_K, ANDEN_K: ANDEN_K}      # TVETYDIG, workspace-navne og ukendte opløses IKKE (None)


@pytest.fixture(autouse=True)
def resolver(monkeypatch):
    monkeypatch.setattr(ii, 'resolve_canonical_identity', lambda t: KORT.get(str(t)))
    ii.ryd_cache()
    bridge_registry.clear()
    yield
    bridge_registry.clear()


class WS:
    def __init__(self):
        self.beskeder = []

    async def send_json(self, msg):
        self.beskeder.append(msg)


def bro(user_id, client_id, ws=None, caps=('operator_bash',)):
    return BridgeConnection(user_id=user_id, client='desk', client_id=client_id, capabilities=list(caps), ws=ws or WS())


async def dispatch_og_svar(user_id, conn, tool='operator_bash'):
    task = asyncio.create_task(bridge_registry.dispatch(user_id=user_id, tool=tool, args={}, timeout_s=2.0))
    for _ in range(100):
        if conn.ws.beskeder:
            break
        await asyncio.sleep(0.01)
    assert conn.ws.beskeder, 'dispatch nåede ikke den forventede enhed'
    await conn.deliver_result(correlation_id=conn.ws.beskeder[0]['correlation_id'], status='ok', result='ok', error=None)
    return await task


# ---- nøgle og identitet ----------------------------------------------------------------------------------------------------

def test_nogle_er_kanonisk_for_l_og_k_og_raa_for_alt_der_ikke_kan_oploeses():
    assert bi.bro_noegle(L) == K == bi.bro_noegle(K)
    assert bi.bro_noegle(TVETYDIG) == TVETYDIG and bi.bro_noegle('bjorn') == 'bjorn' and bi.bro_noegle('') == ''


def test_samme_identitet_kun_for_ens_raa_id_eller_samme_aktive_kanoniske_bruger():
    assert bi.samme_identitet(L, K) and bi.samme_identitet(K, L) and bi.samme_identitet(L, L) and bi.samme_identitet(K, K)
    assert not bi.samme_identitet(L, ANDEN_K) and not bi.samme_identitet(ANDEN_L, K)       # fremmed ejer
    assert not bi.samme_identitet(TVETYDIG, K) and not bi.samme_identitet(K, TVETYDIG)      # tvetydigt alias: aldrig et gæt
    assert bi.samme_identitet(TVETYDIG, TVETYDIG)                                           # men præcis lighed gælder stadig
    assert not bi.samme_identitet('bjorn', K) and not bi.samme_identitet('', '') and not bi.samme_identitet(L, '')


def test_resolverfejl_giver_raa_noegle_og_aldrig_en_sammenlaegning(monkeypatch):
    def boem(_t):
        raise RuntimeError('db nede')
    monkeypatch.setattr(ii, 'resolve_canonical_identity', boem)
    ii.ryd_cache()
    assert bi.bro_noegle(L) == L and not bi.samme_identitet(L, K)


# ---- registrering og dispatch: L→L, L→K, K→L, K→K ------------------------------------------------------------------------------

@pytest.mark.asyncio
@pytest.mark.parametrize('registreret,dispatch', [(L, L), (L, K), (K, L), (K, K)])
async def test_registrering_og_dispatch_moedes_paa_tvaers_af_l_og_k(registreret, dispatch):
    conn = bro(registreret, 'desk-1')
    bridge_registry.register(conn)
    assert conn.user_id == registreret                                                    # rå registreret identitet bevares
    assert bridge_registry.get_bridge(dispatch) is conn
    assert (await dispatch_og_svar(dispatch, conn))['status'] == 'ok'


@pytest.mark.asyncio
async def test_fremmed_ejer_og_workspace_navn_naar_aldrig_min_bro():
    conn = bro(L, 'desk-1')
    bridge_registry.register(conn)
    for fremmed in (ANDEN_L, ANDEN_K, 'bjorn', TVETYDIG, 'public', ''):
        assert bridge_registry.get_bridge(fremmed) is None
        r = await bridge_registry.dispatch(user_id=fremmed, tool='operator_bash', args={}, timeout_s=0.2)
        assert r['status'] == 'error' and not conn.ws.beskeder


def test_en_fremmed_ejers_bro_roeres_aldrig_af_min_registrering():
    min_bro, deres = bro(L, 'desk-1'), bro(ANDEN_K, 'desk-1')                            # SAMME client_id, forskellig ejer
    bridge_registry.register(min_bro)
    bridge_registry.register(deres)
    assert bridge_registry.get_bridge(K) is min_bro and bridge_registry.get_bridge(ANDEN_L) is deres
    assert sorted(bridge_registry.list_user_ids()) == sorted([K, ANDEN_K])


# ---- reconnect, flere enheder, samtidighed ---------------------------------------------------------------------------------------

def test_samme_enhed_der_genforbinder_under_det_andet_id_erstatter_sig_selv_og_en_anden_enhed_roeres_ikke():
    desk_l, telefon_k = bro(L, 'desk-1'), bro(K, 'telefon-1')
    bridge_registry.register(desk_l)
    bridge_registry.register(telefon_k)
    assert {c.client_id for c in bridge_registry.list_bridges(L)} == {'desk-1', 'telefon-1'}        # to enheder, én ejer
    desk_k = bro(K, 'desk-1')                                                                        # samme app, nu med K-token
    bridge_registry.register(desk_k)
    af_enhed = {c.client_id: c for c in bridge_registry.list_bridges(K)}
    assert af_enhed['desk-1'] is desk_k and af_enhed['telefon-1'] is telefon_k and len(af_enhed) == 2


def test_afregistrering_fjerner_kun_egen_forbindelse_uanset_hvilken_form_id_er_registreret_under():
    gammel, ny = bro(L, 'desk-1'), bro(K, 'desk-1')
    bridge_registry.register(gammel)
    bridge_registry.register(ny)                                                                     # erstatter gammel
    bridge_registry.unregister(gammel)                                                               # en forsinket oprydning af den gamle
    assert bridge_registry.get_bridge(L) is ny                                                       # må ikke rive den nye ned
    bridge_registry.unregister(ny)
    assert bridge_registry.get_bridge(K) is None and bridge_registry.list_user_ids() == []


def test_samtidige_registreringer_under_l_og_k_taber_ingen_enheder_og_overskriver_ingen():
    def reg(i):
        bridge_registry.register(bro(L if i % 2 else K, f'enhed-{i}'))
    traade = [threading.Thread(target=reg, args=(i,)) for i in range(60)]
    [t.start() for t in traade]
    [t.join() for t in traade]
    ialt = bridge_registry.list_bridges(K)
    assert len(ialt) == 60 and {c.client_id for c in ialt} == {f'enhed-{i}' for i in range(60)}
    assert len({c.reg_seq for c in ialt}) == 60                                                      # entydig registreringsrækkefølge


def test_kun_enheden_der_melder_vaerktoejet_faar_kaldet_paa_tvaers_af_id_former():
    pc, tlf = bro(L, 'desk-1', caps=('operator_bash',)), bro(K, 'mobil-1', caps=('phone_location',))
    bridge_registry.register(pc)
    bridge_registry.register(tlf)
    assert bridge_registry.get_bridge(K, tool='operator_bash') is pc
    assert bridge_registry.get_bridge(L, tool='phone_location') is tlf
    assert bridge_registry.get_bridge(L, tool='ukendt_vaerktoej') is None


# ---- presence, broker, agent-dispatch --------------------------------------------------------------------------------------------

def test_presence_publiceres_under_kanonisk_noegle_og_slaas_op_med_begge_former(monkeypatch):
    from core.services import bridge_presence
    set_ = {}
    monkeypatch.setattr(bridge_presence, 'publish', lambda b: set_.update(b))
    bridge_registry.register(bro(L, 'desk-1'))
    assert list(set_) == [K]
    monkeypatch.setattr(bridge_presence, 'all_presence', lambda: {K: {'process': 'api'}})
    assert bridge_presence.process_for_user(L) == 'api' and bridge_presence.process_for_user(K) == 'api'
    assert bridge_presence.process_for_user(ANDEN_K) is None


def test_agent_dispatch_og_broker_finder_broen_under_begge_former():
    from core.services import agent_bridge_dispatch as abd
    from core.services import bro_broker
    conn = bro(L, 'desk-1')
    bridge_registry.register(conn)
    assert abd._local_conn(K, 'desk-1') is conn and abd._local_conn(L, 'desk-1') is conn
    assert abd._local_conn(ANDEN_K, 'desk-1') is None
    assert bro_broker.list_active_bros() == [K]


# ---- kontekst-id (rå identitet til eksisterende L-nøglede rækker) ------------------------------------------------------------------

def test_kontekst_id_spejler_middlewaren_og_bevarer_ukendt(monkeypatch):
    import core.identity.user_db as udb
    import core.identity.users as users
    monkeypatch.setattr(users, 'find_user_by_discord_id', lambda t: object() if t == L else None)
    monkeypatch.setattr(udb, 'get_user', lambda uid: {'discord_id': L} if uid == K else None)
    assert bi.kontekst_id(L) == L and bi.kontekst_id(K) == L                                          # K → kontoens eksterne id
    assert bi.kontekst_id(ANDEN_K) == ANDEN_K and bi.kontekst_id(TVETYDIG) == TVETYDIG and bi.kontekst_id('') == ''


# ---- WebSocket-ruten: sub-tjekket og agent-kontraktens rå id -----------------------------------------------------------------------

@pytest.fixture()
def ws_klient(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.routes import jarvisx_bridge as rute
    import core.runtime.jarvisx_auth as auth
    import core.identity.user_db as udb
    import core.identity.users as users
    monkeypatch.setattr(auth, 'verify_token', lambda t: {'sub': str(t).removeprefix('tok-')})
    monkeypatch.setattr(auth, 'auth_required', lambda: True)
    monkeypatch.setattr(users, 'find_user_by_discord_id', lambda t: object() if t == L else None)
    monkeypatch.setattr(udb, 'get_user', lambda uid: {'discord_id': L} if uid == K else None)
    app = FastAPI()
    app.include_router(rute.router)
    return TestClient(app)


def _forbind(klient, sub, user_id, client_id='desk-1'):
    with klient.websocket_connect('/api/jarvisx-bridge/ws', headers={'Authorization': f'Bearer tok-{sub}'}) as ws:
        ws.send_json({'type': 'register', 'user_id': user_id, 'client_id': client_id, 'client': 'desk', 'capabilities': ['operator_bash']})
        svar = ws.receive_json()
        gik = bridge_registry.get_bridge(user_id) is not None if svar.get('type') == 'registered' else False
        return svar, gik


@pytest.mark.parametrize('sub,registreret', [(L, L), (L, K), (K, L), (K, K)])
def test_ws_accepterer_sub_og_registrering_der_er_samme_ejer(ws_klient, sub, registreret):
    svar, gik = _forbind(ws_klient, sub, registreret)
    assert svar == {'type': 'registered', 'user_id': registreret} and gik


@pytest.mark.parametrize('sub,registreret', [(ANDEN_K, L), (ANDEN_L, K), (K, ANDEN_K), (K, TVETYDIG), (TVETYDIG, K), (K, 'bjorn')])
def test_ws_afviser_fremmed_tvetydig_og_workspace_navn(ws_klient, sub, registreret):
    from starlette.websockets import WebSocketDisconnect
    with pytest.raises(WebSocketDisconnect) as e:
        _forbind(ws_klient, sub, registreret)
    assert e.value.code == 1008
    assert bridge_registry.list_user_ids() == []


def test_ws_giver_agent_kontrakten_det_raa_kontekst_id_ogsaa_naar_klienten_registrerer_med_k(ws_klient, monkeypatch):
    import core.services.agent_bridge as ab
    set_ = {}
    monkeypatch.setattr(ab, 'status_query_for', lambda uid, cid: set_.setdefault('query', uid) and [])
    monkeypatch.setattr(ab, 'apply_client_report', lambda **k: set_.update(rapport=k['owner_user_id']))
    from fastapi.testclient import TestClient  # noqa: F401
    with ws_klient.websocket_connect('/api/jarvisx-bridge/ws', headers={'Authorization': f'Bearer tok-{K}'}) as ws:
        ws.send_json({'type': 'register', 'user_id': K, 'client_id': 'desk-1', 'client': 'desk', 'capabilities': []})
        assert ws.receive_json()['type'] == 'registered'
        ws.send_json({'type': 'invocation_status_report', 'reports': []})
        ws.send_json({'type': 'ping'})
        assert ws.receive_json()['type'] == 'pong'
    assert set_ == {'query': L, 'rapport': L}                      # L-nøglede kontraktrækker forbliver tilgængelige
