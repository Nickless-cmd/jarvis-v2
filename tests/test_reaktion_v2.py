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
    # Beslutningen på modul-niveau er selvstændigt berettiget af kontekst +
    # whitelist: en fejlet registrering gør ikke "tak" til et svar.
    # HVAD DER SKER I HANDLEREN er en anden sag: uden en landet reaktion
    # kører routen en normal tur i stedet for at tie uden spor — se
    # test_spring_er_garanteret_* nedenfor.
    from core.services.reply_decision import SvarKontekst

    d = rd.decide_reply("tak", enabled=True, context=SvarKontekst.ingen_ventende())
    assert d.reply is False
    assert d.reaction == "🙏"


# --- Garantien: stilhed skal efterlade et spor (Bjørn 10/12-2026) -------------
# «Intet» er ikke et udfald jeg kan vælge for at slippe ud af en tur. Tier
# jeg uden at der landede et spor, kan brugeren ikke se forskel på «Jarvis
# valgte stilhed» og «Jarvis var der ikke».


def test_spring_er_garanteret_naar_reaktionen_landede():
    assert rd.spring_er_garanteret(
        "🙏", reaktioner_tillaadt=True, registreret=True
    ) is True


def test_spring_er_ikke_garanteret_naar_registreringen_fejlede():
    # Kernen i beslutningen: en fejlet emoji må IKKE koste et svar — den
    # skal koste springet. Ellers står der et hul hvor et svar skulle være.
    assert rd.spring_er_garanteret(
        "🙏", reaktioner_tillaadt=True, registreret=False
    ) is False


def test_spring_er_ikke_garanteret_uden_reaktion():
    # En beslutning uden emoji kan ikke tie: der er intet spor at efterlade.
    assert rd.spring_er_garanteret(
        "", reaktioner_tillaadt=True, registreret=True
    ) is False


def test_brugerens_fravalg_tillader_stilhed_uden_reaktion():
    # Fravalget gælder gestussen, ikke svaret: brugeren har bedt om at der
    # ikke nikkes — ikke om at der ikke svares. Så stilheden står.
    assert rd.spring_er_garanteret(
        "🙏", reaktioner_tillaadt=False, registreret=False
    ) is True
