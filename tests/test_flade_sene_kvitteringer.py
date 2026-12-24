"""Sene klient-kvitteringer som RAADGIVNING til efterfoelgende ture (Q, 24/12-2026). Bruger opsaetningen fra test_flade_late_positive."""
import sqlite3
import time

from tests.test_flade_late_positive import _opsaetning, headless_server_keys  # noqa: F401


def test_sen_kvittering_er_tilgaengelig_for_naeste_tur_men_kun_for_samme_session_og_uudloebet(isolated_runtime, monkeypatch):
    from core.runtime import db_core
    from core.services.flade_late_positive import record
    from core.services.flade_render_ack_state import RunScope
    from core.services.flade_sene_kvitteringer import notice
    scope, connection, ticket, auth = _opsaetning(isolated_runtime, monkeypatch)
    naeste = RunScope(scope.principal, scope.workspace, scope.session, 'naeste-run')
    assert notice(naeste, aktuelt_run='naeste-run') == ''                                 # unknown → intet
    assert record(auth, scope, connection, ticket, 'rendered') == 'accepted'
    tekst = notice(naeste, aktuelt_run='naeste-run')
    assert 'surface' in tekst and 'rev 1: rendered' in tekst and 'ukendt' in tekst
    assert notice(naeste, aktuelt_run='run') == ''                                        # samme run som tickettens: ikke «tidligere tur»
    assert notice(RunScope(scope.principal, scope.workspace, 'anden-session', 'x'), aktuelt_run='x') == ''
    assert notice(RunScope('anden-bruger', scope.workspace, scope.session, 'x'), aktuelt_run='x') == ''
    assert record(auth, scope, connection, ticket, 'interactive_ready') == 'accepted'
    assert 'interactive_ready' in notice(naeste, aktuelt_run='naeste-run') and 'betjenelig' in notice(naeste, aktuelt_run='naeste-run')
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        conn.execute('UPDATE flade_late_tickets SET expires=?', (time.time() - 1,))
    assert notice(naeste, aktuelt_run='naeste-run') == ''                                 # efter ticketens levetid er evidensen væk


def test_halen_faar_og_mister_noten_og_et_halefejl_vaelter_ikke(isolated_runtime, monkeypatch):
    from types import SimpleNamespace
    from core.services import flade_delivery_projection, flade_sene_kvitteringer as m
    from core.services.flade_late_positive import record
    scope, connection, ticket, auth = _opsaetning(isolated_runtime, monkeypatch)
    assert record(auth, scope, connection, ticket, 'rendered') == 'accepted'
    monkeypatch.setattr(flade_delivery_projection, 'enabled', lambda: True)
    run = SimpleNamespace(user_id=scope.principal, session_id=scope.session, run_id='naeste-run')
    monkeypatch.setattr('core.identity.workspace_context.current_workspace_name', lambda: scope.workspace)

    class Hale:
        def __init__(self): self.blokke = {}
        def opdater_vedvarende(self, navn, aktuel_status, art): self.blokke[navn] = aktuel_status
        def fjern_vedvarende(self, navn): self.blokke.pop(navn, None)
    hale = Hale()
    assert m.opdater_hale(hale, run) is True and 'rendered' in hale.blokke['flade_sene_kvitteringer']
    monkeypatch.setattr(flade_delivery_projection, 'enabled', lambda: False)             # grundlaget væk → noten fjernes
    assert m.opdater_hale(hale, run) is False and 'flade_sene_kvitteringer' not in hale.blokke
    assert m.opdater_hale(object(), run) is False                                         # hale uden kontrakten: intet brud
