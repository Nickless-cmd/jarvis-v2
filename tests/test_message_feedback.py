"""Ros og ris — og hvad de bliver til."""
from datetime import UTC, datetime, timedelta

import pytest

from core.services import message_feedback as mf


@pytest.fixture(autouse=True)
def rent():
    mf._nulstil_for_tests()


def test_en_stemme_gemmes(isolated_runtime):
    assert mf.sæt_stemme(message_id="m1", vote="up")["vote"] == "up"
    assert [p["vote"] for p in mf.ugennemgåede()] == ["up"]


def test_samme_besked_taeller_ÉN_gang(isolated_runtime):
    # Uden det ville et dobbelttryk give et review en styrke der ikke var der.
    mf.sæt_stemme(message_id="m1", user_id="u", vote="up")
    mf.sæt_stemme(message_id="m1", user_id="u", vote="down")
    poster = mf.ugennemgåede()
    assert len(poster) == 1 and poster[0]["vote"] == "down"


def test_at_FORTRYDE_sletter_frem_for_at_gemme_tomt(isolated_runtime):
    # En stemme man har taget tilbage er ikke data om noget, og maa ikke
    # taelle med som «neutral».
    mf.sæt_stemme(message_id="m1", user_id="u", vote="up")
    mf.sæt_stemme(message_id="m1", user_id="u", vote="")
    assert mf.ugennemgåede() == []


def test_ugyldig_stemme_afvises(isolated_runtime):
    assert mf.sæt_stemme(message_id="m1", vote="måske")["status"] == "error"
    assert mf.sæt_stemme(message_id="", vote="up")["status"] == "error"


def test_review_prompten_beder_om_en_DOM_ikke_et_referat():
    # Uden det tredje udfald bliver alt til en lektie, og listen bliver
    # ubrugelig.
    t = mf.byg_review_prompt([
        {"vote": "up", "created_at": "2026-09-01T00:00:00", "uddrag": "godt svar"},
        {"vote": "down", "created_at": "2026-09-02T00:00:00", "uddrag": "forkert"},
    ])
    assert "LEKTIE" in t and "OVERVEJELSE" in t and "STØJ" in t
    assert "1 tommel op, 1 tommel ned" in t
    assert "godt svar" in t and "forkert" in t


def test_tikket_TIER_naar_der_intet_er(isolated_runtime, monkeypatch):
    # En maanedlig paamindelse om nul stemmer laerer én at ignorere den.
    kaldt = []
    import core.services.self_wakeup as sw
    monkeypatch.setattr(sw, "schedule_self_wakeup", lambda **k: kaldt.append(k) or {"status": "ok"})
    ud = mf.tick_feedback_review()
    assert ud["planlagt"] is False and kaldt == []


def test_tikket_planlaegger_en_WAKEUP_naar_der_ER_noget(isolated_runtime, monkeypatch):
    # En prompt-sektion der aldrig laeses er husets hyppigste fejl; en wakeup
    # giver ham en rigtig tur at taenke i.
    #
    # 12/11-2026: signalet gaar gennem INDBakken — den ene vaekker. Foer
    # bookede kilden selv en wakeup, og to kilder i samme vindue kunne ikke
    # se hinanden.
    kaldt = []
    import core.services.wake_gateway as gw
    monkeypatch.setattr(gw, "anmod_om_vaekning",
                        lambda **k: kaldt.append(k) or {"status": "queued", "grund": "ny_post"})
    mf.sæt_stemme(message_id="m1", vote="down")
    ud = mf.tick_feedback_review()
    assert ud == {"planlagt": True, "antal": 1}
    assert len(kaldt) == 1 and "LEKTIE" in kaldt[0]["tekst"]
    assert kaldt[0]["kilde"] == "message_feedback"
    # ... og de er nu gennemgaaet.
    assert mf.ugennemgåede() == []


def test_kadencen_holder_en_maaned(isolated_runtime, monkeypatch):
    import core.services.wake_gateway as gw
    monkeypatch.setattr(gw, "anmod_om_vaekning",
                        lambda **k: {"status": "queued", "grund": "ny_post"})
    mf.sæt_stemme(message_id="m1", vote="up")
    assert mf.tick_feedback_review()["planlagt"] is True
    mf.sæt_stemme(message_id="m2", vote="up")
    nu = datetime.now(UTC)
    assert mf.tick_feedback_review(nu + timedelta(days=29))["grund"] == "kadence"
    assert mf.tick_feedback_review(nu + timedelta(days=31))["planlagt"] is True


def test_en_AFVIST_wakeup_efterlader_stemmerne_ugennemgaaede(isolated_runtime, monkeypatch):
    # Markerede vi foer, ville maanedens stemmer forsvinde uden at nogen saa dem.
    import core.services.wake_gateway as gw
    monkeypatch.setattr(gw, "anmod_om_vaekning",
                        lambda **k: {"status": "rejected", "grund": "ingen_bruger"})
    mf.sæt_stemme(message_id="m1", vote="up")
    assert mf.tick_feedback_review()["planlagt"] is False
    assert len(mf.ugennemgåede()) == 1


def test_uret_saettes_OGSAA_naar_der_intet_var(isolated_runtime, monkeypatch):
    # Ellers ville en tom maaned betyde et databaseopslag ved HVERT tick
    # resten af maaneden.
    import core.services.wake_gateway as gw
    monkeypatch.setattr(gw, "anmod_om_vaekning",
                        lambda **k: {"status": "queued", "grund": "ny_post"})
    assert mf.tick_feedback_review()["grund"] == "ingen stemmer"
    mf.sæt_stemme(message_id="m1", vote="up")
    assert mf.tick_feedback_review()["grund"] == "kadence"


def test_tikket_er_KOBLET_PAA_kadencen():
    """Mekanismen findes-kalderen-mangler er husets hyppigste fejl.

    Et tick ingen kalder koerer aldrig - og tavshed ligner «ingen stemmer».
    """
    import inspect
    from core.services import cluster_daemon_families as f
    kilde = inspect.getsource(f)
    assert '("feedback_review", _infra_feedback_review_live)' in kilde
    assert "from core.services.message_feedback import tick_feedback_review" in kilde


def test_ruten_er_KOBLET_PAA_servicen():
    import inspect
    from apps.api.jarvis_api.routes import chat
    kilde = inspect.getsource(chat.chat_message_feedback)
    assert "sæt_stemme(" in kilde
    assert "current_user_id()" in kilde   # stemmen hoerer til EN bruger


def test_stemmer_for_session_laeser_kun_brugerens_stemmer_i_sessionen(isolated_runtime):
    mf.sæt_stemme(message_id="m1", session_id="s1", user_id="u1", vote="up")
    mf.sæt_stemme(message_id="m2", session_id="s1", user_id="u1", vote="down")
    mf.sæt_stemme(message_id="m1", session_id="s1", user_id="u2", vote="down")
    mf.sæt_stemme(message_id="m3", session_id="s2", user_id="u1", vote="up")

    assert mf.stemmer_for_session(session_id="s1", user_id="u1") == {"m1": "up", "m2": "down"}
    assert mf.stemmer_for_session(session_id="s1", user_id="u2") == {"m1": "down"}

    mf.sæt_stemme(message_id="m2", session_id="s1", user_id="u1", vote="")
    assert mf.stemmer_for_session(session_id="s1", user_id="u1") == {"m1": "up"}


def test_session_feedback_ruten_returnerer_stemmer_for_aktuel_bruger(isolated_runtime, monkeypatch):
    from apps.api.jarvis_api.routes import chat
    import core.identity.workspace_context as wc

    monkeypatch.setattr(chat, "_kraev_adgang", lambda sid: None)
    monkeypatch.setattr(wc, "current_user_id", lambda: "bjorn")

    _feedback_message("m1", "s1", "bjorn")
    ud = chat.chat_message_feedback("m1", chat.MessageFeedbackRequest(vote="up", session_id="s1"))
    assert ud == {"status": "ok", "vote": "up"}
    assert chat.chat_session_feedback("s1") == {"votes": {"m1": "up"}}

    # Fortryd sletter rækken og reload ser tomt map.
    ud2 = chat.chat_message_feedback("m1", chat.MessageFeedbackRequest(vote="", session_id="s1"))
    assert ud2 == {"status": "ok", "vote": ""}
    assert chat.chat_session_feedback("s1") == {"votes": {}}


def _feedback_message(mid, sid, uid, role='assistant'):
    from core.runtime.db import connect
    with connect() as conn:
        conn.execute("INSERT OR IGNORE INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id) VALUES (?,?,?,?,?)", (sid,'Fixture','2026-12-09','2026-12-09',uid))
        conn.execute("INSERT INTO chat_messages (message_id,session_id,role,content,user_id,created_at) VALUES (?,?,?,?,?,?)", (mid,sid,role,'Fixture',uid,'2026-12-09'))
        conn.commit()


@pytest.mark.parametrize('vote', ['up', 'down', ''])
def test_feedback_cannot_target_another_users_message(isolated_runtime, monkeypatch, vote):
    from fastapi import HTTPException
    from apps.api.jarvis_api.routes import chat
    import core.identity.workspace_context as wc
    monkeypatch.setattr(wc, 'current_user_id', lambda: 'attacker')
    monkeypatch.setattr(wc, 'current_role', lambda: 'user')
    _feedback_message('foreign', 'foreign-session', 'victim')
    mf.sæt_stemme(message_id='foreign', session_id='foreign-session', user_id='attacker', vote='up')
    with pytest.raises(HTTPException) as exc:
        chat.chat_message_feedback('foreign', chat.MessageFeedbackRequest(vote=vote, session_id='own-session'))
    assert exc.value.status_code == 403
    assert mf.stemmer_for_session(session_id='foreign-session', user_id='attacker') == {'foreign': 'up'}


def test_feedback_uses_message_session_when_client_omits_it(isolated_runtime, monkeypatch):
    from apps.api.jarvis_api.routes import chat
    import core.identity.workspace_context as wc
    monkeypatch.setattr(wc, 'current_user_id', lambda: 'reader')
    monkeypatch.setattr(wc, 'current_role', lambda: 'user')
    _feedback_message('actual', 'actual-session', 'reader')
    assert chat.chat_message_feedback('actual', chat.MessageFeedbackRequest(vote='up'))['status'] == 'ok'
    assert mf.ugennemgåede()[0]['session_id'] == 'actual-session'


@pytest.mark.parametrize('target,role,sid,status', [('absent',None,'',404), ('user','user','s',400), ('tool','tool','s',400), ('answer','assistant','wrong',400)])
def test_feedback_rejects_missing_wrong_role_or_forged_session(isolated_runtime, monkeypatch, target, role, sid, status):
    from fastapi import HTTPException
    from apps.api.jarvis_api.routes import chat
    import core.identity.workspace_context as wc
    monkeypatch.setattr(wc, 'current_user_id', lambda: 'reader')
    monkeypatch.setattr(wc, 'current_role', lambda: 'user')
    if role:
        _feedback_message(target, 's', 'reader', role)
    with pytest.raises(HTTPException) as exc:
        chat.chat_message_feedback(target, chat.MessageFeedbackRequest(vote='up', session_id=sid))
    assert exc.value.status_code == status
    assert mf.ugennemgåede() == []


def test_feedback_requires_authenticated_actor(isolated_runtime, monkeypatch):
    from fastapi import HTTPException
    from apps.api.jarvis_api.routes import chat
    import core.identity.workspace_context as wc
    monkeypatch.setattr(wc, 'current_user_id', lambda: '')
    _feedback_message('answer', 's', 'reader')
    with pytest.raises(HTTPException) as exc:
        chat.chat_message_feedback('answer', chat.MessageFeedbackRequest(vote='up'))
    assert exc.value.status_code == 401
    assert mf.ugennemgåede() == []


def test_reaktioner_bruger_en_feedbackrække_og_kan_skiftes_og_fjernes(isolated_runtime):
    # ZWJ (👨‍💻) and variation-selector (❤️) sequences are accepted as one
    # curated grapheme; adjacent reactions and arbitrary text are not.
    assert mf.sæt_reaktion(message_id='m', session_id='s', user_id='u', reaction='👨‍💻')['reaction'] == '👨‍💻'
    assert mf.reaktioner_for_session(session_id='s', user_id='u') == {'m': '👨‍💻'}
    assert mf.sæt_reaktion(message_id='m', session_id='s', user_id='u', reaction='❤️')['reaction'] == '❤️'
    assert mf.reaktioner_for_session(session_id='s', user_id='u') == {'m': '❤️'}
    assert mf.sæt_reaktion(message_id='m', session_id='s', user_id='u', reaction='')['reaction'] == ''
    assert mf.reaktioner_for_session(session_id='s', user_id='u') == {}
    assert mf.sæt_reaktion(message_id='m', session_id='s', user_id='u', reaction='😄😂')['status'] == 'error'
    assert mf.sæt_reaktion(message_id='m', session_id='s', user_id='u', reaction='hej')['status'] == 'error'


def test_reaktioners_historik_er_versionsbundet_idempotent_og_tombstoned(isolated_runtime):
    first = mf.sæt_reaktion(message_id='m', session_id='s', user_id='u', reaction='😂')
    again = mf.sæt_reaktion(message_id='m', session_id='s', user_id='u', reaction='😂')
    replaced = mf.sæt_reaktion(message_id='m', session_id='s', user_id='u', reaction='🤔')
    removed = mf.sæt_reaktion(message_id='m', session_id='s', user_id='u', reaction='')
    history = mf.reaktionshistorik_for_session(session_id='s', user_id='u')

    assert (first['revision'], first['event_kind'], first['changed']) == (1, 'set', True)
    assert (again['revision'], again['changed']) == (1, False)
    assert (replaced['revision'], replaced['event_kind']) == (2, 'replace')
    assert (removed['revision'], removed['event_kind'], removed['reaction']) == (3, 'retract', '')
    assert [row['revision'] for row in history] == [1, 2, 3]
    assert [row['event_kind'] for row in history] == ['set', 'replace', 'retract']
    assert all(row['scope_user_id'] == row['actor_id'] == 'u' for row in history)
    assert all(row['direction'] == 'human_to_jarvis' for row in history)
    assert all('uddrag' not in row and 'content' not in row for row in history)


def test_samtidige_skift_faar_entydige_revisioner(isolated_runtime):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    mf.sæt_reaktion(message_id='m', session_id='s', user_id='u', reaction='🙂')
    barriere = Barrier(2)

    def skift(emoji):
        barriere.wait(timeout=2)
        return mf.sæt_reaktion(message_id='m', session_id='s', user_id='u', reaction=emoji)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(skift, ['😂', '🤔']))
    revisions = sorted(result['revision'] for result in results)
    history = mf.reaktionshistorik_for_session(session_id='s', user_id='u')
    assert revisions == [2, 3]
    assert [row['revision'] for row in history] == [1, 2, 3]


def test_reaktionshistorik_foelger_brugerens_samtale_og_fjernes_med_sessionen(isolated_runtime):
    _feedback_message('answer', 's', 'u')
    mf.sæt_reaktion(message_id='answer', session_id='s', user_id='u', reaction='😂')
    mf.sæt_reaktion(message_id='answer', session_id='s', user_id='other', reaction='🤔')
    assert len(mf.reaktionshistorik_for_session(session_id='s', user_id='u')) == 1
    assert mf.reaktionshistorik_for_session(session_id='s', user_id='other')[0]['reaction'] == '🤔'

    from core.services.chat_sessions import delete_chat_session
    assert delete_chat_session('s') is True
    assert mf.reaktionshistorik_for_session(session_id='s', user_id='u') == []
    assert mf.reaktionshistorik_for_session(session_id='s', user_id='other') == []


def test_jarvis_udtryk_holdes_adskilt_fra_menneskelig_feedback(isolated_runtime):
    _feedback_message('user-message', 's', 'u', role='user')
    first = mf.registrer_jarvis_reaktion(
        message_id='user-message', session_id='s', scope_user_id='u', reaction='😄',
    )
    retry = mf.registrer_jarvis_reaktion(
        message_id='user-message', session_id='s', scope_user_id='u', reaction='😄',
    )
    human = mf.reaktionshistorik_for_session(session_id='s', user_id='u')
    assistant = mf.reaktionshistorik_for_session(session_id='s', user_id='u', actor_kind='assistant')

    assert first['event_kind'] == 'set' and first['changed'] is True
    assert retry['changed'] is False
    assert human == []
    assert len(assistant) == 1 and assistant[0]['direction'] == 'jarvis_to_human'
    assert assistant[0]['actor_id'] == 'jarvis'
    assert mf.ugennemgåede() == []

    wrong_scope = mf.registrer_jarvis_reaktion(
        message_id='user-message', session_id='s', scope_user_id='other', reaction='😂',
    )
    assert wrong_scope['status'] == 'error'


def test_reaktioner_er_brugerscoped_og_gaar_ikke_i_tommelfingerreview(isolated_runtime):
    mf.sæt_reaktion(message_id='m', session_id='s', user_id='u1', reaction='😂')
    mf.sæt_reaktion(message_id='m', session_id='s', user_id='u2', reaction='🤔')
    assert mf.reaktioner_for_session(session_id='s', user_id='u1') == {'m': '😂'}
    assert mf.reaktioner_for_session(session_id='s', user_id='u2') == {'m': '🤔'}
    assert mf.ugennemgåede() == []


def test_reaktionsrute_tjekker_login_ejerskab_rolle_og_session(isolated_runtime, monkeypatch):
    from fastapi import HTTPException
    from apps.api.jarvis_api.routes import chat
    import core.identity.workspace_context as wc
    monkeypatch.setattr(wc, 'current_user_id', lambda: 'reader')
    monkeypatch.setattr(wc, 'current_role', lambda: 'user')
    _feedback_message('answer', 's', 'reader')
    assert chat.chat_message_reaction('answer', chat.MessageReactionRequest(reaction='😂')) == {
        'status': 'ok', 'reaction': '😂', 'revision': 1}
    assert chat.chat_session_reactions('s') == {'reactions': {'answer': '😂'}}
    with pytest.raises(HTTPException) as exc:
        chat.chat_message_reaction('answer', chat.MessageReactionRequest(reaction='🤔', session_id='other'))
    assert exc.value.status_code == 400
    _feedback_message('user-message', 's', 'reader', role='user')
    with pytest.raises(HTTPException) as exc:
        chat.chat_message_reaction('user-message', chat.MessageReactionRequest(reaction='😂'))
    assert exc.value.status_code == 400
    with pytest.raises(HTTPException) as exc:
        chat.chat_message_reaction('missing', chat.MessageReactionRequest(reaction='😂'))
    assert exc.value.status_code == 404


def test_reaktionsruter_er_koblet_paa_chat_router_en_gang():
    from apps.api.jarvis_api.routes import chat
    for path, method, handler in [
        ('/chat/messages/{message_id}/reaction', 'POST', chat.chat_message_reaction),
        ('/chat/sessions/{session_id}/reactions', 'GET', chat.chat_session_reactions),
    ]:
        routes = [r for r in chat.router.routes if r.path == path and method in r.methods]
        assert len(routes) == 1 and routes[0].endpoint is handler


def test_feedback_routes_remain_registered_once():
    from apps.api.jarvis_api.routes import chat
    for path, method, handler in [
        ('/chat/messages/{message_id}/feedback', 'POST', chat.chat_message_feedback),
        ('/chat/sessions/{session_id}/feedback', 'GET', chat.chat_session_feedback),
    ]:
        routes = [r for r in chat.router.routes if r.path == path and method in r.methods]
        assert len(routes) == 1
        assert routes[0].endpoint is handler


def test_assistant_projection_is_scoped_latest_and_retractable(isolated_runtime):
    _feedback_message('user-expression', 's', 'u', role='user')
    def react(emoji):
        return mf.registrer_jarvis_reaktion(message_id='user-expression', session_id='s',
                                          scope_user_id='u', reaction=emoji)
    react('😄')
    react('🤔')
    assert mf.jarvis_reaktioner_for_session(session_id='s', user_id='u') == {'user-expression': '🤔'}
    assert mf.jarvis_reaktioner_for_session(session_id='other', user_id='u') == {}
    assert mf.jarvis_reaktioner_for_session(session_id='s', user_id='other') == {}
    assert mf.jarvis_reaktioner_for_session(session_id='s', user_id='') == {}
    assert mf.reaktioner_for_session(session_id='s', user_id='u') == {}
    react('')
    assert mf.jarvis_reaktioner_for_session(session_id='s', user_id='u') == {}


def test_reaction_compare_and_swap_rejects_stale_client(isolated_runtime):
    _feedback_message('cas', 's', 'u')
    args = dict(message_id='cas', session_id='s', user_id='u')
    first = mf.sæt_reaktion(**args, reaction='😂', expected_revision=0)
    assert first['revision'] == 1
    assert mf.sæt_reaktion(**args, reaction='🤔', expected_revision=0)['status'] == 'conflict'
    assert mf.reaction_state_for_session(session_id='s', user_id='u') == {'reactions': {'cas':'😂'}, 'revisions': {'cas':1}}
    assert mf.sæt_reaktion(**args, reaction='', expected_revision=1)['revision'] == 2
    assert mf.sæt_reaktion(**args, reaction='😂', expected_revision=1)['status'] == 'conflict'
    assert mf.reaction_state_for_session(session_id='s', user_id='u') == {'reactions': {}, 'revisions': {'cas':2}}
    assert mf.reaction_state_for_session(session_id='s', user_id='other') == {'reactions': {}, 'revisions': {}}


def test_reaction_state_route_scope_and_conflict(isolated_runtime, monkeypatch):
    from fastapi import HTTPException
    from apps.api.jarvis_api.routes import chat_feedback as route
    import core.identity.workspace_context as wc
    monkeypatch.setattr(wc, 'current_user_id', lambda: 'u')
    monkeypatch.setattr(wc, 'current_role', lambda: 'user')
    _feedback_message('versioned', 's', 'u')
    route.chat_message_reaction('versioned', route.MessageReactionRequest(reaction='😂', expected_revision=0))
    with pytest.raises(HTTPException) as conflict:
        route.chat_message_reaction('versioned', route.MessageReactionRequest(reaction='🤔', expected_revision=0))
    assert conflict.value.status_code == 409
    assert route.chat_session_reaction_state('s')['revisions'] == {'versioned':1}
    monkeypatch.setattr(wc, 'current_user_id', lambda: 'other')
    with pytest.raises(HTTPException) as forbidden:
        route.chat_session_reaction_state('s')
    assert forbidden.value.status_code in {403,404}
    monkeypatch.setattr(wc, 'current_user_id', lambda: '')
    with pytest.raises(HTTPException) as unauthorized:
        route.chat_session_reaction_state('s')
    assert unauthorized.value.status_code == 401


def test_legacy_reaction_without_lineage_survives_versioned_read(isolated_runtime):
    from core.runtime.db import connect
    _feedback_message('legacy','s','u')
    with connect() as conn:
        mf._sikr_tabel(conn)
        conn.execute("INSERT INTO message_feedback(message_id,session_id,user_id,vote,reaction,created_at) VALUES ('legacy','s','u','','😂','2026-12-09')")
        conn.commit()
    assert mf.reaction_state_for_session(session_id='s',user_id='u') == {'reactions':{'legacy':'😂'},'revisions':{'legacy':0}}
    assert mf.sæt_reaktion(message_id='legacy',session_id='s',user_id='u',reaction='🤔',expected_revision=0)['revision']==1
