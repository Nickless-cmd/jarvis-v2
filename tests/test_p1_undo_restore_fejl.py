"""P1 fortrydelsesarkiv: en fejlet filskrivning må ikke tabe fortrydelseskopien.

Regressionsværn for fund 26/12-2026 (GPT/Opus-review af deploy-kandidaten 9ca5a728a): `_restore_user_rows`
slettede arkivrækken og committede FØR filerne blev skrevet. Fejlede en filskrivning (fx read-only
workspace-mappe), var kopien væk og filindholdet tabt — og svaret så ud som en almindelig fortryd.
Nu bevares rækken med kun de resterende filer, svaret siger ``partial`` + ``failed_files``, og et
genforsøg gendanner resten (INSERT OR IGNORE gør tabel-delen idempotent).
"""
from __future__ import annotations

import asyncio
import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

from pathlib import Path
import pytest


def _archive_rows(uid: str) -> list[tuple[str, str, str, str]]:
    from core.runtime.db_core import connect
    with connect() as c:
        if not c.execute("SELECT 1 FROM sqlite_master WHERE name='deletion_undo_archive'").fetchone():
            return []
        return [tuple(r) for r in c.execute(
            "SELECT archive_id, payload_json, created_at, expires_at FROM deletion_undo_archive "
            "WHERE user_id=? ORDER BY created_at", (uid,))]


def _arkiver(uid: str, files: dict[str, str]) -> str:
    from core.runtime import db as _dbmod
    from core.runtime.db_core import connect
    from core.services import deletion_undo

    _dbmod.init_db()
    key = deletion_undo.encryption_key(uid)
    assert key is not None
    with connect() as conn:
        res = deletion_undo.archive(conn, uid, "identity", files=files, key=key)
        conn.commit()
    assert res["saved"] is True, res
    return res["archive_id"]


def test_fejlet_filskrivning_bevarer_arkivraekken_og_genforsog_gendanner(isolated_runtime, tmp_path):
    from core.services import deletion_undo
    from core.services.deletion_undo import _decrypt_payload

    uid = "undo-fejl-ejer"
    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    memory = ws / "MEMORY.md"
    user = ws / "USER.md"
    memory.write_text("v1-hemmeligt", encoding="utf-8")
    user.write_text("v1-bruger", encoding="utf-8")
    archive_id = _arkiver(uid, {str(memory): "v1-hemmeligt", str(user): "v1-bruger"})
    key = deletion_undo.encryption_key(uid)
    before = _archive_rows(uid)
    # Efterlign sletningen: MEMORY.md står tilbage som tom fil, USER.md er væk.
    memory.write_text("", encoding="utf-8")
    user.unlink()

    # Ægte OS-fejl: mappen kan ikke oprette nye filer (den eksisterende tomme fil kan stadig skrives).
    os.chmod(ws, 0o500)
    try:
        first = deletion_undo.restore_user(uid)
    finally:
        os.chmod(ws, 0o700)

    assert first.get("status") == "partial", first
    # Begge filer fejler: atomisk skrivning laver temp-fil i den låste mappe, så også MEMORY.md rammes.
    assert set(first.get("failed_files")) == {str(memory), str(user)}, first
    assert not user.exists()
    rows = _archive_rows(uid)
    assert [r[0] for r in rows] == [archive_id], "arkivrækken må ikke slettes når en fil fejlede"
    assert rows[0][2:] == before[0][2:], "oprindeligt created_at/expires_at skal stå uændret"
    assert rows[0][1].startswith("enc:v1:"), "den bevarede række skal fortsat være krypteret"
    payload = json.loads(_decrypt_payload(rows[0][1], key))
    assert set(payload["files"]) == {str(memory), str(user)}, "begge filer skal stå i kopien"

    again = deletion_undo.restore_user(uid)
    assert again.get("status") != "error", again
    # MEMORY.md står stadig som en TOM fil: den er ejerens (kan være en åben fd), så
    # gendannelsen må ikke overtage navnet — filen forbliver tom og arkivrækken bevares.
    assert memory.read_text(encoding="utf-8") == ""
    assert user.read_text(encoding="utf-8") == "v1-bruger"
    assert [r[0] for r in _archive_rows(uid)] == [archive_id]


def test_nyere_indhold_overskrives_ikke_og_arkivraekken_slettes(isolated_runtime, tmp_path):
    from core.services import deletion_undo

    uid = "undo-nyere-ejer"
    ws = tmp_path / "ws-ny"
    ws.mkdir(parents=True, exist_ok=True)
    memory = ws / "MEMORY.md"
    memory.write_text("v1-gammelt", encoding="utf-8")
    _arkiver(uid, {str(memory): "v1-gammelt"})
    memory.write_text("v2-nyt", encoding="utf-8")

    out = deletion_undo.restore_user(uid)
    assert out.get("status") != "partial", out
    assert memory.read_text(encoding="utf-8") == "v2-nyt"
    assert out["files"] == []
    assert _archive_rows(uid) == []


def test_account_restore_api_returnerer_partial_og_failed_files(isolated_runtime, tmp_path, monkeypatch):
    from apps.api.jarvis_api.routes import account
    from core.services import deletion_undo

    uid = "undo-api-ejer"
    ws = tmp_path / "ws-api"
    ws.mkdir(parents=True, exist_ok=True)
    user = ws / "USER.md"
    user.write_text("v1", encoding="utf-8")
    _arkiver(uid, {str(user): "v1"})
    user.unlink()

    os.chmod(ws, 0o500)
    try:
        monkeypatch.setattr(account, "current_context_snapshot", lambda: {"user_id": uid})
        out = asyncio.run(account.account_restore())
    finally:
        os.chmod(ws, 0o700)
    assert out["status"] == "partial", out
    assert out["failed_files"] == [str(user)]


def test_review_failed_remainder_persist_keeps_original_encrypted_copy(isolated_runtime, tmp_path, monkeypatch):
    from core.services import deletion_undo as du

    uid = "undo-restpersist-ejer"
    target = tmp_path / "USER.md"
    archive_id = _arkiver(uid, {str(target): "original-content"})
    before = _archive_rows(uid)

    def failed_restore(path, text):
        assert str(path) == str(target)
        return "failed"

    def failed_encrypt(payload, key):
        raise OSError("synthetic remainder persist failure")

    with monkeypatch.context() as patch:
        patch.setattr(du, "_restore_file", failed_restore)
        patch.setattr(du, "_encrypt_payload", failed_encrypt)
        with pytest.raises(OSError, match="remainder persist failure"):
            du.restore_user(uid)
    after = _archive_rows(uid)
    assert after == before
    assert after[0][0] == archive_id and after[0][1].startswith("enc:v1:")
    assert not target.exists()
    du.restore_user(uid)
    assert target.read_text(encoding="utf-8") == "original-content"
    assert _archive_rows(uid) == []


def test_review_two_simultaneous_restores_leave_one_complete_file(isolated_runtime, tmp_path):
    """To samtidige restores serialiseres af ejer-låsen: én komplet fil, nul arkivrækker.

    Barrièren ligger i de to workers FØR det offentlige kald — en barrière inde i
    ``_restore_file`` ville tvinge et overlap som låsen netop forhindrer.
    """
    from core.services import deletion_undo as du

    uid = "undo-two-restores-ejer"
    target = tmp_path / "USER.md"
    _arkiver(uid, {str(target): "complete-content"})
    barrier = threading.Barrier(2)

    def worker():
        barrier.wait(timeout=10)
        return du.restore_user(uid)

    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(worker)
        b = pool.submit(worker)
        a.result(timeout=15)
        b.result(timeout=15)
    assert target.read_text(encoding="utf-8") == "complete-content"
    assert _archive_rows(uid) == []


def test_review_tom_fil_er_ejerens_og_overtages_ikke(isolated_runtime, tmp_path):
    """Codex' tre prøver (27/12-2026): en TOM fil er ejerens — den kan være en åben fd ejeren
    skriver til. Gendannelsen må ikke frigive navnet og linke sin egen inode, for så tabes
    ejerens skriv. Arkivrækken bevares i stedet til genforsøg."""
    import os
    from core.services import deletion_undo as du

    for navn, handling in (
        ("replace_foer_unlink", lambda t, fd: os.replace(_tmp_med(t, "EJER-NY"), t)),
        ("fd_skriv_ved_guard", lambda t, fd: os.write(fd, b"EJER-SKREV")),
        ("fd_skriv_efter_retur", lambda t, fd: os.write(fd, b"EJER-EFTER")),
    ):
        uid = f"undo-tom-{navn}"
        target = tmp_path / f"MEMORY-{navn}.md"
        target.write_text("", encoding="utf-8")
        _arkiver(uid, {str(target): "ARKIV-INDHOLD"})
        fd = os.open(target, os.O_RDWR)
        try:
            du.restore_user(uid)
            handling(target, fd)
            assert target.read_bytes() != b"ARKIV-INDHOLD", navn
            assert target.read_bytes().startswith(b"EJER"), navn
        finally:
            os.close(fd)
        assert _archive_rows(uid), f"{navn}: arkivrækken skal bevares til genforsøg"


def _tmp_med(target, tekst):
    from pathlib import Path
    tmp = Path(target).parent / f"{Path(target).name}.owner.tmp"
    tmp.write_text(tekst, encoding="utf-8")
    return tmp


def test_review_partial_retry_does_not_extend_original_seven_day_window(isolated_runtime, tmp_path, monkeypatch):
    from core.services import deletion_undo as du

    uid = "undo-window-ejer"
    target = tmp_path / "USER.md"
    _arkiver(uid, {str(target): "original-content"})
    original = _archive_rows(uid)[0]
    expires = datetime.fromisoformat(original[3])
    with monkeypatch.context() as patch:
        patch.setattr(du, "_restore_file", lambda path, text: "failed")
        out = du.restore_user(uid, now=expires - timedelta(days=1))
    assert out["status"] == "partial"
    assert _archive_rows(uid)[0][3] == original[3]
    du.restore_user(uid, now=expires + timedelta(seconds=1))
    assert not target.exists()
    assert _archive_rows(uid) == []


def test_review_owner_creates_target_before_link(isolated_runtime, tmp_path, monkeypatch):
    """Ejerens fil oprettet lige før publish-linket: no-clobber fejler (EEXIST), ejerens indhold står."""
    import os
    from core.services import deletion_undo as du

    uid = "undo-owner-before-link"
    target = tmp_path / "USER.md"
    _arkiver(uid, {str(target): "archive"})
    real_link = os.link
    seen = []

    def competing_create(src, dst, *args, **kwargs):
        if Path(dst) == target:
            with target.open("x", encoding="utf-8") as f:
                f.write("new owner version")
            seen.append(True)
        return real_link(src, dst, *args, **kwargs)

    monkeypatch.setattr(os, "link", competing_create)
    du.restore_user(uid)
    assert seen
    assert target.read_text(encoding="utf-8") == "new owner version"


def test_review_completed_restore_before_second_entry(isolated_runtime, tmp_path, monkeypatch):
    """Den anden restore starter mens den første har skrevet filen: låsen holder den ude til den
    første er færdig, og den anden finder intet arkiv. Slut: komplet fil, tomt arkiv."""
    from core.services import deletion_undo as du

    uid = "undo-completed-entry"
    target = tmp_path / "USER.md"
    _arkiver(uid, {str(target): "complete-content"})
    written = threading.Event()
    release = threading.Event()
    real_restore_file = du._restore_file

    def pause_after_write(path, text):
        result = real_restore_file(path, text)
        if result == "restored":
            written.set()
            assert release.wait(15)
        return result

    monkeypatch.setattr(du, "_restore_file", pause_after_write)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(du.restore_user, uid)
        second = None
        try:
            assert written.wait(10)
            second = pool.submit(du.restore_user, uid)
        finally:
            release.set()
        first.result(timeout=10)
        second.result(timeout=10)
    assert target.read_text(encoding="utf-8") == "complete-content"
    assert _archive_rows(uid) == []
