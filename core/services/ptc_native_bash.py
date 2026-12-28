"""Owner Code only. The sandbox submits data to the existing visible Bash executor."""
from __future__ import annotations

import asyncio
import contextvars
import json
import logging
import threading
import time

from core.services.ptc_bridge import DispatchResult

logger = logging.getLogger(__name__)


def available(role, scope, session_id, *, for_prompt=False):
    from core.identity import workspace_context
    from core.services import run_autonomy_context, workspace_trust
    from core.services.ptc_owner_presence import verified_code_owner
    from core.tools import tool_scoping

    try:
        if (role != "owner" or scope != "code" or not session_id
                or workspace_context.current_role() != "owner"
                or tool_scoping.current_tool_scope() != "code" or tool_scoping.current_local_exec()):
            return False
        trust = workspace_trust.current_trust_context()
        if trust != {} and (not trust.get("trusted") or
                            (trust.get("kind"), trust.get("root")) != ("container", "repo")):
            return False
        sid = workspace_context.current_session_id()
        prompt = bool(for_prompt and not sid and not run_autonomy_context.current_run_id() and trust == {})
        return (prompt or sid == session_id) and verified_code_owner(
            session_id, require_v2=True, prompt_only=prompt)
    except Exception:
        logger.warning("Cannot verify interactive Code owner")
        return False


def valid_args(args):
    return (isinstance(args, dict) and {"command", "description"} <= args.keys()
            <= {"command", "description", "runde_etiket"}
            and all(isinstance(v, str) and v.strip() and "\0" not in v for v in args.values()))


class HostWait:
    """Only time in exclusive native calls can extend bridge wall time. CPU limits stay fixed."""

    def __init__(self, cancelled):
        self.cancelled = cancelled
        self.bridge_stop = threading.Event()
        self.uncertain = threading.Event()
        self.interval = (0.0, None)

    def stopped(self):
        return self.uncertain.is_set() or self.bridge_stop.is_set() or bool(self.cancelled and self.cancelled())

    def unknown(self):
        self.uncertain.set()
        return DispatchResult(False, error="Uafklaret Bash-kald. Gentag ikke kaldet.")

    def elapsed(self):
        total, start = self.interval
        return min(3600.0, total + (time.monotonic() - start if start is not None else 0))


# Only the live host can consent to resuming a suspended program. Never persist callbacks.
_live = {}
_lock = threading.Lock()


def claim(approval_id):
    with _lock:
        check = _live.pop(approval_id, None)
    try:
        return bool(check and check())
    except Exception:
        logger.warning("Cannot revalidate the owner for a pending PTC approval")
        return False


def _expire(approval_id):
    from core.services import visible_runs as vr
    from core.services.visible_runs_approvals import _OVERTAGELSES_LAAS

    with _OVERTAGELSES_LAAS:
        state = vr._get_visible_approval_state(approval_id) or {}
        if state.get("status") == "pending":
            vr.fjern_godkendelse(approval_id)
            vr._set_visible_approval_state(approval_id, {**state, "status": "expired"})


class _ApprovalFailure(DispatchResult):
    """Observation for the host only. The sandbox still receives an ordinary rejection."""

    def __init__(self, reason: str, message: str):
        super().__init__(False, error=message)
        self.reason = reason


async def _approval(sr, wave, host, check):
    from core.services import visible_runs as vr
    from core.services.visible_first_pass_results import publish_first_pass_results

    published = {}

    def register(key):
        with _lock:
            _live[key] = check

    async def publish():
        async for frame in publish_first_pass_results(
                [sr], run=wave.native_run, step_counter=1, out=published, ptc_register=register):
            if frame.startswith(("event: approval_request\n", "event: heartbeat\n")):
                wave.approvals.put(frame)

    task = asyncio.create_task(publish())
    try:
        while not task.done():
            if host.stopped():
                # A bridge timeout or a lost host is not an explicit run cancellation.
                key = sr.get("approval_id")
                if key and host.cancelled and host.cancelled():
                    state = vr._get_visible_approval_state(key) or {}
                    if state.get("status") == "pending":
                        return _ApprovalFailure("cancelled", "Afbrudt")
                return DispatchResult(False, error="Afbrudt")
            await asyncio.wait([task], timeout=0.1)
        await task
        key = sr.get("approval_id")
        state = (vr._get_visible_approval_state(key) or {}) if key else {}
        text = published["resolved_result_texts"].get(0)
        if state.get("status") not in ("approved", "denied", "expired"):
            # A timeout can race an approval already claimed by the HTTP thread.
            # Do not let a catch block or queued mutation proceed in that case.
            return host.unknown()
        if state.get("status") == "denied":
            return _ApprovalFailure("denied", text or "Bash blev ikke bekræftet udført. Gentag ikke kaldet.")
        if state.get("status") != "approved" or state.get("tool_status") not in ("ok", "completed"):
            return DispatchResult(False, error=text or "Bash blev ikke bekræftet udført. Gentag ikke kaldet.")
        return DispatchResult(True, value={"status": "ok", "text": text})
    finally:
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        if key := sr.get("approval_id"):
            with _lock:
                _live.pop(key, None)
            _expire(key)


async def _native(wave, cid, args, host, check):
    from core.services.visible_tool_exec import run_tool_batch
    from core.services.visible_first_pass_results import surface_tool_result

    out = {}
    tc = {"id": cid, "type": "function", "function": {"name": "bash", "arguments": json.dumps(args)}}
    async for _ in run_tool_batch(
            [tc], run=wave.native_run, loop=asyncio.get_running_loop(), tool_scope="code",
            step_counter=0, heartbeat_interval_s=2, heartbeat_phase="tools", out=out,
            er_afbrudt=host.stopped, round_key=wave.round_key):
        pass  # The parent streams the child observation, never a second top-level Bash.
    if host.stopped() or len(out.get("results", [])) != 1:
        return host.unknown()
    sr = out["results"][0]
    if sr.get("status") == "approval_needed":
        return await _approval(sr, wave, host, check)
    surface_tool_result(sr)
    result = sr.get("result") or {}
    if sr.get("status") == "unknown_outcome" or result.get("outcome_unknown"):
        return host.unknown()
    text = result.get("text") or sr.get("result_text") or ""
    if sr.get("status") not in ("ok", "completed"):
        return DispatchResult(False, error=str(text or sr["status"]))
    value = {"status": "ok", "text": text}
    if "exit_code" in result:
        value["exit_code"] = result["exit_code"]
    return DispatchResult(True, value=value)


def execute(ctx, child, args, host):
    from core.services.ptc_dispatch import _mandat_afvisning

    wave = child.wave if child else None
    run = wave.native_run if wave else None
    if (not run or run.autonomous or wave.round_key != ctx.round_key
            or (run.run_id, run.session_id) != (ctx.run_id, ctx.session_id)):
        return DispatchResult(False, error="Bash kræver en aktiv Code-tur")

    def live():
        return (not host.stopped() and available(ctx.role, ctx.tool_scope, ctx.session_id)
                and not _mandat_afvisning(ctx))

    if not live():
        return DispatchResult(False, error="Ingen verificeret interaktiv Code-ejer")
    owner_context = contextvars.copy_context()
    host.interval = (host.elapsed(), time.monotonic())
    outcome = "unknown_outcome"
    failure_reason = None
    preview = None
    try:
        result = asyncio.run(_native(wave, child.identity["tool_use_id"], args, host,
                                     lambda: owner_context.run(live)))
        outcome = "ok" if result.ok else "error"
        preview = result.value if result.ok else {"text": result.error}
        if isinstance(result, _ApprovalFailure):
            failure_reason = result.reason
        return result
    except Exception as exc:
        logger.warning("Native PTC Bash failed (%s)", type(exc).__name__)
        return host.unknown()
    finally:
        child.finish("unknown_outcome" if host.uncertain.is_set() else outcome,
                     failure_reason=failure_reason, result=preview)
        host.interval = (host.elapsed(), None)
