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
    run = f"run-{uuid4().hex[:10]}"                       # ejer-bevis for retained/growth: private_brain_records.run_id (Jarvis' _own_runs_sql / Codex' retained_owner_reader)
    with connect() as c:
        db_runtime_misc._ensure_session_summaries_table(c); db_private_brain._ensure_private_brain_records_table(c)
        db_agent_memory.ensure_memory_tables(c); db_embeddings._ensure_memory_embeddings_table(c); db_sensory._ensure_sensory_memories_table(c)
        memory_write_queue._ensure_table(c)
    memory_graph._ensure_tables()
    with connect() as c:
        _seed(c, "session_summaries", session_id=o.sid, summary=f"opsummering {o.marker}-sum",
              created_at=("2026-12-26T11:00:00+00:00" if o.uid.startswith("p1v") else "2026-12-26T10:00:00+00:00"))   # forskellige timer; offerets resumé er det NYESTE, fordi prompt-stierne kun tager de seneste N
        _seed(c, "runtime_contract_candidates", candidate_id=f"cand-{uuid4().hex}", summary=f"kandidat {o.marker}-cand", proposed_value=f"- {o.marker}-cand",
              session_id=o.sid, owner_workspace=o.ws, status="applied", created_at=now, updated_at=now)
        _seed(c, "private_brain_records", record_id=brain_id, summary=f"hjernenote {o.marker}-brn", user_id=o.uid, session_id=o.sid, run_id=run, created_at=now, updated_at=now)
        _seed(c, "private_retained_memory_records", record_id=f"ret-{uuid4().hex}", retained_value=f"bevaret {o.marker}-ret", run_id=run, work_id="", created_at=now)
        # NEGATIV KONTROL: nyeste retained-række UDEN bevist ejer (run_id = session-id, ingen visible_runs/brain-run) — må ALDRIG vises for nogen og slettes ikke på gæt
        _seed(c, "private_retained_memory_records", record_id=f"ret-{uuid4().hex}", retained_value=f"uforbundet {o.marker}-nret", run_id=o.sid, work_id="", created_at="2026-12-26T12:00:05+00:00")
        _seed(c, "private_growth_notes", record_id=f"gro-{uuid4().hex}", lesson=f"laering {o.marker}-gro", run_id=run, work_id="", created_at=now)
        _seed(c, "memory_entities", name_canonical=o.marker + "-ent", name_display=o.marker + "-ent")
        _seed(c, "memory_write_queue", queue_id=f"q-{uuid4().hex}", payload_json=f'{{"session_id":"{o.sid}","t":"{o.marker}-que"}}', created_at=now)
        _seed(c, "agent_memory_summaries", summary_id=f"ams-{uuid4().hex}", gjort=f"gjort {o.marker}-ams", owner_user_id=o.uid, owner_session_id=o.sid, created_at=now)
        _seed(c, "sensory_memories", user_id=o.uid, content=f"sanse {o.marker}-sen", created_at=now)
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
SURVIVORS_TODAY = {"memory_embeddings", "runtime_contract_candidates", "private_growth_notes", "private_retained_memory_records", "session_summaries",
                   "agent_memory_summaries", "memory_write_queue", "memory_entities"}
# P1 (beslutning 3, 26/12-2026): `events` bærer ikke længere beskedtekst — markøren kan derfor aldrig findes der.

# P1 (26/12-2026): fem lag er nu ryddet — events (minimeret), memory_embeddings, runtime_contract_candidates
# (withdrawn), session_summaries og agent_memory_summaries. Fortrydelsesarkivet `deletion_undo_archive` er NYT
# og bevidst ved almindelig sletning (7 dage, beslutning 3).
# STADIG ÅBNE HULLER efter P1 — fire brain-relaterede lag bærer markøren videre:
# Efter P1 + ejer-binding: rækker MED dokumenteret ejer-relation (retained/growth via brain-run) slettes; rækker UDEN (uforbundet retained-række, kø uden user_id, entitet uden kant) står BEVIDST.
P1_OPEN_GAPS = {"memory_entities", "memory_write_queue", "private_retained_memory_records"}
# Fortrydelsesarkivet `deletion_undo_archive` er krypteret med ejerens nøgle (P1, 26/12-2026: Opus' review
# 4fb1a7fb3 fund 3) — en klartekst-scan efter markøren finder den derfor IKKE længere. Rækken findes stadig;
# den kan kun læses med ejerens nøgle.
SURVIVORS_AFTER_P1 = P1_OPEN_GAPS
# FTS-indeks over session_summaries oprettes af ensure_fts_tables under sletningen; ikke et selvstændigt datalag.
FTS_SHADOW_TABLES = {"session_summaries_fts"}


def _has_unresolved_layer(result, layer: str) -> bool:
    """Find en ejerukendt, ikke-talt manual-review post uden at låse resultatets nesting."""
    pending = [result]
    while pending:
        value = pending.pop()
        if isinstance(value, dict):
            if (value.get("attribution") == "unknown"
                    and "count" in value and value["count"] is None
                    and value.get("manual_review_required") is True
                    and (value.get("layer") == layer or layer in (value.get("layers") or []))):
                return True
            pending.extend(value.values())
        elif isinstance(value, list):
            pending.extend(value)
    return False


def _unresolved_signature(result) -> tuple[str, ...]:
    pending = [result]
    layers: set[str] = set()
    while pending:
        value = pending.pop()
        if isinstance(value, dict):
            if (value.get("attribution") == "unknown"
                    and "count" in value and value["count"] is None
                    and value.get("manual_review_required") is True):
                if value.get("layer"):
                    layers.add(str(value["layer"]))
                layers.update(str(layer) for layer in (value.get("layers") or []))
            pending.extend(value.values())
        elif isinstance(value, list):
            pending.extend(value)
    return tuple(sorted(layers))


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
    assert set(tables) == SURVIVORS_AFTER_P1, (set(tables) ^ SURVIVORS_AFTER_P1, tables)
    assert _embedding_rows(vb) == 0                       # P1: vektor-rækken er fjernet
    # kontrol-ejeren er intakt i ALLE lag
    ctables, cfiles = _scan(control.marker, control.uid)
    assert set(ctables) == SURVIVORS_TODAY | OWNER_BOUND_REMOVED_TODAY | FTS_SHADOW_TABLES and sorted(cfiles) == sorted(Path(f).name for f in MARKER_FILES)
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
    assert set(tables) == P1_OPEN_GAPS, (set(tables) ^ P1_OPEN_GAPS)
    assert _embedding_rows(vb) == 0
    ctables, _ = _scan(control.marker, control.uid)
    assert set(ctables) == SURVIVORS_TODAY | OWNER_BOUND_REMOVED_TODAY | FTS_SHADOW_TABLES and _embedding_rows(cb) == 1


def test_invariant_delete_all_reports_unattributed_residue_without_guessing(two_owners):
    from core.services import account_data_controls as adc

    victim, control, vb, cb = two_owners
    result = adc.delete_all(victim.uid)
    tables, files = _scan(victim.marker, victim.uid)
    assert set(tables) == P1_OPEN_GAPS and files == []
    for layer in P1_OPEN_GAPS:
        assert _has_unresolved_layer(result, layer), (layer, result)
    assert _embedding_rows(vb) == 0
    ctables, cfiles = _scan(control.marker, control.uid)            # kontrol-ejeren uændret
    assert set(ctables) == SURVIVORS_TODAY | OWNER_BOUND_REMOVED_TODAY | FTS_SHADOW_TABLES and _embedding_rows(cb) == 1


def test_unrelated_owner_activity_does_not_change_residue_report_categories(two_owners):
    from core.services import account_data_controls as adc
    from core.services import semantic_memory as sm

    victim, _control, _vb, _cb = two_owners
    before = _unresolved_signature(adc.delete_all(victim.uid))
    assert set(before) == P1_OPEN_GAPS

    other_victim = _make_owner("later")
    model_version = sm._memory_model_version()
    dim = 3072 if "openai" in model_version else 768
    _seed_layers(other_victim, dim, model_version)
    after = _unresolved_signature(adc.delete_all(other_victim.uid))
    assert before == after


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


def _events_for_owner(uid: str) -> int:
    """Positiv kontrol via METADATA (beslutning 3: events bærer ingen beskedtekst).
    Tæller persisterede chat-events der nævner ejerens user_id i payloaden."""
    from core.runtime.db_core import connect

    with connect() as c:
        return c.execute(
            "SELECT COUNT(*) FROM events WHERE kind='channel.chat_message_appended' "
            "AND json_extract(payload_json, '$.user_id') = ?",
            (uid,),
        ).fetchone()[0]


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
    """Positiv kontrol via METADATA (beslutning 3): eventen skrives og bærer ejerens user_id — uden beskedtekst."""
    victim, control, vb, cb = two_owners
    obs = _run_with_held_writer([victim, control])
    assert obs["after"] == {victim.uid: 0, control.uid: 0}                 # ingen beskedtekst i events
    assert _events_for_owner(victim.uid) == 1 and _events_for_owner(control.uid) == 1   # men eventen ER persisteret


@pytest.mark.parametrize("path", ["delete_all", "hard_erasure"])
def test_known_gap_race_queued_event_text_is_written_after_deletion(two_owners, path):
    """VENDT (P1, beslutning 3): en event der lå i køen FØR sletningen skrives EFTER den — men uden beskedtekst.
    `events` bærer kun minimal historik; begge ejeres event er persisteret (metadata: user_id), ingen tekst.
    (Før P1: teksten genopstod i `events` for begge.)"""
    from core.services import account_data_controls as adc
    from core.services import data_erasure as de

    victim, control, vb, cb = two_owners
    fn = (lambda: adc.delete_all(victim.uid)) if path == "delete_all" else (lambda: de.erase_user(victim.uid, mode="hard"))
    obs = _run_with_held_writer([victim, control], fn)
    assert obs["delete_error"] is None and obs["delete_blocked_on_queue"] is False, obs   # sletningen venter ikke på køen
    assert obs["after"][control.uid] == 0 and obs["after"][victim.uid] == 0                # ingen beskedtekst i events
    assert _events_for_owner(control.uid) == 1 and _events_for_owner(victim.uid) == 1      # eventen ER persisteret (metadata)


@pytest.mark.parametrize("path", ["delete_all", "hard_erasure"])
def test_target_race_no_message_text_in_events_after_deletion(two_owners, path):
    """P1 (beslutning 3): beskedtekst genopstår ikke i events efter sletning, heller ikke fra en event der var i køen.
    Positiv kontrol via METADATA: kontrol-ejerens event er persisteret (user_id) — uden rå tekst."""
    from core.services import account_data_controls as adc
    from core.services import data_erasure as de

    victim, control, vb, cb = two_owners
    fn = (lambda: adc.delete_all(victim.uid)) if path == "delete_all" else (lambda: de.erase_user(victim.uid, mode="hard"))
    obs = _run_with_held_writer([victim, control], fn)
    assert obs["after"][victim.uid] == 0 and obs["after"][control.uid] == 0
    assert _events_for_owner(control.uid) == 1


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
    assert victim.marker not in _summary_block_as(control)      # P1: resuméet ryger med sessionen
    assert control.marker in _summary_block_as(control)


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
    assert _embedding_rows(vb) == 0                                # P1: vektor-rækken er fjernet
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
    """VENDT (P1, beslutning 3): spildfilen bærer kun minimal historik — ingen beskedtekst, hverken før eller efter sletning —
    og drain skriver ikke teksten tilbage i `events`. Positiv kontrol via METADATA: begge ejeres events er persisteret."""
    from core.eventbus.bus import event_bus
    from core.services import account_data_controls as adc

    victim, control, vb, cb = two_owners
    _spill_one_event_for(victim); _spill_one_event_for(control)
    assert _race_marker(victim) + "-dl" not in _dead_letter_text() and _race_marker(control) + "-dl" not in _dead_letter_text()   # ingen tekst i spild
    adc.delete_all(victim.uid)
    assert _race_marker(victim) + "-dl" not in _dead_letter_text()
    event_bus._drain_dead_letter(); event_bus.flush(timeout=15)
    assert _events_with(_race_marker(victim) + "-dl") == 0 and _events_with(_race_marker(control) + "-dl") == 0
    assert _events_for_owner(victim.uid) == 1 and _events_for_owner(control.uid) == 1


def test_target_dead_letter_does_not_resurrect_deleted_owner_text(two_owners):
    """P1 (beslutning 3): dead-letter og drain genopliver ikke den slettede ejers tekst.
    Positiv kontrol via METADATA: begge ejeres events er persisteret (user_id) — uden rå tekst."""
    from core.eventbus.bus import event_bus
    from core.services import account_data_controls as adc

    victim, control, vb, cb = two_owners
    _spill_one_event_for(victim); _spill_one_event_for(control)
    adc.delete_all(victim.uid)
    event_bus._drain_dead_letter(); event_bus.flush(timeout=15)
    assert _events_with(_race_marker(victim) + "-dl") == 0 and _events_with(_race_marker(control) + "-dl") == 0
    assert _events_for_owner(control.uid) == 1


def test_known_gap_late_publication_from_old_work_is_written_after_deletion(two_owners):
    """VENDT (P1, beslutning 3): gammelt arbejde der publicerer EFTER sletningen skrives — men uden beskedtekst.
    Begge ejeres event er persisteret (metadata: user_id), ingen tekst."""
    from core.eventbus.bus import event_bus
    from core.services import account_data_controls as adc

    victim, control, vb, cb = two_owners
    adc.delete_all(victim.uid)
    for o in (victim, control):
        event_bus.publish("channel.chat_message_appended", {"session_id": o.sid, "user_id": o.uid, "text": _race_marker(o) + "-late"})
    event_bus.flush(timeout=15)
    assert _events_with(_race_marker(victim) + "-late") == 0 and _events_with(_race_marker(control) + "-late") == 0
    assert _events_for_owner(victim.uid) == 1 and _events_for_owner(control.uid) == 1


def test_target_late_publication_for_deleted_owner_is_not_persisted_with_text(two_owners):
    """P1 (beslutning 3): efter sletning persisteres events for den slettede ejer uden beskedtekst.
    Positiv kontrol via METADATA: kontrol-ejerens event er persisteret (user_id) — uden rå tekst."""
    from core.eventbus.bus import event_bus
    from core.services import account_data_controls as adc

    victim, control, vb, cb = two_owners
    adc.delete_all(victim.uid)
    for o in (victim, control):
        event_bus.publish("channel.chat_message_appended", {"session_id": o.sid, "user_id": o.uid, "text": _race_marker(o) + "-late"})
    event_bus.flush(timeout=15)
    assert _events_with(_race_marker(victim) + "-late") == 0 and _events_with(_race_marker(control) + "-late") == 0
    assert _events_for_owner(control.uid) == 1


# ───────────────────── Almindelig sletning: fortrydelse i 7 dage (kontrakt endnu ikke aftalt) ─────────────────────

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

from unittest import mock as _mock

LAYER_TAGS = ("sum", "cand", "brn", "ret", "nret", "gro", "ent", "que", "ams", "sen")


def _assemble(owner, session_id, message="hej"):
    """Byg den rigtige første prompt som `owner`. Returnerer (a.text, transcript_messages som tekst) ADSKILT."""
    from core.identity import workspace_context as wc
    from core.services.prompt_contract import build_visible_chat_prompt_assembly

    ctx = wc.set_context(workspace_name=owner.ws, user_id=owner.uid, role="member", session_id=session_id)
    try:
        a = build_visible_chat_prompt_assembly(provider="deepseek", model="deepseek-v4-flash", user_message=message, session_id=session_id)
    finally:
        wc.reset_context(ctx)
    return a.text, "\n".join(str(m) for m in (a.transcript_messages or []))


def _present(owner, text, transcript):
    """Hvilke lag-markører (og den rå besked-markør = events) fra `owner` findes i text og i transcript — hver for sig."""
    return {"text": sorted(t for t in LAYER_TAGS if f"{owner.marker}-{t}" in text), "transcript": sorted(t for t in LAYER_TAGS if f"{owner.marker}-{t}" in transcript),
            "events_marker_in_text": owner.marker in text.replace(f"{owner.marker}-", ""),
            "events_marker_in_transcript": owner.marker in transcript.replace(f"{owner.marker}-", "")}


class _BuildCounter:
    """Dokumenterer cache hit/miss: tæller kald til selve assembly-byggeren (miss = byggeren kaldes)."""

    def __enter__(self):
        from core.services import prompt_contract as pc
        self.n = 0
        self._orig = pc._build_visible_chat_prompt_assembly_impl

        def counting(*a, **k):
            self.n += 1
            return self._orig(*a, **k)

        self._patch = _mock.patch.object(pc, "_build_visible_chat_prompt_assembly_impl", counting)
        self._patch.start()
        return self

    def __exit__(self, *exc):
        self._patch.stop()


def _clear_turn_cache():
    from core.services import prompt_assembly_turn_cache as tc

    tc.clear()


def _clear_frame_cache():
    """In-process ramme-cache (45 s TTL, pr. bruger) i runtime_cognitive_conductor — overlever turcachen og testgrænser."""
    from core.services import runtime_cognitive_conductor as rcc

    with rcc._FRAME_CACHE_LOCK:
        rcc._FRAME_CACHE.clear()


def _clear_timed_surface_cache():
    """Tredje in-process lag: `runtime_surface_cache._TIMED_CACHE` (tidsbegrænsede overflader)."""
    from core.services import runtime_surface_cache as rsc

    with rsc._TIMED_CACHE_LOCK:
        rsc._TIMED_CACHE.clear()


def _cold():
    _clear_turn_cache(); _clear_frame_cache(); _clear_timed_surface_cache()


def _new_session(owner, text):
    from core.services.chat_sessions import append_chat_message, get_or_create_named_session

    sid = f"p1-new-{uuid4().hex[:8]}"
    get_or_create_named_session(sid, "ny")
    append_chat_message(session_id=sid, role="user", content=text, user_id=owner.uid, workspace_name=owner.ws)
    return sid


def test_prompt_turn_cache_hit_and_miss_is_documented(two_owners):
    """Dokumenterer cache-semantikken (nøgle = session + seneste bruger-besked-id + provider/model/scope): koldt, varmt, ny besked, ny session."""
    victim, control, vb, cb = two_owners
    _clear_turn_cache()
    with _BuildCounter() as bc:
        _assemble(control, control.sid); assert bc.n == 1          # kold: miss
        _assemble(control, control.sid); assert bc.n == 1          # varm: hit (samme session, samme seneste besked)
        from core.services.chat_sessions import append_chat_message
        append_chat_message(session_id=control.sid, role="user", content="ny besked", user_id=control.uid, workspace_name=control.ws)
        _assemble(control, control.sid); assert bc.n == 2          # ny bruger-besked: miss
        _assemble(control, _new_session(control, "x")); assert bc.n == 3   # ny session: miss
        _clear_turn_cache(); _assemble(control, control.sid); assert bc.n == 4   # eksplicit kold: miss


def test_invariant_before_deletion_other_owners_text_does_not_reach_the_control_prompt(two_owners):
    """INVARIANT efter Codex' owner-isolation (d4caad1de): FØR sletning indeholder kontrol-ejerens fulde første prompt (a.text og transcript, alle ni lag-markører og
    den rå event-markør) intet fra den anden ejer. Positiv kontrol: kontrol-ejerens egne resumé/retained-lag er til stede, så sektionerne er aktive.
    (Før Codex' rettelse var dette et KNOWN_GAP: den anden ejers hjernenote og event-tekst nåede ind via `visible_inner_life`, affect-substratet og attention-frame-cachen.)"""
    victim, control, vb, cb = two_owners
    _cold()
    text, tr = _assemble(control, control.sid)
    own, foreign = _present(control, text, tr), _present(victim, text, tr)
    assert {"sum", "ret"} <= set(own["text"])
    assert foreign == {"text": [], "transcript": [], "events_marker_in_text": False, "events_marker_in_transcript": False}


def test_invariant_warm_cache_hit_after_another_owners_deletion_carries_no_deleted_content(two_owners):
    """INVARIANT (efter Codex' scoping): sletning af en ANDEN ejer kræver ikke at kontrol-ejerens varme samling invalideres — den er cache-HIT og indeholder intet fra den slettede ejer
    (alle lag + rå event-markør, text og transcript); kontrol-ejerens eget indhold er bevaret."""
    from core.services import account_data_controls as adc

    victim, control, vb, cb = two_owners
    _cold()
    with _BuildCounter() as bc:
        _assemble(control, control.sid); assert bc.n == 1
        adc.delete_all(victim.uid)
        text, tr = _assemble(control, control.sid)
        assert bc.n == 1                                                    # HIT
    f, own = _present(victim, text, tr), _present(control, text, tr)
    assert f == {"text": [], "transcript": [], "events_marker_in_text": False, "events_marker_in_transcript": False}
    assert {"sum", "ret"} <= set(own["text"])


def test_invariant_deleted_owners_own_prompt_after_deletion_has_no_deleted_layer_content(two_owners):
    from core.services import account_data_controls as adc

    victim, control, vb, cb = two_owners
    _cold()
    _assemble(victim, victim.sid)                                           # varmer ejer-nøglede caches
    adc.delete_all(victim.uid)
    _clear_turn_cache()                                                     # KUN turcachen: sletningen skal selv rydde resten
    sid2 = _new_session(victim, "ny samtale efter egen sletning")
    t, tr = _assemble(victim, sid2, "ny samtale efter egen sletning")
    assert _present(victim, t, tr)["text"] == [] and _present(victim, t, tr)["transcript"] == []


def test_invariant_after_deletion_no_cache_state_exposes_the_deleted_owner_to_another_owner(two_owners):
    """INVARIANT (P1 + Codex): tre kontrollerede tilstande efter `delete_all(victim)` — (1) turcache tømt men ramme-cache varm, (2) alle caches kolde, gammel session,
    (3) alle kolde + reel ny session — indeholder kontrol-ejerens første prompt INTET fra den slettede ejer (text og transcript, alle lag + rå event-markør);
    egne lag er positiv kontrol."""
    from core.services import account_data_controls as adc

    victim, control, vb, cb = two_owners
    _cold()
    _assemble(control, control.sid)
    adc.delete_all(victim.uid)
    _clear_turn_cache()
    states = []
    t, tr = _assemble(control, control.sid); states.append((t, tr))
    _cold()
    t, tr = _assemble(control, control.sid); states.append((t, tr))
    _cold()
    t, tr = _assemble(control, _new_session(control, "ny samtale efter sletning"), "ny samtale efter sletning"); states.append((t, tr))
    for t, tr in states:
        assert _present(victim, t, tr) == {"text": [], "transcript": [], "events_marker_in_text": False, "events_marker_in_transcript": False}
        assert {"sum", "ret"} <= set(_present(control, t, tr)["text"])


def test_target_new_session_after_deletion_has_no_deleted_owner_text_anywhere(two_owners):
    from core.services import account_data_controls as adc

    victim, control, vb, cb = two_owners
    adc.delete_all(victim.uid)
    _cold()
    sid2 = _new_session(control, "ny samtale efter sletning")
    t, tr = _assemble(control, sid2, "ny samtale efter sletning")
    f = _present(victim, t, tr)
    assert f["text"] == [] and f["transcript"] == [] and f["events_marker_in_text"] is False
    assert {"sum", "ret"} <= set(_present(control, t, tr)["text"])        # kontrol-ejerens egne lag er bevaret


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
    assert victim.marker not in _summary_block_as(control)                    # P1: resuméet er ryddet med sessionen


# ───────────────────── Begge ejerretninger og ejer-skift på samme session (Codex' owner-isolation) ─────────────────────

def _invalidate_attention_frame():
    from core.services.prompt_sections import attention_frame as af

    af.invalidate_cognitive_frame_cache()


_NO_FOREIGN = {"text": [], "transcript": [], "events_marker_in_text": False, "events_marker_in_transcript": False}


def test_invariant_owner_a_warm_build_does_not_leak_into_owner_b_in_either_direction(two_owners):
    """INVARIANT (begge retninger, tekst og transcript adskilt, positiv kontrol): efter at ejer A har bygget en prompt (varmer 180 s attention-frame-cachen og de øvrige
    ejer-nøglede caches) indeholder ejer B's prompt intet fra A — og omvendt. Turcachen tømmes mellem byggene så KUN de øvrige caches kan lække.
    Fanger en global frame-cache (mutation: attention_frame uden ejer-nøgle)."""
    victim, control, vb, cb = two_owners
    for first, second in ((victim, control), (control, victim)):
        _cold(); _invalidate_attention_frame()
        t1, tr1 = _assemble(first, first.sid)
        assert {"sum", "ret"} <= set(_present(first, t1, tr1)["text"])           # første ejers eget resumé og egen BUNDNE retained-række er aktive
        _clear_turn_cache()
        t2, tr2 = _assemble(second, second.sid)
        assert {"sum", "ret"} <= set(_present(second, t2, tr2)["text"])          # positiv kontrol for den anden
        f = _present(first, t2, tr2)
        assert f == _NO_FOREIGN, (first.uid[:4], f)


def test_invariant_same_session_owner_switch_does_not_serve_the_previous_owners_assembly(two_owners):
    """INVARIANT: samme session + samme seneste bruger-besked, men et ANDET verificeret princip ⇒ cache-MISS (nøglen indeholder ejeren) og intet fra den første ejer.
    Fanger en turcache-nøgle uden ejer (mutation: prompt_assembly_runtime)."""
    victim, control, vb, cb = two_owners
    _cold(); _invalidate_attention_frame()
    with _BuildCounter() as bc:
        t1, tr1 = _assemble(victim, victim.sid); assert bc.n == 1
        t2, tr2 = _assemble(control, victim.sid)                               # ejer-skift på victims session
        assert bc.n == 2                                                       # miss: ikke victims cachede samling
    assert _present(victim, t2, tr2)["text"] == [] and _present(victim, t2, tr2)["transcript"] == []


def test_invariant_retained_support_signal_is_owner_bound_both_directions_and_unbound_rows_show_for_nobody(two_owners):
    """INVARIANT (Codex 91f66a86e, `retained_owner_reader`): i begge retninger viser «Retained memory support signal» KUN ejerens egen, BEVISTE række (ejer-bevis: brain-run), aldrig den
    anden ejers — og den NYESTE række uden bevist ejer (negativ kontrol, tag `uret`) vises for ingen. Positiv kontrol: egen bundet række vises."""
    victim, control, vb, cb = two_owners
    for first, second in ((victim, control), (control, victim)):
        _cold(); _invalidate_attention_frame()
        _assemble(first, first.sid)
        _clear_turn_cache()
        t, tr = _assemble(second, second.sid)
        mine, other = _present(second, t, tr), _present(first, t, tr)
        assert "ret" in mine["text"] and "nret" not in mine["text"]                    # egen bundet vises; egen ubundet (nyeste) vises ikke
        assert "ret" not in other["text"] and "nret" not in other["text"]               # den andens vises ikke (hverken bundet eller ubundet)
