"""P1 — syntetiske review-tests af ejerskab, afledt sletning og fortrydelse.

Retained/growth kræver entydigt run-ejerbevis og konsistent work_id. Køen bruger
payload.user_id, og nye grafkanter bruger owner_user_id. Rækker uden sikker
relation bevares som negative kontroller. Ingen model eller produktionsdata.
"""
from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest

import importlib.util
import sys


def _load_verification_helpers():
    """Indlæs søsterfilen ved sti (uafhængigt af pytests importmode og af en evt. `tests`-pakke i site-packages)."""
    name = "_opus_p1_verification_helpers"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name("test_p1_deletion_verification_opus.py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


_V = _load_verification_helpers()
_assert_isolated, _embedding_rows, _make_owner, _message_rows, _scan, _seed, _seed_layers, two_owners = (
    _V._assert_isolated, _V._embedding_rows, _V._make_owner, _V._message_rows, _V._scan, _V._seed, _V._seed_layers, _V.two_owners)


def _archive_rows(uid):
    """Antal fortrydelseskopier. Tabellen oprettes først ved første arkivering: «findes ikke» = 0, enhver anden læsefejl fejler testen."""
    import sqlite3
    from core.runtime.db_core import connect

    with connect() as c:
        try:
            return c.execute("SELECT COUNT(*) FROM deletion_undo_archive WHERE user_id=?", (uid,)).fetchone()[0]
        except sqlite3.OperationalError as e:
            if "no such table" in str(e):
                return 0
            raise


def _seed_linked(o, tag):
    """Rækker der HAR en dokumenteret ejer-relation, plus en uforbundet negativ kontrol."""
    from core.runtime.db_core import connect

    run = f"run-{tag}-{uuid4().hex[:8]}"
    rec = f"brn-{tag}-{uuid4().hex[:8]}"
    now = "2026-12-26T12:00:00+00:00"
    with connect() as c:
        _seed(c, "private_brain_records", record_id=rec, summary=f"linket {o.marker}-lbrn", user_id=o.uid, run_id=run, session_id=o.sid, created_at=now, updated_at=now)
        _seed(c, "private_retained_memory_records", record_id=f"ret-{uuid4().hex}", retained_value=f"linket {o.marker}-lret", run_id=run, work_id="", created_at=now)
        _seed(c, "private_growth_notes", record_id=f"gro-{uuid4().hex}", lesson=f"linket {o.marker}-lgro", run_id=run, work_id="", created_at=now)
        _seed(c, "memory_write_queue", queue_id=f"q-{uuid4().hex}", payload_json=json.dumps({"user_id": o.uid, "t": f"{o.marker}-lque"}), created_at=now)
        _seed(c, "memory_entities", name_canonical=f"{o.marker}-lent-a", name_display="a")
        _seed(c, "memory_entities", name_canonical=f"{o.marker}-lent-b", name_display="b")
        ids = [r[0] for r in c.execute("SELECT id FROM memory_entities WHERE name_canonical LIKE ?", (f"{o.marker}-lent-%",)).fetchall()]
        # PRODUCENTENS form (målt af Jarvis 26/12): evidence er en fri label «memory.md::<overskrift>», aldrig et record_id; ejer-bindingen er kolonnen owner_user_id.
        # (Min tidligere seeding evidence=<record_id> var en form producenten aldrig skriver — grøn på en død sti.)
        _seed(c, "memory_edges", src_id=ids[0], dst_id=ids[1], relation="r", evidence=f"memory.md::overskrift-{o.marker}", weight=1.0, created_at=now, owner_user_id=o.uid)
        # negativ kontrol: ingen ejer-relation
        _seed(c, "private_retained_memory_records", record_id=f"ret-{uuid4().hex}", retained_value=f"uforbundet {o.marker}-uret", run_id=f"orphan-{uuid4().hex[:6]}", work_id="", created_at=now)
        _seed(c, "memory_write_queue", queue_id=f"q-{uuid4().hex}", payload_json=json.dumps({"t": f"{o.marker}-uque"}), created_at=now)
        c.commit()
    return rec


@pytest.fixture
def linked_owners(two_owners):
    victim, control, vb, cb = two_owners
    _seed_linked(victim, "v"); _seed_linked(control, "c")
    return victim, control, vb, cb


def _tags_present(owner, suffixes):
    t, _f = _scan(owner.marker, owner.uid)
    from core.runtime.db_core import connect
    out = {}
    with connect() as c:
        for s in suffixes:
            n = 0
            for (tbl,) in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' AND name!='deletion_undo_archive'").fetchall():
                try:
                    cols = [r[1] for r in c.execute(f'PRAGMA table_info("{tbl}")') if (r[2] or "").upper() in ("TEXT", "", "BLOB") or "CHAR" in (r[2] or "").upper()]
                    if cols:
                        n += c.execute(f'SELECT COUNT(*) FROM "{tbl}" WHERE ' + " OR ".join(f'CAST("{k}" AS TEXT) LIKE ?' for k in cols), [f"%{owner.marker}-{s}%"] * len(cols)).fetchone()[0]
                except Exception:
                    pass
            out[s] = n
    return out


LINKED = ("lbrn", "lret", "lgro", "lque", "lent-a", "lent-b")
UNLINKED = ("uret", "uque")


def test_linked_derived_layers_are_removed_unlinked_rows_stay_and_control_is_intact(linked_owners):
    from core.services import account_data_controls as adc

    victim, control, vb, cb = linked_owners
    adc.delete_all(victim.uid)
    v, c = _tags_present(victim, LINKED + UNLINKED), _tags_present(control, LINKED + UNLINKED)
    assert {k: v[k] for k in LINKED} == {k: 0 for k in LINKED}, v           # dokumenteret ejer-relation → slettet
    assert {k: v[k] for k in UNLINKED} == {k: 1 for k in UNLINKED}, v       # ingen relation → ikke slettet på gæt (dokumenteret UNRESOLVED)
    assert all(c[k] >= 1 for k in LINKED + UNLINKED), c                     # kontrol-ejeren uberørt i alle lag


def test_ordinary_deletion_archives_for_7_days_and_restore_returns_base_layers_only(two_owners):
    from core.runtime.db_core import connect
    from core.services import account_data_controls as adc
    from core.services import deletion_undo as du

    victim, control, vb, cb = two_owners
    adc.delete_all(victim.uid); adc.delete_all(control.uid)
    with connect() as c:
        rows = c.execute("SELECT layer, created_at, expires_at FROM deletion_undo_archive WHERE user_id=? ORDER BY layer", (victim.uid,)).fetchall()
        crows = c.execute("SELECT COUNT(*) FROM deletion_undo_archive WHERE user_id=?", (control.uid,)).fetchone()[0]
    assert sorted(r[0] for r in rows) == ["brain", "identity", "senses", "sessions"]
    for _l, created, expires in rows:
        assert datetime.fromisoformat(expires) - datetime.fromisoformat(created) == timedelta(days=7)       # udløb = sletningstidspunkt + 7 dage (bogstaveligt 7, ikke modulets egen konstant)
    assert crows == 4
    res = du.restore_user(victim.uid)
    assert res["restored"].get("chat_messages") == 1 and res["restored"].get("private_brain_records") == 1 and res["restored"].get("sensory_memories") == 1
    assert _message_rows(victim.sid) == 1
    t, _f = _scan(victim.marker, victim.uid)
    assert "session_summaries" not in t and _embedding_rows(vb) == 0         # afledte lag genopbygges IKKE af fortryd (dokumenteret)
    with connect() as c:
        assert c.execute("SELECT COUNT(*) FROM deletion_undo_archive WHERE user_id=?", (control.uid,)).fetchone()[0] == 4    # kontrol-ejerens kopi uberørt af victims fortryd


def test_review_write_permission_error_keeps_encrypted_undo_copy_for_retry(two_owners, monkeypatch):
    from core.runtime.db_core import connect
    from core.runtime.workspace_paths import workspace_dir
    from core.services import account_data_controls as adc, deletion_undo as du, workspace_crypto

    victim, control, *_ = two_owners
    target = Path(workspace_dir(victim.uid)) / "USER.md"
    adc.delete_all(victim.uid)
    with connect() as conn:
        before = conn.execute(
            "SELECT archive_id, payload_json, expires_at FROM deletion_undo_archive WHERE user_id=?",
            (victim.uid,),
        ).fetchall()
    assert before and all(row[1].startswith("enc:v1:") for row in before)
    real_write = workspace_crypto.write_restored_text_for_path

    def deny_target(path, text):
        if Path(path) == target:
            raise PermissionError("synthetic archive restore write denied")
        return real_write(path, text)

    with monkeypatch.context() as patch:
        patch.setattr(workspace_crypto, "write_restored_text_for_path", deny_target)
        du.restore_user(victim.uid)
    assert not target.exists() or not target.read_text().strip()
    with connect() as conn:
        remaining = conn.execute(
            "SELECT archive_id, payload_json, expires_at FROM deletion_undo_archive WHERE user_id=?",
            (victim.uid,),
        ).fetchall()
    assert remaining, "a failed file write consumed the only encrypted undo copy"
    assert all(row[1].startswith("enc:v1:") for row in remaining)
    assert {row[2] for row in remaining}.issubset({row[2] for row in before})
    assert du.restore_user(victim.uid)["files"]
    assert target.exists() and target.read_text().strip()


def test_review_interrupted_write_cannot_consume_truncated_file_as_newer(two_owners, monkeypatch):
    from core.runtime.workspace_paths import workspace_dir
    from core.services import account_data_controls as adc, deletion_undo as du, workspace_crypto

    victim, *_ = two_owners
    target = Path(workspace_dir(victim.uid)) / "USER.md"
    original = target.read_text(encoding="utf-8")
    adc.delete_all(victim.uid)
    assert _archive_rows(victim.uid) > 0
    import os
    real_link = os.link

    def interrupted(src, dst, *args, **kwargs):
        if Path(dst) == target:
            assert Path(src).parent == target.parent
            Path(src).write_bytes(Path(src).read_bytes()[:4])
            raise SystemExit("synthetic process stop before publish link")
        return real_link(src, dst, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(os, "link", interrupted)
        with pytest.raises(SystemExit):
            du.restore_user(victim.uid)
    assert not target.exists() or not target.read_text().strip()
    assert _archive_rows(victim.uid) > 0
    du.restore_user(victim.uid)  # a fresh process would retry from the same durable DB and file
    assert target.read_text(encoding="utf-8") == original


@pytest.mark.parametrize("restore_first", [True, False])
def test_review_final_delete_wins_in_both_orders(two_owners, restore_first):
    """Endelig sletning vinder i begge rækkefølger — serialiseret af ejer-låsen.

    restore→final: final purger arkivet og sletter filen bagefter.
    final→restore: restore finder intet arkiv og skriver intet.
    (Erstatter den synkrone genindtræden fra _restore_file, som låsen gør umulig.)
    """
    from core.runtime.workspace_paths import workspace_dir
    from core.services import account_data_controls as adc, deletion_undo as du

    victim, *_ = two_owners
    target = Path(workspace_dir(victim.uid)) / "USER.md"
    adc.delete_all(victim.uid)
    assert _archive_rows(victim.uid) > 0
    if restore_first:
        du.restore_user(victim.uid)
        adc.delete_all(victim.uid, final=True)
    else:
        adc.delete_all(victim.uid, final=True)
        du.restore_user(victim.uid)
    assert _archive_rows(victim.uid) == 0
    assert not target.exists() or not target.read_text(encoding="utf-8").strip()


def test_review_newer_owner_file_wins_race_after_restore_read(two_owners, monkeypatch):
    from core.runtime.workspace_paths import workspace_dir
    from core.services import account_data_controls as adc, deletion_undo as du, workspace_crypto

    victim, *_ = two_owners
    target = Path(workspace_dir(victim.uid)) / "USER.md"
    adc.delete_all(victim.uid)
    newer = "owner's newer content"
    real_read = workspace_crypto.read_text_for_path
    triggered = False

    def stale_read(path):
        nonlocal triggered
        if Path(path) == target and not triggered:
            triggered = True
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(newer, encoding="utf-8")
            return ""  # the restore observed absence just before the owner wrote
        return real_read(path)

    with monkeypatch.context() as patch:
        patch.setattr(workspace_crypto, "read_text_for_path", stale_read)
        du.restore_user(victim.uid)
    assert triggered
    assert target.read_text(encoding="utf-8") == newer


def test_expired_copy_is_not_restored_and_expiry_runs_only_on_archive_or_restore(two_owners):
    """Udløb måles fra sletningstidspunktet: sæt `expires_at` i fortiden → fortryd gendanner intet og fjerner kopien. MEN: ingen planlægger kalder
    `purge_expired` (se separat test) — kopier uden en senere arkiv-/fortryd-handling bliver liggende efter de 7 dage."""
    from core.runtime.db_core import connect
    from core.services import account_data_controls as adc
    from core.services import deletion_undo as du

    victim, control, vb, cb = two_owners
    adc.delete_all(victim.uid)
    with connect() as c:
        c.execute("UPDATE deletion_undo_archive SET expires_at=? WHERE user_id=?", ((datetime.now(UTC) - timedelta(days=1)).isoformat(timespec="seconds"), victim.uid)); c.commit()
        assert c.execute("SELECT COUNT(*) FROM deletion_undo_archive WHERE user_id=?", (victim.uid,)).fetchone()[0] == 4      # udløbet men stadig der: ingen selv-oprydning
    res = du.restore_user(victim.uid)
    assert res["restored"] == {} and res["expired_removed"] == 4 and _message_rows(victim.sid) == 0


def test_something_outside_deletion_undo_calls_purge_expired():
    """INVARIANT (rettet efter 9dced3ebf): udløbne kopier fjernes af en planlagt opgave (retention-sweep), ikke kun ved arkivering/fortryd."""
    import subprocess
    root = Path(__file__).resolve().parents[1]
    out = subprocess.run(["grep", "-rn", "--include=*.py", "-E", r"purge_expired", "core", "apps", "scripts"], cwd=root, capture_output=True, text=True).stdout
    assert [l for l in out.splitlines() if not l.startswith("core/services/deletion_undo.py") and "tests/" not in l]


def test_retention_sweep_removes_only_expired_copies_and_leaves_other_owners_and_fresh_copies(two_owners):
    """Adfærd (ikke kun grep): efter 7 dage fjerner `run_retention_sweep` den udløbne kopi; en frisk kopi og kontrol-ejerens er uberørt. Sweepen er selv-throttlende (max 1×/døgn),
    så fjernelsen sker op til ét døgn efter fristen — målt her med force=True."""
    from core.runtime.db_core import connect
    from core.services import account_data_controls as adc
    from core.services.retention import run_retention_sweep

    victim, control, vb, cb = two_owners
    adc.delete_all(victim.uid); adc.delete_all(control.uid)
    with connect() as c:
        c.execute("UPDATE deletion_undo_archive SET expires_at=? WHERE user_id=?", ((datetime.now(UTC) - timedelta(days=1)).isoformat(timespec="seconds"), victim.uid)); c.commit()
    assert _archive_rows(victim.uid) == 4
    run_retention_sweep(force=True)
    assert _archive_rows(victim.uid) == 0 and _archive_rows(control.uid) == 4


def test_undo_archive_payload_is_encrypted_with_the_owners_key_and_other_owners_key_cannot_open_it(two_owners):
    """INVARIANT (fund 3 rettet i 9dced3ebf): payload er `enc:v1:`-krypteret; markøren findes ikke i klartekst; ejerens nøgle åbner den, en anden ejers nøgle gør ikke."""
    from core.runtime.db_core import connect
    from core.services import account_data_controls as adc
    from core.services import deletion_undo as du

    victim, control, vb, cb = two_owners
    adc.delete_all(victim.uid)
    with connect() as c:
        payloads = [r[0] for r in c.execute("SELECT payload_json FROM deletion_undo_archive WHERE user_id=?", (victim.uid,)).fetchall()]
    assert len(payloads) == 4 and all(p.startswith("enc:v1:") and victim.marker not in p for p in payloads)
    assert any(victim.marker in du._decrypt_payload(p, du.encryption_key(victim.uid)) for p in payloads)       # ejerens nøgle åbner
    with pytest.raises(Exception):
        du._decrypt_payload(payloads[0], du.encryption_key(control.uid))                                    # en anden ejers nøgle gør ikke


def test_invariant_key_backend_failure_stops_deletion_before_data_loss(two_owners):
    """Uden ejerens nøgle STOPPER almindelig sletning FØR datatab (26/12-2026-mandatet) og arkiverer intet i klartekst."""
    from unittest import mock
    from core.services import account_data_controls as adc
    from core.services import deletion_undo
    from core.services import keyring_store

    victim, control, vb, cb = two_owners
    with mock.patch.object(keyring_store, "get_user_key", side_effect=RuntimeError("syntetisk nøgle-backend nede")):
        with pytest.raises(deletion_undo.DeletionStopped):
            adc.delete_all(victim.uid)
    assert _archive_rows(victim.uid) == 0
    assert _message_rows(victim.sid) == 1 and _embedding_rows(vb) == 1   # intet slettet


def test_invariant_ordinary_deletion_without_undo_copy_stops_before_data_loss(two_owners):
    from unittest import mock
    from core.services import account_data_controls as adc
    from core.services import deletion_undo
    from core.services import keyring_store

    victim, control, vb, cb = two_owners
    with mock.patch.object(keyring_store, "get_user_key", side_effect=RuntimeError("syntetisk nøgle-backend nede")):
        with pytest.raises(deletion_undo.DeletionStopped):
            adc.delete_all(victim.uid)
    assert _message_rows(victim.sid) == 1


def test_final_deletion_removes_the_undo_archive_immediately_and_voids_the_period(two_owners):
    from core.runtime.db_core import connect
    from core.services import account_data_controls as adc
    from core.services import data_erasure as de

    victim, control, vb, cb = two_owners
    adc.delete_all(victim.uid); adc.delete_all(control.uid)                # almindelig sletning først: 4 kopier hver
    r = de.erase_user(victim.uid, mode="hard")                              # endelig sletning
    with connect() as c:
        assert c.execute("SELECT COUNT(*) FROM deletion_undo_archive WHERE user_id=?", (victim.uid,)).fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM deletion_undo_archive WHERE user_id=?", (control.uid,)).fetchone()[0] == 4
    from core.services import deletion_undo as du
    assert du.restore_user(victim.uid)["restored"] == {}                    # intet at fortryde efter endelig sletning
    assert _message_rows(victim.sid) == 0


def test_registered_account_hard_erasure_erases_data_but_still_reports_the_key_backend_stop(isolated_runtime, tmp_path):
    """Rigtig konto (users-række): data i alle lag ryddes, kontoen bevares, og resultatet RAPPORTERER stadig `key_backend_provenance_unknown` (data_erased=True).
    Sikkerhedsstoppet gælder nu konto-række/nøgler — ikke længere data-lagene. Kontrol-ejeren (registreret) er intakt."""
    _assert_isolated(tmp_path)
    import numpy as np
    from core.identity import user_db, users
    from core.services import data_erasure as de
    from core.services import semantic_memory as sm
    from core.services.chat_sessions import append_chat_message, get_or_create_named_session

    def mk(tag):
        u = user_db.create_user(email=f"{tag}-{uuid4().hex[:6]}@example.test", name=tag, password="synthetic-password")  # pragma: allowlist secret
        users.add_user(discord_id=u["user_id"], name=tag, workspace=u["workspace"])
        sid = f"p1r-{uuid4().hex}"; get_or_create_named_session(sid, tag)
        mk_ = f"zq{tag}{uuid4().hex[:8]}"
        append_chat_message(session_id=sid, role="user", content=f"jeg vil have {mk_}", user_id=u["user_id"], workspace_name=u["workspace"])
        SimpleOwner = _V.SimpleOwner
        return SimpleOwner(u["user_id"], u["workspace"], sid, mk_)

    victim, control = mk("rv"), mk("rc")
    mv = sm._memory_model_version(); dim = 3072 if "openai" in mv else 768
    _seed_layers(victim, dim, mv); _seed_layers(control, dim, mv)
    r = de.erase_user(victim.uid, mode="hard")
    assert r["status"] == "error" and r["error"] == "key_backend_provenance_unknown" and r.get("data_erased") is True
    assert _message_rows(victim.sid) == 0 and _message_rows(control.sid) == 1
    t, _f = _scan(victim.marker, victim.uid)
    assert not ({"session_summaries", "private_brain_records", "sensory_memories", "agent_memory_summaries", "memory_embeddings"} & set(t)), t
    assert user_db.db.get_user_row(victim.uid)                                # kontoen bevares (fail-closed på nøgler)
    ct, _cf = _scan(control.marker, control.uid)
    assert {"session_summaries", "private_brain_records", "sensory_memories", "memory_embeddings"} <= set(ct)


def test_delete_all_final_purges_the_undo_archive_by_itself_without_the_generic_sweep(two_owners):
    """`delete_all(final=True)` skal selv rydde arkivet (purge_user) — uafhængigt af den generiske user_id-fejning i erase_user, som ellers ville dække over en defekt."""
    from core.runtime.db_core import connect
    from core.services import account_data_controls as adc

    victim, control, vb, cb = two_owners
    adc.delete_all(victim.uid); adc.delete_all(control.uid)
    r = adc.delete_all(victim.uid, final=True)
    assert r["final"] is True and r["undo_archive_purged"] >= 4 or r["undo_archive_purged"] == 4
    with connect() as c:
        assert c.execute("SELECT COUNT(*) FROM deletion_undo_archive WHERE user_id=?", (victim.uid,)).fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM deletion_undo_archive WHERE user_id=?", (control.uid,)).fetchone()[0] == 4


def test_final_flag_archives_nothing(two_owners):
    """Endelig sletning må ikke OPRETTE en fortrydelseskopi."""
    from core.runtime.db_core import connect
    from core.services import account_data_controls as adc

    victim, control, vb, cb = two_owners
    adc.delete_all(victim.uid, final=True)
    assert _archive_rows(victim.uid) == 0
    assert _message_rows(victim.sid) == 0


def _registered_owner(tag):
    from core.identity import user_db, users
    from core.services.chat_sessions import append_chat_message, get_or_create_named_session
    SimpleOwner = _V.SimpleOwner

    u = user_db.create_user(email=f"{tag}-{uuid4().hex[:6]}@example.test", name=tag, password="synthetic-password")  # pragma: allowlist secret
    users.add_user(discord_id=u["user_id"], name=tag, workspace=u["workspace"])
    sid = f"p1p-{uuid4().hex}"; get_or_create_named_session(sid, tag); mk = f"zq{tag}{uuid4().hex[:8]}"
    append_chat_message(session_id=sid, role="user", content=f"jeg vil have {mk}", user_id=u["user_id"], workspace_name=u["workspace"])
    return SimpleOwner(u["user_id"], u["workspace"], sid, mk)


def test_pause_flag_stops_hard_erasure_of_a_registered_account_before_any_irreversible_step(isolated_runtime, tmp_path, monkeypatch):
    """INVARIANT (fund 1 rettet i 9dced3ebf): med `account_deletion_paused` sat returnerer `erase_user(hard)` `deletion_paused` FØR noget irreversibelt:
    ingen rækker i nogen lag er slettet, samtaler står, kontoen er ikke tombstonet. (Positiv kontrol: uden flaget sletter den.)"""
    _assert_isolated(tmp_path)
    from core.identity import user_db
    from core.services import data_erasure as de
    from core.services import semantic_memory as sm

    o = _registered_owner("pz")
    mv = sm._memory_model_version(); dim = 3072 if "openai" in mv else 768
    vb = _seed_layers(o, dim, mv)
    before = set(_scan(o.marker, o.uid)[0])
    monkeypatch.setenv("JARVIS_ACCOUNT_DELETION_PAUSED", "1")
    r = de.erase_user(o.uid, mode="hard")
    assert r["status"] == "error" and r["error"] == "deletion_paused"
    assert set(_scan(o.marker, o.uid)[0]) == before and _embedding_rows(vb) == 1 and _message_rows(o.sid) == 1
    assert not dict(user_db.db.get_user_row(o.uid)).get("deleted_at")
    monkeypatch.delenv("JARVIS_ACCOUNT_DELETION_PAUSED")
    r2 = de.erase_user(o.uid, mode="hard")                                   # positiv kontrol: uden flaget sker sletningen
    assert r2.get("data_erased") is True and _message_rows(o.sid) == 0


# ───────────────────── Efter Codex d406ba17a: humør-/mental-model-laget, ejerens egen cache, 7-dages-grænsen, id-strenge ─────────────────────

def _visible_run(owner_uid, run=None):
    from core.runtime.db_core import connect

    run = run or f"mrun-{uuid4().hex[:10]}"
    with connect() as c:
        c.execute("INSERT INTO visible_runs (run_id, lane, provider, model, status, finished_at, user_id) VALUES (?, 'chat', 'synthetic', 'synthetic', 'completed', '2026-12-26', ?)", (run, owner_uid))
        c.commit()
    return run


def _mood_seed(owner, tag, *, run="bound", when=None):
    """Mood-række. run='bound' → ejerbevist (visible_runs-link til ejeren); '' → ubunden; ellers en given run-id."""
    from core.runtime.db_core import connect
    from core.runtime.db_cognitive import _ensure_cognitive_user_emotional_states_table

    run_id = _visible_run(owner.uid) if run == "bound" else run
    with connect() as c:
        _ensure_cognitive_user_emotional_states_table(c)
        c.execute("INSERT INTO cognitive_user_emotional_states (state_id, detected_mood, confidence, evidence, user_message_preview, response_adjustment, run_id, created_at) "
                  "VALUES (?, ?, 0.9, '', ?, ?, ?, ?)",
                  (f"mood-{uuid4().hex}", f"frustreret-{owner.marker}-{tag}", f"besked {owner.marker}-{tag}", f"juster {owner.marker}-{tag}", run_id, when or datetime.now(UTC).isoformat()))
        c.commit()
    return run_id


def _in_prompt(owner_tag_marker, text, transcript):
    return owner_tag_marker in text or owner_tag_marker in transcript


def test_invariant_mood_is_owner_bound_both_directions_and_newest_unbound_row_shows_for_nobody(two_owners):
    """INVARIANT (Codex 23f5f31a0/1281071e4, `cognitive_mood_owner_reader`): hver ejers EGEN ejerbevidste mood-række vises i egen prompt og IKKE i den andens — begge retninger — og den NYESTE
    række uden bevist ejer (run_id tom) vises for ingen. Tekst og transcript måles hver for sig. (Ejer-bevis = `visible_runs`-link, som i Codex' egne tests.)"""
    _assemble, _cold = _V._assemble, _V._cold
    victim, control, vb, cb = two_owners
    _mood_seed(victim, "bv", when="2026-12-26T10:00:00+00:00"); _mood_seed(control, "bc", when="2026-12-26T10:00:01+00:00")
    _mood_seed(victim, "unb", run="", when="2026-12-26T10:00:09+00:00")           # nyeste, ubunden
    for first, second in ((victim, control), (control, victim)):
        _cold()
        t, tr = _assemble(first, first.sid)
        mine_tag = "bv" if first is victim else "bc"; other_tag = "bc" if first is victim else "bv"
        assert f"{first.marker}-{mine_tag}" in t                                         # positiv: egen bundne mood (Codex' reader viser den nyeste bundne for ejeren)
        assert f"{second.marker}-{other_tag}" not in t and f"{second.marker}-{other_tag}" not in tr
        assert f"{victim.marker}-unb" not in t and f"{victim.marker}-unb" not in tr    # ubunden nyeste række: ingen


def test_invariant_mood_run_linked_to_two_owners_shows_for_neither(two_owners):
    """INVARIANT: en mood-række hvis run er bevist af TO forskellige ejere (visible_runs for den ene, private_brain_records for den anden) er modstridende → vises for ingen."""
    from core.runtime.db_core import connect
    _assemble, _cold = _V._assemble, _V._cold
    victim, control, vb, cb = two_owners
    run = f"conf-{uuid4().hex[:8]}"
    _visible_run(victim.uid, run)
    with connect() as c:
        c.execute("INSERT INTO private_brain_records (record_id, run_id, user_id, created_at, updated_at, summary) VALUES (?,?,?,?,?,?)", (f"b-{uuid4().hex}", run, control.uid, "2026-12-26", "2026-12-26", "x"))
        c.commit()
    _mood_seed(victim, "conf", run=run, when="2026-12-26T10:00:09+00:00")
    for who in (victim, control):
        _cold()
        t, tr = _assemble(who, who.sid)
        assert f"{victim.marker}-conf" not in t and f"{victim.marker}-conf" not in tr


def test_invariant_cognitive_state_cache_key_is_owner_scoped_when_data_changes_between_builds(two_owners):
    """INVARIANT (fanger en cognitive_state-cache-nøgle uden ejer): offeret bygger (bunden mood V, cachet under offerets nøgle); kontrol-ejeren får en NYERE egen BUNDEN mood-række og bygger.
    Ejer-nøglet cache ⇒ kontrol-ejerens prompt viser sin egen mood og IKKE offerets cachede. Cognitive-cachen ryddes kun ÉN gang i starten."""
    from core.services.cognitive_state_assembly import invalidate_cognitive_state_cache
    _assemble, _cold = _V._assemble, _V._cold
    victim, control, vb, cb = two_owners
    _cold(); invalidate_cognitive_state_cache()
    _mood_seed(victim, "m1", when="2026-12-26T10:00:00+00:00")
    _assemble(victim, victim.sid)
    _V._clear_turn_cache(); _V._clear_frame_cache(); _V._clear_timed_surface_cache()
    _mood_seed(control, "m2", when="2026-12-26T10:00:05+00:00")
    t, tr = _assemble(control, control.sid)
    assert f"{control.marker}-m2" in t
    assert f"{victim.marker}-m1" not in t


def test_7_day_boundary_is_measured_from_deletion_time_to_the_second(two_owners):
    """Grænsen: kopien kan fortrydes til sekundet FØR deletion+7d; på og efter grænsen er den udløbet og fjernes (ikke gendannet)."""
    from datetime import datetime, timedelta
    from core.runtime.db_core import connect
    from core.services import account_data_controls as adc
    from core.services import deletion_undo as du

    victim, control, vb, cb = two_owners
    adc.delete_all(victim.uid)
    with connect() as c:
        created, expires = c.execute("SELECT MIN(created_at), MAX(expires_at) FROM deletion_undo_archive WHERE user_id=?", (victim.uid,)).fetchone()
    exp = datetime.fromisoformat(expires)
    assert exp - datetime.fromisoformat(created) <= timedelta(days=7, seconds=2) and exp - datetime.fromisoformat(created) >= timedelta(days=7) - timedelta(seconds=2)
    r_before = du.restore_user(victim.uid, now=exp - timedelta(seconds=1))
    assert r_before["restored"].get("chat_messages") == 1 and _message_rows(victim.sid) == 1            # 1 s før: fortrydes
    adc.delete_all(victim.uid)                                                                             # slet igen (ny kopi, ny frist)
    with connect() as c:
        exp2 = datetime.fromisoformat(c.execute("SELECT MAX(expires_at) FROM deletion_undo_archive WHERE user_id=?", (victim.uid,)).fetchone()[0])
    r_at = du.restore_user(victim.uid, now=exp2)
    assert r_at["restored"] == {} and r_at["expired_removed"] >= 1 and _message_rows(victim.sid) == 0    # PÅ grænsen: udløbet (`expires_at <= now`)


def test_restore_requires_the_same_id_string_used_at_deletion_no_alias_resolution(two_owners):
    """MÅLING (alias/kanonisk id): arkivet nøgles på den id-streng sletningen blev kaldt med; `restore_user` med en ANDEN streng (fx kanonisk i stedet for ekstern) finder intet og
    siger det ikke. Ægte alias-tabeller er IKKE testet her; ruten `POST /account/restore` bruger sessionens uid, så mismatch opstår hvis sletning og fortryd kører under forskellige id'er."""
    from core.services import account_data_controls as adc
    from core.services import deletion_undo as du

    victim, control, vb, cb = two_owners
    adc.delete_all(victim.uid)
    other_form = victim.uid.replace("p1v", "cec4")                         # en anden streng for «samme» person
    r = du.restore_user(other_form)
    assert r["restored"] == {} and r["files"] == [] and _message_rows(victim.sid) == 0
    assert du.restore_user(victim.uid)["restored"].get("chat_messages") == 1


def test_in_flight_conductor_frame_built_before_a_deletion_is_never_published_under_the_new_epoch(isolated_runtime):
    """RACE (in-flight build): en ramme-opbygning der STARTER før sletningen og afsluttes efter, må ikke publiceres under den nye epoch (ellers forgifter den næste prompt).
    Deterministisk: builderen holdes på en Event; sletningens epoch-bump sker midt i; efter frigivelse må ingen cache-post indeholde den gamle ramme, og næste kald bygger frisk."""
    import threading
    from core.identity import workspace_context as wc
    from core.services import runtime_cognitive_conductor as rcc
    from core.services.prompt_assembly_runtime import invalidate_owner_prompt_caches

    uid = f"inflight-{uuid4().hex[:8]}"
    entered, release = threading.Event(), threading.Event()
    calls = []
    orig = rcc._build_cognitive_frame_uncached

    def fake(*a, **k):
        calls.append(1)
        if len(calls) == 1:
            entered.set(); release.wait(timeout=20)
            return {"marker": "STALE-PRE-DELETION"}
        return {"marker": "FRESH"}

    rcc._build_cognitive_frame_uncached = fake
    out = {}
    try:
        with rcc._FRAME_CACHE_LOCK:
            rcc._FRAME_CACHE.clear()

        def worker():
            tok = wc.set_context(workspace_name=f"ws-{uid}", user_id=uid, role="member")
            try:
                out["first"] = rcc.build_cognitive_frame()
            finally:
                wc.reset_context(tok)

        t = threading.Thread(target=worker, daemon=True); t.start()
        assert entered.wait(timeout=10)
        invalidate_owner_prompt_caches(uid)                                        # «sletningen» bumper epoch midt i opbygningen
        release.set(); t.join(timeout=20); assert not t.is_alive()
        with rcc._FRAME_CACHE_LOCK:
            published = [v[1].get("marker") for v in rcc._FRAME_CACHE.values()]
        assert "STALE-PRE-DELETION" not in published, published                   # den gamle ramme er ikke publiceret
        tok = wc.set_context(workspace_name=f"ws-{uid}", user_id=uid, role="member")
        try:
            nxt = rcc.build_cognitive_frame()
        finally:
            wc.reset_context(tok)
        assert nxt.get("marker") == "FRESH"                                         # næste kald bygger frisk
        assert out["first"].get("marker") != "STALE-PRE-DELETION" or out["first"] == {}   # den afbrudte opbygning leverer ikke den gamle ramme som svar
    finally:
        rcc._build_cognitive_frame_uncached = orig
        release.set()


def test_invariant_failed_pre_bump_aborts_the_deletion_before_any_mutation(two_owners):
    """INVARIANT (Jarvis 73375311a, `require_cache_epoch_bump`): kan epoch-markøren ikke SKRIVES FØR sletningen, afbrydes `delete_all` med `CacheEpochGateError` uden at røre data —
    ingen række slettet, ingen fortrydelseskopi, og den slettede ejers varme prompt er konsistent med de uændrede data (ingen halv sletning bag en gammel cache)."""
    from unittest import mock
    from core.services import account_data_controls as adc
    from core.services import prompt_assembly_runtime as par   # `from … import bump_…` binder en KOPI i dette modul: patch DER
    victim, control, vb, cb = two_owners
    before = set(_scan(victim.marker, victim.uid)[0])
    with mock.patch.object(par, "bump_owner_prompt_cache_epoch", side_effect=RuntimeError("syntetisk skrivefejl")):
        with pytest.raises(adc.CacheEpochGateError):
            adc.delete_all(victim.uid)
    assert set(_scan(victim.marker, victim.uid)[0]) == before and _message_rows(victim.sid) == 1 and _embedding_rows(vb) == 1
    assert _archive_rows(victim.uid) == 0


def test_invariant_failed_post_bump_after_mutation_is_reported_as_unresolved_not_hidden(two_owners):
    """INVARIANT: lykkes pre-bump men fejler post-bump (efter sletningen), rapporterer resultatet `cache_invalidation_unresolved=True` + fejlteksten — ikke skjult og ikke som fail-closed."""
    from unittest import mock
    from core.services import account_data_controls as adc
    from core.services import prompt_assembly_runtime as par
    victim, control, vb, cb = two_owners
    real, calls = par.bump_owner_prompt_cache_epoch, {"n": 0}

    def flaky(uid):
        calls["n"] += 1
        if calls["n"] >= 2:
            raise RuntimeError("syntetisk post-bump-fejl")
        return real(uid)

    with mock.patch.object(par, "bump_owner_prompt_cache_epoch", flaky):
        res = adc.delete_all(victim.uid)
    assert res["cache_invalidated"] is False and res["cache_invalidation_unresolved"] is True and "post-bump" in res["cache_invalidation_error"]
    assert _message_rows(victim.sid) == 0                                    # sletningen er sket


# ───────────────────── Retained: ÉT fælles ejerbevis for læsning og sletning (ambiguous / work_id alene / modstrid) ─────────────────────

def _ret_row(conn, run, work, tag, *, when="2026-12-26T12:00:09+00:00"):
    _V._seed(conn, "private_retained_memory_records", record_id=f"ret-{uuid4().hex}", retained_value=tag, run_id=run, work_id=work, created_at=when)


def _retained_cases(a, b):
    """Fire rækker for ejer A (run_id er UNIQUE i laget, så hver række har sin egen run): ren, tvetydig, work_id-alene, modstrid."""
    from core.runtime.db_core import connect

    ra, rb, amb, wo, conf = (f"{k}-{uuid4().hex[:6]}" for k in ("ra", "rb", "amb", "wo", "conf"))
    with connect() as c:
        for run, owner in ((ra, a.uid), (rb, b.uid), (amb, a.uid), (conf, a.uid)):
            c.execute("INSERT INTO visible_runs (run_id, lane, provider, model, status, finished_at, user_id) VALUES (?, 'chat', 'synthetic', 'synthetic', 'completed', '2026-12-26', ?)", (run, owner))
        c.execute("INSERT INTO private_brain_records (record_id, run_id, user_id, created_at, updated_at, summary) VALUES (?,?,?,?,?,?)", (f"b-{uuid4().hex}", amb, b.uid, "2026-12-26", "2026-12-26", "x"))
        _ret_row(c, ra, "", f"{a.marker}-R-own")                                 # ren: kun A's bevis
        _ret_row(c, amb, "", f"{a.marker}-R-amb")                                # tvetydig: A via visible_runs OG B via brain
        _ret_row(c, wo, ra, f"{a.marker}-R-workalone")                           # work_id ALENE: run `wo` har intet ejer-bevis; work_id = A's run (bar)
        _ret_row(c, conf, f"visible-work:{rb}", f"{a.marker}-R-conflict")        # modstrid: run→A, work_id→B's run
        c.commit()


def _retained_shown(uid):
    from core.services.retained_owner_reader import recent_owner_retained_records

    return sorted(r["retained_value"].split("-R-")[-1] for r in recent_owner_retained_records(uid, limit=50) if "-R-" in r["retained_value"])


def _retained_left(marker):
    from core.runtime.db_core import connect

    with connect() as c:
        return sorted(r[0].split("-R-")[-1] for r in c.execute("SELECT retained_value FROM private_retained_memory_records WHERE retained_value LIKE ?", (f"%{marker}-R-%",)).fetchall())


def test_invariant_retained_reader_shows_only_a_single_proven_consistent_owner(two_owners):
    """INVARIANT (læseren, Codex + run_owner_proof): kun den RENE række vises for sin ejer; tvetydig run, work_id-alene og modstrid vises for INGEN."""
    victim, control, vb, cb = two_owners
    _retained_cases(victim, control)
    assert _retained_shown(victim.uid) == ["own"] and _retained_shown(control.uid) == []


def test_invariant_retained_deleter_removes_only_what_the_reader_would_show_and_leaves_documented_residue(two_owners):
    """INVARIANT (Jarvis 73375311a + Codex `run_owner_proof`): sletningen fjerner KUN rækker med entydigt run-ejerbevis og konsistent work_id; tvetydig run, work_id-alene og modstrid står som rester —
    præcis de rækker læseren udelader. Kontrol-ejerens rækker uberørt."""
    from core.services import account_data_controls as adc

    victim, control, vb, cb = two_owners
    _retained_cases(victim, control)
    ctrl_before = _retained_left(control.marker)
    adc.delete_all(victim.uid)
    assert _retained_left(victim.marker) == ["amb", "conflict", "workalone"]
    assert _retained_left(control.marker) == ctrl_before


def test_invariant_deletion_result_reports_ambiguous_retained_residue_without_foreign_count(two_owners):
    import json
    from core.services import account_data_controls as adc

    victim, control, vb, cb = two_owners
    _retained_cases(victim, control)
    control_before = _retained_left(control.marker)
    res = adc.delete_all(victim.uid)
    assert _V._has_unresolved_layer(res, "private_retained_memory_records"), res
    assert _retained_left(victim.marker) == ["amb", "conflict", "workalone"]
    assert _retained_left(control.marker) == control_before
    blob = json.dumps(res, default=str)
    assert control.marker not in blob and control.uid not in blob


# ───────────────────── Growth-støtte (private_growth_notes): læsning og sletning med SAMME ejerbevis ─────────────────────

def _growth_row(conn, run, work, tag, owner_marker, *, when):
    _V._seed(conn, "private_growth_notes", record_id=f"gro-{uuid4().hex}", learning_kind="lesson", lesson=f"laering {owner_marker}-{tag}",
             mistake_signal="", helpful_signal=f"hjælp {owner_marker}-{tag}", identity_signal=f"identitet {owner_marker}-{tag}",
             run_id=run, work_id=work, created_at=when)


def _growth_cases(a, b):
    """Producenttro rækker (`work_id` tom eller `visible-work:<run_id>`) + de uønskede former. Tag `<owner>-<tag>`: own/oth (bundne, forskellige tidspunkter), unb (NYESTE, ubunden), conf (modstrid),
    wo (work_id alene), mm (run→A, work_id→B's run)."""
    from core.runtime.db_core import connect

    ra, rb, rconf, rmm = (f"{k}-{uuid4().hex[:6]}" for k in ("ga", "gb", "gconf", "gmm"))
    with connect() as c:
        for run, owner in ((ra, a.uid), (rb, b.uid), (rconf, a.uid), (rmm, a.uid)):
            c.execute("INSERT INTO visible_runs (run_id, lane, provider, model, status, finished_at, user_id) VALUES (?, 'chat', 'synthetic', 'synthetic', 'completed', '2026-12-26', ?)", (run, owner))
        c.execute("INSERT INTO private_brain_records (record_id, run_id, user_id, created_at, updated_at, summary) VALUES (?,?,?,?,?,?)", (f"b-{uuid4().hex}", rconf, b.uid, "2026-12-26", "2026-12-26", "x"))
        _growth_row(c, ra, f"visible-work:{ra}", "own", a.marker, when="2026-12-26T12:00:01+00:00")                 # A: egen, producenttro
        _growth_row(c, rb, "", "own", b.marker, when="2026-12-26T12:00:02+00:00")                                   # B: egen, work_id tom
        _growth_row(c, f"gunb-{uuid4().hex[:6]}", "", "unb", a.marker, when="2026-12-26T12:00:09+00:00")           # NYESTE, ubunden
        _growth_row(c, rconf, "", "conf", a.marker, when="2026-12-26T12:00:08+00:00")                               # modstrid
        _growth_row(c, f"gwo-{uuid4().hex[:6]}", ra, "wo", a.marker, when="2026-12-26T12:00:07+00:00")             # work_id ALENE
        _growth_row(c, rmm, f"visible-work:{rb}", "mm", a.marker, when="2026-12-26T12:00:06+00:00")                # mismatch
        c.commit()


def _as_owner(owner, call):
    from core.identity.workspace_context import reset_context, set_context

    tok = set_context(workspace_name=owner.ws, user_id=owner.uid, role="member")
    try:
        return call()
    finally:
        reset_context(tok)


def _growth_signals(owner):
    from core.services import prompt_support_signals as pss
    from core.services import visible_model_prompt as vmp

    return {"prompt_support_signals": _as_owner(owner, pss._growth_support_signal_instruction) or "",
            "visible_model_prompt": _as_owner(owner, vmp._growth_support_signal_instruction) or ""}


def test_invariant_growth_signal_shows_only_the_owners_newest_proven_row_in_both_prompt_paths_both_directions(two_owners):
    """INVARIANT (Codex cc5216ebe, `growth_owner_reader`): i begge promptstier (`prompt_support_signals` og `visible_model_prompt`) viser growth-signalet kun ejerens EGEN nyeste BEVISTE række —
    aldrig den andens, aldrig den nyeste ubundne, modstridende, work_id-alene eller mismatchende række. Begge retninger; egen positiv kontrol."""
    victim, control, vb, cb = two_owners
    _growth_cases(victim, control)
    forbidden_for_victim = [f"{victim.marker}-{t}" for t in ("unb", "conf", "wo", "mm")] + [f"{control.marker}-own"]
    for path, text in _growth_signals(victim).items():
        assert f"{victim.marker}-own" in text, (path, "egen bevist række skal vises")
        assert not any(m in text for m in forbidden_for_victim), (path, text)
    for path, text in _growth_signals(control).items():
        assert f"{control.marker}-own" in text, (path, "egen bevist række skal vises")
        assert not any(m in text for m in [f"{victim.marker}-{t}" for t in ("own", "unb", "conf", "wo", "mm")]), (path, text)


def test_invariant_growth_rows_of_another_owner_do_not_reach_the_full_prompt_or_transcript(two_owners):
    """INVARIANT: i den SAMLEDE første prompt (a.text) og transskriptionen — hver for sig — findes ingen growth-markør fra den anden ejer eller fra ubundne/modstridende/work-only/mismatch-rækker.
    (Positiv kontrol på signal-niveau ovenfor; om den samlede prompt overhovedet viser growth-signalet måles her: `own_in_full`.)"""
    _assemble, _cold = _V._assemble, _V._cold
    victim, control, vb, cb = two_owners
    _growth_cases(victim, control)
    for me, other in ((victim, control), (control, victim)):
        _cold()
        t, tr = _assemble(me, me.sid)
        bad = [f"{other.marker}-own"] + ([f"{victim.marker}-{x}" for x in ("unb", "conf", "wo", "mm")] if me is control else [])
        assert not any(m in t or m in tr for m in bad), (me.uid[:4], [m for m in bad if m in t or m in tr])
        print("GROWTH own_in_full", me.uid[:4], f"{me.marker}-own" in t)


def test_invariant_growth_deleter_leaves_documented_residue_and_spares_the_other_owner(two_owners):
    """INVARIANT (Jarvis 291a48905): growth slettes kun med samme ejerbevis som læseren; ubunden, modstrid, work-only og mismatch står som dokumenterede rester. Kontrol-ejerens række er uberørt."""
    from core.runtime.db_core import connect
    from core.services import account_data_controls as adc

    victim, control, vb, cb = two_owners
    _growth_cases(victim, control)
    adc.delete_all(victim.uid)
    with connect() as c:
        left = sorted(r[0].split("-", 1)[-1] for r in c.execute("SELECT lesson FROM private_growth_notes WHERE lesson LIKE ?", (f"%{victim.marker}-%",)).fetchall())
        ctrl = c.execute("SELECT COUNT(*) FROM private_growth_notes WHERE lesson LIKE ?", (f"%{control.marker}-own%",)).fetchone()[0]
    print("GROWTH left after delete_all(victim):", left)
    assert ctrl == 1                                                       # anden ejer uberørt
    assert not any(x.endswith("-own") for x in left)                       # egen bevist række slettes
    assert left == ["conf", "mm", "unb", "wo"]                             # rester = det læseren aldrig viser


def test_invariant_growth_deleter_removes_only_what_the_reader_would_show(two_owners):
    from core.runtime.db_core import connect
    from core.services import account_data_controls as adc

    victim, control, vb, cb = two_owners
    _growth_cases(victim, control)
    adc.delete_all(victim.uid)
    with connect() as c:
        left = sorted(r[0].rsplit("-", 1)[-1] for r in c.execute("SELECT lesson FROM private_growth_notes WHERE lesson LIKE ?", (f"%{victim.marker}-%",)).fetchall())
    assert left == ["conf", "mm", "unb", "wo"]


def test_invariant_growth_row_with_work_id_x_is_negative_control_neither_shown_nor_deleted(two_owners):
    """Negativ kontrol (Codex): en growth-række med bevist ejet run men `work_id='x'` (den gamle `_seed`-default) er hverken konsistent med producenten eller vist; den slettes heller ikke (dokumenteret rest).
    Egen positiv kontrol: producenttro række (work_id tom) vises og slettes."""
    from core.runtime.db_core import connect
    from core.services import account_data_controls as adc

    victim, control, vb, cb = two_owners
    rx, rp = f"gx-{uuid4().hex[:6]}", f"gp-{uuid4().hex[:6]}"
    with connect() as c:
        for run in (rx, rp):
            c.execute("INSERT INTO visible_runs (run_id, lane, provider, model, status, finished_at, user_id) VALUES (?, 'chat', 'synthetic', 'synthetic', 'completed', '2026-12-26', ?)", (run, victim.uid))
        _growth_row(c, rx, "x", "xneg", victim.marker, when="2026-12-26T12:00:09+00:00")   # NYESTE
        _growth_row(c, rp, "", "xpos", victim.marker, when="2026-12-26T12:00:01+00:00")
        c.commit()
    for path, text in _growth_signals(victim).items():
        assert f"{victim.marker}-xpos" in text and f"{victim.marker}-xneg" not in text, (path, text)
    adc.delete_all(victim.uid)
    with connect() as c:
        left = sorted(r[0].rsplit("-", 1)[-1] for r in c.execute("SELECT lesson FROM private_growth_notes WHERE lesson LIKE ?", (f"%{victim.marker}-x%",)).fetchall())
    assert left == ["xneg"]


def test_review_late_owner_write_survives_publish(two_owners, monkeypatch):
    """Ejerens fil skrevet samtidig med publish overlever: no-clobber-linket fejler (EEXIST) og
    ejerens indhold står. (Den gamle os.replace-variant kunne give falsk grøn — den skrev gennem
    samme inode efter link.)"""
    import os
    from core.runtime.workspace_paths import workspace_dir
    from core.services import account_data_controls as adc, deletion_undo as du

    victim, *_ = two_owners
    target = Path(workspace_dir(victim.uid)) / "USER.md"
    adc.delete_all(victim.uid)
    real_link = os.link
    newer = "owner wrote during temporary file creation"
    touched = []

    def race(src, dst, *args, **kwargs):
        if Path(dst) == target:
            touched.append(True)
            target.write_text(newer, encoding="utf-8")
        return real_link(src, dst, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(os, "link", race)
        du.restore_user(victim.uid)
    assert touched
    assert target.exists() and target.read_text(encoding="utf-8") == newer
