"""Unit tests for core.services.nexus_shared_security."""
from __future__ import annotations

from pathlib import Path

import pytest

from core.services import nexus_shared_security as sec


def test_validate_rel_path_rejects_traversal_and_credentials():
    assert sec.validate_rel_path("docs/a/b.md") == "docs/a/b.md"
    for bad in ("../x", "/etc/passwd", "a\\b", ".git/HEAD", ".env.local", "k.pem", "x\x00y"):
        with pytest.raises(sec.SharedWorkspaceError):
            sec.validate_rel_path(bad)


def test_detect_secrets_and_active_content():
    assert sec.detect_secrets_in_bytes(b"Authorization: Bearer abcdefghijklmnopqrstuvwx") is not None
    assert sec.detect_secrets_in_bytes(b"normal markdown text") is None
    assert sec.is_active_web_content("page.html", "text/html", b"<html></html>") is True
    assert sec.is_unsafe_executable("run.sh", "text/plain", b"#!/bin/sh") is True
    mime, headers = sec.safe_download_headers(
        "evil.html", "text/html", sha256="0" * 64, revision=1, file_id="nsf_" + "a" * 16, public=True,
    )
    assert mime == "application/octet-stream"
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert "sandbox" in headers["Content-Security-Policy"]
    assert headers["Content-Disposition"].startswith("attachment;")


def test_sanitize_audit_payload_strips_tokens():
    clean = sec.sanitize_audit_payload({"link_id": "nsl_1", "token": "secret", "raw_token": "x", "share_token": "y"})
    assert clean == {"link_id": "nsl_1"}


def test_symlink_chain_rejected(tmp_path: Path):
    root = tmp_path / "root"
    root.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("x")
    link = root / "link.txt"
    link.symlink_to(outside)
    with pytest.raises(sec.SharedWorkspaceError):
        sec.ensure_no_symlink_chain(root, link)
