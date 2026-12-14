"""Regressionstests for GPT's PR #29-review (P1, kontekst) — opsamlingen.

Tester ``samle_svar_kontekst`` end-to-end mod stubbede services, ikke kun
``SvarKontekst``-objekter med pre-set flags: pointen er at opsamlingen selv
— forankring på message_id, vindues-beskæring, trailing bruger-rækker og
go-ahead-invitation — opfører sig fail-closed.

Stubs: alle services ``samle_svar_kontekst`` importerer lazily, lægges i
``sys.modules`` før kaldet. Rækker er dicts som
``recent_chat_session_messages`` returnerer dem: ældste-først, sidste N
rækker, ``compact_marker`` filtreret fra. ``message_id`` er den
persisterede indkommende besked.
"""

import sys
import types

import pytest

from core.services import reply_decision as rd


def _raekke(message_id, role, content=""):
    return {"message_id": message_id, "role": role, "content": content,
            "created_at": "", "user_id": "", "reasoning_content": ""}


def _moduler(rækker, **overrides):
    """Byg stub-moduler til alle services samle_svar_kontekst bruger."""
    mods = {}

    chat_sessions = types.ModuleType("core.services.chat_sessions")
    chat_sessions.recent_chat_session_messages = lambda sid, limit=12: list(rækker)
    mods["core.services.chat_sessions"] = chat_sessions

    approval = types.ModuleType("core.services.approval_runtime")
    approval.pending_for_session = lambda sid: overrides.get("pending", None)
    approval.udloeb_tid = lambda kort: ""
    mods["core.services.approval_runtime"] = approval

    plan = types.ModuleType("core.services.plan_mode")
    plan.session_plan_mode = lambda sid, fail_closed=True: False
    mods["core.services.plan_mode"] = plan

    runlog = types.ModuleType("core.services.run_event_log")
    runlog.active_run_for_session = lambda sid: overrides.get("aktivt_run", None)
    mods["core.services.run_event_log"] = runlog

    inflight = types.ModuleType("core.services.in_flight_runs")
    inflight.levende_koersler = lambda session_id=None, **kw: overrides.get("levende", [])
    mods["core.services.in_flight_runs"] = inflight

    side = types.ModuleType("core.services.side_tasks")
    side.arbejds_session_for = lambda sid: None
    mods["core.services.side_tasks"] = side

    wake = types.ModuleType("core.services.self_wakeup")
    wake.list_wakeups = lambda status=None, limit=30: overrides.get("wakeups", [])
    mods["core.services.self_wakeup"] = wake

    return mods


@pytest.fixture
def stubbet(monkeypatch):
    """Fixture-fabrik: kald stubbet(rækker, **overrides) for at installere stubs."""
    def _installer(rækker, **overrides):
        for navn, mod in _moduler(rækker, **overrides).items():
            monkeypatch.setitem(sys.modules, navn, mod)
    return _installer


def _samle(session_id="chat-test", message_id="m-ny"):
    return rd.samle_svar_kontekst(session_id, message_id=message_id)


# --- GPT P1: spørgsmål uden for vinduet (7+ rækker) --------------------------

def test_spoergsmaal_uden_for_vinduet_giver_ukendt(stubbet):
    # Fuld historik (8 rækker): spørgsmålet ligger i den ældste række og
    # falder uden for limit=6-vinduet. Læsningen returnerer de sidste 6.
    stubbet([
        _raekke("m1", "assistant", "Jeg venter stadig."),
        _raekke("m2", "assistant", "Sig til."),
        _raekke("m3", "assistant", "Jeg er her."),
        _raekke("m4", "assistant", "Tag dig god tid."),
        _raekke("m5", "assistant", "Ingen hast."),
        _raekke("m-ny", "user", "perfekt"),
    ])
    ctx = _samle()
    assert ctx.ukendt is True
    assert rd.decide_reply("perfekt", enabled=True, context=ctx).reply is True


def test_lang_sidste_tur_i_vinduet_med_spoergsmaal_svarer(stubbet):
    # Spørgsmålet ER i vinduet (6 rækker), og turen er afgrænset af en
    # ældre bruger-række ved index 0 — komplet læsning, ingen beskæring.
    stubbet([
        _raekke("m0", "user", "hej"),
        _raekke("m1", "assistant", "Skal jeg fortsætte?"),
        _raekke("m2", "assistant", "Jeg venter."),
        _raekke("m3", "assistant", "Sig til."),
        _raekke("m4", "assistant", "Tag dig god tid."),
        _raekke("m-ny", "user", "perfekt"),
    ])
    ctx = _samle()
    assert ctx.ukendt is False
    assert ctx.spoergsmaal_afventer is True
    assert rd.decide_reply("perfekt", enabled=True, context=ctx).reply is True


def test_kort_sidste_tur_med_spoergsmaal_svarer(stubbet):
    # Samme spørgsmål, men turen er komplet inden for vinduet (færre end
    # 6 rækker, afgrænset af en ældre bruger-række).
    stubbet([
        _raekke("m0", "user", "hej"),
        _raekke("m1", "assistant", "Skal jeg fortsætte?"),
        _raekke("m-ny", "user", "perfekt"),
    ])
    ctx = _samle()
    assert ctx.ukendt is False
    assert ctx.spoergsmaal_afventer is True
    assert rd.decide_reply("perfekt", enabled=True, context=ctx).reply is True


# --- GPT P1: første besked "perfekt" ------------------------------------------

def test_foerste_besked_tom_historik_er_ukendt(stubbet):
    # Læsningen returnerer ingen rækker overhovedet: ankeret findes ikke,
    # så historikken kan ikke bevises at dække den indkommende besked.
    stubbet([])
    ctx = _samle()
    assert ctx.ukendt is True
    assert rd.decide_reply("perfekt", enabled=True, context=ctx).reply is True


def test_foerste_besked_forankret_er_ren_kontekst(stubbet):
    # Eneste række er den indkommende besked selv: læsningen beviste at
    # sessionen starter her — ingen forrige tur, intet venter.
    stubbet([_raekke("m-ny", "user", "perfekt")])
    ctx = _samle()
    assert ctx.ukendt is False
    assert ctx.veto_aarsag() is None
    assert rd.decide_reply("perfekt", enabled=True, context=ctx).reply is False


def test_anker_mangler_i_historikken_er_ukendt(stubbet):
    # Rækkerne dækker ikke den indkommende besked (andet message_id):
    # forankringen fejler, så der svares.
    stubbet([
        _raekke("m0", "user", "hej"),
        _raekke("m1", "assistant", "Her er rapporten."),
        _raekke("m-x", "user", "tak"),
    ])
    ctx = _samle()
    assert ctx.ukendt is True
    assert rd.decide_reply("perfekt", enabled=True, context=ctx).reply is True


def test_nyere_raekker_end_ankeret_er_ukendt(stubbet):
    # Historikken er løbet videre efter den indkommende besked: stale.
    stubbet([
        _raekke("m0", "user", "hej"),
        _raekke("m1", "assistant", "Her er rapporten."),
        _raekke("m-ny", "user", "perfekt"),
        _raekke("m2", "user", "og hvad så?"),
    ])
    ctx = _samle()
    assert ctx.ukendt is True
    assert rd.decide_reply("perfekt", enabled=True, context=ctx).reply is True


# --- GPT P1: flere ubesvarede bruger-rækker ----------------------------------

def test_flere_trailing_bruger_raekker_svarer(stubbet):
    # "send den til chefen" står ubesvaret før "perfekt": den tidligere
    # besked kan bære et mandat, som kvitteringen ikke dækker.
    stubbet([
        _raekke("m0", "assistant", "Her er rapporten."),
        _raekke("m1", "user", "send den til chefen"),
        _raekke("m-ny", "user", "perfekt"),
    ])
    ctx = _samle()
    assert ctx.ubesvaret_tidligere_besked is True
    assert rd.decide_reply("perfekt", enabled=True, context=ctx).reply is True


def test_een_trailing_bruger_raekke_er_ok(stubbet):
    # Kun den indkommende besked som trailing bruger-række: ingen
    # tidligere ubesvaret besked.
    stubbet([
        _raekke("m0", "assistant", "Her er rapporten."),
        _raekke("m-ny", "user", "perfekt"),
    ])
    ctx = _samle()
    assert ctx.ubesvaret_tidligere_besked is False
    assert rd.decide_reply("perfekt", enabled=True, context=ctx).reply is False


# --- GPT P1: go-ahead uden spørgsmålstegn ------------------------------------

def test_go_ahead_invitation_svarer(stubbet):
    # "Skriv perfekt når jeg må fortsætte" — ingen "?", men den næste
    # kvittering er et go-ahead, ikke en kvittering.
    stubbet([
        _raekke("m0", "assistant", "Skriv perfekt når jeg må fortsætte"),
        _raekke("m-ny", "user", "perfekt"),
    ])
    ctx = _samle()
    assert ctx.go_ahead_invitation is True
    assert rd.decide_reply("perfekt", enabled=True, context=ctx).reply is True


def test_almindeligt_udsagn_med_naar_spaerrer_ikke(stubbet):
    # "når" alene er ikke en invitation: mønstret er snævert, så en
    # almindelig sætning med "når" ikke spærrer stilhed.
    stubbet([
        _raekke("m0", "assistant", "Jeg kigger på det når jeg er færdig."),
        _raekke("m-ny", "user", "perfekt"),
    ])
    ctx = _samle()
    assert ctx.go_ahead_invitation is False
    assert rd.decide_reply("perfekt", enabled=True, context=ctx).reply is False


# --- GPT P1: DIL-valg ---------------------------------------------------------

def test_dil_valg_svarer(stubbet):
    # Sidste assistent-tur viser en interaktiv DIL-flade (Choice): den
    # næste besked kan være svaret på fladen, ikke en kvittering.
    stubbet([
        _raekke("m0", "assistant",
                'Vælg én:\n```jarvis-ui\n{"type":"choice","options":["A","B"]}\n```'),
        _raekke("m-ny", "user", "perfekt"),
    ])
    ctx = _samle()
    assert ctx.dil_valg_afventer is True
    assert rd.decide_reply("perfekt", enabled=True, context=ctx).reply is True


def test_dil_choices_flade_svarer(stubbet):
    # Jarvis' egen fladetype er `choices` (flertal, lille bogstav —
    # NativeRichBlock.tsx:25), ikke ChatGPT-skemaets `Choice`: knapperne
    # sender prompten som næste brugerbesked, så "perfekt" kan være
    # svaret på fladen. Regexen matchede før kun ental — dét hul lukkes her.
    stubbet([
        _raekke("m0", "assistant",
                'Vælg én:\n```jarvis-ui\n{"type":"choices","title":"Vælg","options":[{"label":"A","prompt":"A"}]}\n```'),
        _raekke("m-ny", "user", "perfekt"),
    ])
    ctx = _samle()
    assert ctx.dil_valg_afventer is True
    assert rd.decide_reply("perfekt", enabled=True, context=ctx).reply is True


def test_dil_beslutningsvalg_alias_svarer(stubbet):
    # `beslutningsvalg` er guardens accepterede alias for `choices`
    # (jarvis_ui_guard.py:1574) — modellen kan sende det i rækken.
    stubbet([
        _raekke("m0", "assistant",
                'Vælg én:\n```jarvis-ui\n{"type":"beslutningsvalg","options":[{"label":"A","prompt":"A"}]}\n```'),
        _raekke("m-ny", "user", "perfekt"),
    ])
    ctx = _samle()
    assert ctx.dil_valg_afventer is True
    assert rd.decide_reply("perfekt", enabled=True, context=ctx).reply is True


def test_dil_control_og_tool_spaerrer_ikke(stubbet):
    # `control` (slider, lokal state) og `tool` (knap der kører et tool)
    # afventer ikke et chatsvar — de er bevidst ikke med i vetoet.
    stubbet([
        _raekke("m0", "assistant",
                'Juster:\n```jarvis-ui\n{"type":"control","title":"Niveau","fields":[{"bind":"n","label":"Niveau"}]}\n```'),
        _raekke("m-ny", "user", "perfekt"),
    ])
    ctx = _samle()
    assert ctx.dil_valg_afventer is False
    assert rd.decide_reply("perfekt", enabled=True, context=ctx).reply is False


def test_dil_callout_spaerrer_ikke(stubbet):
    # En ren informationsflade (callout, ingen interaktive elementer) er
    # ikke et valg: den spærrer ikke stilhed.
    stubbet([
        _raekke("m0", "assistant",
                'Seneste runs:\n```jarvis-ui\n{"type":"callout","title":"Seneste runs"}\n```'),
        _raekke("m-ny", "user", "perfekt"),
    ])
    ctx = _samle()
    assert ctx.dil_valg_afventer is False
    assert rd.decide_reply("perfekt", enabled=True, context=ctx).reply is False


# --- GPT P1: aktivt run / wakeup via autoritative kilder ----------------------

def test_delt_journal_run_svarer_selv_uden_lokalt_run(stubbet):
    # Proces-lokal log er tom, men den DELTE journal har et levende run
    # i sessionen (api-processens tur set fra runtime-processen).
    stubbet([_raekke("m-ny", "user", "perfekt")],
            aktivt_run=None, levende=[{"run_id": "run-abc"}])
    ctx = _samle()
    assert ctx.aktivt_run is True
    assert rd.decide_reply("perfekt", enabled=True, context=ctx).reply is True


def test_wakeup_nr_31_findes_ikke_i_lille_vindue(stubbet):
    # 500 fyrede wakeups, den relevante er nr. 31 for en anden session —
    # med det store vindue findes den stadig; sessionfilteret sker i
    # Python EFTER læsningen, ikke før.
    wakeups = [{"session_id": "anden-session", "status": "fired"}
               for _ in range(30)]
    wakeups.append({"session_id": "chat-test", "status": "fired"})
    stubbet([_raekke("m-ny", "user", "perfekt")], wakeups=wakeups)
    ctx = _samle()
    assert ctx.fyret_vaekning_afventer is True
    assert rd.decide_reply("perfekt", enabled=True, context=ctx).reply is True


def test_wakeup_vindue_trunkeret_er_ukendt(stubbet):
    # Læsningen rammer vinduets grænse (500): den kan være trunkeret, så
    # konteksten er ukendt i stedet for "ingen wakeup".
    wakeups = [{"session_id": "anden-session", "status": "fired"}
               for _ in range(500)]
    stubbet([_raekke("m-ny", "user", "perfekt")], wakeups=wakeups)
    ctx = _samle()
    assert ctx.ukendt is True
    assert rd.decide_reply("perfekt", enabled=True, context=ctx).reply is True


def test_samle_uden_message_id_er_ukendt(stubbet):
    # Uden message_id kan opsamlingen ikke forankres — svar altid.
    stubbet([_raekke("m-ny", "user", "perfekt")])
    ctx = rd.samle_svar_kontekst("chat-test")
    assert ctx.ukendt is True
    assert rd.decide_reply("perfekt", enabled=True, context=ctx).reply is True
