"""7-dages fortrydelsesarkiv for ALMINDELIG sletning (P1, beslutning 26/12-2026).

Politik (Bjørn 26/12-2026):
- Almindelig sletning (``delete_layer`` / ``delete_all``) gemmer en kopi af de slettede BASE-rækker og filer i
  ``deletion_undo_archive`` i ``UNDO_DAYS`` (7) dage. Ved udløb fjernes kopien (``purge_expired``).
- ENDELIG sletning (``delete_all(final=True)``, brugt af ``erase_user(hard)``) fjerner alle rester STRAKS — også i
  arkivet — og ophæver resten af fortrydelsesperioden (``purge_user``). Endelig sletning går forud for fortryd.
- Et flag (``account_deletion_paused``) kan STOPPE fremtidige sletninger. Det genskaber aldrig noget: intet i dette
  modul læser flaget, og ``restore_user`` afhænger ikke af det.
- Kun BASE-lag arkiveres (samtaler, sanser, brain, identitets-/daglige filer). Afledte lag (embeddings, FTS,
  summaries, kandidater, graf, kø, Chroma) arkiveres IKKE og genopbygges ikke af fortryd — de er afledt og
  slettes endeligt med det samme.
- Arkivet bærer indhold (det er pointen med fortryd), men har en fast levetid og et ``user_id``, så den generiske
  fejning i ``data_erasure`` også rammer det.
"""
from __future__ import annotations

import base64
import fcntl
import hashlib
import json
import os
import threading
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

UNDO_DAYS = 7
_TABLE = "deletion_undo_archive"
_PAUSE_KEY = "account_deletion_paused"
_PAUSE_ENV = "JARVIS_ACCOUNT_DELETION_PAUSED"

_owner_lock_local = threading.local()


def _owner_lock_path(user_id: str) -> str:
    """Låsefil pr. ejer i state-mappen — navnet er en hash, så uid ikke står i filnavnet."""
    from core.runtime import config
    digest = hashlib.sha256(user_id.encode("utf-8")).hexdigest()[:16]
    return os.path.join(str(config.STATE_DIR), "locks", f"undo-{digest}.lock")


@contextmanager
def owner_restore_lock(user_id: str):
    """Fælles lås pr. ejer omkring HELE restore og HELE sletning (inkl. endelig).

    ``flock`` holder på tværs af processer (api + runtime) og mellem tråde der åbner filen
    hver for sig. Indlejrede kald i samme tråd (fx delete_all → lag-funktionerne) selvlåser
    ikke: en dybdetæller pr. tråd slipper dem igennem uden at deadlock'e mod egen flock.
    """
    uid = (user_id or "").strip()
    if not uid:
        yield
        return
    held = getattr(_owner_lock_local, "held", None)
    if held is None:
        held = _owner_lock_local.held = {}
    if held.get(uid, 0) > 0:
        held[uid] += 1
        try:
            yield
        finally:
            held[uid] -= 1
        return
    path = _owner_lock_path(uid)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fh = open(path, "a")
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        held[uid] = 1
        try:
            yield
        finally:
            held.pop(uid, None)
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    finally:
        fh.close()


class DeletionPaused(RuntimeError):
    """Fremtidige sletninger er stoppet af flaget. Allerede slettede data påvirkes ikke."""


def deletions_paused() -> bool:
    """Flaget kan kun STOPPE sletninger. Fravær/læsefejl = ikke sat."""
    try:
        from core.runtime.secrets import read_runtime_key
        return str(read_runtime_key(_PAUSE_KEY, _PAUSE_ENV) or "").strip().lower() in ("on", "1", "true", "yes")
    except Exception:  # flaget kan kun STOPPE sletninger; ulæseligt flag = ikke sat (sletning fortsætter)
        return False


def assert_deletions_allowed() -> None:
    if deletions_paused():
        raise DeletionPaused("sletning er sat på pause af flaget account_deletion_paused")


def _now() -> datetime:
    return datetime.now(UTC)


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def ensure_table(conn) -> None:
    conn.execute(
        f"""CREATE TABLE IF NOT EXISTS {_TABLE} (
            archive_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            layer TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL)""")
    conn.execute(f"CREATE INDEX IF NOT EXISTS idx_{_TABLE}_user ON {_TABLE}(user_id, expires_at)")


_ENC_PREFIX = "enc:v1:"


def encryption_key(user_id: str) -> bytes | None:
    """Ejerens nøgle til arkiv-kryptering. Kaldes FØR transaktionen: get_user_key læser DB.

    Returnerer None hvis nøglen ikke kan hentes — archive() arkiverer da IKKE i klartekst.
    """
    uid = (user_id or "").strip()
    if not uid:
        return None
    try:
        from core.services.keyring_store import get_user_key
        return get_user_key(uid)
    except Exception:  # nøgle-backenden utilgængelig: hellere ingen kopi end en læsbar kopi
        return None


def _enc(value: Any) -> Any:
    return {"__b64": base64.b64encode(value).decode("ascii")} if isinstance(value, (bytes, bytearray)) else value


def _dec(value: Any) -> Any:
    return base64.b64decode(value["__b64"]) if isinstance(value, dict) and "__b64" in value else value


def _encrypt_payload(payload: str, key: bytes) -> str:
    from core.services.encryption import encrypt
    return _ENC_PREFIX + base64.b64encode(encrypt(payload.encode("utf-8"), key)).decode("ascii")


def _decrypt_payload(stored: str, key: bytes | None) -> str:
    if not str(stored).startswith(_ENC_PREFIX):
        return stored  # række arkiveret før krypteringen
    if key is None:
        raise RuntimeError("arkiv-nøgle utilgængelig: kan ikke dekryptere fortrydelseskopien")
    from core.services.encryption import decrypt
    return decrypt(base64.b64decode(str(stored)[len(_ENC_PREFIX):]), key).decode("utf-8")


def snapshot_rows(conn, table: str, where_sql: str, params: tuple | list = ()) -> dict[str, Any] | None:
    """Kopi af de rækker en sletning er ved at fjerne. ``None`` = tabellen findes ikke / ingen rækker."""
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
        return None
    cur = conn.execute(f"SELECT * FROM '{table}' WHERE {where_sql}", tuple(params))
    cols = [d[0] for d in cur.description]
    rows = [[_enc(v) for v in tuple(r)] for r in cur.fetchall()]
    return {"columns": cols, "rows": rows} if rows else None


def archive(conn, user_id: str, layer: str, *, tables: dict[str, Any] | None = None,
            files: dict[str, str] | None = None, key: bytes | None = None) -> dict[str, Any]:
    """Gem en fortrydelseskopi i CALLERENS transaktion (atomisk med sletningen).

    Returnerer ALTID en status: ``{"saved": True, "archive_id": ...}`` eller
    ``{"saved": False, "reason": "no_content" | "key_unavailable"}``. Uden nøgle arkiveres
    ALDRIG i klartekst — og kalderen skal bære ``key_unavailable`` videre til brugeren:
    en sletning uden kopi er ikke fortrydelig, og den må ikke se ud som om den er.
    Payload krypteres med ejerens nøgle (``key`` hentet i kalderen FØR transaktionen — get_user_key læser DB).
    Arkivet bærer indhold, og uden kryptering ville en member få en læsbar kopi af sine krypterede filer i
    7 dage (Opus' review 4fb1a7fb3, fund 3).
    """
    tables = {k: v for k, v in (tables or {}).items() if v}
    files = {k: v for k, v in (files or {}).items() if v}
    if not user_id or not (tables or files):
        return {"saved": False, "reason": "no_content"}
    if key is None:
        return {"saved": False, "reason": "key_unavailable"}
    ensure_table(conn)
    purge_expired(conn)
    now = _now()
    archive_id = f"undo-{uuid.uuid4().hex}"
    payload = json.dumps({"tables": tables, "files": files}, ensure_ascii=False)
    conn.execute(
        f"INSERT INTO {_TABLE}(archive_id,user_id,layer,payload_json,created_at,expires_at) VALUES (?,?,?,?,?,?)",
        (archive_id, user_id, layer, _encrypt_payload(payload, key),
         _iso(now), _iso(now + timedelta(days=UNDO_DAYS))))
    return {"saved": True, "archive_id": archive_id}


class DeletionStopped(RuntimeError):
    """Almindelig sletning stoppet FØR datatab: den krævede krypterede fortrydelseskopi kunne ikke sikres.

    ``reason`` er en fast kode: ``key_unavailable`` | ``read_failed`` | ``archive_failed`` |
    ``write_failed`` | ``commit_failed``. Kalderens transaktion ruller tilbage, så intet er slettet.
    """

    def __init__(self, reason: str, *, layer: str = "", detail: str = "") -> None:
        self.reason = str(reason or "archive_failed")
        self.layer = str(layer or "")
        self.detail = str(detail or "")
        parts = [f"sletning stoppet: fortrydelseskopien kunne ikke sikres ({self.reason})"]
        if self.layer:
            parts.append(f"lag {self.layer}")
        if self.detail:
            parts.append(self.detail)
        super().__init__(" — ".join(parts))


def archive_or_stop(conn, user_id: str, layer: str, *, tables: dict[str, Any] | None = None,
                    files: dict[str, str] | None = None, key: bytes | None = None) -> dict[str, Any]:
    """Arkivér i kalderens transaktion — eller STOP før datatab.

    Returnerer ``{"saved": True, ...}`` eller ``{"saved": False, "reason": "no_content"}`` (indholdet er
    VERIFICERET tomt). Kaster ``DeletionStopped`` ved manglende nøgle eller arkiveringsfejl; kalderens
    transaktion ruller tilbage, så intet er slettet. Aldrig klartekst-fallback og aldrig videre uden kopi.
    """
    try:
        undo = archive(conn, user_id, layer, tables=tables, files=files, key=key)
    except Exception as exc:
        raise DeletionStopped("archive_failed", layer=layer,
                              detail=f"{type(exc).__name__}: {exc}") from exc
    if undo.get("saved"):
        return undo
    reason = str(undo.get("reason") or "archive_failed")
    if reason == "no_content":
        return undo
    raise DeletionStopped(reason, layer=layer)


def _has_table(conn) -> bool:
    return bool(conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (_TABLE,)).fetchone())


def purge_expired(conn, now: datetime | None = None) -> int:
    """Fjern kopier hvis 7 dage er gået. Kaldes ved hver arkivering/fortryd og kan kaldes af en planlægger."""
    if not _has_table(conn):
        return 0
    return int(conn.execute(f"DELETE FROM {_TABLE} WHERE expires_at <= ?", (_iso(now or _now()),)).rowcount or 0)


def purge_user(conn, user_id: str) -> int:
    """ENDELIG sletning: fjern ALLE kopier for brugeren straks og ophæv resten af fortrydelsesperioden."""
    if not user_id or not _has_table(conn):
        return 0
    return int(conn.execute(f"DELETE FROM {_TABLE} WHERE user_id=?", (user_id,)).rowcount or 0)


def pending_for(conn, user_id: str, now: datetime | None = None) -> list[dict[str, str]]:
    if not _has_table(conn):
        return []
    rows = conn.execute(
        f"SELECT archive_id, layer, created_at, expires_at FROM {_TABLE} WHERE user_id=? AND expires_at > ? "
        "ORDER BY created_at", (user_id, _iso(now or _now()))).fetchall()
    return [{"archive_id": r[0], "layer": r[1], "created_at": r[2], "expires_at": r[3]} for r in rows]


def restore_user(user_id: str, *, now: datetime | None = None) -> dict[str, Any]:
    """Fortryd: genindsæt arkiverede base-rækker/filer (``INSERT OR IGNORE``, overskriver aldrig nyere data).

    Udløbne kopier fjernes i stedet for at blive genskabt. Endeligt slettede brugere har intet arkiv.
    Flaget ``account_deletion_paused`` læses IKKE her. Invaliderer ejerens prompt-cacher efter forsøget —
    også ved delvise fejl: er noget genskabt, må en gammel cache ikke overleve."""
    from core.services.account_data_controls import invalidate_owner_caches, require_cache_epoch_bump
    require_cache_epoch_bump(user_id)   # pre-bump-gate: fejler den, afbryd FOER mutationen
    with owner_restore_lock(user_id):
        try:
            out = _restore_user_rows(user_id, now=now)
        except Exception:  # ukendt udfald: raekker/filer kan vaere genskabt undervejs → invalider foer fejlen gives videre
            invalidate_owner_caches(user_id)
            raise
    out.update(invalidate_owner_caches(user_id))
    return out


def _restore_user_rows(user_id: str, *, now: datetime | None = None) -> dict[str, Any]:
    from core.runtime.db import connect
    key = encryption_key(user_id)   # FØR transaktionen: get_user_key læser DB
    restored: dict[str, int] = {}
    files_restored: list[str] = []
    failed_files: list[str] = []
    pending: list[tuple[str, dict[str, Any], dict[str, str]]] = []
    with connect() as conn:
        if not _has_table(conn):
            return {"restored": restored, "files": files_restored, "expired_removed": 0}
        # Uden nøgle kan krypterede kopier ikke læses. Fejl FØR nogen mutation — også purge_expired —
        # så arkivet står urørt og kan gendannes når nøglen er tilbage.
        if key is None and conn.execute(
                f"SELECT 1 FROM {_TABLE} WHERE user_id=? AND payload_json LIKE ? LIMIT 1",
                (user_id, _ENC_PREFIX + "%")).fetchone():
            return {"status": "error", "error": "undo_key_unavailable",
                    "restored": {}, "files": [], "expired_removed": 0}
        removed = purge_expired(conn, now)
        rows = conn.execute(
            f"SELECT archive_id, payload_json FROM {_TABLE} WHERE user_id=? ORDER BY created_at", (user_id,)).fetchall()
        for archive_id, payload_json in rows:
            payload = json.loads(_decrypt_payload(payload_json, key))
            for table, spec in (payload.get("tables") or {}).items():
                if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
                    continue
                cols = spec["columns"]
                sql = (f"INSERT OR IGNORE INTO '{table}' ({','.join(chr(34) + c + chr(34) for c in cols)}) "
                       f"VALUES ({','.join('?' for _ in cols)})")
                for r in spec["rows"]:
                    restored[table] = restored.get(table, 0) + int(conn.execute(sql, [_dec(v) for v in r]).rowcount or 0)
            # Filer skrives EFTER commit: workspace_crypto kan åbne en nested pooled connect(), som ruller den ydre
            # transaktion tilbage (samme fælde som beskrevet i user_erasure_jobs.account_blocked).
            pending.append((archive_id, payload, dict(payload.get("files") or {})))
        conn.commit()
    # Arkivrækken slettes FØRST når alle dens filer er gendannet eller sprunget over (filen har nyere indhold).
    # En fejlet filskrivning må ikke tabe fortrydelseskopien: rækken beholdes da med kun de resterende filer,
    # så et genforsøg kan skrive dem (tabel-delen er idempotent via INSERT OR IGNORE).
    # Ejer-låsen (restore_user) serialiserer os mod samtidig sletning, inkl. endelig: en final
    # delete kan ikke purgere arkivet mens vi genskaber. Derfor ingen post-check og ingen
    # antagelse om at en manglende arkivrække betyder endelig sletning.
    for archive_id, payload, files in pending:
        remaining: dict[str, str] = {}
        for path, text in files.items():
            outcome = _restore_file(path, text)
            if outcome == "restored":
                files_restored.append(path)
            elif outcome == "failed":
                remaining[path] = text
                failed_files.append(path)
        with connect() as conn:
            if not remaining:
                conn.execute(f"DELETE FROM {_TABLE} WHERE archive_id=?", (archive_id,))
            else:
                rest = dict(payload)
                rest["files"] = remaining
                raw = json.dumps(rest, ensure_ascii=False)
                conn.execute(f"UPDATE {_TABLE} SET payload_json=? WHERE archive_id=?",
                             (_encrypt_payload(raw, key) if key is not None else raw, archive_id))
            conn.commit()
    out: dict[str, Any] = {"restored": restored, "files": files_restored, "expired_removed": removed}
    if failed_files:
        out["status"] = "partial"
        out["failed_files"] = failed_files
    return out


def _restore_file(path: str, text: str) -> str:
    """Skriv kun hvis filen i dag er tom/mangler — fortryd må aldrig overskrive nyere indhold.

    Returnerer ``"restored"`` (skrevet), ``"skipped"`` (filen har nyere indhold) eller ``"failed"``
    (skrivningen kunne ikke gennemføres — arkivrækken skal bevares til et genforsøg).

    Skrivningen går gennem ``write_restored_text_for_path`` (no-clobber): navnet claim'es atomisk
    via os.link, så en ejerfil skrevet samtidig aldrig overskrives, og der slettes aldrig en fil
    vi ikke selv har oprettet. En TOM fil (sletningens efterladte MEMORY.md) overtages — kun hvis
    den stadig er tom; har ejeren skrevet indhold, vinder ejerens fil.
    """
    from pathlib import Path
    from core.services.workspace_crypto import read_text_for_path, write_restored_text_for_path
    p = Path(path)
    try:
        if (read_text_for_path(p) or "").strip():
            return "skipped"
    except Exception:  # ulaeselig/udekrypterbar fil: intet arkiveret indhold at beskytte; skrivningen nedenfor afgoer
        pass
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
    except Exception:  # kan ikke oprette mappen = intet arkiv; kalderen faar "failed"
        return "failed"
    try:
        write_restored_text_for_path(p, text)
        return "restored"
    except FileExistsError:  # navnet er taget: filen har indhold, eller blev skrevet samtidig
        try:
            if (read_text_for_path(p) or "").strip():
                return "skipped"
        except Exception:  # ulaeselig fil: den lades urørt og arkivrækken bevares til genforsøg
            pass
        return "failed"
    except Exception:  # skrivefejl = intet arkiv; kalderen faar "failed"
        return "failed"


# ── Fil-fjernelse bundet til den arkiverede version (Codex 27/12-2026) ──────
#
# Sletningen fjernede før filen ved navn efter arkiv-committen. Skrev ejeren en
# ny fil i mellemrummet (eller inde i selve os.remove-kaldet), forsvandt hans nye
# data, og fortrydelsen gav den gamle version. Her frigives navnet ved en atomisk
# rename til en karantæne-sti, og FØRST derefter efterprøves den flyttede fils
# rå bytes mod arkivets fingerprint. Matcher de ikke, lægges filen tilbage med
# os.link (no-clobber) — intet nyt indhold overskrives.

def _hash_file(path: str | os.PathLike) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def file_fingerprint(path: str | os.PathLike) -> str | None:
    """SHA-256 af filens rå bytes, eller None hvis den ikke kan læses."""
    try:
        return _hash_file(path)
    except OSError:  # ulaeselig/forsvundet fil: intet fingerprint at binde fjernelsen til
        return None


def archive_fingerprints(paths: list[str]) -> dict[str, str]:
    """Fingerprint for hver eksisterende variant (plaintext og ``.enc``) af de logiske stier."""
    out: dict[str, str] = {}
    for p in paths:
        for cand in (p, p + ".enc"):
            fp = file_fingerprint(cand)
            if fp is not None:
                out[cand] = fp
    return out


def _quarantine_path(path: str) -> str:
    return os.path.join(os.path.dirname(path),
                        f".{os.path.basename(path)}.slettes-{uuid.uuid4().hex[:12]}")


def _restore_quarantine(quarantine: str, target: str) -> str:
    """Læg den flyttede fil tilbage på ``target`` uden at overskrive noget."""
    try:
        os.link(quarantine, target)   # no-clobber: fejler hvis navnet er taget
    except OSError:  # navnet er optaget igen (eller link naegtet): filen bliver i karantænen
        return "kept_quarantine"
    try:
        os.remove(quarantine)
    except OSError:  # hårdt link findes på target; karantænen er kun endnu et navn
        pass
    return "kept"


def remove_archived_file(path: str | os.PathLike, expected_sha256: str | None) -> str:
    """Fjern KUN den version af ``path`` der blev arkiveret.

    ``expected_sha256=None`` betyder «ikke arkiveret» → filen røres ikke. Returnerer
    ``"deleted"``, ``"absent"``, ``"kept"`` (nyere indhold lagt tilbage),
    ``"kept_quarantine"`` (navnet blev taget igen; filen ligger i karantæne-stien)
    eller ``"failed"``.
    """
    p = str(path)
    if expected_sha256 is None:
        return "kept"
    if not os.path.lexists(p):
        return "absent"
    quarantine = _quarantine_path(p)
    try:
        os.rename(p, quarantine)
    except FileNotFoundError:  # forsvandt mellem opslag og rename: intet at fjerne
        return "absent"
    except OSError:  # mappen naegtede flytningen: filen står urørt
        return "failed"
    try:
        if file_fingerprint(quarantine) != expected_sha256:
            return _restore_quarantine(quarantine, p)
        try:
            os.remove(quarantine)
        except OSError:  # karantænen kunne ikke fjernes: data ligger i arkivet, men status er ikke «deleted»
            return "failed"
        return "deleted"
    except Exception:  # uventet fejl efter flytningen: læg filen tilbage før fejlen går videre
        _restore_quarantine(quarantine, p)
        raise


def remove_file_now(path: str | os.PathLike) -> str:
    """Endelig sletning uden fortrydelse: navnet frigives atomisk og filen slettes."""
    p = str(path)
    if not os.path.lexists(p):
        return "absent"
    quarantine = _quarantine_path(p)
    try:
        os.rename(p, quarantine)
    except FileNotFoundError:  # forsvandt mellem opslag og rename: intet at fjerne
        return "absent"
    except OSError:  # mappen naegtede flytningen: filen står urørt
        return "failed"
    try:
        os.remove(quarantine)
    except OSError:  # kunne ikke fjerne karantænen: filen ligger i karantæne-stien
        return "failed"
    return "deleted"


# ── Crash-recovery for karantæne-rester (Codex 27/12-2026) ───────────────────
#
# Afbrydes processen mellem rename og remove, bliver den arkiverede fil liggende
# som ``.<basename>.slettes-<id>`` i ejerens mappe. En senere sletning af samme
# sti skal rydde resten; navnet bærer stien, så opslaget rammer kun rester af
# PRÆCIS den fil der slettes nu — aldrig en blind glob i mappen.

def _quarantine_prefix(path: str) -> str:
    return f".{os.path.basename(path)}.slettes-"


def _leftover_quarantines(path: str) -> list[str]:
    directory = os.path.dirname(path) or "."
    prefix = _quarantine_prefix(path)
    try:
        names = os.listdir(directory)
    except OSError:  # mappen findes ikke eller kan ikke læses: ingen rester at finde
        return []
    return sorted(os.path.join(directory, n) for n in names if n.startswith(prefix))


def recover_leftover_quarantines(paths: list[str], *, final: bool = False,
                                 fingerprints: dict[str, str] | None = None) -> dict[str, int]:
    """Ryd rester efter en afbrudt tidligere sletning af de præcise stier.

    Ved endelig sletning fjernes resten. Ved almindelig sletning fjernes den kun
    hvis dens bytes matcher arkivets fingerprint; ellers lægges den tilbage på
    den ledige sti (no-clobber), så nyere ejerdata bevares.
    """
    removed = restored = failed = 0
    fps = fingerprints or {}
    seen: set[str] = set()
    for raw in paths:
        p = str(raw)
        for q in _leftover_quarantines(p):
            if q in seen:
                continue
            seen.add(q)
            if final:
                try:
                    os.remove(q)
                    removed += 1
                except OSError:  # karantænen kunne ikke fjernes: resten staar tilbage
                    failed += 1
                continue
            expected = fps.get(p)
            if expected is not None and file_fingerprint(q) == expected:
                try:
                    os.remove(q)
                    removed += 1
                except OSError:  # karantænen kunne ikke fjernes: resten staar tilbage
                    failed += 1
            elif not os.path.lexists(p):
                if _restore_quarantine(q, p) == "kept":
                    restored += 1
                else:
                    failed += 1
            else:  # nyere indhold end arkivet, og den levende sti er optaget: filen bliver liggende
                failed += 1
    return {"removed": removed, "restored": restored, "failed": failed}
