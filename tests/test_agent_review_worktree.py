"""Reviewer-worktree (side-4544bc4a20): en reviewer skal have builderens worktree som cwd.

Prompt-delen (stien i evidensen) er dækket i test_agent_council.py. Her dækkes runtime-delen:
CLI-backendens arbejdsrod for en læsende reviewer er builderens bevarede worktree.
"""
from __future__ import annotations

import os

import pytest

from core.services import agent_cli_backend as cli

OWNER = "u1"


def _patch(monkeypatch, *, basis, builder, wt):
    from core.runtime import db_agent_approvals as appr
    from core.runtime import db_agent_contract as c
    from core.services import agent_worktrees as wtm

    monkeypatch.setattr(appr, "get_review_basis", lambda reviewer_assignment_id: basis)
    monkeypatch.setattr(c, "get_assignment", lambda **kw: builder)
    monkeypatch.setattr(wtm, "get_for_assignment", lambda **kw: wt)


def test_reviewer_cwd_er_builderens_eksisterende_worktree(monkeypatch, tmp_path):
    wt_dir = tmp_path / "wt"
    wt_dir.mkdir()
    _patch(monkeypatch, basis={"builder_assignment_id": "asg-b"},
           builder={"assignment_id": "asg-b", "owner_user_id": OWNER},
           wt={"path": str(wt_dir), "status": "retained"})
    root, writes = cli._working_root({"tool_policy": "read-only-runtime"},
                                     {"assignment_id": "asg-r", "owner_user_id": OWNER})
    assert root == os.path.realpath(str(wt_dir))
    assert os.path.isdir(root)
    assert writes is False  # review er read-only


def test_reviewer_uden_worktree_paa_disken_falder_tilbage_til_repo_roden(monkeypatch, tmp_path):
    _patch(monkeypatch, basis={"builder_assignment_id": "asg-b"},
           builder={"assignment_id": "asg-b", "owner_user_id": OWNER},
           wt={"path": str(tmp_path / "vaek"), "status": "retained"})
    root, writes = cli._working_root({"tool_policy": "read-only-runtime"},
                                     {"assignment_id": "asg-r", "owner_user_id": OWNER})
    assert root == str(cli.PROJECT_ROOT) and writes is False


def test_assignment_uden_review_basis_beroeres_ikke(monkeypatch):
    _patch(monkeypatch, basis=None, builder=None, wt=None)
    root, _ = cli._working_root({"tool_policy": "read-only-runtime"},
                                {"assignment_id": "asg-x", "owner_user_id": OWNER})
    assert root == str(cli.PROJECT_ROOT)


def test_reviewed_worktree_fejl_vaelter_ikke_runnet(monkeypatch):
    from core.runtime import db_agent_approvals as appr

    def boom(**kw):
        raise RuntimeError("db nede")

    monkeypatch.setattr(appr, "get_review_basis", boom)
    assert cli.reviewed_worktree("asg-r", OWNER) == ""


def test_pool_reviewer_work_stien_mappes_til_builderens_worktree(monkeypatch, tmp_path):
    from core.runtime import db_agent_contract as c
    from core.services import agent_runtime_base as base

    wt_dir = tmp_path / "wt"
    wt_dir.mkdir()
    monkeypatch.setattr(c, "open_assignment_for_agent",
                        lambda agent_id: {"assignment_id": "asg-r", "owner_user_id": OWNER})
    _patch(monkeypatch, basis={"builder_assignment_id": "asg-b"},
           builder={"assignment_id": "asg-b", "owner_user_id": OWNER},
           wt=None)
    from core.services import agent_worktrees as wtm
    monkeypatch.setattr(wtm, "get_for_assignment",
                        lambda **kw: {"path": str(wt_dir), "status": "retained"}
                        if kw["assignment_id"] == "asg-b" else None)
    root = base._worktree_path_for_agent("agent-r")
    assert root == os.path.realpath(str(wt_dir))
    args = {"path": "/work/core/x.py"}
    base._map_work_root(args, root)
    assert args["path"] == root + "/core/x.py"
