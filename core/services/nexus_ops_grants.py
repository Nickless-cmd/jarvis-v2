"""Nexus delegated authority grant operations in the closed operation registry.

Spec: ``docs/specs/2026-12-08-nexus-delegated-authority.md``.
Reads go through ``nexus_read`` (``nexus.grant.read``); child grant issuance
and revocation go through ``nexus_act`` (``nexus.grant.delegate`` /
``nexus.grant.revoke``). Root ``owner_direct`` grants are never issued via
``nexus_act``.
"""
from __future__ import annotations

from core.services import nexus_delegated_authority as auth
from core.services.nexus_operation_contract import Operation

_GRANT_ID = {
    "type": "object",
    "required": ["grant_id"],
    "properties": {"grant_id": {"type": "string"}},
}

OPERATIONS: dict[str, Operation] = {
    "grant.list": Operation(
        id="grant.list",
        version="1",
        domain="grant",
        summary="List delegated authority grants where you are issuer or subject",
        capability="nexus.grant.read",
        mutation=False,
        approval="none",
        object_boundary="only grants where calling principal is issuer or subject",
        service="nexus_delegated_authority.list_grants_for_caller",
        input_schema={"type": "object", "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 200}}},
        limits={"max_rows": 200},
        status="tested",
        load=auth.list_grants_for_caller,
        evidence="versioned grant rows from nexus_delegated_grants",
    ),
    "grant.read": Operation(
        id="grant.read",
        version="1",
        domain="grant",
        summary="Read one delegated authority grant where you are issuer or subject",
        capability="nexus.grant.read",
        mutation=False,
        approval="none",
        object_boundary="only grants where calling principal is issuer or subject; foreign grants answer NOT_FOUND",
        service="nexus_delegated_authority.read_grant_for_caller",
        input_schema=_GRANT_ID,
        status="tested",
        load=auth.read_grant_for_caller,
        evidence="persisted versioned grant record",
    ),
    "grant.verify": Operation(
        id="grant.verify",
        version="1",
        domain="grant",
        summary="Verify a grant's full ancestor chain and effective narrowed scope",
        capability="nexus.grant.read",
        mutation=False,
        approval="none",
        object_boundary="only grants where calling principal is issuer or subject; fail-closed on invalid chain",
        service="nexus_delegated_authority.verify_grant_for_caller",
        input_schema={
            "type": "object",
            "required": ["grant_id"],
            "properties": {
                "grant_id": {"type": "string"},
                "operation": {"type": "string"},
                "tool_name": {"type": "string"},
                "side_effect": {"type": "string"},
                "workspace_path": {"type": "string"},
            },
        },
        status="tested",
        load=auth.verify_grant_for_caller,
        evidence="verified provenance chain and intersected effective scope",
    ),
    "grant.delegate": Operation(
        id="grant.delegate",
        version="1",
        domain="grant",
        summary="Issue a strictly narrowed child grant from a parent grant where you are subject",
        capability="nexus.grant.delegate",
        mutation=True,
        approval="none",
        object_boundary="caller must be parent subject with can_delegate=True, remaining max_depth > 0 and fanout capacity; strictly monotonic narrowing",
        service="nexus_delegated_authority.delegate_grant_for_caller",
        input_schema={
            "type": "object",
            "required": ["parent_grant_id", "subject_principal"],
            "properties": {
                "parent_grant_id": {"type": "string"},
                "subject_principal": {"type": "string"},
                "allowed_operations": {"type": "array", "items": {"type": "string"}},
                "allowed_tools": {"type": "array", "items": {"type": "string"}},
                "workspace_roots": {"type": "array", "items": {"type": "string"}},
                "max_side_effect": {"type": "string"},
                "can_delegate": {"type": "boolean"},
                "max_depth": {"type": "integer", "minimum": 0},
                "max_fanout": {"type": "integer", "minimum": 0},
                "permitted_delegates": {"type": "array", "items": {"type": "string"}},
                "budget_tokens": {"type": "integer", "minimum": 0},
                "not_before": {"type": "string"},
                "expires_at": {"type": "string"},
                "tenant": {"type": "string"},
                "audience": {"type": "string"},
                "approval_ref": {"type": "string"},
                "payload_hash": {"type": "string"},
            },
        },
        status="tested",
        load=auth.delegate_grant_for_caller,
        evidence="persisted child grant row and nexus.grant_delegated audit event",
    ),
    "grant.revoke": Operation(
        id="grant.revoke",
        version="1",
        domain="grant",
        summary="Revoke a grant you issued (or as owner) and cascade to all descendants",
        capability="nexus.grant.revoke",
        mutation=True,
        approval="none",
        object_boundary="owner or issuer along ancestor chain; cascades atomically to descendants and active reservations",
        service="nexus_delegated_authority.revoke_grant_for_caller",
        input_schema={
            "type": "object",
            "required": ["grant_id"],
            "properties": {
                "grant_id": {"type": "string"},
                "reason": {"type": "string"},
            },
        },
        status="tested",
        load=auth.revoke_grant_for_caller,
        evidence="revoked grant IDs, cancelled reservations and nexus.grant_revoked audit event",
    ),
}
