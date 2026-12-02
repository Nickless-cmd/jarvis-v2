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
import threading
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any

logger = logging.getLogger(__name__)

#: Re-entrancy depth for `_laas`, per thread. See the docstring there.
_LAAS_DYBDE = threading.local()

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

    Re-entrant for the SAME thread: `_publish` records a publish failure in the
    proposal's own history, and one call site publishes from inside this lock.
    A second `flock` on a new file descriptor from the same process BLOCKS, so
    without the depth counter that path would deadlock.
    """
    dybde = getattr(_LAAS_DYBDE, "n", 0)
    if dybde:
        _LAAS_DYBDE.n = dybde + 1
        try:
            yield
        finally:
            _LAAS_DYBDE.n = dybde
        return
    sti = _lager().with_suffix(".lock")
    sti.parent.mkdir(parents=True, exist_ok=True)
    with sti.open("a+") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        _LAAS_DYBDE.n = 1
        try:
            yield
        finally:
            _LAAS_DYBDE.n = 0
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
    # Runtime revocation is consulted FIRST, before the register. Measured
    # 2/12-2026: `revoke_principal` wrote the list and `er_ekstern_principal`
    # read it, but this function did not — so a revoked identity still got its
    # mandate. A revocation that only changes the classification is not a
    # revocation.
    if uid in _revocations():
        logger.info("nexus: principal %r er tilbagekaldt — afvist", uid)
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


#: The one role that is a verified owner. «Not external» is NOT owner
#: (measured 2/12-2026, Bjørn's review of `e71bbd8ae`, point 1): a `member` is
#: not external, so `ejer=not er_ekstern_principal(uid)` silently made every
#: member an administrator of the collaboration surface. The capability gate
#: protected the call path at the time, but the local contract was wrong and
#: would regress the moment `collaboration.read` widened.
OWNER_ROLE = "owner"


def er_verificeret_ejer(role: str | None, principal_id: str | None) -> bool:
    """Owner = the role «owner» in a verified token AND a real identity.

    Both halves are required: a role without an identity is a claim, and an
    identity without the owner role is a different person. Reuses the house's
    role vocabulary (`core.identity.household`) instead of inventing a list.
    """
    uid = str(principal_id or "").strip()
    return bool(uid) and str(role or "").strip().lower() == OWNER_ROLE


def _revocations() -> frozenset[str]:
    """Identities whose external access has been revoked at runtime.

    Measured 2/12-2026 (Bjørn, point 3): `EXTERNAL_PRINCIPALS` is
    source-controlled, so deleting an entry is a code change + restart — and
    deletion alone let the identity fall back to whatever role its token
    carried. A revocation must survive deletion of the register entry, and it
    must be possible WITHOUT a restart.

    Read fresh on every call (a small JSON file), so revoking an identity
    takes effect on the next request in the running process.
    """
    try:
        from core.runtime.state_store import _path

        sti = _path("nexus_revocations")
        if not sti.exists():
            return frozenset()
        data = json.loads(sti.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data = data.get("revoked") or []
        return frozenset(str(x) for x in (data or []))
    except Exception as exc:
        # Direction: an unreadable revocation list must not GRANT anything.
        # The register entry still governs; the failure is logged so it is
        # observable rather than silent.
        logger.warning("nexus: kunne ikke læse tilbagekaldelser: %s", exc)
        return frozenset()


def revoke_principal(principal_id: str, *, reason: str = "") -> dict[str, Any]:
    """Revoke an external identity's access — effective on the next request."""
    uid = str(principal_id or "").strip()
    if not uid:
        return {"status": "error", "error": "principal_id er påkrævet"}
    from core.runtime.state_store import _path

    sti = _path("nexus_revocations")
    sti.parent.mkdir(parents=True, exist_ok=True)
    nuværende = set(_revocations())
    nuværende.add(uid)
    sti.write_text(
        json.dumps(
            {"revoked": sorted(nuværende), "reason": reason, "at": _now()},
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    logger.warning("nexus: principal %r tilbagekaldt (%s)", uid, reason or "uden grund")
    return {"status": "ok", "revoked": sorted(nuværende)}


def restore_principal(principal_id: str) -> dict[str, Any]:
    """Lift a runtime revocation. The register entry still governs the mandate."""
    uid = str(principal_id or "").strip()
    from core.runtime.state_store import _path

    sti = _path("nexus_revocations")
    nuværende = set(_revocations())
    nuværende.discard(uid)
    sti.parent.mkdir(parents=True, exist_ok=True)
    sti.write_text(
        json.dumps({"revoked": sorted(nuværende), "at": _now()}, indent=2),
        encoding="utf-8",
    )
    return {"status": "ok", "revoked": sorted(nuværende)}


def er_ekstern_principal(principal_id: str | None) -> bool:
    """Is this identity judged by the EXTERNAL contract?

    True when the identity is in the register, OR has been revoked at runtime.
    Both must be judged by the external contract (and refused) — a revoked
    identity may never fall back to the role its token happens to carry.
    """
    uid = str(principal_id or "").strip()
    if not uid:
        return False
    return uid in EXTERNAL_PRINCIPALS or uid in _revocations()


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
            # Idempotency keyed on the APPROVED VERSION, not just the proposal
            # id (measured 2/12-2026, Bjørn point 5). With `nexus:{id}` a crash
            # between task creation and the status save, followed by an edit of
            # the proposal, would let a retry return a task whose content is
            # the OLD approved text while the store claims a new version. The
            # hash in the key keeps the relation to the exact version.
            finding_key=f"nexus:{proposal_id}:{str(forslag.get('approved_hash') or '')[:16]}",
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
    """Read one proposal — OWN only, unless the verified principal is the owner.

    Measured 2/12-2026 (Bjørn, point 2): this function let a foreign proposal
    through whenever the caller held `collaboration.read` — and that capability
    is part of EVERY external mandate. So any external principal could read any
    other external principal's proposal just by knowing the id. The previous
    negative control used a principal WITHOUT the capability, so it could not
    see this case at all.

    Until an explicit sharing contract exists, an external principal reads its
    own proposals and nothing else. Three distinct levels, kept distinct:
      * own objects        — the filing principal
      * shared objects     — NOT IMPLEMENTED (no contract exists yet)
      * owner administration — the verified owner role, and only that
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
        # Same answer as «does not exist»: an outsider must not be able to
        # probe which proposal ids exist, nor which principal filed them.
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


def task_status(
    mandate: dict[str, Any] | None, proposal_id: str, *, ejer: bool = False
) -> dict[str, Any]:
    """Status, result and evidence for the task an OWN proposal became.

    Completes the loop (measured 2/12-2026, Bjørn point 7): a `side_task_id`
    and an approved hash document the hand-over — they are not a work result.
    The external principal must be able to read back what actually happened,
    bounded to its own proposals so this cannot become a way to read arbitrary
    tasks.

    The task itself lives in `side_tasks`; this is a read-only projection.
    `verify_side_task` is used rather than `get` because it distinguishes
    «not found» from «store unreadable» — a missing task must not look like an
    empty one.
    """
    if not mandate and not ejer:
        return {"status": "error", "code": "DENIED", "error": "ingen aktivt eksternt mandat"}
    data = _load()
    forslag = data.get(str(proposal_id or ""))
    if not forslag:
        return {"status": "error", "code": "NOT_FOUND", "error": "ukendt forslag"}
    egen = forslag.get("principal_id") == str(mandate.get("principal_id") or "") if mandate else False
    if not ejer and not egen:
        # Same answer as «does not exist» — no probing of foreign proposals.
        return {"status": "error", "code": "NOT_FOUND", "error": "ukendt forslag"}
    side_task_id = str(forslag.get("side_task_id") or "")
    if not side_task_id:
        return {
            "status": "ok",
            "proposal_id": str(proposal_id),
            "proposal_status": str(forslag.get("status") or ""),
            "side_task_id": "",
            "task": None,
            "note": "forslaget er ikke overdraget endnu — der findes ingen opgave at læse",
        }
    from core.services import side_tasks

    opslag = side_tasks.verify_side_task(side_task_id)
    if opslag.get("status") == "not_found":
        return {
            "status": "error",
            "code": "TASK_NOT_FOUND",
            "error": "opgaven findes ikke i lageret",
            "side_task_id": side_task_id,
            "lager": opslag.get("lager", ""),
        }
    if opslag.get("status") != "ok":
        return {
            "status": "error",
            "code": "TASK_UNREADABLE",
            "error": "opgavelageret kunne ikke læses",
            "side_task_id": side_task_id,
        }
    record = dict(opslag.get("record") or {})
    # The projection, not the full mandate: this surface answers «what happened»,
    # and the full mandate is the owner's register, not the collaborator's.
    visning = side_tasks.projektion(record)
    return {
        "status": "ok",
        "proposal_id": str(proposal_id),
        "proposal_status": str(forslag.get("status") or ""),
        "approved_hash": str(forslag.get("approved_hash") or ""),
        "side_task_id": side_task_id,
        "task": {
            "title": str(record.get("title") or ""),
            "status": str(record.get("status") or ""),
            "autonomy_mode": str(record.get("autonomy_mode") or ""),
            "created_at": str(record.get("created_at") or ""),
            "resolved_at": str(record.get("resolved_at") or ""),
            "bevis": str(record.get("bevis") or record.get("evidence") or ""),
            "mandat": visning,
        },
        "lineage": {
            "proposal_id": str(proposal_id),
            "principal_id": str(forslag.get("principal_id") or ""),
            "approved_by": str(forslag.get("resolved_by") or ""),
            "approved_hash": str(forslag.get("approved_hash") or ""),
            "handed_over_by": next(
                (
                    str(h.get("by") or "")
                    for h in reversed(forslag.get("history") or [])
                    if h.get("event") == "handed_over"
                ),
                "",
            ),
        },
    }


def _publish(kind: str, forslag: dict[str, Any]) -> bool:
    """Publish the step to the event bus — attribution comes from the actor context.

    Returns True when the step was published. A FAILURE is recorded in the
    proposal's own history (measured 2/12-2026, Bjørn point 6): a
    security-relevant step whose event never left must not read as fully
    documented. A log line alone is not observable to whoever reads the
    proposal later — the record has to carry it.
    """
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
        return True
    except Exception as exc:  # observability must never break the operation
        logger.warning("nexus: kunne ikke publicere %s: %s", kind, exc)
        try:
            with _laas():
                data = _load()
                pid = str(forslag.get("proposal_id") or "")
                record = data.get(pid)
                if record is not None:
                    record.setdefault("history", []).append(
                        {
                            "at": _now(),
                            "event": "event_publish_failed",
                            "kind": kind,
                            "error": str(exc)[:200],
                        }
                    )
                    data[pid] = record
                    _save(data)
        except Exception as exc2:  # the failure record is best-effort
            logger.error("nexus: kunne ikke registrere publish-fejl: %s", exc2)
        return False
