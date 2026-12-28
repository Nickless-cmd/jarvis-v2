"""Remove only abandoned Jarvis Desk benchmark bundles on CT105."""

import argparse
import contextlib
import json
import os
import re
import stat
import time
from pathlib import Path

NAME = re.compile(r"ord-(?:maal|baenk)-[A-Za-z0-9]{6}")
FILES = ("bundle.js", "index.html")
AGE = 24 * 3600
DIRECTORY = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY


def busy_paths(root):
    """Cover open descriptors, working directories and mapped files visible to bs."""
    prefix = os.fsencode(root) + b"/"
    busy = set()
    for process in Path("/proc").glob("[0-9]*"):
        with contextlib.suppress(FileNotFoundError, ProcessLookupError, PermissionError):
            for entry in (process / "fd").iterdir():
                with contextlib.suppress(FileNotFoundError, ProcessLookupError, PermissionError):
                    target = os.readlink(os.fsencode(entry))
                    if target.startswith(prefix):
                        busy.add(target)
        with contextlib.suppress(FileNotFoundError, ProcessLookupError, PermissionError):
            busy.add(os.readlink(os.fsencode(process / "cwd")))
        with contextlib.suppress(FileNotFoundError, ProcessLookupError, PermissionError):
            with (process / "maps").open("rb") as mappings:
                for line in mappings:
                    if prefix in line:
                        busy.add(line.split(None, 5)[-1].rstrip())
    return busy


@contextlib.contextmanager
def directory(name, parent=None):
    fd = os.open(name, DIRECTORY, dir_fd=parent)
    try:
        yield fd
    finally:
        os.close(fd)


def snapshot(fd, device, cutoff):
    folder = os.fstat(fd)
    if stat.S_IMODE(folder.st_mode) != 0o700 or sorted(os.listdir(fd)) != list(FILES):
        return None
    files = [os.stat(path, dir_fd=fd, follow_symlinks=False) for path in FILES]
    if any(not stat.S_ISREG(s.st_mode) or s.st_nlink != 1 for s in files):
        return None
    if any(s.st_uid != os.getuid() or s.st_dev != device or max(s.st_mtime, s.st_ctime) > cutoff
           for s in [folder, *files]):
        return None
    if files[1].st_size > 512 * 1024:
        return None
    index = os.open("index.html", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    with os.fdopen(index, "rb") as stream:
        if not os.path.samestat(os.fstat(index), files[1]):
            return None
        html = stream.read(512 * 1024)
    if not html.startswith(b"<!doctype html>") or not html.endswith(
        b'<div id="root"></div><script src="bundle.js"></script></body></html>'
    ):
        return None
    return tuple((s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns) for s in [folder, *files])


def run(root, *, now, apply=False):
    stats = dict(eligible=0, busy=0, removed=0, removed_bytes=0, errors=0)
    candidates = {}
    with directory(root) as base:
        device = os.fstat(base).st_dev
        for name in os.listdir(base):
            if not NAME.fullmatch(name):
                continue
            try:
                entry = os.stat(name, dir_fd=base, follow_symlinks=False)
                if not stat.S_ISDIR(entry.st_mode) or entry.st_uid != os.getuid():
                    continue
                with directory(name, base) as fd:
                    info = snapshot(fd, device, now - AGE)
                    if info:
                        candidates[name] = info
            except OSError:
                stats["errors"] += 1

        busy = busy_paths(root) if candidates else set()
        for name, info in candidates.items():
            if any(os.fsencode(root / name / part) in busy for part in ("", *FILES)):
                stats["busy"] += 1
                continue
            try:
                with directory(name, base) as fd:
                    if snapshot(fd, device, now - AGE) != info:
                        continue
                    stats["eligible"] += 1
                    if not apply:
                        continue
                    for part in FILES:
                        os.unlink(part, dir_fd=fd)
                    if os.path.samestat(os.fstat(fd), os.stat(name, dir_fd=base, follow_symlinks=False)):
                        os.rmdir(name, dir_fd=base)
                    stats["removed"] += 1
                    stats["removed_bytes"] += sum(row[1] for row in info[1:])
            except OSError:
                stats["errors"] += 1
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Delete eligible bundles")
    args = parser.parse_args()
    if os.getuid() == 0:
        parser.error("Run as the Desk benchmark user, never root")
    result = run(Path("/tmp"), now=time.time(), apply=args.apply)
    print(json.dumps(result, sort_keys=True))
    raise SystemExit(int(result["errors"] > 0))
