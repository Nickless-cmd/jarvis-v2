"""Descriptorbaseret, race-fri aabning af en fil under en worktree-rod.

``Path.resolve()`` + senere ``open()`` er to opslag: et symlink-skift mellem dem
lader den FAKTISK aabnede fil ligge uden for worktree'en. Her gaar vi fra en
aabnet rod-descriptor ned komponent for komponent med ``O_NOFOLLOW`` og
``dir_fd``, og dommen faelder paa ``fstat`` af den aabnede descriptor — kun
almindelige filer; FIFO, device og socket afvises FOER de kan blokere en laesning.

Er sikker aabning ikke understoettet paa platformen, afvises kaldet (fail closed).
"""
from __future__ import annotations

import os
import stat
from pathlib import Path


class ConfinementError(Exception):
    """Stien kan ikke aabnes sikkert under roden. ``code`` er stabil til evidens."""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code


def _supported() -> bool:
    return (hasattr(os, "O_NOFOLLOW") and hasattr(os, "O_DIRECTORY")
            and os.open in getattr(os, "supports_dir_fd", set()))


def open_regular_file_under(root: str, path: str) -> int:
    """Aabn ``path`` (absolut, under ``root``) skrivebeskyttet; returnér fd.

    Kalderen ejer fd'en. Raises ``ConfinementError``.
    """
    if not _supported():
        raise ConfinementError("SAFE_OPEN_UNSUPPORTED", "sikker aabning understoettes ikke")
    root_p = Path(os.path.normpath(root))
    target = Path(os.path.normpath(path))
    try:
        parts = target.relative_to(root_p).parts
    except ValueError:
        raise ConfinementError("OUTSIDE_ROOT", "stien ligger uden for worktree") from None
    if not parts or any(p in ("", ".", "..") for p in parts):
        raise ConfinementError("BAD_PATH", "ugyldig sti")
    dir_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
    try:
        cur = os.open(str(root_p), dir_flags)
    except OSError as exc:
        raise ConfinementError("ROOT_UNAVAILABLE", type(exc).__name__) from None
    try:
        for comp in parts[:-1]:
            try:
                nxt = os.open(comp, dir_flags, dir_fd=cur)
            except OSError as exc:
                raise ConfinementError("OPEN_FAILED", type(exc).__name__) from None
            os.close(cur)
            cur = nxt
        try:
            # O_NONBLOCK: en FIFO aabnes ikke-blokerende og afvises af fstat nedenfor.
            fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
                         | getattr(os, "O_CLOEXEC", 0), dir_fd=cur)
        except OSError as exc:
            raise ConfinementError("OPEN_FAILED", type(exc).__name__) from None
    finally:
        os.close(cur)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ConfinementError("SPECIAL_FILE", "kun almindelige filer")
    except BaseException:
        os.close(fd)
        raise
    return fd
