"""Preserve bounded transcript fields across the two text projections after tools.

The common input can also go to a different provider. Keep replay data out of
the mapping (including JSON, plain copies and repr) until the target is known.
No global state, content matching across turns, or reads of raw chat history.
"""
from __future__ import annotations

from core.services.deepseek_modelnavne import kanoniser_model


class _AssistantHistory(dict):
    __slots__ = ("model", "text", "replay")

    def __init__(self, message, model, text, replay):
        super().__init__(message)
        self.model = model
        self.text = text
        self.replay = replay


def bind_history(item, row, *, provider, model):
    """Bind only the assistant fields already allowed by the transcript builder."""
    if provider != "deepseek" or row.get("role") != "assistant" or not model:
        return item
    replay = {k: row[k] for k in ("reasoning_provenance", "reasoning_translated") if k in row}
    saved = str(row.get("reasoning_content") or "").strip()
    if (saved and replay.get("reasoning_provenance", "preserved") == "preserved"
            and not replay.get("reasoning_translated")):
        replay["reasoning_content"] = saved
    if not replay:
        return item
    return _AssistantHistory(item, kanoniser_model(provider, model), row["content"].strip(), replay)


def project_history(item, message):
    """Keep the binding when converting typed content to the same chat text."""
    if (isinstance(item, _AssistantHistory) and message.get("role") == "assistant"
            and message.get("content") == item.text):
        return _AssistantHistory(message, item.model, item.text, item.replay)
    return message


def for_target(message, target):
    """Unwrap only for the original DeepSeek chat model with required replay."""
    out = dict(message)
    if (isinstance(message, _AssistantHistory)
            and target.provider == "deepseek" and target.api_family == "chat-completions"
            and target.requires_reasoning_replay == "required"
            and target.reasoning_field == "reasoning_content"
            and kanoniser_model(target.provider, target.resolved_model) == message.model
            and out == {"role": "assistant", "content": message.text}):
        out.update(message.replay)
    return out
