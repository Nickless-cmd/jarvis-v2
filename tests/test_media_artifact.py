"""Vagt: mediefiler gemmes med rigtig hash og mime, og farlige stier afvises.

To løfter måles: (a) ``detect_image_info`` læser headeren rigtigt, så et
genereret billede ikke gemmes med forkert mime; (b) ``validate_authorized_media_path``
afviser det den skal — SSRF-URI'er, hemmelige mapper og ikke-filer.
"""
from __future__ import annotations

import struct

import pytest

from core.services import media_artifact


def _png(width: int = 8, height: int = 6) -> bytes:
    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">II", width, height) + b"\x08\x02\x00\x00\x00"
    return sig + struct.pack(">I", len(ihdr)) + b"IHDR" + ihdr + b"\x00\x00\x00\x00"


def test_detect_png_laeser_dimensioner() -> None:
    w, h, mime = media_artifact.detect_image_info(_png(320, 240))
    assert (w, h, mime) == (320, 240, "image/png")


def test_detect_gif_laeser_dimensioner() -> None:
    raw = b"GIF89a" + struct.pack("<HH", 64, 48) + b"\x00" * 8
    w, h, mime = media_artifact.detect_image_info(raw)
    assert (w, h, mime) == (64, 48, "image/gif")


def test_for_lille_payload_giver_fallback() -> None:
    w, h, mime = media_artifact.detect_image_info(b"\x00\x01", fallback_mime="image/webp")
    assert (w, h, mime) == (None, None, "image/webp")


def test_safe_filename_renser_prompt_og_beholder_endelse() -> None:
    navn = media_artifact.safe_filename("en rød cirkel / ../../etc/passwd", "gen-abc123def", ".png")
    assert navn.endswith(".png")
    assert "/" not in navn and ".." not in navn
    assert "123def" in navn


def test_extern_url_afvises_som_reference() -> None:
    sti, fejl = media_artifact.validate_authorized_media_path("https://evil.example.com/x.png")
    assert sti is None
    assert "SSRF" in fejl or "URL" in fejl


def test_manglende_fil_afvises() -> None:
    sti, fejl = media_artifact.validate_authorized_media_path("/tmp/findes-ikke-12345.png")
    assert sti is None
    assert "findes ikke" in fejl or "ikke" in fejl


def test_save_skriver_fil_med_hash(tmp_path) -> None:
    res = media_artifact.save_media_artifact(
        _png(16, 16), prompt="test", gen_id="gen-1", provider="agy",
        model="nano-banana", mime_type="image/png", funding_source="subscription",
        save_dir=tmp_path,
    )
    assert res.get("status") == "ok", res
    assert res["sha256"]
    assert res["width"] == 16 and res["height"] == 16
    # Returformen bærer `path` (den faktiske fil), ikke et opdigtet `filename`.
    from pathlib import Path
    assert Path(res["path"]).is_file()


def test_default_authorized_roots_tillader_uploads_shared_og_published_files(
    tmp_path, monkeypatch
) -> None:
    """Regression: uploads/, shared/files/ og egen published_files_dir() godkendes."""
    from core.identity.workspace_context import reset_context, set_context
    from core.runtime import workspace_paths

    jarvis_home = tmp_path / "jarvis-home"
    monkeypatch.setenv("JARVIS_HOME", str(jarvis_home))
    monkeypatch.setattr(
        workspace_paths,
        "_user_id_to_workspace_name",
        lambda uid: {"u-bjorn": "bjorn", "u-nabo": "nabo"}[uid],
    )

    upload_img = jarvis_home / "uploads" / "chat-foto.png"
    upload_img.parent.mkdir(parents=True, exist_ok=True)
    upload_img.write_bytes(_png(12, 12))

    shared_img = jarvis_home / "shared" / "files" / "diagram.png"
    shared_img.parent.mkdir(parents=True, exist_ok=True)
    shared_img.write_bytes(_png(12, 12))

    token = set_context(workspace_name="bjorn", user_id="u-bjorn")
    try:
        pub_dir = workspace_paths.published_files_dir(opret=True)
        pub_img = pub_dir / "rapport-figur.png"
        pub_img.write_bytes(_png(12, 12))

        nabo_img = jarvis_home / "files" / "u" / "nabo" / "privat.png"
        nabo_img.parent.mkdir(parents=True, exist_ok=True)
        nabo_img.write_bytes(_png(12, 12))

        for sti in (upload_img, shared_img, pub_img):
            godkendt, fejl = media_artifact.validate_authorized_media_path(str(sti))
            assert godkendt == sti.resolve(), f"forventede godkendelse af {sti}, fik fejl={fejl!r}"
            assert fejl == ""

        # En anden brugers files/u/<nabo> må stadig IKKE godkendes.
        nabo_ok, nabo_fejl = media_artifact.validate_authorized_media_path(str(nabo_img))
        assert nabo_ok is None
        assert "uden for autoriserede" in nabo_fejl
    finally:
        reset_context(token)


def test_etc_og_ssh_afvises_stadig_selv_med_gyldig_png(tmp_path, monkeypatch) -> None:
    """Værnet må ikke svækkes: /etc og ~/.ssh afvises (også som gyldig PNG og via symlink)."""
    from pathlib import Path

    fake_home = tmp_path / "home"
    ssh_dir = fake_home / ".ssh"
    ssh_dir.mkdir(parents=True, exist_ok=True)
    ssh_png = ssh_dir / "id_rsa.png"
    ssh_png.write_bytes(_png(8, 8))

    jarvis_home = fake_home / ".jarvis-v2"
    uploads_dir = jarvis_home / "uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    symlink_til_ssh = uploads_dir / "sneaky.png"
    symlink_til_ssh.symlink_to(ssh_png)

    monkeypatch.setenv("HOME", str(fake_home))
    monkeypatch.setenv("JARVIS_HOME", str(jarvis_home))

    etc_ok, etc_fejl = media_artifact.validate_authorized_media_path("/etc/passwd")
    assert etc_ok is None
    assert "beskyttet" in etc_fejl

    ssh_ok, ssh_fejl = media_artifact.validate_authorized_media_path(str(Path("~/.ssh/id_rsa.png")))
    assert ssh_ok is None
    assert "beskyttet" in ssh_fejl

    sym_ok, sym_fejl = media_artifact.validate_authorized_media_path(str(symlink_til_ssh))
    assert sym_ok is None
    assert "beskyttet" in sym_fejl


def test_default_authorized_roots_logger_warning_ved_fejl(monkeypatch, caplog) -> None:
    """Import-/resolver-fejl i _default_authorized_roots må aldrig forsvinde tavst."""
    import logging
    from core.runtime import workspace_paths

    def _boom():
        raise RuntimeError("simuleret workspace_paths-fejl")

    monkeypatch.setattr(workspace_paths, "shared_dir", _boom)
    with caplog.at_level(logging.WARNING, logger="core.services.media_artifact"):
        roots = media_artifact._default_authorized_roots()

    assert roots  # fallback-rødder findes stadig
    assert any("simuleret workspace_paths-fejl" in rec.getMessage() for rec in caplog.records)


def test_workspace_isolation_afviser_anden_brugers_workspace_men_tillader_egen(
    tmp_path, monkeypatch
) -> None:
    """Regression: workspaces/<nabo> må afvises; kun brugerens eget workspace er autoriseret."""
    from core.identity.workspace_context import reset_context, set_context
    from core.runtime import workspace_paths

    jarvis_home = tmp_path / "jarvis-home"
    monkeypatch.setenv("JARVIS_HOME", str(jarvis_home))
    monkeypatch.setattr(
        workspace_paths,
        "_user_id_to_workspace_name",
        lambda uid: {"u-bjorn": "bjorn", "u-nabo": "nabo"}[uid],
    )

    egen_img = jarvis_home / "workspaces" / "bjorn" / "egen.png"
    egen_img.parent.mkdir(parents=True, exist_ok=True)
    egen_img.write_bytes(_png(12, 12))

    nabo_img = jarvis_home / "workspaces" / "nabo" / "hemmeligt.png"
    nabo_img.parent.mkdir(parents=True, exist_ok=True)
    nabo_img.write_bytes(_png(12, 12))

    token = set_context(workspace_name="bjorn", user_id="u-bjorn")
    try:
        egen_ok, egen_fejl = media_artifact.validate_authorized_media_path(str(egen_img))
        assert egen_ok == egen_img.resolve(), f"egen workspace-fil burde godkendes, fik fejl={egen_fejl!r}"
        assert egen_fejl == ""

        nabo_ok, nabo_fejl = media_artifact.validate_authorized_media_path(str(nabo_img))
        assert nabo_ok is None, f"anden brugers workspace-fil burde afvises, fik godkendt={nabo_ok}"
        assert "uden for autoriserede" in nabo_fejl

        roots = media_artifact._default_authorized_roots()
        assert (jarvis_home / "workspaces" / "bjorn").resolve() in roots
        assert (jarvis_home / "workspaces").resolve() not in roots
    finally:
        reset_context(token)

