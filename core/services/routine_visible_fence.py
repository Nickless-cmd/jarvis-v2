"""Runtime lease, authority, tool-policy, and effect fence for visible routine runs.

Uses exact server-bound run/call identities (run_autonomy_context and
tool_execution_trace), never session guessing or model-supplied call IDs.
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Callable, Iterator, Mapping

from core.identity.workspace_context import current_session_id, current_user_id
from core.runtime import db_routines
from core.services import inbox_binding as binding, routine_inbox_adapter as adapter
from core.services.run_autonomy_context import current_origin, current_run_id, run_identity_scope
from core.services.tool_execution_trace import bind_execution, current_execution_scope

_LOCAL_DISPATCH_PREFIXES = ("local_", "operator_", "desktop_", "relay_")
_LOCAL_DISPATCH_NAMES = frozenset({
    "local_exec", "local_shell", "operator_exec", "operator_run",
    "dispatch_local", "remote_operator",
})
_LOCAL_TARGET_KEYS = ("target", "execution_target", "engine", "runner", "dispatch_target")
_LOCAL_TARGET_VALUES = frozenset({"local", "operator", "desktop", "client"})
_EXPLICIT_SUCCESS_STATUSES = frozenset({"ok", "success", "succeeded", "completed"})
_EXPLICIT_FAILURE_STATUSES = frozenset({"error", "failed", "denied", "rejected", "blocked"})


class RoutineFenceDenied(PermissionError):
    """Active visible routine lost or lacks valid authority, lease, or tool mandate."""


@dataclass(frozen=True)
class RoutineVisibleFence:
    routine_id: str
    run_id: str
    visible_run_id: str
    owner_user_id: str
    session_id: str
    domain: str
    holder: str
    lease_generation: int
    booking_revision: int
    routine_version: int
    claim_token: str
    claim_epoch: int
    binding_version: int
    allowed_tools: frozenset[str] | None
    authority_dict: dict[str, Any]
    workspace_name: str = ""
    workspace_kind: str = ""
    workspace_root: str = ""


_ACTIVE_FENCE: ContextVar[RoutineVisibleFence | None] = ContextVar(
    "routine_visible_fence", default=None,
)
_SYSTEM_RUNNER_CTX: ContextVar[bool] = ContextVar(
    "routine_system_runner_ctx", default=False,
)
_ACTIVE_TOOL_EFFECT: ContextVar[dict[str, Any] | None] = ContextVar(
    "routine_active_tool_effect", default=None,
)


def current_fence() -> RoutineVisibleFence | None:
    return _ACTIVE_FENCE.get()


@contextmanager
def system_runner_scope() -> Iterator[None]:
    """Mark verified system_owner RoutineRunner context (already fenced by dispatch_tool)."""
    token = _SYSTEM_RUNNER_CTX.set(True)
    try:
        yield
    finally:
        _SYSTEM_RUNNER_CTX.reset(token)


class ApprovalIdentityDenied(RoutineFenceDenied):
    """Approval cannot prove exact run/call identity (raised on scope entry only)."""


def _routine_membership(visible_run_id: str) -> bool:
    """True/False only when proven; raises when the lookup cannot prove (fail closed)."""
    if db_routines.read_run_by_visible_run_id_readonly(visible_run_id) is not None:
        return True
    post = db_routines.find_inbox_post_by_visible_run_id_readonly(visible_run_id)
    return bool(post and dict(post.get("binding") or {}).get("source_kind") == "routine")


def note_visual_capture(timestamp: str) -> None:
    """Only the native camera handler can mark its currently dispatched effect."""
    slot = _ACTIVE_TOOL_EFFECT.get()
    if slot and slot["started"] and slot["name"] == "look_around" and slot["fence"].domain == "chat":
        slot["capture"] = timestamp


def bind_routine_camera_time(metadata: dict[str, Any]) -> dict[str, Any] | None:
    """Require one unambiguous successful camera effect in this exact chat wakeup."""
    from core.runtime.db_routine_inbox import read_fenced_camera_times
    from core.services.sensory_source import canonical_source

    slot = _ACTIVE_TOOL_EFFECT.get()
    if not slot or not slot["started"] or slot["name"] != "record_sensory_memory":
        return metadata
    fence = slot["fence"]
    if fence.domain != "chat" or not metadata.get("source") or canonical_source(metadata["source"]) != "natrutine":
        return metadata
    times = read_fenced_camera_times(
        run_id=fence.run_id, owner=fence.owner_user_id, generation=fence.lease_generation,
        visible_run_id=fence.visible_run_id,
    )
    supplied = metadata.get("captured_at")
    if supplied is not None:
        times = [(event, stamp) for event, stamp in times if stamp == supplied]
    if len(times) != 1:
        note_definitely_no_effect(tool="record_sensory_memory")
        return None
    event, stamp = times[0]
    return {**metadata, "captured_at": stamp, "capture_event": event}


def note_definitely_no_effect(*, tool: str | None = None) -> None:
    """Runtime-owned evidence (never result/model fields) that a started handler had no effect."""
    slot = _ACTIVE_TOOL_EFFECT.get()
    if slot is not None and (tool is None or (slot.get("started") and slot.get("name") == tool)):
        slot["no_effect"] = True


def _park_failed_prestart(visible_run_id: str, reason: str) -> None:
    from core.runtime.db_inbox_admission import park_prestart_claim, settle_claim
    from core.runtime.db_routine_park import (
        park_routine_run_for_visible,
        park_visible_run_interrupted,
    )

    try:
        post = db_routines.find_inbox_post_by_visible_run_id_readonly(visible_run_id)
        if post:
            state = str(post.get("admission_state") or "")
            if state == "accepting":
                park_prestart_claim(post, run_id=visible_run_id)
            elif state == "accepted":
                # Park accepted claim to needs_reconcile with interrupted diagnostic;
                # never invokes source success/failure callbacks or allows retry.
                settle_claim(post, run_id=visible_run_id, outcome="interrupted")
    except Exception:  # best-effort: oprydning ved afbrudt run må ikke blokere de næste parkeringstrin
        pass
    try:
        park_routine_run_for_visible(visible_run_id, reason)
    except Exception:  # best-effort: parkering fejler → fortsæt til næste oprydningstrin
        pass
    try:
        park_visible_run_interrupted(visible_run_id)
    except Exception:  # best-effort: sidste oprydningstrin, intet at falde tilbage til
        pass


def resolve_start_fence(
    *, visible_run_id: str, session_id: str, owner_user_id: str, task_id: str, origin: str,
) -> tuple[RoutineVisibleFence | None, bool]:
    """(fence, must_reject). Fence membership derives from the durable admitted binding."""
    vrun = str(visible_run_id or "").strip()
    try:
        post = db_routines.find_inbox_post_by_visible_run_id_readonly(vrun)
    except Exception:
        _park_failed_prestart(vrun, "routine_membership_unknown")
        return None, True
    source = str(dict((post or {}).get("binding") or {}).get("source_kind") or "")
    if source != "routine":
        if str(origin or "").strip().lower() == "routine":
            _park_failed_prestart(vrun, "routine_binding_missing")
            return None, True
        return None, False
    occurrence = str(post["binding"].get("occurrence_id") or "").strip()
    if not occurrence or (task_id and task_id != occurrence):
        _park_failed_prestart(vrun, "routine_binding_mismatch")
        return None, True
    fence = build_visible_routine_fence(
        routine_run_id=occurrence, visible_run_id=vrun,
        session_id=session_id, owner_user_id=owner_user_id,
    )
    if fence is None:
        _park_failed_prestart(vrun, "routine_fence_unavailable")
        return None, True
    return fence, False


@contextmanager
def approval_retry_scope(pending: Mapping[str, Any], *, approval_id: str) -> Iterator[None]:
    """Bind exact persisted run & call identity for owner approval retries (no session guessing)."""
    run_id = str(pending.get("run_id") or "").strip()
    session_id = str(pending.get("session_id") or "").strip()
    tool_name = str(pending.get("tool_name") or "").strip()
    tool_use_id = str(pending.get("tool_use_id") or "").strip()
    declared = str(pending.get("origin") or pending.get("source_kind") or "").strip().lower()
    try:
        routine = declared == "routine" or (bool(run_id) and _routine_membership(run_id))
    except Exception as exc:
        raise ApprovalIdentityDenied("routine_membership_unknown") from exc
    if routine and not (run_id and tool_use_id):
        raise ApprovalIdentityDenied("approval_identity_missing")
    if routine:
        origin = "routine"
    else:
        tool_use_id = tool_use_id or f"approval:{approval_id}"  # trace-only; no ledger for non-routine
        origin = str(pending.get("origin") or "").strip()
    # Never inherit an ambient fence/effect/system-runner marker into an approved call.
    fence_tok = _ACTIVE_FENCE.set(None)
    effect_tok = _ACTIVE_TOOL_EFFECT.set(None)
    system_tok = _SYSTEM_RUNNER_CTX.set(False)
    try:
        with run_identity_scope(run_id, origin=origin), bind_execution(
            tool_use_id, None, run_id=run_id, session_id=session_id, tool_name=tool_name,
        ):
            yield
    finally:
        _SYSTEM_RUNNER_CTX.reset(system_tok)
        _ACTIVE_TOOL_EFFECT.reset(effect_tok)
        _ACTIVE_FENCE.reset(fence_tok)


def _allowed_tools_from_policy(perm: Mapping[str, Any]) -> frozenset[str] | None:
    """Missing 'tools' keeps the existing origin-allowlist semantics (None).

    A present but malformed value (None, non-list, non-string/blank element) denies all.
    """
    if "tools" not in perm:
        return None
    raw = perm.get("tools")
    if not isinstance(raw, (list, tuple, set, frozenset)):
        return frozenset()
    names = list(raw)
    if not all(isinstance(n, str) and n.strip() for n in names):
        return frozenset()
    return frozenset(n.strip() for n in names)


def routine_tools_payload_for_fence(fence: RoutineVisibleFence) -> list[dict[str, Any]]:
    """Rutinens eget værktøjsskema til session-vækningen.

    Session-lanen bygger ellers sit katalog fra chat-routeren; en rutine der
    kører som session-vækning ville dermed få chat-sættet i stedet for sit eget.
    """
    from core.services.routine_runner import rutine_tools_payload

    _r, run_dec = db_routines.read_routine_and_run_readonly(
        fence.routine_id, fence.run_id, decrypt_for=fence.owner_user_id,
    )
    if not run_dec:
        return []
    snapshot = dict(run_dec.get("definition_snapshot") or {})
    scope = snapshot.get("capability_scope")
    if scope != fence.domain or scope not in {"chat", "code"}:
        return []
    policy = dict(snapshot.get("permission_policy") or {})
    if scope == "chat":
        from core.services.routine_identity import AmbiguousRoutineIdentity, UnresolvedRoutinePrincipal, resolve_principal
        from core.services.routine_runner import _RUTINE_KERNE_TOOLS
        from core.services.permission_engine import allowed_tools
        from core.tools.tool_scoping import is_chat_forbidden_tool

        try:
            principal = resolve_principal(fence.owner_user_id)
        except (AmbiguousRoutineIdentity, UnresolvedRoutinePrincipal):  # Uklar ejer må aldrig få et standardkatalog.
            return []
        if principal.canonical_user_id != fence.owner_user_id:
            return []
        allowed = allowed_tools(role=principal.role, mode="chat")
        # Supplér kun standardvalget. En eksplicit liste, også [], er bindende.
        if "tools" not in policy:
            wanted = _RUTINE_KERNE_TOOLS | {"load_more_tools", "read_visual_memory",
                                            "list_side_tasks", "memory_upsert_section"}
        else:
            wanted = _allowed_tools_from_policy(policy) or frozenset()
        policy["tools"] = sorted(n for n in wanted if n in allowed and not is_chat_forbidden_tool(n))
    return rutine_tools_payload(capability_scope=scope, permission_policy=policy)


def build_visible_routine_fence(
    *,
    routine_run_id: str,
    visible_run_id: str,
    session_id: str,
    owner_user_id: str,
) -> RoutineVisibleFence | None:
    """Reconstruct and verify a routine fence solely from canonical persisted records."""
    from core.runtime.db_inbox_admission import occurrence_key

    run_id = str(routine_run_id or "").strip()
    vrun_id = str(visible_run_id or "").strip()
    sid = str(session_id or "").strip()
    owner = binding.canonical_owner(str(owner_user_id or "").strip())
    if not all((run_id, vrun_id, sid, owner)):
        return None
    run_meta = db_routines.read_run_readonly(run_id)
    if not run_meta:
        return None
    routine_id = str(run_meta.get("routine_id") or "").strip()
    holder = str(run_meta.get("lease_holder") or "").strip()
    fields = adapter._parse_lease_holder(holder)
    if (
        not routine_id
        or not fields
        or str(run_meta.get("status") or "") != "running"
        or str(run_meta.get("owner_user_id") or "") != owner
        or str(run_meta.get("session_id") or "") != sid
        or str(run_meta.get("visible_run_id") or "") != vrun_id
    ):
        return None
    token, epoch, ver, bound_vrun = fields
    if bound_vrun != vrun_id:
        return None
    expires = str(run_meta.get("lease_expires_at") or "").strip()
    if not expires or expires <= datetime.now(UTC).isoformat():
        return None
    kid = occurrence_key(owner, "routine", routine_id, run_id)
    inbox_post = db_routines.find_inbox_post_readonly(owner, kid)
    if not inbox_post:
        return None
    if (
        str(inbox_post.get("admission_state") or "") != "accepted"
        or str(inbox_post.get("status") or "") != "aaben"
        or int(inbox_post.get("source_accepted_ack") or 0) != 1
        or str(inbox_post.get("claim_token") or "") != token
        or int(inbox_post.get("claim_epoch") or 0) != epoch
        or int(inbox_post.get("binding_version") or 0) != ver
        or str(inbox_post.get("admitted_run_id") or "") != vrun_id
        or str(inbox_post.get("session_id") or "") != sid
    ):
        return None
    try:
        expected = binding.authority_from_dict(inbox_post.get("binding") or {})
    except (KeyError, TypeError, ValueError):  # self-safe: malformet binding → None (ingen autoritet), aldrig et gæt
        return None
    current = adapter.resolve_authority(routine_id, run_id)
    if (
        current != expected
        or not binding.validate_scope(expected.scope)
        or current.wake_allowed is not True
        or current.active is not True
        or not adapter._time_ready(current)
    ):
        return None
    # Code-rutiner må kun køre i serverens container-workspace — ikke på
    # brugerens workstation. chat_sessions kender kun 'container' og
    # 'workstation'; 'server' findes ikke som værdi (målt 28/12-2026).
    if expected.scope.domain == "code" and expected.scope.workspace_kind != "container":
        return None
    _r, run_dec = db_routines.read_routine_and_run_readonly(routine_id, run_id, decrypt_for=owner)
    if not run_dec:
        return None
    perm = dict((run_dec.get("definition_snapshot") or {}).get("permission_policy") or {})
    allowed_tools = _allowed_tools_from_policy(perm)
    return RoutineVisibleFence(
        routine_id=routine_id,
        run_id=run_id,
        visible_run_id=vrun_id,
        owner_user_id=owner,
        session_id=sid,
        domain=expected.scope.domain,
        holder=holder,
        lease_generation=int(run_meta["lease_generation"]),
        booking_revision=expected.revision,
        routine_version=int(run_meta["routine_version"]),
        claim_token=token,
        claim_epoch=epoch,
        binding_version=ver,
        allowed_tools=allowed_tools,
        authority_dict=binding.authority_dict(expected),
        workspace_name=expected.scope.workspace,
        workspace_kind=expected.scope.workspace_kind,
        workspace_root=expected.scope.workspace_root,
    )


def _validate_live_authority(fence: RoutineVisibleFence) -> tuple[bool, str]:
    try:
        expected = binding.authority_from_dict(fence.authority_dict)
    except (KeyError, TypeError, ValueError):  # self-safe: malformet binding → ugyldig (routine_binding_invalid), fail-closed
        return False, "routine_binding_invalid"
    current = adapter.resolve_authority(fence.routine_id, fence.run_id)
    if (
        current != expected
        or not binding.validate_scope(expected.scope)
        or current.wake_allowed is not True
        or current.active is not True
        or not adapter._time_ready(current)
    ):
        return False, "routine_authority_revoked"
    if fence.domain == "code" and fence.workspace_kind != "container":
        return False, "unsupported_workspace_kind"
    return True, "ok"


def verify_live_fence(fence: RoutineVisibleFence) -> tuple[bool, str]:
    """Fresh read-only verification of lease, inbox claim, role, mandate, and scope."""
    from core.runtime.db_inbox_admission import occurrence_key

    _r_meta, run_meta = db_routines.read_routine_and_run_readonly(fence.routine_id, fence.run_id)
    if not run_meta:
        return False, "routine_run_missing"
    if (
        str(run_meta.get("status") or "") != "running"
        or str(run_meta.get("owner_user_id") or "") != fence.owner_user_id
        or str(run_meta.get("lease_holder") or "") != fence.holder
        or int(run_meta.get("lease_generation") or 0) != fence.lease_generation
        or str(run_meta.get("visible_run_id") or "") != fence.visible_run_id
        or str(run_meta.get("session_id") or "") != fence.session_id
    ):
        return False, "routine_lease_invalid"
    expires = str(run_meta.get("lease_expires_at") or "").strip()
    if not expires or expires <= datetime.now(UTC).isoformat():
        return False, "routine_lease_expired"
    kid = occurrence_key(fence.owner_user_id, "routine", fence.routine_id, fence.run_id)
    inbox_post = db_routines.find_inbox_post_readonly(fence.owner_user_id, kid)
    if not inbox_post:
        return False, "inbox_claim_missing"
    if (
        str(inbox_post.get("admission_state") or "") != "accepted"
        or str(inbox_post.get("status") or "") != "aaben"
        or int(inbox_post.get("source_accepted_ack") or 0) != 1
        or str(inbox_post.get("claim_token") or "") != fence.claim_token
        or int(inbox_post.get("claim_epoch") or 0) != fence.claim_epoch
        or int(inbox_post.get("binding_version") or 0) != fence.binding_version
        or str(inbox_post.get("admitted_run_id") or "") != fence.visible_run_id
        or str(inbox_post.get("session_id") or "") != fence.session_id
        or dict(inbox_post.get("binding") or {}) != fence.authority_dict
    ):
        return False, "inbox_claim_invalid"
    return _validate_live_authority(fence)


def resolve_active_or_persisted_fence(
    *, session_id: str = "",
) -> tuple[RoutineVisibleFence | None, str]:
    """Resolve routine fence strictly by trusted run_id/origin/trace; never guess from session."""
    origin = str(current_origin() or "").strip().lower()
    trace = current_execution_scope()
    trusted_vrun = (str(trace[0] or "").strip() if trace else "") or str(current_run_id() or "").strip()
    trusted_sid = (str(trace[1] or "").strip() if trace else "") or str(session_id or current_session_id() or "").strip()
    cur_uid = str(current_user_id() or "").strip()

    active = _ACTIVE_FENCE.get()
    if active is not None:
        if trusted_vrun and trusted_vrun != active.visible_run_id:
            return None, "routine_visible_run_mismatch"
        if trusted_sid and trusted_sid != active.session_id:
            return None, "routine_session_mismatch"
        if origin and origin != "routine":
            return None, "routine_origin_mismatch"
        if cur_uid and binding.canonical_owner(cur_uid) != active.owner_user_id:
            return None, "routine_owner_mismatch"
        return active, ""

    if _SYSTEM_RUNNER_CTX.get():
        return None, ""

    if trusted_vrun:
        try:
            run_row = db_routines.read_run_by_visible_run_id_readonly(trusted_vrun)
            inbox_row = db_routines.find_inbox_post_by_visible_run_id_readonly(trusted_vrun)
        except Exception:
            return None, "routine_membership_unknown"  # cannot prove non-routine: fail closed
        is_routine_vrun = (
            run_row is not None
            or (inbox_row is not None and dict(inbox_row.get("binding") or {}).get("source_kind") == "routine")
            or origin == "routine"
        )
        if not is_routine_vrun:
            return None, ""
        if not run_row or str(run_row.get("status") or "") != "running":
            return None, "routine_fence_invalid"
        if trusted_sid and trusted_sid != str(run_row.get("session_id") or ""):
            return None, "routine_session_mismatch"
        if cur_uid and binding.canonical_owner(cur_uid) != str(run_row.get("owner_user_id") or ""):
            return None, "routine_owner_mismatch"
        rebuilt = build_visible_routine_fence(
            routine_run_id=str(run_row["run_id"]),
            visible_run_id=trusted_vrun,
            session_id=str(run_row.get("session_id") or ""),
            owner_user_id=str(run_row["owner_user_id"]),
        )
        if rebuilt is None:
            return None, "routine_fence_invalid"
        return rebuilt, ""

    if origin == "routine":
        return None, "missing_routine_fence"
    return None, ""


@contextmanager
def activate_visible_routine_fence(fence: RoutineVisibleFence) -> Iterator[RoutineVisibleFence]:
    """Bind ContextVar fence, run_identity_scope, and existing _LeaseKeeper for the full turn."""
    from core.services.routine_runner import RoutineRunRepository, _LeaseKeeper

    ok, reason = verify_live_fence(fence)
    if not ok:
        raise RoutineFenceDenied(reason)
    token = _ACTIVE_FENCE.set(fence)
    keeper = _LeaseKeeper(RoutineRunRepository(), fence.run_id, fence.holder)
    keeper.set_generation(fence.lease_generation)
    try:
        with run_identity_scope(fence.visible_run_id, origin="routine"), keeper:
            yield fence
    finally:
        _ACTIVE_FENCE.reset(token)


def assert_model_round_allowed(*, session_id: str | None = None) -> None:
    """Pre-model guard called from stream_visible_model across all providers."""
    fence, err = resolve_active_or_persisted_fence(session_id=str(session_id or ""))
    if err:
        raise RoutineFenceDenied(err)
    if fence is None:
        return
    if session_id and str(session_id).strip() != fence.session_id:
        raise RoutineFenceDenied("routine_session_mismatch")
    ok, reason = verify_live_fence(fence)
    if not ok:
        raise RoutineFenceDenied(reason)


CHAT_ROUTINE_SENSES = frozenset({
    "look_around", "mic_listen", "record_sensory_memory", "recall_sensory_memories",
})


def _sensory_booking_matches(fence: RoutineVisibleFence) -> bool:
    """Only the owner's configured routine revision may add senses to Chat."""
    from core.runtime.runtime_json_io import read_runtime_raw

    config = read_runtime_raw()
    booking = config.get("chat_sensory_routine") if isinstance(config, dict) else None
    return (
        isinstance(booking, dict)
        and fence.domain == "chat"
        and booking.get("owner_user_id") == fence.owner_user_id
        and booking.get("routine_id") == fence.routine_id
        and type(booking.get("version")) is int
        and booking["version"] == fence.routine_version
    )


def chat_routine_read_or_archive_allowed(name: str, arguments: Mapping[str, Any]) -> bool:
    """Require a verified live routine, never a session id or a model claim alone."""
    if current_origin() != "routine" or name not in {
        "read_visual_memory", "record_sensory_memory", "recall_sensory_memories",
        "read_memory_topic", "goal_list", "read_tool_result", "note_list",
    }:
        return False
    fence, denied = precheck_tool(name, arguments)
    return denied is None and fence is not None and fence.domain == "chat"


def tool_allowed_for_fence(
    fence: RoutineVisibleFence, name: str, arguments: Mapping[str, Any] | None = None,
    *, disabled: set[str] | None = None, senses_enabled: bool | None = None,
) -> tuple[bool, str]:
    clean = str(name or "").strip()
    if not clean:
        return False, "empty_tool_name"
    low = clean.lower()
    if low.startswith(_LOCAL_DISPATCH_PREFIXES) or low in _LOCAL_DISPATCH_NAMES:
        return False, "local_operator_dispatch_unsupported"
    if isinstance(arguments, Mapping):
        for key in _LOCAL_TARGET_KEYS:
            if str(arguments.get(key) or "").strip().lower() in _LOCAL_TARGET_VALUES:
                return False, "local_operator_dispatch_unsupported"
    try:
        from core.tools.autonomous_tool_policy import allowed_tools_for_origin

        origin_allowed = allowed_tools_for_origin("routine")
    except Exception:  # self-safe: tool-policy kan ikke læses → afvist (fail-closed)
        return False, "routine_tool_policy_unavailable"
    if clean not in origin_allowed:
        return False, "tool_not_allowed_for_routine_origin"
    if fence.allowed_tools is not None and clean not in fence.allowed_tools:
        return False, "tool_not_in_routine_permission_policy"
    if disabled is None:
        from core.tools.native_tool_gate import disabled_tools
        disabled = disabled_tools()
    if clean in disabled:
        return False, "native_tool_disabled"
    if fence.domain == "chat" and clean in CHAT_ROUTINE_SENSES:
        if senses_enabled is None:
            senses_enabled = _sensory_booking_matches(fence)
        if not senses_enabled:
            return False, "sensory_routine_not_enabled"
    return True, "ok"


def filter_tool_definitions(definitions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Intersect model tool payload with active routine permission_policy['tools']."""
    fence, err = resolve_active_or_persisted_fence()
    if err:
        return []
    if fence is None:
        return definitions
    from core.tools.native_tool_gate import disabled_tools

    disabled = disabled_tools()
    senses_enabled = fence.domain == "chat" and _sensory_booking_matches(fence)
    return [
        defn for defn in definitions
        if tool_allowed_for_fence(
            fence, str((defn.get("function") or {}).get("name") or ""),
            disabled=disabled, senses_enabled=senses_enabled,
        )[0]
    ]


def _resolve_server_call_id(fence: RoutineVisibleFence, name: str, *, internal: bool) -> tuple[str, str]:
    """Derive effect ledger call_id solely from server-bound current_execution_scope."""
    scope = current_execution_scope()
    if scope is None:
        return "", "missing_tool_call_identity"
    s_run, s_sid, s_call, _s_tool = scope
    call_id = str(s_call or "").strip()
    if not call_id:
        return "", "missing_tool_call_identity"
    if s_run and str(s_run).strip() != fence.visible_run_id:
        return "", "routine_visible_run_mismatch"
    if s_sid and str(s_sid).strip() != fence.session_id:
        return "", "routine_session_mismatch"
    outer = _ACTIVE_TOOL_EFFECT.get()
    if internal and outer is not None and call_id == outer["call_id"]:
        # No distinct server-bound sub-call identity: deny rather than synthesize one.
        return "", "nested_call_identity_missing"
    return call_id, ""


def precheck_tool(
    name: str, arguments: Mapping[str, Any],
) -> tuple[RoutineVisibleFence | None, dict[str, Any] | None]:
    """Pre-dispatch fence check for tool_execution_gateway (direct, nested, approval retry)."""
    fence, err = resolve_active_or_persisted_fence()
    if err:
        return None, {
            "status": "error",
            "error": f"Rutine-adgang afvist ({err}).",
            "routine_fence_denied": True,
        }
    if fence is None:
        return None, None
    ok, reason = verify_live_fence(fence)
    if not ok:
        return None, {
            "status": "error",
            "error": f"Rutine-lease eller mandat ugyldigt ({reason}).",
            "routine_fence_denied": True,
        }
    allowed, deny_reason = tool_allowed_for_fence(fence, name, arguments)
    if not allowed:
        return None, {
            "status": "error",
            "error": f"Værktøjet {name} er ikke tilladt i denne rutine ({deny_reason}).",
            "routine_fence_denied": True,
        }
    return fence, None


def on_handler_dispatched(name: str) -> None:
    """Handler-boundary hook invoked by tool_execution_gateway.mark_dispatched."""
    slot = _ACTIVE_TOOL_EFFECT.get()
    if slot is None or slot["started"]:
        return
    fence: RoutineVisibleFence = slot["fence"]
    allowed, deny_reason = tool_allowed_for_fence(fence, name, slot["arguments"])
    if not allowed:
        raise RoutineFenceDenied(deny_reason)
    try:
        db_routines.record_fenced_tool_effect_started(
            run_id=fence.run_id,
            routine_id=fence.routine_id,
            owner_user_id=fence.owner_user_id,
            session_id=fence.session_id,
            visible_run_id=fence.visible_run_id,
            routine_version=fence.routine_version,
            call_id=slot["call_id"],
            tool_name=name,
            expected_generation=fence.lease_generation,
            holder=fence.holder,
            claim_token=fence.claim_token,
            claim_epoch=fence.claim_epoch,
            binding_version=fence.binding_version,
            expected_binding=fence.authority_dict,
            validate_live=lambda _r, _run: _validate_live_authority(fence)[0],
        )
    except ValueError as exc:
        raise RoutineFenceDenied(str(exc)) from exc
    slot["started"] = True


#: Læse-kontrakten er kurateret, men to værktøjer skriver via deres ARGUMENTER:
#: `central_query` har owner-only mutationer (`resolve_and_route`, `depromote`)
#: og `db_query` kan bære skrivende SQL. Deres kontrakt er ikke ren læsning, så
#: en fejl fra dem afregnes IKKE automatisk (29/12-2026).
_ARGUMENT_MUTATING = frozenset({"central_query", "db_query"})


def _declared_read_only(name: str) -> bool:
    """Kurateret læse-kontrakt: en fejlende læsning kan ikke have efterladt en mutation.

    Kilden er `execution_outcome._LÆSENDE_KONTRAKT` — ét sted, ikke en kopi.
    Uden for kontrakten er svaret nej: ukendt effekt behandles som muterende.
    """
    if str(name or "") in _ARGUMENT_MUTATING:
        return False
    try:
        from core.services.execution_outcome import _LÆSENDE_KONTRAKT

        return str(name or "") in _LÆSENDE_KONTRAKT
    except Exception:  # ukendt klassifikation må ikke gøre en fejl til en afregnet effekt
        return False


def fenced_execute_tool(
    fence: RoutineVisibleFence,
    name: str,
    arguments: Mapping[str, Any],
    execute: Callable[[], dict[str, Any]],
    *,
    internal: bool = False,
) -> dict[str, Any]:
    """Wrap inner tool execution to record/settle routine_tool_effects truthfully."""
    call_id, cid_err = _resolve_server_call_id(fence, name, internal=internal)
    if cid_err:
        return {
            "status": "error",
            "error": f"Rutine-udførelse standset ({cid_err}).",
            "routine_fence_denied": True,
        }
    slot: dict[str, Any] = {
        "fence": fence,
        "call_id": call_id,
        "name": name,
        "arguments": arguments,
        "started": False,
        "sub_seq": 0,
    }
    tok = _ACTIVE_TOOL_EFFECT.set(slot)
    try:
        result = execute()
    except RoutineFenceDenied as exc:  # self-safe: fence nægtede kaldet → eksplicit fejlsvar med routine_fence_denied
        return {
            "status": "error",
            "error": f"Rutine-udførelse standset ({exc}).",
            "routine_fence_denied": True,
        }
    finally:
        _ACTIVE_TOOL_EFFECT.reset(tok)
    if not slot["started"]:
        if isinstance(result, Mapping) and str(result.get("status") or "").strip().lower() in _EXPLICIT_SUCCESS_STATUSES:
            # A successful handler never crossed mark_dispatched: ledger gap, so park.
            try:
                from core.runtime.db_routine_park import record_unledgered_effect_unknown

                record_unledgered_effect_unknown(
                    run_id=fence.run_id, call_id=call_id, tool_name=name,
                    owner_user_id=fence.owner_user_id, lease_generation=fence.lease_generation,
                )
            except Exception:  # self-safe: ledger kan ikke skrives → fejlsvar med outcome_unknown, aldrig et gæt
                return {
                    "status": "error",
                    "error": "Rutine-udfald kunne ikke fastholdes i ledgeren.",
                    "routine_fence_denied": True,
                    "outcome_unknown": True,
                }
        return result
    # Non-structured, empty, partial, unknown, or failed-without-evidence outcomes
    # stay open 'dispatching' (uncertain). Only explicit success, or an explicit
    # runtime-owned no-effect marker (never result/model fields), settles.
    if not isinstance(result, Mapping):
        return result
    status = str(result.get("status") or "").strip().lower()
    if (
        not status
        or bool(result.get("outcome_unknown"))
        or bool(result.get("partial_effect"))
        or status in {"approval_needed", "pending_approval"}
    ):
        return result
    if status in _EXPLICIT_SUCCESS_STATUSES:
        succeeded = True
    elif status in _EXPLICIT_FAILURE_STATUSES and (
        slot.get("no_effect") is True or _declared_read_only(name)
    ):
        succeeded = False
    else:
        return result
    try:
        db_routines.settle_fenced_tool_effect(
            run_id=fence.run_id,
            call_id=call_id,
            expected_generation=fence.lease_generation,
            holder=fence.holder,
            visible_run_id=fence.visible_run_id,
            succeeded=succeeded,
            capture=(fence.owner_user_id, slot["capture"]) if succeeded and "capture" in slot else None,
        )
    except ValueError:  # self-safe: lease udløbet under kald → fejlsvar med outcome_unknown, kræver afstemning
        return {
            "status": "error",
            "error": "Rutine-lease udløb under værktøjskald — udfald kræver afstemning.",
            "routine_fence_denied": True,
            "outcome_unknown": True,
        }
    return result
