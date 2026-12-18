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
