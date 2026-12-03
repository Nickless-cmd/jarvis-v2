"""Det varige register for External Agent Pool: ejerskab, idempotens og append-only lineage."""
from __future__ import annotations

import pytest

from core.runtime import db_external_pool as store


def _row(did: str, pid: str, key: str = "") -> dict:
    return {"delegation_id": did, "principal_id": pid, "role": "researcher", "agent_id": "a-" + did,
            "assignment_id": "asg-" + did, "mandate_id": "mnd-" + did, "granted_side_effect": "read",
            "principal_ceiling": "read", "budget_tokens": 1000, "idempotency_key": key}


def test_get_for_principal_giver_kun_egne_rækker(isolated_runtime):
    store.insert_delegation(_row("xdl-1", "external:claude"))
    assert store.get_for_principal("xdl-1", "external:claude")["delegation_id"] == "xdl-1"
    assert store.get_for_principal("xdl-1", "external:chatgpt") is None


def test_idempotensnoegle_er_unik_pr_principal(isolated_runtime):
    store.insert_delegation(_row("xdl-1", "external:claude", key="k"))
    store.insert_delegation(_row("xdl-2", "external:chatgpt", key="k"))        # samme nøgle, anden principal: ok
    assert store.find_by_key("external:claude", "k")["delegation_id"] == "xdl-1"
    with pytest.raises(Exception):
        store.insert_delegation(_row("xdl-3", "external:claude", key="k"))


def test_lineage_er_ordnet_og_afviser_ukendt_trin(isolated_runtime):
    store.insert_delegation(_row("xdl-1", "external:claude"))
    store.add_lineage("xdl-1", "external:claude", "principal", ref="external:claude")
    store.add_lineage("xdl-1", "external:claude", "agent", ref="a-xdl-1", data={"role": "researcher"})
    assert [r["stage"] for r in store.lineage("xdl-1")] == ["principal", "agent"]
    with pytest.raises(ValueError):
        store.add_lineage("xdl-1", "external:claude", "opfundet")


def test_update_afviser_ukendte_felter_og_budget_tælles_ved_accept(isolated_runtime):
    store.insert_delegation(_row("xdl-1", "external:claude"))
    with pytest.raises(ValueError):
        store.update("xdl-1", principal_id="external:chatgpt")
    assert store.usage_since("external:claude", "2000-01-01") == 1000
    assert store.usage_since("external:chatgpt", "2000-01-01") == 0
