"""Sen render-fejl → ticketens evidens → kompakt systemnote i naeste turs foerste request (ikke modellens egen tekst)."""
import hashlib
import sqlite3
import time

import pytest

from core.services.flade_render_ack_state import RunScope, Ticket


def _opsaet(monkeypatch, *, titel='Salg', flader=1):
    from core.identity import user_db, users, workspace_context
    from core.runtime import db_core, jarvisx_auth
    from core.services import chat_sessions
    from core.services.flade_late_tickets import capture_generation, finish, initialize, issue
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    user = user_db.create_user(email='fb@example.test', name='render', password='synthetic-password')  # pragma: allowlist secret
    uid, workspace = user['user_id'], user['workspace']
    users.add_user(discord_id=uid, name='render', workspace=workspace)
    ctx = workspace_context.set_context(workspace_name=workspace, user_id=uid, role='member')
    sid = chat_sessions.create_chat_session(title='Synthetic')['id']
    initialize()
    ud = []
    for i in range(flader):
        surface = '```jarvis-ui\n{"type":"stats","title":"%s %d","items":[{"label":"Tal","value":"42"}]}\n```' % (titel, i)
        run = f'run{i}'
        chat_sessions.append_chat_message(session_id=sid, role='assistant', content=surface, run_id=run)
        scope, ticket = RunScope(uid, workspace, sid, run), Ticket(f'surface-{i}', 1, f'nonce-{i}')
        assert issue(scope, f'conn{i}', ticket, hashlib.sha256(surface.encode()).hexdigest(), expected_generation=capture_generation(scope))
        assert finish(scope, f'conn{i}', terminal=True)
        ud.append((scope, f'conn{i}', ticket))
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        gen = conn.execute('SELECT id FROM users WHERE user_id=?', (uid,)).fetchone()[0]
    auth = 'Bearer ' + jarvisx_auth.issue_token(user_id=uid, role='member', canonical_generation=gen)['token']
    return uid, workspace, sid, ud, auth, ctx


def _sektion(uid, workspace, sid, *, flag=True):
    from core.identity import workspace_context
    from core.runtime.db_core import set_runtime_state_value
    set_runtime_state_value('flade_render_feedback_v1', flag)
    from core.services.prompt_sections.flade_render_feedback import flade_render_feedback_section
    workspace_context.set_context(workspace_name=workspace, user_id=uid, role='member', session_id=sid)
    return flade_render_feedback_section()


def test_sen_fejl_bliver_til_struktureret_ticket_evidens_og_en_systemnote(isolated_runtime, monkeypatch):
    from core.runtime import db_core
    from core.services.flade_late_followup import deliver
    uid, workspace, sid, [(scope, conn_id, ticket)], auth, _ = _opsaet(monkeypatch)
    assert _sektion(uid, workspace, sid) is None                       # intet foer fejlen
    assert deliver(auth, scope, conn_id, ticket) == 'accepted'
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        obs, ctx = conn.execute('SELECT observation, failure_context FROM flade_late_tickets').fetchone()
    assert obs == 'render_failed' and '"type":"stats"' in ctx and '"title":"Salg 0"' in ctx and '"failed_at"' in ctx
    tekst = _sektion(uid, workspace, sid)
    assert 'flade surface-0' in tekst and 'rev 1' in tekst and 'type=stats' in tekst and 'titel="Salg 0"' in tekst and 'status=render_failed' in tekst
    assert 'ikke din egen observation' in tekst and 'Proveniens' in tekst and 'evidens, ikke en opgave' in tekst
    assert 'brug samme type igen kun hvis brugeren beder om netop den' in tekst      # vejledning, ikke forbud
    assert '"items"' not in tekst and 'Tal' not in tekst                            # ingen flade-indhold/JSON i noten
    assert deliver(auth, scope, conn_id, ticket) == 'duplicate'                      # gentagelse aendrer intet
    assert _sektion(uid, workspace, sid) == tekst


@pytest.mark.parametrize('ændring', ['anden_session', 'andet_workspace', 'anden_bruger', 'udloebet', 'ingen_fejl', 'ikke_terminal'])
def test_noten_kommer_kun_for_samme_ejer_workspace_session_og_kun_naar_den_er_aktuel(isolated_runtime, monkeypatch, ændring):
    from core.identity import workspace_context
    from core.runtime import db_core
    from core.services.flade_late_followup import deliver
    from core.services.prompt_sections.flade_render_feedback import flade_render_feedback_section
    uid, workspace, sid, [(scope, conn_id, ticket)], auth, _ = _opsaet(monkeypatch)
    assert deliver(auth, scope, conn_id, ticket) == 'accepted'
    assert _sektion(uid, workspace, sid)
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        if ændring == 'udloebet':
            conn.execute('UPDATE flade_late_tickets SET expires=?', (time.time() - 1,))
        if ændring == 'ingen_fejl':
            conn.execute("UPDATE flade_late_tickets SET observation='rendered'")
        if ændring == 'ikke_terminal':
            conn.execute('UPDATE flade_late_tickets SET terminal=0')
    kontekst = {'workspace_name': workspace, 'user_id': uid, 'session_id': sid}
    if ændring == 'anden_session':
        kontekst['session_id'] = 'chat-en-anden'
    if ændring == 'andet_workspace':
        kontekst['workspace_name'] = 'et-andet-workspace'
    if ændring == 'anden_bruger':
        kontekst['user_id'] = 'en-anden-bruger'
    workspace_context.set_context(role='member', **kontekst)
    assert flade_render_feedback_section() is None, ændring


def test_dedup_pr_fladetype_og_hoejst_tre_linjer_nyeste_vinder(isolated_runtime, monkeypatch):
    from core.services.flade_late_followup import deliver
    uid, workspace, sid, ud, auth, _ = _opsaet(monkeypatch, flader=2)
    for scope, conn_id, ticket in ud:
        assert deliver(auth, scope, conn_id, ticket) == 'accepted'
    tekst = _sektion(uid, workspace, sid)
    assert tekst.count('- flade ') == 1 and 'surface-1' in tekst and 'surface-0' not in tekst        # samme type → nyeste
    from core.services.prompt_sections.flade_render_feedback import _linjer
    fire = [(f'sx{i}', 1, '{"type":"%s","title":"x"}' % t, f'run-{i}') for i, t in enumerate(('table', 'chart', 'timeline', 'stats'))]
    assert len(_linjer(fire)) == 3 and 'type=table' in _linjer(fire)[0]                       # loft 3, nyeste først
    assert _linjer(fire + fire).count(_linjer(fire)[0]) == 1                                  # gentagne typer kollapser


def test_manglende_kontekst_og_beskadiget_json_giver_aldrig_en_fejl(isolated_runtime, monkeypatch):
    from core.identity import workspace_context
    from core.runtime import db_core
    from core.services.flade_late_followup import deliver
    from core.services.prompt_sections.flade_render_feedback import _linjer, flade_render_feedback_section
    uid, workspace, sid, [(scope, conn_id, ticket)], auth, _ = _opsaet(monkeypatch)
    assert deliver(auth, scope, conn_id, ticket) == 'accepted'
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        conn.execute("UPDATE flade_late_tickets SET failure_context='{ikke json'")
    tekst = _sektion(uid, workspace, sid)
    assert 'type=ukendt' in tekst and 'status=render_failed' in tekst
    workspace_context.set_context(workspace_name=workspace, user_id=uid, role='member', session_id='')
    assert flade_render_feedback_section() is None
    assert _linjer([('s', 1, None, 'run-1')]) == ['- flade s rev 1 type=ukendt status=render_failed (efter turens afslutning; tur run-1)']


def test_flaget_er_default_fra_og_fail_closed(isolated_runtime, monkeypatch):
    from core.runtime.db_core import set_runtime_state_value
    from core.services.flade_late_followup import deliver
    from core.services.prompt_sections import flade_render_feedback as m
    uid, workspace, sid, [(scope, conn_id, ticket)], auth, _ = _opsaet(monkeypatch)
    assert deliver(auth, scope, conn_id, ticket) == 'accepted'
    set_runtime_state_value('flade_render_feedback_v1', False)
    assert m.enabled() is False and _sektion(uid, workspace, sid, flag=False) is None       # FRA = ingen note, selv med evidens i ticketen
    set_runtime_state_value('flade_render_feedback_v1', 'ja')                                # ikke et ægte bool: FRA
    assert m.enabled() is False
    monkeypatch.setenv('JARVIS_FLADE_RENDER_FEEDBACK', '1')
    assert m.enabled() is True
    monkeypatch.setenv('JARVIS_FLADE_RENDER_FEEDBACK', '0')
    assert m.enabled() is False
    monkeypatch.delenv('JARVIS_FLADE_RENDER_FEEDBACK')
    monkeypatch.setattr('core.runtime.readonly_shared.shared_readonly', lambda *a, **k: (_ for _ in ()).throw(RuntimeError('x')))
    assert m.enabled() is False


def test_fejl_observeret_i_den_aktive_tur_giver_ingen_note_naeste_tur(isolated_runtime, monkeypatch):
    """flade_ack_authority saetter OGSAA observation='render_failed' for en aktiv-tur-fejl (haandteret af turens egen korrektionsvej); uden sen notits og kontekst er den ikke evidens til næste tur."""
    from core.runtime import db_core
    uid, workspace, sid, [(scope, conn_id, ticket)], auth, _ = _opsaet(monkeypatch)
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        conn.execute("UPDATE flade_late_tickets SET observation='render_failed'")
    assert _sektion(uid, workspace, sid) is None


def test_uafklaret_aktiv_fejl_skrives_som_samme_evidens_uden_at_dublere_en_sen_fejl(isolated_runtime, monkeypatch):
    from core.runtime import db_core
    from core.services.flade_late_tickets import mark_active_failure
    from core.services.flade_late_followup import deliver
    uid, workspace, sid, [(scope, conn_id, ticket)], auth, _ = _opsaet(monkeypatch)
    # tickets for en aktiv-tur-fejl: observation sat af flade_ack_authority, ingen kontekst endnu → ingen note
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        conn.execute("UPDATE flade_late_tickets SET observation='render_failed'")
    assert _sektion(uid, workspace, sid) is None
    assert mark_active_failure(scope, [('surface-0', {'type': 'stats', 'title': 'Salg 0'}), ('findes-ikke', {})]) == 1
    tekst = _sektion(uid, workspace, sid)
    assert 'type=stats' in tekst and 'uafklaret under turen' in tekst and tekst.count('- flade ') == 1
    assert mark_active_failure(scope, [('surface-0', {'type': 'andet'})]) == 0          # skriver kun én gang (ingen overskrivning/duplet)
    assert _sektion(uid, workspace, sid).count('- flade ') == 1
    assert mark_active_failure(RunScope('anden', workspace, sid, scope.run), [('surface-0', {})]) == 0   # andet scope rammer intet


@pytest.mark.parametrize('late', [False, True])
def test_feedback_hoerer_til_en_brugertur_efter_fejlen(isolated_runtime, monkeypatch, late):
    from core.runtime import db_core
    from core.services import chat_sessions
    from core.services.flade_late_tickets import mark_active_failure
    from core.services.flade_late_followup import deliver

    uid, workspace, sid, [(scope, connection, ticket)], auth, _ = _opsaet(monkeypatch)
    if late:
        # En forsinket kvittering til en ældre besked er stadig ny evidens.
        for i in range(2):
            chat_sessions.append_chat_message(session_id=sid, role='user', content=f'Tidligere {i}')
        assert deliver(auth, scope, connection, ticket) == 'accepted'
    else:
        with sqlite3.connect(str(db_core.DB_PATH)) as conn:
            conn.execute("UPDATE flade_late_tickets SET observation='render_failed'")
        assert mark_active_failure(scope, [('surface-0', {'type': 'stats'})]) == 1

    chat_sessions.append_chat_message(session_id=sid, role='user', content='Næste')
    first = _sektion(uid, workspace, sid)
    assert first and first == _sektion(uid, workspace, sid)
    chat_sessions.append_chat_message(session_id=sid, role='user', content='Senere')
    assert _sektion(uid, workspace, sid) is None


def test_active_render_notice_markerer_kun_naar_fejlen_er_uafklaret(monkeypatch):
    from types import SimpleNamespace
    from core.services import flade_active_recovery as rec
    set_ = []
    monkeypatch.setattr('core.services.flade_late_tickets.mark_active_failure', lambda scope, surfaces: set_.append((scope.run, surfaces)) or 1)
    monkeypatch.setattr('core.services.flade_render_ack_state.enabled', lambda: True)
    run = SimpleNamespace(user_id='u1', session_id='s', run_id='r')
    turn = SimpleNamespace(render_surface_ids={'surf1'}, render_surface_meta={'surf1': {'type': 'comparison', 'title': 'A mod B'}},
                           render_feedback=rec.RenderFeedback(reported={'surf1': 1}, attempted=True, handled=True))
    assert rec.active_render_notice(run, turn) == '' and set_ == []                       # håndteret: ingen evidens til næste tur
    turn.render_feedback.handled, turn.render_feedback.unresolved = False, True
    assert rec.active_render_notice(run, turn) == rec.ACTIVE_UNKNOWN
    assert set_ == [('r', [('surf1', {'type': 'comparison', 'title': 'A mod B'})])]


def test_uafklaret_aktiv_fejl_overlever_at_genopretningen_er_forbrugt_men_kan_ikke_give_en_sen_dublet(isolated_runtime, monkeypatch):
    """finish(terminal=False) (= den aktive genopretning er forbrugt) slettede alle raekker; en uafklaret fejl med failure_context beholdes som terminal evidens."""
    from core.runtime import db_core
    from core.services.flade_late_followup import deliver
    from core.services.flade_late_tickets import finish, mark_active_failure
    uid, workspace, sid, [(scope, conn_id, ticket)], auth, _ = _opsaet(monkeypatch)
    # _opsaet har allerede kaldt finish(terminal=True); gen-aabn raekken som aktiv/ikke-terminal for at efterligne mellemtilstanden
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        conn.execute("UPDATE flade_late_tickets SET terminal=0, observation='render_failed', followup_id=''")
    assert mark_active_failure(scope, [('surface-0', {'type': 'comparison', 'title': 'A mod B'})]) == 1
    assert finish(scope, conn_id, terminal=False)
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        terminal, followup, ctx = conn.execute('SELECT terminal, followup_id, failure_context FROM flade_late_tickets').fetchone()
    assert terminal == 1 and followup == '' and '"via":"aktiv"' in ctx and 'comparison' in ctx     # ingen sentinel i followup_id (se test nedenfor)
    assert 'uafklaret under turen' in _sektion(uid, workspace, sid)
    assert deliver(auth, scope, conn_id, ticket) == 'rejected'                      # ingen sen dublet-notits oven i den aktive


def test_finish_ikke_terminal_sletter_stadig_raekker_uden_evidens(isolated_runtime, monkeypatch):
    from core.runtime import db_core
    from core.services.flade_late_tickets import finish
    uid, workspace, sid, [(scope, conn_id, ticket)], auth, _ = _opsaet(monkeypatch)
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        conn.execute("UPDATE flade_late_tickets SET terminal=0")
    assert finish(scope, conn_id, terminal=False)
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        assert conn.execute('SELECT COUNT(*) FROM flade_late_tickets').fetchone()[0] == 0


def test_udloebet_aktiv_fejl_raekke_ryddes_af_prune_og_laekker_ikke(isolated_runtime, monkeypatch):
    """En followup_id-sentinel ville have gjort raekken «durable projection work» for evigt (`_prune_locked`); contexten alene goer det ikke."""
    from core.runtime import db_core
    from core.services.flade_late_tickets import finish, mark_active_failure, prune_expired
    uid, workspace, sid, [(scope, conn_id, ticket)], auth, _ = _opsaet(monkeypatch)
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        conn.execute("UPDATE flade_late_tickets SET terminal=0, observation='render_failed', followup_id=''")
    assert mark_active_failure(scope, [('surface-0', {'type': 'stats'})]) == 1
    assert finish(scope, conn_id, terminal=False)
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        assert conn.execute('SELECT COUNT(*) FROM flade_late_tickets').fetchone()[0] == 1
        conn.execute('UPDATE flade_late_tickets SET expires=?', (time.time() - 1,))
    assert prune_expired() == 1
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        assert conn.execute('SELECT COUNT(*) FROM flade_late_tickets').fetchone()[0] == 0


def test_bevaret_aktiv_fejl_er_usynlig_for_sene_og_aktive_opslag(isolated_runtime, monkeypatch):
    """Invariant (tests/test_flade_ack_two_process.py): efter en forbrugt aktiv fejl maa ingen sen vej se ticketen. Den bevarede række er kun feedback-evidens."""
    import time as _t
    from core.runtime import db_core
    from core.services.flade_late_tickets import active_offer_authorized_locked, finish, lookup_evidence_locked, lookup_locked, mark_active_failure
    uid, workspace, sid, [(scope, conn_id, ticket)], auth, _ = _opsaet(monkeypatch)
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        assert lookup_locked(conn, scope, conn_id, ticket, now=_t.time()) is not None          # foer markering: synlig (terminal ticket)
        conn.execute("UPDATE flade_late_tickets SET terminal=0, observation='render_failed'")
    assert mark_active_failure(scope, [('surface-0', {'type': 'stats'})]) == 1
    assert finish(scope, conn_id, terminal=False)
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        assert conn.execute('SELECT COUNT(*) FROM flade_late_tickets').fetchone()[0] == 1       # bevaret som evidens til naeste tur …
        assert lookup_locked(conn, scope, conn_id, ticket, now=_t.time()) is None               # … men usynlig for sene opslag
        assert lookup_evidence_locked(conn, scope, conn_id, ticket, now=_t.time()) is None
        assert active_offer_authorized_locked(conn, scope, conn_id, ticket, now=_t.time()) is False
    assert 'uafklaret under turen' in _sektion(uid, workspace, sid)                              # og stadig synlig for feedback-sektionen
