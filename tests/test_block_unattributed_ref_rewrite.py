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


def test_attributed_amend_escape_is_explicit(monkeypatch):
    monkeypatch.setenv("JARVIS_ATTRIBUTED_REWRITE", "1")
    with patch("scripts.block_unattributed_ref_rewrite._authorize_protected_update", return_value=True), patch(
        "scripts.block_unattributed_ref_rewrite._is_ancestor"
    ) as ancestor:
        assert main(
            ["prepared"], input_text="old new refs/heads/main\n"
        ) == 0
    ancestor.assert_not_called()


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
        "scripts.block_unattributed_ref_rewrite._commit_is_validly_attributed", return_value=False
    ), patch(
        "scripts.block_unattributed_ref_rewrite._is_on_live_origin_main", return_value=True
    ):
        assert _authorize_protected_update("old", "new", "refs/heads/main")
