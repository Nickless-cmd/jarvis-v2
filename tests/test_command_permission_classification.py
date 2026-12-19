"""Shell-klassifikation: redirect, kæder og læsende segmenter."""
from core.tools.command_permission_classification import (
    _har_skrivende_redirect, _uden_for_quotes, classify_command,
)


def test_quoted_redirect_is_not_a_redirect():
    assert ">" not in _uden_for_quotes("echo 'a > b'")
    assert _har_skrivende_redirect("echo foo > /tmp/x") is True
    assert _har_skrivende_redirect("echo 'a > b'") is False


def test_read_only_command_is_auto():
    assert classify_command("ls -la") == "auto"


def test_redirect_makes_a_prefix_command_mutating():
    assert classify_command("echo foo > /tmp/x") == "approval"


def test_semicolon_chain_is_never_auto():
    assert classify_command("ls; echo hi") == "approval"
    assert classify_command("ls; rm -rf /tmp/x") == "destructive"


def test_find_delete_is_not_a_read_only_find():
    assert classify_command("find . -name x -delete") == "approval"


def test_tee_in_a_pipe_is_mutating():
    assert classify_command("echo hej | tee /tmp/x") == "approval"
