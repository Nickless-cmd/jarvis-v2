"""Resten af worktree-identiteten: sikker aabning for alle native fil-vaerktoejer,
revoke linearisert IND I aabningen, fraværende scope/mandat, legacy-sti.

Isolerede fixtures (tmp_path). Sporbarhed: planen (docs/analysis/2026-12-14-integrity-reviews-plan.md)
lister kun test 01-40 som interval, ikke enkeltcases; testene her daekker planens kategorier
(trin 1-3 under «Worktree») og er IKKE en 1:1-afhakning af 40 navngivne reviewcases."""
from __future__ import annotations

import json
import os

import pytest

from core.tools import confined_open as co
from core.tools.file_tools_exec import _exec_edit_file, _exec_write_file
from core.tools.simple_tools_web import _exec_find_files, _exec_search


@pytest.fixture
def tree(tmp_path):
    root = tmp_path / "wt"
    (root / "sub").mkdir(parents=True)
    (root / "sub" / "a.txt").write_text("needle one\nplain\n")
    out = tmp_path / "outside"
    out.mkdir()
    (out / "secret.txt").write_text("needle HEMMELIGT")
    return root, out


def A(root, **kw):
    return {"_runtime_confine_root": str(root), **kw}


@pytest.fixture
def lease(monkeypatch):
    state = {"ok": True}
    import core.runtime.db_agent_lease as L
    monkeypatch.setattr(L, "scope_is_current", lambda: state["ok"])
    return state


# ── search / find_files ───────────────────────────────────────────────────
def test_search_does_not_follow_symlinks_out_of_root(tree):
    root, out = tree
    (root / "dl").symlink_to(out)
    (root / "fl").symlink_to(out / "secret.txt")
    r = _exec_search(A(root, pattern="needle", path=str(root)))
    assert r["status"] == "ok" and "HEMMELIGT" not in json.dumps(r) and "a.txt" in r["text"]


def test_search_start_path_symlink_is_refused(tree):
    root, out = tree
    (root / "dl").symlink_to(out)
    r = _exec_search(A(root, pattern="needle", path=str(root / "dl")))
    assert r["status"] == "error" and "HEMMELIGT" not in json.dumps(r)


def test_search_skips_fifo_without_blocking(tree):
    root, _ = tree
    os.mkfifo(root / "pipe")
    assert _exec_search(A(root, pattern="needle", path=str(root)))["status"] == "ok"


def test_find_files_does_not_list_through_symlinks(tree):
    root, out = tree
    (root / "dl").symlink_to(out)
    r = _exec_find_files(A(root, pattern="**/*.txt", path=str(root)))
    assert "secret.txt" not in r["text"] and "a.txt" in r["text"]
    r = _exec_find_files(A(root, pattern="*.txt", path=str(root)))
    assert "secret.txt" not in r["text"]


def test_search_and_find_outside_root_refused(tree):
    root, out = tree
    assert _exec_search(A(root, pattern="needle", path=str(out)))["code"] == "OUTSIDE_ROOT"
    assert _exec_find_files(A(root, pattern="*.txt", path=str(out)))["code"] == "OUTSIDE_ROOT"


# ── write_file / edit_file ────────────────────────────────────────────────
def test_write_file_creates_inside_and_refuses_symlink_escape(tree):
    root, out = tree
    assert _exec_write_file(A(root, path=str(root / "sub" / "n.txt"), content="x"))["status"] == "ok"
    assert (root / "sub" / "n.txt").read_text() == "x"
    (root / "ln").symlink_to(out / "secret.txt")
    r = _exec_write_file(A(root, path=str(root / "ln"), content="PWNED"))
    assert r["status"] == "error" and (out / "secret.txt").read_text() == "needle HEMMELIGT"
    (root / "dl").symlink_to(out)
    r = _exec_write_file(A(root, path=str(root / "dl" / "new.txt"), content="PWNED"))
    assert r["status"] == "error" and not (out / "new.txt").exists()


def test_write_file_outside_root_and_enc_refused(tree):
    root, out = tree
    assert _exec_write_file(A(root, path=str(out / "x.txt"), content="x"))["code"] == "OUTSIDE_ROOT"
    assert not (out / "x.txt").exists()
    assert _exec_write_file(A(root, path=str(root / "x.enc"), content="x"))["code"] == "ENCRYPTED_DENIED"


def test_edit_file_edits_inside_and_refuses_symlink_escape(tree):
    root, out = tree
    r = _exec_edit_file(A(root, path=str(root / "sub" / "a.txt"), old_text="plain", new_text="done"))
    assert r["status"] == "ok" and "done" in (root / "sub" / "a.txt").read_text()
    (root / "ln").symlink_to(out / "secret.txt")
    r = _exec_edit_file(A(root, path=str(root / "ln"), old_text="needle", new_text="X"))
    assert r["status"] == "error" and (out / "secret.txt").read_text() == "needle HEMMELIGT"


def test_edit_file_ambiguity_and_missing_text_unchanged(tree):
    root, _ = tree
    (root / "d.txt").write_text("a a")
    assert _exec_edit_file(A(root, path=str(root / "d.txt"), old_text="a", new_text="b"))["status"] == "error"
    assert _exec_edit_file(A(root, path=str(root / "d.txt"), old_text="zzz", new_text="b"))["status"] == "error"
    assert (root / "d.txt").read_text() == "a a"


def test_edit_refuses_special_file(tree):
    root, _ = tree
    os.mkfifo(root / "pipe")
    r = _exec_edit_file(A(root, path=str(root / "pipe"), old_text="a", new_text="b"))
    assert r["status"] == "error"


# ── revoke linearisering IND I aabningen ──────────────────────────────────
def test_lease_lost_before_open_reads_nothing(tree, lease):
    root, _ = tree
    lease["ok"] = False
    with pytest.raises(co.ConfinementError) as e:
        co.open_regular_file_under(str(root), str(root / "sub" / "a.txt"))
    assert e.value.code == "LEASE_LOST"


def test_lease_lost_between_open_and_delivery_closes_fd(tree, monkeypatch):
    root, _ = tree
    import core.runtime.db_agent_lease as L
    calls = {"n": 0}

    def flip():
        calls["n"] += 1
        return calls["n"] < 2           # 1. tjek ok (foer aabning), 2. (efter aabning) tabt
    monkeypatch.setattr(L, "scope_is_current", flip)
    before = set(os.listdir("/proc/self/fd"))
    with pytest.raises(co.ConfinementError) as e:
        co.open_regular_file_under(str(root), str(root / "sub" / "a.txt"))
    assert e.value.code == "LEASE_LOST" and calls["n"] == 2
    assert set(os.listdir("/proc/self/fd")) <= before | {str(x) for x in range(0)}  # ingen laekket fd


def test_lease_lost_blocks_write_without_touching_file(tree, lease):
    root, _ = tree
    lease["ok"] = False
    r = _exec_write_file(A(root, path=str(root / "sub" / "a.txt"), content="OVERSKREVET"))
    assert r["code"] == "LEASE_LOST" and "needle" in (root / "sub" / "a.txt").read_text()
    r = _exec_edit_file(A(root, path=str(root / "sub" / "a.txt"), old_text="plain", new_text="X"))
    assert r["code"] == "LEASE_LOST" and "plain" in (root / "sub" / "a.txt").read_text()


def test_lease_lost_during_search_walk_stops_and_discloses_nothing(tree, monkeypatch):
    root, _ = tree
    (root / "sub" / "b.txt").write_text("needle two")
    import core.runtime.db_agent_lease as L
    n = {"c": 0}

    def flip():
        n["c"] += 1
        return n["c"] < 4
    monkeypatch.setattr(L, "scope_is_current", flip)
    r = _exec_search(A(root, pattern="needle", path=str(root)))
    assert r["status"] == "error" and r["code"] == "LEASE_LOST" and "needle" not in json.dumps(r)


def test_legacy_without_scope_is_unaffected(tree):
    root, _ = tree
    fd = co.open_regular_file_under(str(root), str(root / "sub" / "a.txt"))
    os.close(fd)


def test_unsupported_platform_fails_closed_for_write_and_walk(tree, monkeypatch):
    root, _ = tree
    monkeypatch.setattr(co, "_supported", lambda: False)
    assert _exec_write_file(A(root, path=str(root / "n"), content="x"))["code"] == "SAFE_OPEN_UNSUPPORTED"
    assert _exec_search(A(root, pattern="needle", path=str(root)))["code"] == "SAFE_OPEN_UNSUPPORTED"
    assert not (root / "n").exists()


# ── dispatcher + gate: scope, mandat, legacy ──────────────────────────────
def _tc(name, **a):
    return {"id": "c1", "function": {"name": name, "arguments": json.dumps(a)}}


@pytest.mark.parametrize("tool", ["find_files", "search", "write_file", "edit_file", "read_file"])
def test_scoped_dispatch_stamps_confine_root_for_every_native_file_tool(tool, isolated_runtime, monkeypatch, tmp_path):
    from core.runtime import db_agent_lease
    from core.runtime import db_agent_contract as c
    from core.runtime.db_agent_runtime import create_agent_registry_entry
    from core.services import agent_runtime_base, agent_worktrees
    import core.tools.simple_tools as simple_tools
    create_agent_registry_entry(agent_id="a1", role="executor", goal="g")
    c.bind_agent_owner(agent_id="a1", owner_user_id="o", owner_session_id="s")
    acc = c.accept_assignment(agent_id="a1", owner_user_id="o", origin_session_id="s", goal="g",
                              parent_agent_id="jarvis", parent_run_id="pr")
    path = str(tmp_path / "tree")
    monkeypatch.setattr(db_agent_lease, "current_assignment_id", lambda: acc["assignment_id"])
    monkeypatch.setattr(db_agent_lease, "scope_is_current", lambda: True)
    monkeypatch.setattr(agent_worktrees, "get_for_assignment", lambda **kw: {
        "assignment_id": acc["assignment_id"], "owner_user_id": "o", "agent_id": "a1",
        "status": "active", "path": path})
    seen = []
    monkeypatch.setattr(simple_tools, "execute_tool", lambda n, a: seen.append(a) or {"status": "ok"})
    agent_runtime_base._execute_agent_tool_call(
        _tc(tool, path="/work/x", pattern="p", content="c", old_text="o", new_text="n",
            _runtime_confine_root="/"), agent_id="a1")
    assert seen[0]["_runtime_confine_root"] == path


def test_bound_agent_without_lease_scope_cannot_use_work_alias(isolated_runtime, monkeypatch):
    from core.runtime import db_agent_contract as c
    from core.runtime.db_agent_runtime import create_agent_registry_entry
    from core.services import agent_runtime_base
    import core.tools.simple_tools as simple_tools
    create_agent_registry_entry(agent_id="b1", role="executor", goal="g")
    c.bind_agent_owner(agent_id="b1", owner_user_id="o", owner_session_id="s")
    monkeypatch.setattr(agent_runtime_base, "_worktree_path_for_agent", lambda _: "/some/other/tree")
    calls = []
    monkeypatch.setattr(simple_tools, "execute_tool", lambda n, a: calls.append(a) or {"status": "ok"})
    r = json.loads(agent_runtime_base._execute_agent_tool_call(_tc("read_file", path="/work/a"), agent_id="b1"))
    assert r["code"] == "INVALID_SCOPE" and calls == []


def test_legacy_agent_work_alias_behaviour_unchanged(isolated_runtime, monkeypatch):
    from core.runtime.db_agent_runtime import create_agent_registry_entry
    from core.services import agent_runtime_base
    import core.tools.simple_tools as simple_tools
    create_agent_registry_entry(agent_id="l1", role="executor", goal="g")
    monkeypatch.setattr(agent_runtime_base, "_worktree_path_for_agent", lambda _: "/legacy/tree")
    calls = []
    monkeypatch.setattr(simple_tools, "execute_tool", lambda n, a: calls.append(a) or {"status": "ok"})
    agent_runtime_base._execute_agent_tool_call(_tc("read_file", path="/work/a"), agent_id="l1")
    assert calls[0]["path"] == "/legacy/tree/a" and "_runtime_confine_root" not in calls[0]


@pytest.mark.parametrize("tool", ["write_file", "edit_file"])
def test_fenced_worker_without_mandate_cannot_write_files(tool, isolated_runtime, monkeypatch):
    from core.runtime import db_agent_contract as c, db_agent_lease
    from core.runtime.db_agent_runtime import create_agent_registry_entry, get_agent_registry_entry
    from core.services import agent_approval_gate as G
    create_agent_registry_entry(agent_id="m1", role="executor", goal="g")
    c.bind_agent_owner(agent_id="m1", owner_user_id="o", owner_session_id="s")
    acc = c.accept_assignment(agent_id="m1", owner_user_id="o", origin_session_id="s", goal="g",
                              parent_agent_id="jarvis", parent_run_id="pr")
    monkeypatch.setattr(db_agent_lease, "current_lease",
                        lambda: {"assignment_id": acc["assignment_id"], "current": True})
    out = G.gate(agent=get_agent_registry_entry("m1"), run_id=acc["run_id"],
                 tc=_tc(tool, path="/work/a", content="x", old_text="a", new_text="b"))
    assert json.loads(out)["code"] == "MANDATE_DENIED"
