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
  * Hver skrivning logges som NØGLENAVNE + procesinfo (aldrig værdier): det er det eneste auditspor for hvem der ændrede konfigurationen. Auditen skelner
    ny nøgle / ændret / sat til eksplicit null / ny nøgle med null, og registrerer afkortning af nøglelisten.
  * Fail-closed: en tom/whitespace-only/ulæselig runtime.json er IKKE «manglende» — skrivning nægtes (den kan bære nøgler der kan reddes).
  * Holdbarhed: tmp-filen fsync'es før ``os.replace``, og den overliggende mappe fsync'es efter (så omdøbningen overlever et strømtab).
  * Backups: skrives til en skjult tmp-fil, fsync'es, VERIFICERES byte for byte og publiceres atomisk (hardlink) under det endelige navn — en delvis backup
    kan aldrig ligne en gyldig. Backup lykkes FØR hovedfilen røres (ellers afbrydes skrivningen); rotation sker KUN efter en vellykket hovedskrivning.
  * Stale payload: en update der dækker ≥ halvdelen af (≥ 20) eksisterende nøgler afvises som mistænkt hel-dokument-kopi, medmindre kalderen bevidst angiver
    ``tillad_helt_dokument``; ``forventet`` giver compare-and-set mod stale enkeltværdier.
  * Test-/worktree-værn: skrivning til produktionens config-mappe afvises i en testproces eller agent-worktree (``config.ensure_safe_config_path``).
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

from core.runtime.config import CONFIG_DIR, SETTINGS_FILE, ensure_safe_config_path

logger = logging.getLogger(__name__)

_BACKUP_PREFIX = "runtime.json.autobackup-"
_MAX_BACKUPS = 10
_LOCK_NAME = ".runtime.json.lock"
_PRIVAT = 0o600
_AUDIT_MAX_NOEGLER = 30
_STALE_MIN_NOEGLER = 20
_TMP_ALDER_S = 3600


class RuntimeJsonUlaeselig(RuntimeError):
    """runtime.json findes men er tom/ulæselig/ikke et JSON-objekt: skrivning nægtes (den bærer stadig nøglerne og må ikke overskrives)."""


class RuntimeJsonBackupFejl(RuntimeError):
    """Backup af den eksisterende fil kunne ikke gennemføres og verificeres: hovedfilen er IKKE rørt."""


class RuntimeJsonStalePayload(ValueError):
    """Updaten ligner et helt (muligvis forældet) dokument i stedet for en ændring."""


class RuntimeJsonKonflikt(RuntimeError):
    """``forventet`` matcher ikke den nuværende værdi (compare-and-set)."""


def _sti(path: Path | None) -> Path:
    """Kalderens egen sti hvis angivet (moduler med egen SETTINGS_FILE, tests), ellers husets runtime.json (opløses ved KALD, ikke ved import).
    Passerer altid test-/worktree-værnet: produktionens config-mappe kan ikke skrives fra en testproces."""
    sti = Path(path) if path is not None else Path(SETTINGS_FILE)
    return ensure_safe_config_path(sti)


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
    """Return current runtime.json as a plain dict. Empty dict if file missing (LÆSNING; skrivning nægter ulæselige filer)."""
    if not SETTINGS_FILE.exists():
        return {}
    try:
        return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except Exception:  # læsning er best effort; skrivestien (_laes_eksisterende) er fail-closed
        return {}


def _fsync_mappe(mappe: Path) -> None:
    """fsync af den overliggende mappe: uden den kan en omdøbning/oprettelse gå tabt ved strømtab selv om filens indhold er fsync'et."""
    fd = None
    try:
        fd = os.open(str(mappe), os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        os.fsync(fd)
    except OSError as exc:  # filsystemer uden mappe-fsync (EINVAL) — logges, men en vellykket omdøbning må ikke meldes som fejl bagefter
        logger.warning("runtime_json: fsync af mappen %s fejlede (%s)", mappe, exc)
    finally:
        if fd is not None:
            with contextlib.suppress(OSError):
                os.close(fd)


def _ryd_gamle_tmp(mappe: Path) -> None:
    """Fjern efterladte skjulte tmp-filer (afbrudte skrivninger) ældre end en time. Rører aldrig endelige navne (backups/hovedfil)."""
    try:
        graense = time.time() - _TMP_ALDER_S
        for p in list(mappe.glob(".runtime.json.*.tmp")) + list(mappe.glob(".runtime.json.autobackup-tmp.*")):
            try:
                if p.stat().st_mtime < graense:
                    p.unlink()
            except OSError:  # en samtidig skriver kan have fjernet den
                pass
    except OSError:  # oprydning er best effort
        pass


def _prune_old_backups(mappe: Path | None = None) -> None:
    """Rotation. Kaldes KUN efter en vellykket hovedskrivning — aldrig før (en fejlet skrivning må ikke koste en recovery-mulighed)."""
    try:
        backups = sorted(
            (mappe or CONFIG_DIR).glob(f"{_BACKUP_PREFIX}*"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for old in backups[_MAX_BACKUPS:]:
            try:
                old.unlink()
            except OSError:  # en samtidig skriver kan have fjernet den
                pass
    except OSError:  # rotation er best effort
        pass


def _skriv_backup(payload: bytes, mappe: Path) -> Path | None:
    """Skriv, fsync, VERIFICÉR og publicér atomisk (hardlink) under det endelige navn. Fejl → ``RuntimeJsonBackupFejl`` (hovedfilen er urørt).
    Et endeligt ``runtime.json.autobackup-*``-navn findes derfor kun for en komplet, verificeret backup."""
    if not payload:
        return None
    stamp = time.strftime("%Y%m%d-%H%M%S")
    try:
        fd, tmp = tempfile.mkstemp(dir=str(mappe), prefix=".runtime.json.autobackup-tmp.")     # 0600 fra første øjeblik
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(payload)
                f.flush()
                os.fsync(f.fileno())
            if Path(tmp).read_bytes() != payload:
                raise RuntimeJsonBackupFejl("backup kunne ikke verificeres (indholdet afviger efter skrivning)")
            for n in range(100):
                maal = mappe / (f"{_BACKUP_PREFIX}{stamp}" + ("" if n == 0 else f"-{n}"))
                try:
                    os.link(tmp, maal)                      # atomisk publicering; fejler hvis navnet findes → ingen overskrivning
                except FileExistsError:
                    continue
                _fsync_mappe(mappe)
                return maal
            raise RuntimeJsonBackupFejl("intet frit backup-navn")
        finally:
            with contextlib.suppress(OSError):
                os.unlink(tmp)
    except RuntimeJsonBackupFejl:
        raise
    except OSError as exc:
        raise RuntimeJsonBackupFejl(f"backup kunne ikke skrives: {type(exc).__name__}: {exc}") from exc


def _atomisk_skriv(path: Path, data: bytes) -> None:
    """Unik midlertidig fil (``mkstemp`` → 0600 fra første øjeblik), fsync, atomisk ``os.replace``, fsync af mappen. Aldrig et fast tmp-navn, aldrig umask."""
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
    _fsync_mappe(path.parent)


def _laes_eksisterende(sti: Path) -> tuple[bytes, dict[str, Any]]:
    """(rå bytes, parset dict). MANGLER filen → (b"", {}). Findes den men er tom, kun whitespace, ulæselig eller ikke et objekt → ``RuntimeJsonUlaeselig``
    (fail-closed: en tom fil er et tegn på en afbrudt/ødelagt skrivning, ikke på «ingen konfiguration», og kan ikke bruges som baggrund for en merge)."""
    if not sti.exists():
        return b"", {}
    raa = sti.read_bytes()
    if not raa.strip():
        raise RuntimeJsonUlaeselig(f"{sti.name} er tom ({len(raa)} byte) — nægter at skrive; gendan fra backup eller slet filen bevidst")
    try:
        d = json.loads(raa.decode("utf-8"))
    except Exception as exc:  # ødelagt JSON/ikke-UTF8 → fail-closed (se docstring)
        raise RuntimeJsonUlaeselig(f"{sti.name} kan ikke læses: {type(exc).__name__}") from exc
    if not isinstance(d, dict):
        raise RuntimeJsonUlaeselig(f"{sti.name} er ikke et JSON-objekt ({type(d).__name__})")
    return raa, d


def _audit(foer: dict[str, Any], efter: dict[str, Any], hvem: str) -> None:
    """Auditspor: KUN nøglenavne, aldrig værdier. Skelner ny nøgle / ændret / sat til eksplicit null / ny nøgle med null, og registrerer afkortning."""
    try:
        ny, aendret, sat_null, ny_null = [], [], [], []
        for k in sorted(set(foer) | set(efter)):
            if k in foer and k in efter and foer[k] == efter[k]:
                continue
            if k not in foer:
                (ny_null if efter[k] is None else ny).append(k)
            elif k in efter and efter[k] is None:
                sat_null.append(k)
            else:
                aendret.append(k)
        i_alt = len(ny) + len(aendret) + len(sat_null) + len(ny_null)
        gr = {"ny": ny, "aendret": aendret, "sat_null": sat_null, "ny_null": ny_null}
        skjult = 0
        for navn, liste in gr.items():                       # afkort hver liste proportionalt — men registrér ALTID hvor mange der blev skjult
            if sum(len(v) for v in gr.values()) > _AUDIT_MAX_NOEGLER and len(liste) > _AUDIT_MAX_NOEGLER // 4:
                skjult += len(liste) - _AUDIT_MAX_NOEGLER // 4
                gr[navn] = liste[: _AUDIT_MAX_NOEGLER // 4]
        caller = sys._getframe(3).f_globals.get("__name__", "?")
        logger.info("runtime_json_write via=%s ny=%s aendret=%s sat_null=%s ny_null=%s n_i_alt=%d afkortet=%s skjult=%d pid=%s proc=%s kalder=%s", hvem,
                    gr["ny"], gr["aendret"], gr["sat_null"], gr["ny_null"], i_alt, bool(skjult), skjult, os.getpid(),
                    Path(sys.argv[0]).name if sys.argv and sys.argv[0] else "?", caller)
    except Exception:  # auditlinjen må aldrig vælte en skrivning
        pass


def _skriv_flettet(updates: dict[str, Any], hvem: str, kun_hvis_fraværende: bool = False, path: Path | None = None, *,
                   forventet: dict[str, Any] | None = None, tillad_helt_dokument: bool = False) -> dict[str, Any]:
    sti = _sti(path)
    sti.parent.mkdir(parents=True, exist_ok=True)
    with _laas(sti):
        _ryd_gamle_tmp(sti.parent)
        raa, current = _laes_eksisterende(sti)
        if kun_hvis_fraværende:
            updates = {k: v for k, v in updates.items() if not current.get(k)}
            if not updates:
                return current
        if forventet:
            for k, v in forventet.items():
                if current.get(k) != v:
                    raise RuntimeJsonKonflikt(f"{k}: den nuværende værdi er ikke den forventede (compare-and-set)")
        if not tillad_helt_dokument and len(current) >= _STALE_MIN_NOEGLER and len(updates) >= max(_STALE_MIN_NOEGLER, len(current) // 2):
            raise RuntimeJsonStalePayload(f"updaten har {len(updates)} af {len(current)} nøgler — ligner et helt dokument (muligvis forældet); send kun ændringerne")
        _skriv_backup(raa, sti.parent)                        # fejler → hovedfilen er urørt og INTET er roteret
        merged = {**current, **updates}
        _atomisk_skriv(sti, (json.dumps(merged, indent=2, sort_keys=True) + "\n").encode("utf-8"))
        _prune_old_backups(sti.parent)                        # først NU: hovedskrivningen lykkedes
        _audit(current, merged, hvem)
        return merged


def write_runtime_merged(updates: dict[str, Any], *, path: Path | None = None, forventet: dict[str, Any] | None = None,
                         tillad_helt_dokument: bool = False) -> dict[str, Any]:
    """Merge `updates` into runtime.json, writing atomically under an exclusive lock.
    Takes a verified timestamped (0600) backup of the existing file first. Returns the
    full merged dict that was written. ``path`` er til moduler/tests med egen settings-fil;
    ``forventet`` = compare-and-set på enkeltværdier; send KUN ændringer (se modulets stale-payload-regel).
    """
    return _skriv_flettet(updates, "write_runtime_merged", path=path, forventet=forventet, tillad_helt_dokument=tillad_helt_dokument)


def set_if_absent(key: str, value: Any, *, path: Path | None = None) -> Any:
    """Sæt ``key`` KUN hvis den mangler/er tom — under låsen — og returnér den værdi der nu gælder. Til engangsgenerering (KEK, auth-secret):
    to processer der samtidig genererer hver sin værdi ender med DEN SAMME (den først skrevne) i stedet for at den sidste overskriver den første."""
    merged = _skriv_flettet({key: value}, "set_if_absent", kun_hvis_fraværende=True, path=path)
    return merged.get(key)


def create_if_missing(text: str, *, path: Path | None = None) -> bool:
    """Opret runtime.json (0600 fra første øjeblik) hvis den ikke findes (en EKSISTERENDE fil — også en tom — overskrives aldrig). True hvis oprettet."""
    sti = _sti(path)
    sti.parent.mkdir(parents=True, exist_ok=True)
    with _laas(sti):
        if sti.exists():
            return False
        _atomisk_skriv(sti, text.encode("utf-8"))
        return True
