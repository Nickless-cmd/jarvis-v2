"""Tests for /ws/desktop-ruten — at den faktisk er monteret og kræver ejer.

Enhedstestene for selve X-sessionen ligger i tests/test_x_session.py.
"""
from __future__ import annotations


def test_router_har_desktop_ruten():
    """Ruten skal være registreret, ellers er panelet dødt uanset koden."""
    from apps.api.jarvis_api.routes.desktop_stream import router

    stier = {getattr(r, "path", "") for r in router.routes}
    assert "/ws/desktop" in stier


def test_routeren_er_monteret_i_app():
    """Appen skal inkludere routeren — import alene gør ingenting."""
    import inspect

    from apps.api.jarvis_api import app as app_mod

    kilde = inspect.getsource(app_mod)
    assert "desktop_stream_router" in kilde
    assert "include_router(desktop_stream_router)" in kilde


# ---- trin 1.2 (25/12-2026): skærmen nøgles på KONTEKST-id'et, så en K-token deler Jarvis' egen X-session ---------------------------------

import pytest

L, K = 'discord-owner', 'kanon-owner'
MEDLEM_K, MEDLEM_EKSTERN = 'kanon-medlem', 'discord-medlem'


@pytest.fixture()
def kontekst(monkeypatch):
    import core.identity.user_db as udb
    import core.identity.users as users
    import core.services.inbox_identity as ii
    kort = {L: K, K: K, MEDLEM_K: MEDLEM_K, MEDLEM_EKSTERN: MEDLEM_K}
    monkeypatch.setattr(ii, 'resolve_canonical_identity', lambda t: kort.get(str(t)))
    ii.ryd_cache()
    ekstern = {K: L, MEDLEM_K: MEDLEM_EKSTERN}
    monkeypatch.setattr(users, 'find_user_by_discord_id', lambda t: object() if t in (L, MEDLEM_EKSTERN) else None)
    monkeypatch.setattr(udb, 'get_user', lambda uid: {'discord_id': ekstern[uid]} if uid in ekstern else None)


@pytest.mark.parametrize('sub,forventet', [(L, L), (K, L), (MEDLEM_K, MEDLEM_EKSTERN), (MEDLEM_EKSTERN, MEDLEM_EKSTERN),
                                           ('ukendt-id', 'ukendt-id'), ('bjorn', 'bjorn'), ('', '')])
def test_bruger_id_er_kontekst_id_for_en_token_og_raa_for_alt_ukendt(kontekst, sub, forventet):
    from apps.api.jarvis_api.routes.desktop_stream import _bruger_id
    assert _bruger_id({'sub': sub}, 'owner') == forventet


def test_en_owner_k_token_faar_praecis_samme_x_session_noegle_som_jarvis_egne_desktop_vaerktoejer(kontekst, monkeypatch):
    """Værktøjerne nøgler på `current_user_id()` (L) via `session_for`; streamen må ikke få en anden (privilege, bruger)."""
    from apps.api.jarvis_api.routes.desktop_stream import _bruger_id
    fra_k, fra_l = _bruger_id({'sub': K}, 'owner'), _bruger_id({'sub': L}, 'owner')
    assert fra_k == fra_l == L
    from core.desktop import x_session
    monkeypatch.setattr(x_session, '_workspace_for', lambda b, p: __import__('pathlib').Path('/tmp'))
    monkeypatch.setattr(x_session, '_tildel_display', lambda n: ':99')
    x_session._sessioner.clear()
    a = x_session.session_for(fra_k, 'owner')
    b = x_session.session_for(fra_l, 'owner')
    assert a is b                                                         # ÉN session, ét display
    x_session._sessioner.clear()


def test_to_forskellige_ejere_faar_aldrig_samme_noegle(kontekst):
    from apps.api.jarvis_api.routes.desktop_stream import _bruger_id
    assert _bruger_id({'sub': K}, 'owner') != _bruger_id({'sub': MEDLEM_K}, 'member')
