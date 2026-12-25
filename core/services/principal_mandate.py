"""Principal mandate — the authority a verified principal carries into execution.

WHY THIS FILE EXISTS
Measured 2/12-2026 (`apps/api/jarvis_api/mcp_server.py:199`): `jarvis_chat`
authorised `chat.run` on the ROLE in the capability gate and then handed the
call to `start_visible_run(approval_mode="trust")`. `trust` becomes
`trust_all=True` (`core/services/visible_runs.py:1194`), which auto-approves
every tool call inside the run. A principal's TRANSPORT access therefore became
RUNTIME authority: a `member` token could start a run that executed
owner-level tools with no approval at all.

The capability gate answers «may you call this tool». It cannot answer «with
what authority may the work this tool starts be executed». That second question
is what a mandate answers:

  * what runtime authority may this principal hand to a visible run?
  * which capabilities may it exercise, beyond its role's defaults?
  * may it delegate to an agent, and inside which side-effect ceiling?

REUSE, NOT A COMPETING REGISTER
`core/runtime/db_agent_mandate.py` already models a durable, mechanically
enforceable mandate for AGENT assignments (482 rows live; side-effect classes,
allowed tools, budget, deadline). This module does not replace it. An agent
mandate remains the authority for that agent's own assignment; a principal
mandate is the CEILING the agent mandate must fit inside, and `may_delegate_to`
compares the two on the same `SIDE_EFFECT_LEVELS` scale.

REVOCATION AND ATTRIBUTION
The mandates below are source-controlled configuration: every grant and every
revocation is a commit, which makes both attributable and revertible. No
production schema migration is introduced for this stage — and nothing here can
mutate the live database by being imported, which is the failure class
registered under `side-a9f749cf4a`.

FAIL-CLOSED
No verified principal → no mandate. No mandate → deny. There is no fallback to
`owner` and no fallback to `trust_all`: an unknown principal must not inherit
authority by being unknown.
"""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

#: How much runtime authority a principal may hand to a visible run.
#:   none  — may not start a run at all
#:   ask   — may start a run; every tool call inside it needs approval
#:   trust — may start a run whose tool calls are auto-approved
RUNTIME_AUTHORITY = ("none", "ask", "trust")

#: How far a principal may delegate to an agent.
DELEGATION_MODES = ("none", "read-only", "any")

#: Role defaults. A role is the FLOOR, never the ceiling: an explicit mandate
#: may narrow it, never widen it. `capabilities: None` means «the role's own
#: capability set applies unchanged» — an explicit set here would be a second
#: capability register, and `mcp_capabilities.py` is the authoritative one.
ROLE_DEFAULTS: dict[str, dict[str, Any]] = {
    "owner": {
        "runtime_authority": "trust",
        "capabilities": None,
        "delegation": "any",
        "max_side_effect": "destructive",
    },
    "member": {
        "runtime_authority": "ask",
        "capabilities": None,
        "delegation": "read-only",
        "max_side_effect": "read",
    },
    "guest": {
        "runtime_authority": "none",
        "capabilities": None,
        "delegation": "none",
        "max_side_effect": "none",
    },
}

#: Explicit per-principal mandates. A key here NARROWS the role default —
#: `resolve()` intersects the two, so a mandate can never grant more than the
#: role already allows. Absent means «role default applies».
PRINCIPAL_MANDATES: dict[str, dict[str, Any]] = {
    # Bjørn — owner, and the one who grants runtime authority in this house.
    "1246415163603816499": {
        "kind": "human",
        "runtime_authority": "trust",
        "delegation": "any",
    },
    # Mikkel — member with a chat surface. He may talk to Jarvis, but a run he
    # starts must ask before mutating anything, and he may not delegate.
    "238975101381378048": {
        "kind": "human",
        "runtime_authority": "ask",
        "delegation": "none",
    },
}


def _normaliser(rolle: str | None) -> str:
    return str(rolle or "").strip().lower()


def _narrower(a: str, b: str, order: tuple[str, ...]) -> str:
    """The more restrictive of two values in a ranked scale."""
    ia = order.index(a) if a in order else 0
    ib = order.index(b) if b in order else 0
    return order[min(ia, ib)]


def _explicit_mandat(uid: str) -> dict[str, Any]:
    """Det eksplicitte mandat for ``uid`` — uanset om det står under Discord-id'et (L) eller det kanoniske id (K).

    ``PRINCIPAL_MANDATES`` er nøglet på rå Discord-id'er, mens en kanonisk token bærer ``users.user_id`` som principal. Et rå opslag misser derfor mandatet og
    falder tilbage på rollens (BREDERE) standard — målt 25/12-2026: Mikkel (member, mandat ``delegation=none``) fik rollens ``read-only``. Opslaget er
    nu identitets-bevidst (``bro_noegle`` = den autoritative resolver). Matcher flere poster samme ejer, bruges den SMALLESTE pr. akse; mandatet kan som
    hidtil kun indsnævre og aldrig udvide, og et ukendt/tvetydigt id får kun en post der er nøglet på præcis det id."""
    from core.services.bridge_identity import samme_identitet

    kandidater = [post for k, post in PRINCIPAL_MANDATES.items() if k == uid or samme_identitet(k, uid)]
    if not kandidater:
        return {}
    if len(kandidater) == 1:
        return kandidater[0]
    sammen: dict[str, Any] = {}
    for post in kandidater:
        sammen.update({k: v for k, v in post.items() if k not in ("runtime_authority", "delegation")})
    for felt, skala in (("runtime_authority", RUNTIME_AUTHORITY), ("delegation", DELEGATION_MODES)):
        værdier = [str(post[felt]) for post in kandidater if felt in post]
        if værdier:                       # kun poster der FAKTISK siger noget indsnævrer; en manglende akse er «rollens standard», ikke «none»
            snævrest = værdier[0]
            for v in værdier[1:]:
                snævrest = _narrower(snævrest, v, skala)
            sammen[felt] = snævrest
    return sammen


def resolve(principal_id: str | None, role: str | None) -> dict[str, Any] | None:
    """The effective mandate for a verified principal — or ``None``.

    ``None`` is the fail-closed answer and callers must treat it as «deny».
    It is returned when:
      * there is no principal identity (a role alone is not a principal), or
      * the role is unknown to this contract, or
      * the role's own default is ``runtime_authority="none"`` and no explicit
        mandate raises it (an explicit mandate may raise a role floor only when
        the role is known; it can never invent a role).
    """
    uid = str(principal_id or "").strip()
    rolle = _normaliser(role)
    if not uid or not rolle:
        logger.info(
            "principal_mandate: afvist — uid=%r rolle=%r (fail-closed)", uid, rolle
        )
        return None
    default = ROLE_DEFAULTS.get(rolle)
    if default is None:
        logger.info("principal_mandate: afvist — ukendt rolle %r", rolle)
        return None

    explicit = _explicit_mandat(uid)

    # Authority: the role sets the ceiling for everyone but the owner. An
    # explicit mandate narrows; it may raise a `none` floor only for a known
    # role, and never above the role's own default.
    role_auth = str(default.get("runtime_authority") or "none")
    mand_auth = str(explicit.get("runtime_authority") or role_auth)
    if role_auth == "none" and rolle != "owner":
        # A guest stays a guest: an explicit entry cannot promote it here.
        authority = "none"
    else:
        authority = _narrower(role_auth, mand_auth, RUNTIME_AUTHORITY)

    delegation = _narrower(
        str(default.get("delegation") or "none"),
        str(explicit.get("delegation") or default.get("delegation") or "none"),
        DELEGATION_MODES,
    )

    from core.runtime.db_agent_mandate import SIDE_EFFECT_LEVELS

    order = tuple(k for k, _ in sorted(SIDE_EFFECT_LEVELS.items(), key=lambda kv: kv[1]))
    max_side_effect = _narrower(
        str(default.get("max_side_effect") or "none"),
        str(explicit.get("max_side_effect") or default.get("max_side_effect") or "none"),
        order,
    )

    return {
        "principal_id": uid,
        "role": rolle,
        "kind": str(explicit.get("kind") or "human"),
        "runtime_authority": authority,
        "delegation": delegation,
        "max_side_effect": max_side_effect,
        "capabilities": explicit.get("capabilities", default.get("capabilities")),
    }


def runtime_authority(mandate: dict[str, Any] | None) -> str:
    """Approval mode a visible run must use — ``""`` means «deny»."""
    if not mandate:
        return ""
    authority = str(mandate.get("runtime_authority") or "none")
    if authority == "trust":
        return "trust"
    if authority == "ask":
        return "ask"
    return ""


def may_delegate_to(
    mandate: dict[str, Any] | None, agent_mandate: dict[str, Any] | None
) -> tuple[bool, str]:
    """May this principal's mandate cover that agent assignment's mandate?

    The comparison is on the shared side-effect scale, so a principal that may
    only read cannot start an agent that writes. An agent mandate that is
    absent is refused: an assignment without a declared ceiling is not a
    delegation this contract can authorise.
    """
    if not mandate:
        return False, "ingen principal-mandat — delegering afvist"
    if not agent_mandate:
        return False, "agent-assignment uden mandat — delegering afvist"
    mode = str(mandate.get("delegation") or "none")
    if mode == "none":
        return False, "principalens mandat tillader ikke delegering"

    from core.runtime.db_agent_mandate import SIDE_EFFECT_LEVELS

    granted = str(agent_mandate.get("granted_side_effect") or "none")
    ceiling = str(mandate.get("max_side_effect") or "none")
    if SIDE_EFFECT_LEVELS.get(granted, 99) > SIDE_EFFECT_LEVELS.get(ceiling, -1):
        return False, (
            f"agent-mandatet kræver «{granted}», principalens loft er «{ceiling}»"
        )
    if mode == "read-only" and SIDE_EFFECT_LEVELS.get(granted, 99) > SIDE_EFFECT_LEVELS["read"]:
        return False, (
            f"principalens delegering er read-only, agent-mandatet er «{granted}»"
        )
    return True, ""
