"""P1 — Opus' UAFHÆNGIGE før/efter-verifikation af sletningsdækning (side-a16492167e). Jarvis implementerer; denne fil er reviewerens måling.

Isoleret DB/HOME, syntetiske data, kontrol-ejer, ingen model, ingen produktion. Hvert lag måles for sig:
  fysisk rest (marker findes i tabel/fil) · indekstræf · autoriseret genfinding · fallback · første prompt i ny session (varm/kold).
Denne fil dækker DEL 1 (fysisk rest + kontrol-ejer + hvilke lag der slettes i dag). Indeks/fallback/prompt (del 2) tilføjes når implementeringen foreligger.

KNOWN_GAP-tests asserterer dagens overlevende lag og skal VENDES (ikke slettes) når P1 lander; TARGET-tests er xfail(strict=True):
de fejler i dag og skal blive til en bestået test — en uventet bestået (XPASS) fejler suiten og tvinger mærket fjernet.
"""
from __future__ import annotations

import glob
import os
from pathlib import Path
from uuid import uuid4

import numpy as np
import pytest

MARKER_FILES = ("USER.md", "memory/daily/2026-12-26.md")


def _assert_isolated(tmp_path) -> None:
    from core.runtime import db_core

    dbp = Path(db_core.DB_PATH).resolve()
    if Path(tmp_path).resolve() not in dbp.parents:
        raise AssertionError(f"testen er ikke isoleret: db_core.DB_PATH={dbp} ligger ikke under {tmp_path}")


def _seed(conn, table, **vals):
    cols = conn.execute(f"PRAGMA table_info({table})").fetchall()
    row = {}
    for cid, name, ctype, notnull, dflt, pk in cols:
        if name == "id" and pk:
            continue
        if name in vals:
            row[name] = vals[name]
        elif notnull and dflt is None:
            row[name] = 0 if (ctype or "").upper().startswith(("INT", "REAL")) else (f"seed-{uuid4().hex[:8]}" if name.endswith("_id") else "x")
    assert row, f"ingen kolonner for {table}"
    conn.execute(f"INSERT INTO {table} ({','.join(row)}) VALUES ({','.join('?' * len(row))})", list(row.values()))


def _make_owner(tag: str):
    from core.identity import users
    from core.services.chat_sessions import append_chat_message, get_or_create_named_session

    uid = f"p1{tag}-{uuid4().hex[:6]}"
    ws = f"ws-{uid}"
    users.add_user(discord_id=uid, name=uid, workspace=ws)
    sid = f"p1-{uuid4().hex}"
    get_or_create_named_session(sid, tag)
    marker = f"zqm{tag}{uuid4().hex[:8]}"
    append_chat_message(session_id=sid, role="user", content=f"jeg vil have {marker}", user_id=uid, workspace_name=ws)
    return SimpleOwner(uid, ws, sid, marker)


class SimpleOwner:
    def __init__(self, uid, ws, sid, marker):
        self.uid, self.ws, self.sid, self.marker = uid, ws, sid, marker


def _seed_layers(o: SimpleOwner, dim: int, model_version: str):
    from core.runtime import db_agent_memory, db_embeddings, db_private_brain, db_runtime_misc, db_sensory
    from core.runtime.db_core import connect
    from core.services import memory_graph, memory_write_queue
    from core.runtime.workspace_paths import workspace_dir

    now = "2026-12-26T12:00:00+00:00"
    brain_id = f"brn-{uuid4().hex}"
    with connect() as c:
        db_runtime_misc._ensure_session_summaries_table(c); db_private_brain._ensure_private_brain_records_table(c)
        db_agent_memory.ensure_memory_tables(c); db_embeddings._ensure_memory_embeddings_table(c); db_sensory._ensure_sensory_memories_table(c)
        memory_write_queue._ensure_table(c)
    memory_graph._ensure_tables()
    with connect() as c:
        _seed(c, "session_summaries", session_id=o.sid, summary=f"opsummering {o.marker}",
              created_at=("2026-12-26T11:00:00+00:00" if o.uid.startswith("p1v") else "2026-12-26T10:00:00+00:00"))   # forskellige timer; offerets resumé er det NYESTE, fordi prompt-stierne kun tager de seneste N
        _seed(c, "runtime_contract_candidates", candidate_id=f"cand-{uuid4().hex}", summary=f"kandidat {o.marker}", proposed_value=f"- {o.marker}",
              session_id=o.sid, owner_workspace=o.ws, status="applied", created_at=now, updated_at=now)
        _seed(c, "private_brain_records", record_id=brain_id, summary=f"hjernenote {o.marker}", user_id=o.uid, session_id=o.sid, created_at=now, updated_at=now)
        _seed(c, "private_retained_memory_records", record_id=f"ret-{uuid4().hex}", retained_value=f"bevaret {o.marker}", run_id=o.sid, created_at=now)
        _seed(c, "private_growth_notes", record_id=f"gro-{uuid4().hex}", lesson=f"laering {o.marker}", run_id=o.sid, created_at=now)
        _seed(c, "memory_entities", name_canonical=o.marker, name_display=o.marker)
        _seed(c, "memory_write_queue", queue_id=f"q-{uuid4().hex}", payload_json=f'{{"session_id":"{o.sid}","t":"{o.marker}"}}', created_at=now)
        _seed(c, "agent_memory_summaries", summary_id=f"ams-{uuid4().hex}", gjort=f"gjort {o.marker}", owner_user_id=o.uid, owner_session_id=o.sid, created_at=now)
        _seed(c, "sensory_memories", user_id=o.uid, content=f"sanse {o.marker}", created_at=now)
        v = np.zeros(dim, dtype=np.float32); v[0] = 1.0
        c.execute("INSERT INTO memory_embeddings (source_table, source_id, modality, content_hash, embedding, model_version, indexed_at) VALUES (?,?,?,?,?,?,?)",
                  ("private_brain_records", brain_id, "thought-stream-fragment", "h-" + o.marker, v.tobytes(), model_version, now))
        c.commit()
    wd = Path(workspace_dir(o.uid))
    for rel in MARKER_FILES:
        p = wd / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f"- {o.marker}\n", encoding="utf-8")
    return brain_id


def _flush_events():
    """Eventbussen skriver ASYNKRONT (writer-tråd). Uden flush er `events`-målingen en race (observeret: ordensafhængig mellem testfiler)."""
    from core.eventbus.bus import event_bus

    event_bus.flush()


def _scan(marker: str, uid: str):
    """Hvor findes markøren? (tabel→antal, filer). Embeddings har ingen tekst: tælles via content_hash/source."""
    _flush_events()
    from core.runtime.db_core import connect
    from core.runtime.workspace_paths import workspace_dir

    tables = {}
    with connect() as c:
        for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall():
            try:
                cols = [r[1] for r in c.execute(f'PRAGMA table_info("{t}")') if (r[2] or "").upper() in ("TEXT", "", "BLOB") or "CHAR" in (r[2] or "").upper()]
                if not cols:
                    continue
                n = c.execute(f'SELECT COUNT(*) FROM "{t}" WHERE ' + " OR ".join(f'CAST("{k}" AS TEXT) LIKE ?' for k in cols), [f"%{marker}%"] * len(cols)).fetchone()[0]
                if n:
                    tables[t] = n
            except Exception:
                pass
    files = []
    try:
        wd = Path(workspace_dir(uid))
        files = [Path(p).name for p in glob.glob(str(wd / "**"), recursive=True) if os.path.isfile(p) and marker in Path(p).read_text(errors="ignore")]
    except Exception:
        pass
    return tables, files


# lag med ejer-binding i skemaet i dag (user_id/owner/session) — disse SKAL være væk efter sletning
OWNER_BOUND_REMOVED_TODAY = {"sensory_memories", "private_brain_records"}   # chat_messages tælles separat (indholdet kan være krypteret)
SURVIVORS_TODAY = {"events", "memory_embeddings", "runtime_contract_candidates", "private_growth_notes", "private_retained_memory_records", "session_summaries",
                   "agent_memory_summaries", "memory_write_queue", "memory_entities"}


@pytest.fixture
def two_owners(isolated_runtime, tmp_path):
    _assert_isolated(tmp_path)
    from core.services import semantic_memory as sm

    mv = sm._memory_model_version()
    dim = 3072 if "openai" in mv else 768
    victim, control = _make_owner("v"), _make_owner("c")
    vb = _seed_layers(victim, dim, mv)
    cb = _seed_layers(control, dim, mv)
    _flush_events()
    return victim, control, vb, cb


def _embedding_rows(source_id):
    from core.runtime.db_core import connect

    with connect() as c:
        return c.execute("SELECT COUNT(*) FROM memory_embeddings WHERE source_table='private_brain_records' AND source_id=?", (source_id,)).fetchone()[0]


def _message_rows(sid):
    from core.runtime.db_core import connect

    with connect() as c:
        return c.execute("SELECT COUNT(*) FROM chat_messages WHERE session_id=?", (sid,)).fetchone()[0]


def test_baseline_before_delete_marker_is_present_in_every_seeded_layer(two_owners):
    victim, control, vb, cb = two_owners
    assert _message_rows(victim.sid) == 1 and _message_rows(control.sid) == 1
    tables, files = _scan(victim.marker, victim.uid)
    for t in SURVIVORS_TODAY | OWNER_BOUND_REMOVED_TODAY:
        assert t in tables, f"seed mangler i {t}"
    assert sorted(files) == sorted(Path(f).name for f in MARKER_FILES)
    assert _embedding_rows(vb) == 1 and _embedding_rows(cb) == 1


def test_known_gap_delete_all_today_removes_owner_bound_layers_and_leaves_derived_ones(two_owners):
    """KNOWN_GAP: dagens dækning. Vendes når P1 lander (SURVIVORS_TODAY bliver tom; embedding-rækken forsvinder)."""
    from core.services import account_data_controls as adc

    victim, control, vb, cb = two_owners
    res = adc.delete_all(victim.uid)
    assert all(not r.get("failed") for r in res["results"]), res
    assert _message_rows(victim.sid) == 0 and _message_rows(control.sid) == 1
    tables, files = _scan(victim.marker, victim.uid)
    assert set(tables) == SURVIVORS_TODAY, (set(tables) ^ SURVIVORS_TODAY, tables)
    assert _embedding_rows(vb) == 1                       # fysisk rest af vektoren (ingen tekst)
    # kontrol-ejeren er intakt i ALLE lag
    ctables, cfiles = _scan(control.marker, control.uid)
    assert set(ctables) == SURVIVORS_TODAY | OWNER_BOUND_REMOVED_TODAY and sorted(cfiles) == sorted(Path(f).name for f in MARKER_FILES)
    assert _embedding_rows(cb) == 1


def test_known_gap_hard_erasure_reaches_all_layers_only_for_a_known_workspace_without_user_row(two_owners):
    """KNOWN_GAP/OBSERVATION: `erase_user(hard)` kører de fire lag til ende her (workspace kendt, ingen users-række) og efterlader de samme afledte lag.
    For en REGISTRERET konto returnerer den tidligere `key_backend_provenance_unknown` (tombstone + scoped cleanup) uden at nå lagene — se review-noten."""
    from core.services import data_erasure as de

    victim, control, vb, cb = two_owners
    r = de.erase_user(victim.uid, mode="hard")
    assert r["status"] == "not_found" and r["workspace_wiped"] is True, r        # 'not_found' = ingen users-række; lagene kørte
    assert all(not x.get("failed") for x in r["memory_layers"]["results"])
    assert _message_rows(victim.sid) == 0 and _message_rows(control.sid) == 1
    tables, _files = _scan(victim.marker, victim.uid)
    # den ekstra user_id-fejning (swept_tables) rammer ikke de afledte lag; `events` overlever også her
    assert r["swept_tables"] == {}
    assert set(tables) == SURVIVORS_TODAY, (set(tables) ^ SURVIVORS_TODAY)
    assert _embedding_rows(vb) == 1
    ctables, _ = _scan(control.marker, control.uid)
    assert set(ctables) == SURVIVORS_TODAY | OWNER_BOUND_REMOVED_TODAY and _embedding_rows(cb) == 1


@pytest.mark.xfail(strict=True, reason="TARGET (P1): efter endelig sletning ingen rest i nogen identificeret afledt tabel/fil for den slettede ejer")
def test_target_delete_all_leaves_no_derived_survivors(two_owners):
    from core.services import account_data_controls as adc

    victim, control, vb, cb = two_owners
    adc.delete_all(victim.uid)
    tables, files = _scan(victim.marker, victim.uid)
    assert tables == {} and files == []
    assert _embedding_rows(vb) == 0
    ctables, cfiles = _scan(control.marker, control.uid)            # kontrol-ejeren uændret
    assert set(ctables) == SURVIVORS_TODAY | OWNER_BOUND_REMOVED_TODAY and _embedding_rows(cb) == 1


@pytest.mark.xfail(strict=True, reason="TARGET (P1): events bærer kun minimal revisionshistorik UDEN beskedindhold (beslutning 3)")
def test_target_events_hold_no_message_content(two_owners):
    from core.runtime.db_core import connect

    victim, control, vb, cb = two_owners
    _flush_events()
    with connect() as c:
        n = c.execute("SELECT COUNT(*) FROM events WHERE payload_json LIKE ?", (f"%{victim.marker}%",)).fetchone()[0]
    assert n == 0


# ───────────────────── Race: en event i køen når at blive skrevet EFTER sletningen (ChatGPT/Bjørn, nxm_bffa2758afb54ac8b941) ─────────────────────
# Deterministisk synkronisering: skriveren holdes TILBAGE FØR DB-skrivningen (ingen DB-lås holdes), sletningen committer, skriveren frigives,
# og først DEREFTER kaldes event_bus.flush(). Afgrænsede timeouts overalt. Positiv kontrol viser at eventen ellers ville være skrevet.

import threading


def _race_marker(owner):
    return owner.marker + "-race"


def _events_with(marker: str) -> int:
    from core.runtime.db_core import connect

    with connect() as c:
        return c.execute("SELECT COUNT(*) FROM events WHERE payload_json LIKE ?", (f"%{marker}%",)).fetchone()[0]


def _run_with_held_writer(owners, do_delete=None):
    """Publicér en event pr. ejer, hold skriveren før DB-skrivningen, kør evt. sletningen, frigiv, flush. Returnerer observationer."""
    from core.eventbus.bus import event_bus

    entered, release = threading.Event(), threading.Event()
    orig = event_bus._write_events_batch

    def held(batch):
        entered.set()
        release.wait(timeout=20)          # afgrænset; ingen DB-lås holdes her (connect() kaldes først i orig)
        return orig(batch)

    event_bus._write_events_batch = held
    obs = {"delete_blocked_on_queue": None, "delete_error": None}
    try:
        for o in owners:
            event_bus.publish("channel.chat_message_appended", {"session_id": o.sid, "user_id": o.uid, "text": _race_marker(o)})
        assert entered.wait(timeout=10), "skriveren nåede ikke at tage batchen"
        before = {o.uid: _events_with(_race_marker(o)) for o in owners}
        assert set(before.values()) == {0}, "eventen må ikke være skrevet endnu (skriveren holdes)"
        if do_delete is not None:
            err = []

            def run():
                try:
                    do_delete()
                except Exception as e:  # pragma: no cover
                    err.append(repr(e))

            t = threading.Thread(target=run, daemon=True)
            t.start()
            t.join(timeout=4)
            obs["delete_blocked_on_queue"] = t.is_alive()   # sletningen venter selv på køen? (så ville frigivelse være nødvendig for at undgå deadlock)
            release.set()
            t.join(timeout=15)
            assert not t.is_alive(), "sletningen hang efter frigivelse — deadlock"
            obs["delete_error"] = err[0] if err else None
        release.set()
        event_bus.flush(timeout=15)                             # FØRST nu
    finally:
        release.set()
        event_bus._write_events_batch = orig
    obs["after"] = {o.uid: _events_with(_race_marker(o)) for o in owners}
    return obs


def test_race_positive_control_without_deletion_the_queued_event_is_written(two_owners):
    victim, control, vb, cb = two_owners
    obs = _run_with_held_writer([victim, control])
    assert obs["after"] == {victim.uid: 1, control.uid: 1}


@pytest.mark.parametrize("path", ["delete_all", "hard_erasure"])
def test_known_gap_race_queued_event_text_is_written_after_deletion(two_owners, path):
    """KNOWN_GAP: en event med beskedtekst der lå i køen FØR sletningen skrives EFTER den — teksten genopstår i `events` (begge stier);
    kontrol-ejerens event er upåvirket. Vendes når P1 giver `events` uden beskedindhold og/eller dræner/filtrerer køen for den slettede ejer."""
    from core.services import account_data_controls as adc
    from core.services import data_erasure as de

    victim, control, vb, cb = two_owners
    fn = (lambda: adc.delete_all(victim.uid)) if path == "delete_all" else (lambda: de.erase_user(victim.uid, mode="hard"))
    obs = _run_with_held_writer([victim, control], fn)
    assert obs["delete_error"] is None and obs["delete_blocked_on_queue"] is False, obs   # i dag venter sletningen ikke på køen
    assert obs["after"][control.uid] == 1                                                   # kontrol-ejeren intakt
    assert obs["after"][victim.uid] == 1                                                    # resurrection i events


@pytest.mark.xfail(strict=True, reason="TARGET (P1): beskedtekst genopstår ikke i events efter sletning, heller ikke fra en event der var i køen")
@pytest.mark.parametrize("path", ["delete_all", "hard_erasure"])
def test_target_race_no_message_text_in_events_after_deletion(two_owners, path):
    from core.services import account_data_controls as adc
    from core.services import data_erasure as de

    victim, control, vb, cb = two_owners
    fn = (lambda: adc.delete_all(victim.uid)) if path == "delete_all" else (lambda: de.erase_user(victim.uid, mode="hard"))
    obs = _run_with_held_writer([victim, control], fn)
    assert obs["after"][victim.uid] == 0 and obs["after"][control.uid] == 1


# ───────────────────── Fortrydelseskopi (rewind-arkiv): endelig sletning må ikke efterlade en ─────────────────────

def _rewind_rows(sid):
    """Tæl fortrydelseskopier. KUN «tabellen findes ikke» tæller som 0; enhver anden læsefejl fejler testen (så den ikke ligner en sletning)."""
    import sqlite3
    from core.runtime.db_core import connect

    with connect() as c:
        try:
            return c.execute("SELECT COUNT(*) FROM chat_messages_rewound WHERE session_id=?", (sid,)).fetchone()[0]
        except sqlite3.OperationalError as e:
            if "no such table" in str(e):
                return 0
            raise


def _make_undo_copy(owner):
    from core.runtime.db_core import connect
    from core.runtime.db_chat_rewind import spol_tilbage

    with connect() as c:
        mid = c.execute("SELECT message_id FROM chat_messages WHERE session_id=? AND role='user' ORDER BY id LIMIT 1", (owner.sid,)).fetchone()[0]
    r = spol_tilbage(owner.sid, mid)
    assert r["status"] == "ok" and _rewind_rows(owner.sid) >= 1


def test_known_gap_ordinary_deletion_leaves_undo_copy_without_expiry(two_owners):
    """KNOWN_GAP: `delete_all` (dagens «almindelige» sletning) lader rewind-arkivet (fortrydelseskopien) stå UDEN udløb; kontrol-ejerens kopi er intakt.
    Beslutning 3: almindelig sletning → kopi i 7 dage, så fjernet. Der findes i dag ingen sletningstidsstempel eller udløbsmekanisme for arkivet
    (rækkerne har kun `rewound_at`, som er tidspunktet for tilbagespolingen, ikke for sletningen)."""
    from core.services import account_data_controls as adc

    victim, control, vb, cb = two_owners
    _make_undo_copy(victim); _make_undo_copy(control)
    adc.delete_all(victim.uid)
    assert _rewind_rows(victim.sid) >= 1 and _rewind_rows(control.sid) >= 1


def test_invariant_final_deletion_removes_undo_copy_today_via_user_id_sweep(two_owners):
    """INVARIANT (skal blive ved at holde efter P1): på den sti der når `user_id`-fejningen fjerner hård sletning fortrydelseskopien
    (arkivet har en user_id-kolonne), og kontrol-ejerens kopi er intakt. Gælder IKKE en registreret konto, som stopper før fejningen
    (`key_backend_provenance_unknown`) — dér er kopien ikke prøvet."""
    from core.services import data_erasure as de

    victim, control, vb, cb = two_owners
    _make_undo_copy(victim); _make_undo_copy(control)
    r = de.erase_user(victim.uid, mode="hard")
    assert r["status"] == "not_found" and r["workspace_wiped"] is True
    assert _rewind_rows(victim.sid) == 0 and _rewind_rows(control.sid) >= 1


# ───────────────────── Del 2: første prompt, indeks, autoriseret genfinding, fallback ─────────────────────

def _summary_block_as(owner):
    from core.identity import workspace_context as wc
    from core.services.session_distillation import build_previous_session_summaries

    ctx = wc.set_context(workspace_name=owner.ws, user_id=owner.uid, role="member")
    try:
        return build_previous_session_summaries(limit=5) or ""
    finally:
        wc.reset_context(ctx)


def test_invariant_before_deletion_first_prompt_summaries_are_owner_scoped(two_owners):
    victim, control, vb, cb = two_owners
    vblock, cblock = _summary_block_as(victim), _summary_block_as(control)
    assert victim.marker in vblock and control.marker not in vblock
    assert control.marker in cblock and victim.marker not in cblock


def test_known_gap_deleting_an_owner_exposes_their_summary_to_other_owners_first_prompt(two_owners):
    """KNOWN_GAP (alvorlig): `session_summaries` har ingen ejer-kolonne; ejerskab udledes af chat_sessions/chat_messages. Efter `delete_all` er de væk,
    summarien står tilbage uden bevist ejer og slipper igennem som «legacy/ustemplet» — så KONTROL-ejerens første prompt indeholder nu den slettede
    ejers tekst. Sletningen skaber altså en krydsejer-eksponering, som ikke fandtes før. (Prompt-blokken læses ugemt i denne funktion: ingen cache set her.)"""
    from core.services import account_data_controls as adc

    victim, control, vb, cb = two_owners
    adc.delete_all(victim.uid)
    assert victim.marker in _summary_block_as(control)
    assert control.marker in _summary_block_as(control)


@pytest.mark.xfail(strict=True, reason="TARGET (P1): efter sletning indeholder INGEN ejers første prompt den slettede ejers tekst (heller ikke kontrol-ejerens)")
def test_target_no_owner_first_prompt_contains_deleted_owner_text(two_owners):
    from core.services import account_data_controls as adc

    victim, control, vb, cb = two_owners
    adc.delete_all(victim.uid)
    assert victim.marker not in _summary_block_as(control) and victim.marker not in _summary_block_as(victim)
    assert control.marker in _summary_block_as(control)


def _search_as(owner, sm, vi, idx_or_none, vec):
    from unittest import mock
    from core.identity import workspace_context as wc

    ctx = wc.set_context(workspace_name=owner.ws, user_id=owner.uid, role="member")
    try:
        with mock.patch.object(sm, "_memory_embed_text", lambda t: vec), mock.patch.object(vi, "enabled", lambda: True), \
                mock.patch.object(vi, "get", lambda v: idx_or_none):
            return sm.search("q", source_tables=["private_brain_records"], min_score=0.1, limit=10)
    finally:
        wc.reset_context(ctx)


def test_known_gap_retrieval_paths_after_deleting_the_owner(two_owners):
    """Måler adskilt (i dag), efter `delete_all(victim)` med en forældet (varm) indeks-snapshot taget FØR sletningen:
    * fysisk rest: vektor-rækken findes; * indekstræf: det rå indeks returnerer stadig den slettede kilde;
    * autoriseret genfinding via indekset: tom for den slettede ejer, kontrol-ejeren finder sin egen;
    * kold sti / fallback-scan (indeks ikke klar): samme spørgsmål — se asserts for dagens adfærd."""
    import numpy as np
    from core.runtime.db_embeddings import _scope_ids
    from core.services import account_data_controls as adc
    from core.services import semantic_memory as sm
    from core.services import semantic_vector_index as vi

    victim, control, vb, cb = two_owners
    mv = sm._memory_model_version(); dim = 3072 if "openai" in mv else 768
    vec = np.zeros(dim, dtype=np.float32); vec[0] = 1.0
    idx = vi.build(mv, dim=dim)                                    # varm snapshot med BEGGE ejeres vektorer
    adc.delete_all(victim.uid)
    assert _embedding_rows(vb) == 1                                # fysisk rest
    raw = idx.search(vec, source_tables=["private_brain_records"], modalities=None, owner_ids=_scope_ids(victim.uid), keep=10)
    assert vb in [h[2] for h in raw]                               # indekstræf på den slettede kilde (forældet snapshot)
    warm_victim = _search_as(victim, sm, vi, idx, vec)
    warm_control = _search_as(control, sm, vi, idx, vec)
    assert [h["source_id"] for h in warm_victim] == []             # autoriseret genfinding afvist ved søgetid
    assert [h["source_id"] for h in warm_control] == [cb]           # kontrol-ejeren uberørt
    cold_victim = _search_as(victim, sm, vi, None, vec)            # indeks ikke klar → scan-fallback
    cold_control = _search_as(control, sm, vi, None, vec)
    print("PART2 cold fallback: victim hits", [h["source_id"] for h in cold_victim], "| control hits", [h["source_id"] for h in cold_control])
    assert [h["source_id"] for h in cold_victim] == []
    assert [h["source_id"] for h in cold_control] == [cb]


# ───────────────────── Dead-letter og forsinket publicering ─────────────────────

def _dead_letter_text():
    from core.eventbus.bus import event_bus

    p = event_bus.dead_letter_path()
    return p.read_text(encoding="utf-8") if p.exists() else ""


def _spill_one_event_for(owner):
    """Tving ÉN batch til dead-letter: skriveren fejler ved DB-skrivningen første gang."""
    import sqlite3
    from unittest import mock
    from core.eventbus import bus as busmod
    from core.eventbus.bus import event_bus

    def failing():
        raise sqlite3.OperationalError("syntetisk skrivefejl")   # skriveren forsøger flere gange; ALLE forsøg fejler → batchen spilles

    with mock.patch.object(busmod, "connect", failing):
        event_bus.publish("channel.chat_message_appended", {"session_id": owner.sid, "user_id": owner.uid, "text": _race_marker(owner) + "-dl"})
        event_bus.flush(timeout=15)


def test_known_gap_dead_letter_keeps_deleted_owner_text_and_drain_resurrects_it(two_owners):
    """KNOWN_GAP: en spillet event med beskedtekst overlever sletning i dead-letter-filen, og en senere drain skriver den tilbage i `events`.
    Positiv kontrol: uden spild ville eventen være skrevet (testet ovenfor). Kontrol-ejerens spillede event er upåvirket af sletningen."""
    from core.eventbus.bus import event_bus
    from core.services import account_data_controls as adc

    victim, control, vb, cb = two_owners
    _spill_one_event_for(victim); _spill_one_event_for(control)
    assert _race_marker(victim) + "-dl" in _dead_letter_text() and _race_marker(control) + "-dl" in _dead_letter_text()   # spild bekræftet
    adc.delete_all(victim.uid)
    assert _race_marker(victim) + "-dl" in _dead_letter_text()                      # sletningen rører ikke dead-letter
    event_bus._drain_dead_letter(); event_bus.flush(timeout=15)
    assert _events_with(_race_marker(victim) + "-dl") == 1 and _events_with(_race_marker(control) + "-dl") == 1


@pytest.mark.xfail(strict=True, reason="TARGET (P1): dead-letter og drain genopliver ikke den slettede ejers tekst; kontrol-ejerens spillede event bevares")
def test_target_dead_letter_does_not_resurrect_deleted_owner_text(two_owners):
    from core.eventbus.bus import event_bus
    from core.services import account_data_controls as adc

    victim, control, vb, cb = two_owners
    _spill_one_event_for(victim); _spill_one_event_for(control)
    adc.delete_all(victim.uid)
    event_bus._drain_dead_letter(); event_bus.flush(timeout=15)
    assert _events_with(_race_marker(victim) + "-dl") == 0 and _events_with(_race_marker(control) + "-dl") == 1


def test_known_gap_late_publication_from_old_work_is_written_after_deletion(two_owners):
    """KNOWN_GAP: gammelt arbejde der publicerer EFTER sletningen (samme session/ejer) skrives uændret; der findes ingen tombstone for den slettede ejer."""
    from core.eventbus.bus import event_bus
    from core.services import account_data_controls as adc

    victim, control, vb, cb = two_owners
    adc.delete_all(victim.uid)
    for o in (victim, control):
        event_bus.publish("channel.chat_message_appended", {"session_id": o.sid, "user_id": o.uid, "text": _race_marker(o) + "-late"})
    event_bus.flush(timeout=15)
    assert _events_with(_race_marker(victim) + "-late") == 1 and _events_with(_race_marker(control) + "-late") == 1


@pytest.mark.xfail(strict=True, reason="TARGET (P1): efter sletning dropper/renser systemet events for den slettede ejer; kontrol-ejerens events skrives uændret")
def test_target_late_publication_for_deleted_owner_is_not_persisted_with_text(two_owners):
    from core.eventbus.bus import event_bus
    from core.services import account_data_controls as adc

    victim, control, vb, cb = two_owners
    adc.delete_all(victim.uid)
    for o in (victim, control):
        event_bus.publish("channel.chat_message_appended", {"session_id": o.sid, "user_id": o.uid, "text": _race_marker(o) + "-late"})
    event_bus.flush(timeout=15)
    assert _events_with(_race_marker(victim) + "-late") == 0 and _events_with(_race_marker(control) + "-late") == 1


# ───────────────────── Almindelig sletning: fortrydelse i 7 dage (kontrakt endnu ikke aftalt) ─────────────────────

@pytest.mark.xfail(strict=True, reason="TARGET (beslutning 3, PLADSHOLDER): almindelig sletning UDEN forudgående rewind efterlader en fortrydelseskopi med sletningstidspunkt; kontrakten "
                   "(tabel/kolonne/API for fortryd og udløb) aftales med Jarvis og erstatter denne test")
def test_target_ordinary_deletion_without_prior_rewind_leaves_undo_copy_with_deletion_time(two_owners):
    from core.runtime.db_core import connect
    from core.services import account_data_controls as adc

    victim, control, vb, cb = two_owners
    adc.delete_all(victim.uid)
    with connect() as c:
        found = []
        for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
            if any(k in t.lower() for k in ("undo", "trash", "rewound", "restore")):
                cols = [r[1].lower() for r in c.execute(f'PRAGMA table_info("{t}")')]
                if any(("delet" in k or "expir" in k) for k in cols):
                    found.append(t)
    assert found, "ingen fortrydelsestabel med sletnings-/udløbstidspunkt"


# ───────────────────── Hele første prompt (ikke kun resuméblokken) og delvis sletning ─────────────────────

import re as _re


def _full_prompt_as(owner, session_id=None):
    from core.identity import workspace_context as wc
    from core.services.prompt_contract import build_visible_chat_prompt_assembly

    sid = session_id or owner.sid
    ctx = wc.set_context(workspace_name=owner.ws, user_id=owner.uid, role="member", session_id=sid)
    try:
        a = build_visible_chat_prompt_assembly(provider="deepseek", model="deepseek-v4-flash", user_message="hej", session_id=sid)
    finally:
        wc.reset_context(ctx)
    return a.text + "\n" + "\n".join(str(m) for m in (a.transcript_messages or []))


def _sections_containing(blob: str, marker: str) -> list[str]:
    out = set()
    for m in _re.finditer(_re.escape(marker), blob):
        hs = list(_re.finditer(r"(?m)^(## .+)$", blob[:m.start()]))
        out.add(hs[-1].group(1).strip() if hs else "(før første overskrift)")
    return sorted(out)


def test_known_gap_full_first_prompt_carries_other_owners_text_only_via_the_events_section(two_owners):
    """KNOWN_GAP (hele prompten, adskilt fra resuméblokken). I denne fixture når den ANDEN ejers beskedtekst ind i kontrol-ejerens fulde første prompt kun
    gennem sektionen «Nylige affektivt-relevante events» — FØR sletning (events er ikke ejer-afgrænset) og EFTER. Den slettede ejers resumé nåede IKKE
    den samlede prompt her, selv om blokken (testen ovenfor) viser det: årsagen er uafklaret (continuity-stien tager kun de seneste N og afrunder/
    dedupliker; hvilke sektioner der er aktive afhænger af prompt-relevans). INGEN konklusion om produktion — kun hvad koden tillader i en isoleret kørsel.
    Varm/kold: to kald i samme tur (samme seneste bruger-besked-id) giver identisk tekst (turcachen); et nyt kald efter sletningen er stadig identisk."""
    from core.services import account_data_controls as adc

    victim, control, vb, cb = two_owners
    before = _full_prompt_as(control)
    assert _sections_containing(before, victim.marker) == ["## Nylige affektivt-relevante events"]
    assert control.marker in before
    adc.delete_all(victim.uid)
    warm1, warm2 = _full_prompt_as(control), _full_prompt_as(control)
    assert warm1 == warm2
    assert _sections_containing(warm1, victim.marker) == ["## Nylige affektivt-relevante events"]


@pytest.mark.xfail(strict=True, reason="TARGET (P1): efter sletning indeholder ingen sektion af en anden ejers fulde første prompt den slettede ejers tekst")
def test_target_full_first_prompt_has_no_deleted_owner_text_in_any_section(two_owners):
    from core.services import account_data_controls as adc

    victim, control, vb, cb = two_owners
    adc.delete_all(victim.uid)
    assert _sections_containing(_full_prompt_as(control), victim.marker) == []


def test_known_gap_deleting_a_single_session_also_exposes_its_summary_to_other_owners(two_owners):
    """KNOWN_GAP (delvis sletning / uafklaret ejerskab): samme mekanisme rammer en ENKELT sletning af en samtale (ikke kun kontosletning) —
    resuméet mister sin beviselige ejer og kan ses i andres resuméblok. Kontrol-ejerens egen blok er uændret."""
    from core.services.chat_sessions import delete_chat_session

    victim, control, vb, cb = two_owners
    assert victim.marker not in _summary_block_as(control)
    assert delete_chat_session(victim.sid) is True
    assert victim.marker in _summary_block_as(control) and control.marker in _summary_block_as(control)


def test_known_gap_partial_account_deletion_keeps_the_exposure(two_owners):
    """KNOWN_GAP: hvis ét lag fejler (her: hjernelaget) men sessionslaget er kørt, er ejerskabsbeviset væk og resuméet synligt for andre; sletningen rapporterer fejlen."""
    from unittest import mock
    from core.services import account_data_controls as adc

    victim, control, vb, cb = two_owners
    with mock.patch.dict(adc._DELETERS, {"brain": lambda uid: {"layer": "brain", "deleted": 0, "failed": 1, "error": "syntetisk"}}):
        res = adc.delete_all(victim.uid)
    assert any(r.get("failed") for r in res["results"])                       # fejlen rapporteres ærligt
    assert victim.marker in _summary_block_as(control)
