"""Owner-controlled switches for the standing Nexus-intake / agent-integration policy.

Measured 4/12-2026: the gates that decide who may register a task and who may
approve an agent integration lived only in code paths. The owner-approved
policy change (side-4818f75209) needs (a) an emergency stop and (b) a readable
statement of which gates changed and which still hold. Both live here, in the
authoritative layer — not in a prompt.

Defaults are the owner-approved policy (intake on, policy integration on).
`emergency_stop()` turns BOTH off; intake then fails closed and every
integration goes back to the human approval path. Nothing is deleted.
"""
from __future__ import annotations

import time
from typing import Any

from core.runtime import state_store

STORE = "governance_policy"
INTAKE_PRINCIPALS = ("external:chatgpt", "external:claude")
_DEFAULTS: dict[str, Any] = {
    "auto_intake": True,
    "intake_principals": list(INTAKE_PRINCIPALS),
    "policy_integration": True,
    "stopped_at": 0.0,
    "stopped_reason": "",
}


def get() -> dict[str, Any]:
    data = state_store.load_json_private(STORE, {})
    out = dict(_DEFAULTS)
    if isinstance(data, dict):
        out.update({k: data[k] for k in _DEFAULTS if k in data})
    return out


def _put(update: dict[str, Any]) -> dict[str, Any]:
    with state_store.med_laas(STORE):
        cur = get()
        cur.update(update)
        state_store.save_json_private(STORE, cur)
    return cur


def intake_allowed(principal_id: str) -> tuple[bool, str]:
    pol = get()
    if not pol["auto_intake"]:
        return False, "automatisk intake er slået fra (nødstop eller owner-beslutning)"
    if str(principal_id or "") not in set(pol["intake_principals"]):
        return False, f"principalen {principal_id!r} har ingen eksplicit intake-policy"
    return True, ""


def policy_integration_enabled() -> bool:
    return bool(get()["policy_integration"])


def emergency_stop(reason: str) -> dict[str, Any]:
    why = str(reason or "").strip()
    if not why:
        raise ValueError("nødstop kræver en grund")
    return _put({"auto_intake": False, "policy_integration": False,
                 "stopped_at": time.time(), "stopped_reason": why})


def resume(*, auto_intake: bool = True, policy_integration: bool = True) -> dict[str, Any]:
    return _put({"auto_intake": bool(auto_intake), "policy_integration": bool(policy_integration),
                 "stopped_at": 0.0, "stopped_reason": ""})


def gate_report() -> dict[str, Any]:
    """What the owner can read: which gates changed, which still hold."""
    pol = get()
    return {
        "policy": pol,
        "changed": [
            "intake: authenticated proposals from external:chatgpt/external:claude are registered "
            "as side tasks without an owner dialog (registration only)",
            "agent integration: Jarvis may approve NORMAL integration of his own agents' work under "
            "a verified owner mandate covering agent_integration:<repo>, with an independent positive "
            "review bound to the exact diff and green tests run by the runtime",
        ],
        "unchanged": [
            "registered != authorized: a task with mandate_required never starts until a verified "
            "covering mandate or explicit owner accept exists (re-verified at every dispatch)",
            "human approval still required for protected paths (deploy/release/CI/secrets/mandate/"
            "policy/hooks), deletions, and any integration without mandate/review/green tests",
            "deployment gate, branch policy, reference-transaction gate, force-push/amend of main",
            "Jarvis cannot decide kind=integration through decide_as_parent",
        ],
        "emergency_stop": "governance_policy.emergency_stop(reason) disables auto intake and policy integration",
    }
