"""Stable revisions for comparing independently obtained Nexus self views."""
from __future__ import annotations

import hashlib
import json
from typing import Any


def _digest(value: Any) -> str:
    return 'sha256:' + hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()).hexdigest()


def contract_revisions(mandate: dict[str, Any], operations: dict[str, Any]) -> dict[str, str]:
    """Fingerprint effective own authority and the public registry, never credentials."""
    authority = {key: mandate.get(key) for key in (
        'principal_id', 'kind', 'role', 'state', 'expires_at',
        'max_side_effect', 'runtime_authority', 'delegation', 'agent_pool',
    )}
    for key in ('capabilities', 'allowed_recipients'):
        authority[key] = sorted(str(value) for value in (mandate.get(key) or ()))
    return {
        'mandate_revision': _digest(authority),
        'registry_revision': _digest([{**operations[key].public(), "implemented": operations[key].load is not None}
                                     for key in sorted(operations)]),
    }
