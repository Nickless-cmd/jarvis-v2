"""Side-task execution authorization, extracted before rev3 admission changes."""
from __future__ import annotations
from datetime import UTC, datetime
from typing import Any
from core.services import side_tasks as _tasks

MANDATE_CAPABILITY = "side_task.run"


def dispatch_gate(record: dict[str, Any], *, now: float | None = None) -> tuple[bool, str]:
    """May this task start a run / agent / tool call / wake? Re-verified on EVERY call.

    Tasks without ``mandate_required`` keep the old contract. A task with it
    needs an authorization that (1) is bound to the CURRENT content hash —
    an edited payload inherits nothing — and (2) for ``mandate`` kind still
    verifies against the mandate store right now (revoked/expired/forged
    mandates fail). Registration, priority, claimant, earlier hand-over or a
    review are never an authorization.
    """
    if not record.get("mandate_required"):
        return True, ""
    auth = record.get("authorization")
    if not isinstance(auth, dict) or not auth:
        return False, "awaiting_mandate: ingen autorisation — kræver ejer-mandat eller owner-accept"
    if str(auth.get("content_hash") or "") != _tasks.content_hash(record.get("title"), record.get("prompt")):
        return False, "payload ændret efter autorisation — revalidering kræves"
    kind = str(auth.get("kind") or "")
    if kind == "owner_accept":
        if not str(auth.get("accepted_by") or "").strip():
            return False, "owner-accept uden beslutningstager"
        return True, ""
    if kind == "mandate":
        from core.services import session_mandate

        ok, why = session_mandate.verify_coverage(
            str(auth.get("mandate_id") or ""), MANDATE_CAPABILITY,
            session_id=str(auth.get("session_id") or ""), now=now)
        return (True, "") if ok else (False, f"mandat ugyldigt: {why}")
    return False, f"ukendt autorisationstype {kind!r}"


def _authorize(side_task_id: str, auth: dict[str, Any]) -> dict[str, Any]:
    with _tasks.med_laas(_tasks._STATE_KEY):
        items = _tasks._load_all()
        found = next((r for r in items if r.get("side_task_id") == side_task_id), None)
        if found is None:
            return {"status": "error", "error": f"unknown side_task_id {side_task_id}"}
        if str(found.get("status") or "") in _tasks._TERMINALE:
            return {"status": "error", "error": "opgaven er allerede lukket"}
        if not found.get("mandate_required"):
            return {"status": "error", "error": "opgaven kræver ikke autorisation"}
        auth = {**auth, "content_hash": _tasks.content_hash(found.get("title"), found.get("prompt")),
                "authorized_at": datetime.now(UTC).isoformat()}
        from core.services.side_task_inbox_adapter import authorization_evidence
        auth.update(authorization_evidence(found, auth))
        found["authorization"] = auth
        history = list(found.get("authorization_history") or [])
        history.append(auth)
        found["authorization_history"] = history[-20:]
        found["updated_at"] = auth["authorized_at"]
        _tasks._save_all(items)
    return {"status": "ok", "side_task_id": side_task_id, "authorization": auth}


def authorize_by_mandate(side_task_id: str, *, mandate_id: str, session_id: str = "",
                         actor: str = "jarvis") -> dict[str, Any]:
    """Jarvis plans within an existing covering mandate. Verified before it is written."""
    from core.services import session_mandate

    ok, why = session_mandate.verify_coverage(mandate_id, MANDATE_CAPABILITY, session_id=session_id)
    if not ok:
        return {"status": "error", "code": "MANDATE_INVALID", "error": why}
    return _authorize(side_task_id, {"kind": "mandate", "mandate_id": str(mandate_id),
                                     "session_id": str(session_id or ""), "decided_by": str(actor)})


def authorize_by_owner(side_task_id: str, *, accepted_by: str, role: str) -> dict[str, Any]:
    """Explicit owner accept of the concrete execution. Needs the verified owner role."""
    from core.services.nexus_collaboration import er_verificeret_ejer

    if not er_verificeret_ejer(role, accepted_by):
        return {"status": "error", "code": "NOT_OWNER", "error": "owner-accept kræver verificeret ejer"}
    return _authorize(side_task_id, {"kind": "owner_accept", "accepted_by": str(accepted_by),
                                     "decided_by": str(accepted_by)})


def accept_handover(side_task_id: str, *, accepted_by: str, approved_hash: str,
                    title: str, prompt: str, handover_key: str = "") -> dict[str, Any]:
    """The owner approved an exact proposal version and handed it over: that is an explicit
    owner accept for the intake task — but only if the task still carries exactly that content."""
    rec = _tasks.get(side_task_id)
    if rec is None or not rec.get("mandate_required"):
        return {"status": "error", "error": "ingen intake-opgave"}
    if (rec.get("content_hash") != _tasks.content_hash(title, prompt)
            or _tasks.content_hash(rec.get("title"), rec.get("prompt")) != _tasks.content_hash(title, prompt)):
        return {"status": "error", "error": "intake-opgaven har et andet indhold end den godkendte version"}
    if not str(accepted_by or "").strip():
        return {"status": "error", "error": "ingen godkender"}
    out = _authorize(side_task_id, {"kind": "owner_accept", "accepted_by": str(accepted_by),
                                    "decided_by": str(accepted_by), "approved_hash": str(approved_hash)})
    if out.get("status") == "ok":
        with _tasks.med_laas(_tasks._STATE_KEY):
            items = _tasks._load_all()
            found = next((r for r in items if r.get("side_task_id") == side_task_id), None)
            if found is not None:
                found["autonomy_mode"] = "inspect"  # same as the pre-existing hand-over contract
                if handover_key:
                    # proposal->task lineage of the approved version; `finding_key` stays the
                    # intake key so a replay of the same payload still deduplicates.
                    found["handover_key"] = str(handover_key)[:240]
                _tasks._save_all(items)
        out["side_task_id"] = side_task_id
    return out


def governance_state(record: dict[str, Any]) -> str:
    """received/registered/authorized/activated/executed — kept distinct (reviewed/integrated
    live on the agent assignment, not on the task)."""
    status = str(record.get("status") or "pending")
    if status in {"completed"}:
        return "executed"
    if status in {"activated", "running"}:
        return "activated"
    if status in _tasks._TERMINALE:
        return "closed"
    ok, _ = dispatch_gate(record)
    if record.get("mandate_required") and not ok:
        return "awaiting_mandate"
    return "authorized" if record.get("mandate_required") else "registered"

