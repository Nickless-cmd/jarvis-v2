from unittest.mock import patch

from scripts.block_unattributed_ref_rewrite import main


ZERO = "0" * 40


def test_reference_transaction_rejects_non_fast_forward(capsys):
    update = "old new refs/heads/main\n"
    with patch("scripts.block_unattributed_ref_rewrite._authorize_protected_update", return_value=True), patch(
        "scripts.block_unattributed_ref_rewrite._is_ancestor", return_value=False
    ):
        assert main(["prepared"], input_text=update) == 1

    assert "non-fast-forward branch rewrite" in capsys.readouterr().err


def test_reference_transaction_allows_fast_forward():
    update = "old new refs/heads/main\n"
    with patch("scripts.block_unattributed_ref_rewrite._authorize_protected_update", return_value=True), patch(
        "scripts.block_unattributed_ref_rewrite._is_ancestor", return_value=True
    ):
        assert main(["prepared"], input_text=update) == 0


def test_reference_transaction_allows_create_delete_and_non_branch_refs():
    updates = (
        f"{ZERO} new refs/heads/new\n"
        f"old {ZERO} refs/heads/old\n"
        "old new refs/remotes/origin/main\n"
    )
    with patch(
        "scripts.block_unattributed_ref_rewrite._is_ancestor"
    ) as ancestor:
        assert main(["prepared"], input_text=updates) == 0
    ancestor.assert_not_called()


def test_attributed_amend_escape_is_explicit(monkeypatch, capsys):
    """Escapen tillader en ikke-fast-forward — og siger det højt.

    Målt 19/12-2026: kandidatgrenen tilføjede en log-linje for den tilladte
    rewrite, så `_is_ancestor` nu kaldes én gang for at afgøre om der ER en
    rewrite. Testen krævede at den aldrig blev kaldt.
    """
    monkeypatch.setenv("JARVIS_ATTRIBUTED_REWRITE", "1")
    with patch("scripts.block_unattributed_ref_rewrite._authorize_protected_update", return_value=True), patch(
        "scripts.block_unattributed_ref_rewrite._is_ancestor", return_value=False
    ):
        assert main(
            ["prepared"], input_text="old new refs/heads/main\n"
        ) == 0
    assert "attributed rewrite permitted" in capsys.readouterr().err


def test_unregistered_integration_is_rejected_even_with_rewrite_escape(monkeypatch, capsys):
    monkeypatch.setenv("JARVIS_ATTRIBUTED_REWRITE", "1")
    with patch(
        "scripts.block_unattributed_ref_rewrite._authorize_protected_update",
        return_value=False,
    ):
        assert main(["prepared"], input_text="old new refs/heads/main\n") == 1
    assert "authorization" in capsys.readouterr().err


def test_registered_integration_is_allowed():
    with patch(
        "scripts.block_unattributed_ref_rewrite._authorize_protected_update",
        return_value=True,
    ), patch("scripts.block_unattributed_ref_rewrite._is_ancestor", return_value=True):
        assert main(["prepared"], input_text="old new refs/heads/main\n") == 0


def test_gate_requires_a_record_for_integration_before_remote_fallback():
    from scripts.block_unattributed_ref_rewrite import _authorize_protected_update

    with patch(
        "scripts.block_unattributed_ref_rewrite._commits_entering", return_value=("integration",)
    ), patch(
        "scripts.block_unattributed_ref_rewrite._is_integration_commit", return_value=True
    ), patch(
        "scripts.block_unattributed_ref_rewrite._integration_is_authorized", return_value=False
    ), patch(
        "scripts.block_unattributed_ref_rewrite._is_on_live_origin_main", return_value=True
    ):
        assert not _authorize_protected_update("old", "new", "refs/heads/main")


def test_gate_allows_ordinary_attributed_development_without_integration_approval():
    from scripts.block_unattributed_ref_rewrite import _authorize_protected_update

    with patch(
        "scripts.block_unattributed_ref_rewrite._commits_entering", return_value=("ordinary",)
    ), patch(
        "scripts.block_unattributed_ref_rewrite._is_integration_commit", return_value=False
    ), patch(
        "scripts.block_unattributed_ref_rewrite._is_agent_branch_merge", return_value=False
    ), patch(
        "scripts.block_unattributed_ref_rewrite._agent_branches_containing", return_value=()
    ), patch(
        "scripts.block_unattributed_ref_rewrite._commit_is_validly_attributed", return_value=True
    ):
        assert _authorize_protected_update("old", "new", "refs/heads/main")


def test_gate_allows_live_origin_sync_but_does_not_call_it_authorization():
    from scripts.block_unattributed_ref_rewrite import _authorize_protected_update

    with patch(
        "scripts.block_unattributed_ref_rewrite._commits_entering", return_value=("remote",)
    ), patch(
        "scripts.block_unattributed_ref_rewrite._is_integration_commit", return_value=False
    ), patch(
        "scripts.block_unattributed_ref_rewrite._is_agent_branch_merge", return_value=False
    ), patch(
        "scripts.block_unattributed_ref_rewrite._agent_branches_containing", return_value=()
    ), patch(
        "scripts.block_unattributed_ref_rewrite._commit_is_validly_attributed", return_value=False
    ), patch(
        "scripts.block_unattributed_ref_rewrite._is_on_live_origin_main", return_value=True
    ):
        assert _authorize_protected_update("old", "new", "refs/heads/main")


def test_agent_branch_work_without_integration_commit_is_rejected(capsys):
    """Fast-forward of an agent branch: attributed, but no integration commit.

    Attribution is not authorization.  Measured 3/12-2026: an agent branch
    merged into main with an ordinary subject passed as ordinary work.
    """
    from scripts.block_unattributed_ref_rewrite import _authorize_protected_update

    with patch(
        "scripts.block_unattributed_ref_rewrite._commits_entering", return_value=("agentwork",)
    ), patch(
        "scripts.block_unattributed_ref_rewrite._is_integration_commit", return_value=False
    ), patch(
        "scripts.block_unattributed_ref_rewrite._is_agent_branch_merge", return_value=False
    ), patch(
        "scripts.block_unattributed_ref_rewrite._agent_branches_containing",
        return_value=("refs/heads/agent/asg-test",),
    ), patch(
        "scripts.block_unattributed_ref_rewrite._commit_is_validly_attributed", return_value=True
    ):
        assert not _authorize_protected_update("old", "new", "refs/heads/main")
    assert "agent branch" in capsys.readouterr().err


def test_agent_branch_merge_is_treated_as_integration(capsys):
    """A merge whose second parent is agent work needs a record, period."""
    from scripts.block_unattributed_ref_rewrite import _authorize_protected_update

    with patch(
        "scripts.block_unattributed_ref_rewrite._commits_entering", return_value=("merged",)
    ), patch(
        "scripts.block_unattributed_ref_rewrite._is_integration_commit", return_value=False
    ), patch(
        "scripts.block_unattributed_ref_rewrite._is_agent_branch_merge", return_value=True
    ), patch(
        "scripts.block_unattributed_ref_rewrite._integration_is_authorized", return_value=False
    ), patch(
        "scripts.block_unattributed_ref_rewrite._commit_is_validly_attributed", return_value=True
    ):
        assert not _authorize_protected_update("old", "new", "refs/heads/main")
    assert "no approval record" in capsys.readouterr().err


def test_deleting_an_agent_branch_with_unintegrated_work_is_refused(capsys):
    """The branch is the anchor - it cannot be removed while it holds work main lacks."""
    with patch(
        "scripts.block_unattributed_ref_rewrite._agent_branch_deletion_carries_unintegrated_work",
        return_value=True,
    ):
        code = main(
            ["prepared"], input_text=f"{'a' * 40} {'0' * 40} refs/heads/agent/asg-x\n"
        )
    assert code == 1
    assert "not on refs/heads/main" in capsys.readouterr().err


def test_deleting_an_integrated_agent_branch_is_allowed():
    """Retention keeps working: a branch whose tip is already in main is disposable."""
    with patch(
        "scripts.block_unattributed_ref_rewrite._agent_branch_deletion_carries_unintegrated_work",
        return_value=False,
    ):
        code = main(
            ["prepared"], input_text=f"{'a' * 40} {'0' * 40} refs/heads/agent/asg-x\n"
        )
    assert code == 0


def test_second_parent_may_sit_on_an_older_base_than_the_ref(monkeypatch):
    """Agentens egen commit er bygget paa worktree-basen, ikke paa target.

    Maalt 30/11-2026: merge-committens foerste foraelder er den godkendte base,
    men anden-foraelderen (agent-committen) er bygget paa en aeldre main. Hooken
    kraevede at den gamle ref var forfader til den godkendte base - den omvendte
    retning - og afviste derfor en fast-forward hvor BEGGE commits var registreret.
    """
    from types import SimpleNamespace

    import scripts.block_unattributed_ref_rewrite as hook
    from core.services import integration_authorization as authz

    tip, agent, old, older = "c" * 40, "a" * 40, "b" * 40, "d" * 40
    records = {tip: {"target_commit": old}, agent: {"target_commit": older}}
    parents = {tip: [old, agent], agent: [older]}

    def fake_git(args, timeout=20):
        commit = args[-1]
        return SimpleNamespace(stdout=" ".join([commit, *parents[commit]]), returncode=0)

    monkeypatch.setattr(authz, "find_authorization", lambda **kw: records.get(kw["integrate_commit"]))
    monkeypatch.setattr(hook, "_git", fake_git)
    monkeypatch.setattr(hook, "_repo_path", lambda: "/repo")
    monkeypatch.setattr(hook, "_is_ancestor", lambda a, b: (a, b) == (older, old))

    assert hook._integration_is_authorized(agent, old, tip, "refs/heads/main") is True


def test_the_commit_that_moves_the_ref_must_sit_on_the_approved_base(monkeypatch, capsys):
    """Tip-committen maa ikke merges naar ref'en er flyttet siden godkendelsen."""
    from types import SimpleNamespace

    import scripts.block_unattributed_ref_rewrite as hook
    from core.services import integration_authorization as authz

    tip, old, approved = "c" * 40, "b" * 40, "e" * 40
    monkeypatch.setattr(
        authz, "find_authorization", lambda **kw: {"target_commit": approved}
    )
    monkeypatch.setattr(
        hook,
        "_git",
        lambda args, timeout=20: SimpleNamespace(
            stdout=f"{args[-1]} {approved}", returncode=0
        ),
    )
    monkeypatch.setattr(hook, "_repo_path", lambda: "/repo")
    monkeypatch.setattr(hook, "_is_ancestor", lambda a, b: False)

    assert hook._integration_is_authorized(tip, old, tip, "refs/heads/main") is False
    assert "request integration again" in capsys.readouterr().err


def test_a_recovery_authorizes_a_commit_that_is_not_the_ref_tip(monkeypatch):
    """Measured 20/12-2026: the gate refused every commit except the tip, so a
    fast-forward of main over many commits could not be authorized even when
    every integration commit in the range had its own recovery row.
    """
    from types import SimpleNamespace

    import scripts.block_unattributed_ref_rewrite as hook
    from core.services import integration_recovery as recovery

    tip, commit, old, base = "c" * 40, "a" * 40, "b" * 40, "d" * 40
    monkeypatch.setattr(
        recovery,
        "verify_recovery_mutation",
        lambda **kw: {
            "recovery_id": "rec-1",
            "approval_id": "appr-1",
            "measured_at": "2026-12-20T12:00:00Z",
        },
    )
    monkeypatch.setattr(
        hook,
        "_git",
        lambda args, timeout=20: SimpleNamespace(
            stdout=f"{commit} {base}", returncode=0
        ),
    )
    monkeypatch.setattr(hook, "_repo_path", lambda: "/repo")
    monkeypatch.setattr(
        hook.subprocess,
        "run",
        lambda *a, **kw: SimpleNamespace(returncode=0, stdout=b"diff"),
    )

    assert hook._recovery_is_authorized(commit, old, tip, "refs/heads/main") is True
