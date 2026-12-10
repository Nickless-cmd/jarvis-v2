"""Regressionstests for GPT's PR #29-review (P1, reaktion) — præference.

Tester ``reaktion_er_tillaadt``: samme autoritative resolver som
``react_to_message`` bruger, men fail-closed. Den gamle API-kode
defaultede til True ved fejl eller manglende bruger-id og kunne dermed
ignorere et eksisterende opt-out.

Stubs: ``core.services.chat_flow_preferences`` lægges i ``sys.modules``
før kaldet (importeres lazily i ``reaktion_er_tillaadt``).
"""

import sys
import types

import pytest

from core.services import reply_decision as rd


@pytest.fixture
def praeference(monkeypatch):
    """Installer en stubbet get_chat_flow_state; returnér en setter.

    ``praeference(True)`` / ``praeference(False)`` styrer hvad resolven
    returnerer; ``praeference("fejl")`` får den til at kaste (DB-fejl).
    ``praeference.kaldt`` tæller kald — en manglende bruger-id må slet
    ikke kalde resolven (den ville ellers oprette en præference-række
    for et principal der ikke findes).
    """
    state = {"kaldt": 0, "vaerdi": True, "fejl": False}

    def _get(principal_id):
        state["kaldt"] += 1
        if state["fejl"]:
            raise RuntimeError("DB utilgængelig")
        return {"message_reactions_enabled": state["vaerdi"]}

    mod = types.ModuleType("core.services.chat_flow_preferences")
    mod.get_chat_flow_state = _get
    monkeypatch.setitem(sys.modules, "core.services.chat_flow_preferences", mod)

    def _saet(vaerdi):
        if vaerdi == "fejl":
            state["fejl"] = True
        else:
            state["fejl"] = False
            state["vaerdi"] = bool(vaerdi)

    _saet.kaldt = lambda: state["kaldt"]
    return _saet


def test_reaktion_tillaadt_naar_til(praeference):
    praeference(True)
    assert rd.reaktion_er_tillaadt("bruger-123") is True


def test_reaktion_opt_out_respekteres(praeference):
    # Brugerens fravalg (message_reactions_enabled == False) undertrykker
    # registrering og påstand; stilheden står stadig.
    praeference(False)
    assert rd.reaktion_er_tillaadt("bruger-123") is False


def test_reaktion_manglende_bruger_id_er_ingen_reaktion(praeference):
    # Manglende principal: ingen reaktion, og resolven kaldes slet ikke
    # (den ville oprette en præference-række for et tomt principal).
    praeference(True)
    assert rd.reaktion_er_tillaadt("") is False
    assert rd.reaktion_er_tillaadt(None) is False
    assert praeference.kaldt() == 0


def test_reaktion_laesefejl_er_ingen_reaktion(praeference):
    # DB-fejl / settings exception ved læsning af præferencen: fail-closed
    # til ingen reaktion — den gamle kode defaultede til True her.
    praeference("fejl")
    assert rd.reaktion_er_tillaadt("bruger-123") is False


def test_reaktion_db_fejl_aendrer_ikke_beslutningen():
    # Registrerings-/læsefejl spærrer ikke stilheden: beslutningen er
    # selvstændigt berettiget af kontekst + whitelist, ikke af reaktionen.
    # (Handler-niveau: API'en sender reaktion "" og reaction_registered
    # False, men returnerer stadig skip-svaret — se test_sse_v2_events.)
    from core.services.reply_decision import SvarKontekst

    d = rd.decide_reply("tak", enabled=True, context=SvarKontekst.ingen_ventende())
    assert d.reply is False
    assert d.reaction == "🙏"
