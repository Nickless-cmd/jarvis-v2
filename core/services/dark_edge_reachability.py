"""Transitiv nåelighed til cartographer-dark-edge-kriteriet.

Før målte `_dark_edges` hvad funktioner HEDDER (`def *_surface(`). Nu måles hvad der
kan NÅS: et modul er nåeligt hvis en rod når det via import (transitivt).

Rødder (de faktiske indgange):
  * ops-registry: `core/services/nexus_operations.py` (alt det importerer — også lazy i
    `load=` — samt moduler nævnt i `service="modul.funktion"`)
  * apps/api-filer med `@mcp.tool` / `@mcp.resource` / `@router.get|post|…`
  * daemon-`_REGISTRY` (`"module": "core.services.x"` i daemon_manager)
  * event-kinds: et modul der publicerer en kind en nåelig fil læser som literal

Ren funktion `classify_reachability` (ingen IO) + tynd IO-skal `build_repo_reachability`.
"""
from __future__ import annotations

import ast
import logging
from pathlib import Path
from typing import Any, Iterable, Mapping

logger = logging.getLogger(__name__)

SERVICES_PKG = "core.services"
OPS_REGISTRY_MODULE = "core.services.nexus_operations"
DAEMON_REGISTRY_MODULE = "core.services.daemon_manager"

# Applikationens indgang er en rod. Målt 3/12-2026: `app.py` har nul
# route-dekoratorer — den er uvicorn-målet (`apps.api.jarvis_api.app:app`), ikke en
# route — så den blev aldrig rod, og de syv moduler den importerer ved opstart blev
# fejlagtigt klassificeret som `unreachable`. Alt indgangen importerer kører.
ENTRY_POINT_MODULES = ("apps.api.jarvis_api.app",)
_ROUTE_BASES = {"mcp", "router"}
_ROUTE_ATTRS = {"tool", "resource", "get", "post", "put", "delete", "patch", "websocket"}

CLASS_NO_SURFACE = "no-local-surface"
CLASS_INDIRECT = "reachable-indirect"
CLASS_UNREACHABLE = "unreachable"


def _module_name(path: Path, repo_root: Path) -> str:
    parts = list(path.relative_to(repo_root).with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def parse_imports(tree: ast.AST, module: str, known: set[str], *, is_package: bool = False) -> set[str]:
    """Alle kendte moduler et AST importerer (også lazy imports inde i funktioner og
    `core.services.x`-strenge til importlib)."""
    out: set[str] = set()

    def add(name: str) -> bool:
        if name in known:
            out.add(name)
            return True
        return False

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                add(a.name)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                pkg = module.split(".") if is_package else module.split(".")[:-1]
                pkg = pkg[: len(pkg) - (node.level - 1)] if node.level > 1 else pkg
                base = ".".join(pkg + ([base] if base else []))
            for a in node.names:
                if not add(f"{base}.{a.name}"):
                    add(base)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            v = node.value
            if v.startswith(SERVICES_PKG + "."):
                # "core.services.x" eller "core.services.x.func" / "x.AREAS[..]"
                head = ".".join(v.split(".")[:3]).split("[")[0]
                add(head)
    return out


def has_route_decorator(tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for dec in node.decorator_list:
                target = dec.func if isinstance(dec, ast.Call) else dec
                if (
                    isinstance(target, ast.Attribute)
                    and isinstance(target.value, ast.Name)
                    and target.value.id in _ROUTE_BASES
                    and target.attr in _ROUTE_ATTRS
                ):
                    return True
    return False


def ops_service_modules(tree: ast.AST, known: set[str]) -> set[str]:
    """Moduler nævnt i `service="modul.funktion"` (ops-registry)."""
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.keyword) and node.arg == "service":
            for c in ast.walk(node.value):
                if isinstance(c, ast.Constant) and isinstance(c.value, str):
                    cand = f"{SERVICES_PKG}.{c.value.split('.')[0].split('[')[0]}"
                    if cand in known:
                        out.add(cand)
    return out


def daemon_registry_modules(tree: ast.AST, known: set[str]) -> set[str]:
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Dict):
            for k, v in zip(node.keys, node.values):
                if (
                    isinstance(k, ast.Constant) and k.value == "module"
                    and isinstance(v, ast.Constant) and isinstance(v.value, str)
                    and v.value in known
                ):
                    out.add(v.value)
    return out


def classify_reachability(
    graph: Mapping[str, Iterable[str]],
    roots: Iterable[str],
    *,
    event_publishers: Mapping[str, Iterable[str]] | None = None,
    event_readers: Mapping[str, Iterable[str]] | None = None,
) -> set[str]:
    """Ren funktion: mængden af moduler nåelige fra `roots` via `graph` (modul→importerede).

    `event_publishers` = modul→kinds det publicerer; `event_readers` = modul→kinds det
    læser. Publisher af en kind som et NÅELIGT andet modul læser, er selv nåelig
    (itereres til fixpunkt). Deterministisk: afhænger kun af input."""
    reached: set[str] = set()
    stack = sorted(r for r in roots)
    pubs = {m: set(k) for m, k in (event_publishers or {}).items()}
    reads = {m: set(k) for m, k in (event_readers or {}).items()}
    while True:
        while stack:
            m = stack.pop()
            if m in reached:
                continue
            reached.add(m)
            stack.extend(sorted(set(graph.get(m, ())) - reached))
        read_kinds: set[str] = set()
        for m in reached:
            read_kinds |= reads.get(m, set())
        new = sorted(m for m, ks in pubs.items() if m not in reached and ks & read_kinds)
        if not new:
            break
        stack.extend(new)
    return reached


def classify_dark_candidates(
    candidates: Iterable[str], reached: set[str], *, pkg: str = SERVICES_PKG,
) -> dict[str, Any]:
    """Del kandidater (ingen lokal surface + indflydelse) i de tre klasser.
    `unreachable` er den eneste mørke."""
    cands = sorted(set(candidates))
    indirect = [c for c in cands if f"{pkg}.{c}" in reached]
    unreachable = [c for c in cands if f"{pkg}.{c}" not in reached]
    return {
        CLASS_NO_SURFACE: cands,
        CLASS_INDIRECT: indirect,
        CLASS_UNREACHABLE: unreachable,
    }


def build_repo_reachability(repo_root: Path) -> dict[str, Any]:
    """IO-skal: parse repoet, find rødder, returnér {'reached': set, 'roots': set}."""
    files: dict[str, tuple[Path, bool]] = {}
    for sub in ("core", "apps"):
        base = repo_root / sub
        if not base.is_dir():
            continue
        for p in sorted(base.rglob("*.py")):
            if "__pycache__" in p.parts:
                continue
            files[_module_name(p, repo_root)] = (p, p.name == "__init__.py")
    known = set(files)
    graph: dict[str, set[str]] = {}
    roots: set[str] = set()
    texts: dict[str, str] = {}
    trees: dict[str, ast.AST] = {}
    for mod, (path, is_pkg) in files.items():
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError as exc:
            logger.warning("dark_edge_reachability: kunne ikke laese %s: %s", path, exc)
            continue
        try:
            tree = ast.parse(text)
        except SyntaxError as exc:
            logger.warning("dark_edge_reachability: kunne ikke parse %s: %s", path, exc)
            continue
        texts[mod] = text
        trees[mod] = tree
        graph[mod] = parse_imports(tree, mod, known, is_package=is_pkg) - {mod}
        if mod.startswith("apps.") and has_route_decorator(tree):
            roots.add(mod)
    roots |= {m for m in ENTRY_POINT_MODULES if m in trees}
    if OPS_REGISTRY_MODULE in trees:
        roots.add(OPS_REGISTRY_MODULE)
        roots |= ops_service_modules(trees[OPS_REGISTRY_MODULE], known)
    if DAEMON_REGISTRY_MODULE in trees:
        roots |= daemon_registry_modules(trees[DAEMON_REGISTRY_MODULE], known)

    import re
    pub_re = re.compile(r"(?:event_bus\.publish|emit)\(\s*f?[\"']([^\"']+)[\"']")
    pubs = {m: set(pub_re.findall(t)) for m, t in texts.items() if m.startswith(SERVICES_PKG + ".")}
    pubs = {m: k for m, k in pubs.items() if k}
    all_kinds = {k for ks in pubs.values() for k in ks}
    lit_re = re.compile(r"[\"']([A-Za-z0-9_.\-]+)[\"']")
    reads: dict[str, set[str]] = {}
    for m, t in texts.items():
        own: dict[str, int] = {}
        for k in pub_re.findall(t):
            own[k] = own.get(k, 0) + 1
        counts: dict[str, int] = {}
        for lit in lit_re.findall(t):
            if lit in all_kinds:
                counts[lit] = counts.get(lit, 0) + 1
        # literal uden for egne publish-kald = læsning
        found = {k for k, n in counts.items() if n > own.get(k, 0)}
        if found:
            reads[m] = found
    reached = classify_reachability(graph, roots, event_publishers=pubs, event_readers=reads)
    return {"reached": reached, "roots": roots, "graph": graph}
