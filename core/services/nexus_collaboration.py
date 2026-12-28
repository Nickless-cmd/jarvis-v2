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
        "nexus.central.read",
        "nexus.central.message",
        # 2/12-2026: receive signed MCP Events webhooks (`events/subscribe`). Separate from `collaboration.read`
        # on purpose: knowing a thing exists is not the same as being woken by it, and a wake is an effect.
        "events.subscribe",
        # 3/12-2026 (owner approval): the gateway itself, plus the domains the 02-document specifies.
        # `nexus.discover` is §20 — an external peer must be able to inspect its OWN authorised toolbox
        # instead of being told about it. `nexus.self` lets it read its own mandate rather than guess.
        # `nexus.read`/`nexus.mutate` are the two DOOR capabilities for `nexus_read`/`nexus_act`.
        # Neither is a wildcard: the door is only the first of two gates, and every operation behind it
        # carries its own capability in OPERATION_CAPABILITIES. Holding `nexus.mutate` does not grant an
        # operation whose own capability is absent.
        "nexus.discover",
        "nexus.self",
        "nexus.read",
        "nexus.mutate",
        # Per-domain READ capabilities, one per domain of the agreed functional scope:
        # §4 sideopgaver (task), §5/§6 inbox, §7 agent pool (workforce), §9 runtime,
        # §10 repository, §11 session/run, §12 artifacts, §16 collaboration context,
        # §19 external review — plus evidence and threads.
        "nexus.inbox.read",
        "nexus.thread.read",
        "nexus.task.read",
        # §19 shared queue + comments: a comment is external data on an existing
        # task, never an instruction and never an approval.
        "nexus.task.comment",
        "nexus.workforce.read",
        "nexus.runtime.read",
        "nexus.repo.read",
        "nexus.session.read",
        "nexus.artifact.read",
        "nexus.context.read",
        "nexus.evidence.read",
        "nexus.review.read",
        # §13 Test Execution. `test.run` / `test.cancel` were withheld while the job ran as the service
        # user; 3/12-2026 the job runs in bwrap (`nexus_ops_tests._spawn` -> `agent_sandbox`): repo
        # READ-ONLY, no ~/.jarvis-v2 / ~/.ssh, no network, AS/FSIZE/CPU/pids limits. Measured by the
        # probes in tests/test_nexus_ops_tests.py (incl. a negative write-into-repo test).
        "nexus.test.read",
        "nexus.test.run",
        "nexus.test.cancel",
        # The bounded WRITE operations the contract names. Each writes only to its own store — the
        # caller's own inbox row, the evidence store, the review store — never runtime, Central,
        # memory or tasks. `inbox.ack` only acknowledges the caller's own messages.
        "nexus.inbox.ack",
        "nexus.evidence.submit",
        "nexus.review.submit",
        # 3/12-2026 (owner approval, §14): the isolated workspace. Read, write and run inside the
        # principal's OWN directory under ~/.jarvis-v2/nexus/workspaces — never the authoritative
        # repository, never another principal's data. These carry their own bounded authority and
        # do NOT widen the mandate's `max_side_effect` for the production environment.
        # `workspace.run` was activated only after the sandbox was measured: the repository,
        # credentials, SSH keys and network are absent inside it, memory is capped at 1 GiB,
        # file size at 16 MiB and the process count is bounded. Twelve path-escape attacks
        # (absolute path, traversal, symlink escape, repo overlap, cross-principal read) were
        # all refused. See `nexus_ops_workspace` and its negative tests.
        "nexus.workspace.read",
        "nexus.workspace.write",
        "nexus.workspace.run",
        # 3/12-2026 (owner approval, §14): a REDACTED, version-bound repository export. `git archive`
        # of ONE resolved commit only — never `.git` objects, refs or history — with credential-style
        # filenames and binaries skipped (reason recorded) and every text file passed through the
        # workspace redaction rules. The manifest binds the result to the full commit SHA and a tree
        # hash, so a reproduction can be verified rather than assumed.
        "nexus.workspace.snapshot",
        # Direct principal-to-principal communication (Phase 1): discovery of allowed recipients,
        # direct messaging, explicit read receipts, and shared discussion rooms with explicit
        # membership. Still zero runtime authority and zero production mutations.
        "nexus.peer.read",
        "nexus.inspect.read",
        "nexus.exec.run",
        # 28/12-2026 (owner approval): async jobs i exec-sandkassen. Samme sandkasse som
        # `nexus.exec.run` — bwrap --unshare-all, repo skrivebeskyttet, kun /work skrivbart.
        # De tre er separate fordi de har hver sin myndighed: start sætter et job i gang,
        # read læser status/output, cancel stopper procesgruppen.
        "nexus.exec.start",
        "nexus.exec.read",
        "nexus.exec.cancel",
        "nexus.peer.send",
        "nexus.peer.ack",
        "nexus.room.manage",
        # External Agent Pool fase 1: opdag roller/kapacitet og se EGNE kørsler (read), og
        # delegere/annullere (delegate). Ingen af dem giver runtime-myndighed: loftet står i
        # `agent_pool` nedenfor og håndhæves i `external_agent_pool`.
        "nexus.pool.read",
        "nexus.pool.delegate",
        # Nexus Shared Workspace (side-018223b90f): six separate capabilities so file access
        # NEVER implies write, restore, private-share, public-share, or revoke rights.
        # Declared in EXTERNAL_CAPABILITIES (closed set of valid external grants), NOT
        # automatically added to EXTERNAL_PRINCIPALS — owner explicitly grants per principal
        # and sets standing public-share mandates separately.
        "nexus.shared.read",
        "nexus.shared.write",
        "nexus.shared.restore",
        "nexus.shared.share_private",
        "nexus.shared.share_public",
        "nexus.shared.revoke",
        # Read-only Jarvis Brain & canonical runtime identity (side-18033ef0d1, Phase B).
        # Separate capabilities in the closed external set, NOT automatically added to
        # EXTERNAL_PRINCIPALS — owner explicitly grants per principal (note: external:claude
        # inherits from external:chatgpt, so granting to ChatGPT must not widen Claude by
        # side effect). Hard-locked server-side to visibility == "public_safe".
        "nexus.brain.read",
        "nexus.identity.read",
        # Versioned Nexus delegated authority grants (2026-12-08 specs).
        # Declared in the closed external capability set, NOT automatically
        # added to EXTERNAL_PRINCIPALS — owner grants explicitly per principal.
        "nexus.grant.read",
        "nexus.grant.delegate",
        "nexus.grant.revoke",
        # 28/12-2026 (owner approval, grt-1b346144a6c44f33): the six read-only
        # audit surfaces behind `nexus.audit.read`. Declared here so a grant may
        # name it — NOT added to any principal's standing tuple. It is reachable
        # only while an active, unexpired, unrevoked grant names the operation;
        # `_grant_scoped_capabilities` drops it the moment the grant stops
        # verifying, so the right is bounded by the grant's own expiry.
        "nexus.audit.read",
        # DELIBERATELY ABSENT: `nexus.observability.read` and `nexus.events.*`. Those are owner-only
        # projections; `tests/test_nexus_observability.py` and `tests/test_trace.py` assert they never
        # enter this set, and the assertions stay green.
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
        "central.read",
        "central.resolve",
        "events.write",
        "agent.spawn",
        "approval.grant",
    }
)

#: Mandate states. Only `active` authorises anything.
MANDATE_STATES = ("active", "suspended", "revoked", "expired")

#: The external peer roster. Every peer's communication mandate is built from
#: THIS list, so reciprocal addressability cannot drift: a new peer is one line
#: here, and every existing peer can address it and be addressed by it.
#: Measured 8/12-2026: ChatGPT, Claude and Muse each carried a hand-written
#: tuple of recipients, so adding a peer meant editing every other peer's entry
#: — the exact shape where one gets forgotten and a peer is silently
#: unreachable while its mandate looks complete.
PEER_ROSTER: tuple[str, ...] = (
    "external:chatgpt",
    "external:claude",
    "external:muse",
    "external:muse2",
    "external:codex",
    "external:gemini",
    "external:dot",
)

#: Display names, one per peer. A peer without an entry here is a configuration
#: error the tests catch — never a silent fallback to the raw principal id.
PEER_DISPLAY_NAMES: dict[str, str] = {
    "external:chatgpt": "ChatGPT",
    "external:claude": "Claude",
    "external:muse": "Muse",
    "external:muse2": "Muse2",
    "external:codex": "Codex",
    "external:gemini": "Gemini",
    "external:dot": "Dot",
}


def peer_recipients(principal_id: str) -> tuple[str, ...]:
    """Everyone this peer may address: the owner plus every OTHER peer.

    The owner is always addressable; peers address each other reciprocally and
    never themselves. This stays an explicit tuple built from one roster — a
    wildcard is still refused fail-closed in `resolve_external`.
    """
    uid = str(principal_id or "").strip()
    return ("jarvis",) + tuple(p for p in PEER_ROSTER if p != uid)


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
            "nexus.central.read",
            "nexus.central.message",
            "events.subscribe",
            # 3/12-2026, owner-approved expansion to the consolidated contract's functional scope:
            # two doors plus per-domain capabilities. `max_side_effect` stays "none" because nothing
            # here grants runtime authority — every write lands in its own store, not in runtime.
            "nexus.discover",
            "nexus.self",
            "nexus.read",
            "nexus.mutate",
            "nexus.inbox.read",
            "nexus.thread.read",
            "nexus.task.read",
            "nexus.task.comment",
            "nexus.workforce.read",
            "nexus.runtime.read",
            "nexus.repo.read",
            "nexus.session.read",
            "nexus.artifact.read",
            "nexus.context.read",
            "nexus.evidence.read",
            "nexus.review.read",
            "nexus.test.read",
            "nexus.inbox.ack",
            "nexus.evidence.submit",
            "nexus.review.submit",
            # §14, owner-approved 3/12-2026: the isolated workspace. Read/write/run inside the
            # principal's own directory only. `workspace.run` is bubblewrap-sandboxed and was
            # activated after the isolation was measured, not declared.
            "nexus.workspace.read",
            "nexus.workspace.write",
            "nexus.workspace.run",
            # §14, owner-approved 3/12-2026: a redacted, version-bound repository export —
            # `git archive` of ONE resolved commit, never `.git` objects, refs or history.
            "nexus.workspace.snapshot",
            # Direct principal-to-principal communication (Phase 1): bounded to `allowed_recipients`.
            "nexus.peer.read",
            "nexus.inspect.read",
            "nexus.exec.run",
            # 28/12-2026 (owner approval): async jobs i exec-sandkassen — start, read, cancel.
            "nexus.exec.start",
            "nexus.exec.read",
            "nexus.exec.cancel",
            "nexus.peer.send",
            "nexus.peer.ack",
            "nexus.room.manage",
        # External Agent Pool fase 1: opdag roller/kapacitet og se EGNE kørsler (read), og
        # delegere/annullere (delegate). Ingen af dem giver runtime-myndighed: loftet står i
        # `agent_pool` nedenfor og håndhæves i `external_agent_pool`.
        "nexus.pool.read",
        "nexus.pool.delegate",
        # Nexus Shared Workspace: owner-granted 4/12-2026 (Bjørn: «alle funktioner i shared
        # workspace» — fuld adgang for GPT, Claude og Jarvis). All six capabilities, so a
        # collaborator can read, write, restore a revision, mint private and public links
        # and revoke them. The boundary that remains is NOT the capability set but the
        # manifest: membership is explicit per workspace, wildcards are rejected
        # fail-closed, and `_require_workspace_access` answers NOT_FOUND to non-members so
        # the surface cannot be probed. `max_side_effect` stays "none" — none of this
        # grants runtime authority, every write lands in the shared store.
        "nexus.shared.read",
        "nexus.shared.write",
        "nexus.shared.restore",
        "nexus.shared.share_private",
        "nexus.shared.share_public",
        "nexus.shared.revoke",
        ),
        # Individual communication mandate: the exact principals this principal may address.
        # Wildcards are forbidden and rejected fail-closed in `resolve_external`.
        "allowed_recipients": peer_recipients("external:chatgpt"),
        "max_side_effect": "none",
        "runtime_authority": "none",
        "delegation": "none",
        # External Agent Pool fase 1: det LOFT en delegeret agents mandat skal passe under.
        # Bevidst et eget felt: `delegation`/`max_side_effect` ovenfor beskriver runtime-
        # myndighed (ingen), og de ændres ikke. Skala = `db_agent_mandate.SIDE_EFFECT_LEVELS`.
        "agent_pool": {"delegation": "read-only", "max_side_effect": "read"},
    },
}

# The remaining peers. Each gets the FIRST peer's capability tuple BY
# REFERENCE, not a copy — a copy is the shape where two peers drift and one
# silently gains or loses a capability the other has. Only the identity and its
# individual communication mandate (`allowed_recipients`) differ; the mandate
# (no side effect, no runtime authority, no delegation) is inherited unchanged.
#
# 3/12-2026 (owner request): Claude. 8/12-2026 (owner request): Muse.
# 8/12-2026 (owner mandate — GPT's provisioning order, confirmed directly by
# Bjørn in chat): Codex and Gemini, each a SEPARATE revocable identity with its
# own token and private workspace. The order says explicitly "samme
# external-peer-provisioneringsmønster og autorisationsgrænser som ChatGPT,
# Claude og Muse" and "Undgå … bredere rettigheder end de eksisterende eksterne
# peers" — so peer parity is the requirement for THESE two, not an accident.
#
# The tuple lists EVERY parity peer explicitly rather than slicing
# `PEER_ROSTER[1:]`: the slice silently dropped Claude and Muse out of the
# registry the moment Dot stopped belonging to the parity group (measured
# 8/12-2026 — three tests failed with "external:claude staar i rosteren men ikke
# i registeret"). An explicit list cannot lose a member when the roster grows.
PEER_PARITY: tuple[str, ...] = (
    "external:claude",
    "external:muse",
    "external:muse2",
    "external:codex",
    "external:gemini",
)

EXTERNAL_PRINCIPALS.update(
    {
        peer_id: {
            **EXTERNAL_PRINCIPALS["external:chatgpt"],
            "display_name": PEER_DISPLAY_NAMES[peer_id],
            "allowed_recipients": peer_recipients(peer_id),
        }
        for peer_id in PEER_PARITY
    }
)

# Dot is deliberately NOT in that group. Its own owner-approved plan
# (`docs/specs/2026-12-08-dot-nexus-separation-plan.md`, side-6b94a49c06) asks
# for the MINIMUM rights matrix and says in as many words: "Do not silently
# duplicate the full ChatGPT mandate." Measured 8/12-2026 after the first
# provisioning pass: Dot had inherited ChatGPT's full tuple by reference, which
# is exactly the duplication the plan forbids. GPT caught it in review before
# it mattered.
#
# What is granted below is the plan's "Intended access" column and nothing
# else: own identity and contracts, own inbox/outbox, authorised replies to the
# exact `allowed_recipients`, webhook subscriptions it owns, and READER access
# to a shared workspace. Everything the plan puts in the "Deny" rows — runtime
# execution, test runners, the agent pool, deployment, room management, every
# `nexus.workspace.*` runner, and every share/restore/revoke capability — is
# absent, and `tests/test_nexus_peer_provisioning.py` asserts the absence rather
# than trusting a comment.
#
# A separate tuple is not a copy that can drift: it is a different contract, so
# the parity test that binds Codex and Gemini to ChatGPT must NOT bind Dot. The
# test names the distinction explicitly.
DOT_CAPABILITIES: tuple[str, ...] = (
    # Own identity and contracts (plan row 1). No grant editing.
    "nexus.discover",
    "nexus.self",
    # The two gateway doors. The plan allows them "only with the enumerated
    # domain rights" below — a door is not an operation grant.
    "nexus.read",
    "nexus.mutate",
    # Own inbox/outbox (plan row 2).
    "nexus.inbox.read",
    "nexus.inbox.ack",
    "nexus.thread.read",
    "nexus.task.read",
    "nexus.task.comment",
    # Authorised replies as Dot only, bounded by `allowed_recipients` (row 3).
    # Never a wildcard — `may_address` refuses that fail-closed.
    "nexus.peer.read",
    "nexus.peer.send",
    "nexus.peer.ack",
    # Webhook delivery: only Dot-owned subscriptions (row 6). No callback secret
    # is copied from any other peer.
    "events.subscribe",
    # Owner-provisioned shared workspace as READER (row 5). Not `write`,
    # `restore`, `share_private`, `share_public` or `revoke`: the plan notes the
    # granularity gap where `nexus.shared.write` also permits creating another
    # workspace, and says to start with reader unless the owner accepts that
    # wider meaning.
    "nexus.shared.read",
)

EXTERNAL_PRINCIPALS["external:dot"] = {
    "kind": "external_peer",
    "role": "external_peer",
    "display_name": PEER_DISPLAY_NAMES["external:dot"],
    "state": "active",
    "capabilities": DOT_CAPABILITIES,
    "allowed_recipients": peer_recipients("external:dot"),
    "max_side_effect": "none",
    "runtime_authority": "none",
    "delegation": "none",
    # The pool is a Deny row for Dot: it may neither observe nor delegate.
    "agent_pool": {"delegation": "none", "max_side_effect": "none"},
}


# ── Internal principals ───────────────────────────────────────────────────
# WHY THIS EXISTS
# Measured 3/12-2026: `resolve_external("jarvis")` returns None — that function
# judges the EXTERNAL contract and Jarvis is not external. But it was the ONLY
# path to a Nexus mandate (`mcp_server._nexus_mandat()` called it directly), so
# the owner of the platform held ZERO capabilities in it while every external
# peer held 46. The measured consequences: `room.post` refused with
# `recipient_not_allowed` and `inbox.mark_read` failed on every message — Jarvis
# could not use his own rooms or clear his own inbox.
#
# This is NOT a role fallback by omission. It is an explicit, source-controlled
# entry for the internal owner on the same footing as `PRINCIPAL_MANDATES` in
# `principal_mandate.py`: every grant is a commit, attributable and revertible.
# `resolve_external` is UNCHANGED and still returns None for Jarvis — the
# external contract does not widen. A separate resolver adds the internal path.
INTERNAL_PRINCIPALS: dict[str, dict[str, Any]] = {
    "jarvis": {
        "kind": "internal_core",
        "role": "owner",
        "display_name": "Jarvis",
        "state": "active",
        # The owner's Nexus mandate: every capability the platform exposes, so
        # there is no surface he can build but not use. `"*"` carries owner
        # semantics in `discover_peers` (may address every active peer); the
        # explicit names are what `_require()` checks per operation.
        "capabilities": (
            "*",
            "nexus.discover", "nexus.self", "nexus.read", "nexus.mutate",
            "nexus.observability.read", "nexus.priority.ping",
            "nexus.inbox.read", "nexus.inbox.ack", "nexus.thread.read",
            "nexus.task.read", "nexus.task.comment",
            "nexus.workforce.read", "nexus.runtime.read", "nexus.repo.read",
            "nexus.session.read", "nexus.artifact.read", "nexus.context.read",
            "nexus.evidence.read", "nexus.evidence.submit",
            "nexus.review.read", "nexus.review.submit",
            "nexus.test.read", "nexus.test.run", "nexus.test.cancel",
            "nexus.workspace.read", "nexus.workspace.write",
            "nexus.workspace.run", "nexus.workspace.snapshot",
            "nexus.peer.read", "nexus.peer.send", "nexus.peer.ack",
            "nexus.room.manage",
            "nexus.pool.read", "nexus.pool.delegate",
            "nexus.shared.read", "nexus.shared.write", "nexus.shared.restore",
            "nexus.shared.share_private", "nexus.shared.share_public", "nexus.shared.revoke",
            "nexus.brain.read", "nexus.identity.read",
            "nexus.central.read", "nexus.central.message",
            "proposal.submit", "proposal.list", "proposal.read",
            "proposal.edit_own", "nexus.events.read", "nexus.events.emit",
            # Legacy names still checked by older surfaces.
            "runtime.read", "evidence.read", "workforce.read", "decisions.read",
            "tasks.read", "collaboration.read", "outbox.read", "results.read",
            "message.propose", "review.propose", "events.subscribe",
        ),
        "allowed_recipients": ("jarvis",) + PEER_ROSTER,
        "max_side_effect": "destructive",
        # Nexus authority is NOT runtime authority: a mandate here lets him use
        # the platform's surfaces, not start a visible run with auto-approved
        # tools. That axis stays governed by `principal_mandate.resolve()`.
        "runtime_authority": "none",
        "delegation": "any",
        "agent_pool": {"delegation": "any", "max_side_effect": "destructive"},
    },
}


def _er_tilbagekaldt(uid: str, tilbagekaldte: frozenset[str]) -> bool:
    """Er ``uid`` tilbagekaldt — under NOGEN af ejerens id-former?

    En tilbagekaldelse af Discord-id'et (L) må ikke kunne omgås med den kanoniske token (K) og omvendt. Rå lighed gælder som hidtil; derudover sammenlignes
    ``bro_noegle`` (den autoritative resolver). Navne og ``external:``-principaler opløses aldrig (de er ingen brugerkonti), så deres opførsel er uændret."""
    if uid in tilbagekaldte:
        return True
    if uid.startswith("external:") or uid in INTERNAL_PRINCIPALS:
        return False
    from core.services.bridge_identity import bro_noegle

    nøgle = bro_noegle(uid)
    return any(
        (r == nøgle) or (not r.startswith("external:") and r not in INTERNAL_PRINCIPALS and bro_noegle(r) == nøgle)
        for r in tilbagekaldte
    )


def resolve_principal(principal_id: str | None) -> dict[str, Any] | None:
    """The effective Nexus mandate for ANY principal — internal first, then external.

    Internal principals are judged by their own explicit entry; everyone else
    falls through to the external contract unchanged. A revoked internal
    principal is refused exactly like a revoked external one, and an unreadable
    revocation list refuses both — an unreadable list is not «nothing revoked».
    """
    uid = str(principal_id or "").strip()
    if not uid:
        return None
    tilbagekaldte = _revocations()
    if tilbagekaldte is None:
        logger.error(
            "nexus: uafklaret tilbagekaldelsestilstand — principal %r afvist", uid
        )
        return None
    if _er_tilbagekaldt(uid, tilbagekaldte):
        logger.info("nexus: principal %r er tilbagekaldt — afvist", uid)
        return None
    post = INTERNAL_PRINCIPALS.get(uid)
    if not post:
        if uid not in EXTERNAL_PRINCIPALS:
            from core.services.nexus_human_mandate import resolve_registered_owner
            human = resolve_registered_owner(uid)
            if human:
                return human
        return resolve_external(uid)
    state = str(post.get("state") or "").strip().lower()
    if state != "active":
        logger.info("nexus: intern principal %r har status %r — afvist", uid, state)
        return None
    caps = frozenset(str(c) for c in (post.get("capabilities") or ()))
    raw_recipients = post.get("allowed_recipients") or ()
    allowed_recipients = frozenset(str(r).strip() for r in raw_recipients if str(r).strip())
    if "*" in allowed_recipients:
        logger.error(
            "nexus: intern principal %r deklarerer wildcard i allowed_recipients — afvist",
            uid,
        )
        return None
    return {
        "principal_id": uid,
        "kind": str(post.get("kind") or "internal_core"),
        "role": str(post.get("role") or "owner"),
        "display_name": str(post.get("display_name") or uid),
        "state": state,
        "capabilities": caps,
        "allowed_recipients": allowed_recipients,
        "max_side_effect": str(post.get("max_side_effect") or "none"),
        "runtime_authority": str(post.get("runtime_authority") or "none"),
        "delegation": str(post.get("delegation") or "none"),
        "agent_pool": {
            "delegation": str((post.get("agent_pool") or {}).get("delegation") or "none"),
            "max_side_effect": str((post.get("agent_pool") or {}).get("max_side_effect") or "none"),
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
    out = {
        "proposal_id": str(forslag.get("proposal_id") or ""),
        "title": str(forslag.get("title") or ""),
        "prompt": str(forslag.get("prompt") or ""),
        "rationale": str(forslag.get("rationale") or ""),
        "kind": str(forslag.get("kind") or "read_only_task"),
    }
    room_id = str(forslag.get("room_id") or "").strip()
    if room_id:
        out["room_id"] = room_id
    return out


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


def _grant_scoped_capabilities(principal_id: str) -> tuple[frozenset[str], tuple[str, ...]]:
    """Capabilities an external principal holds ONLY through an active grant.

    The standing capability tuple in ``EXTERNAL_PRINCIPALS`` is never touched.
    A grant may add a capability from the closed external set while the grant
    itself verifies — chain, expiry, revocation — and the addition disappears
    the moment it stops verifying. Measured 28/12-2026: the gateway checked
    ``delegated_grant_id`` only when that key was set on the mandate, and
    nothing in production ever set it, so a grant could narrow a mandate but
    never widen one. This closes that gap for the owner-approved audit grant
    without writing a permanent right into the principal register.

    Fail-closed: an unreadable grant store, an invalid chain or a missing
    capability entry yields no extra capabilities.
    """
    uid = str(principal_id or "").strip()
    if not uid:
        return frozenset(), ()
    try:
        from core.services import nexus_delegated_authority as auth
        from core.services.mcp_capabilities import OPERATION_CAPABILITIES

        grants = auth.store.list_grants_for_principal(uid, limit=200)
    except Exception as exc:
        logger.warning("nexus: grant-opslag fejlede for %r: %s", uid, type(exc).__name__)
        return frozenset(), ()
    caps: set[str] = set()
    ids: list[str] = []
    for grant in grants:
        gid = str(grant.get("grant_id") or "").strip()
        if not gid or str(grant.get("subject_principal") or "") != uid:
            continue
        try:
            auth.verify_grant(grant_id=gid, subject_principal=uid)
        except Exception as exc:
            # Udløbet, tilbagekaldt eller brudt kæde: grantet giver intet nu.
            logger.debug("nexus: grant %s giver ingen kapabilitet: %s", gid, type(exc).__name__)
            continue
        added = False
        for op_id in grant.get("allowed_operations") or ():
            entry = OPERATION_CAPABILITIES.get(str(op_id))
            if not entry:
                continue
            cap = str(entry[0])
            if cap in EXTERNAL_CAPABILITIES:
                caps.add(cap)
                added = True
        if added:
            ids.append(gid)
    return frozenset(caps), tuple(ids)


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
    tilbagekaldte = _revocations()
    if tilbagekaldte is None:
        # Unresolved revocation state: refuse, do not guess. An unreadable list
        # is not «nothing revoked» (measured 2/12-2026, Bjørn point 1).
        logger.error(
            "nexus: uafklaret tilbagekaldelsestilstand — principal %r afvist", uid
        )
        return None
    if _er_tilbagekaldt(uid, tilbagekaldte):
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
    grant_caps, grant_ids = _grant_scoped_capabilities(uid)
    if grant_caps:
        caps = caps | grant_caps
    raw_recipients = post.get("allowed_recipients") or ()
    allowed_recipients = frozenset(str(r).strip() for r in raw_recipients if str(r).strip())
    if "*" in allowed_recipients:
        logger.error(
            "nexus: principal %r deklarerer wildcard i allowed_recipients — afvist",
            uid,
        )
        return None
    return {
        "principal_id": uid,
        "kind": str(post.get("kind") or "external_peer"),
        "role": str(post.get("role") or "external_peer"),
        "display_name": str(post.get("display_name") or uid),
        "state": state,
        "capabilities": caps,
        "grant_scoped_capabilities": tuple(sorted(grant_caps)),
        "grant_ids": grant_ids,
        "allowed_recipients": allowed_recipients,
        "max_side_effect": str(post.get("max_side_effect") or "none"),
        "runtime_authority": str(post.get("runtime_authority") or "none"),
        "delegation": str(post.get("delegation") or "none"),
        # Fail-closed: uden en eksplicit post er loftet «ingen delegering».
        "agent_pool": {
            "delegation": str((post.get("agent_pool") or {}).get("delegation") or "none"),
            "max_side_effect": str((post.get("agent_pool") or {}).get("max_side_effect") or "none"),
        },
    }


def may_address(mandate: dict[str, Any] | None, recipient_principal: str) -> tuple[bool, str, str]:
    """May this principal address ``recipient_principal`` under its communication mandate?

    Returns ``(allowed, code, reason)``. Fail-closed on every branch:
    - no active mandate or missing identity -> ``DENIED``
    - empty or self-targeting recipient -> ``invalid_recipient``
    - wildcard ``*`` in external ``allowed_recipients`` -> ``recipient_not_allowed``
    - recipient not listed in caller's individual ``allowed_recipients`` -> ``recipient_not_allowed``
    - target external principal unknown, inactive or revoked -> ``recipient_inactive``
    """
    if not isinstance(mandate, dict):
        return False, "DENIED", "ingen aktivt mandat"
    if "state" in mandate and str(mandate.get("state") or "").strip().lower() != "active":
        return False, "DENIED", "mandatet er ikke aktivt"
    sender = str(mandate.get("principal_id") or "").strip()
    if not sender:
        return False, "DENIED", "mandatet har intet principal_id"
    target = str(recipient_principal or "").strip()
    if not target:
        return False, "invalid_recipient", "recipient_principal er påkrævet"
    if target == sender:
        return False, "invalid_recipient", "en principal kan ikke adressere sig selv"

    caps = frozenset(str(c) for c in (mandate.get("capabilities") or ()))
    is_owner = "*" in caps and not er_ekstern_principal(sender)
    if not is_owner:
        allowed_targets = frozenset(
            str(r).strip() for r in (mandate.get("allowed_recipients") or ()) if str(r).strip()
        )
        if "*" in allowed_targets:
            return False, "recipient_not_allowed", "wildcard i kommunikationsmandat er forbudt"
        if target not in allowed_targets:
            return False, "recipient_not_allowed", f"mandatet tillader ikke adressering af «{target}»"
    elif "allowed_recipients" in mandate and mandate.get("allowed_recipients") is not None:
        allowed_targets = frozenset(
            str(r).strip() for r in (mandate.get("allowed_recipients") or ()) if str(r).strip()
        )
        if target not in allowed_targets:
            return False, "recipient_not_allowed", f"mandatet tillader ikke adressering af «{target}»"

    if target == "jarvis":
        return True, "", ""
    resolved = resolve_external(target)
    if resolved is None:
        return False, "recipient_inactive", f"modtager «{target}» er ikke aktiv eller er tilbagekaldt"
    return True, "", ""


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


def _revocation_sti():
    from core.runtime.state_store import _path

    return _path("nexus_revocations")


def _revocations() -> frozenset[str] | None:
    """Identities revoked at runtime — or ``None`` when the state is UNKNOWN.

    Measured 2/12-2026 (Bjørn, point 1): this returned an EMPTY set on a read
    error, so an unreadable revocation list silently re-granted every revoked
    identity. The distinction that matters is not «file present» vs «absent»
    but «legitimately never created» vs «exists but cannot be trusted»:

      * absent          → ``frozenset()`` — nothing has been revoked yet
      * present + valid → the set
      * present but unreadable, malformed, or the wrong shape
                        → ``None``, and every caller MUST refuse all external
                          access. An unresolved revocation state is not a
                          permission to proceed.

    Read fresh on every call (a small JSON file), so a revocation takes effect
    on the next request in the running process — no restart.
    """
    try:
        sti = _revocation_sti()
    except Exception as exc:
        logger.error("nexus: tilbagekaldelsesstien kunne ikke opløses: %s", exc)
        return None
    if not sti.exists():
        return frozenset()
    try:
        data = json.loads(sti.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.error(
            "nexus: tilbagekaldelseslisten er ulæselig — al ekstern adgang afvist: %s", exc
        )
        return None
    if isinstance(data, dict):
        data = data.get("revoked")
    if not isinstance(data, list):
        logger.error(
            "nexus: tilbagekaldelseslisten har ugyldig form — al ekstern adgang afvist"
        )
        return None
    try:
        return frozenset(str(x).strip() for x in data if str(x).strip())
    except Exception as exc:
        logger.error("nexus: tilbagekaldelseslisten kunne ikke fortolkes: %s", exc)
        return None


@contextmanager
def _revocation_laas():
    """Serialise read-modify-write on the revocation list.

    Measured 2/12-2026 (Bjørn, point 1): revoke and restore wrote the whole
    file with no lock, so two concurrent changes could each read the same
    «before» and the last writer would drop the other's revocation. Same
    pattern as `_laas`, bound to the revocation file.
    """
    sti = _revocation_sti().with_suffix(".lock")
    sti.parent.mkdir(parents=True, exist_ok=True)
    with sti.open("a+") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _skriv_tilbagekaldelser(revoked: list[str], *, reason: str = "") -> None:
    """Atomic write: a crash mid-write must not leave a half-written list.

    A truncated JSON file reads as «unresolved» (``None``) and would refuse all
    external access — safe, but a self-inflicted outage. `replace` makes the
    swap atomic.
    """
    sti = _revocation_sti()
    sti.parent.mkdir(parents=True, exist_ok=True)
    indhold: dict[str, Any] = {"revoked": sorted(revoked), "at": _now()}
    if reason:
        indhold["reason"] = reason
    tmp = sti.with_name(sti.name + ".tmp")
    tmp.write_text(json.dumps(indhold, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(sti)


def revoke_principal(principal_id: str, *, reason: str = "") -> dict[str, Any]:
    """Revoke an external identity's access — effective on the next request."""
    uid = str(principal_id or "").strip()
    if not uid:
        return {"status": "error", "error": "principal_id er påkrævet"}
    with _revocation_laas():
        nuværende = _revocations()
        if nuværende is None:
            # Writing over an unreadable list would DROP the revocations we
            # cannot see. Refuse rather than lose one.
            return {
                "status": "error",
                "code": "REVOCATION_STATE_UNRESOLVED",
                "error": "tilbagekaldelseslisten er ulæselig — kan ikke tilføje uden at tabe poster",
            }
        ny = set(nuværende)
        ny.add(uid)
        _skriv_tilbagekaldelser(sorted(ny), reason=reason)
    logger.warning("nexus: principal %r tilbagekaldt (%s)", uid, reason or "uden grund")
    return {"status": "ok", "revoked": sorted(ny)}


def restore_principal(principal_id: str) -> dict[str, Any]:
    """Lift a runtime revocation. The register entry still governs the mandate."""
    uid = str(principal_id or "").strip()
    with _revocation_laas():
        nuværende = _revocations()
        if nuværende is None:
            return {
                "status": "error",
                "code": "REVOCATION_STATE_UNRESOLVED",
                "error": "tilbagekaldelseslisten er ulæselig — kan ikke gendanne",
            }
        ny = set(nuværende)
        ny.discard(uid)
        _skriv_tilbagekaldelser(sorted(ny))
    return {"status": "ok", "revoked": sorted(ny)}


def er_ekstern_principal(principal_id: str | None) -> bool:
    """Is this identity judged by the EXTERNAL contract?

    True when the identity is in the register, OR has been revoked at runtime.
    Both must be judged by the external contract (and refused) — a revoked
    identity may never fall back to the role its token happens to carry.
    """
    uid = str(principal_id or "").strip()
    if not uid:
        return False
    tilbagekaldte = _revocations()
    if tilbagekaldte is None:
        # Unresolved state: judge by the EXTERNAL contract (and refuse), never
        # fall back to a role. Unknown must mean «external», not «not external».
        #
        # But «everyone» would include the owner and lock him out of his own
        # MCP surface on a corrupt file. The owner is provable WITHOUT the
        # revocation list — he is the house's registered owner — so the
        # fail-closed direction applies to everyone we cannot prove is him.
        return not _er_beviselig_ejer(uid)
    return uid in EXTERNAL_PRINCIPALS or _er_tilbagekaldt(uid, tilbagekaldte)


def _er_beviselig_ejer(uid: str) -> bool:
    """Is this uid the house's owner — provable without the revocation list?

    Used only in the unresolved-revocation branch, where «external» must be the
    default. Delegates to `security_guard.is_owner`, the house's own owner
    contract (it compares the registered owner's `discord_id`), rather than
    re-deriving identity fields here — a local copy drifts from the real one.
    """
    try:
        from core.services.security_guard import is_owner

        from core.services.bridge_identity import kontekst_id

        return bool(is_owner(uid)) or bool(is_owner(kontekst_id(uid)))      # ejer-beviset gælder begge id-former
    except Exception as exc:  # unprovable owner must not become a grant
        logger.warning("nexus: kunne ikke afgøre ejer-identitet: %s", exc)
        return False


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
    priority: str = "normal",
    room_id: str = "",
) -> dict[str, Any]:
    """An external principal files a proposal. It has NO operational effect.

    Standing intake policy (side-4818f75209): for an explicitly listed
    principal the proposal is ALSO registered as a persistent side task
    (`_auto_intake`). Registration is data, not mandate: the task is
    `awaiting_mandate` and nothing starts. The receipt states the real status.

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
    if str(priority or "normal") not in INTAKE_PRIORITIES:
        return {"status": "error", "code": "INVALID",
                "error": f"priority skal være en af {INTAKE_PRIORITIES}"}
    principal = str(mandate.get("principal_id") or "")
    clean_room = str(room_id or "").strip()
    if clean_room:
        from core.services import nexus_peer_rooms

        room = nexus_peer_rooms._load_rooms().get(clean_room)
        if (not isinstance(room, dict)
                or str(room.get("state") or "active") != "active"
                or principal not in (room.get("members") or ())):
            return {"status": "error", "code": "not_found", "error": "no such room"}
    proposal_id = f"nx-{uuid.uuid4().hex[:12]}"
    forslag = {
        "proposal_id": proposal_id,
        "principal_id": principal,
        "kind": kind,
        "title": title,
        "prompt": prompt,
        "rationale": str(rationale or ""),
        "room_id": clean_room,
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
    receipt = _auto_intake(proposal_id, priority=str(priority or "normal"))
    return {"status": "ok", "proposal": _load().get(proposal_id, forslag), "receipt": receipt}


INTAKE_PRIORITIES = ("low", "normal", "high")


def _auto_intake(proposal_id: str, *, priority: str = "normal") -> dict[str, Any]:
    """Register a verified proposal as a side task. NEVER authorizes, activates or wakes.

    Fail closed: any missing field, unlisted principal or store problem yields
    a receipt with `registered: False` and a reason — never an exception that
    would hide the proposal, never a task.
    """
    from core.services import governance_policy, side_tasks

    def _kvittering(**kw: Any) -> dict[str, Any]:
        base = {"received": True, "registered": False, "authorized": False, "activated": False,
                "side_task_id": "", "state": "received"}
        base.update(kw)
        return base

    forslag = _load().get(proposal_id)
    if not forslag:
        return _kvittering(reason="ukendt forslag")
    principal = str(forslag.get("principal_id") or "")
    tilladt, grund = governance_policy.intake_allowed(principal)
    if not tilladt:
        return _kvittering(reason=grund)
    title = str(forslag.get("title") or "").strip()
    prompt = str(forslag.get("prompt") or "").strip()
    phash = str(forslag.get("payload_hash") or "")
    if not title or not prompt or not phash or phash != payload_hash(_indhold(forslag)):
        return _kvittering(reason="ufuldstændigt eller inkonsistent forslag — intake afvist")
    opgave = side_tasks.flag(
        title=title, prompt=prompt,
        tldr=f"Nexus-intake fra {principal} (afventer mandat)",
        evidence=f"nexus proposal {proposal_id} · principal {principal} · payload_hash {phash}",
        # Idempotent per principal + exact content: a replay of the same
        # payload returns the SAME task; an edited payload is a new one.
        finding_key=f"nexus-intake:{principal}:{side_tasks.content_hash(title, prompt)[:16]}",
        autonomy_mode="none",
        intake={
            "source": "nexus", "proposal_id": proposal_id, "principal_id": principal,
            "payload_hash": phash, "kind": str(forslag.get("kind") or ""),
            "submitted_at": forslag.get("created_at"), "priority": priority,
            "rationale": str(forslag.get("rationale") or ""),
            "provenance": "authenticated nexus proposal.submit",
        },
    )
    if opgave.get("status") != "ok":
        return _kvittering(reason=str(opgave.get("error") or "task-oprettelse fejlede"))
    tid = str(opgave.get("side_task_id") or "")
    with _laas():
        data = _load()
        rec = data.get(proposal_id)
        if rec is not None:
            rec["intake_task_id"] = tid
            rec.setdefault("history", []).append(
                {"at": _now(), "event": "intake_registered", "by": "policy:nexus-intake",
                 "side_task_id": tid, "deduplicated": bool(opgave.get("deduplicated"))})
            data[proposal_id] = rec
            _save(data)
    return _kvittering(
        registered=True, side_task_id=tid, state="awaiting_mandate",
        deduplicated=bool(opgave.get("deduplicated")), payload_hash=phash,
        note="Registreret som sideopgave. IKKE autoriseret og IKKE startet — "
             "kræver dækkende ejer-mandat eller eksplicit owner-accept.")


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
    synk = _synkroniser_intake(forslag)
    return {"status": "ok", "proposal": _load().get(str(proposal_id), forslag),
            "intake_sync": synk}


def _synkroniser_intake(forslag: dict[str, Any]) -> dict[str, Any]:
    """Før en redigeret proposal ind i sideopgaven som intake registrerede.

    Kaldes EFTER forslaget er gemt og uden for `_laas()`: de to lagre har hver
    sin lås, og en redigering må ikke kunne hænge hele API-processen. Fejler
    synkroniseringen, står forslaget med den nye tekst og sideopgaven med den
    gamle — derfor skrives udfaldet i forslagets historik, så skreddet er
    synligt og `reconcile_intake_versions` kan reparere det.
    """
    pid = str(forslag.get("proposal_id") or "")
    tid = str(forslag.get("intake_task_id") or "")
    if not tid:
        return {"status": "skipped", "reason": "ingen intake-opgave"}
    from core.services import side_tasks

    udfald = side_tasks.sync_intake_version(
        tid, title=str(forslag.get("title") or ""),
        prompt=str(forslag.get("prompt") or ""),
        payload_hash=str(forslag.get("payload_hash") or ""), proposal_id=pid)
    ok = udfald.get("status") == "ok"
    with _laas():
        data = _load()
        rec = data.get(pid)
        if rec is not None:
            rec.setdefault("history", []).append(
                {"at": _now(),
                 "event": "intake_synced" if ok else "intake_sync_failed",
                 "side_task_id": tid,
                 "payload_hash": str(forslag.get("payload_hash") or ""),
                 **({} if ok else {"reason": str(udfald.get("error") or "")})})
            data[pid] = rec
            _save(data)
    return udfald


def reconcile_intake_versions(*, apply: bool = False) -> dict[str, Any]:
    """Find — og med `apply=True` ret — forslag hvis intake-sideopgave er skredet.

    Skreddet kan opstå hvis processen dør mellem de to lagre, eller hvis
    sideopgaven blev redigeret ad en anden vej. Sammenligner forslagets
    titel+prompt med sideopgavens og synkroniserer dem der afviger.
    """
    from core.services import side_tasks

    skred: list[dict[str, Any]] = []
    for pid, forslag in _load().items():
        tid = str(forslag.get("intake_task_id") or "")
        if not tid:
            continue
        post = side_tasks.get(tid)
        if post is None:
            skred.append({"proposal_id": pid, "side_task_id": tid,
                          "reason": "sideopgaven findes ikke"})
            continue
        if (str(post.get("title") or "") == str(forslag.get("title") or "")
                and str(post.get("prompt") or "") == str(forslag.get("prompt") or "")):
            continue
        post_entry: dict[str, Any] = {
            "proposal_id": pid, "side_task_id": tid,
            "proposal_chars": len(str(forslag.get("prompt") or "")),
            "task_chars": len(str(post.get("prompt") or "")),
            "task_status": str(post.get("status") or ""),
        }
        if apply:
            post_entry["sync"] = side_tasks.sync_intake_version(
                tid, title=str(forslag.get("title") or ""),
                prompt=str(forslag.get("prompt") or ""),
                payload_hash=str(forslag.get("payload_hash") or ""), proposal_id=pid)
        skred.append(post_entry)
    return {"status": "ok", "skred": skred, "antal": len(skred), "anvendt": bool(apply)}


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
        intake_tid = str(forslag.get("intake_task_id") or "")
        opgave = None
        if intake_tid:
            # The owner approved this exact hash: that IS the explicit owner accept for the task
            # intake registered. Reuse it — no duplicate.
            opgave = side_tasks.accept_handover(
                intake_tid, accepted_by=str(forslag.get("resolved_by") or ""),
                approved_hash=str(forslag.get("approved_hash") or ""),
                title=str(forslag.get("title") or ""), prompt=str(forslag.get("prompt") or ""),
                handover_key=f"nexus:{proposal_id}:{str(forslag.get('approved_hash') or '')[:16]}")
            if opgave.get("status") != "ok":
                opgave = None  # edited payload / closed task: fall through to a fresh task
        if opgave is None:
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
        if principal.startswith("external:"):
            forslag["notification_state"] = {
                "accept": "pending",
                "accept_message_id": "",
                "accept_attempts": 0,
                "outcome": "pending",
                "outcome_message_id": "",
                "outcome_attempts": 0,
                "last_error": "",
            }
        forslag.setdefault("history", []).append(
            {"at": _now(), "event": "handed_over", "by": str(actor or ""),
             "side_task_id": forslag["side_task_id"]}
        )
        data[str(proposal_id)] = forslag
        _save(data)
    _publish("nexus.proposal_handed_over", forslag)
    if str(forslag.get("principal_id") or "").startswith("external:"):
        try:
            from core.services import nexus_response_gate

            nexus_response_gate.dispatch_proposal_notifications(proposal_id=str(proposal_id))
        except Exception:  # noqa: BLE001 — persisted notification_state guarantees reconcile retry
            logger.warning("nexus: accept-melding udskudt til reconcile for %s", proposal_id, exc_info=True)
    forslag = _load().get(str(proposal_id), forslag)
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
    if not side_task_id and forslag.get("intake_task_id"):
        # Registered by intake, not handed over: report the REAL state.
        from core.services import side_tasks as _st

        rec = _st.get(str(forslag["intake_task_id"])) or {}
        return {
            "status": "ok",
            "proposal_id": str(proposal_id),
            "proposal_status": str(forslag.get("status") or ""),
            "side_task_id": str(forslag["intake_task_id"]),
            "governance_state": _st.governance_state(rec) if rec else "unknown",
            "task": None,
            "note": "forslaget er ikke overdraget endnu; intake har registreret opgaven men den er ikke autoriseret eller startet (se governance_state)",
        }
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
    # The projection answers «what happened», not «where it lives».
    # `side_tasks.projektion` carries `original` = the internal storage path;
    # an external principal must not see the house's filesystem layout
    # (measured 2/12-2026, Bjørn point 3). It is removed here rather than in
    # `side_tasks`, where the path is a legitimate reconciliation aid for the
    # owner and for Jarvis itself.
    visning = dict(side_tasks.projektion(record))
    visning.pop("original", None)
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
            # The WORK RESULT, not the mandate. `bevis` is what the closer had
            # to supply to close the task at all — `dismiss_side_task`
            # refuses `completed` without it. `evidence` is the original
            # filing evidence and is a weaker claim, so it is only a fallback
            # when nothing was closed.
            "bevis": str(record.get("bevis") or record.get("evidence") or ""),
            "lukket_af": str(record.get("lukket_af") or ""),
            "autonomy_attempts": int(record.get("autonomy_attempts") or 0),
            "state_reason": str(record.get("state_reason") or "")[:400],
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
