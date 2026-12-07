"""What each arm shows the model: tool schemas and system prompts. Prompt levels P0-P3 per interface."""
from __future__ import annotations

from typing import Any

from scripts.ptx_research.fixtures import Registry

BASE = ("You are the operations assistant of a small software system. Answer the user's question using the tools "
        "provided. Be concise. Report only what the tool results show.")

_PLAN_SCHEMA = {
    "type": "object", "required": ["ops"],
    "properties": {"ops": {"type": "array", "items": {
        "type": "object", "required": ["id", "tool"],
        "properties": {
            "id": {"type": "string"}, "tool": {"type": "string"}, "args": {"type": "object"},
            "after": {"type": "array", "items": {"type": "string"}, "description": "op ids that must finish first"},
            "when": {"type": "string", "description": "run only if '<op_id>.ok' or '<op_id>.failed' holds"},
            "deliver": {"type": "string", "enum": ["none", "summary", "full"],
                        "description": "what of this op's result is returned to you (summary = row count/min/max/sum)"},
        }}}},
}


def native_tools(reg: Registry) -> list[dict[str, Any]]:
    out = []
    for t in reg.tools.values():
        props = {k: {"type": "string", "description": v} for k, v in t.params.items()}
        out.append({"type": "function", "function": {
            "name": t.name, "description": t.summary,
            "parameters": {"type": "object", "properties": props, "required": list(props)}}})
    return out


def sdk_listing(reg: Registry) -> str:
    lines = [f"  /** {t.summary} */\n  {t.name}(args: {{{', '.join(f'{k}: string' for k in t.params)}}}): Promise<any>;"
             for t in reg.tools.values()]
    return "declare const tools: {\n" + "\n".join(lines) + "\n};\ndeclare function inspect(...values: any[]): void;"


def program_tool(reg: Registry) -> dict[str, Any]:
    return {"type": "function", "function": {
        "name": "run_program",
        "description": ("Run a JavaScript program (async function body) in an isolated sandbox. Inside it you can call the "
                        "tools below with `await tools.name(args)`; a failed call throws. Only what you pass to "
                        "`inspect(...)` is returned to you; everything else stays out of the conversation.\n\n" + sdk_listing(reg)),
        "parameters": {"type": "object", "required": ["code", "description"], "properties": {
            "code": {"type": "string", "description": "the program body"},
            "description": {"type": "string", "description": "one-line summary of what the program does"}}}}}


def plan_tool(reg: Registry) -> dict[str, Any]:
    names = ", ".join(reg.tools)
    return {"type": "function", "function": {
        "name": "run_plan",
        "description": ("Execute a declarative plan: a list of operations over the tools [" + names + "] with optional "
                        "dependencies (`after`), conditions (`when`) and per-operation delivery. Independent operations "
                        "run together. Returns the delivered results per operation id."),
        "parameters": _PLAN_SCHEMA}}


def tools_for(arm: str, reg: Registry) -> list[dict[str, Any]]:
    native = native_tools(reg)
    return {"A": native, "B": native, "C": [program_tool(reg)], "D": [plan_tool(reg)],
            "E": native + [program_tool(reg), plan_tool(reg)]}[arm]


_P1 = {
    "A": "Several independent lookups can be requested together in one response.",
    "C": "A program is useful when several lookups are needed or results must be filtered before you see them.",
    "D": "A plan is useful when several lookups are needed or results must be filtered before you see them.",
    "E": "Several independent lookups can be requested together; programs and plans are useful when results must be filtered.",
}
_P2 = {
    "A": "Example: to compare cost and provider health you may call central_cost and central_providers in the same response.",
    "C": ("Example program: `const [a,b] = await Promise.all([tools.central_cost({}), tools.central_providers({})]); "
          "inspect({cost: a.length, healthy: b.filter(x => x.healthy).length});`"),
    "D": ('Example plan: {"ops":[{"id":"c","tool":"central_cost","deliver":"summary"},{"id":"p","tool":"central_providers"}]}'),
    "E": ("Example: call two tools in one response; or a program such as "
          "`const r = await tools.central_cost({}); inspect(r.length);`; or a plan with independent ops."),
}
_P3 = "Batch independent calls whenever possible and prefer one round over several."


def system_prompt(arm: str, level: str) -> str:
    key = "A" if arm == "B" else arm
    extra = {"P0": "", "P1": _P1[key], "P2": _P2[key], "P3": _P3}[level]
    return (BASE + (" " + extra if extra else "")).strip()
