"""P1 — Opus' uafhængige REVIEW-tests af Jarvis' implementering (gren agent/asg-9c7384223e8145f6 @ 612aac6d6). Isoleret, syntetisk, ingen model/produktion.

Disse tests asserterer EFTER-adfærd efter Jarvis' diff (de fejler på main før integration, og lever derfor på review-grenen). Ejerskabs-seeding følger Jarvis'
DOKUMENTEREDE relationer (derived_data_erasure): retained/growth via run_id ∈ ejede brain-runs, kø via payload.user_id, kanter via evidence = ejet record_id.
Rækker UDEN sådan en relation skal blive stående (ingen sletning på gæt) — verificeres som negativ kontrol.
"""
from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest

from tests.test_p1_deletion_verification_opus import (  # noqa: F401  (genbrug af fixture og hjælpere)
    _assert_isolated, _embedding_rows, _make_owner, _message_rows, _scan, _seed, _seed_layers, two_owners,
)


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
        _seed(c, "private_retained_memory_records", record_id=f"ret-{uuid4().hex}", retained_value=f"linket {o.marker}-lret", run_id=run, created_at=now)
        _seed(c, "private_growth_notes", record_id=f"gro-{uuid4().hex}", lesson=f"linket {o.marker}-lgro", run_id=run, created_at=now)
        _seed(c, "memory_write_queue", queue_id=f"q-{uuid4().hex}", payload_json=json.dumps({"user_id": o.uid, "t": f"{o.marker}-lque"}), created_at=now)
        _seed(c, "memory_entities", name_canonical=f"{o.marker}-lent-a", name_display="a")
        _seed(c, "memory_entities", name_canonical=f"{o.marker}-lent-b", name_display="b")
        ids = [r[0] for r in c.execute("SELECT id FROM memory_entities WHERE name_canonical LIKE ?", (f"{o.marker}-lent-%",)).fetchall()]
        _seed(c, "memory_edges", src_id=ids[0], dst_id=ids[1], relation="r", evidence=rec, weight=1.0, created_at=now)
        # negativ kontrol: ingen ejer-relation
        _seed(c, "private_retained_memory_records", record_id=f"ret-{uuid4().hex}", retained_value=f"uforbundet {o.marker}-uret", run_id=f"orphan-{uuid4().hex[:6]}", created_at=now)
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


@pytest.mark.xfail(strict=True, reason="TARGET (beslutning 3): udløbne fortrydelseskopier fjernes af en planlagt opgave, ikke kun når en senere arkivering/fortryd sker")
def test_target_something_outside_deletion_undo_calls_purge_expired():
    import subprocess
    root = Path(__file__).resolve().parents[1]
    out = subprocess.run(["grep", "-rn", "--include=*.py", "-E", r"deletion_undo\.purge_expired|from core.services.deletion_undo import .*purge_expired", "core", "apps", "scripts"],
                         cwd=root, capture_output=True, text=True).stdout
    assert [l for l in out.splitlines() if not l.startswith("core/services/deletion_undo.py")]


def test_known_gap_undo_archive_holds_decrypted_identity_file_text_in_clear(two_owners):
    """KNOWN_GAP (fortrolighed): fortrydelseskopien af identitets-/daglige filer gemmes som LÆSELIG JSON i databasen (`read_text_for_path` dekrypterer før arkivering)."""
    from core.runtime.db_core import connect
    from core.services import account_data_controls as adc

    victim, control, vb, cb = two_owners
    adc.delete_all(victim.uid)
    with connect() as c:
        payload = c.execute("SELECT payload_json FROM deletion_undo_archive WHERE user_id=? AND layer='identity'", (victim.uid,)).fetchone()[0]
    assert victim.marker in payload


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
        from tests.test_p1_deletion_verification_opus import SimpleOwner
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
    from tests.test_p1_deletion_verification_opus import SimpleOwner

    u = user_db.create_user(email=f"{tag}-{uuid4().hex[:6]}@example.test", name=tag, password="synthetic-password")  # pragma: allowlist secret
    users.add_user(discord_id=u["user_id"], name=tag, workspace=u["workspace"])
    sid = f"p1p-{uuid4().hex}"; get_or_create_named_session(sid, tag); mk = f"zq{tag}{uuid4().hex[:8]}"
    append_chat_message(session_id=sid, role="user", content=f"jeg vil have {mk}", user_id=u["user_id"], workspace_name=u["workspace"])
    return SimpleOwner(u["user_id"], u["workspace"], sid, mk)


def test_known_gap_pause_flag_does_not_stop_hard_erasure_of_a_registered_account(isolated_runtime, tmp_path, monkeypatch):
    """KNOWN_GAP (rollback-semantik): med flaget `account_deletion_paused` SAT udfører `erase_user(hard)` for en registreret konto stadig uigenkaldelig sletning FØR
    pause-tjekket nås (delete_all): brain-, sanse-, agent-hukommelses- og embedding-rækker er væk, og kontoen er tombstonet (`deleted_at`). Resultatet er
    `cleanup_incomplete`; samtaler står tilbage. Flaget stopper altså ikke alle FREMTIDIGE sletninger på denne sti."""
    _assert_isolated(tmp_path)
    from core.identity import user_db
    from core.services import data_erasure as de
    from core.services import semantic_memory as sm

    o = _registered_owner("pz")
    mv = sm._memory_model_version(); dim = 3072 if "openai" in mv else 768
    vb = _seed_layers(o, dim, mv)
    monkeypatch.setenv("JARVIS_ACCOUNT_DELETION_PAUSED", "1")
    r = de.erase_user(o.uid, mode="hard")
    t, _f = _scan(o.marker, o.uid)
    assert r["status"] == "error" and r["error"] == "cleanup_incomplete"
    assert {"private_brain_records", "sensory_memories", "agent_memory_summaries", "memory_embeddings"}.isdisjoint(t)    # allerede slettet trods pause
    assert _message_rows(o.sid) == 1                                                                                      # sessionslaget blev stoppet
    assert dict(user_db.db.get_user_row(o.uid)).get("deleted_at")                                                          # konto tombstonet


@pytest.mark.xfail(strict=True, reason="TARGET: med pause-flaget sat ændrer hård sletning INTET — ingen data fjernes og kontoen tombstones ikke")
def test_target_pause_flag_stops_all_deletion_on_the_registered_account_path(isolated_runtime, tmp_path, monkeypatch):
    _assert_isolated(tmp_path)
    from core.identity import user_db
    from core.services import data_erasure as de
    from core.services import semantic_memory as sm

    o = _registered_owner("pz2")
    mv = sm._memory_model_version(); dim = 3072 if "openai" in mv else 768
    vb = _seed_layers(o, dim, mv)
    before = set(_scan(o.marker, o.uid)[0])
    monkeypatch.setenv("JARVIS_ACCOUNT_DELETION_PAUSED", "1")
    de.erase_user(o.uid, mode="hard")
    assert set(_scan(o.marker, o.uid)[0]) == before and _embedding_rows(vb) == 1 and _message_rows(o.sid) == 1
    assert not dict(user_db.db.get_user_row(o.uid)).get("deleted_at")
