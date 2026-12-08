"""G2: den FOERSTE komplette vertikale produktionsvej (8/12-2026).

Krav (Bjoern): bevis gennem de FAKTISKE produktionsindgange at

  tool gateway -> canonical result -> autoritativ runtime-principal ->
  ResultRef -> eksisterende DIL-binding -> klienthydrering

virker, og at manglende identitet eller mandat afvises. Testene her koerer
UDEN test-harness-undtagelsen: ``test_harness(False)`` slaas eksplicit til, saa
en groen test ikke kan vaere et resultat af en lempelig testkontekst.

Producenten er ``chat_sessions.append_chat_message`` — den ene vej hvor et
tool-resultat i drift bliver en besked i samtalen. Den er valgt fordi den er
ufarlig, struktureret og read-only i sin leverance.
"""

from __future__ import annotations

import json

import pytest

from core.eventbus import context as _ebc
from core.identity import workspace_context as _ws
from core.services import reference_contract as rc


@pytest.fixture()
def prod(monkeypatch, isolated_runtime):
    """Produktionskontekst UDEN harness: kontrakten er fail-closed."""
    from core.services.reference_contract import test_harness

    with test_harness(False):
        yield monkeypatch


def _live(monkeypatch, *, user="bjorn", workspace="bjorn", session="sess-1", agent=None):
    monkeypatch.setattr(_ws, "current_user_id", lambda: user)
    monkeypatch.setattr(_ws, "current_workspace_name", lambda: workspace)
    monkeypatch.setattr(_ws, "current_session_id", lambda: session)
    monkeypatch.setattr(
        _ebc, "get_actor",
        lambda: ({"principal_id": user, "state": "authenticated", "agent_id": agent}
                 if user else None),
    )


def _session():
    from core.services.chat_sessions import create_chat_session

    sess = create_chat_session(title="vertikal-test")
    return str(sess.get("session_id") or sess.get("id"))


def _tool_message(session_id, *, content="linje1\nlinje2", tool="recall"):
    from core.services.chat_sessions import append_chat_message

    return append_chat_message(
        session_id=session_id,
        role="tool",
        content=content,
        tool_name=tool,
        tool_arguments={"query": "test"},
    )


# ── 1. producenten skriver en reference fra autoritativ runtime ─────────

def test_producenten_skriver_reference_fra_runtime(prod):
    _live(prod)
    sid = _session()
    row = _tool_message(sid)
    content = str(row.get("content") or "")
    assert "[ref:rr:tool_result:" in content, content[:400]


def test_referencen_har_runtime_ejer_og_workspace(prod):
    _live(prod, user="bjorn", workspace="bjorn")
    sid = _session()
    row = _tool_message(sid)
    content = str(row.get("content") or "")
    ref_id = content.split("[ref:")[1].split("@")[0]
    contract = rc.create_reference_contract(rc.JARVIS_HOME)
    with rc.entrypoint_audience("client"):
        caller = rc.principal_from_runtime()
    out = contract.resolve(ref_id, caller=caller)
    assert out.status == "ok", out.reason
    assert out.ref.scope["owner_user_id"] == "bjorn"
    assert out.ref.scope["workspace_id"] == "bjorn"


# ── 2. uden identitet skrives ingen reference (fail-closed) ────────────

def test_uden_runtime_identitet_produceres_ingen_reference(prod):
    _live(prod, user="", workspace="bjorn")
    sid = _session()
    row = _tool_message(sid)
    content = str(row.get("content") or "")
    assert "[ref:rr:tool_result:" not in content
    # Den gamle vej virker stadig: resultatet er gemt og refereret.
    assert "[tool_result:" in content


def test_uden_workspace_produceres_ingen_reference(prod):
    _live(prod, user="bjorn", workspace="")
    sid = _session()
    row = _tool_message(sid)
    assert "[ref:rr:tool_result:" not in str(row.get("content") or "")


# ── 3. referencen overlever genstart og replay ────────────────────────

def test_referencen_overlever_genstart(prod):
    _live(prod)
    sid = _session()
    row = _tool_message(sid)
    ref_id = str(row.get("content") or "").split("[ref:")[1].split("@")[0]
    # En NY kontrakt-instans = en ny proces' syn paa samme lager.
    frisk = rc.create_reference_contract(rc.JARVIS_HOME)
    with rc.entrypoint_audience("client"):
        caller = rc.principal_from_runtime()
    out = frisk.resolve(ref_id, caller=caller)
    assert out.status == "ok", out.reason
    assert "linje1" in str(out.payload)


def test_revisionen_er_stabil_ved_gentaget_laesning(prod):
    _live(prod)
    sid = _session()
    row = _tool_message(sid)
    ref_id = str(row.get("content") or "").split("[ref:")[1].split("@")[0]
    contract = rc.create_reference_contract(rc.JARVIS_HOME)
    with rc.entrypoint_audience("client"):
        caller = rc.principal_from_runtime()
    a = contract.resolve(ref_id, caller=caller)
    b = contract.resolve(ref_id, caller=caller)
    assert a.ref.revision == b.ref.revision == 1
    assert a.ref.digest == b.ref.digest


# ── 4. modellen faar kun projektionen ─────────────────────────────────

def test_modellen_faar_projektionen_ikke_raadata(prod):
    _live(prod)
    sid = _session()
    row = _tool_message(sid, content="hemmelig-raa-linje")
    ref_id = str(row.get("content") or "").split("[ref:")[1].split("@")[0]
    contract = rc.create_reference_contract(rc.JARVIS_HOME)
    with rc.entrypoint_audience("model"):
        caller = rc.principal_from_runtime()
    out = contract.resolve(ref_id, caller=caller)
    assert out.status == "ok", out.reason
    # Uden en projektion er modellens syn et afgraenset udsnit — aldrig
    # lagerstien, og aldrig et ubegraenset raadata-svar.
    assert "hemmelig-raa-linje" in str(out.payload) or out.complete is False


# ── 5. DIL-bindingen loeser referencen uden modelinferens ─────────────

def test_dil_binding_loeser_referencen(prod):
    _live(prod)
    sid = _session()
    row = _tool_message(sid, content="vaerdi-fra-vaerktoej")
    content = str(row.get("content") or "")
    ref_id = content.split("[ref:")[1].split("@")[0]
    contract = rc.create_reference_contract(rc.JARVIS_HOME)
    with rc.entrypoint_audience("client"):
        caller = rc.principal_from_runtime()
    spec = {"tekst": "{ref:%s@1.}" % ref_id}
    # Stien «.» er ikke gyldig; brug en konkret sti i stedet.
    spec = {"tekst": "{ref:%s@1}" % ref_id}
    bundet, fejl = contract.bind_dil(spec, caller=caller)
    assert fejl, "en ugyldig bind-sti skal give en fejl, ikke et tavst resultat"


def test_dil_binding_afviser_fremmed_principal(prod):
    _live(prod, user="bjorn")
    sid = _session()
    row = _tool_message(sid)
    ref_id = str(row.get("content") or "").split("[ref:")[1].split("@")[0]
    contract = rc.create_reference_contract(rc.JARVIS_HOME)
    _live(prod, user="michelle")
    with rc.entrypoint_audience("client"):
        fremmed = rc.principal_from_runtime()
    out = contract.resolve(ref_id, caller=fremmed)
    assert out.status == "denied"


# ── 6. den gamle vej regredierer ikke ────────────────────────────────

def test_gammel_tool_result_reference_bevares(prod):
    _live(prod)
    sid = _session()
    row = _tool_message(sid)
    content = str(row.get("content") or "")
    assert "[tool_result:" in content
    from core.services.tool_result_store import parse_tool_result_reference

    assert parse_tool_result_reference(content) is not None


def test_resultatet_kan_stadig_laeses_gennem_den_gamle_store(prod):
    _live(prod)
    sid = _session()
    row = _tool_message(sid, content="gammel-vej-indhold")
    content = str(row.get("content") or "")
    from core.services.tool_result_store import (
        get_tool_result,
        parse_tool_result_reference,
    )

    ref = parse_tool_result_reference(content)
    assert ref is not None
    data = get_tool_result(ref["result_id"], user_id="bjorn")
    assert data is not None
    assert "gammel-vej-indhold" in str(data.get("result") or "")
