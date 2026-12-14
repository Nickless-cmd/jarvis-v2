"""Normalize provider tool schemas and preserve last-wins registration."""
from typing import Any

def _til_openai_form(td: dict[str, Any]) -> dict[str, Any]:
    """Anthropic-formet definition → OpenAI-formet. Andet passerer urørt."""
    if td.get("function"):
        return td if td.get("type") == "function" else {"type": "function", **td}
    if not td.get("name"):
        return td
    return {
        "type": "function",
        "function": {
            "name": td["name"],
            "description": td.get("description", ""),
            "parameters": td.get("input_schema") or td.get("parameters")
            or {"type": "object", "properties": {}},
        },
    }


def _ensret_tool_definitions(defs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ensrettet = [_til_openai_form(t) for t in defs]
    sidste: dict[str, int] = {}
    for i, t in enumerate(ensrettet):
        navn = (t.get("function") or {}).get("name")
        if navn:
            sidste[navn] = i
    beholdt = set(sidste.values())
    return [t for i, t in enumerate(ensrettet)
            if i in beholdt or not (t.get("function") or {}).get("name")]

