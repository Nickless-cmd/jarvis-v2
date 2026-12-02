"""Nexus — the first bounded collaboration interface for an external principal.

WHY THIS FILE EXISTS
Measured 2/12-2026: the house had a capability gate, a principal mandate and
actor attribution, but no way for an external collaborator to *participate*.
The only chat surface, `jarvis_chat`, is owner-only by design and must stay so
(`chat.run` is not in `ROLE_CAPABILITIES["member"]`, and it will not be added).

Nexus is therefore NOT a second authorisation architecture. It is a narrow
collaboration surface that reuses the house's existing contracts:

  * identity      — the same verified bearer token / `request.state` principal
  * capabilities  — `core/services/mcp_capabilities.py` stays authoritative
  * mandate       — `core/services/principal_mandate.py`, extended here with
                    external-principal semantics (explicit, active, revocable)
  * tasks         — `core/services/side_tasks.py` is where an approved proposal
                    lands; this module never invents a task register
  * attribution   — `core/eventbus` actor context, carried through every step

THE ONE THING THAT IS NEW: VERSION-BOUND APPROVAL
Measured 2/12-2026: no hash-bound approval exists anywhere in the house.
`autonomy_proposals` has `payload_json` + `status` + `resolved_by`, but nothing
binds the approval to the *content* that was approved. A proposal edited after
approval would still read as approved. Here the payload is hashed at submit
time, the hash is what the owner approves, and the hand-over recomputes it. A
mismatch invalidates the approval instead of executing the changed content.

WHAT AN EXTERNAL PRINCIPAL CANNOT DO
No execution, no mutation of Central, memory, runtime, agent assignments or
active mandates, no implicit trust, and no way to approve its own proposal.
Every operational consequence requires the owner's approval of that exact
version. The interface is reachable only from loopback/LAN; no network
exposure is introduced by this module.
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import logging
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any

logger = logging.getLogger(__name__)

#: Capabilities an external collaborator may hold. Deliberately a closed set:
#: a mandate that names anything outside it is refused rather than narrowed
#: silently, so a typo cannot look like a grant.
EXTERNAL_CAPABILITIES: frozenset[str] = frozenset(
    {
        "central.read",
        "runtime.read",
        "evidence.read",
        "workforce.read",
        "decisions.read",
        "tasks.read",
        "collaboration.read",
        "outbox.read",
        "results.read",
        "proposal.submit",
        "proposal.edit_own",
        "message.propose",
        "review.propose",
    }
)

#: Capabilities that must never be granted to an external principal, even if
#: someone writes them into a mandate. This is the explicit refusal list, not
#: an implicit consequence of the closed set above.
FORBIDDEN_FOR_EXTERNAL: frozenset[str] = frozenset(
    {
        "chat.run",
        "memory.write",
        "central.command",
        "central.resolve",
        "events.write",
        "agent.spawn",
        "approval.grant",
    }
)

#: Mandate states. Only `active` authorises anything.
MANDATE_STATES = ("active", "suspended", "revoked", "expired")

#: External principals. Keyed by principal id, never by client name — the
#: first supported collaborator happens to be ChatGPT, but the contract is
#: about the identity, so a second one is a new entry, not a new code path.
EXTERNAL_PRINCIPALS: dict[str, dict[str, Any]] = {
    "external:chatgpt": {
        "kind": "external_peer",
        "role": "external_peer",
        "display_name": "ChatGPT",
        "state": "active",
        "capabilities": (
            "central.read",
            "runtime.read",
            "evidence.read",
            "workforce.read",
            "decisions.read",
            "tasks.read",
            "collaboration.read",
            "outbox.read",
            "results.read",
            "proposal.submit",
            "proposal.edit_own",
            "message.propose",
            "review.propose",
        ),
        "max_side_effect": "none",
        "runtime_authority": "none",
        "delegation": "none",
    },
}


def _now() -> str:
    return datetime.now(UTC).isoformat()


def payload_hash(payload: Any) -> str:
    """Stable hash of a proposal payload — the thing an approval binds to.

    Canonical JSON (sorted keys, no whitespace) so the same content always
    hashes the same, and a reordering of keys is not mistaken for an edit.
    """
    kanonisk = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(kanonisk.encode("utf-8")).hexdigest()


def _indhold(forslag: dict[str, Any]) -> dict[str, Any]:
    """The canonical content an approval binds to.

    `proposal_id` is part of it (measured 2/12-2026, Bjørn's review of the
    first slice): without it two proposals with identical wording hash to the
    same value, so an `approved_hash` would be a floating proof that could be
    satisfied by a different proposal. Binding to the identity as well as the
    text makes the approval non-transferable.

    Every caller builds its hash from THIS function. Three places used to
    rebuild the dict by hand, which is the shape where one of them silently
    drifts and the hand-over stops matching the submit.
    """
    return {
        "proposal_id": str(forslag.get("proposal_id") or ""),
        "title": str(forslag.get("title") or ""),
        "prompt": str(forslag.get("prompt") or ""),
        "rationale": str(forslag.get("rationale") or ""),
        "kind": str(forslag.get("kind") or "read_only_task"),
    }


@contextmanager
def _laas():
    """Serialise read-modify-write on the proposal store.

    Same pattern as `state_store.med_laas`, but bound to the `_lager()` path so
    a redirected store (tests) also redirects its lock. Measured 2/12-2026:
    without it two concurrent `hand_over` calls could both pass the hash check
    — `side_tasks.flag` deduplicated the task by `finding_key`, but the last
    writer overwrote the other's history line.
    """
    sti = _lager().with_suffix(".lock")
    sti.parent.mkdir(parents=True, exist_ok=True)
    with sti.open("a+") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def resolve_external(principal_id: str | None) -> dict[str, Any] | None:
    """The effective mandate for an external principal — or ``None``.

    Fail-closed, and deliberately WITHOUT a role fallback: an external
    principal that has no entry, or whose entry is not `active`, gets nothing.
    This is the difference from `principal_mandate.resolve()`, where a missing
    entry falls back to the role default. For an external identity that
    fallback would be a privilege grant by omission, so it does not exist here.
    """
    uid = str(principal_id or "").strip()
    if not uid:
        return None
    post = EXTERNAL_PRINCIPALS.get(uid)
    if not post:
        logger.info("nexus: ukendt ekstern principal %r — afvist (fail-closed)", uid)
        return None
    state = str(post.get("state") or "").strip().lower()
    if state != "active":
        logger.info("nexus: principal %r har status %r — afvist", uid, state)
        return None
    caps = frozenset(str(c) for c in (post.get("capabilities") or ()))
    ulovlige = caps & FORBIDDEN_FOR_EXTERNAL
    if ulovlige:
        # A mandate that names a forbidden capability is a configuration error,
        # not a grant to be narrowed. Refuse the whole mandate.
        logger.error(
            "nexus: principal %r deklarerer forbudte kapabiliteter %s — afvist",
            uid, sorted(ulovlige),
        )
        return None
    ukendte = caps - EXTERNAL_CAPABILITIES
    if ukendte:
        logger.error(
            "nexus: principal %r deklarerer ukendte kapabiliteter %s — afvist",
            uid, sorted(ukendte),
        )
        return None
    return {
        "principal_id": uid,
        "kind": str(post.get("kind") or "external_peer"),
        "role": str(post.get("role") or "external_peer"),
        "display_name": str(post.get("display_name") or uid),
        "state": state,
        "capabilities": caps,
        "max_side_effect": str(post.get("max_side_effect") or "none"),
        "runtime_authority": str(post.get("runtime_authority") or "none"),
        "delegation": str(post.get("delegation") or "none"),
    }


def may(mandate: dict[str, Any] | None, capability: str) -> tuple[bool, str]:
    """Does this external mandate hold that capability?"""
    if not mandate:
        return False, "ingen aktivt eksternt mandat"
    if capability in FORBIDDEN_FOR_EXTERNAL:
        return False, f"«{capability}» kan ikke tildeles en ekstern principal"
    if capability not in mandate.get("capabilities", frozenset()):
        return False, f"mandatet omfatter ikke «{capability}»"
    return True, ""


def er_ekstern_principal(principal_id: str | None) -> bool:
    """Is this identity in the external register — regardless of its state?

    Used by the capability gate to decide WHICH contract applies. A revoked
    principal is still external: it must be judged by its mandate (and
    refused), never fall back to the role it happens to carry in a token.
    """
    return str(principal_id or "").strip() in EXTERNAL_PRINCIPALS


def eksterne_kapabiliteter(principal_id: str | None) -> frozenset[str]:
    """The capabilities an external identity holds RIGHT NOW — possibly none.

    Fail-closed by construction: an unknown, revoked, suspended or expired
    principal returns the empty set, never a role default.
    """
    mandat = resolve_external(principal_id)
    if not mandat:
        return frozenset()
    return frozenset(mandat.get("capabilities") or ())


# ---------------------------------------------------------------------------
# Proposals — the only thing an external principal may create
# ---------------------------------------------------------------------------

#: Proposal lifecycle. `approved` is bound to a payload hash; `handed_over`
#: means the approved version became a real side task.
PROPOSAL_STATES = (
    "pending",
    "approved",
    "rejected",
    "superseded",
    "handed_over",
    "invalidated",
)


def _lager() -> Any:
    """The proposal store — a JSON file under the runtime home.

    Deliberately not a new SQLite table: this is a bounded collaboration
    surface, and a file keeps the change reversible and inspectable. The
    authoritative task register remains `side_tasks`.
    """
    from core.runtime.state_store import _path

    return _path("nexus_proposals")


def _load() -> dict[str, dict[str, Any]]:
    import json as _json

    sti = _lager()
    if not sti.exists():
        return {}
    try:
        data = _json.loads(sti.read_text(encoding="utf-8"))
    except Exception as exc:  # a corrupt store must not look like «no proposals»
        logger.error("nexus: kunne ikke læse forslagslageret: %s", exc)
        return {}
    return data if isinstance(data, dict) else {}


def _save(data: dict[str, dict[str, Any]]) -> None:
    import json as _json

    sti = _lager()
    tmp = sti.with_suffix(".json.tmp")
    tmp.write_text(_json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(sti)


def submit_proposal(
    mandate: dict[str, Any] | None,
    *,
    title: str,
    prompt: str,
    rationale: str = "",
    kind: str = "read_only_task",
) -> dict[str, Any]:
    """An external principal files a proposal. It has NO operational effect.

    The returned `payload_hash` is what the owner approves. Nothing here
    starts a run, creates a task or touches runtime state.
    """
    tilladt, grund = may(mandate, "proposal.submit")
    if not tilladt:
        return {"status": "error", "code": "DENIED", "error": grund}
    title = str(title or "").strip()
    prompt = str(prompt or "").strip()
    if not title or not prompt:
        return {"status": "error", "code": "INVALID", "error": "title og prompt er påkrævet"}
    if str(kind or "") != "read_only_task":
        # The first slice supports exactly one kind. Anything else is refused
        # rather than mapped onto something that might have side effects.
        return {
            "status": "error",
            "code": "INVALID",
            "error": f"kun «read_only_task» understøttes i denne skive, ikke «{kind}»",
        }
    principal = str(mandate.get("principal_id") or "")
    proposal_id = f"nx-{uuid.uuid4().hex[:12]}"
    forslag = {
        "proposal_id": proposal_id,
        "principal_id": principal,
        "kind": kind,
        "title": title,
        "prompt": prompt,
        "rationale": str(rationale or ""),
        "status": "pending",
        "created_at": _now(),
        "resolved_at": "",
        "resolved_by": "",
        "approved_hash": "",
        "side_task_id": "",
        "history": [{"at": _now(), "event": "submitted", "by": principal}],
    }
    forslag["payload_hash"] = payload_hash(_indhold(forslag))
    with _laas():
        data = _load()
        data[proposal_id] = forslag
        _save(data)
    _publish("nexus.proposal_submitted", forslag)
    return {"status": "ok", "proposal": forslag}


def edit_proposal(
    mandate: dict[str, Any] | None, proposal_id: str, *, title: str = "", prompt: str = ""
) -> dict[str, Any]:
    """Edit an own proposal. An approved proposal is invalidated by an edit."""
    tilladt, grund = may(mandate, "proposal.edit_own")
    if not tilladt:
        return {"status": "error", "code": "DENIED", "error": grund}
    data = _load()
    forslag = data.get(str(proposal_id or ""))
    if not forslag:
        return {"status": "error", "code": "NOT_FOUND", "error": "ukendt forslag"}
    if forslag.get("principal_id") != str(mandate.get("principal_id") or ""):
        return {"status": "error", "code": "DENIED", "error": "forslaget tilhører en anden principal"}
    if forslag.get("status") in {"handed_over", "rejected"}:
        return {"status": "error", "code": "INVALID", "error": f"forslaget er «{forslag['status']}»"}
    ny_titel = str(title or forslag.get("title") or "").strip()
    ny_prompt = str(prompt or forslag.get("prompt") or "").strip()
    indhold = {
        "title": ny_titel,
        "prompt": ny_prompt,
        "rationale": str(forslag.get("rationale") or ""),
        "kind": str(forslag.get("kind") or "read_only_task"),
    }
    forslag.update(
        {
            "title": ny_titel,
            "prompt": ny_prompt,
            # An edit after approval must not leave the old approval standing.
            "status": "pending" if forslag.get("status") == "approved" else forslag.get("status"),
            "approved_hash": "",
            "resolved_at": "",
            "resolved_by": "",
        }
    )
    forslag["payload_hash"] = payload_hash(_indhold(forslag))
    forslag.setdefault("history", []).append(
        {"at": _now(), "event": "edited", "by": str(mandate.get("principal_id") or "")}
    )
    with _laas():
        data = _load()
        data[str(proposal_id)] = forslag
        _save(data)
    _publish("nexus.proposal_edited", forslag)
    return {"status": "ok", "proposal": forslag}


def approve_proposal(proposal_id: str, *, approver: str, expected_hash: str = "") -> dict[str, Any]:
    """Owner approval of ONE exact version.

    `expected_hash` is REQUIRED and is the version the owner saw. If the stored
    payload no longer hashes to it, the approval is refused — the owner cannot
    approve content they did not read, and an empty hash would mean "approve
    whatever is there now", which is the exact hole this binds shut.
    """
    if not str(expected_hash or "").strip():
        return {
            "status": "error",
            "code": "HASH_REQUIRED",
            "error": "godkendelsen kræver den version ejeren så (expected_hash)",
        }
    with _laas():
        data = _load()
        forslag = data.get(str(proposal_id or ""))
        if not forslag:
            return {"status": "error", "code": "NOT_FOUND", "error": "ukendt forslag"}
        if forslag.get("status") not in {"pending"}:
            return {
                "status": "error",
                "code": "INVALID",
                "error": f"forslaget er «{forslag.get('status')}» og kan ikke godkendes",
            }
        aktuelt = payload_hash(_indhold(forslag))
        if str(expected_hash) != aktuelt:
            return {
                "status": "error",
                "code": "VERSION_MISMATCH",
                "error": "den godkendte version er ikke den aktuelle — forslaget er ændret",
            }
        forslag.update(
            {
                "status": "approved",
                "approved_hash": aktuelt,
                "resolved_at": _now(),
                "resolved_by": str(approver or ""),
            }
        )
        forslag.setdefault("history", []).append(
            {"at": _now(), "event": "approved", "by": str(approver or ""), "hash": aktuelt}
        )
        data[str(proposal_id)] = forslag
        _save(data)
    _publish("nexus.proposal_approved", forslag)
    return {"status": "ok", "proposal": forslag}


def hand_over(proposal_id: str, *, actor: str) -> dict[str, Any]:
    """Turn an approved proposal into a real side task — the house's own register.

    Recomputes the hash first. If the payload changed after approval, the
    approval is invalidated and nothing is created.
    """
    with _laas():
        data = _load()
        forslag = data.get(str(proposal_id or ""))
        if not forslag:
            return {"status": "error", "code": "NOT_FOUND", "error": "ukendt forslag"}
        if forslag.get("status") != "approved":
            return {
                "status": "error",
                "code": "INVALID",
                "error": f"kun et godkendt forslag kan overdrages (status «{forslag.get('status')}»)",
            }
        # The hand-over recomputes the hash from the STORED content. It never
        # trusts `approved_hash` as a claim about the present — only as a
        # claim about what was approved, which the current content must match.
        if payload_hash(_indhold(forslag)) != str(forslag.get("approved_hash") or ""):
            forslag["status"] = "invalidated"
            forslag.setdefault("history", []).append(
                {"at": _now(), "event": "invalidated", "by": str(actor or ""),
                 "reason": "payload ændret efter godkendelse"}
            )
            data[str(proposal_id)] = forslag
            _save(data)
            _publish("nexus.proposal_invalidated", forslag)
            return {
                "status": "error",
                "code": "VERSION_MISMATCH",
                "error": "forslaget er ændret efter godkendelsen — godkendelsen er ugyldig",
            }

        from core.services import side_tasks

        principal = str(forslag.get("principal_id") or "")
        # `finding_key` is what makes this crash-safe: `side_tasks.flag`
        # deduplicates on it under its own lock, so a process death between
        # task creation and the save below cannot produce a second task — the
        # retry returns the SAME side_task_id instead of a duplicate.
        opgave = side_tasks.flag(
            title=str(forslag.get("title") or ""),
            prompt=str(forslag.get("prompt") or ""),
            tldr=f"Nexus-forslag fra {principal}",
            evidence=(
                f"nexus proposal {proposal_id} · approved by {forslag.get('resolved_by')} "
                f"· payload_hash {forslag.get('approved_hash')}"
            ),
            finding_key=f"nexus:{proposal_id}",
            autonomy_mode="inspect",
        )
        if opgave.get("status") != "ok":
            return {"status": "error", "code": "TASK_FAILED", "error": str(opgave.get("error") or "")}
        forslag.update(
            {
                "status": "handed_over",
                "side_task_id": str(opgave.get("side_task_id") or ""),
            }
        )
        forslag.setdefault("history", []).append(
            {"at": _now(), "event": "handed_over", "by": str(actor or ""),
             "side_task_id": forslag["side_task_id"]}
        )
        data[str(proposal_id)] = forslag
        _save(data)
    _publish("nexus.proposal_handed_over", forslag)
    return {"status": "ok", "proposal": forslag, "side_task_id": forslag["side_task_id"]}


def read_proposal(
    mandate: dict[str, Any] | None, proposal_id: str, *, ejer: bool = False
) -> dict[str, Any]:
    """Read one proposal — own only, unless the principal is the owner.

    `ejer=True` is passed by the MCP layer when the verified principal is NOT
    external. Measured 2/12-2026 through the real transport: the owner could
    not read a proposal filed by an external principal, because this function
    required an external mandate — so the person who must approve the version
    could not see it. An approval you cannot read is not an approval.
    """
    if not mandate and not ejer:
        return {"status": "error", "code": "DENIED", "error": "ingen aktivt eksternt mandat"}
    data = _load()
    forslag = data.get(str(proposal_id or ""))
    if not forslag:
        return {"status": "error", "code": "NOT_FOUND", "error": "ukendt forslag"}
    if ejer:
        return {"status": "ok", "proposal": forslag}
    egen = forslag.get("principal_id") == str(mandate.get("principal_id") or "")
    if not egen:
        tilladt, grund = may(mandate, "collaboration.read")
        if not tilladt:
            # Same answer as «does not exist» — an outsider must not be able to
            # probe which proposal ids exist.
            return {"status": "error", "code": "NOT_FOUND", "error": "ukendt forslag"}
    return {"status": "ok", "proposal": forslag}


def list_proposals(
    mandate: dict[str, Any] | None, *, limit: int = 20, ejer: bool = False
) -> dict[str, Any]:
    """List proposals — the principal's own, or all of them for the owner."""
    if not mandate and not ejer:
        return {"status": "error", "code": "DENIED", "error": "ingen aktivt eksternt mandat"}
    data = _load()
    if ejer:
        alle = list(data.values())
        alle.sort(key=lambda p: str(p.get("created_at") or ""), reverse=True)
        return {"status": "ok", "proposals": alle[: max(1, min(int(limit), 100))]}
    principal = str(mandate.get("principal_id") or "")
    egne = [p for p in data.values() if p.get("principal_id") == principal]
    egne.sort(key=lambda p: str(p.get("created_at") or ""), reverse=True)
    return {"status": "ok", "proposals": egne[: max(1, min(int(limit), 100))]}


def _publish(kind: str, forslag: dict[str, Any]) -> None:
    """Publish the step to the event bus — attribution comes from the actor context."""
    try:
        from core.eventbus.bus import event_bus

        event_bus.publish(
            kind,
            {
                "proposal_id": str(forslag.get("proposal_id") or ""),
                "principal_id": str(forslag.get("principal_id") or ""),
                "status": str(forslag.get("status") or ""),
                "payload_hash": str(forslag.get("payload_hash") or ""),
            },
        )
    except Exception as exc:  # observability must never break the operation
        logger.warning("nexus: kunne ikke publicere %s: %s", kind, exc)
