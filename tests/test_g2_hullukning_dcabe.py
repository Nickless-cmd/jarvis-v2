"""G2: de seks review-fund efterprøvet og lukket (9/12-2026).

Hvert fund er skrevet som en test der FEJLER på den gamle kode. Fundene kom fra
det opsplittede uafhængige review og blev efterprøvet mod revision 791096a34
inden de blev rettet — to af dem viste sig allerede lukket, og det er noteret
ved den enkelte test.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from core.services import reference_contract as rc


# ── D: fejlet referenceproduktion maa ikke aabne for raadata ──────────────

def test_fejlet_referenceproduktion_markerer_posten():
    """En post hvor produktionen blev FORSOEGT skal markeres, ikke se ud som
    en der aldrig var kandidat. Ellers tager laeseren den gamle gren."""
    import inspect

    from core.services import chat_sessions

    src = inspect.getsource(chat_sessions)
    assert "reference_failed" in src, "markeringen findes ikke i producenten"


def test_laeseren_fejler_lukket_paa_markeret_post(tmp_path, monkeypatch):
    """Markerede poster maa ikke leveres som raa tekst."""
    from core.services import tool_result_store as trs
    from core.tools import file_tools_exec as fte

    rid = trs.save_tool_result(
        "demo", {}, "HEMMELIG RAA DATA" * 100,
        extra_fields={"reference_failed": True},
    )
    out = fte._exec_read_tool_result({"result_id": rid})
    assert out["status"] == "error"
    assert "HEMMELIG" not in json.dumps(out, ensure_ascii=False)


def test_umarkeret_lille_resultat_leveres_stadig_direkte(tmp_path, monkeypatch):
    """Legitim direkte levering skal bevares — kun de markerede fejler."""
    from core.services import tool_result_store as trs
    from core.tools import file_tools_exec as fte

    rid = trs.save_tool_result("demo", {}, "kort svar")
    out = fte._exec_read_tool_result({"result_id": rid})
    assert out["status"] == "ok"
    assert out["text"] == "kort svar"


# ── C: barnets identitet naar kontrakten gennem ContextVar'en ─────────────

def test_agent_id_laeses_fra_child_authority_naar_aktoeren_ikke_baerer_den():
    """I drift har aktøren ingen agent-noegle. Uden ContextVar'en faldt barnet
    tilbage til foraeldrens identitet og blev behandlet som ejeren."""
    from core.services import child_authority as ca

    ident = ca.AgentIdentity(agent_id="agent-ctx", authority=ca.DELEGATED)
    with ca.agent_identity_scope(ident):
        assert rc._agent_id_from_scope({}) == "agent-ctx"
    assert rc._agent_id_from_scope({}) is None


def test_aktoeren_staar_staerkest_naar_den_findes():
    from core.services import child_authority as ca

    ident = ca.AgentIdentity(agent_id="agent-ctx", authority=ca.DELEGATED)
    with ca.agent_identity_scope(ident):
        assert rc._agent_id_from_scope({"agent_id": "agent-actor"}) == "agent-actor"


# ── A: projektion er kontekstbesparelse, ikke autorisation ────────────────

def test_path_naar_autoriseret_data_mens_standard_er_projektion(tmp_path):
    """Projektionen er kontekstbesparelse, ikke autorisation (Bjoern 9/12-2026).

    Standardvisningen (uden path) er projektionen; en eksplicit PTC-forespoergsel
    arbejder paa de AUTORISEREDE data. Den egentlige autorisationsgraense er
    ``client_only``/grants, som haandhaeves ovenfor — en projektion der kun
    sparer kontekst skjuler ikke data for et path.
    """
    store = rc.create_reference_contract(tmp_path)
    caller = rc.AccessContext(user_id="bjorn", workspace_id="bjorn", audience="model")
    payload = {"synligt": {"a": 1}, "detaljer": {"b": 2}}
    ref = store.put(
        payload=payload, kind="tool_result", media_type="application/json",
        owner_user_id="bjorn", workspace_id="bjorn",
        provenance={"producer": "demo"},
        model_projection={"synligt": {"a": 1}},
    )
    default = store.resolve(ref.id, caller=caller)
    assert default.payload == {"synligt": {"a": 1}}
    by_path = store.resolve(ref.id, caller=caller, path="detaljer")
    assert (by_path.status, by_path.payload) == ("ok", {"b": 2})


# ── B: principalen er en del af cachenoeglen ─────────────────────────────

def test_cachenoeglen_indeholder_principalen():
    from core.services import agentic_tool_cache as atc

    a = atc._signature("read_tool_result", {"result_id": "x"})
    assert "principal" in json.loads(a)


def test_to_principaler_deler_ikke_cachepost(monkeypatch):
    from core.services import agentic_tool_cache as atc

    monkeypatch.setattr(atc, "_principal_key", lambda: "bjorn|bjorn|")
    a = atc._signature("read_tool_result", {"result_id": "x"})
    monkeypatch.setattr(atc, "_principal_key", lambda: "michelle|michelle|")
    b = atc._signature("read_tool_result", {"result_id": "x"})
    assert a != b


# ── E: rr:-id'et kan slaaes op som kind ──────────────────────────────────

def test_rr_id_kan_bruges_som_kind():
    """Id'et er ``rr:tool_result:<hex>`` og `{ref:}``-syntaksen tillader kolon.
    Moenstrene var uenige, saa et annonceret id ikke kunne slaaes op."""
    assert rc._KIND.match("rr:tool_result:" + "a" * 32) is not None


def test_kind_valideringen_afviser_stadig_soegt():
    assert rc._KIND.match("rr tool_result") is None
    assert rc._KIND.match("") is None


# ── F: revisionen haandhaeves (var allerede lukket) ──────────────────────

def test_revision_haandhaeves_ved_opslag(tmp_path):
    """F var allerede lukket i 791096a34: resolve tager revision og afviser
    en der ikke findes. Testen laaser adfaerden."""
    store = rc.create_reference_contract(tmp_path)
    caller = rc.AccessContext(user_id="bjorn", workspace_id="bjorn", audience="client")
    ref = store.put(
        payload={"a": 1}, kind="tool_result", media_type="application/json",
        owner_user_id="bjorn", workspace_id="bjorn",
        provenance={"producer": "demo"}, logical_id="logisk",
    )
    out = store.resolve(ref.id, caller=caller, revision=99)
    assert out.status == "revision_not_found"
