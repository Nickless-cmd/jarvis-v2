"""Transitiv nåelighed i dark-edge-kriteriet (system_cartographer).

Positiv kontrol: ét kendt modul uden vej -> præcis én ny `unreachable`; tilføj en vej -> lukkes.
Negativ kontrol: identisk input to gange -> identisk output.
Graf-test: ops-registryets moduler er IKKE unreachable.
"""
from __future__ import annotations

import ast
import copy
from pathlib import Path

import pytest

from core.services import dark_edge_reachability as dr
from core.services import system_cartographer as sc

P = "core.services."


def _svc(name: str) -> dict:
    return {"id": name, "path": f"core/services/{name}.py", "kind": "service",
            "surface_count": 0, "publishes_count": 1, "uses": {"db": True}}


BASE_GRAPH = {P + "root": {P + "a"}, P + "a": {P + "b"}, P + "b": set()}
BASE_SERVICES = [_svc("a"), _svc("b")]


def _dark(services, graph, roots, **kw):
    cl: dict = {}
    reached = dr.classify_reachability(graph, roots, **kw)
    edges = sc._dark_edges(services, reached=reached, classes=cl)
    return edges, cl


def test_positiv_kontrol_et_modul_uden_vej_giver_praecis_en_ny_unreachable() -> None:
    roots = {P + "root"}
    _, before = _dark(BASE_SERVICES, BASE_GRAPH, roots)
    assert before[dr.CLASS_UNREACHABLE] == []
    assert before[dr.CLASS_INDIRECT] == ["a", "b"]

    graph = {**BASE_GRAPH, P + "orphan": set()}
    edges, after = _dark(BASE_SERVICES + [_svc("orphan")], graph, roots)
    assert after[dr.CLASS_UNREACHABLE] == ["orphan"]  # præcis én ny
    assert [e["service"] for e in edges] == ["orphan"]

    # tilføj en vej -> lukkes
    graph[P + "b"] = {P + "orphan"}
    edges, closed = _dark(BASE_SERVICES + [_svc("orphan")], graph, roots)
    assert closed[dr.CLASS_UNREACHABLE] == []
    assert edges == []
    assert "orphan" in closed[dr.CLASS_INDIRECT]


def test_positiv_kontrol_event_vej_lukker_ogsaa() -> None:
    roots = {P + "root"}
    graph = {**BASE_GRAPH, P + "pub": set()}
    svcs = BASE_SERVICES + [_svc("pub")]
    _, c = _dark(svcs, graph, roots)
    assert c[dr.CLASS_UNREACHABLE] == ["pub"]
    _, c = _dark(svcs, graph, roots, event_publishers={P + "pub": {"x.y"}},
                 event_readers={P + "b": {"x.y"}})
    assert c[dr.CLASS_UNREACHABLE] == []


def test_negativ_kontrol_deterministisk_og_ren() -> None:
    graph = {**BASE_GRAPH, P + "orphan": set()}
    svcs = BASE_SERVICES + [_svc("orphan")]
    snap = (copy.deepcopy(graph), copy.deepcopy(svcs))
    r1 = _dark(svcs, graph, {P + "root"})
    r2 = _dark(svcs, graph, {P + "root"})
    assert r1 == r2
    assert (graph, svcs) == snap  # inputs urørte


def test_overfladeklassen_er_ikke_i_unreachable() -> None:
    """Service med lokal surface er ikke kandidat (no-local-surface kræver ingen surface)."""
    s = _svc("orphan"); s["surface_count"] = 1
    _, c = _dark([s], {P + "orphan": set()}, set())
    assert c[dr.CLASS_NO_SURFACE] == []


def test_signalnavn_uaendret() -> None:
    src = Path(sc.__file__).read_text(encoding="utf-8")
    assert '"nerve": "cartographer_dark_edges"' in src
    assert 'flags.append(("cartographer_dark_edges"' in src


@pytest.fixture(scope="module")
def repo():
    root = Path(sc.__file__).resolve().parents[2]
    files = sc._service_files()
    services = [sc._service_node(p, t) for p, t in files.items()]
    reach = dr.build_repo_reachability(root)
    cl: dict = {}
    sc._dark_edges(services, reached=reach["reached"], classes=cl)
    return root, reach, cl


def test_ops_moduler_er_ikke_unreachable(repo) -> None:
    root, reach, cl = repo
    tree = ast.parse((root / "core/services/nexus_operations.py").read_text(encoding="utf-8"))
    ops = {m for m in reach["graph"][dr.OPS_REGISTRY_MODULE] if m.startswith(P)}
    ops |= dr.ops_service_modules(tree, set(reach["graph"]))
    assert len(ops) >= 13, ops
    dark = {P + n for n in cl[dr.CLASS_UNREACHABLE]}
    assert not (ops & dark), ops & dark
    assert ops <= reach["reached"]


def test_repo_tre_klasser_er_konsistente(repo) -> None:
    _, _, cl = repo
    assert set(cl[dr.CLASS_NO_SURFACE]) == set(cl[dr.CLASS_INDIRECT]) | set(cl[dr.CLASS_UNREACHABLE])
    assert not set(cl[dr.CLASS_INDIRECT]) & set(cl[dr.CLASS_UNREACHABLE])
