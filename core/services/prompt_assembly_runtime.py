"""Turn-cache orchestration for visible prompt assembly.

Extracted from ``prompt_contract`` so the large contract module only describes
prompt content. The cache is keyed by the newest persisted user message id and
the explicit principal/workspace; it cannot cross a user turn or owner.
"""
from __future__ import annotations

import time
from contextvars import ContextVar
from typing import Any, Callable

from core.services import prompt_assembly_turn_cache as turn_cache
from core.services.prompt_owner_cache_epoch import (
    bump_owner_prompt_cache_epoch, owner_prompt_cache_epoch,
)


_VISIBLE_ASSEMBLY_ACTIVE: ContextVar[bool] = ContextVar(
    "visible_prompt_assembly_active", default=False,
)


def visible_prompt_assembly_active() -> bool:
    """Whether this context is building a visible prompt, including workers."""
    return _VISIBLE_ASSEMBLY_ACTIVE.get()


def invalidate_owner_prompt_caches(user_id: str) -> None:
    """Make one owner's turn, attention, conductor and cognitive caches miss."""
    bump_owner_prompt_cache_epoch(user_id)


def _query_latest_user_msg_id(session_id: str) -> int:
    from core.services.chat_sessions import connect
    with connect() as conn:
        row = conn.execute(
            "SELECT MAX(id) AS m FROM chat_messages "
            "WHERE session_id = ? AND role = 'user'",
            (session_id,),
        ).fetchone()
    return int(row["m"]) if row and row["m"] is not None else 0


def latest_user_msg_id(session_id: str | None) -> int:
    sid = (session_id or "").strip()
    if not sid:
        return 0
    try:
        return _query_latest_user_msg_id(sid)
    except Exception:  # Cache-sikkerhed: en DB-fejl skal bygge frisk, aldrig servere stale.
        return 0


def build_with_turn_cache(
    *,
    builder: Callable[..., Any],
    latest_message_id: int,
    provider: str,
    model: str,
    user_message: str,
    session_id: str | None,
    name: str,
    runtime_self_report_context: dict[str, object] | None,
    caller_phase: str,
) -> Any:
    from core.services.prompt_assembly_telemetri import rapporter_cache_lookup
    from core.services import prompt_section_accounting as audit

    # Scope hoerer i noeglen: samme besked bygget i chat og i code er to
    # forskellige prompts. Maalt 22/10-2026 stod scope uden for noeglen, saa en
    # genbygning efter et rums-skift kunne servere den anden modes assembly —
    # inkl. den forkerte vaerktoejsoverblik og den forkerte orientering.
    from core.tools.tool_scoping import current_tool_scope
    from core.services import ptc_bash_read, ptc_native_bash
    from core.identity.workspace_context import (
        current_role, current_session_id, current_user_id, current_workspace_name,
        is_override_active, override_generation,
    )

    user_id = str(current_user_id() or "").strip()
    workspace = str(current_workspace_name() or "").strip()
    owner_epoch = owner_prompt_cache_epoch(user_id)
    scope = current_tool_scope()
    role = current_role()

    key = (
        (
            str(session_id or ""),
            latest_message_id,
            provider,
            model,
            name,
            scope,
            user_id,
            workspace,
            role,
            owner_epoch,
            # TOTP-override giver kontrol, ikke privat data (§6.5): en samling bygget
            # uden override maa aldrig serveres under override, og omvendt.
            # Kun aktiv/ikke aktiv i NOEGLEN (det er det der aendrer indholdet); generationen
            # hoerer til BINDINGEN ved publicering (_autoritet nedenfor).
            is_override_active(),
            # Trust, presence or operator routing can change within one Code turn.
            # Reuse the dispatch gate so cached instructions track the available binding.
            scope == "code" and ptc_bash_read.project(
                role, scope, session_id or current_session_id(), for_prompt=True,
            ) is not None,
            scope == "code" and ptc_native_bash.available(
                role, scope, session_id or current_session_id(), for_prompt=True,
            ),
        )
        if latest_message_id > 0 and user_id and workspace and owner_epoch is not None else None
    )
    # Autoriteten samlingen bygges under. Publicering kraever at den STADIG gaelder naar
    # buildet er faerdigt (samme binding som prompt_section_stale_cache): en samling tager
    # sekunder, og aendres override/identitet imens — ogsaa inaktiv → aktiv → inaktiv, hvor
    # start == slut — ville den ellers blive gemt under en noegle der siger noget andet.
    def _autoritet() -> tuple:
        return (
            str(current_user_id() or "").strip(), str(current_workspace_name() or "").strip(),
            current_role(), current_tool_scope(),
            is_override_active(), override_generation(),
        )

    bundet = _autoritet()
    now = time.monotonic()
    lookup_started = time.monotonic()
    lookup = turn_cache.lookup(key, now=now)
    lookup_ms = (time.monotonic() - lookup_started) * 1000
    if lookup.outcome == "hit":
        rapporter_cache_lookup(
            key=key, outcome=lookup.outcome, cache_age_ms=lookup.age_ms,
            lookup_ms=lookup_ms, build_ms=None, caller_phase=caller_phase,
        )
        audit.persist(lookup.value, cache_hit=True, provider=provider, model=model, session_id=session_id)
        return lookup.value

    build_started = time.monotonic()
    try:
        from core.services.semantic_memory import prompt_assembly_local_only

        with prompt_assembly_local_only(), audit.collect() as account:
            token = _VISIBLE_ASSEMBLY_ACTIVE.set(True)
            try:
                result = builder(
                    provider=provider, model=model, user_message=user_message,
                    session_id=session_id, name=name,
                    runtime_self_report_context=runtime_self_report_context,
                )
            finally:
                _VISIBLE_ASSEMBLY_ACTIVE.reset(token)
            if account is not None:
                try:
                    result.section_audit = audit.snapshot(account)
                except Exception:
                    pass  # Diagnostics must never fail prompt assembly.
    finally:
        rapporter_cache_lookup(
            key=key, outcome=lookup.outcome, cache_age_ms=lookup.age_ms,
            lookup_ms=lookup_ms,
            build_ms=(time.monotonic() - build_started) * 1000,
            caller_phase=caller_phase,
        )
    if key is not None and _autoritet() == bundet:
        turn_cache.store(key, result, now=now)
    audit.persist(result, cache_hit=False, provider=provider, model=model, session_id=session_id)
    return result
