"""Turn-cache orchestration for visible prompt assembly.

Extracted from ``prompt_contract`` so the large contract module only describes
prompt content. The cache is keyed by the newest persisted user message id and
the explicit principal/workspace; it cannot cross a user turn or owner.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from contextvars import ContextVar
from typing import Any, Callable

from core.services import frame_timing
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


def _input_stamp(message: str, readiness: dict[str, object] | None) -> bytes | None:
    """An id alone cannot distinguish overlapping sends or a changed execution gate."""
    try:
        data = json.dumps([message, readiness], ensure_ascii=True, sort_keys=True, allow_nan=False)
        return hashlib.sha256(data.encode("ascii")).digest()
    except (TypeError, ValueError, RecursionError):  # Opaque inputs must bypass reuse.
        return None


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
    anchor_reply: bool = False,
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
    )

    user_id = str(current_user_id() or "").strip()
    workspace = str(current_workspace_name() or "").strip()
    owner_epoch = owner_prompt_cache_epoch(user_id)
    scope = current_tool_scope()
    role = current_role()
    stamp = _input_stamp(user_message, runtime_self_report_context)

    model_index = 3  # (session, persisted user message, provider, prompt model, ...)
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
            # Trust, presence or operator routing can change within one Code turn.
            # Reuse the dispatch gate so cached instructions track the available binding.
            scope == "code" and ptc_bash_read.project(
                role, scope, session_id or current_session_id(), for_prompt=True,
            ) is not None,
            scope == "code" and ptc_native_bash.available(
                role, scope, session_id or current_session_id(), for_prompt=True,
            ),
            stamp,
        )
        if latest_message_id > 0 and user_id and workspace and owner_epoch is not None
        and stamp is not None else None
    )
    now = time.monotonic()
    lookup_started = time.monotonic()
    lookup = turn_cache.lookup(key, now=now)
    # The stream canonicalises the request model, while the run can still
    # carry its original spelling. Only borrow an existing first-pass snapshot.
    # A cold/unsafe lookup keeps the original build and its model unchanged.
    # Opt-in only. Rebuilding can advance Matrix's voice lifecycle, so the
    # cached pre-tool state is deliberately NOT the default for this alias.
    if (key is not None and caller_phase == "post_tool" and provider == "deepseek"
            and model == "deepseek-v4-flash" and lookup.outcome == "miss"
            and os.environ.get("JARVIS_PROMPT_ALIAS_REUSE") == "1"):
        from core.services.deepseek_modelnavne import kanoniser_model

        canonical = (*key[:model_index], kanoniser_model(provider, model), *key[model_index + 1:])
        first = turn_cache.lookup(canonical, now=now)
        if first.outcome == "hit" and owner_prompt_cache_epoch(user_id) == owner_epoch:
            key, lookup = canonical, first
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

        from core.services.brain_search.title_matching import paired_title_scores
        from core.services.brain_search.index_rows import assembly_index_reads
        from core.services.prompt_sections import central_prompt_recall

        with (prompt_assembly_local_only(), audit.collect() as account,
              frame_timing.assembly(caller_phase)):
            token = _VISIBLE_ASSEMBLY_ACTIVE.set(True)
            try:
                # The turn key above always uses the original message. Only a
                # real build reads history. Bind every reader to the exact same
                # effective input before copying the context into any worker.
                timing = {}
                if anchor_reply:
                    from core.services.prompt_sections.assembly_inputs import anchored_query
                    user_message, timing["_pre_anchor_ms"] = anchored_query(user_message, session_id)
                with (central_prompt_recall.assembly(user_message, session_id, latest_message_id,
                                                     initial=caller_phase == "initial"),
                      paired_title_scores(user_message), assembly_index_reads()):
                    result = builder(
                        provider=provider, model=model, user_message=user_message,
                        session_id=session_id, name=name,
                        runtime_self_report_context=runtime_self_report_context, **timing,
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
    if key is not None:
        turn_cache.store(key, result, now=now)
    audit.persist(result, cache_hit=False, provider=provider, model=model, session_id=session_id)
    return result


def submit_memory_reads(submit, *, relevance, select_memory, recall, workspace_dir,
                        compact, user_message, session_id):
    """Start independent reads for this turn only, after the relevance decision."""
    future_memory_selection = (
        submit(
            "memory_selection",
            select_memory,
            workspace_dir / "MEMORY.md",
            label="MEMORY.md",
            user_message=user_message,
            # 2026-09-04 (memory repair, R2): sektioner, ikke linjer. Før: 4 linjer
            # à 280 tegn uden overskrift, fallback = filens sidste 4 linjer.
            max_lines=2 if compact else 3,
            max_chars=900 if compact else 1500,
            workspace_dir=workspace_dir,
            mode="visible_chat",
        )
        if relevance.include_memory
        else None
    )
    future_recall_bundle = (
        submit(
            "recall_bundle",
            recall,
            session_id=session_id,
            user_message=user_message,
            compact=compact,
        )
        if relevance.include_memory
        else None
    )
    return future_memory_selection, future_recall_bundle
