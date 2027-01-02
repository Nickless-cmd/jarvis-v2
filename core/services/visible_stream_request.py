"""Build the first OpenAI-compatible stream request once, before transport retries."""
from __future__ import annotations

import logging

from core.identity.workspace_context import current_workspace_name
from core.services.visible_model_types import VisibleModelStreamCancelled

logger = logging.getLogger(__name__)


def build_request(*, provider, model, message, session_id, controller, thinking_mode, build_messages):
    """Keep live tool policy, reasoning replay and the final outbound observation together."""
    from core.services.cheap_provider_runtime import provider_runtime_defaults
    # DeepSeek thinking-mode er REQUEST-PARAMS siden alias-pensioneringen 24/7
    # (fast → thinking disabled, think → reasoning_effort=high, deep → max).
    # Den streamede første-pas swappede kun modelnavnet (som ikke længere
    # swapper) → composerens ⚡ Fast har været virkningsløs på DeepSeek siden
    # da (målt 4/9: fast-probe fik reasoning-deltas). Nu samme params som den
    # ikke-streamede sti i visible_model.py.
    _thinking_body: dict | None = None
    if provider == "deepseek":
        from core.services.cheap_provider_runtime_adapters import (
            deepseek_request_for_thinking_mode,
        )
        model, _thinking_body = deepseek_request_for_thinking_mode(model, thinking_mode)
    from core.services import provider_adapter as _pa
    _profile = _pa.resolve_profile(provider, model)
    from core.tools.simple_tools import get_tool_definitions
    from core.services.turens_vaerktoejer import vaerktoejer_for_turen

    defaults = provider_runtime_defaults(provider)
    base_url = str(defaults.get("base_url") or "")

    # Auth profile lookup — same logic as _run_openai_compatible_visible.
    try:
        from core.runtime.provider_router import load_provider_router_registry
        _registry = load_provider_router_registry()
        auth_profile = ""
        for _p in _registry.get("providers") or []:
            if str(_p.get("provider") or "") == provider:
                auth_profile = str(_p.get("auth_profile") or "").strip()
                break
        auth_profile = auth_profile or provider
    except Exception:
        auth_profile = provider

    from core.services.desk_tool_query import preparing
    with preparing(provider, session_id, message, controller) as prepared:
        chat_messages = build_messages(
            message=message, session_id=session_id, provider=provider, model=model,
        )
        if prepared and controller is not None and controller.is_cancelled():
            raise VisibleModelStreamCancelled("visible-run-cancelled")
        # HarnessProfile governs continuity and reasoning replay.
        _adapted = _pa.adapt_messages_for_profile(
            chat_messages, target_profile=_profile, has_tools=True, strict=False,
        )
        chat_messages = _adapted.messages
        if _adapted.unresolved_capabilities:
            logger.warning(
                "visible-stream uafklarede capabilities for %s: %s",
                _profile.id, ", ".join(_adapted.unresolved_capabilities),
            )
        tools = vaerktoejer_for_turen(
            get_tool_definitions(), user_message=message, session_id=session_id, **prepared,
        )

    from core.services.visible_runs_sections.first_pass_action import with_action_note
    chat_messages = with_action_note(chat_messages, provider, session_id, tools)
    from core.services import turn_spans as _turn_spans
    _turn_spans.note_request(chat_messages)  # den endelige request i STREAM-grenen, efter profil-tilpasning

    # Lag 10 Phase 1 (2026-05-12): unconscious modulation of sampling params.
    # Visible-lane only — cheap-lane callers of _iter_openai_compatible_chat_events
    # don't pass these kwargs, so server-side defaults are preserved for them.
    from core.services.unconscious_modulation import compute_unconscious_modulation
    _mod_temp, _mod_top_p = compute_unconscious_modulation(
        base_temperature=None,
        base_top_p=None,
        workspace_id=current_workspace_name(),
    )

    # Gated fuld-payload-dump (touch /tmp/jarvis-prompt-dump): skriver HELE
    # requesten — messages, tools og params — så den kan læses/diff'es.
    # Se core/services/prompt_dump.py + scripts/prompt_dump_split.py.
    try:
        from core.services import prompt_dump as _pd
        _pd.dump_payload(
            provider=provider, model=model, messages=chat_messages,
            tools=tools or None, lane="visible-stream",
            params={"temperature": _mod_temp, "top_p": _mod_top_p,
                    "extra_body": _thinking_body or None, "stream": True},
        )
    except Exception:  # self-safe: en dump maa ikke kaste ind i stream-stien
        pass
    return dict(
        provider=provider,
        model=model,
        auth_profile=auth_profile,
        base_url=base_url,
        messages=chat_messages,
        tools=tools or None,
        temperature=_mod_temp,
        top_p=_mod_top_p,
        extra_body=_thinking_body or None,
    )
