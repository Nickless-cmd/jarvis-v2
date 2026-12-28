import mmap
import os
import time

import pytest

from infra.ct105 import jarvis_tmp_prune as prune


def sample(root, name="ord-baenk-abcD13"):
    directory = root / name
    directory.mkdir(mode=0o700)
    (directory / "index.html").write_bytes(
        b'<!doctype html><html><body><div id="root"></div><script src="bundle.js"></script></body></html>'
    )
    (directory / "bundle.js").write_bytes(b"test")
    return directory


def later(root, apply=True):
    return prune.run(root, now=time.time() + 25 * 3600, apply=apply)


def test_age_preview_and_idempotence(tmp_path):
    a = sample(tmp_path)
    b = sample(tmp_path, "ord-maal-987aaa")
    assert prune.run(tmp_path, now=time.time(), apply=True)["eligible"] == 0
    assert later(tmp_path, False)["eligible"] == 2
    assert a.exists() and b.exists()
    assert later(tmp_path)["removed"] == 2
    assert not list(tmp_path.iterdir())
    assert later(tmp_path)["eligible"] == 0


@pytest.mark.parametrize("kind", ["file", "dir", "mmap", "cwd"])
def test_open_resources_survive(tmp_path, kind, monkeypatch):
    folder = sample(tmp_path)
    file = folder / "bundle.js"
    if kind == "cwd":
        monkeypatch.chdir(folder)
        assert later(tmp_path)["busy"] == 1
    elif kind == "mmap":
        with file.open("rb") as source:
            view = mmap.mmap(source.fileno(), 0, access=mmap.ACCESS_READ)
        with view:
            assert later(tmp_path)["busy"] == 1
    else:
        handle = os.open(file if kind == "file" else folder, os.O_RDONLY)
        try:
            assert later(tmp_path)["busy"] == 1
        finally:
            os.close(handle)
    assert file.read_bytes() == b"test"


@pytest.mark.parametrize("kind", ["extra", "mode", "html", "link", "hardlink", "future", "other", "dirlink"])
def test_unknown_or_unsafe_survives(tmp_path, kind):
    backup = tmp_path / "jarvis-backup.db"
    backup.write_bytes(b"keep")
    folder = sample(tmp_path, "ord-maaling-a12345") if kind == "other" else sample(tmp_path)
    file = folder / "bundle.js"
    if kind == "extra":
        (folder / "extra").touch()
    if kind == "mode":
        folder.chmod(0o755)
    if kind == "html":
        (folder / "index.html").write_bytes(b"unrelated")
    if kind in {"link", "hardlink"}:
        file.unlink()
        (file.symlink_to if kind == "link" else file.hardlink_to)(backup)
    if kind == "dirlink":
        moved = folder.rename(tmp_path / "elsewhere")
        folder.symlink_to(moved)
    if kind == "future":
        os.utime(file, (time.time(), time.time() + 7200))
    assert later(tmp_path)["removed"] == 0
    assert backup.read_bytes() == b"keep"
    assert file.exists()


def test_revalidate_after_scan(tmp_path, monkeypatch):
    folder = sample(tmp_path)
    def change(*args):
        (folder / "bundle.js").write_bytes(b"new")
        return set()
    monkeypatch.setattr(prune, "busy_paths", change)
    assert later(tmp_path)["removed"] == 0
    assert (folder / "bundle.js").read_bytes() == b"new"
