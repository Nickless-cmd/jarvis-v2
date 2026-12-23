"""Safe read/merge/write helpers for runtime.json.

The old write path (RuntimeSettings.to_dict → write_text) was technically
key-preserving via `extra`, but had two weaknesses:
  1. Not atomic — a crash mid-write leaves runtime.json corrupt/truncated.
  2. All writes go through the RuntimeSettings dataclass — any field drift
     between Python and JSON risks resetting values.

SIKKERHEDSKONTRAKT (rev. 25/12-2026, sikkerhedsspor «runtime-config-skriveren»)
  * runtime.json bærer API-nøgler i klartekst. ALT hvad denne modul opretter — selve filen, den midlertidige fil og hver backup — oprettes med
    0600 FRA FØRSTE ØJEBLIK (``os.open(..., O_CREAT|O_EXCL, 0o600)``/``mkstemp``), aldrig «skriv med umask, chmod bagefter». Umask (0002 i en
    interaktiv shell → 0664, 0022 under systemd → 0644) er irrelevant for resultatet; en eksisterende løs fil strammes til 0600 ved næste skrivning.
  * Den midlertidige fil har et UNIKT navn (``mkstemp``). Før delte tre skrivere det FASTE navn ``runtime.json.tmp`` og kunne rename'e hinandens
    halvskrevne fil.
  * Læs-flet-skriv sker under en fil-lås (``flock`` på ``.runtime.json.lock``, 0600), så to cross-process-skrivere ikke taber hinandens opdateringer.
    Låsen binder kun skrivere der bruger dette modul; en skriver der omgår det, er stadig uden for beskyttelse (se ``set_if_absent`` for generering
    af engangsnøgler).
  * Hver skrivning logges som NØGLENAVNE + procesinfo (aldrig værdier): det er det eneste auditspor for hvem der ændrede konfigurationen.
"""
from __future__ import annotations

import contextlib
import fcntl
import json
import logging
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from core.runtime.config import CONFIG_DIR, SETTINGS_FILE

logger = logging.getLogger(__name__)

_BACKUP_PREFIX = "runtime.json.autobackup-"
_MAX_BACKUPS = 10
_LOCK_NAME = ".runtime.json.lock"
_PRIVAT = 0o600


class RuntimeJsonUlaeselig(RuntimeError):
    """runtime.json findes men kan ikke læses som et JSON-objekt: skrivning nægtes (den bærer stadig nøglerne og må ikke overskrives)."""


def _sti(path: Path | None) -> Path:
    """Kalderens egen sti hvis angivet (moduler med egen SETTINGS_FILE, tests), ellers husets runtime.json (opløses ved KALD, ikke ved import)."""
    return Path(path) if path is not None else Path(SETTINGS_FILE)


@contextlib.contextmanager
def _laas(sti: Path):
    """Cross-process-lås om læs-flet-skriv. Selve låsefilen er 0600."""
    sti.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(sti.parent / _LOCK_NAME), os.O_RDWR | os.O_CREAT, _PRIVAT)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


def read_runtime_raw() -> dict[str, Any]:
    """Return current runtime.json as a plain dict. Empty dict if file missing."""
    if not SETTINGS_FILE.exists():
        return {}
    try:
        return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except Exception:  # ulæselig fil → tom dict (læsning only; SKRIVNING nægter via _laes_eksisterende)
        return {}


def _prune_old_backups(mappe: Path | None = None) -> None:
    try:
        backups = sorted(
            (mappe or CONFIG_DIR).glob(f"{_BACKUP_PREFIX}*"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for old in backups[_MAX_BACKUPS:]:
            try:
                old.unlink()
            except Exception:  # prune-fejl må aldrig vælte en skrivning (backup-oprydning er best effort)
                pass
    except Exception:  # glob/stat-fejl: oprydning er best effort
        pass


def _write_backup(payload: bytes, mappe: Path | None = None) -> None:
    """Backup oprettes 0600 fra første øjeblik (O_EXCL) og overskriver aldrig en eksisterende backup (samme sekund → suffiks)."""
    if not payload:
        return
    stamp = time.strftime("%Y%m%d-%H%M%S")
    for n in range(100):
        navn = f"{_BACKUP_PREFIX}{stamp}" + ("" if n == 0 else f"-{n}")
        try:
            fd = os.open(str((mappe or CONFIG_DIR) / navn), os.O_WRONLY | os.O_CREAT | os.O_EXCL, _PRIVAT)
        except FileExistsError:
            continue
        except Exception:  # kan backup'en ikke oprettes, skrives hovedfilen alligevel (backup er ikke en forudsætning)
            return
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(payload)
        except Exception:  # kan backup'en ikke skrives, fortsættes uden den
            return
        break
    _prune_old_backups(mappe)


def _atomisk_skriv(path: Path, data: bytes) -> None:
    """Unik midlertidig fil (``mkstemp`` → 0600 fra første øjeblik), fsync, atomisk ``os.replace``. Aldrig et fast tmp-navn, aldrig umask."""
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix="." + path.name + ".", suffix=".tmp")
    try:
        os.fchmod(fd, _PRIVAT)
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def _laes_eksisterende(sti: Path) -> tuple[bytes, dict[str, Any]]:
    """(rå bytes, parset dict). Findes filen men er ulæselig/ikke et objekt → ``RuntimeJsonUlaeselig`` (aldrig stiltiende {} — det ville slette alle nøgler)."""
    if not sti.exists():
        return b"", {}
    raa = sti.read_bytes()
    if not raa.strip():
        return raa, {}
    try:
        d = json.loads(raa.decode("utf-8"))
    except Exception as exc:
        raise RuntimeJsonUlaeselig(f"{sti.name} kan ikke læses: {type(exc).__name__}") from exc
    if not isinstance(d, dict):
        raise RuntimeJsonUlaeselig(f"{sti.name} er ikke et JSON-objekt ({type(d).__name__})")
    return raa, d


def _audit(foer: dict[str, Any], efter: dict[str, Any], hvem: str) -> None:
    """Auditspor: KUN nøglenavne (aldrig værdier), proces og kalder."""
    try:
        aendret = sorted(k for k in set(foer) | set(efter) if foer.get(k) != efter.get(k))
        caller = sys._getframe(3).f_globals.get("__name__", "?")
        logger.info("runtime_json_write via=%s noegler=%s pid=%s proc=%s kalder=%s", hvem, aendret[:30], os.getpid(),
                    Path(sys.argv[0]).name if sys.argv and sys.argv[0] else "?", caller)
    except Exception:  # auditlinjen må aldrig vælte en skrivning
        pass


def _skriv_flettet(updates: dict[str, Any], hvem: str, kun_hvis_fraværende: bool = False, path: Path | None = None) -> dict[str, Any]:
    sti = _sti(path)
    sti.parent.mkdir(parents=True, exist_ok=True)
    with _laas(sti):
        raa, current = _laes_eksisterende(sti)
        if kun_hvis_fraværende:
            updates = {k: v for k, v in updates.items() if not current.get(k)}
            if not updates:
                return current
        _write_backup(raa, sti.parent)
        merged = {**current, **updates}
        _atomisk_skriv(sti, (json.dumps(merged, indent=2, sort_keys=True) + "\n").encode("utf-8"))
        _audit(current, merged, hvem)
        return merged


def write_runtime_merged(updates: dict[str, Any], *, path: Path | None = None) -> dict[str, Any]:
    """Merge `updates` into runtime.json, writing atomically under an exclusive lock.
    Takes a timestamped (0600) backup of the existing file first. Returns the
    full merged dict that was written. ``path`` er til moduler/tests med egen settings-fil.
    """
    return _skriv_flettet(updates, "write_runtime_merged", path=path)


def set_if_absent(key: str, value: Any, *, path: Path | None = None) -> Any:
    """Sæt ``key`` KUN hvis den mangler/er tom — under låsen — og returnér den værdi der nu gælder. Til engangsgenerering (KEK, auth-secret):
    to processer der samtidig genererer hver sin værdi ender med DEN SAMME (den først skrevne) i stedet for at den sidste overskriver den første."""
    merged = _skriv_flettet({key: value}, "set_if_absent", kun_hvis_fraværende=True, path=path)
    return merged.get(key)


def create_if_missing(text: str, *, path: Path | None = None) -> bool:
    """Opret runtime.json (0600 fra første øjeblik) hvis den ikke findes. Returnerer True hvis den blev oprettet."""
    sti = _sti(path)
    sti.parent.mkdir(parents=True, exist_ok=True)
    with _laas(sti):
        if sti.exists():
            return False
        _atomisk_skriv(sti, text.encode("utf-8"))
        return True
