"""P1 sletningsdækning (plan 26/12-2026): afledte lag under delete_all / erase_user(hard).

Isoleret og syntetisk: `isolated_runtime` + tmp-HOME, `_assert_isolated(tmp_path)` (som test_zz_h8_jarvis), workspace-rod
flyttet til tmp. Ejer A slettes; ejer B er KONTROL og skal være byte-for-byte uændret. Ingen model, ingen produktion.

Hvert spørgsmål testes for sig (de kan svare forskelligt, og det er pointen):
  fysisk rest · indekstræf (FTS) · autoriseret genfinding · fallback-scan · første prompt i ny session · varm/kold cache
"""
from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import numpy as np
import pytest

DIM = 8


def _assert_isolated(tmp_path) -> None:
    from core.runtime import db_core

    dbp = Path(db_core.DB_PATH).resolve()
    if Path(tmp_path).resolve() not in dbp.parents:
        raise AssertionError(f"testen er ikke isoleret: db_core.DB_PATH={dbp} ligger ikke under {tmp_path}")


def _vec() -> bytes:
    v = np.zeros(DIM, dtype=np.float32)
    v[0] = 1.0
    return v.tobytes()


NOW = "2026-12-26T12:00:00+00:00"


class World:
    """Seedede ejere + id'er. `ids[uid]` rummer alle id'er der identificerer ejerens rækker."""

    def __init__(self) -> None:
        self.ids: dict[str, dict] = {}


@pytest.fixture(scope="module")
def chroma_dirs(tmp_path_factory):
    """Chroma-mapper delt af hele modulet: hver ny PersistentClient på en NY sti hænger efter ~24 klienter i samme
    proces (målt). Id'erne er unikke pr. test, så deling giver ingen krydskontaminering."""
    pytest.importorskip("chromadb")
    return tmp_path_factory.mktemp("chroma_substrate"), tmp_path_factory.mktemp("chroma_episodes")


@pytest.fixture
def world(isolated_runtime, tmp_path, monkeypatch, chroma_dirs):
    _assert_isolated(tmp_path)
    from core.runtime import workspace_paths
    from core.services import connectors, experience_episodes, experience_substrate, keyring_store

    jhome = tmp_path / "jhome"
    monkeypatch.setattr(workspace_paths, "_jarvis_home", lambda: jhome)
    monkeypatch.setattr(keyring_store, "_keyring", lambda: None)
    monkeypatch.setattr(connectors, "list_for_user", lambda uid: [])
    monkeypatch.setattr(experience_substrate, "CHROMADB_DIR", chroma_dirs[0])
    monkeypatch.setattr(experience_episodes, "_get_chroma_path", lambda: chroma_dirs[1])
    monkeypatch.setattr(experience_episodes, "_CHROMA_CLIENT", None)
    monkeypatch.setattr(experience_episodes, "_CHROMA_COLLECTION", None)

    from core.identity import user_db
    w = World()
    w.tmp = tmp_path
    for label in ("a", "b"):
        uid = user_db.create_user(email=f"p1-{label}-{uuid4().hex[:6]}@example.test", name=label.upper(), password="password123")["user_id"]
        w.ids[label] = _seed(uid, "zq" + label + uuid4().hex[:8], tmp_path)
    w.a, w.b = w.ids["a"], w.ids["b"]
    return w


def _seed(uid: str, mk: str, tmp_path) -> dict:
    from core.runtime import db_agent_memory, db_embeddings, db_private_brain, db_sensory
    from core.runtime.db_core import connect
    from core.runtime.db_fts import ensure_fts_tables
    from core.runtime.db_runtime_executive_signals import _ensure_runtime_contract_candidate_table
    from core.runtime.db_runtime_misc import _ensure_session_summaries_table
    from core.runtime.workspace_paths import workspace_dir
    from core.services import experience_episodes, experience_substrate, memory_graph, memory_write_queue, proactive_candidates
    from core.services.chat_sessions import create_chat_session
    from core.services.workspace_crypto import write_text_for_path

    ids: dict = {"uid": uid, "mk": mk}
    sess = create_chat_session(title="t", ejer=uid)
    sid = str(sess.get("session_id") or sess.get("id"))
    run = f"run-{mk}"
    rec, sen, ep = f"brn-{mk}", f"sen-{mk}", f"ep-{mk}"
    ids.update(sid=sid, run=run, rec=rec, sen=sen, ep=ep)
    with connect() as c:
        _ensure_session_summaries_table(c)
        db_embeddings._ensure_memory_embeddings_table(c)
        db_private_brain._ensure_private_brain_records_table(c)
        db_sensory._ensure_sensory_memories_table(c)
        db_agent_memory.ensure_memory_tables(c)
        memory_write_queue._ensure_table(c)
        proactive_candidates.ensure_table(c)
        _ensure_runtime_contract_candidate_table(c)
        ensure_fts_tables(c)
        c.execute("INSERT INTO chat_messages(message_id,session_id,role,content,user_id,created_at) VALUES (?,?,?,?,?,?)",
                  (f"m-{mk}", sid, "user", f"besked {mk}", uid, NOW))
        c.execute("INSERT INTO session_summaries(session_id,run_id,summary,key_topics,decisions_made,created_at) VALUES (?,?,?,?,?,?)",
                  (sid, run, f"resume {mk}", f"emne {mk}", "", NOW))
        c.execute("INSERT INTO experience_episodes(episode_id,session_id,context_text,tool_sequence_json,outcome_signals_json,chromadb_id,created_at) "
                  "VALUES (?,?,?,?,?,?,?)", (ep, sid, f"ctx {mk}", "[]", "{}", ep, NOW))
        c.execute("INSERT INTO private_brain_records(record_id,run_id,session_id,summary,user_id,status,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?)",
                  (rec, run, sid, f"brain {mk}", uid, "active", NOW, NOW))
        c.execute("INSERT INTO sensory_memories(id,timestamp,modality,content,user_id) VALUES (?,?,?,?,?)", (sen, NOW, "vision", f"sans {mk}", uid))
        for tbl, sid_ in (("private_brain_records", rec), ("sensory_memories", sen)):
            c.execute("INSERT INTO memory_embeddings(source_table,source_id,modality,content_hash,embedding,model_version,indexed_at) VALUES (?,?,?,?,?,?,?)",
                      (tbl, sid_, "text", mk, _vec(), "synthetic-v1", NOW))
        c.execute("INSERT INTO private_retained_memory_records(record_id,source,run_id,work_id,retained_value,retained_kind,retention_scope,confidence,created_at) "
                  "VALUES (?,?,?,?,?,?,?,?,?)", (f"ret-{mk}", "s", run, f"visible-work:{run}", f"retained {mk}", "k", "sc", "m", NOW))
        c.execute("INSERT INTO private_growth_notes(record_id,source,run_id,work_id,learning_kind,lesson,created_at) VALUES (?,?,?,?,?,?,?)",
                  (f"gro-{mk}", "s", run, f"visible-work:{run}", "k", f"laering {mk}", NOW))
        c.execute("INSERT INTO private_promotion_decisions(decision_id,source,run_id,work_id,promotion_target,promotion_action,promotion_scope,confidence,created_at) "
                  "VALUES (?,?,?,?,?,?,?,?,?)", (f"pro-{mk}", "s", run, f"visible-work:{run}", f"mål {mk}", "a", "sc", "m", NOW))
        c.execute("INSERT INTO agent_memory_summaries(summary_id,agent_id,owner_user_id,owner_session_id,assignment_id,status,gjort,besluttet,aabent,created_at) "
                  "VALUES (?,?,?,?,?,?,?,?,?,?)", (f"ams-{mk}", f"ag-{mk}", uid, sid, f"asg-{mk}", "done", f"gjort {mk}", "", "", NOW))
        c.execute("INSERT INTO agent_memory_notes(note_id,agent_id,owner_user_id,owner_session_id,version,content,author,created_at) VALUES (?,?,?,?,?,?,?,?)",
                  (f"amn-{mk}", f"ag-{mk}", uid, sid, 1, f"note {mk}", "agent", NOW))
        c.execute("INSERT INTO memory_write_queue(queue_id,queue_type,payload_json,created_at) VALUES (?,?,?,?)",
                  (f"q-{mk}", "brain", json.dumps({"user_id": uid, "text": f"kø {mk}"}), NOW))
        c.execute("INSERT INTO proactive_candidates(candidate_id,source,text,norm_text,created_at,updated_at,user_id) VALUES (?,?,?,?,?,?,?)",
                  (f"pc-{mk}", "t", f"forslag {mk}", f"forslag {mk}", NOW, NOW, uid))
        c.execute("INSERT INTO runtime_contract_candidates(candidate_id,candidate_type,target_file,status,source_kind,source_mode,session_id,run_id,summary,created_at,updated_at) "
                  "VALUES (?,?,?,?,?,?,?,?,?,?,?)", (f"rcc-s-{mk}", "t", "USER.md", "pending", "k", "m", sid, "", f"kandidat {mk}", NOW, NOW))
        c.execute("INSERT INTO runtime_contract_candidates(candidate_id,candidate_type,target_file,status,source_kind,source_mode,session_id,run_id,summary,created_at,updated_at) "
                  "VALUES (?,?,?,?,?,?,?,?,?,?,?)", (f"rcc-r-{mk}", "t", "USER.md", "pending", "k", "m", "", run, f"kandidat-run {mk}", NOW, NOW))
        c.execute("INSERT INTO events(kind,payload_json,created_at) VALUES (?,?,?)",
                  ("chat.message", json.dumps({"session_id": sid, "content": f"INDHOLD {mk}", "role": "user"}), NOW))
        c.commit()
    memory_graph._ensure_tables()
    memory_graph.record_triple(f"{mk}-x", "kender", f"{mk}-y", evidence=rec)
    # Uattribuerbar kant (fri label) — UAFKLARET lag: må hverken slettes på gæt eller kobles til nogen ejer.
    memory_graph.record_triple(f"{mk}-u", "kender", f"{mk}-v", evidence="text")
    # Chroma (begge lagre) med eksplicitte vektorer — ingen embeddingmodel.
    meta = {"session_id": sid, "episode_id": ep}
    experience_substrate._get_chroma_collection().add(ids=[f"ep_{ep}"], embeddings=[[1.0, 0.0, 0.0]], metadatas=[meta], documents=[mk])
    experience_episodes._get_collection().add(ids=[ep], embeddings=[[1.0, 0.0, 0.0]], metadatas=[meta], documents=[mk])
    # Identitets- + daglige filer (krypteret når nøgle/flag findes; ellers plaintext — samme sti-regel).
    ws = Path(workspace_dir(uid))
    (ws / "memory" / "daily").mkdir(parents=True, exist_ok=True)
    write_text_for_path(ws / "MEMORY.md", f"husk {mk}")
    write_text_for_path(ws / "USER.md", f"bruger {mk}")
    write_text_for_path(ws / "memory" / "daily" / "2026-12-01.md", f"dag {mk}")
    ids["ws"] = ws
    return ids


# ── sonder: ét spørgsmål pr. funktion ────────────────────────────────────────

def physical(ids: dict) -> dict[str, int]:
    """FYSISK rest: findes rækken stadig i databasen/på disken?"""
    from core.runtime.db_core import connect
    from core.services.workspace_crypto import read_text_for_path
    mk, uid, sid, run = ids["mk"], ids["uid"], ids["sid"], ids["run"]
    q = {
        "chat_sessions": ("SELECT COUNT(*) FROM chat_sessions WHERE session_id=?", (sid,)),
        "chat_messages": ("SELECT COUNT(*) FROM chat_messages WHERE session_id=?", (sid,)),
        "session_summaries": ("SELECT COUNT(*) FROM session_summaries WHERE session_id=?", (sid,)),
        "experience_episodes": ("SELECT COUNT(*) FROM experience_episodes WHERE session_id=?", (sid,)),
        "private_brain_records": ("SELECT COUNT(*) FROM private_brain_records WHERE user_id=?", (uid,)),
        "sensory_memories": ("SELECT COUNT(*) FROM sensory_memories WHERE user_id=?", (uid,)),
        "memory_embeddings": ("SELECT COUNT(*) FROM memory_embeddings WHERE content_hash=?", (mk,)),
        "private_retained_memory_records": ("SELECT COUNT(*) FROM private_retained_memory_records WHERE retained_value LIKE ?", (f"%{mk}%",)),
        "private_growth_notes": ("SELECT COUNT(*) FROM private_growth_notes WHERE lesson LIKE ?", (f"%{mk}%",)),
        "private_promotion_decisions": ("SELECT COUNT(*) FROM private_promotion_decisions WHERE promotion_target LIKE ?", (f"%{mk}%",)),
        "agent_memory_summaries": ("SELECT COUNT(*) FROM agent_memory_summaries WHERE owner_user_id=?", (uid,)),
        "agent_memory_notes": ("SELECT COUNT(*) FROM agent_memory_notes WHERE owner_user_id=?", (uid,)),
        "memory_write_queue": ("SELECT COUNT(*) FROM memory_write_queue WHERE payload_json LIKE ?", (f"%{mk}%",)),
        "memory_edges": ("SELECT COUNT(*) FROM memory_edges WHERE evidence=?", (ids["rec"],)),
        "memory_entities": ("SELECT COUNT(*) FROM memory_entities WHERE name_canonical LIKE ? AND name_canonical LIKE '%-x' OR name_canonical LIKE ? AND name_canonical LIKE '%-y'", (f"%{mk}%", f"%{mk}%")),
        # kandidater: rækken må gerne findes (state → withdrawn) men uden indhold og ikke aktiv
        "proactive_candidates_live": ("SELECT COUNT(*) FROM proactive_candidates WHERE user_id=? AND (status != 'withdrawn' OR text != '')", (uid,)),
        "runtime_contract_candidates_live": ("SELECT COUNT(*) FROM runtime_contract_candidates WHERE candidate_id IN (?,?) AND (status != 'withdrawn' OR summary != '')", (f"rcc-s-{mk}", f"rcc-r-{mk}")),
        "events_with_content": ("SELECT COUNT(*) FROM events WHERE payload_json LIKE ?", (f"%INDHOLD {mk}%",)),
    }
    out: dict[str, int] = {}
    with connect() as c:
        for k, (sql, p) in q.items():
            out[k] = int(c.execute(sql, p).fetchone()[0])
    ws = ids["ws"]
    out["memory_file_MEMORY"] = int(bool((read_text_for_path(ws / "MEMORY.md") or "").strip()))
    out["memory_file_USER"] = int(bool((read_text_for_path(ws / "USER.md") or "").strip()))
    out["memory_file_daily"] = int(bool((read_text_for_path(ws / "memory" / "daily" / "2026-12-01.md") or "").strip()))
    out["chroma_substrate"] = len(_chroma_ids("substrate", sid))
    out["chroma_episodes"] = len(_chroma_ids("episodes", sid))
    return out


def _chroma_ids(which: str, sid: str) -> list[str]:
    from core.services import experience_episodes, experience_substrate
    coll = experience_substrate._get_chroma_collection() if which == "substrate" else experience_episodes._get_collection()
    return coll.get(where={"session_id": sid})["ids"]


def index_hits(ids: dict) -> dict[str, int]:
    """INDEKSTRÆF: kan FTS-indekserne (external content) stadig finde ejerens tekst?"""
    from core.runtime.db_core import connect
    mk = ids["mk"]
    out = {}
    with connect() as c:
        out["session_summaries_fts"] = len(c.execute("SELECT rowid FROM session_summaries_fts WHERE session_summaries_fts MATCH ?", (f'"{mk}"',)).fetchall())
        out["chat_messages_fts"] = len(c.execute("SELECT rowid FROM chat_messages_fts WHERE chat_messages_fts MATCH ?", (f'"{mk}"',)).fetchall())
    return out


def authorized(ids: dict) -> set[str]:
    """AUTORISERET GENFINDING: `_authorized_private_ids` (databasen er autoriteten ved søgetidspunktet)."""
    from core.services import semantic_memory as sm
    return (sm._authorized_private_ids("private_brain_records", [ids["rec"]], (ids["uid"],))
            | sm._authorized_private_ids("sensory_memories", [ids["sen"]], (ids["uid"],)))


def fallback_scan(ids: dict) -> set[str]:
    """FALLBACK: den gamle fuldskanning (`iter_embedding_batches`) med ejerens scope."""
    from core.runtime.db_embeddings import iter_embedding_batches
    found = set()
    for batch in iter_embedding_batches(source_tables=["private_brain_records", "sensory_memories"], user_id=ids["uid"],
                                        private_statuses=("active", "settling", "fading", "completed")):
        found.update(r["source_id"] for r in batch)
    return found


def first_prompt_sources(ids: dict, monkeypatch) -> dict:
    """FØRSTE PROMPT I NY SESSION: det de prompt-bærende læsevejer kan give i en frisk session for ejeren — session-
    resuméer (FTS, scopet), semantisk søgning (fallback-scan) og identitetsfilerne. Embeddingen er stub (ingen model)."""
    from core.identity import workspace_context as wc
    from core.runtime.db_fts import search_session_summaries
    from core.services import semantic_memory as sm
    from core.services.workspace_crypto import read_text_for_path
    monkeypatch.setattr(sm, "_memory_embed_text", lambda text: np.eye(DIM, dtype=np.float32)[0])
    monkeypatch.setattr(sm, "_memory_model_version", lambda: "synthetic-v1")
    token = wc.set_context(workspace_name="x", user_id=ids["uid"])
    try:
        summaries = search_session_summaries(ids["mk"])
        sem = sm.search("hvad som helst", source_tables=["private_brain_records", "sensory_memories"], min_score=0.1)
    finally:
        wc.reset_context(token)
    files = " ".join((read_text_for_path(ids["ws"] / n) or "") for n in ("MEMORY.md", "USER.md"))
    return {"summaries": [s for s in summaries if ids["mk"] in json.dumps(s, default=str)],
            "semantic": [h["source_id"] for h in sem if h["source_id"] in (ids["rec"], ids["sen"])],
            "files_mention": ids["mk"] in files}


def _all(ids):
    return physical(ids), index_hits(ids), authorized(ids), fallback_scan(ids)


# ── tests ────────────────────────────────────────────────────────────────────

def test_seed_both_owners_visible_in_every_probe(world):
    for ids in (world.a, world.b):
        phys, idx, auth, fb = _all(ids)
        assert all(v >= 1 for k, v in phys.items() if not k.endswith("_live")), phys
        assert phys["proactive_candidates_live"] == 1 and phys["runtime_contract_candidates_live"] == 2
        assert idx == {"session_summaries_fts": 1, "chat_messages_fts": 1}
        assert auth == {ids["rec"], ids["sen"]} and fb == {ids["rec"], ids["sen"]}


def test_delete_all_physical_remainder_per_layer_and_control_owner(world):
    from core.services import account_data_controls as adc
    control_before = physical(world.b)
    res = adc.delete_all(world.a["uid"])
    assert all(not r.get("failed") for r in res["results"]), res
    after = physical(world.a)
    live = {k: v for k, v in after.items() if v}
    assert live == {}, f"fysisk rest efter delete_all: {live}"
    assert physical(world.b) == control_before, "kontrol-ejer B er ændret"


def test_delete_all_candidates_are_withdrawn_and_scrubbed_not_just_flagged(world):
    from core.runtime.db_core import connect
    from core.services import account_data_controls as adc
    adc.delete_all(world.a["uid"])
    mk = world.a["mk"]
    with connect() as c:
        pc = c.execute("SELECT status,text,norm_text FROM proactive_candidates WHERE candidate_id=?", (f"pc-{mk}",)).fetchone()
        rc = [tuple(r) for r in c.execute("SELECT status,summary,status_reason FROM runtime_contract_candidates WHERE candidate_id IN (?,?)", (f"rcc-s-{mk}", f"rcc-r-{mk}"))]
        pb = c.execute("SELECT status FROM proactive_candidates WHERE candidate_id=?", (f"pc-{world.b['mk']}",)).fetchone()
    assert tuple(pc) == ("withdrawn", "", "")
    assert rc == [("withdrawn", "", "user_deleted")] * 2
    assert pb[0] != "withdrawn"


def test_delete_all_index_hits_gone_control_still_found(world):
    from core.services import account_data_controls as adc
    adc.delete_all(world.a["uid"])
    assert index_hits(world.a) == {"session_summaries_fts": 0, "chat_messages_fts": 0}
    assert index_hits(world.b) == {"session_summaries_fts": 1, "chat_messages_fts": 1}


def test_delete_all_authorized_retrieval_and_fallback_scan(world):
    from core.services import account_data_controls as adc
    adc.delete_all(world.a["uid"])
    assert authorized(world.a) == set()
    assert fallback_scan(world.a) == set()
    assert authorized(world.b) == {world.b["rec"], world.b["sen"]}
    assert fallback_scan(world.b) == {world.b["rec"], world.b["sen"]}


def test_delete_all_first_prompt_in_new_session_has_nothing_of_deleted_owner(world, monkeypatch):
    from core.services import account_data_controls as adc
    before = first_prompt_sources(world.a, monkeypatch)
    assert before["summaries"] and before["semantic"] and before["files_mention"]   # sonden kan se noget FØR
    adc.delete_all(world.a["uid"])
    after = first_prompt_sources(world.a, monkeypatch)
    assert after == {"summaries": [], "semantic": [], "files_mention": False}
    ctrl = first_prompt_sources(world.b, monkeypatch)
    assert ctrl["summaries"] and set(ctrl["semantic"]) == {world.b["rec"], world.b["sen"]} and ctrl["files_mention"]


def test_warm_and_cold_vector_index_after_delete(world, monkeypatch):
    from core.services import semantic_memory as sm
    from core.services import semantic_vector_index as svi
    from core.identity import workspace_context as wc
    from core.services import account_data_controls as adc
    monkeypatch.setattr(sm, "_memory_embed_text", lambda text: np.eye(DIM, dtype=np.float32)[0])
    monkeypatch.setattr(sm, "_memory_model_version", lambda: "synthetic-v1")
    monkeypatch.setattr(svi, "enabled", lambda: True)
    warm = svi.build("synthetic-v1", dim=DIM)              # VARM: bygget FØR sletningen, indeholder A's vektorer
    assert ("private_brain_records", world.a["rec"]) in warm.where
    holder = {"idx": warm}
    monkeypatch.setattr(svi, "get", lambda version: holder["idx"])

    def search_as(ids):
        tok = wc.set_context(workspace_name="x", user_id=ids["uid"])
        try:
            return {h["source_id"] for h in sm.search("q", source_tables=["private_brain_records", "sensory_memories"], min_score=0.1)}
        finally:
            wc.reset_context(tok)

    assert search_as(world.a) == {world.a["rec"], world.a["sen"]}
    adc.delete_all(world.a["uid"])
    # Varm cache er forældet (indeholder stadig A) — men autorisation slås op i databasen ved søgetidspunktet.
    assert ("private_brain_records", world.a["rec"]) in warm.where
    assert search_as(world.a) == set()
    assert search_as(world.b) == {world.b["rec"], world.b["sen"]}
    # KOLD: genopbygget efter sletning kender ikke A's vektorer fysisk.
    holder["idx"] = svi.build("synthetic-v1", dim=DIM)
    assert ("private_brain_records", world.a["rec"]) not in holder["idx"].where
    assert ("sensory_memories", world.a["sen"]) not in holder["idx"].where
    assert search_as(world.a) == set()
    assert search_as(world.b) == {world.b["rec"], world.b["sen"]}


def test_events_keep_minimal_history_without_message_content(world):
    from core.runtime.db_core import connect
    from core.services import account_data_controls as adc
    adc.delete_all(world.a["uid"])
    with connect() as c:
        a = [json.loads(r[1]) for r in c.execute("SELECT kind,payload_json FROM events WHERE payload_json LIKE ?", (f'%{world.a["sid"]}%',))]
        b = [json.loads(r[0]) for r in c.execute("SELECT payload_json FROM events WHERE payload_json LIKE ?", (f'%{world.b["sid"]}%',))]
    assert a and all("content" not in p and p.get("scrubbed") for p in a)
    assert a[0]["session_id"] == world.a["sid"] and a[0]["role"] == "user"       # minimal historik bevaret
    assert b and b[0]["content"].startswith("INDHOLD") and "scrubbed" not in b[0]    # kontrol urørt


def test_chroma_episodes_removed_in_both_stores_control_kept(world):
    from core.services import account_data_controls as adc
    assert _chroma_ids("substrate", world.a["sid"]) and _chroma_ids("episodes", world.a["sid"])
    res = adc.delete_all(world.a["uid"])
    assert res["results"][0]["chroma"]["failed"] == 0
    assert _chroma_ids("substrate", world.a["sid"]) == [] and _chroma_ids("episodes", world.a["sid"]) == []
    assert len(_chroma_ids("substrate", world.b["sid"])) == 1 and len(_chroma_ids("episodes", world.b["sid"])) == 1


def test_unresolved_graph_edges_without_owner_evidence_are_never_guessed(world):
    from core.runtime.db_core import connect
    from core.services import account_data_controls as adc
    from core.services.derived_data_erasure import UNRESOLVED_LAYERS
    adc.delete_all(world.a["uid"])
    with connect() as c:
        assert c.execute("SELECT COUNT(*) FROM memory_edges WHERE evidence='text'").fetchone()[0] == 2   # begge ejeres, urørt
    assert any("memory_edges" in k for k in UNRESOLVED_LAYERS)


def test_owner_bound_graph_edges_from_the_producer_form_are_removed(world):
    """Kanter fra producentens form (fri evidence-label + owner_user_id) ryddes for ejeren.

    Målt 26/12-2026 på den levende DB: `evidence` er en fri label i 18.558 af 18.569 kanter og
    matcher aldrig et record_id. Uden `owner_user_id` var kanten ikke attribuerbar, og
    sletningen i erase_brain_derived ramte nul rækker i produktionen.
    """
    from core.runtime.db_core import connect
    from core.services import account_data_controls as adc, memory_graph

    for ids in (world.a, world.b):
        assert memory_graph.record_triple(
            f"{ids['mk']}-p", "kender", f"{ids['mk']}-q",
            evidence="memory.md::syntetisk heading", owner_user_id=ids["uid"])

    adc.delete_all(world.a["uid"])

    with connect() as c:
        a_left = c.execute(
            "SELECT COUNT(*) FROM memory_edges WHERE owner_user_id=?", (world.a["uid"],)).fetchone()[0]
        b_left = c.execute(
            "SELECT COUNT(*) FROM memory_edges WHERE owner_user_id=?", (world.b["uid"],)).fetchone()[0]
    assert a_left == 0, "ejerens egne kanter skal væk"
    assert b_left == 1, "kontrol-ejerens kant skal være urørt"


def test_owned_session_ids_never_include_another_owners_session(world):
    from core.runtime.db_core import connect
    from core.services.derived_data_erasure import owned_session_ids
    with connect() as c:
        # A har skrevet en besked i B's session (fx migreret/delt): sessionen er B's og må aldrig regnes som A's.
        c.execute("INSERT INTO chat_messages(message_id,session_id,role,content,user_id,created_at) VALUES (?,?,?,?,?,?)",
                  ("m-cross", world.b["sid"], "user", "x", world.a["uid"], NOW))
        c.commit()
        assert owned_session_ids(c, world.a["uid"]) == [world.a["sid"]]
        assert owned_session_ids(c, "") == []


def test_layer_deleters_alone_cover_their_derived_layers(world):
    """delete_layer('senses') og ('brain') rammer kun deres egne afledte lag — ikke samtalerne."""
    from core.services import account_data_controls as adc
    adc.delete_layer(world.a["uid"], "senses")
    p = physical(world.a)
    assert p["sensory_memories"] == 0 and p["chat_messages"] == 1 and p["private_brain_records"] == 1
    adc.delete_layer(world.a["uid"], "brain")
    p = physical(world.a)
    assert p["private_brain_records"] == 0 and p["memory_embeddings"] == 0 and p["agent_memory_summaries"] == 0 and p["chat_messages"] == 1


# ── erase_user(hard) ─────────────────────────────────────────────────────────

def test_erase_user_hard_covers_every_layer_and_reports_only_the_key_gap(world):
    from core.identity import user_db
    from core.runtime.db_core import connect
    from core.services import data_erasure
    control_before = physical(world.b)
    res = data_erasure.erase_user(world.a["uid"], mode="hard")
    assert res["status"] == "error" and res["error"] == "key_backend_provenance_unknown"   # kun nøgle/konto-resten
    assert res["data_erased"] is True and res["workspace_wiped"] is True
    assert user_db.get_user(world.a["uid"]) is not None                                      # konto-rækken bevares bevidst
    live = {k: v for k, v in physical(world.a).items() if v and not k.startswith("memory_file")}
    assert live == {}, live
    assert not world.a["ws"].exists()
    assert index_hits(world.a) == {"session_summaries_fts": 0, "chat_messages_fts": 0}
    assert authorized(world.a) == set() and fallback_scan(world.a) == set()
    assert physical(world.b) == control_before
    with connect() as c:
        assert c.execute("SELECT COUNT(*) FROM user_erasure_aliases WHERE user_id=?", (world.a["uid"],)).fetchone()[0] >= 1


def test_erase_user_hard_is_idempotent_retry(world):
    from core.services import data_erasure
    data_erasure.erase_user(world.a["uid"], mode="hard")
    again = data_erasure.erase_user(world.a["uid"], mode="hard")
    assert again["error"] == "key_backend_provenance_unknown" and again["data_erased"] is True


def test_erase_user_hard_reports_cleanup_incomplete_on_a_real_partial_failure(world, monkeypatch):
    from core.services import derived_data_erasure as dde
    from core.services import data_erasure
    monkeypatch.setattr(dde, "erase_session_derived", lambda conn, uid, sids: (_ for _ in ()).throw(RuntimeError("synthetic")))
    res = data_erasure.erase_user(world.a["uid"], mode="hard")
    assert res["status"] == "error" and res["error"] == "cleanup_incomplete"
    assert any(r.get("failed") for r in res["memory_layers"]["results"])
    assert physical(world.a)["chat_messages"] == 0            # konto + nøgler bevaret til retry, men intet gættet væk
    assert physical(world.a)["session_summaries"] == 1        # det fejlede afledte lag står stadig — og det siges


def test_erase_user_hard_pre_cleanup_failure_reports_cleanup_incomplete(world, monkeypatch):
    from core.services import data_erasure
    from core.services import derived_data_erasure as dde
    monkeypatch.setattr(dde, "erase_brain_derived", lambda conn, uid: (_ for _ in ()).throw(RuntimeError("synthetic")))
    res = data_erasure.erase_user(world.a["uid"], mode="hard")
    assert res["status"] == "error" and res["error"] == "cleanup_incomplete"
    assert physical(world.a)["private_brain_records"] == 1     # ejer-rækkerne er IKKE slettet før de afledte lag er ryddet


# ── 7-dages fortryd, endelig sletning, pause-flag ────────────────────────────

def _archive_rows():
    from core.runtime.db_core import connect
    with connect() as c:
        if not c.execute("SELECT 1 FROM sqlite_master WHERE name='deletion_undo_archive'").fetchone():
            return []
        return [tuple(r) for r in c.execute("SELECT user_id,layer,created_at,expires_at,payload_json FROM deletion_undo_archive ORDER BY layer")]


def test_ordinary_delete_keeps_a_7_day_undo_copy_of_base_layers_only(world):
    from core.services import account_data_controls as adc
    from core.services.deletion_undo import _decrypt_payload, encryption_key
    adc.delete_all(world.a["uid"])
    rows = _archive_rows()
    assert {r[1] for r in rows} == {"sessions", "senses", "brain", "identity"} and {r[0] for r in rows} == {world.a["uid"]}
    key = encryption_key(world.a["uid"])
    for _uid, _layer, created, expires, payload in rows:
        assert payload.startswith("enc:v1:"), "arkivets payload må ikke ligge i klartekst"
        d = datetime.fromisoformat(expires) - datetime.fromisoformat(created)
        assert d == timedelta(days=7)
        tables = set(json.loads(_decrypt_payload(payload, key))["tables"])
        assert tables <= {"chat_sessions", "chat_messages", "sensory_memories", "private_brain_records"}   # intet afledt lag
    assert all(world.b["uid"] != r[0] for r in rows)


def test_undo_restores_base_rows_and_reindexes_fts_within_window(world):
    from core.services import account_data_controls as adc
    from core.services.deletion_undo import restore_user
    adc.delete_all(world.a["uid"])
    out = restore_user(world.a["uid"])
    assert out["restored"]["chat_messages"] == 1 and out["restored"]["private_brain_records"] == 1 and out["restored"]["sensory_memories"] == 1
    p = physical(world.a)
    assert (p["chat_messages"], p["private_brain_records"]) == (1, 1), p
    assert (p["memory_file_MEMORY"], p["memory_file_USER"], p["memory_file_daily"]) == (1, 1, 1), p
    assert index_hits(world.a)["chat_messages_fts"] == 1                       # trigger genindekserer
    assert p["memory_embeddings"] == 0 and p["session_summaries"] == 0          # afledte lag genskabes ikke
    assert _archive_rows() == []


def test_undo_copy_is_removed_at_expiry_and_cannot_be_restored(world):
    from core.runtime.db_core import connect
    from core.services import account_data_controls as adc
    from core.services.deletion_undo import purge_expired, restore_user
    adc.delete_all(world.a["uid"])
    future = datetime.now(UTC) + timedelta(days=8)
    out = restore_user(world.a["uid"], now=future)
    assert out["restored"] == {} and out["expired_removed"] == 4
    assert _archive_rows() == []
    assert physical(world.a)["chat_messages"] == 0
    with connect() as c:
        assert purge_expired(c, future) == 0


def test_final_deletion_removes_undo_archive_immediately_and_voids_the_window(world):
    from core.services import account_data_controls as adc
    adc.delete_all(world.a["uid"])                       # almindelig: 7 dages kopi findes
    assert _archive_rows()
    res = adc.delete_all(world.a["uid"], final=True)    # endelig
    assert res["final"] is True and res["undo_archive_purged"] == 4
    assert _archive_rows() == []
    from core.services.deletion_undo import restore_user
    assert restore_user(world.a["uid"])["restored"] == {}
    assert physical(world.b)["chat_messages"] == 1       # kontrol uberørt


def test_erase_user_hard_also_clears_the_undo_archive(world):
    from core.services import account_data_controls as adc
    from core.services import data_erasure
    adc.delete_all(world.a["uid"])
    adc.delete_all(world.b["uid"])
    assert len(_archive_rows()) == 8
    data_erasure.erase_user(world.a["uid"], mode="hard")
    rows = _archive_rows()
    assert {r[0] for r in rows} == {world.b["uid"]}      # A's kopi er væk straks; B's 7 dage løber videre


def test_final_deletion_creates_no_undo_copy(world):
    from core.services import account_data_controls as adc
    adc.delete_all(world.a["uid"], final=True)
    assert _archive_rows() == []


def test_pause_flag_stops_future_deletions_and_never_restores(world, monkeypatch):
    from core.services import account_data_controls as adc
    from core.services.deletion_undo import DeletionPaused
    adc.delete_all(world.a["uid"])                         # allerede slettet
    before = physical(world.a)
    monkeypatch.setenv("JARVIS_ACCOUNT_DELETION_PAUSED", "1")
    with pytest.raises(DeletionPaused):
        adc.delete_all(world.b["uid"])
    with pytest.raises(DeletionPaused):
        adc.delete_layer(world.b["uid"], "brain")
    assert physical(world.b)["private_brain_records"] == 1   # intet slettet mens pauset
    assert physical(world.a) == before                        # flaget genskabte intet
    monkeypatch.delenv("JARVIS_ACCOUNT_DELETION_PAUSED")
    assert physical(world.a) == before                        # og at slå det fra genskaber heller intet
    adc.delete_all(world.b["uid"])
    assert physical(world.b)["private_brain_records"] == 0


def test_pause_flag_stops_erase_user_hard_before_any_step(world, monkeypatch):
    """P1 (Opus' review 4fb1a7fb3 fund 1): flaget skal stoppe FØR første irreversible skridt —
    før connector-revoke, tombstone og de afledte brain-/sanse-trin."""
    from core.services import data_erasure
    monkeypatch.setenv("JARVIS_ACCOUNT_DELETION_PAUSED", "1")
    before = physical(world.a)
    res = data_erasure.erase_user(world.a["uid"], mode="hard")
    assert res["status"] == "error" and res["error"] == "deletion_paused"
    assert physical(world.a) == before                        # intet slettet mens pauset
    assert physical(world.a)["chat_messages"] == 1


# ── cache-invalidering (ejerens epoch) ved sletning, delvis fejl og restore ──

def _epoch(uid: str):
    from core.services.prompt_owner_cache_epoch import owner_prompt_cache_epoch
    return owner_prompt_cache_epoch(uid)


def test_delete_layer_bumps_only_the_deleted_owners_cache_epoch(world):
    from core.services import account_data_controls as adc
    before_a, before_b = _epoch(world.a["uid"]), _epoch(world.b["uid"])
    res = adc.delete_layer(world.a["uid"], "brain")
    assert res["cache_invalidated"] is True
    assert _epoch(world.a["uid"]) not in (None, before_a)
    assert _epoch(world.b["uid"]) == before_b                # kontrol-ejerens cache er urørt


def test_delete_all_bumps_epoch_even_when_one_layer_fails(world, monkeypatch):
    from core.services import account_data_controls as adc
    monkeypatch.setitem(adc._DELETERS, "brain", lambda uid: (_ for _ in ()).throw(RuntimeError("synthetic")))
    before = _epoch(world.a["uid"])
    res = adc.delete_all(world.a["uid"])
    assert any(r.get("failed") for r in res["results"])
    assert res["cache_invalidated"] is True
    assert _epoch(world.a["uid"]) not in (None, before)


def test_restore_user_bumps_epoch_after_undo(world):
    from core.services import account_data_controls as adc
    from core.services.deletion_undo import restore_user
    adc.delete_all(world.a["uid"])
    after_delete = _epoch(world.a["uid"])
    res = restore_user(world.a["uid"])
    assert res["cache_invalidated"] is True
    assert _epoch(world.a["uid"]) not in (None, after_delete)


def test_pause_flag_does_not_invalidate_caches(world, monkeypatch):
    from core.services import account_data_controls as adc
    from core.services.deletion_undo import DeletionPaused
    before = _epoch(world.a["uid"])
    monkeypatch.setenv("JARVIS_ACCOUNT_DELETION_PAUSED", "1")
    with pytest.raises(DeletionPaused):
        adc.delete_layer(world.a["uid"], "brain")
    with pytest.raises(DeletionPaused):
        adc.delete_all(world.a["uid"])
    assert _epoch(world.a["uid"]) == before                  # intet skridt taget → epoken urørt
    monkeypatch.delenv("JARVIS_ACCOUNT_DELETION_PAUSED")


def test_erase_user_invalidates_caches_after_partial_cleanup(world, monkeypatch):
    from core.services import data_erasure
    from core.services import derived_data_erasure as dde
    before = _epoch(world.a["uid"])
    monkeypatch.setattr(dde, "erase_session_derived", lambda conn, uid, sids: (_ for _ in ()).throw(RuntimeError("synthetic")))
    res = data_erasure.erase_user(world.a["uid"], mode="hard")
    assert res["error"] == "cleanup_incomplete"
    assert res["cache_invalidated"] is True
    assert _epoch(world.a["uid"]) not in (None, before)


def test_erase_user_paused_leaves_cache_epoch_untouched(world, monkeypatch):
    from core.services import data_erasure
    before = _epoch(world.a["uid"])
    monkeypatch.setenv("JARVIS_ACCOUNT_DELETION_PAUSED", "1")
    res = data_erasure.erase_user(world.a["uid"], mode="hard")
    assert res["error"] == "deletion_paused"
    assert "cache_invalidated" not in res
    assert _epoch(world.a["uid"]) == before


def test_cache_epoch_gate_aborts_before_any_mutation(world, monkeypatch):
    """Pre-bump-gaten (Codex' review af e4f04979a): fejler bumpet, afbrydes FOER data aendres."""
    from core.services import account_data_controls as adc
    from core.services import data_erasure
    from core.services import prompt_assembly_runtime as par
    from core.services.deletion_undo import restore_user
    before = physical(world.a)
    monkeypatch.setattr(par, "invalidate_owner_prompt_caches",
                        lambda uid: (_ for _ in ()).throw(RuntimeError("write-only fejl")))
    with pytest.raises(adc.CacheEpochGateError):
        adc.delete_layer(world.a["uid"], "brain")
    assert physical(world.a) == before
    with pytest.raises(adc.CacheEpochGateError):
        adc.delete_all(world.a["uid"])
    assert physical(world.a) == before
    with pytest.raises(adc.CacheEpochGateError):
        restore_user(world.a["uid"])
    assert physical(world.a) == before
    with pytest.raises(adc.CacheEpochGateError):
        data_erasure.erase_user(world.a["uid"], mode="hard")
    assert physical(world.a) == before


def test_post_bump_failure_after_mutation_is_reported_as_unresolved(world, monkeypatch):
    """Post-bump-fejl efter mutation: mutationen er sket, saa fejlen rapporteres som UAFKLARET."""
    from core.services import account_data_controls as adc
    from core.services import prompt_assembly_runtime as par
    orig = par.invalidate_owner_prompt_caches
    calls = {"n": 0}

    def flaky(uid):
        calls["n"] += 1
        if calls["n"] == 1:
            return orig(uid)        # pre-bump-gaten lykkes
        raise RuntimeError("write-only fejl efter mutation")

    monkeypatch.setattr(par, "invalidate_owner_prompt_caches", flaky)
    res = adc.delete_layer(world.a["uid"], "brain")
    assert res["cache_invalidated"] is False
    assert res["cache_invalidation_unresolved"] is True


def test_retained_deletion_requires_unambiguous_run_owner_and_consistent_work_id(world):
    """P1 (Codex 04037ca0a): retained slettes kun ved ENTYDIGT run-ejerbevis + konsistent work_id."""
    from core.runtime.db_core import connect
    from core.services.derived_data_erasure import erase_brain_derived
    a, b = world.a, world.b
    now = "2026-12-26T00:00:00Z"
    with connect() as c:
        for i, rid in enumerate(("own-run-a", "own-run-a2", "own-run-a3")):
            c.execute(
                "INSERT INTO private_brain_records(record_id,run_id,session_id,summary,user_id,status,created_at,updated_at) "
                "VALUES (?,?,?,?,?,'active',?,?)", (f"brn-own-{i}", rid, "", "s", a["uid"], now, now))
        rows = [
            ("ret-own-empty", "own-run-a", "", "egen-tom"),
            ("ret-own-consistent", "own-run-a2", "visible-work:own-run-a2", "egen-konsistent"),
            ("ret-work-only", "work-only-run", "work-only-1", "kun-work"),
            ("ret-mismatch", "own-run-a3", "visible-work:run-fremmed", "fremmed-work"),
            ("ret-conflict", "run-conflict", "", "konflikt"),
        ]
        for rid, run, work, val in rows:
            c.execute(
                "INSERT INTO private_retained_memory_records(record_id,source,run_id,work_id,retained_value,"
                "retained_kind,retention_scope,confidence,created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (rid, "s", run, work, val, "k", "sc", "m", now))
        # konflikt: samme run_id baerer to forskellige ejere
        c.execute("INSERT INTO visible_runs(run_id,lane,provider,model,status,finished_at,user_id) "
                  "VALUES ('run-conflict','chat','synthetic','synthetic','completed',?,?)", (now, a["uid"]))
        c.execute("INSERT INTO private_brain_records(record_id,run_id,session_id,summary,user_id,status,created_at,updated_at) "
                  "VALUES ('brn-conflict','run-conflict','','b',?,'active',?,?)", (b["uid"], now, now))
        c.commit()
        counts = erase_brain_derived(c, a["uid"])
        c.commit()
        left = {r[0] for r in c.execute(
            "SELECT record_id FROM private_retained_memory_records WHERE record_id LIKE 'ret-%'")}
    assert {"ret-own-empty", "ret-own-consistent"}.isdisjoint(left)   # egen gyldig slettet
    assert {"ret-work-only", "ret-mismatch", "ret-conflict"} <= left  # uafklaret bevaret
    assert counts.get("private_retained_memory_records", 0) >= 2


def test_growth_and_promotion_deletion_requires_unambiguous_run_owner_and_consistent_work_id(world):
    """P1 (26/12/2026): growth/promotion har samme producentbinding som retained — samme stramme proof."""
    from core.runtime.db_core import connect
    from core.services.derived_data_erasure import erase_brain_derived
    a, b = world.a, world.b
    now = "2026-12-26T00:00:00Z"
    with connect() as c:
        for rid in ("g-own-1", "g-own-2", "g-own-3", "g-conflict"):
            c.execute(
                "INSERT INTO private_brain_records(record_id,run_id,session_id,summary,user_id,status,created_at,updated_at) "
                "VALUES (?,?,?,?,?,'active',?,?)", (f"brn-{rid}", rid, "", "s", a["uid"], now, now))
        # konflikt: samme run_id baerer to forskellige ejere
        c.execute("INSERT INTO visible_runs(run_id,lane,provider,model,status,finished_at,user_id) "
                  "VALUES ('g-conflict','chat','synthetic','synthetic','completed',?,?)", (now, a["uid"]))
        c.execute("INSERT INTO private_brain_records(record_id,run_id,session_id,summary,user_id,status,created_at,updated_at) "
                  "VALUES ('brn-g-conflict-b','g-conflict','','b',?,'active',?,?)", (b["uid"], now, now))
        for rid, run, work, lesson in (
            ("gro-own-empty", "g-own-1", "", "egen-tom"),
            ("gro-own-consistent", "g-own-2", "visible-work:g-own-2", "egen-konsistent"),
            ("gro-work-only", "g-work-only", "g-work-only", "kun-work"),
            ("gro-mismatch", "g-own-3", "visible-work:g-fremmed", "fremmed-work"),
            ("gro-conflict", "g-conflict", "", "konflikt"),
        ):
            c.execute(
                "INSERT INTO private_growth_notes(record_id,source,run_id,work_id,learning_kind,lesson,created_at) "
                "VALUES (?,?,?,?,?,?,?)", (rid, "s", run, work, "k", lesson, now))
        for did, run, work, target in (
            ("pro-own-empty", "g-own-1", "", "egen-tom"),
            ("pro-own-consistent", "g-own-2", "visible-work:g-own-2", "egen-konsistent"),
            ("pro-work-only", "g-work-only", "g-work-only", "kun-work"),
            ("pro-mismatch", "g-own-3", "visible-work:g-fremmed", "fremmed-work"),
            ("pro-conflict", "g-conflict", "", "konflikt"),
        ):
            c.execute(
                "INSERT INTO private_promotion_decisions(decision_id,source,run_id,work_id,promotion_target,"
                "promotion_action,promotion_scope,confidence,created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (did, "s", run, work, target, "a", "sc", "m", now))
        c.commit()
        counts = erase_brain_derived(c, a["uid"])
        c.commit()
        left_g = {r[0] for r in c.execute(
            "SELECT record_id FROM private_growth_notes WHERE record_id LIKE 'gro-%'")}
        left_p = {r[0] for r in c.execute(
            "SELECT decision_id FROM private_promotion_decisions WHERE decision_id LIKE 'pro-%'")}
    assert {"gro-own-empty", "gro-own-consistent"}.isdisjoint(left_g)   # egen gyldig slettet
    assert {"gro-work-only", "gro-mismatch", "gro-conflict"} <= left_g  # uafklaret bevaret
    assert {"pro-own-empty", "pro-own-consistent"}.isdisjoint(left_p)
    assert {"pro-work-only", "pro-mismatch", "pro-conflict"} <= left_p
    assert counts.get("private_growth_notes", 0) >= 2
    assert counts.get("private_promotion_decisions", 0) >= 2


# ── nøglesvigt ved undo (P1) ─────────────────────────────────────────────────

def test_ordinary_delete_reports_undo_saved_with_archive_id(world):
    """P1: en almindelig sletning siger ærligt at fortrydelseskopien blev gemt."""
    from core.services import account_data_controls as adc
    res = adc.delete_all(world.a["uid"])
    assert len(res["results"]) == 4
    for layer in res["results"]:
        assert layer["undo"]["saved"] is True, layer
        assert str(layer["undo"]["archive_id"]).startswith("undo-")


def test_encryption_key_failure_returns_none_instead_of_raising(monkeypatch):
    """P1: nøgle-backenden kan fejle — encryption_key sluger det til None (aldrig klartekst-fallback)."""
    from core.services import deletion_undo, keyring_store

    def _no_key(uid):
        raise RuntimeError("keyring utilgængelig")

    monkeypatch.setattr(keyring_store, "get_user_key", _no_key)
    assert deletion_undo.encryption_key("u-1") is None


def test_undo_key_failure_stops_deletion_before_data_loss(world, monkeypatch):
    """P1 (26/12-2026, Bjørn/GPT-mandat): uden nøgle arkiveres INTET — og sletningen STOPPER før datatab."""
    from core.services import account_data_controls as adc
    from core.services import deletion_undo

    before = physical(world.a)
    monkeypatch.setattr(deletion_undo, "encryption_key", lambda uid: None)
    with pytest.raises(deletion_undo.DeletionStopped) as exc:
        adc.delete_all(world.a["uid"])
    assert exc.value.reason == "key_unavailable"
    assert _archive_rows() == []                      # intet klartekst-læk
    assert physical(world.a) == before                # intet slettet — hverken base eller afledt


def test_restore_without_key_reports_key_unavailable_and_leaves_archive_intact(world, monkeypatch):
    """P1: uden nøgle kan fortrydelsen ikke læses — den fejler ærligt FØR nogen mutation."""
    from core.services import account_data_controls as adc
    from core.services import deletion_undo
    from core.services.deletion_undo import restore_user

    adc.delete_all(world.a["uid"])
    before = _archive_rows()
    assert len(before) == 4

    monkeypatch.setattr(deletion_undo, "encryption_key", lambda uid: None)
    out = restore_user(world.a["uid"])
    assert out["status"] == "error" and out["error"] == "undo_key_unavailable"
    assert out["restored"] == {} and out["files"] == []
    assert _archive_rows() == before                  # arkivet står urørt
    assert physical(world.a)["chat_messages"] == 0    # intet halvt genskabt


# ── restkontrakt (P1) ────────────────────────────────────────────────────────

_RESIDUE_LAYERS = {"private_retained_memory_records", "memory_write_queue", "memory_entities"}


def test_delete_all_reports_stable_unattributed_residue_without_counts(world):
    """P1: uattribuerbar rest rapporteres ærligt — fast kategoriliste, ukendt ejer, intet antal."""
    from core.services import account_data_controls as adc

    res = adc.delete_all(world.a["uid"])
    residue = res["unattributed_residue"]
    assert {row["layer"] for row in residue} == _RESIDUE_LAYERS
    for row in residue:
        assert row["attribution"] == "unknown"
        assert row["count"] is None
        assert row["manual_review_required"] is True
    # brain-lagets eget svar bærer samme rapport
    brain = next(r for r in res["results"] if r.get("layer") == "brain")
    assert {row["layer"] for row in brain["unattributed_residue"]} == _RESIDUE_LAYERS
    # ingen fremmed ejers id eller markør i svaret
    blob = json.dumps(res, default=str)
    assert world.b["uid"] not in blob and world.b["mk"] not in blob


def test_residue_categories_are_the_same_after_another_owner_is_deleted(world):
    """P1: en anden ejers aktivitet må ikke ændre svarets kategorier."""
    from core.services import account_data_controls as adc

    first = adc.delete_all(world.a["uid"])["unattributed_residue"]
    second = adc.delete_all(world.b["uid"])["unattributed_residue"]
    assert first == second


# ── ulæselig daglig fil (P1, Codex' probe 26/12-2026) ───────────────────────

def _daily_file_bytes(ws: Path) -> bytes | None:
    p = ws / "memory" / "daily" / "2026-12-01.md"
    for cand in (p, p.with_name(p.name + ".enc")):
        if cand.exists():
            return cand.read_bytes()
    return None


@pytest.mark.parametrize("layer", ["identity", "all"])
def test_unreadable_daily_file_stops_ordinary_deletion_before_loss(world, monkeypatch, layer):
    """P1: en ulæselig daily-fil må ikke springes over — sletningen stopper FØR datatab.

    Codex' probe 26/12-2026: ``read_daily_snapshot`` slugte læsefejl med ``continue``, så
    ``reset_identity`` arkiverede de øvrige filer og ``erase_daily_files`` slettede den ulæselige
    bagefter. Begge veje (``delete_layer('identity')`` og ``delete_all``) skal nu stoppe.
    """
    from core.services import account_data_controls as adc
    from core.services import deletion_undo, workspace_crypto
    from core.services.workspace_crypto import read_text_for_path

    victim, control = world.a, world.b
    daily = victim["ws"] / "memory" / "daily" / "2026-12-01.md"
    before_daily = _daily_file_bytes(victim["ws"])
    before_control_daily = _daily_file_bytes(control["ws"])
    assert before_daily is not None and before_control_daily is not None
    before_victim, before_control = physical(victim), physical(control)
    real_read = workspace_crypto.read_text_for_path

    def fail_daily(path):
        if Path(path) == daily:
            raise OSError("synthetic daily read failure")
        return real_read(path)

    with monkeypatch.context() as patch:
        patch.setattr(workspace_crypto, "read_text_for_path", fail_daily)
        with pytest.raises(deletion_undo.DeletionStopped) as exc:
            adc.delete_all(victim["uid"]) if layer == "all" else adc.delete_layer(victim["uid"], "identity")
    assert exc.value.reason == "read_failed" and exc.value.layer == "identity"
    assert _daily_file_bytes(victim["ws"]) == before_daily          # filen står byte-identisk
    assert _daily_file_bytes(control["ws"]) == before_control_daily
    assert physical(victim) == before_victim                        # intet slettet
    assert physical(control) == before_control                      # kontrol uberørt

    # uden læsefejlen lykkes sletningen, og fortrydelsen genskaber base + filer
    result = adc.delete_all(victim["uid"]) if layer == "all" else adc.delete_layer(victim["uid"], "identity")
    if layer == "all":
        assert not any(r.get("failed") for r in result["results"])
    else:
        assert not result.get("failed")
    restored = deletion_undo.restore_user(victim["uid"])
    assert restored.get("status") != "error"
    after = physical(victim)
    assert after["chat_messages"] == before_victim["chat_messages"]
    assert (after["memory_file_MEMORY"], after["memory_file_USER"], after["memory_file_daily"]) == (1, 1, 1)
    assert (read_text_for_path(daily) or "").strip()               # daglig fil gendannet med indhold
    assert physical(control) == before_control


@pytest.mark.parametrize("layer", ["identity", "all"])
def test_daily_file_listed_but_read_none_stops_deletion_before_loss(world, monkeypatch, layer):
    """P1 (Codex 26/12): en LISTET daily-fil der læses som None er ikke fraværende — STOP.

    ``read_text_for_path`` kontrakt: None = ikke fundet. Men filen er fysisk listet af
    ``daily_memory_files``. Modstriden må ikke tolkes som verificeret tom/fraværende, for så
    sletter ``erase_daily_files`` den uden fortrydelseskopi.
    """
    from core.services import account_data_controls as adc
    from core.services import deletion_undo, workspace_crypto

    victim, control = world.a, world.b
    daily = victim["ws"] / "memory" / "daily" / "2026-12-01.md"
    before_daily = _daily_file_bytes(victim["ws"])
    assert before_daily is not None
    before_victim, before_control = physical(victim), physical(control)
    real_read = workspace_crypto.read_text_for_path

    def read_none(path):
        if Path(path) == daily:
            return None
        return real_read(path)

    with monkeypatch.context() as patch:
        patch.setattr(workspace_crypto, "read_text_for_path", read_none)
        with pytest.raises(deletion_undo.DeletionStopped) as exc:
            adc.delete_all(victim["uid"]) if layer == "all" else adc.delete_layer(victim["uid"], "identity")
    assert exc.value.reason == "read_failed" and exc.value.layer == "identity"
    assert _daily_file_bytes(victim["ws"]) == before_daily          # filen står byte-identisk
    assert physical(victim) == before_victim                        # intet slettet
    assert physical(control) == before_control                      # kontrol uberørt
