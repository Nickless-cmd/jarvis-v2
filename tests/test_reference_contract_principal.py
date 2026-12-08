"""Principal-provenance for G2-referencelaget.

Krav (Bjørn 8/12-2026): audience, owner, workspace og agentidentitet skal
komme fra autoritativ runtime-kontekst — aldrig fra modellens eller
klientens egne påstande.

Ligger uden for ``tests/g2/`` fordi acceptgrundlaget er låst med SHA-256 i
``tests/g2/BASELINE.md``. Disse tests dækker den udvidelse der ikke er en
del af den låste kontraktflade.
"""

from __future__ import annotations

import inspect

import pytest

from core.eventbus import context as _ebc
from core.identity import workspace_context as _ws
from core.services import reference_contract as rc


def _id(ref: object) -> str:
    if isinstance(ref, dict):
        return str(ref["id"])
    return str(getattr(ref, "id"))


@pytest.fixture()
def store(tmp_path):
    return rc.create_reference_contract(tmp_path)


def _put(store) -> str:
    return _id(
        store.put(
            payload={"n": 1},
            kind="tool_result",
            media_type="application/json",
            owner_user_id="bjorn",
            workspace_id="ws-a",
            provenance={"producer": "native_tool", "run_id": "run-principal"},
        )
    )


def _flag_on(monkeypatch) -> None:
    """Tænd ``reference_require_runtime_principal`` uden at røre andre nøgler."""
    real = rc._configured_int

    def fake(key: str, default: int) -> int:
        if key == "reference_require_runtime_principal":
            return 1
        return real(key, default)

    monkeypatch.setattr(rc, "_configured_int", fake)


def _runtime_actor(monkeypatch) -> None:
    monkeypatch.setattr(_ws, "current_user_id", lambda: "bjorn")
    monkeypatch.setattr(_ws, "current_workspace_name", lambda: "ws-a")
    monkeypatch.setattr(_ws, "current_session_id", lambda: "sess-1")
    monkeypatch.setattr(_ebc, "get_actor", lambda: {"agent_id": "agent-1"})


def test_fabrikken_laeser_kun_runtime_kontekst(monkeypatch):
    _runtime_actor(monkeypatch)
    p = rc.principal_from_runtime("client")
    assert (p.user_id, p.workspace_id, p.session_id) == ("bjorn", "ws-a", "sess-1")
    assert p.agent_id == "agent-1"
    assert p.provenance == "runtime"


def test_fabrikken_tager_ikke_identitet_som_argument():
    """Ingen identitet må kunne sendes ind — heller ikke som parameter."""
    params = set(inspect.signature(rc.principal_from_runtime).parameters)
    assert not params & {"user_id", "workspace_id", "session_id", "agent_id", "run_id"}


def test_tom_runtime_kontekst_giver_ingen_principal(monkeypatch):
    monkeypatch.setattr(_ws, "current_user_id", lambda: "")
    monkeypatch.setattr(_ws, "current_workspace_name", lambda: "")
    monkeypatch.setattr(_ws, "current_session_id", lambda: "")
    monkeypatch.setattr(_ebc, "get_actor", lambda: None)
    p = rc.principal_from_runtime("client")
    assert p.user_id is None and p.workspace_id is None and p.agent_id is None
    assert p.provenance == "runtime"


def test_flag_af_lukker_ikke_eksisterende_kontrakt(store):
    """Default må ikke ændre adfærden det låste grundlag måler."""
    ref = _put(store)
    caller = rc.AccessContext(user_id="bjorn", workspace_id="ws-a", audience="client")
    assert store.resolve(ref, caller=caller).status == "ok"


def test_asserted_principal_afvises_uden_test_harness(store):
    """Uden harness er kontrakten FAIL-CLOSED: en paastand er ikke et bevis.

    Dette er produktionskonteksten — ingen runtime-identitet, ingen markoer.
    """
    ref = _put(store)
    caller = rc.AccessContext(user_id="bjorn", workspace_id="ws-a", audience="client")
    with rc.test_harness(False):
        assert store.resolve(ref, caller=caller).status == "denied"


def test_provenance_runtime_er_ikke_bevis_i_sig_selv(store, monkeypatch):
    """En kalder kan skrive ``provenance="runtime"`` paa sit eget objekt.

    Det er en annotation, ikke et bevis. Uden en MATCHENDE levende
    runtime-kontekst maa feltet ikke give adgang (Bjørn 8/12-2026).
    """
    ref = _put(store)
    caller = rc.AccessContext(
        user_id="bjorn", workspace_id="ws-a", audience="client", provenance="runtime"
    )
    with rc.test_harness(False):
        assert store.resolve(ref, caller=caller).status == "denied"


def test_provenance_runtime_med_afvigende_bruger_afvises(store, monkeypatch):
    """Selv med en levende kontekst maa en afvigende principal ikke slippe ind."""
    ref = _put(store)
    _runtime_actor(monkeypatch)  # live: bjorn / ws-a / sess-1 / agent-1
    caller = rc.AccessContext(
        user_id="michelle", workspace_id="ws-a", audience="client", provenance="runtime"
    )
    assert store.resolve(ref, caller=caller).status == "denied"


def test_matchende_runtime_principal_slipper_igennem(store, monkeypatch):
    """Beviset er sammenligningen med ContextVars — ikke feltet."""
    ref = _put(store)
    _runtime_actor(monkeypatch)
    caller = rc.principal_from_runtime("client")
    assert store.resolve(ref, caller=caller).status == "ok"


def test_skrivevejen_kraever_runtime_principal(store):
    """Hele skrivevejen — grant, revoke, pin, unpin — er fail-closed."""
    ref = _put(store)
    asserted = rc.AccessContext(user_id="bjorn", workspace_id="ws-a", audience="client")
    with rc.test_harness(False):
        with pytest.raises(PermissionError):
            store.grant(ref, grantor=asserted, grantee_agent_id="agent-2", audience="model")
        with pytest.raises(PermissionError):
            store.revoke(ref, caller=asserted, reason="test")
        with pytest.raises(PermissionError):
            store.pin(ref, caller=asserted, holder_kind="session", holder_id="s-1")


def test_produktion_kan_ikke_selv_erklaere_sig_klient(monkeypatch):
    """Uden entrypoint-derklaering maa en produktionsprincipal ikke vaelge «client».

    «client» giver raa data og skriveadgang. Kan kalderen selv vaelge den, er
    audience en paastand — praecis det kravet forbyder.
    """
    _runtime_actor(monkeypatch)
    assert rc.principal_from_runtime("client").audience == "model"


def test_entrypoint_kan_erklaere_klient(monkeypatch):
    """Den autoritative indgang kan give «client» — og vinder over argumentet."""
    _runtime_actor(monkeypatch)
    with rc.entrypoint_audience("client"):
        p = rc.principal_from_runtime("model")
    assert p.audience == "client"


def test_uden_kontekst_virker_argumentet_som_foer(monkeypatch):
    """Bibliotekskald uden runtime-kontekst bevarer den gamle adfaerd."""
    monkeypatch.setattr(_ws, "current_user_id", lambda: "")
    monkeypatch.setattr(_ws, "current_workspace_name", lambda: "")
    monkeypatch.setattr(_ws, "current_session_id", lambda: "")
    monkeypatch.setattr(_ebc, "get_actor", lambda: None)
    assert rc.principal_from_runtime("client").audience == "client"
