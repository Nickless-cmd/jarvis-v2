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
        _seed(c, "private_growth_notes", record_id=f"gro-{uuid4().hex}", lesson=f"linket {o.marker}-lgro", run_id=run, created_at=now)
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


def test_known_gap_when_the_key_backend_fails_ordinary_deletion_proceeds_with_no_undo_copy_and_does_not_say_so(two_owners):
    """KNOWN_GAP (beslutning 3): kan ejerens nøgle ikke hentes, arkiverer `archive()` INTET («hellere ingen kopi end klartekst») — men sletningen fortsætter uigenkaldeligt og
    resultatet nævner ikke at der ikke blev lavet en fortrydelseskopi. Almindelig sletning lover 7 dages fortryd."""
    from unittest import mock
    from core.services import account_data_controls as adc
    from core.services import keyring_store

    victim, control, vb, cb = two_owners
    with mock.patch.object(keyring_store, "get_user_key", side_effect=RuntimeError("syntetisk nøgle-backend nede")):
        res = adc.delete_all(victim.uid)
    assert _archive_rows(victim.uid) == 0 and _message_rows(victim.sid) == 0                       # ingen kopi, men data er væk
    assert not any("undo" in json.dumps(r, default=str).lower() for r in res["results"]) and "undo" not in json.dumps({k: v for k, v in res.items() if k != "results"}, default=str).lower()


@pytest.mark.xfail(strict=True, reason="TARGET (beslutning 3): når fortrydelseskopien ikke kan laves, rapporterer resultatet det eksplicit (eller sletningen afvises) — brugeren må ikke tro at 7 dages fortryd findes")
def test_target_ordinary_deletion_without_undo_copy_reports_it_honestly(two_owners):
    from unittest import mock
    from core.services import account_data_controls as adc
    from core.services import keyring_store

    victim, control, vb, cb = two_owners
    with mock.patch.object(keyring_store, "get_user_key", side_effect=RuntimeError("syntetisk nøgle-backend nede")):
        res = adc.delete_all(victim.uid)
    assert any("undo" in json.dumps(r, default=str).lower() for r in res["results"]) or _message_rows(victim.sid) == 1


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

def _mood_seed(owner, tag):
    from core.runtime.db_cognitive import insert_cognitive_user_emotional_state

    insert_cognitive_user_emotional_state(state_id=f"mood-{uuid4().hex}", detected_mood=f"frustreret-{owner.marker}-{tag}", confidence=0.9,
                                          evidence="syntetisk", user_message_preview=f"besked {owner.marker}-{tag}", response_adjustment=f"juster {owner.marker}-{tag}")


def test_known_gap_user_mood_row_of_another_owner_reaches_the_control_prompt(two_owners):
    """KNOWN_GAP (efter Codex d406ba17a, målt): `get_latest_cognitive_user_emotional_state()` har ingen ejer-kolonne og ingen filter («seneste række»). En mood-række for OFFERET
    (nyeste) ses i KONTROL-ejerens prompt — Codex' cache-nøgler ændrer ikke hvad der LÆSES. Strict-xfail nedenfor er målet."""
    _assemble, _cold = _V._assemble, _V._cold
    victim, control, vb, cb = two_owners
    _cold()
    _mood_seed(victim, "mood")
    t, tr = _assemble(control, control.sid)
    assert f"{victim.marker}-mood" in t and f"{victim.marker}-mood" not in tr


@pytest.mark.xfail(strict=True, reason="TARGET: humør-laget læses ejer-bundet — en anden ejers mood-række når ikke ind i prompten (kræver en ejer-kolonne/relation; laget har ingen i dag)")
def test_target_user_mood_row_of_another_owner_does_not_reach_the_control_prompt(two_owners):
    _assemble, _cold = _V._assemble, _V._cold
    victim, control, vb, cb = two_owners
    _cold()
    _mood_seed(victim, "mood")
    t, tr = _assemble(control, control.sid)
    assert f"{victim.marker}-mood" not in t


def test_invariant_cognitive_state_cache_key_is_owner_scoped_when_data_changes_between_builds(two_owners):
    """INVARIANT (fanger en cognitive_state-cache-nøgle uden ejer): offeret bygger (mood V, cachet under offerets nøgle); kontrol-ejeren får en NYERE egen mood-række og bygger.
    Ejer-nøglet cache ⇒ kontrol-ejerens prompt viser sin egen mood og IKKE offerets cachede. (Delt nøgle ⇒ stale offer-mood.) Cognitive-cachen ryddes kun ÉN gang i starten."""
    from core.services.cognitive_state_assembly import invalidate_cognitive_state_cache
    _assemble, _cold = _V._assemble, _V._cold
    victim, control, vb, cb = two_owners
    _cold(); invalidate_cognitive_state_cache()
    _mood_seed(victim, "m1")
    _assemble(victim, victim.sid)                                     # varmer cognitive-cachen med offerets mood
    _V._clear_turn_cache(); _V._clear_frame_cache(); _V._clear_timed_surface_cache()
    _mood_seed(control, "m2")                                         # nyere, egen række
    t, tr = _assemble(control, control.sid)
    assert f"{control.marker}-m2" in t                                # positiv kontrol: egen mood
    assert f"{victim.marker}-m1" not in t                             # ikke offerets stale cachede mood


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


def _own_prompt_after_deletion_and_handle(two_owners, extra_clear=None):
    from core.services import account_data_controls as adc
    from core.services.prompt_assembly_runtime import invalidate_owner_prompt_caches
    _assemble, _cold, _present, _new_session = _V._assemble, _V._cold, _V._present, _V._new_session
    victim, control, vb, cb = two_owners
    _cold()
    _assemble(victim, victim.sid)                                           # varmer ejer-nøglede caches
    adc.delete_all(victim.uid)
    invalidate_owner_prompt_caches(victim.uid)                              # Codex' håndtag (Jarvis' sletnings-hook skal kalde det)
    _V._clear_turn_cache()
    if extra_clear:
        extra_clear()
    sid2 = _new_session(victim, "ny samtale efter egen sletning")
    t, tr = _assemble(victim, sid2, "ny samtale efter egen sletning")
    return _present(victim, t, tr)


def test_known_gap_invalidation_handle_does_not_clear_the_conductor_frame_cache(two_owners):
    """KNOWN_GAP (Codex d406ba17a): efter sletning + `invalidate_owner_prompt_caches(victim)` bærer offerets EGEN næste prompt stadig den slettede hjernenote — fordi
    `runtime_cognitive_conductor._FRAME_CACHE` (45 s, pr. bruger, ikke epoch-nøglet) ikke ryddes af håndtaget. Fundet ved at søge alle `core.*`-moduler efter markøren:
    holdere var `attention_frame._frame_cache`, `runtime_cognitive_conductor._FRAME_CACHE`, `prompt_contract._frame_cache` (alias) og `prompt_section_impact._LAST_SECTIONS`."""
    f = _own_prompt_after_deletion_and_handle(two_owners)
    assert "brn" in f["text"] and f["transcript"] == []


def test_handle_plus_clearing_the_conductor_frame_cache_gives_a_clean_own_prompt(two_owners):
    """INVARIANT: med håndtaget OG en rydning af conductor-ramme-cachen er offerets egen næste prompt ren — så conductor-cachen er den ENESTE rest."""
    f = _own_prompt_after_deletion_and_handle(two_owners, extra_clear=_V._clear_frame_cache)
    assert f["text"] == [] and f["transcript"] == []


@pytest.mark.xfail(strict=True, reason="TARGET: håndtaget alene (epoch) gør offerets næste prompt ren — også conductor-ramme-cachen skal være epoch-nøglet eller ryddes af håndtaget")
def test_target_invalidation_handle_alone_clears_the_deleted_owners_own_prompt(two_owners):
    f = _own_prompt_after_deletion_and_handle(two_owners)
    assert f["text"] == [] and f["transcript"] == []


# ───────────────────── Den faktiske restore-rute (FastAPI, ægte middleware, syntetiske registrerede brugere) ─────────────────────

def _account_client(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes import account as account_routes
    from core.services import keyring_store

    monkeypatch.setenv("JARVISX_AUTH_SECRET", "synthetic-only-test-signing-secret")
    app = FastAPI()
    app.middleware("http")(jarvisx_user_routing_middleware)
    app.include_router(account_routes.router)
    return TestClient(app, raise_server_exceptions=False)


def _bearer(uid):
    from core.runtime.jarvisx_auth import issue_token
    from core.services.canonical_token_authority import active_generation
    return {"Authorization": "Bearer " + issue_token(user_id=uid, role="member", canonical_generation=active_generation(uid))["token"]}


def test_restore_route_round_trip_and_other_principals_cannot_restore(isolated_runtime, tmp_path, monkeypatch):
    """RUTE (`DELETE /account/data/all` → `POST /account/restore`) med ægte token-middleware: ejeren kan gendanne sine base-lag; uden token afvises kaldet; en ANDEN registreret
    bruger gendanner intet og rører ikke ejerens arkiv. (Bemærk: rutens docstring siger stadig «Uigenkaldeligt» — forkert efter P1; klientens bekræftelsestekst bør tjekkes.)"""
    _assert_isolated(tmp_path)
    from core.services import semantic_memory as sm

    a, b = _registered_owner("ra"), _registered_owner("rb")
    mv = sm._memory_model_version(); dim = 3072 if "openai" in mv else 768
    _seed_layers(a, dim, mv); _seed_layers(b, dim, mv)
    client = _account_client(monkeypatch)
    r = client.delete("/account/data/all", headers=_bearer(a.uid))
    assert r.status_code == 200 and _message_rows(a.sid) == 0 and _message_rows(b.sid) == 1
    assert client.post("/account/restore").status_code in (401, 403)                         # uden token
    rb = client.post("/account/restore", headers=_bearer(b.uid))                              # en anden bruger
    assert rb.status_code == 200 and rb.json()["restored"] == {} and _archive_rows(a.uid) == 4
    ra = client.post("/account/restore", headers=_bearer(a.uid))                              # ejeren
    assert ra.status_code == 200 and ra.json()["restored"].get("chat_messages") == 1 and _message_rows(a.sid) == 1
    assert _archive_rows(a.uid) == 0                                                          # kopien er brugt


def test_restore_route_key_failure_is_an_error_and_keeps_the_copy_for_a_retry(isolated_runtime, tmp_path, monkeypatch):
    """NØGLEFEJL ved fortryd: kan ejerens nøgle ikke hentes, afvises restore med en serverfejl (ikke et tomt «ok»), og kopien står tilbage til et nyt forsøg."""
    _assert_isolated(tmp_path)
    from unittest import mock
    from core.services import keyring_store
    from core.services import semantic_memory as sm

    a = _registered_owner("rk")
    mv = sm._memory_model_version(); dim = 3072 if "openai" in mv else 768
    _seed_layers(a, dim, mv)
    client = _account_client(monkeypatch)
    assert client.delete("/account/data/all", headers=_bearer(a.uid)).status_code == 200
    assert _archive_rows(a.uid) == 4
    with mock.patch.object(keyring_store, "get_user_key", side_effect=RuntimeError("syntetisk nøgle-backend nede")):
        r = client.post("/account/restore", headers=_bearer(a.uid))
    assert r.status_code >= 500 and _message_rows(a.sid) == 0 and _archive_rows(a.uid) == 4        # fejl, intet gendannet, kopien bevaret
    ok = client.post("/account/restore", headers=_bearer(a.uid))                                    # nøglen tilbage: samme kopi kan gendannes
    assert ok.status_code == 200 and ok.json()["restored"].get("chat_messages") == 1
