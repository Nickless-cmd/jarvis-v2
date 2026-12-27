"""P1: sletning må kun fjerne den version der blev arkiveret (Codex 27/12-2026).

Efter arkiv-committen — eller inde i selve fjernelsen — kan ejeren skrive en ny
fil. Den version der fjernes skal være den arkiverede: en nyere ejerfil skal
blive liggende urørt, svaret må ikke melde den som cleared, og fortrydelsen må
ikke overskrive den med den gamle version.

Dækker begge filformater (klartekst og .enc), begge veje (delete_layer og
delete_all med _PREARCHIVED) og både identitets- og daglige filer.
"""
from __future__ import annotations

import os
from pathlib import Path
from uuid import uuid4

import pytest


def _assert_isolated(tmp_path) -> None:
    from core.runtime import db_core

    dbp = Path(db_core.DB_PATH).resolve()
    if Path(tmp_path).resolve() not in dbp.parents:
        raise AssertionError(f"testen er ikke isoleret: db_core.DB_PATH={dbp} ligger ikke under {tmp_path}")


@pytest.fixture(params=["plaintext", "encrypted"])
def format_flag(request, monkeypatch):
    if request.param == "encrypted":
        monkeypatch.setenv("JARVISX_ENCRYPT_WORKSPACES", "1")
    else:
        monkeypatch.delenv("JARVISX_ENCRYPT_WORKSPACES", raising=False)
    return request.param


@pytest.fixture
def owner(isolated_runtime, tmp_path, monkeypatch, format_flag):
    _assert_isolated(tmp_path)
    from core.runtime import workspace_paths
    from core.services import keyring_store

    monkeypatch.setattr(workspace_paths, "_jarvis_home", lambda: tmp_path / "jhome")
    monkeypatch.setattr(keyring_store, "_keyring", lambda: None)

    from core.identity import user_db

    uid = user_db.create_user(
        email=f"p1v-{uuid4().hex[:8]}@example.test", name="V",
        password="password123",  # pragma: allowlist secret — syntetisk testbruger
    )["user_id"]

    from core.runtime.workspace_paths import workspace_dir
    from core.services.workspace_crypto import write_text_for_path

    ws = Path(workspace_dir(uid))
    (ws / "memory" / "daily").mkdir(parents=True, exist_ok=True)
    write_text_for_path(ws / "MEMORY.md", "gammel-husk")
    write_text_for_path(ws / "USER.md", "gammel-bruger")
    write_text_for_path(ws / "memory" / "daily" / "2026-12-01.md", "gammel-dag")
    return {"uid": uid, "ws": ws}


def _identity_result(result: dict, layer: str) -> dict:
    if layer == "all":
        return next(r for r in result["results"] if r["layer"] == "identity")
    return result


@pytest.mark.parametrize("layer", ["identity", "all"])
def test_nyere_ejerfil_efter_arkivering_bevares(owner, format_flag, monkeypatch, layer):
    from core.services import account_data_controls as adc, deletion_undo, workspace_crypto

    uid, ws = owner["uid"], owner["ws"]
    memory = ws / "MEMORY.md"
    real_archive = deletion_undo.archive_or_stop

    def archive_then_owner_writes(conn, user_id, layer_name, **kw):
        res = real_archive(conn, user_id, layer_name, **kw)
        if layer_name == "identity":
            workspace_crypto.write_text_for_path(memory, "ny-husk")
        return res

    monkeypatch.setattr(deletion_undo, "archive_or_stop", archive_then_owner_writes)

    result = adc.delete_all(uid) if layer == "all" else adc.delete_layer(uid, "identity")
    identity_result = _identity_result(result, layer)

    assert (workspace_crypto.read_text_for_path(memory) or "") == "ny-husk"
    assert "MEMORY.md" in identity_result["failed"]
    assert "MEMORY.md" not in identity_result["cleared"]

    deletion_undo.restore_user(uid)
    assert (workspace_crypto.read_text_for_path(memory) or "") == "ny-husk"


@pytest.mark.parametrize("layer", ["identity", "all"])
def test_nyere_ejerfil_skrevet_ind_i_sletningen_bevares(owner, format_flag, monkeypatch, layer):
    from core.services import account_data_controls as adc, workspace_crypto

    uid, ws = owner["uid"], owner["ws"]
    memory = ws / "MEMORY.md"
    enc = ws / "MEMORY.md.enc"
    real_remove = os.remove
    wrote = {"done": False}

    def remove_with_owner_write(path, *args, **kwargs):
        if not wrote["done"] and str(path).startswith(str(ws)) and not memory.exists() and not enc.exists():
            wrote["done"] = True
            workspace_crypto.write_text_for_path(memory, "ny-husk")
        return real_remove(path, *args, **kwargs)

    monkeypatch.setattr(os, "remove", remove_with_owner_write)

    adc.delete_all(uid) if layer == "all" else adc.delete_layer(uid, "identity")
    assert wrote["done"], "hooken skulle have skrevet en ny ejerfil under sletningen"
    assert (workspace_crypto.read_text_for_path(memory) or "") == "ny-husk"


def test_ny_daglig_fil_efter_arkivering_bevares(owner, format_flag, monkeypatch):
    from core.services import account_data_controls as adc, deletion_undo, workspace_crypto

    uid, ws = owner["uid"], owner["ws"]
    daily = ws / "memory" / "daily" / "2026-12-01.md"
    real_archive = deletion_undo.archive_or_stop

    def archive_then_owner_writes(conn, user_id, layer_name, **kw):
        res = real_archive(conn, user_id, layer_name, **kw)
        if layer_name == "identity":
            workspace_crypto.write_text_for_path(daily, "ny-dag")
        return res

    monkeypatch.setattr(deletion_undo, "archive_or_stop", archive_then_owner_writes)

    result = adc.delete_layer(uid, "identity")
    assert (workspace_crypto.read_text_for_path(daily) or "") == "ny-dag"
    assert result.get("daily_files_failed", 0) >= 1


def _quarantines(folder: Path, name: str) -> list[Path]:
    return sorted(p for p in folder.iterdir() if p.name.startswith(f".{name}") and ".slettes-" in p.name)


@pytest.mark.parametrize("target", ["MEMORY.md", "USER.md", "daily"])
def test_afbrudt_sletning_efter_rename_ryddes_af_final(owner, format_flag, monkeypatch, target):
    from core.services import account_data_controls as adc

    uid, ws = owner["uid"], owner["ws"]
    folder = ws / "memory" / "daily" if target == "daily" else ws
    name = "2026-12-01.md" if target == "daily" else target
    real_rename = os.rename

    def rename_then_crash(src, dst, *a, **kw):
        result = real_rename(src, dst, *a, **kw)
        if str(dst).startswith(str(folder)) and os.path.basename(str(dst)).startswith(f".{name}"):
            raise KeyboardInterrupt("syntetisk processtop efter rename")
        return result

    monkeypatch.setattr(os, "rename", rename_then_crash)
    with pytest.raises(KeyboardInterrupt):
        adc.delete_layer(uid, "identity")
    monkeypatch.setattr(os, "rename", real_rename)
    assert _quarantines(folder, name), "afbrudt sletning skulle efterlade en karantænefil"

    adc.delete_all(uid, final=True)
    assert not _quarantines(folder, name), "final skulle rydde karantæne-resten"


def test_karantaene_med_nyere_ejerdata_gendannes_ved_almindelig_sletning(owner, format_flag):
    from core.services import account_data_controls as adc, workspace_crypto

    uid, ws = owner["uid"], owner["ws"]
    memory = ws / "MEMORY.md"
    enc = ws / "MEMORY.md.enc"
    # Efterladt karantæne fra en afbrudt sletning: ejerens nyere indhold, intet levende navn.
    for cand in (memory, enc):
        if cand.exists():
            cand.unlink()
    leftover = ws / f".MEMORY.md.slettes-{'a' * 12}"
    leftover.write_text("nyere-ejerdata", encoding="utf-8")

    adc.delete_layer(uid, "identity")

    assert not leftover.exists()
    assert (workspace_crypto.read_text_for_path(memory) or "") == "nyere-ejerdata"
