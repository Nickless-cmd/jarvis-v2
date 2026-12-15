"""Descriptorbaseret, race-fri aabning af en fil under en worktree-rod.

``Path.resolve()`` + senere ``open()`` er to opslag: et symlink-skift mellem dem
lader den FAKTISK aabnede fil ligge uden for worktree'en. Her gaar vi fra en
aabnet rod-descriptor ned komponent for komponent med ``O_NOFOLLOW`` og
``dir_fd``, og dommen faelder paa ``fstat`` af den aabnede descriptor — kun
almindelige filer; FIFO, device og socket afvises FOER de kan blokere en laesning.

Er sikker aabning ikke understoettet paa platformen, afvises kaldet (fail closed).

Samme descriptor-kaede bruges til ALLE fil-I/O under roden: laesning
(``open_regular_file_under``), skrivning/redigering (``open_writable_under``) og
rekursiv gennemgang til søgning (``walk_files_under``).

REVOKE-LINEARISERING: workerens lease tjekkes (``_require_authority``) lige foer
hver endelig aabning og igen efter den — tabt lease => ``LEASE_LOST``, descriptoren
lukkes og intet bliver laest eller skrevet. Uden lease-scope (legacy) er tjekket
et no-op. Vinduet mellem tjekket og det efterfoelgende syscall kan ikke lukkes
uden et laas i leasen selv; det er dokumenteret, ikke skjult.
"""
from __future__ import annotations

import os
import stat
from pathlib import Path
from typing import Iterator


class ConfinementError(Exception):
    """Stien kan ikke aabnes sikkert under roden. ``code`` er stabil til evidens."""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code


def _supported() -> bool:
    return (hasattr(os, "O_NOFOLLOW") and hasattr(os, "O_DIRECTORY")
            and os.open in getattr(os, "supports_dir_fd", set()))


def _require_authority() -> None:
    """Fail closed: kun en stadig gaeldende lease (eller ingen scope = legacy) maa aabne."""
    try:
        from core.runtime.db_agent_lease import scope_is_current
        ok = bool(scope_is_current())
    except Exception:
        ok = False
    if not ok:
        raise ConfinementError("LEASE_LOST", "workerens lease er ikke laengere gaeldende")


_CLOEXEC = getattr(os, "O_CLOEXEC", 0)
_DIR_FLAGS = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0) | _CLOEXEC


def _split(root: str, path: str, *, allow_root: bool = False) -> tuple[Path, tuple[str, ...]]:
    root_p = Path(os.path.normpath(root))
    target = Path(os.path.normpath(path))
    try:
        parts = target.relative_to(root_p).parts
    except ValueError:
        raise ConfinementError("OUTSIDE_ROOT", "stien ligger uden for worktree") from None
    if (not parts and not allow_root) or any(p in ("", ".", "..") for p in parts):
        raise ConfinementError("BAD_PATH", "ugyldig sti")
    return root_p, parts


def _descend(root_p: Path, comps: tuple[str, ...], *, create: bool = False) -> int:
    """Aabn mappen ``root/comps`` komponent for komponent (O_NOFOLLOW). Kalderen ejer fd'en."""
    try:
        cur = os.open(str(root_p), _DIR_FLAGS)
    except OSError as exc:
        raise ConfinementError("ROOT_UNAVAILABLE", type(exc).__name__) from None
    try:
        for comp in comps:
            try:
                try:
                    nxt = os.open(comp, _DIR_FLAGS, dir_fd=cur)
                except FileNotFoundError:
                    if not create:
                        raise
                    os.mkdir(comp, 0o755, dir_fd=cur)
                    nxt = os.open(comp, _DIR_FLAGS, dir_fd=cur)
            except OSError as exc:
                raise ConfinementError("OPEN_FAILED", type(exc).__name__) from None
            os.close(cur)
            cur = nxt
    except BaseException:
        os.close(cur)
        raise
    return cur


def open_regular_file_under(root: str, path: str) -> int:
    """Aabn ``path`` (absolut, under ``root``) skrivebeskyttet; returnér fd.

    Kalderen ejer fd'en. Raises ``ConfinementError``.
    """
    if not _supported():
        raise ConfinementError("SAFE_OPEN_UNSUPPORTED", "sikker aabning understoettes ikke")
    root_p, parts = _split(root, path)
    cur = _descend(root_p, parts[:-1])
    try:
        _require_authority()
        try:
            # O_NONBLOCK: en FIFO aabnes ikke-blokerende og afvises af fstat nedenfor.
            fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | _CLOEXEC,
                         dir_fd=cur)
        except OSError as exc:
            raise ConfinementError("OPEN_FAILED", type(exc).__name__) from None
    finally:
        os.close(cur)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ConfinementError("SPECIAL_FILE", "kun almindelige filer")
        _require_authority()          # revoke mellem aabning og levering: intet gives videre
    except BaseException:
        os.close(fd)
        raise
    return fd


def open_writable_under(root: str, path: str, *, create: bool = False,
                        create_parents: bool = False) -> int:
    """Aabn ``path`` til laes+skriv UDEN at afkorte; returnér fd (kalderen ejer den).

    ``create=False``: filen skal findes. Afkortning/skrivning goeres af kalderen via
    ``write_all_fd`` (som tjekker autoriteten igen) — aldrig via ``O_TRUNC`` her, saa en
    afvist aabning aldrig har aendret noget.
    """
    if not _supported():
        raise ConfinementError("SAFE_OPEN_UNSUPPORTED", "sikker aabning understoettes ikke")
    root_p, parts = _split(root, path)
    _require_authority()
    cur = _descend(root_p, parts[:-1], create=create_parents)
    try:
        _require_authority()
        flags = os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK | _CLOEXEC | (os.O_CREAT if create else 0)
        try:
            fd = os.open(parts[-1], flags, 0o644, dir_fd=cur)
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


def write_all_fd(fd: int, data: bytes) -> None:
    """Erstat filens indhold med ``data`` via fd'en; tjekker autoriteten FOER afkortning."""
    _require_authority()
    os.ftruncate(fd, 0)
    os.lseek(fd, 0, os.SEEK_SET)
    view = memoryview(data)
    while view:
        n = os.write(fd, view)
        view = view[n:]


def walk_files_under(root: str, start: str, *, prune: frozenset[str] = frozenset(),
                     max_files: int = 100_000) -> Iterator[tuple[str, int, float]]:
    """Gennemgaa almindelige filer under ``start`` (inden for ``root``) uden at foelge symlinks.

    Yielder ``(absolut_sti, stoerrelse, mtime)``. Symlinks, FIFO'er osv. springes over; mapper
    aabnes med ``O_NOFOLLOW`` via dir_fd. Hvert skridt tjekker autoriteten.
    """
    if not _supported():
        raise ConfinementError("SAFE_OPEN_UNSUPPORTED", "sikker aabning understoettes ikke")
    root_p, parts = _split(root, start, allow_root=True)
    count = 0
    base = root_p.joinpath(*parts)

    def _walk(dfd: int, prefix: Path) -> Iterator[tuple[str, int, float]]:
        nonlocal count
        with os.scandir(dfd) as it:
            entries = sorted(it, key=lambda e: e.name)
        for e in entries:
            _require_authority()
            try:
                st = e.stat(follow_symlinks=False)
            except OSError:  # posten forsvandt eller er utilgaengelig under gennemgangen
                continue
            if stat.S_ISDIR(st.st_mode):
                if e.name in prune:
                    continue
                try:
                    nfd = os.open(e.name, _DIR_FLAGS, dir_fd=dfd)
                except OSError:  # underkatalog forsvandt eller blev symlink — spring den over
                    continue
                try:
                    yield from _walk(nfd, prefix / e.name)
                finally:
                    os.close(nfd)
            elif stat.S_ISREG(st.st_mode):
                count += 1
                if count > max_files:
                    return
                yield str(prefix / e.name), st.st_size, st.st_mtime

    # start kan vaere en fil: aabn forælder-mappen og yield kun den, hvis den er almindelig.
    _require_authority()
    try:
        dfd = _descend(root_p, parts)
    except ConfinementError:
        if not parts:
            raise
        pfd = _descend(root_p, parts[:-1])
        try:
            try:
                st = os.stat(parts[-1], dir_fd=pfd, follow_symlinks=False)
            except OSError as exc:
                raise ConfinementError("OPEN_FAILED", type(exc).__name__) from None
            if stat.S_ISREG(st.st_mode):
                yield str(base), st.st_size, st.st_mtime
                return
            raise ConfinementError("OPEN_FAILED", "ikke en mappe eller almindelig fil")
        finally:
            os.close(pfd)
    try:
        yield from _walk(dfd, base)
    finally:
        os.close(dfd)
