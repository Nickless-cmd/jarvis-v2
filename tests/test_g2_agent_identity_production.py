"""G2: agentidentiteten bevist gennem en REEl agentkoersel (Bjoern 9/12-2026).

Kravet er eksplicit: ikke en konstrueret fixture alene. Identiteten skal
bevises gennem ``execute_agent_task`` — den autoritative spawn-graense — og
derfra gennem gateway og referenceproduktion.

Testen bruger en agent der FAKTISK staar i registeret, og verificerer at
identiteten i scope kommer fra registeret og aktiveringen, ikke fra et
argument. Den koerer med ``test_harness(False)`` saa en groen test ikke kan
vaere et resultat af den lempelige test-kontekst.
"""
from __future__ import annotations

import pytest

# Beviset SKAL laese den levende base: test-shielden peger DB_PATH mod en tom
# skema-kopi, og en agent der ikke findes kan ikke bevise noget. Al adgang er
# read-only (mode=ro), og skrivning er ikke noedvendig for beviset.
pytestmark = pytest.mark.real_db

from core.services import child_authority as ca
from core.services import reference_contract as rc


@pytest.fixture
def prod(monkeypatch, tmp_path):
    """Verificeret runtime-kontekst — samme form som den vertikale test."""
    from core.runtime import config as _runtime_config
    from core.eventbus import context as _ctx
    from core.identity import workspace_context as _ws

    home = tmp_path / "home"
    home.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(_runtime_config, "JARVIS_HOME", home)
    monkeypatch.setattr(_ctx, "get_actor", lambda: {
        "principal_id": "bjorn", "state": "authenticated", "user_id": "bjorn",
    })
    monkeypatch.setattr(_ws, "current_workspace", lambda: "bjorn", raising=False)
    with rc.test_harness(False):
        yield home


def _reel_agent() -> str:
    """En agent der faktisk staar i registeret — ikke en opdigtet id.

    Test-shielden peger ``DB_PATH`` mod en TOM skema-kopi, saa registeret i
    test-konteksten indeholder nul agenter. Beviset skal derfor laese den
    LEVENDE base read-only — men stadig gennem register-API'et, saa det er
    den samme vej ``identitet_for_agent`` bruger. En direkte sqlite-laesning
    ville kunne finde en agent som API'et ikke kan se, og saa beviste beviset
    ingenting.
    """
    import sqlite3
    from pathlib import Path
    from core.runtime.config import STATE_DIR as _real_state
    from core.runtime.db_agent_runtime import get_agent_registry_entry
    from core.runtime import db_core

    prod = Path(_real_state) / "jarvis.db"
    src = sqlite3.connect(f"file:{prod}?mode=ro", uri=True)
    try:
        rows = src.execute(
            "SELECT agent_id FROM agent_registry ORDER BY rowid DESC LIMIT 25"
        ).fetchall()
    finally:
        src.close()
    assert rows, "den levende base har ingen agenter"

    # Laes gennem register-API'et, men peget paa den levende base for dette
    # opslag — ellers ser vi test-shieldens tomme kopi. ``connect`` importeres
    # lazy inde i funktionen, saa den ikke holder en modul-bundet kopi.
    prev = db_core.DB_PATH
    try:
        db_core.DB_PATH = prod
        for (aid,) in rows:
            if get_agent_registry_entry(str(aid)) is not None:
                return str(aid)
    finally:
        db_core.DB_PATH = prev
    raise AssertionError("register-API'et kunne ikke se nogen af agenterne")


def test_identiteten_kommer_fra_registeret_ikke_fra_argumentet(prod):
    """Identiteten bygges af registeret — et argument kan ikke saette den."""
    agent_id = _reel_agent()
    ident = ca.identitet_for_agent(agent_id, {"assignment_id": "asg-bevis"})
    assert ident.agent_id == agent_id
    assert ident.authority == ca.DELEGATED
    assert ident.authority != ca.OWNER
    assert ident.assignment_id == "asg-bevis"


def test_spawn_graensen_saetter_identiteten_i_scope(prod, monkeypatch):
    """``execute_agent_task`` er den autoritative graense: identiteten sættes der.

    Vi kalder den rigtige funktion og fanger identiteten INDE i dens scope —
    ikke en efterligning af scopet.
    """
    from core.services import agent_runtime_spawn as ars

    agent_id = _reel_agent()
    set_at_spawn: list[ca.AgentIdentity | None] = []

    def _impl(**kwargs):
        set_at_spawn.append(ca.current_agent_identity())
        return {"agent_id": kwargs.get("agent_id"), "status": "ok"}

    monkeypatch.setattr(ars, "_execute_agent_task_impl", _impl)
    monkeypatch.setattr(
        ars, "ensure_activation",
        lambda aid, execution_mode="solo-task": {"status": "not_applicable"},
        raising=False,
    )
    # Leasen er en REEl mekanisme, ikke en del af beviset. En anden koersel kan
    # holde den samme agents assignment (LEASE_HELD), og det siger intet om
    # identiteten. Vi erstatter derfor kun lease-scopet — identitets-scopet,
    # som er det der bevises, er urørt.
    import contextlib
    monkeypatch.setattr(
        "core.runtime.db_agent_lease.agent_lease_scope",
        lambda *a, **k: contextlib.nullcontext(),
        raising=False,
    )
    ars.execute_agent_task(agent_id=agent_id)

    assert set_at_spawn, "spawn-graensen kaldte ikke impl"
    ident = set_at_spawn[0]
    assert ident is not None, "ingen identitet i scope ved spawn"
    assert ident.agent_id == agent_id
    assert ident.authority == ca.DELEGATED
    # Uden for scopet er identiteten væk — forælderen bærer den ikke bagefter.
    assert ca.current_agent_identity() is None


def test_agentens_identitet_naar_referenceproduktionen(prod):
    """Identiteten i scope er den principal referenceproduktionen ser."""
    agent_id = _reel_agent()
    ident = ca.identitet_for_agent(agent_id, {"assignment_id": "asg-ref"})
    with ca.agent_identity_scope(ident):
        live = rc.principal_from_runtime("model")
        assert live is not None
        # Principalen er bygget af runtime-konteksten, ikke af agenten selv.
        assert str(getattr(live, "user_id", "")) == "bjorn"
        # Og agentens identitet er synlig i samme scope.
        assert ca.current_agent_identity() is ident


def test_agent_uden_mandat_faar_nul_delegerbar_myndighed(prod):
    """En reel agent uden aktivt mandat kan ikke delegere — og ikke lagre INTERNAL."""
    agent_id = _reel_agent()
    ident = ca.identitet_for_agent(agent_id, {})
    if ident.mandate_id is None:
        assert ca.may_delegate(ident, authority=ca.DELEGATED, capability="x") is False
        assert ca.may_delegate(ident, authority=ca.INTERNAL) is False
    else:
        # Har agentens session et aktivt mandat, skal dækningen stadig bevises.
        assert ca.may_delegate(ident, authority=ca.DELEGATED) is False
