"""S3-lite surfaces K0-K7 built from the committed snapshots of Jarvis' real model-facing surface."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

SURF = Path(__file__).resolve().parents[2] / "docs" / "research" / "programmatic-tool-execution" / "surface"
BASE = ("You are the operations assistant of a small software system. Answer the user's question using the tools "
        "provided. Be concise. Report only what the tool results show.")
CORE6 = ("git_status", "git_log", "list_side_tasks", "inbox", "find_files", "read_file")
DISCOVERY_CORE = ("tool_search", "web_search", "remember_this", "recall", "todo_list", "get_weather")


def defs(scope: str) -> list[dict[str, Any]]:
    return json.loads((SURF / f"defs_{scope}.json").read_text(encoding="utf-8"))


def orientation(scope: str) -> str:
    return (SURF / f"orientation_{scope}.txt").read_text(encoding="utf-8")


def _name(t: dict) -> str:
    return t["function"]["name"]


def first_sentence(text: str, limit: int = 100) -> str:
    one = re.split(r"(?<=[.!?])\s", (text or "").strip().replace("\n", " "), maxsplit=1)[0]
    return one[:limit].rstrip()


def compact(tools: list[dict]) -> list[dict]:
    out = []
    for t in tools:
        f = dict(t["function"])
        f["description"] = first_sentence(f.get("description", ""))
        out.append({"type": "function", "function": f})
    return out


_TS = {"string": "string", "integer": "number", "number": "number", "boolean": "boolean", "array": "any[]", "object": "object"}


def _ts_type(spec: Any) -> str:
    ty = (spec or {}).get("type")
    if isinstance(ty, list):                       # e.g. ["string", "null"]
        return " | ".join(_TS.get(x, "any") if x != "null" else "null" for x in ty) or "any"
    return _TS.get(ty, "any")


def ts_decl(t: dict) -> str:
    f = t["function"]
    props = (f.get("parameters") or {}).get("properties") or {}
    req = set((f.get("parameters") or {}).get("required") or [])
    args = ", ".join(f"{k}{'' if k in req else '?'}: {_ts_type(v)}" for k, v in props.items()
                     if k != "runde_etiket")
    return f"  /** {first_sentence(f.get('description', ''), 120)} */\n  {f['name']}(args: {{{args}}}): Promise<any>;"


def sdk(tools: list[dict]) -> str:
    return "declare const tools: {\n" + "\n".join(ts_decl(t) for t in tools) + "\n};\ndeclare function inspect(...values: any[]): void;"


def run_program_tool(tools: list[dict]) -> dict[str, Any]:
    return {"type": "function", "function": {
        "name": "run_program",
        "description": ("Run a JavaScript program (async function body) in an isolated sandbox. Call tools with "
                        "`await tools.name(args)`; a failed call throws. Only what you pass to `inspect(...)` is returned "
                        "to you; everything else stays out of the conversation.\n\n" + sdk(tools)),
        "parameters": {"type": "object", "required": ["code", "description"], "properties": {
            "code": {"type": "string"}, "description": {"type": "string"}}}}}


def tool_search_tool() -> dict[str, Any]:
    return {"type": "function", "function": {
        "name": "tool_search",
        "description": ("Search the tool catalog by keywords and activate the matching tools. Returns their definitions; "
                        "activated tools can be called in your next response."),
        "parameters": {"type": "object", "required": ["query"], "properties": {"query": {"type": "string"}}}}}


def search_catalog(query: str, catalog: list[dict], k: int = 6) -> list[dict]:
    words = [w for w in re.findall(r"[a-z0-9_]+", query.lower()) if len(w) > 2]
    scored = []
    for t in catalog:
        hay = (_name(t) + " " + t["function"].get("description", "")[:300]).lower()
        s = sum(2 if w in _name(t) else 1 for w in words if w in hay)
        if s:
            scored.append((s, _name(t), t))
    scored.sort(key=lambda x: (-x[0], x[1]))
    return [t for _, _, t in scored[:k]]


def surface(kid: str) -> dict[str, Any]:
    """{tools, system, catalog, scope}. For K5 `tools` is only the INITIAL set."""
    chat, code = defs("chat"), defs("code")
    by_chat = {_name(t): t for t in chat}
    ori_chat = orientation("chat")
    if kid == "K0":
        return {"tools": [by_chat[n] for n in CORE6], "system": BASE, "catalog": chat, "scope": "chat"}
    if kid == "K1":
        return {"tools": chat, "system": BASE, "catalog": chat, "scope": "chat"}
    if kid == "K2":
        return {"tools": chat, "system": BASE + "\n\n" + ori_chat, "catalog": chat, "scope": "chat"}
    if kid == "K3":
        return {"tools": compact(chat), "system": BASE + "\n\n" + ori_chat, "catalog": chat, "scope": "chat"}
    if kid == "K4":
        return {"tools": code, "system": BASE + "\n\n" + orientation("code"), "catalog": code, "scope": "code"}
    if kid == "K5":
        core = [tool_search_tool()] + [by_chat[n] for n in DISCOVERY_CORE[1:]]
        return {"tools": core, "system": BASE + "\n\n" + ori_chat, "catalog": chat, "scope": "chat"}
    if kid == "K6":
        return {"tools": [run_program_tool(chat)], "system": BASE + "\n\n" + ori_chat, "catalog": chat, "scope": "chat"}
    if kid == "K7":
        return {"tools": chat + [run_program_tool(chat)], "system": BASE + "\n\n" + ori_chat, "catalog": chat, "scope": "chat"}
    raise KeyError(kid)
