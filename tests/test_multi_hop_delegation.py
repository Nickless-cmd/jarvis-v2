"""End-to-end & unit tests for scoped multi-hop delegation (Nexus Roles + Jarvis Mandates).

Specs:
  - docs/specs/2026-12-08-nexus-delegated-authority.md
  - docs/specs/2026-12-08-jarvis-delegated-authority.md

These tests exercise the REAL runtime code paths (``agent_task_facade``,
``agent_contract_service``, ``db_agent_mandate``, ``agent_approval_gate``,
``recursion_guard``, ``nexus_delegated_authority``, ``nexus_operations``)
against an isolated SQLite DB, and are constructed so removing any enforcement
guard makes the corresponding test fail.
"""
from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from core.runtime import db_agent_contract as contract
from core.runtime import db_agent_mandate as mandates
from core.runtime.db_agent_runtime import get_agent_registry_entry
from core.services import agent_approval_gate as gate
from core.services import agent_contract_service as svc
from core.services import agent_task_facade as facade
from core.services import nexus_delegated_authority as auth
from core.services import nexus_operations as ops
from core.services import recursion_guard as rg

OWNER = "1246415163603816499"
FUTURE = (datetime.now(UTC) + timedelta(hours=2)).isoformat()
NEAR_FUTURE = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
PAST = (datetime.now(UTC) - timedelta(minutes=5)).isoformat()


@pytest.fixture
def dispatch_env(isolated_runtime, monkeypatch, tmp_path):
    """Real SQLite + contract + mandate + approval gate; only sandbox/route/worker stubbed."""
    from core.services.agent_budget import authorize_run_budget
    from core.services.chat_sessions import create_chat_session

    svc.set_capability(True, role="owner")
    monkeypatch.setattr(svc, "_worker_unavailable", lambda: None)
    monkeypatch.setattr(svc, "_start_execution", lambda agent_id: True)
    monkeypatch.setattr(svc, "_signal_feed", lambda: None)
    monkeypatch.setattr(
        "core.services.agent_model_policy.decide_route",
        lambda **kw: {"provider": "ollama", "model": "test-model", "route_source": "agent_pool"},
    )

    (tmp_path / ".git").mkdir()
    session = create_chat_session(
        title="Multi-hop delegation test",
        workspace_kind="container",
        workspace_root=str(tmp_path),
    )
    conn = contract._conn()
    conn.execute("UPDATE chat_sessions SET owner_user_id=? WHERE session_id=?", (OWNER, session["id"]))
    conn.commit()
    authorize_run_budget("run-root", unlimited=True, authorized_by=f"owner:{OWNER}")
    return {"session_id": session["id"], "repo": str(tmp_path)}


def _tc(name: str, **args: Any) -> dict[str, Any]:
    return {"id": f"tc-{name}", "function": {"name": name, "arguments": json.dumps(args)}}


def _count_mandates() -> int:
    row = contract._conn().execute("SELECT COUNT(*) FROM agent_assignment_mandates").fetchone()
    return int(row[0])


# ═══════════════════════════════════════════════════════════════════════════
# 1. CRITICAL TEST: Multi-hop chain hits max_depth and is MECHANICALLY REFUSED
# ═══════════════════════════════════════════════════════════════════════════
def test_multi_hop_chain_refused_when_max_depth_reached(dispatch_env, monkeypatch):
    """Owner/Jarvis -> A (max_depth=2) -> B (max_depth=1) -> C (max_depth=0) -> D REFUSED.

    Verifies refusal across ALL real boundaries (approval gate, facade, contract
    service, DB record) and confirms ``recursion_guard.delegation_hop_allowed``
    participated in the decision.
    """
    sid = dispatch_env["session_id"]

    # Hop 0: Jarvis -> Agent A with explicit max_depth=2, max_fanout=2
    hop_a = facade.execute(
        owner_user_id=OWNER, origin_session_id=sid, parent_run_id="run-root",
        parent_agent_id="jarvis", description="Hop A", prompt="Coordinate hop A",
        subagent_type="researcher", model="", run_in_background=True,
        budget_tokens=40_000, max_depth=2, max_fanout=2,
    )
    assert hop_a["status"] == "accepted", hop_a
    m_a = mandates.get(assignment_id=hop_a["assignment_id"])
    assert m_a is not None
    assert (m_a["depth"], m_a["max_depth"], m_a["max_fanout"]) == (0, 2, 2)
    assert m_a["authority_kind"] == "owner_direct"
    assert "Task" in m_a["allowed_tools"]

    # Gate allows Agent A to call Task (read-only child)
    ag_a = get_agent_registry_entry(hop_a["agent_id"])
    assert gate.gate(agent=ag_a, run_id=hop_a["run_id"],
                     tc=_tc("Task", description="Hop B", prompt="Do B", subagent_type="researcher")) is None

    # Hop 1: Agent A -> Agent B with narrowed max_depth=1, max_fanout=2
    hop_b = facade.execute(
        owner_user_id=OWNER, origin_session_id=sid, parent_run_id=hop_a["run_id"],
        parent_agent_id=hop_a["agent_id"], description="Hop B", prompt="Coordinate hop B",
        subagent_type="researcher", model="", run_in_background=True,
        budget_tokens=20_000, max_depth=1, max_fanout=2,
    )
    assert hop_b["status"] == "accepted", hop_b
    m_b = mandates.get(assignment_id=hop_b["assignment_id"])
    assert m_b is not None
    assert (m_b["depth"], m_b["max_depth"], m_b["max_fanout"]) == (1, 1, 2)
    assert m_b["parent_mandate_id"] == m_a["mandate_id"]
    assert m_b["root_mandate_id"] == m_a["mandate_id"]
    assert m_b["authority_kind"] == "delegated"
    assert "Task" in m_b["allowed_tools"]

    # Gate allows Agent B to call Task
    ag_b = get_agent_registry_entry(hop_b["agent_id"])
    assert gate.gate(agent=ag_b, run_id=hop_b["run_id"],
                     tc=_tc("Task", description="Hop C", prompt="Do C", subagent_type="researcher")) is None

    # Hop 2: Agent B -> Agent C with max_depth=0, max_fanout=0 (terminal execution-only hop)
    hop_c = facade.execute(
        owner_user_id=OWNER, origin_session_id=sid, parent_run_id=hop_b["run_id"],
        parent_agent_id=hop_b["agent_id"], description="Hop C", prompt="Execute leaf task C",
        subagent_type="researcher", model="", run_in_background=True,
        budget_tokens=10_000, max_depth=0, max_fanout=0,
    )
    assert hop_c["status"] == "accepted", hop_c
    m_c = mandates.get(assignment_id=hop_c["assignment_id"])
    assert m_c is not None
    assert (m_c["depth"], m_c["max_depth"], m_c["max_fanout"]) == (2, 0, 0)
    assert m_c["parent_mandate_id"] == m_b["mandate_id"]
    assert m_c["root_mandate_id"] == m_a["mandate_id"]
    assert "Task" not in m_c["allowed_tools"]

    # Spy on recursion_guard.delegation_hop_allowed to prove it enforces Hop 3 refusal
    guard_calls: list[dict[str, Any]] = []
    real_hop_allowed = rg.delegation_hop_allowed

    def spy_hop_allowed(**kw: Any):
        res = real_hop_allowed(**kw)
        guard_calls.append({"kw": kw, "res": res})
        return res

    monkeypatch.setattr(rg, "delegation_hop_allowed", spy_hop_allowed)
    before_count = _count_mandates()

    # Hop 3a: Approval gate MUST mechanically deny Agent C calling Task (no escalation!)
    ag_c = get_agent_registry_entry(hop_c["agent_id"])
    denied_raw = gate.gate(
        agent=ag_c, run_id=hop_c["run_id"],
        tc=_tc("Task", description="Hop D", prompt="Forbidden hop D", subagent_type="researcher"),
    )
    assert denied_raw is not None
    denied = json.loads(denied_raw)
    assert denied["status"] == "denied" and denied["code"] == "MANDATE_DENIED"
    assert "max_depth" in denied["error"]

    # Hop 3b: Facade MUST refuse Agent C delegating to Agent D
    hop_d = facade.execute(
        owner_user_id=OWNER, origin_session_id=sid, parent_run_id=hop_c["run_id"],
        parent_agent_id=hop_c["agent_id"], description="Hop D", prompt="Forbidden hop D",
        subagent_type="researcher", model="", run_in_background=True,
        budget_tokens=5_000,
    )
    assert hop_d["status"] == "error"
    assert hop_d["code"] == "MAX_DEPTH_EXCEEDED"

    # Hop 3c: Direct contract service dispatch MUST refuse Agent C even if facade is bypassed
    direct_d = svc.dispatch_agent(
        owner_user_id=OWNER, origin_session_id=sid, parent_run_id=hop_c["run_id"],
        parent_agent_id=hop_c["agent_id"], goal="Bypass attempt", role="researcher",
        tool_policy="read-only-runtime", allowed_tools=list(m_c["allowed_tools"]),
        budget_tokens=1000, max_turns=4, deadline_at=m_c["deadline_at"],
        mandate={
            **m_c,
            "mandate_id": "mnd-bypass-d",
            "parent_mandate_id": m_c["mandate_id"],
            "depth": 3,
            "budget_tokens": 1000,
            "max_turns": 4,
            "max_depth": 0,
            "max_fanout": 0,
            "authority_kind": "delegated",
        },
    )
    assert direct_d["status"] == "error"
    assert direct_d["code"] == "MAX_DEPTH_EXCEEDED"

    # Hop 3d: Direct DB mandate persistence MUST refuse
    with pytest.raises(mandates.MandateDelegationError) as exc:
        mandates.record(
            assignment_id="asg-direct-db-d",
            mandate={
                **m_c,
                "mandate_id": "mnd-direct-db-d",
                "parent_mandate_id": m_c["mandate_id"],
                "depth": 3,
                "max_depth": 0,
                "max_fanout": 0,
                "authority_kind": "delegated",
            },
        )
    assert exc.value.code == "MAX_DEPTH_EXCEEDED"

    # Zero new mandates created; recursion_guard actually evaluated remaining_depth=0 -> False
    assert _count_mandates() == before_count
    assert any(c["kw"]["remaining_depth"] == 0 and c["res"][0] is False for c in guard_calls)


# ═══════════════════════════════════════════════════════════════════════════
# 2. BACKWARDS COMPATIBILITY: max_depth=0, max_fanout=0 (823 existing mandates)
# ═══════════════════════════════════════════════════════════════════════════
def test_zero_depth_legacy_mandate_executes_own_tools_but_cannot_delegate(dispatch_env):
    """Default (0, 0) mandates keep working for own tools and mechanically refuse delegation."""
    sid = dispatch_env["session_id"]
    out = facade.execute(
        owner_user_id=OWNER, origin_session_id=sid, parent_run_id="run-root",
        parent_agent_id="jarvis", description="Legacy task", prompt="Read a file",
        subagent_type="researcher", model="", run_in_background=True,
        budget_tokens=10_000,
    )
    assert out["status"] == "accepted"
    m = mandates.get(assignment_id=out["assignment_id"])
    assert m is not None
    assert (m["max_depth"], m["max_fanout"]) == (0, 0)

    # Normal in-scope tool execution still passes cleanly
    ag = get_agent_registry_entry(out["agent_id"])
    assert gate.gate(
        agent=ag, run_id=out["run_id"],
        tc=_tc("read_file", path=f"{dispatch_env['repo']}/README.md"),
    ) is None

    # Delegation via gate is refused mechanically (never escalates to Bjørn)
    denied = json.loads(gate.gate(
        agent=ag, run_id=out["run_id"],
        tc=_tc("Task", description="Sub", prompt="Delegate", subagent_type="researcher"),
    ))
    assert denied["code"] == "MANDATE_DENIED"

    # Delegation via facade is refused with MAX_DEPTH_EXCEEDED
    child = facade.execute(
        owner_user_id=OWNER, origin_session_id=sid, parent_run_id=out["run_id"],
        parent_agent_id=out["agent_id"], description="Sub", prompt="Delegate",
        subagent_type="researcher", model="", run_in_background=True,
        budget_tokens=2_000,
    )
    assert child["status"] == "error" and child["code"] == "MAX_DEPTH_EXCEEDED"


# ═══════════════════════════════════════════════════════════════════════════
# 3. FANOUT LIMIT ENFORCEMENT
# ═══════════════════════════════════════════════════════════════════════════
def test_fanout_limit_allows_up_to_cap_and_refuses_next_child(dispatch_env):
    sid = dispatch_env["session_id"]
    parent = facade.execute(
        owner_user_id=OWNER, origin_session_id=sid, parent_run_id="run-root",
        parent_agent_id="jarvis", description="Coordinator", prompt="Spawn two workers",
        subagent_type="researcher", model="", run_in_background=True,
        budget_tokens=50_000, max_depth=1, max_fanout=2,
    )
    assert parent["status"] == "accepted"
    p_ag = get_agent_registry_entry(parent["agent_id"])

    # Two children succeed
    for i in (1, 2):
        assert gate.gate(
            agent=p_ag, run_id=parent["run_id"],
            tc=_tc("Task", description=f"Child {i}", prompt=f"Work {i}", subagent_type="researcher"),
        ) is None
        c = facade.execute(
            owner_user_id=OWNER, origin_session_id=sid, parent_run_id=parent["run_id"],
            parent_agent_id=parent["agent_id"], description=f"Child {i}", prompt=f"Work {i}",
            subagent_type="researcher", model="", run_in_background=True,
            budget_tokens=5_000,
        )
        assert c["status"] == "accepted", c

    # 3rd child is refused at BOTH gate and facade
    denied = json.loads(gate.gate(
        agent=p_ag, run_id=parent["run_id"],
        tc=_tc("Task", description="Child 3", prompt="Too many", subagent_type="researcher"),
    ))
    assert denied["code"] == "MANDATE_DENIED" and "fanout" in denied["error"]

    c3 = facade.execute(
        owner_user_id=OWNER, origin_session_id=sid, parent_run_id=parent["run_id"],
        parent_agent_id=parent["agent_id"], description="Child 3", prompt="Too many",
        subagent_type="researcher", model="", run_in_background=True,
        budget_tokens=5_000,
    )
    assert c3["status"] == "error" and c3["code"] == "MAX_FANOUT_EXCEEDED"


def test_team_dispatch_refused_when_member_count_exceeds_parent_fanout(dispatch_env):
    sid = dispatch_env["session_id"]
    parent = facade.execute(
        owner_user_id=OWNER, origin_session_id=sid, parent_run_id="run-root",
        parent_agent_id="jarvis", description="Coordinator", prompt="Spawn team",
        subagent_type="researcher", model="", run_in_background=True,
        budget_tokens=50_000, max_depth=1, max_fanout=2,
    )
    assert parent["status"] == "accepted"

    res = facade.execute_team(
        owner_user_id=OWNER, origin_session_id=sid, parent_run_id=parent["run_id"],
        parent_agent_id=parent["agent_id"], description="Big team", prompt="Analyze",
        team={"name": "trio", "members": [
            {"role": "researcher", "task": "part 1"},
            {"role": "critic", "task": "part 2"},
            {"role": "planner", "task": "part 3"},
        ]},
        budget_tokens=5_000,
    )
    assert res["status"] == "error" and res["code"] == "MAX_FANOUT_EXCEEDED"


# ═══════════════════════════════════════════════════════════════════════════
# 4. MONOTONIC NARROWING & REVOCATION ON AGENT MANDATES
# ═══════════════════════════════════════════════════════════════════════════
def test_child_cannot_widen_depth_fanout_or_side_effect(dispatch_env):
    sid = dispatch_env["session_id"]
    parent = facade.execute(
        owner_user_id=OWNER, origin_session_id=sid, parent_run_id="run-root",
        parent_agent_id="jarvis", description="Read coordinator", prompt="Read only",
        subagent_type="researcher", model="", run_in_background=True,
        budget_tokens=30_000, max_depth=2, max_fanout=2,
    )
    assert parent["status"] == "accepted"

    # Cannot keep same max_depth (must strictly decrement: <= 1)
    same_depth = facade.execute(
        owner_user_id=OWNER, origin_session_id=sid, parent_run_id=parent["run_id"],
        parent_agent_id=parent["agent_id"], description="Widen depth", prompt="No",
        subagent_type="researcher", model="", run_in_background=True,
        budget_tokens=5_000, max_depth=2, max_fanout=2,
    )
    assert same_depth["status"] == "error" and same_depth["code"] == "MAX_DEPTH_EXCEEDED"

    # Cannot widen max_fanout above parent's 2
    wide_fanout = facade.execute(
        owner_user_id=OWNER, origin_session_id=sid, parent_run_id=parent["run_id"],
        parent_agent_id=parent["agent_id"], description="Widen fanout", prompt="No",
        subagent_type="researcher", model="", run_in_background=True,
        budget_tokens=5_000, max_depth=1, max_fanout=3,
    )
    assert wide_fanout["status"] == "error" and wide_fanout["code"] == "MAX_FANOUT_EXCEEDED"

    # Read-only parent cannot delegate a writing executor (worktree-write)
    write_escalation = facade.execute(
        owner_user_id=OWNER, origin_session_id=sid, parent_run_id=parent["run_id"],
        parent_agent_id=parent["agent_id"], description="Escalate write", prompt="Edit files",
        subagent_type="executor", model="", run_in_background=True,
        budget_tokens=5_000,
    )
    assert write_escalation["status"] == "error" and write_escalation["code"] == "MANDATE_SCOPE_EXCEEDED"


def test_revoking_parent_mandate_cascades_and_blocks_descendant_effects(dispatch_env):
    sid = dispatch_env["session_id"]
    p = facade.execute(
        owner_user_id=OWNER, origin_session_id=sid, parent_run_id="run-root",
        parent_agent_id="jarvis", description="Parent", prompt="Parent work",
        subagent_type="researcher", model="", run_in_background=True,
        budget_tokens=30_000, max_depth=2, max_fanout=2,
    )
    c = facade.execute(
        owner_user_id=OWNER, origin_session_id=sid, parent_run_id=p["run_id"],
        parent_agent_id=p["agent_id"], description="Child", prompt="Child work",
        subagent_type="researcher", model="", run_in_background=True,
        budget_tokens=10_000, max_depth=1, max_fanout=1,
    )
    assert p["status"] == "accepted" and c["status"] == "accepted"
    m_p = mandates.get(assignment_id=p["assignment_id"])
    m_c = mandates.get(assignment_id=c["assignment_id"])
    assert m_p is not None and m_c is not None

    rev = mandates.revoke(mandate_id=m_p["mandate_id"], reason="owner stopped chain")
    assert set(rev["revoked_ids"]) == {m_p["mandate_id"], m_c["mandate_id"]}

    # Previously admitted child is now blocked at effect boundary even for read_file
    ag_c = get_agent_registry_entry(c["agent_id"])
    denied = json.loads(gate.gate(
        agent=ag_c, run_id=c["run_id"],
        tc=_tc("read_file", path=f"{dispatch_env['repo']}/README.md"),
    ))
    assert denied["code"] == "MANDATE_DENIED" and "tilbagekaldt" in denied["error"]

    # And cannot delegate onward
    gc = facade.execute(
        owner_user_id=OWNER, origin_session_id=sid, parent_run_id=c["run_id"],
        parent_agent_id=c["agent_id"], description="Grandchild", prompt="Blocked",
        subagent_type="researcher", model="", run_in_background=True,
        budget_tokens=2_000,
    )
    assert gc["status"] == "error" and gc["code"] == "MANDATE_REVOKED"


# ═══════════════════════════════════════════════════════════════════════════
# 5. NEXUS DELEGATED AUTHORITY GRANTS (Spec: Owner -> AI A -> AI B -> Effect)
# ═══════════════════════════════════════════════════════════════════════════
def _grant_mandate(pid: str, *, caps: tuple[str, ...], grant_id: str = "") -> dict[str, Any]:
    m: dict[str, Any] = {
        "principal_id": pid,
        "role": "external_peer",
        "state": "active",
        "capabilities": list(caps),
    }
    if grant_id:
        m["delegated_grant_id"] = grant_id
    return m


def test_nexus_grant_multi_hop_owner_to_ai_a_to_ai_b_and_depth_limit(isolated_runtime, monkeypatch):
    """Owner -> external:claude (max_depth=1) -> external:codex (max_depth=0) -> external:gemini REFUSED."""
    from core.services import mcp_capabilities

    # Allow external peers to reach grant.* operations through the real gateway
    monkeypatch.setattr(mcp_capabilities, "authorize_operation", lambda role, op, uid: (True, ""))

    # Non-owner cannot issue owner_direct root grant
    with pytest.raises(auth.DelegationError) as e_non_owner:
        auth.issue_root_grant(
            issuer_principal="external:claude", issuer_role="external_peer",
            subject_principal="external:codex", allowed_operations=["repo.read"],
            max_side_effect="read", expires_at=FUTURE,
        )
    assert e_non_owner.value.code == "OWNER_APPROVAL_REQUIRED"

    # Owner issues root grant to external:claude with 1 onward hop, fanout=2
    root = auth.issue_root_grant(
        issuer_principal=OWNER, issuer_role="owner",
        subject_principal="external:claude",
        allowed_operations=["repo.read", "grant.delegate", "grant.verify"],
        allowed_tools=["read_file", "find_files", "Task"],
        workspace_roots=["/work/repo"],
        max_side_effect="read",
        can_delegate=True, max_depth=1, max_fanout=2,
        permitted_delegates=["external:codex", "external:gemini"],
        budget_tokens=1000, expires_at=FUTURE,
        approval_ref="appr-owner-1", payload_hash="sha256:root",
    )
    assert root["authority_kind"] == "owner_direct"
    assert root["root_owner_grant_id"] == root["grant_id"]

    # Hop 1 via real nexus_operations.act("grant.delegate"): external:claude -> external:codex
    claude_m = _grant_mandate(
        "external:claude",
        caps=("nexus.grant.read", "nexus.grant.delegate", "nexus.grant.revoke"),
        grant_id=root["grant_id"],
    )
    res_child = ops.act(
        claude_m, "external_peer", "external:claude", "grant.delegate",
        {
            "parent_grant_id": root["grant_id"],
            "subject_principal": "external:codex",
            "allowed_operations": ["repo.read", "grant.verify"],
            "allowed_tools": ["read_file"],
            "workspace_roots": ["/work/repo/core"],
            "max_side_effect": "read",
            "can_delegate": False, "max_depth": 0, "max_fanout": 0,
            "budget_tokens": 500, "expires_at": NEAR_FUTURE,
        },
    )
    assert res_child["status"] == "ok", res_child
    child = res_child["result"]["grant"]
    assert child["authority_kind"] == "delegated"
    assert child["parent_grant_id"] == root["grant_id"]
    assert child["root_owner_grant_id"] == root["grant_id"]
    assert child["depth"] == 1

    # Verify distinct provenance (verified_delegated vs owner_direct)
    codex_m = _grant_mandate(
        "external:codex",
        caps=("nexus.grant.read", "nexus.grant.delegate", "nexus.repo.read"),
        grant_id=child["grant_id"],
    )
    verified = ops.read(
        codex_m, "external_peer", "external:codex", "grant.verify",
        {"grant_id": child["grant_id"], "operation": "repo.read", "workspace_path": "/work/repo/core/x.py"},
    )
    assert verified["status"] == "ok", verified
    env = verified["result"]
    assert env["authority_kind"] == "verified_delegated"
    assert env["root_owner_principal"] == OWNER
    assert env["issuer_principal"] == "external:claude"
    assert env["subject_principal"] == "external:codex"
    assert env["chain_ids"] == [root["grant_id"], child["grant_id"]]

    # Hop 2: execution-only external:codex attempts onward delegation -> REFUSED!
    refused = auth.delegate_grant
    with pytest.raises(auth.DelegationError) as exc:
        refused(
            caller_principal="external:codex",
            params={"parent_grant_id": child["grant_id"], "subject_principal": "external:gemini"},
        )
    assert exc.value.code == "DELEGATION_NOT_PERMITTED"

    # Scope widening / unpermitted delegate / self-delegation / unknown field / destructive ALL refused
    for bad_params, expected_code in (
        ({"parent_grant_id": root["grant_id"], "subject_principal": "external:claude"}, "SELF_DELEGATION"),
        ({"parent_grant_id": root["grant_id"], "subject_principal": "external:muse"}, "DELEGATE_NOT_PERMITTED"),
        ({"parent_grant_id": root["grant_id"], "subject_principal": "external:gemini",
          "allowed_operations": ["repo.read", "workspace.write"]}, "SCOPE_WIDENING"),
        ({"parent_grant_id": root["grant_id"], "subject_principal": "external:gemini",
          "workspace_roots": ["/etc"]}, "SCOPE_WIDENING"),
        ({"parent_grant_id": root["grant_id"], "subject_principal": "external:gemini",
          "max_side_effect": "destructive"}, "OWNER_APPROVAL_REQUIRED"),
        ({"parent_grant_id": root["grant_id"], "subject_principal": "external:gemini",
          "budget_tokens": 1001}, "BUDGET_WIDENING"),
        ({"parent_grant_id": root["grant_id"], "subject_principal": "external:gemini",
          "max_depth": 1, "max_fanout": 1, "can_delegate": True}, "SCOPE_WIDENING"),
        ({"parent_grant_id": root["grant_id"], "subject_principal": "external:gemini",
          "authority_kind": "owner_direct"}, "UNKNOWN_AUTHORITY_FIELD"),
        ({"parent_grant_id": root["grant_id"], "subject_principal": "external:gemini",
          "tenant": "other-tenant"}, "TENANT_MISMATCH"),
    ):
        with pytest.raises(auth.DelegationError) as err:
            auth.delegate_grant(caller_principal="external:claude", params=bad_params)
        assert err.value.code == expected_code, (bad_params, err.value.code)

    # Fanout cap=2: 2nd child succeeds, 3rd child is refused
    child2 = auth.delegate_grant(
        caller_principal="external:claude",
        params={"parent_grant_id": root["grant_id"], "subject_principal": "external:gemini",
                "allowed_operations": ["repo.read"]},
    )
    assert child2["depth"] == 1
    with pytest.raises(auth.DelegationError) as e_fan:
        auth.delegate_grant(
            caller_principal="external:claude",
            params={"parent_grant_id": root["grant_id"], "subject_principal": "external:codex",
                    "allowed_operations": ["repo.read"]},
        )
    assert e_fan.value.code == "MAX_FANOUT_EXCEEDED"


def test_shared_root_budget_is_never_cloned_and_revocation_cascades(isolated_runtime):
    root = auth.issue_root_grant(
        issuer_principal=OWNER, issuer_role="owner",
        subject_principal="external:claude",
        allowed_operations=["repo.read"],
        max_side_effect="read",
        can_delegate=True, max_depth=1, max_fanout=2,
        budget_tokens=1000, expires_at=FUTURE,
    )
    c1 = auth.delegate_grant(
        caller_principal="external:claude",
        params={"parent_grant_id": root["grant_id"], "subject_principal": "external:codex",
                "budget_tokens": 800},
    )
    c2 = auth.delegate_grant(
        caller_principal="external:claude",
        params={"parent_grant_id": root["grant_id"], "subject_principal": "external:gemini",
                "budget_tokens": 800},
    )

    # Shared root pool is 1000 total (NOT 800 + 800 = 1600)
    r1 = auth.reserve_root_budget(
        grant_id=c1["grant_id"], subject_principal="external:codex",
        effect_key="eff-1", budget_tokens=600, operation="repo.read", payload_hash="h1",
    )
    assert r1["replayed"] is False
    # Idempotent replay does NOT double-debit
    r1_dup = auth.reserve_root_budget(
        grant_id=c1["grant_id"], subject_principal="external:codex",
        effect_key="eff-1", budget_tokens=600, operation="repo.read", payload_hash="h1",
    )
    assert r1_dup["replayed"] is True
    # Conflicting replay on same effect_key fails closed
    with pytest.raises(auth.DelegationError) as e_conf:
        auth.reserve_root_budget(
            grant_id=c1["grant_id"], subject_principal="external:codex",
            effect_key="eff-1", budget_tokens=600, operation="repo.read", payload_hash="DIFFERENT",
        )
    assert e_conf.value.code == "IDEMPOTENCY_CONFLICT"

    # c2 can reserve remaining 400, but 401 exceeds shared root budget 1000
    with pytest.raises(auth.DelegationError) as e_root:
        auth.reserve_root_budget(
            grant_id=c2["grant_id"], subject_principal="external:gemini",
            effect_key="eff-2", budget_tokens=401, operation="repo.read",
        )
    assert e_root.value.code == "ROOT_BUDGET_EXHAUSTED"

    r2 = auth.reserve_root_budget(
        grant_id=c2["grant_id"], subject_principal="external:gemini",
        effect_key="eff-2", budget_tokens=400, operation="repo.read",
    )
    assert r2["status"] == "active"

    # Unrelated principal cannot revoke
    with pytest.raises(auth.DelegationError) as e_unauth:
        auth.revoke_grant(grant_id=root["grant_id"], actor_principal="external:muse")
    assert e_unauth.value.code == "DENIED"

    # Owner revokes root -> cascades to c1, c2 and cancels active reservations
    rev = auth.revoke_grant(grant_id=root["grant_id"], actor_principal=OWNER, actor_role="owner", reason="stop")
    assert set(rev["revoked_ids"]) == {root["grant_id"], c1["grant_id"], c2["grant_id"]}
    assert rev["cancelled_reservations"] == 2

    with pytest.raises(auth.DelegationError) as e_ver:
        auth.verify_grant(grant_id=c2["grant_id"], subject_principal="external:gemini")
    assert e_ver.value.code == "GRANT_REVOKED"


# ═══════════════════════════════════════════════════════════════════════════
# 6. BRIDGE: Nexus Delegated Grant -> Jarvis Agent Mandate -> Live Revocation
# ═══════════════════════════════════════════════════════════════════════════
def test_jarvis_mandate_bound_to_nexus_grant_enforces_provenance_and_live_revocation(dispatch_env):
    sid = dispatch_env["session_id"]
    repo = dispatch_env["repo"]

    root = auth.issue_root_grant(
        issuer_principal=OWNER, issuer_role="owner",
        subject_principal="external:claude",
        allowed_operations=["repo.read"],
        allowed_tools=["read_file", "find_files", "Task"],
        workspace_roots=[repo],
        max_side_effect="read",
        can_delegate=True, max_depth=2, max_fanout=2,
        budget_tokens=20_000, expires_at=FUTURE,
    )
    sub = auth.delegate_grant(
        caller_principal="external:claude",
        params={
            "parent_grant_id": root["grant_id"],
            "subject_principal": "external:codex",
            "allowed_tools": ["read_file", "Task"],
            "workspace_roots": [repo],
            "max_side_effect": "read",
            "can_delegate": True, "max_depth": 1, "max_fanout": 1,
            "budget_tokens": 12_000,
        },
    )

    # Dispatch Jarvis worker under verified delegated Nexus grant
    out = facade.execute(
        owner_user_id=OWNER, origin_session_id=sid, parent_run_id="run-root",
        parent_agent_id="jarvis", description="Delegated audit", prompt="Audit repo",
        subagent_type="researcher", model="", run_in_background=True,
        budget_tokens=15_000, max_depth=1, max_fanout=1, grant_id=sub["grant_id"],
    )
    assert out["status"] == "accepted", out
    m = mandates.get(assignment_id=out["assignment_id"])
    assert m is not None
    assert m["authority_kind"] == "verified_delegated"
    assert m["grant_id"] == sub["grant_id"]
    assert m["budget_tokens"] == 12_000  # clamped to grant's budget
    assert set(m["allowed_tools"]) == {"read_file", "Task"}

    # Tool allowed while grant is active
    ag = get_agent_registry_entry(out["agent_id"])
    assert gate.gate(agent=ag, run_id=out["run_id"], tc=_tc("read_file", path=f"{repo}/README.md")) is None

    # Owner revokes ROOT Nexus grant -> Jarvis approval gate immediately blocks descendant worker!
    auth.revoke_grant(grant_id=root["grant_id"], actor_principal=OWNER, actor_role="owner", reason="revoked")
    denied = json.loads(gate.gate(
        agent=ag, run_id=out["run_id"],
        tc=_tc("read_file", path=f"{repo}/README.md"),
    ))
    assert denied["code"] == "MANDATE_DENIED" and "tilbagekaldt" in denied["error"]


def test_legacy_pre_migration_mandate_row_survives_schema_upgrade_and_blocks_delegation(isolated_runtime):
    """Simulates the 823 existing production rows (20 columns, max_depth=0, max_fanout=0)."""
    from core.runtime.db_core import connect

    conn = connect()
    conn.execute("DROP TABLE IF EXISTS agent_assignment_mandates")
    conn.execute(
        """
        CREATE TABLE agent_assignment_mandates (
            mandate_id TEXT PRIMARY KEY,
            assignment_id TEXT NOT NULL UNIQUE,
            owner_user_id TEXT NOT NULL,
            origin_session_id TEXT NOT NULL,
            parent_run_id TEXT NOT NULL DEFAULT '',
            original_mandate_id TEXT NOT NULL DEFAULT '',
            target TEXT NOT NULL,
            workspace_roots_json TEXT NOT NULL DEFAULT '[]',
            allowed_tools_json TEXT NOT NULL DEFAULT '[]',
            tool_policy TEXT NOT NULL,
            granted_side_effect TEXT NOT NULL,
            original_side_effect TEXT NOT NULL,
            budget_tokens INTEGER NOT NULL,
            max_turns INTEGER NOT NULL,
            max_depth INTEGER NOT NULL,
            max_fanout INTEGER NOT NULL,
            deadline_at TEXT NOT NULL,
            expected_result TEXT NOT NULL,
            return_address TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "INSERT INTO agent_assignment_mandates VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            "mnd-legacy-823", "asg-legacy-823", OWNER, "session-legacy", "run-legacy",
            "origin:session-legacy", "runtime-container", "[]", '["read_file"]',
            "read-only-runtime", "read", "read", 8000, 8, 0, 0,
            FUTURE, "legacy result", "agent-inbox:legacy", "2026-12-01T00:00:00+00:00",
        ),
    )
    conn.commit()

    # Migration adds new columns with backwards-compatible defaults
    mandates.ensure_mandate_tables(conn)
    conn.commit()
    row = mandates.get(assignment_id="asg-legacy-823")
    assert row is not None
    assert (row["max_depth"], row["max_fanout"], row["depth"]) == (0, 0, 0)
    assert row["authority_kind"] == "owner_direct"
    assert row["parent_mandate_id"] == "" and row["revoked_at"] == ""

    # Chain verification passes for execution, but onward delegation is refused
    assert len(mandates.verify_chain(mandate_id="mnd-legacy-823")) == 1
    with pytest.raises(mandates.MandateDelegationError) as exc:
        mandates.check_delegation(parent_mandate_id="mnd-legacy-823")
    assert exc.value.code == "MAX_DEPTH_EXCEEDED"


def test_nexus_operations_intersects_delegated_grant_and_fails_closed_on_revoke(isolated_runtime, monkeypatch):
    from core.services import mcp_capabilities

    monkeypatch.setattr(mcp_capabilities, "authorize_operation", lambda role, op, uid: (True, ""))
    root = auth.issue_root_grant(
        issuer_principal=OWNER, issuer_role="owner",
        subject_principal="external:claude",
        allowed_operations=["grant.list"],
        max_side_effect="read",
        can_delegate=False, max_depth=0, max_fanout=0,
        budget_tokens=500, expires_at=FUTURE,
    )
    m = _grant_mandate(
        "external:claude",
        caps=("nexus.grant.read", "nexus.repo.read"),
        grant_id=root["grant_id"],
    )

    # In-scope operation passes
    ok = ops.read(m, "external_peer", "external:claude", "grant.list", {})
    assert ok["status"] == "ok", ok

    # Out-of-scope operation fails closed even though principal holds nexus.repo.read
    out_of_scope = ops.read(m, "external_peer", "external:claude", "repo.tree", {})
    assert out_of_scope["status"] == "error" and out_of_scope["code"] == "SCOPE_DENIED"

    # After revocation, even previously permitted operation fails closed
    auth.revoke_grant(grant_id=root["grant_id"], actor_principal=OWNER, actor_role="owner", reason="done")
    revoked = ops.read(m, "external_peer", "external:claude", "grant.list", {})
    assert revoked["status"] == "error" and revoked["code"] == "GRANT_REVOKED"


def test_recursion_guard_blocks_zero_and_negative_bounds(isolated_runtime):
    assert rg.can_spawn(0, max_depth=0) is False
    assert rg.can_spawn(-1, max_depth=0) is False
    assert rg.can_spawn(-1, max_depth=2) is False
    assert rg.fanout_allowed(1, max_fanout=0) is False
    assert rg.fanout_allowed(-1, max_fanout=2) is False
    assert rg.delegation_hop_allowed(remaining_depth=0, used_fanout=0, max_fanout=2)[0] is False
    assert rg.delegation_hop_allowed(remaining_depth=1, used_fanout=0, max_fanout=0)[0] is False
    assert rg.delegation_hop_allowed(remaining_depth=1, used_fanout=2, max_fanout=2)[0] is False
    assert rg.delegation_hop_allowed(remaining_depth=1, used_fanout=1, max_fanout=2)[0] is True
