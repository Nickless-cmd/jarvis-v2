"""Kildevagt: fingeraftryk af alt der ligger på Code-scope-stien.

Chat Mode B+ må kun ændre Chat-projektioner. Her hashes (AST-normaliseret, så
kommentarer/formatering ikke tæller, men adfærd gør) de steder hvor Code og Chat
deler fil: Code-grenene i scope-funktioner, Code-værktøjssættene og de rene
Code-moduler.
"""
from __future__ import annotations

import ast
import hashlib
import importlib
import inspect
import textwrap

# (modul, funktion) hvor Code-grenen er en `if/elif scope == "code"`.
CODE_BRANCH_TARGETS: list[tuple[str, str]] = [
    ("core.tools.tool_scoping", "allowed_tool_names"),
    ("core.services.prompt_sections.chat_mode", "_visible_mode_orientation_instruction"),
    ("core.services.prompt_sections.chat_mode", "_scope_stable_blocks"),
    ("core.services.prompt_sections.visible_capability_truth", "_visible_capability_truth_instruction"),
    ("core.services.prompt_sections.visible_capability_truth", "_visible_capability_id_summary"),
]
# Moduler der KUN hører til Code (hele filen hashes).
CODE_ONLY_MODULES = [
    "core.services.prompt_sections.code_mode",
    "core.services.prompt_sections.agent_orchestration",
    "core.tools.genstart_vagt",
]
CODE_TOOL_SETS = [
    "CODE_MODE_TOOLS_BASE", "CODE_MODE_OWNER_EXTRA", "COMPUTER_USE_TOOLS",
    "LOCAL_EXEC_ONLY_TOOLS",
]


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _is_code_test(node: ast.expr) -> bool:
    src = ast.unparse(node).replace("'", '"')
    return 'scope == "code"' in src


def code_branch_fingerprint(module: str, func: str) -> str:
    mod = importlib.import_module(module)
    source = textwrap.dedent(inspect.getsource(getattr(mod, func)))
    tree = ast.parse(source)
    bodies: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.If) and _is_code_test(node.test):
            bodies.append("\n".join(ast.unparse(stmt) for stmt in node.body))
    if not bodies:
        raise AssertionError(f"{module}.{func}: ingen Code-gren fundet — vagten er blind")
    return _sha("\n--\n".join(bodies))


def module_fingerprint(module: str) -> str:
    mod = importlib.import_module(module)
    return _sha(ast.unparse(ast.parse(inspect.getsource(mod))))


def tool_set_fingerprint(name: str) -> str:
    mod = importlib.import_module("core.tools.tool_scoping")
    return _sha("\n".join(sorted(getattr(mod, name))))


def compute_all() -> dict[str, str]:
    out: dict[str, str] = {}
    for module, func in CODE_BRANCH_TARGETS:
        out[f"branch:{module}.{func}"] = code_branch_fingerprint(module, func)
    for module in CODE_ONLY_MODULES:
        out[f"module:{module}"] = module_fingerprint(module)
    for name in CODE_TOOL_SETS:
        out[f"toolset:{name}"] = tool_set_fingerprint(name)
    return out
