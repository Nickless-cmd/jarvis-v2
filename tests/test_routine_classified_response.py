"""Experimental response envelope rejects malformed input up front."""
import pytest

from core.services.routine_classified_response import PREFIX, read, seal


def test_seal_rejects_empty_or_oversized_text():
    with pytest.raises(PermissionError):
        seal({}, "")
    with pytest.raises(PermissionError):
        seal({}, "x" * 20000)


def test_read_rejects_bad_envelope_and_session():
    with pytest.raises(PermissionError):
        read("not-a-prefix", session_id="s1")
    with pytest.raises(PermissionError):
        read(PREFIX + "abc", session_id="")
    with pytest.raises(PermissionError):
        read(None, session_id="s1")
