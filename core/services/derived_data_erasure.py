"""Afledte lag under sletning (P1, plan 26/12-2026). Bruges AF de eksisterende deleters i
``account_data_controls`` — det er ikke en parallel sletteVEJ, kun de lagspecifikke trin deleterne kalder.

EJERSKAB (ingen opfundne kolonner — kun relationer der findes i koden):

  session_summaries (+FTS)      session_id  → chat_sessions.owner_user_id  /  chat_messages.user_id
  experience_episodes (+Chroma) session_id  → samme
  runtime_contract_candidates   session_id  (sessionslaget)  /  run_id → ejede runs (brain-laget)
  proactive_candidates          user_id (kolonne)
  private_retained_memory_records / private_growth_notes / private_promotion_decisions
                                run_id (eller work_id) → ejede runs = visible_runs.user_id ∪ private_brain_records.run_id
  agent_memory_summaries/notes  owner_user_id (kolonne); agent_memory_errors via assignment_id → ejede summaries
  memory_write_queue            payload_json.$.user_id  (enqueue stempler det, memory_write_queue.py)
  memory_edges / memory_entities  edge.evidence == ejet record_id/run_id/session_id; entiteter kun hvis de ikke
                                længere har nogen kant
  memory_embeddings             (source_table, source_id) → private_brain_records.record_id / sensory_memories.id
  FTS (session_summaries_fts, chat_messages_fts)  external-content: base-DELETE trigger fjerner indekset
  events                        payload_json nævner et ejet session_id → payload reduceres til minimal historik
  memory/daily/*, MEMORY.md, USER.md  workspace_dir(uid) via workspace_crypto

UAFKLARET (kan ikke knyttes til en bruger uden nye data — se ``UNRESOLVED_LAYERS``): delte entiteter/kanter uden
ejer-evidens, events uden session_id i payload, og ejer-uden-uid (uid == '' er ikke skelnelig fra delt/legacy).
Funktionerne her SLETTER ALDRIG på gæt.

Alle funktioner tager callerens forbindelse og committer ikke (atomisk med baserækkesletningen).
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

UNRESOLVED_LAYERS = {
    "memory_entities/memory_edges uden ejer-evidens": "evidence er en fri label (fx 'text'); ingen relation til bruger. "
        "Maalt 26/12-2026: 18.558 af 18.569 kanter har en label, 0 matcher et record_id — nye kanter "
        "baerer nu owner_user_id (sat af memory_graph ved ingest), aeldre er stadig uattribuerbare",
    "events uden ejet session_id i payload": "ingen ejerkolonne; kan ikke attribueres uden at gætte",
    "owner uden uid (uid == '')": "NULL/tomt scope er delt med legacy-rækker; afledte lag springes over",
    "backup/snapshots uden for databasen": "dækkes af backup-retention-noten, ikke af denne sletning",
}

# Nøgler en minimeret event-payload må beholde (kun skalarer, ingen beskedindhold).
_MINIMAL_KEYS = ("session_id", "run_id", "message_id", "turn_id", "role", "status", "ok", "count",
                 "lane", "provider", "model", "duration_ms")
_SCRUB = "[slettet]"


def _has(conn, table: str) -> bool:
    return bool(conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone())


def _cols(conn, table: str) -> set[str]:
    return {r[1] for r in conn.execute(f"PRAGMA table_info('{table}')")}


def _chunks(items: list[str], n: int = 400):
    for i in range(0, len(items), n):
        yield items[i:i + n]


def owned_session_ids(conn, uid: str) -> list[str]:
    """Sessioner brugeren ejer. En session ejet af en ANDEN ikke-tom ejer medtages aldrig."""
    uid = (uid or "").strip()
    if not uid:
        return []
    out: set[str] = set()
    other = ("SELECT session_id FROM chat_sessions WHERE owner_user_id IS NOT NULL "
             "AND owner_user_id != '' AND owner_user_id != ?")
    if _has(conn, "chat_sessions") and "owner_user_id" in _cols(conn, "chat_sessions"):
        out.update(str(r[0]) for r in conn.execute(
            "SELECT session_id FROM chat_sessions WHERE owner_user_id=?", (uid,)))
        msgs_sql = f"SELECT DISTINCT session_id FROM chat_messages WHERE user_id=? AND session_id NOT IN ({other})"
        msgs_params: tuple = (uid, uid)
    else:
        msgs_sql, msgs_params = "SELECT DISTINCT session_id FROM chat_messages WHERE user_id=?", (uid,)
    if _has(conn, "chat_messages"):
        out.update(str(r[0]) for r in conn.execute(msgs_sql, msgs_params))
    return sorted(s for s in out if s)


def _own_runs_sql(conn) -> str:
    """SQL-fragment (parameter ``:u``) over brugerens run-id'er."""
    parts = []
    if _has(conn, "visible_runs") and "user_id" in _cols(conn, "visible_runs"):
        parts.append("SELECT run_id FROM visible_runs WHERE user_id=:u AND run_id != ''")
    if _has(conn, "private_brain_records"):
        parts.append("SELECT run_id FROM private_brain_records WHERE user_id=:u AND run_id != ''")
    return " UNION ".join(parts) if parts else "SELECT '' WHERE 0"


# ── scrub af kandidater ──────────────────────────────────────────────────────

def _withdraw_runtime_candidates(conn, where_sql: str, params: dict | list) -> int:
    if not _has(conn, "runtime_contract_candidates"):
        return 0
    return int(conn.execute(
        "UPDATE runtime_contract_candidates SET status='withdrawn', status_reason='user_deleted', "
        "summary='', reason='', evidence_summary='', support_summary='', proposed_value='', "
        f"updated_at=CURRENT_TIMESTAMP WHERE {where_sql}", params).rowcount or 0)


def erase_session_memory_links_locked(conn, session_id: str) -> None:
    """Remove summary text and withdraw candidates in the caller's delete transaction."""
    if _has(conn, "session_summaries"):
        conn.execute("DELETE FROM session_summaries WHERE session_id = ?", (session_id,))
    _withdraw_runtime_candidates(conn, "session_id = ?", [session_id])


# ── events: minimal historik ─────────────────────────────────────────────────

def _minimal_payload(raw: str) -> str:
    try:
        data = json.loads(raw)
    except Exception:  # ugyldig JSON: kan ikke minimeres, saa alt indhold erstattes af scrubbed-markoer
        return json.dumps({"scrubbed": True})
    out: dict[str, Any] = {"scrubbed": True}
    if isinstance(data, dict):
        for k in _MINIMAL_KEYS:
            v = data.get(k)
            if isinstance(v, (int, float, bool)) or (isinstance(v, str) and len(v) <= 80):
                out[k] = v
    return json.dumps(out, ensure_ascii=False)


def minimize_events(conn, session_ids: list[str]) -> int:
    """Events der nævner et EJET session_id beholder kun minimal historik (kind, tidspunkt, id'er) — ingen
    beskedindhold. Én scanning pr. 40 sessioner (sletning er sjælden)."""
    if not session_ids or not _has(conn, "events"):
        return 0
    n = 0
    for chunk in _chunks(session_ids, 40):
        clause = " OR ".join("payload_json LIKE ? ESCAPE '\\'" for _ in chunk)
        pats = ["%" + s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%" for s in chunk]
        for eid, raw in conn.execute(
                f"SELECT id, payload_json FROM events WHERE ({clause}) AND payload_json NOT LIKE '%\"scrubbed\": true%' "
                "AND payload_json NOT LIKE '%\"scrubbed\":true%'", pats).fetchall():
            if not any(s in (raw or "") for s in chunk):
                continue
            conn.execute("UPDATE events SET payload_json=? WHERE id=?", (_minimal_payload(raw), eid))
            n += 1
    return n


# ── SESSIONSLAGET ────────────────────────────────────────────────────────────

def erase_session_derived(conn, uid: str, session_ids: list[str]) -> dict[str, Any]:
    """Afledt af brugerens samtaler. Kaldes FØR baserækkerne slettes. Returnerer tællere + Chroma-oprydning
    (``chroma_session_ids``) som caller udfører EFTER commit."""
    counts: dict[str, int] = {}
    sids = list(session_ids)
    if not sids:
        return {"counts": counts, "chroma_session_ids": []}
    if _has(conn, "session_summaries"):
        # FTS-triggerne (db_fts) skal findes, ellers står indekset tilbage. Idempotent og cachet.
        try:
            from core.runtime.db_fts import ensure_fts_tables
            ensure_fts_tables(conn)
        except Exception:
            logger.warning("derived_erasure: FTS-trigger-sikring fejlede", exc_info=True)
        for ch in _chunks(sids):
            counts["session_summaries"] = counts.get("session_summaries", 0) + int(conn.execute(
                f"DELETE FROM session_summaries WHERE session_id IN ({','.join('?' for _ in ch)})", ch).rowcount or 0)
    if _has(conn, "experience_episodes"):
        for ch in _chunks(sids):
            counts["experience_episodes"] = counts.get("experience_episodes", 0) + int(conn.execute(
                f"DELETE FROM experience_episodes WHERE session_id IN ({','.join('?' for _ in ch)})", ch).rowcount or 0)
    for ch in _chunks(sids):
        c = _withdraw_runtime_candidates(conn, f"session_id IN ({','.join('?' for _ in ch)})", ch)
        if c:
            counts["runtime_contract_candidates_withdrawn"] = counts.get("runtime_contract_candidates_withdrawn", 0) + c
    ev = minimize_events(conn, sids)
    if ev:
        counts["events_minimized"] = ev
    return {"counts": counts, "chroma_session_ids": sids}


def erase_chroma_for_sessions(session_ids: list[str]) -> dict[str, Any]:
    """Fjern brugerens episoder i BEGGE Chroma-lagre (``experience_substrate`` og ``experience_episodes``).
    Efter commit; en fejl rapporteres (``failed``) frem for at blive sluget."""
    out: dict[str, Any] = {"failed": 0}
    if not session_ids:
        return out
    getters = []
    try:
        from core.services import experience_substrate as sub

        def _substrate():
            return sub._get_chroma_collection()
        getters.append(("experience_substrate", _substrate, sub.CHROMADB_DIR))
    except Exception:
        out["failed"] += 1
    try:
        from core.services import experience_episodes as epi
        getters.append(("experience_episodes", epi._get_collection, None))
    except Exception:
        out["failed"] += 1
    for name, getter, path in getters:
        if path is not None and not Path(path).exists():
            out[name] = "no_store"
            continue
        try:
            coll = getter()
            for ch in _chunks(list(session_ids), 200):
                coll.delete(where={"session_id": {"$in": ch}})
            out[name] = "ok"
        except Exception as exc:
            logger.warning("derived_erasure: chroma %s fejlede: %s", name, exc)
            out[name] = f"failed:{type(exc).__name__}"
            out["failed"] += 1
    return out


# ── SANSELAGET ───────────────────────────────────────────────────────────────

def erase_sense_derived(conn, uid: str) -> dict[str, int]:
    uid = (uid or "").strip()
    if not uid or not _has(conn, "memory_embeddings") or not _has(conn, "sensory_memories"):
        return {}
    n = conn.execute(
        "DELETE FROM memory_embeddings WHERE source_table='sensory_memories' AND source_id IN "
        "(SELECT id FROM sensory_memories WHERE user_id=?)", (uid,)).rowcount
    return {"memory_embeddings_sensory": int(n or 0)} if n else {}


# ── BRAIN-LAGET ──────────────────────────────────────────────────────────────

def erase_brain_derived(conn, uid: str) -> dict[str, int]:
    """Afledt af brugerens brain-poster/runs. Kaldes FØR private_brain_records slettes."""
    uid = (uid or "").strip()
    counts: dict[str, int] = {}
    if not uid:
        return counts
    runs = _own_runs_sql(conn)
    p = {"u": uid}

    def add(key: str, n) -> None:
        if n:
            counts[key] = counts.get(key, 0) + int(n)

    if _has(conn, "private_brain_records") and _has(conn, "memory_embeddings"):
        add("memory_embeddings_brain", conn.execute(
            "DELETE FROM memory_embeddings WHERE source_table='private_brain_records' AND source_id IN "
            "(SELECT record_id FROM private_brain_records WHERE user_id=:u)", p).rowcount)
    # P1 (26/12/2026, Codex' helper 04037ca0a): retained/growth/promotion-sletning
    # maa kun ramme runs hvis ejerbevis er ENTYDIGT (run_owner_proof), og work_id
    # skal vaere tomt eller den konsistente 'visible-work:<run_id>'. Producenten
    # (write_private_terminal_layers) skriver alle tre med samme (run_id, work_id).
    # Work-only, ukendt og konflikt bliver som dokumenterede rester — de vises
    # aldrig og slettes aldrig paa et gaest.
    from core.services.run_owner_proof import proven_owner_runs_sql
    proven_runs = proven_owner_runs_sql(conn)
    proven_p = {"u": uid, "owner": uid}
    for table in ("private_retained_memory_records", "private_growth_notes",
                  "private_promotion_decisions"):
        if _has(conn, table):
            add(table, conn.execute(
                f"DELETE FROM {table} WHERE run_id IN ({proven_runs}) "
                "AND (work_id='' OR work_id='visible-work:'||run_id)", proven_p).rowcount)
    if _has(conn, "agent_memory_errors") and _has(conn, "agent_memory_summaries"):
        add("agent_memory_errors", conn.execute(
            "DELETE FROM agent_memory_errors WHERE assignment_id IN "
            "(SELECT assignment_id FROM agent_memory_summaries WHERE owner_user_id=:u)", p).rowcount)
    for table in ("agent_memory_summaries", "agent_memory_notes"):
        if _has(conn, table):
            add(table, conn.execute(f"DELETE FROM {table} WHERE owner_user_id=:u", p).rowcount)
    if _has(conn, "memory_write_queue"):
        try:
            add("memory_write_queue", conn.execute(
                "DELETE FROM memory_write_queue WHERE json_valid(payload_json) "
                "AND json_extract(payload_json,'$.user_id')=:u", p).rowcount)
        except Exception:
            logger.warning("derived_erasure: memory_write_queue (json1) fejlede", exc_info=True)
            raise
    if _has(conn, "memory_edges") and _has(conn, "memory_entities"):
        # P1 (26/12-2026): `evidence` er en fri label ("memory.md::<heading>") og
        # matcher aldrig et record_id — maalt 0 af 18.569 kanter i produktionen.
        # Den aegte ejer-binding er `owner_user_id` (sat af memory_graph ved
        # ingest). Den gamle evidence-vej beholdes for raekker uden kolonnen.
        owned_ev = ("SELECT record_id FROM private_brain_records WHERE user_id=:u UNION " + runs
                    if _has(conn, "private_brain_records") else runs)
        has_owner = "owner_user_id" in _cols(conn, "memory_edges")
        owner_sql = "owner_user_id=:u OR " if has_owner else ""
        ent_ids = [r[0] for r in conn.execute(
            f"SELECT src_id FROM memory_edges WHERE {owner_sql}evidence IN ({owned_ev}) "
            f"UNION SELECT dst_id FROM memory_edges WHERE {owner_sql}evidence IN ({owned_ev})", p)]
        add("memory_edges", conn.execute(
            f"DELETE FROM memory_edges WHERE {owner_sql}evidence IN ({owned_ev})", p).rowcount)
        for ch in _chunks([str(i) for i in ent_ids]):
            ph = ",".join("?" for _ in ch)
            add("memory_entities", conn.execute(
                f"DELETE FROM memory_entities WHERE id IN ({ph}) "
                "AND id NOT IN (SELECT src_id FROM memory_edges) AND id NOT IN (SELECT dst_id FROM memory_edges)",
                ch).rowcount)
    if _has(conn, "proactive_candidates"):
        add("proactive_candidates_withdrawn", conn.execute(
            "UPDATE proactive_candidates SET status='withdrawn', text='', norm_text='', "
            "updated_at=CURRENT_TIMESTAMP WHERE user_id=:u AND (status != 'withdrawn' OR text != '')", p).rowcount)
    c = _withdraw_runtime_candidates(conn, f"run_id IN ({runs})", p)
    add("runtime_contract_candidates_withdrawn", c)
    return counts


# ── IDENTITETS-/HUKOMMELSESFILER ─────────────────────────────────────────────

def erasure_workspace_dir(uid: str) -> Path:
    """``workspace_dir(uid)``, men også for en TOMBSTONET konto med et erasure-job.

    ``workspace_dir`` nægter bevidst at resolve en slettet bruger (fail-closed mod datalæk). ``erase_user(hard)``
    tombstoner kontoen FØR dataene ryddes, så uden dette fald workspace-wipe, identitetsnulstilling og daily-filer
    tavst bort for en rigtig konto. Fallbacken kræver BÅDE ``deleted_at`` og et ``user_erasure_jobs``-job og bruger kun
    et rent mappenavn — en ukendt bruger fejler stadig højlydt."""
    from core.runtime.workspace_paths import NoUserContextError, _jarvis_home, rent_mappe_eller_filnavn, workspace_dir
    try:
        return Path(workspace_dir(uid))
    except NoUserContextError:  # tombstonet konto: workspace_dir naegter at resolve — proev den snaevre fallback nedenfor
        pass
    from core.runtime.db import connect
    from core.runtime.db_users import get_user_row
    row = get_user_row(uid)
    if not row or not row.get("deleted_at"):
        raise NoUserContextError(f"user_id={uid!r}: ikke tombstonet — ingen workspace-fallback")
    with connect() as conn:
        has_job = _has(conn, "user_erasure_jobs") and conn.execute(
            "SELECT 1 FROM user_erasure_jobs WHERE user_id=?", (uid,)).fetchone()
    name = rent_mappe_eller_filnavn(str(row.get("workspace") or ""))
    if not has_job or not name:
        raise NoUserContextError(f"user_id={uid!r}: intet erasure-job/rent workspace-navn")
    return _jarvis_home() / "workspaces" / name


def daily_memory_files(uid: str) -> list[Path]:
    """Plaintext-stierne (uden .enc) for ``workspaces/<user>/memory/daily/*`` — begge former findes på disk."""
    uid = (uid or "").strip()
    if not uid:
        return []
    try:
        base = erasure_workspace_dir(uid) / "memory" / "daily"
    except Exception:  # ukendt/ikke-tombstonet bruger har ingen workspace-sti — ingen daily-filer
        return []
    if not base.is_dir() or base.is_symlink():
        return []
    names = set()
    for p in base.iterdir():
        if p.name.startswith(".") and ".slettes-" in p.name:
            continue  # Only the owner's move journal can identify a quarantine.
        if p.is_file() and not p.is_symlink():
            names.add(p.name[:-4] if p.name.endswith(".enc") else p.name)
    return sorted(base / n for n in names)


def read_daily_snapshot(uid: str) -> dict[str, str]:
    from core.services.workspace_crypto import read_text_for_path
    out: dict[str, str] = {}
    for p in daily_memory_files(uid):
        try:
            text = read_text_for_path(p)
        except Exception:  # ulaeselig fil (krypteret/vaek) springes over — snapshottet er bedst-muligt, ikke fail-closed
            continue
        if text:
            out[str(p)] = text
    return out


def read_daily_snapshot_strict(uid: str) -> dict[str, str]:
    """Som ``read_daily_snapshot``, men en ulaeselig fil STOPPER i stedet for at blive sprunget over.

    P1 (26/12-2026): slette-stien maa ikke arkivere et ufuldstaendigt snapshot og derefter slette
    resten — den ulaeselige fil ville forsvinde uden fortrydelseskopi. Best-effort-varianten
    bevares til ikke-destruktive laesere.
    """
    from core.services.workspace_crypto import read_text_for_path
    out: dict[str, str] = {}
    for p in daily_memory_files(uid):
        text = read_text_for_path(p)
        if text is None:
            # Filen er LISTET (findes fysisk) men laeseren siger «ikke fundet».
            # Det er en modstrid, ikke en verificeret tom/fravaerende fil: at
            # springe den over ville slette den uden fortrydelseskopi (Codex 26/12).
            raise OSError(f"daily-fil {p.name} er listet men read_text_for_path gav None")
        if text:
            out[str(p)] = text
    return out


def erase_daily_files(uid: str, *, fingerprints: dict[str, str] | None = None,
                      final: bool = False) -> dict[str, Any]:
    """Fjern daglige noter. Almindelig sletning rammer KUN den arkiverede version
    (fingerprint): en fil ejeren har skrevet siden, bliver liggende og tælles som
    fejlet. ``final=True`` er endelig sletning uden fortrydelse."""
    from core.services import deletion_quarantine
    deleted, failed = 0, 0
    for p in daily_memory_files(uid):
        for cand in (p, p.with_name(p.name + ".enc")):
            try:
                if not (cand.exists() or cand.is_symlink()):
                    continue
                status = deletion_quarantine.remove(
                    uid, cand, (fingerprints or {}).get(str(cand)), final=final)
            except OSError:  # fjernelsen kunne ikke gennemfoeres: taelles som fejlet
                status = "failed"
            if status == "deleted":
                deleted += 1
            elif status != "absent":
                failed += 1
    return {"daily_files_deleted": deleted, "daily_files_failed": failed}
