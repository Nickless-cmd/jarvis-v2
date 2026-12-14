"""G2-referencelaget mod de FAKTISKE produktionsindgange.

Forskellen fra ``tests/test_reference_contract_principal.py``: her saettes en
levende runtime-kontekst, saa
hvert kald maa bevise sin identitet mod ContextVars frem for at paastaa den.

Krav (Bjørn 8/12-2026): produktionsvejene skal vaere fail-closed som standard;
audience, owner, workspace og agentidentitet fra autoritativ runtime-kontekst;
en manglende agentidentitet maa aldrig give ejerprivilegier; raadighed maa ikke
aendres fordi en anden producent skriver en ny revision; og den gamle
``GET /api/tool-result/{id}`` skal have autoritativ adgangskontrol.
"""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from core.eventbus import context as _ebc
from core.identity import workspace_context as _ws
from core.services import reference_contract as rc


@pytest.fixture()
def store(tmp_path):
    return rc.create_reference_contract(tmp_path)


def _id(ref: object) -> str:
    return str(ref["id"]) if isinstance(ref, dict) else str(getattr(ref, "id"))


def _strict(monkeypatch) -> None:
    real = rc._configured_int

    def fake(key: str, default: int) -> int:
        return real(key, default)

    monkeypatch.setattr(rc, "_configured_int", fake)


def _live(monkeypatch, *, user="bjorn", workspace="ws-a", session="sess-1", agent=None) -> None:
    monkeypatch.setattr(_ws, "current_user_id", lambda: user)
    monkeypatch.setattr(_ws, "current_workspace_name", lambda: workspace)
    monkeypatch.setattr(_ws, "current_session_id", lambda: session)
    monkeypatch.setattr(_ebc, "get_actor", lambda: ({"agent_id": agent} if agent else None))


def _put(store, *, owner="bjorn", workspace="ws-a", agent=None, logical=None):
    prov = {"producer": "native_tool", "run_id": "run-prod"}
    if agent:
        prov["agent_id"] = agent
    return _id(
        store.put(
            payload={"n": 1},
            kind="tool_result",
            media_type="application/json",
            owner_user_id=owner,
            workspace_id=workspace,
            provenance=prov,
            logical_id=logical,
        )
    )


# ── put(): ejer- og workspace-paastand verificeres ─────────────────────

def test_put_afviser_fremmed_ejer_i_verificeret_kontekst(store, monkeypatch):
    _strict(monkeypatch)
    _live(monkeypatch, user="bjorn")
    with pytest.raises(PermissionError, match="ejeren afviger"):
        _put(store, owner="michelle")


def test_put_afviser_fremmed_workspace_i_verificeret_kontekst(store, monkeypatch):
    _strict(monkeypatch)
    _live(monkeypatch, user="bjorn", workspace="ws-a")
    with pytest.raises(PermissionError, match="workspace afviger"):
        _put(store, workspace="ws-b")


def test_put_tillader_matchende_ejer(store, monkeypatch):
    _strict(monkeypatch)
    _live(monkeypatch, user="bjorn", workspace="ws-a")
    ref = _put(store)
    with rc.entrypoint_audience("client"):
        caller = rc.principal_from_runtime()
    assert store.resolve(ref, caller=caller).status == "ok"


def test_put_bevarer_bibliotekskontrakten_uden_kontekst(store):
    """Uden en levende kontekst er der intet at verificere imod — som foer."""
    assert _put(store)  # rejser ikke


# ── manglende agentidentitet giver ikke ejerprivilegier ────────────────

def test_manglende_agentidentitet_giver_ikke_ejeradgang(store, monkeypatch):
    """Referencen er produceret af agent-2; en ejer uden agent-id maa ikke slippe ind."""
    _strict(monkeypatch)
    _live(monkeypatch, user="bjorn", workspace="ws-a", agent="agent-2")
    ref = _put(store, agent="agent-2")
    _live(monkeypatch, user="bjorn", workspace="ws-a", agent=None)
    out = store.resolve(ref, caller=rc.principal_from_runtime("client"))
    assert out.status == "denied"


def test_producerende_agent_slipper_igennem(store, monkeypatch):
    _strict(monkeypatch)
    _live(monkeypatch, user="bjorn", workspace="ws-a", agent="agent-2")
    ref = _put(store, agent="agent-2")
    assert store.resolve(ref, caller=rc.principal_from_runtime("client")).status == "ok"


# ── skrivevejene kraever autoritativ identitet ─────────────────────────

def test_pin_kraever_autoritativ_identitet(store, monkeypatch):
    ref = _put(store)
    _strict(monkeypatch)
    _live(monkeypatch, user="bjorn", workspace="ws-a")
    with rc.entrypoint_audience("client"):
        caller = rc.principal_from_runtime()
    pin = store.pin(ref, caller=caller, holder_kind="session", holder_id="sess-1")
    assert pin.startswith("pin-")


def test_pin_afvises_for_afvigende_principal(store, monkeypatch):
    ref = _put(store)
    _strict(monkeypatch)
    _live(monkeypatch, user="bjorn", workspace="ws-a")
    fremmed = rc.AccessContext(user_id="michelle", workspace_id="ws-a", audience="client")
    with pytest.raises(PermissionError, match="afviger"):
        store.pin(ref, caller=fremmed, holder_kind="session", holder_id="s")


def test_unpin_kraever_autoritativ_identitet(store, monkeypatch):
    ref = _put(store)
    _strict(monkeypatch)
    _live(monkeypatch, user="bjorn", workspace="ws-a")
    with rc.entrypoint_audience("client"):
        caller = rc.principal_from_runtime()
    pin = store.pin(ref, caller=caller, holder_kind="session", holder_id="sess-1")
    store.unpin(pin, caller=caller)


def test_revoke_kraever_autoritativ_identitet(store, monkeypatch):
    ref = _put(store)
    _strict(monkeypatch)
    _live(monkeypatch, user="bjorn", workspace="ws-a")
    with rc.entrypoint_audience("client"):
        caller = rc.principal_from_runtime()
    store.revoke(ref, caller=caller, reason="test")
    assert store.resolve(ref, caller=caller).status == "revoked"


def test_grant_kraever_autoritativ_identitet(store, monkeypatch):
    ref = _put(store)
    _strict(monkeypatch)
    _live(monkeypatch, user="bjorn", workspace="ws-a")
    with rc.entrypoint_audience("client"):
        grantor = rc.principal_from_runtime()
    grant = store.grant(ref, grantor=grantor,
                        grantee_agent_id="agent-9", audience="model")
    assert grant.startswith("grant-")


# ── raadighed overlever en anden producents revision ───────────────────

def test_raadighed_overlever_anden_producents_revision(store, monkeypatch):
    """Agent-1 skriver v1, agent-2 skriver v2 paa samme logiske id.

    Agent-1 maa stadig raade over SIN revision — ellers ville en anden
    producents skrivning vaere en utilsigtet maade at fratage adgang paa.
    """
    _strict(monkeypatch)
    _live(monkeypatch, user="bjorn", workspace="ws-a", agent="agent-1")
    ref = _put(store, agent="agent-1", logical="delt")
    with rc.entrypoint_audience("client"):
        a = rc.principal_from_runtime()
    _live(monkeypatch, user="bjorn", workspace="ws-a", agent="agent-2")
    ref_b = _put(store, agent="agent-2", logical="delt")
    # Genbrug af en logisk identitet er bundet til SAMME producent: agent-2
    # faar sin egen ref_id og kan derfor ikke kapre agent-1's identitet.
    assert ref_b != ref
    _live(monkeypatch, user="bjorn", workspace="ws-a", agent="agent-1")
    assert store.resolve(ref, caller=a, revision=1).status == "ok"
    pin = store.pin(ref, caller=a, holder_kind="artifact", holder_id="art-1")
    assert pin.startswith("pin-")


# ── den gamle GET-vej har autoritativ adgangskontrol ──────────────────

def test_gammel_get_vej_sender_runtime_identitet(monkeypatch):
    from apps.api.jarvis_api.routes import jarvisx_sessions as routes
    from core.services import tool_result_store as trs

    seen: dict[str, object] = {}

    def fake(result_id, *, user_id=None, root=None):
        seen["result_id"] = result_id
        seen["user_id"] = user_id
        return {"result": "ok"}

    monkeypatch.setattr(trs, "get_tool_result", fake)
    monkeypatch.setattr(_ws, "current_user_id", lambda: "bjorn")
    assert routes.get_tool_result("abc123") == {"result": "ok"}
    assert seen["user_id"] == "bjorn"


def test_gammel_get_vej_svarer_404_naar_ikke_autoriseret(monkeypatch):
    """En naegtet hentning maa ikke kunne skelnes fra en ukendt."""
    from apps.api.jarvis_api.routes import jarvisx_sessions as routes
    from core.services import tool_result_store as trs

    monkeypatch.setattr(trs, "get_tool_result", lambda *a, **k: None)
    monkeypatch.setattr(_ws, "current_user_id", lambda: "michelle")
    with pytest.raises(HTTPException) as exc:
        routes.get_tool_result("abc123")
    assert exc.value.status_code == 404


def test_gammel_get_vej_afviser_ugyldigt_id(monkeypatch):
    from apps.api.jarvis_api.routes import jarvisx_sessions as routes

    with pytest.raises(HTTPException) as exc:
        routes.get_tool_result("../etc/passwd")
    assert exc.value.status_code == 400


# ── produktionens aktør-dict: principal_id + state (reviewerens F0) ────

def test_fabrikken_laeser_produktionens_principal_id(monkeypatch):
    """Aktør-dict'en i drift bruger ``principal_id``, ikke ``agent_id``.

    Det var reviewerens F0: uden denne noegle var agent-tjekket død kode.
    """
    monkeypatch.setattr(_ws, "current_user_id", lambda: "")
    monkeypatch.setattr(_ws, "current_workspace_name", lambda: "ws-a")
    monkeypatch.setattr(_ws, "current_session_id", lambda: "")
    monkeypatch.setattr(
        _ebc, "get_actor", lambda: {"principal_id": "bjorn", "state": "authorized"}
    )
    p = rc.principal_from_runtime()
    assert p.user_id == "bjorn"
    assert p.agent_id is None


def test_uautentificeret_aktoer_afvises(store, monkeypatch):
    """Middleware kan efterlade state=unauthenticated — det maa ikke give adgang."""
    ref = _put(store)
    _strict(monkeypatch)
    monkeypatch.setattr(_ws, "current_user_id", lambda: "")
    monkeypatch.setattr(_ws, "current_workspace_name", lambda: "ws-a")
    monkeypatch.setattr(_ws, "current_session_id", lambda: "")
    monkeypatch.setattr(
        _ebc, "get_actor", lambda: {"principal_id": "", "state": "unauthenticated"}
    )
    caller = rc.AccessContext(user_id="bjorn", workspace_id="ws-a", audience="client")
    assert store.resolve(ref, caller=caller).status == "denied"


def test_agent_paastand_afvises_naar_runtime_ikke_har_agent(store, monkeypatch):
    """En principal maa ikke udgive sig for en agent runtime ikke kan bevise."""
    _strict(monkeypatch)
    _live(monkeypatch, user="bjorn", workspace="ws-a", agent="agent-1")
    ref = _put(store, agent="agent-1")
    _live(monkeypatch, user="bjorn", workspace="ws-a", agent=None)
    falsk = rc.AccessContext(
        user_id="bjorn", workspace_id="ws-a", audience="client", agent_id="agent-1"
    )
    assert store.resolve(ref, caller=falsk).status == "denied"


def test_provenance_agent_id_kan_ikke_forfalskes(store, monkeypatch):
    """put() maa ikke acceptere en producent konteksten ikke kan bekræfte."""
    _strict(monkeypatch)
    _live(monkeypatch, user="bjorn", workspace="ws-a", agent=None)
    with pytest.raises(PermissionError, match="kan ikke bevises"):
        _put(store, agent="agent-1")


def test_grant_uden_agentbinding_omgaar_ikke_producer(store, monkeypatch):
    """En grant uden grantee-agent maa ikke lade en anden laese agentens data."""
    _strict(monkeypatch)
    _live(monkeypatch, user="bjorn", workspace="ws-a", agent="agent-1")
    ref = _put(store, agent="agent-1")
    with rc.entrypoint_audience("client"):
        ejer = rc.principal_from_runtime()
    gid = store.grant(ref, grantor=ejer, audience="model")
    anden = rc.AccessContext(
        user_id="bjorn", workspace_id="ws-a", audience="model",
        agent_id="agent-2", grants=(gid,),
    )
    _live(monkeypatch, user="bjorn", workspace="ws-a", agent="agent-2")
    assert store.resolve(ref, caller=anden).status == "denied"


def test_kun_test_infrastruktur_kan_slaa_harness_til():
    """VAGT: produktionskoden har ingen vej til at slaa fail-closed fra.

    En grep efter to strenge blev maalt omgaaet 8/12-2026: baade
    ``from ... import test_harness`` og ``rc._in_test_harness = lambda: True``
    gik fri, fordi ingen af de to strenge indgik. Vagten parser derfor AST'en
    og fanger ENHVER reference — import, attribut-adgang, navn og streng.
    """
    import ast
    from pathlib import Path

    rod = Path(__file__).resolve().parent.parent
    produktions_roedder = ("core", "apps", "scripts", "field_theory")
    # Kontrakten selv EJER markoeren; den maa ikke kunne SAETTE den udefra.
    tilladte = {"core/services/reference_contract.py"}
    forbudte_navne = {
        "test_harness", "_TEST_HARNESS", "_in_test_harness",
        "reference_test_harness",
    }
    fund: list[str] = []
    for del_ in produktions_roedder:
        for fil in (rod / del_).rglob("*.py"):
            rel = str(fil.relative_to(rod))
            if rel in tilladte:
                continue
            try:
                trae = ast.parse(fil.read_text(errors="ignore"))
            except SyntaxError:
                continue
            def _fold(node: ast.AST) -> str | None:
                """Fold en streng-konkatenering til dens vaerdi.

                P2 (agent-review 8/12-2026, bekræftet): ``"_in_test" + "_harness"``
                gik fri, fordi vagten kun sammenlignede ENKELTE konstanter. En
                omgaaelse der bestaar af to halve strenge er stadig en omgaaelse.
                """
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    return node.value
                if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
                    venstre, hoejre = _fold(node.left), _fold(node.right)
                    if venstre is not None and hoejre is not None:
                        return venstre + hoejre
                return None

            for node in ast.walk(trae):
                ramt = None
                if isinstance(node, ast.Name) and node.id in forbudte_navne:
                    ramt = node.id
                elif isinstance(node, ast.Attribute) and node.attr in forbudte_navne:
                    ramt = node.attr
                elif isinstance(node, ast.ImportFrom):
                    for al in node.names:
                        if al.name in forbudte_navne or al.asname in forbudte_navne:
                            ramt = al.name
                elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                    if node.value in forbudte_navne:
                        ramt = node.value
                if ramt is None:
                    folded = _fold(node)
                    if folded in forbudte_navne:
                        ramt = folded
                if ramt:
                    fund.append(f"{rel}:{getattr(node, 'lineno', '?')} -> {ramt}")
    assert fund == [], f"produktionskode refererer harness-markoeren: {fund}"


def test_harness_er_af_uden_for_pytest():
    """Kontrakten er fail-closed i en proces der ikke er pytest."""
    import subprocess
    import sys
    from pathlib import Path

    kode = (
        "from core.services import reference_contract as rc;"
        "print(rc._in_test_harness())"
    )
    # Traeet UNDER TEST — ikke en hardcodet sti. En fast sti gjorde at
    # subprocessen importerede en anden kopi af kontrakten og målte intet.
    rod = Path(__file__).resolve().parent.parent
    ud = subprocess.run(
        [sys.executable, "-c", kode], capture_output=True, text=True, cwd=str(rod)
    )
    assert ud.stdout.strip() == "False", ud.stdout + ud.stderr
