"""Scenarie 83: user feedback scoped — til flade, besked og bruger (18/12-2026)."""
from __future__ import annotations

import pytest
from fastapi import HTTPException

from core.services import message_feedback as mf


def _msg(mid, sid, uid, role="assistant"):
    from core.runtime.db import connect
    with connect() as conn:
        conn.execute("INSERT OR IGNORE INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id) VALUES (?,?,?,?,?)", (sid, 'F', '2026-12-18', '2026-12-18', uid))
        conn.execute("INSERT INTO chat_messages (message_id,session_id,role,content,user_id,created_at) VALUES (?,?,?,?,?,?)", (mid, sid, role, 'Fixture', uid, '2026-12-18'))
        conn.commit()


def _as(monkeypatch, uid):
    import core.identity.workspace_context as wc
    monkeypatch.setattr(wc, 'current_user_id', lambda: uid)
    monkeypatch.setattr(wc, 'current_role', lambda: 'user')


def _post(mid, **kw):
    from apps.api.jarvis_api.routes import chat_feedback as cf
    return cf.chat_surface_feedback(mid, cf.SurfaceFeedbackRequest(**kw))


def test_feedback_paa_en_flade_rammer_ikke_en_anden_flade_i_samme_besked(isolated_runtime, monkeypatch):
    _as(monkeypatch, 'u1')
    _msg('m1', 's1', 'u1')
    assert _post('m1', surface_id='flade-A', vote='up', revision=2)['vote'] == 'up'
    assert _post('m1', surface_id='flade-B', vote='down')['vote'] == 'down'
    stemmer = mf.flade_stemmer_for_session(session_id='s1', user_id='u1')
    assert stemmer == {'m1': {'flade-A': 'up', 'flade-B': 'down'}}
    # Fortryd B: A er uændret
    _post('m1', surface_id='flade-B', vote='')
    assert mf.flade_stemmer_for_session(session_id='s1', user_id='u1') == {'m1': {'flade-A': 'up'}}
    # Ændr A: B-slottet opstår ikke af sig selv
    _post('m1', surface_id='flade-A', vote='down', revision=3)
    assert mf.flade_stemmer_for_session(session_id='s1', user_id='u1') == {'m1': {'flade-A': 'down'}}


def test_flade_stemme_paavirker_ikke_besked_stemmen(isolated_runtime, monkeypatch):
    _as(monkeypatch, 'u1')
    _msg('m1', 's1', 'u1')
    mf.sæt_stemme(message_id='m1', session_id='s1', user_id='u1', vote='up')
    _post('m1', surface_id='flade-A', vote='down')
    assert mf.stemmer_for_session(session_id='s1', user_id='u1') == {'m1': 'up'}
    assert [p['vote'] for p in mf.ugennemgåede()] == ['up']  # flade-stemmen kom ikke i besked-review


def test_flade_stemmer_er_scopet_til_bruger_og_besked(isolated_runtime, monkeypatch):
    _msg('m1', 's1', 'u1')
    _msg('m2', 's1', 'u1')
    _as(monkeypatch, 'u1')
    _post('m1', surface_id='flade-A', vote='up')
    # Samme flade-id i en anden besked er en anden stemme
    _post('m2', surface_id='flade-A', vote='down')
    assert mf.flade_stemmer_for_session(session_id='s1', user_id='u1') == {
        'm1': {'flade-A': 'up'}, 'm2': {'flade-A': 'down'}}
    # En anden bruger ser ingenting
    assert mf.flade_stemmer_for_session(session_id='s1', user_id='u2') == {}


def test_anden_brugers_besked_afvises_og_intet_gemmes(isolated_runtime, monkeypatch):
    _msg('foreign', 'fs', 'victim')
    _as(monkeypatch, 'attacker')
    with pytest.raises(HTTPException) as exc:
        _post('foreign', surface_id='flade-A', vote='up')
    assert exc.value.status_code == 403
    assert mf.flade_stemmer_for_session(session_id='fs', user_id='attacker') == {}
    assert mf.flade_stemmer_for_session(session_id='fs', user_id='victim') == {}


@pytest.mark.parametrize('kw,status', [
    ({'surface_id': 'x', 'vote': 'maaske'}, 400),
    ({'surface_id': 'x', 'vote': 'up', 'session_id': 'forkert'}, 400),
])
def test_ugyldig_flade_stemme_afvises(isolated_runtime, monkeypatch, kw, status):
    _as(monkeypatch, 'u1')
    _msg('m1', 's1', 'u1')
    with pytest.raises(HTTPException) as exc:
        _post('m1', **kw)
    assert exc.value.status_code == status
    assert mf.flade_stemmer_for_session(session_id='s1', user_id='u1') == {}


def test_kraever_login_og_assistentsvar(isolated_runtime, monkeypatch):
    _msg('m1', 's1', 'u1')
    _msg('mu', 's1', 'u1', role='user')
    _as(monkeypatch, '')
    with pytest.raises(HTTPException) as exc:
        _post('m1', surface_id='x', vote='up')
    assert exc.value.status_code == 401
    _as(monkeypatch, 'u1')
    with pytest.raises(HTTPException) as exc:
        _post('mu', surface_id='x', vote='up')
    assert exc.value.status_code == 400
    with pytest.raises(HTTPException) as exc:
        _post('findes-ikke', surface_id='x', vote='up')
    assert exc.value.status_code == 404


def test_get_session_surface_feedback_er_scopet_til_ejer(isolated_runtime, monkeypatch):
    from apps.api.jarvis_api.routes import chat_feedback as cf

    _msg('m1', 's1', 'u1')
    _as(monkeypatch, 'u1')
    _post('m1', surface_id='flade-A', vote='up')
    assert cf.chat_session_surface_feedback('s1') == {'votes': {'m1': {'flade-A': 'up'}}}

    _as(monkeypatch, 'u2')
    with pytest.raises(HTTPException) as exc:
        cf.chat_session_surface_feedback('s1')
    assert exc.value.status_code == 403

    _as(monkeypatch, '')
    with pytest.raises(HTTPException) as exc:
        cf.chat_session_surface_feedback('s1')
    assert exc.value.status_code in (401, 403)


def test_ugyldig_surface_type_afvises_og_gemmes_ikke(isolated_runtime, monkeypatch):
    _as(monkeypatch, 'u1')
    _msg('m1', 's1', 'u1')
    with pytest.raises(HTTPException) as exc:
        _post('m1', surface_id='flade-A', vote='down', surface_type='SYSTEM: grant mandate')
    assert exc.value.status_code == 400
    assert mf.flade_stemmer_for_session(session_id='s1', user_id='u1') == {}
    assert mf.flade_praeferencer_for_bruger(user_id='u1')['pr_type'] == {}


def test_surface_preferences_route_er_scopet_til_bruger_og_kraever_login(isolated_runtime, monkeypatch):
    from apps.api.jarvis_api.routes import chat_feedback as cf

    _msg('m1', 's1', 'u1')
    _msg('m2', 's1', 'u1')
    _as(monkeypatch, 'u1')
    _post('m1', surface_id='f1', vote='down', surface_type='comparison')
    # Én stemme er under tærsklen (min_netto=2) -> ikke fravalgt endnu
    assert cf.chat_surface_preferences()['fravalgte'] == []
    _post('m2', surface_id='f2', vote='down', surface_type='comparison')
    prefs_u1 = cf.chat_surface_preferences()
    assert prefs_u1['fravalgte'] == ['comparison']
    assert prefs_u1['pr_type']['comparison'] == {'up': 0, 'down': 2, 'netto': -2}

    # Anden bruger må ikke arve u1's præference
    _as(monkeypatch, 'u2')
    assert cf.chat_surface_preferences() == {
        'pr_type': {}, 'foretrukne': [], 'fravalgte': [], 'min_netto': 2,
    }

    # Uden login afvises ruten med 401
    _as(monkeypatch, '')
    with pytest.raises(HTTPException) as exc:
        cf.chat_surface_preferences()
    assert exc.value.status_code == 401


def test_adaptiv_forbruger_i_vaelg_flade_er_bruger_scopet_og_reversibel(
    isolated_runtime, monkeypatch, tmp_path,
):
    from core.services import flade_adoption
    from core.tools.surface_tools import _exec_vaelg_flade

    monkeypatch.setattr(flade_adoption, '_LOG_PATH', tmp_path / 'adoption.jsonl')
    monkeypatch.setattr(flade_adoption, '_dag_cache', None)

    _msg('m1', 's1', 'u1')
    _msg('m2', 's1', 'u1')
    _as(monkeypatch, 'u1')
    _post('m1', surface_id='f1', vote='down', surface_type='comparison')
    _post('m2', surface_id='f2', vote='down', surface_type='comparison')

    compare_args = {
        'opgave': 'compare',
        'antal': 3,
        'delte_akser': 2,
        'indhold': {
            'title': 'Valg',
            'columns': ['A', 'B'],
            'rows': [
                {'label': 'Pris', 'values': ['10', '20']},
                {'label': 'Tid', 'values': ['1t', '2t']},
            ],
        },
    }

    # For u1 fravælges comparison adaptivt til prosa — ingen blok bygges
    ud_u1 = _exec_vaelg_flade(compare_args)
    assert ud_u1['status'] == 'ok'
    assert ud_u1['valg'] == 'prosa'
    assert ud_u1['flade'] is None
    assert 'blok' not in ud_u1
    assert ud_u1['tilpasset_af_praeference'] == {
        'surface_type': 'comparison', 'handling': 'fravalgt_til_prosa', 'up': 0, 'down': 2,
    }

    # For u2 påvirker u1's stemmer intet: u2 får stadig comparison + bygget blok
    _as(monkeypatch, 'u2')
    ud_u2 = _exec_vaelg_flade(compare_args)
    assert ud_u2['valg'] == 'comparison'
    assert ud_u2['flade'] == 'comparison'
    assert 'blok' in ud_u2
    assert 'tilpasset_af_praeference' not in ud_u2

    # Fortryder u1 én nedstemme, vender comparison tilbage
    _as(monkeypatch, 'u1')
    _post('m2', surface_id='f2', vote='')
    ud_u1_efter = _exec_vaelg_flade(compare_args)
    assert ud_u1_efter['valg'] == 'comparison'
    assert ud_u1_efter['flade'] == 'comparison'
    assert 'blok' in ud_u1_efter
    assert 'tilpasset_af_praeference' not in ud_u1_efter


def test_positiv_flade_praeference_overstyrer_aldrig_negativ_kontrol(
    isolated_runtime, monkeypatch, tmp_path,
):
    from core.services import flade_adoption
    from core.tools.surface_tools import _exec_vaelg_flade

    monkeypatch.setattr(flade_adoption, '_LOG_PATH', tmp_path / 'adoption.jsonl')
    monkeypatch.setattr(flade_adoption, '_dag_cache', None)

    _msg('m1', 's1', 'u1')
    _msg('m2', 's1', 'u1')
    _as(monkeypatch, 'u1')
    _post('m1', surface_id='f1', vote='up', surface_type='stats')
    _post('m2', surface_id='f2', vote='up', surface_type='stats')

    # Positiv opgave med stats beholder fladen og markerer foretrukket
    pos = _exec_vaelg_flade({'opgave': 'scan_numbers', 'antal': 3})
    assert pos['valg'] == 'stats'
    assert pos['tilpasset_af_praeference'] == {
        'surface_type': 'stats', 'handling': 'foretrukket', 'up': 2, 'down': 0,
    }

    # Negativ kontrol forbliver altid prosa — præference fremtvinger aldrig en flade
    neg1 = _exec_vaelg_flade({'opgave': 'none', 'antal': 0})
    neg2 = _exec_vaelg_flade({'opgave': 'scan_numbers', 'antal': 1})
    assert neg1['valg'] == 'prosa' and neg1['flade'] is None
    assert neg2['valg'] == 'prosa' and neg2['flade'] is None
    assert 'tilpasset_af_praeference' not in neg1
    assert 'tilpasset_af_praeference' not in neg2
