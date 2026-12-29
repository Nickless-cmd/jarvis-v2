"""Small, owner-visible PTC previews. Never serialize the argument or result envelope."""
from __future__ import annotations

import re

from core.services.secret_redaction import redact
from core.services.terminal_sanitize import strip_terminal_codes

# Select public fields explicitly. Do not copy internal arguments, URLs with
# query parameters, binary attachments, text_full or the reasoning channel.
_INPUTS = {
    "bash": ("command",), "read_file": ("path",), "list_dir": ("path",),
    "list_files": ("path",), "search": ("query", "pattern"), "grep": ("pattern",),
    "web_search": ("query",), "web_fetch": ("url",),
}
_HIDE = re.compile(
    r"(?i)\b(?:bearer|basic)\s+|(?:token|secret|password|passwd|pwd|api[ _-]?key|"
    r"authorization|cookie|credential|private[_-]?key)[\"']?\s*[:=]|"
    r"(?:--(?:token|password|secret|api-key|user)|-u)\s+|://[^/\s]*@|"
    r"\b(?:sk-[\w-]{12,}|github_pat_|gh[pousr]_|eyJ[\w-]+\.)|[a-zA-Z0-9+/_=-]{64,}"
)
_BLOCK = re.compile(
    r"(?i)-----BEGIN |<\s*/?(?:think|analysis|reasoning)\b|"
    r"(?:^|/)(?:\.env\b|\.ssh/|\.jarvis-v2/|runtime\.json\b)|"
    r"\b(?:printenv|read_runtime_key|text_full|_runtime_\w+|reasoning_content)\b|"
    r"(?:^|[;&|]\s*)(?:env|set|export)\s*(?:$|[;&|])", re.M,
)


def _clean(value: str, limit: int) -> tuple[str, bool]:
    """Mask before clipping. Ambiguous multiline or opaque values stay hidden."""
    if len(value) > 65536:
        return "[udeladt]", True
    clean = strip_terminal_codes(value).replace("\r", "\n")
    if _BLOCK.search(clean) or _HIDE.search(clean) or clean.lstrip().startswith(("{", "[")):
        return "[skjult]", False
    clean = redact(clean)
    return (clean[:limit - 1] + "…", True) if len(clean) > limit else (clean, False)


def start_preview(ctx, run, name: str, args: dict) -> dict:
    from core.services.agentic_checkpoints import _unclassified_checkpoint_restricted

    if (getattr(ctx, "role", "") != "owner" or getattr(run, "autonomous", True)
            or not isinstance(args, dict) or name not in _INPUTS or _unclassified_checkpoint_restricted()):
        return {}
    value = next((args.get(key) for key in _INPUTS[name] if isinstance(args.get(key), str)), "")
    if not value.strip():
        return {}
    if name == "web_fetch":
        value = value.partition("?")[0].partition("#")[0]
    value, cut = _clean(value, 1024)
    if value in ("[skjult]", "[udeladt]"):
        return {}
    return {"command_preview": value if name == "bash" else f"{name} {value}",
            **({"preview_truncated": True} if cut else {})}


def result_preview(name: str, result: object) -> dict:
    if not isinstance(result, dict):
        return {}
    fields = ("text", "stdout", "stderr") if name == "bash" else ("text", "content", "summary")
    values = [result[k] for k in fields if isinstance(result.get(k), str) and result[k]]
    preview = {}
    if values:
        text = values[0] if name != "bash" or result.get("text") else "\n".join(values)
        if text != "[no output]":
            preview["output_preview"], cut = _clean(text, 4096)
            if cut or result.get("truncated") is True:
                preview["preview_truncated"] = True
    code = result.get("exit_code")
    if name == "bash" and type(code) is int and -65536 <= code <= 65536:
        preview["exit_code"] = code
    return preview
