"""Brugerens egne data — tælle, eksportere, slette. Lagvis.

Bjørn 3. sept.: appen manglede kontoinfo og muligheden for at slette sine
sessioner og sin hukommelse, «lige som GDPR-loven foreskriver».

HVORFOR LAGVIS OG IKKE ÉN KNAP. Jarvis' hukommelse er ikke ét sted. Den er fire:

    samtaler   chat_sessions/chat_messages — det I har sagt til hinanden
    sanser     sensory_memories — hvad han har SET i hjemmet
    viden      private_brain_records — hvad han har udledt om dig
    identitet  MEMORY.md / USER.md — hvem du ER for ham

KRYPTERING OG ENDELIGHED. Alle workspaces UNDTAGEN ownerens er krypterede
(§16.2): filerne hedder `MEMORY.md.enc` og læses gennem workspace_crypto. Det
har to følger her. For det første skal både plaintext og .enc-formen tælles og
tømmes, ellers rammer sletningen intet for alle andre end Bjørn. For det andet
er sletning ENDELIG — der ligger ingen læsbar kopi at fortryde fra. Det skal
brugeren have at vide FØR han trykker, ikke bagefter.

En enkelt «slet alt»-knap ville dække over fire meget forskellige tab. At slette
sine samtaler er noget andet end at få ham til at glemme hvem man er, og
brugeren skal kunne vælge det ene uden det andet. Derfor tæller og sletter hvert
lag for sig, og «slet alt» er en sammensætning af de fire — ikke en femte,
skjult vej.

ALT ER USER-SCOPET. Både `sensory_memories` og `private_brain_records` bærer en
`user_id` stemplet af `scope_uid()` ved indsættelse (#154), og sessioner filtreres
på ejerskab. En bruger må aldrig kunne slette en andens data — heller ikke ved et
uheld, heller ikke owneren.
"""
from __future__ import annotations

import contextvars
import json
import os
from datetime import UTC, datetime
from typing import Any

# ENDELIG sletning (erase_user hard) vs. almindelig (7 dages fortryd, se deletion_undo). En ContextVar frem for et
# kwarg, så de eksisterende deleter-signaturer (`fn(user_id)`) og de tests der monkeypatcher dem er uændrede.
_FINAL: contextvars.ContextVar[bool] = contextvars.ContextVar("account_deletion_final", default=False)

# P1 (26/12-2026, Bjørn/GPT-mandat): delete_all arkiverer ALLE lags fortrydelseskopier FØR nogen sletning.
# Kortlægningen layer -> undo-dict lægges her, så lagfunktionerne (uændrede signaturer) springer deres
# egen arkivering over. None = laget arkiverer selv i sin egen transaktion (delete_layer-vejen).
_PREARCHIVED: contextvars.ContextVar[dict[str, dict[str, Any]] | None] = contextvars.ContextVar(
    "account_deletion_prearchived", default=None)

# Identitetsfiler brugeren kan nulstille. SOUL.md står IKKE på listen: den er
# Jarvis' egen kerne, ikke brugerens data, og hører ikke under den enkeltes
# ret til sletning.
_IDENTITY_FILES = ("MEMORY.md", "USER.md")


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


class CacheEpochGateError(RuntimeError):
    """Pre-bump-gaten fejlede: sletningen blev afbrudt FØR data blev ændret."""


def _bump_owner_cache_epoch(user_id: str) -> None:
    from core.services.prompt_assembly_runtime import invalidate_owner_prompt_caches
    invalidate_owner_prompt_caches(user_id)


def require_cache_epoch_bump(user_id: str) -> None:
    """Pre-bump-gate FØR første mutation: fejler bumpet, afbryd uden at røre data.

    En write-only fejl (fx SQLite read-only eller låst DB) kan lade den GAMLE
    epoch-marker stå læsbar, så en varm cache genbruges efter en delvis sletning
    (Codex' review af e4f04979a). Et vellykket bump FØR mutationen sikrer at
    gammel cache allerede er ugyldig når data ændres.
    """
    uid = str(user_id or "").strip()
    if not uid:
        raise CacheEpochGateError("ingen ejer-id: owner-scope har ingen epoch-noegle")
    try:
        _bump_owner_cache_epoch(uid)
    except Exception as exc:
        raise CacheEpochGateError(
            f"cache-epoch kunne ikke bumpes foer sletning: {type(exc).__name__}: {exc}") from exc


def invalidate_owner_caches(user_id: str) -> dict[str, Any]:
    """Post-bump efter mutationen — også ved delvis fejl.

    Pre-bump-gaten har allerede ugyldiggjort den gamle cache. Dette bump rammer
    en in-flight bygger der læste epoken mellem gate og mutation. Fejler det, er
    udfaldet UAFKLARET (mutationen er sket) — det rapporteres, ikke skjules.
    """
    uid = str(user_id or "").strip()
    if not uid:
        return {"cache_invalidated": False,
                "cache_invalidation_error": "ingen ejer-id: owner-scope har ingen epoch-noegle"}
    try:
        _bump_owner_cache_epoch(uid)
        return {"cache_invalidated": True}
    except Exception as exc:  # post-bump fejlede: mutationen er sket → rapporter UAFKLARET, skjul ikke
        return {"cache_invalidated": False,
                "cache_invalidation_error": f"{type(exc).__name__}: {exc}",
                "cache_invalidation_unresolved": True}


# ── Tælling ──────────────────────────────────────────────────────────────────

def _count_sessions(user_id: str) -> int:
    try:
        from core.services.chat_sessions import list_chat_sessions
        return len(list_chat_sessions(user_id=user_id or None) or [])
    except Exception:
        return 0


def _count_senses(user_id: str = "") -> int:
    """Antal sanse-indtryk. Tælles direkte med brugerens scope frem for via
    db_sensory's _scope(), som læser en context-variabel der ikke nødvendigvis
    er sat i den tråd overblikket bygges i."""
    from core.runtime.db import connect
    uid = (user_id or "").strip()
    try:
        with connect() as conn:
            if uid:
                row = conn.execute(
                    "SELECT count(*) FROM sensory_memories WHERE user_id = ?",
                    (uid,)).fetchone()
            else:
                row = conn.execute(
                    "SELECT count(*) FROM sensory_memories "
                    "WHERE user_id IS NULL OR user_id = ''").fetchone()
        return int(row[0] if row else 0)
    except Exception:
        return 0


def _count_brain(user_id: str = "") -> int:
    """Antal brain-poster for brugeren — via COUNT, ikke ved at hente dem.

    Første udgave gjorde `len(list_private_brain_records(limit=100_000))`. Målt
    på Bjørns runtime er der 128.550 poster: loftet ville have LØJET (100.000),
    og hvert eneste besøg i indstillingerne ville have hentet hundredtusind
    rækker for at vise ét tal. Et tal man kan tælle i databasen, skal tælles i
    databasen.
    """
    from core.runtime.db import connect
    uid = (user_id or "").strip()
    try:
        with connect() as conn:
            if uid:
                row = conn.execute(
                    "SELECT count(*) FROM private_brain_records WHERE user_id = ?",
                    (uid,)).fetchone()
            else:
                row = conn.execute(
                    "SELECT count(*) FROM private_brain_records "
                    "WHERE user_id IS NULL OR user_id = ''").fetchone()
        return int(row[0] if row else 0)
    except Exception:
        return 0


def _identity_bytes(user_id: str) -> int:
    """Størrelsen af hans billede af brugeren.

    KRYPTEREDE WORKSPACES. Alle andre end owner har filerne som `MEMORY.md.enc`
    (JARVISX_ENCRYPT_WORKSPACES=1, verificeret i drift: 30 .enc-filer). Ser man
    kun efter plaintext, står tallet på nul for ALLE andre end Bjørn — og en
    sletteknap ved siden af et falsk nul er værre end ingen knap.
    """
    from core.services.workspace_crypto import read_text_for_path

    total = 0
    for path in _identity_paths(user_id):
        try:
            # DEKRYPTERET længde, ikke filstørrelse. En tømt .enc-fil fylder
            # stadig 28 bytes på disken (krypteringens eget overhead), og
            # tallet stod derfor på «56 tegn» EFTER en sletning — som om noget
            # var tilbage. «Tegn» skal betyde tegn i indholdet, ikke bytes på
            # disken. Målt på en testbruger 3. sept.
            text = read_text_for_path(path)
            if text:
                total += len(text)
        except Exception:
            continue
    return total


def _identity_paths(user_id: str) -> list:
    from pathlib import Path
    try:
        from core.runtime.workspace_paths import workspace_dir
        if user_id:
            # Tombstonet konto under erase_user(hard): se derived_data_erasure.erasure_workspace_dir.
            from core.services.derived_data_erasure import erasure_workspace_dir
            base = Path(erasure_workspace_dir(user_id))
        else:
            base = Path(workspace_dir())
    except Exception:
        return []
    return [base / name for name in _IDENTITY_FILES]


def data_overview(user_id: str) -> dict[str, Any]:
    """Hvad har vi om dig, lag for lag. Rene tal — ingen indhold.

    Tallene er dét brugeren skal kunne se FØR han trykker slet. En knap uden et
    tal ved siden af beder folk om at gætte hvad de mister.
    """
    return {
        "layers": [
            {"key": "sessions", "label": "Samtaler",
             "count": _count_sessions(user_id), "unit": "samtaler",
             "detail": "Alt du og Jarvis har sagt til hinanden."},
            {"key": "senses", "label": "Sansernes Arkiv",
             "count": _count_senses(user_id), "unit": "indtryk",
             "detail": "Hvad Jarvis har set og noteret i hjemmet."},
            {"key": "brain", "label": "Hans viden om dig",
             "count": _count_brain(user_id), "unit": "poster",
             "detail": "Det han selv har udledt og gemt undervejs."},
            {"key": "identity", "label": "Hvem du er",
             "count": _identity_bytes(user_id), "unit": "tegn",
             "detail": "MEMORY.md og USER.md — hans billede af dig."},
        ],
        "generated_at": _now(),
    }


# ── Sletning ─────────────────────────────────────────────────────────────────

def _ryd_kontinuitet(session_id: str) -> None:
    """Ryd kontinuitetstabellen for en slettet session.

    Rydningen er en sideeffekt af sessionssletningen: fejler den, er samtalen
    stadig slettet. Fejlen slås op i returværdien fra purge, men må ikke
    ændre tællingen af slettede samtaler.
    """
    try:
        from core.services import contextual_resolution_continuity as kk

        kk.purge_session(session_id)
    except Exception:  # sletningen selv er lykkedes — rydning maa ikke vaelte den
        pass


def delete_sessions(user_id: str) -> dict[str, Any]:
    """Slet ALLE brugerens samtaler. Én ad gangen, så en enkelt der fejler ikke
    efterlader resten i en halv tilstand uden at nogen ved hvilke.

    P1 (26/12-2026): fortrydelseskopien læses og arkiveres FØR nogen session slettes.
    Kan kopien ikke sikres (nøgle/læsning/kryptering/skrivning/commit), kastes
    ``DeletionStopped`` og intet er slettet.
    """
    from core.services import deletion_undo
    from core.services.chat_sessions import delete_chat_session, list_chat_sessions
    deletion_undo.assert_deletions_allowed()
    sessions = list_chat_sessions(user_id=user_id or None) or []
    deleted, failed = 0, 0
    deleted_sids: list[str] = []
    final = _FINAL.get()
    pre = _PREARCHIVED.get()
    # Scoped DM rows have an explicit canonical owner; include even archived
    # or empty ones, without widening the legacy/shared-session selection.
    uid = str(user_id or '').strip()
    scoped_dm_ids: set[str] = set()
    if uid:
        try:
            from core.runtime.db_core import connect
            with connect() as conn:
                columns = {row[1] for row in conn.execute('PRAGMA table_info(chat_sessions)')}
                rows = (conn.execute("SELECT session_id FROM chat_sessions WHERE owner_user_id=? AND discord_dm_binding IS NOT NULL AND discord_dm_binding<>''", (uid,)).fetchall()
                        if 'discord_dm_binding' in columns else [])
                journal = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='discord_dm_attachment_journal'").fetchone()
                if journal:
                    rows = list(rows) + list(conn.execute("SELECT DISTINCT session_id FROM discord_dm_attachment_journal WHERE owner_user_id=? AND state='deleting'", (uid,)).fetchall())
            scoped_dm_ids = {str(row[0]) for row in rows}
            sessions = [s for s in sessions if str(s.get('id') or s.get('session_id') or '') not in scoped_dm_ids]
        except Exception:
            return {'layer': 'sessions', 'deleted': 0, 'failed': 1}
    undo: dict[str, Any] = {"saved": False, "reason": "final" if final else "no_content"}
    if pre is not None and "sessions" in pre:
        undo = pre["sessions"]
    elif not final and uid:
        # Kopien sikres FØR første sletning: læsefejl → read_failed; nøgle/kryptering/skrivning/commit → stop.
        candidate_sids = sorted(scoped_dm_ids) + [
            sid for sid in (str(s.get("id") or s.get("session_id") or "").strip() for s in sessions) if sid
        ]
        tables: dict[str, Any] = {}
        try:
            for sid in candidate_sids:
                snap = _snapshot_session(sid, final)
                for tbl, spec in (snap or {}).items():
                    if spec:
                        cur = tables.setdefault(tbl, {"columns": spec["columns"], "rows": []})
                        cur["rows"].extend(spec["rows"])
        except Exception as exc:
            raise deletion_undo.DeletionStopped(
                "read_failed", layer="sessions", detail=f"{type(exc).__name__}: {exc}") from exc
        from core.runtime.db import connect
        undo_key = deletion_undo.encryption_key(uid)   # FØR transaktionen: get_user_key læser DB
        try:
            with connect() as conn:
                undo = deletion_undo.archive_or_stop(conn, uid, "sessions", tables=tables, key=undo_key)
                conn.commit()
        except deletion_undo.DeletionStopped:
            raise
        except Exception as exc:
            raise deletion_undo.DeletionStopped(
                "commit_failed", layer="sessions", detail=f"{type(exc).__name__}: {exc}") from exc
    if scoped_dm_ids:
        from core.services.discord_dm_authority import delete_owned_dm_session
        for sid in scoped_dm_ids:
            try:
                if delete_owned_dm_session(sid, uid):
                    deleted += 1
                    _ryd_kontinuitet(sid)
                    deleted_sids.append(sid)
                else:
                    failed += 1
            except Exception:
                failed += 1
    for s in sessions:
        sid = str(s.get("id") or s.get("session_id") or "").strip()
        if not sid:
            continue
        try:
            if delete_chat_session(sid):
                deleted += 1
                _ryd_kontinuitet(sid)
                deleted_sids.append(sid)
            else:
                failed += 1
        except Exception:
            failed += 1
    out: dict[str, Any] = {"layer": "sessions", "deleted": deleted, "failed": failed, "undo": undo}
    # Afledte lag KUN for sessioner der faktisk blev slettet (en blokeret sletning må ikke miste sit resumé).
    # Ejerskab: chat_sessions.owner_user_id / chat_messages.user_id — se derived_data_erasure.
    if uid and deleted_sids:
        try:
            from core.runtime.db import connect
            from core.services import derived_data_erasure as dde
            with connect() as conn:
                derived = dde.erase_session_derived(conn, uid, deleted_sids)
                conn.commit()
            out["derived"] = derived["counts"]
            chroma = dde.erase_chroma_for_sessions(derived["chroma_session_ids"])
            out["chroma"] = chroma
            if chroma.get("failed"):
                out["failed"] = int(out["failed"]) + int(chroma["failed"])
        except Exception as exc:
            out["failed"] = int(out["failed"]) + 1
            out["derived_error"] = f"{type(exc).__name__}: {exc}"
    return out


def _snapshot_session(sid: str, final: bool) -> dict[str, Any]:
    """Fortrydelseskopi af én sessions base-rækker (ikke ved endelig sletning)."""
    if final:
        return {}
    from core.runtime.db import connect
    from core.services import deletion_undo
    with connect() as conn:
        return {"chat_sessions": deletion_undo.snapshot_rows(conn, "chat_sessions", "session_id=?", (sid,)),
                "chat_messages": deletion_undo.snapshot_rows(conn, "chat_messages", "session_id=?", (sid,))}


def _table_missing(conn, table: str) -> bool:
    """En tabel der ikke findes har 0 rækker at slette. FØR P1 kastede DELETE «no such table» på en konto der aldrig
    havde skrevet til laget, og erase_user(hard) tolkede det som lagfejl → cleanup_incomplete (målt 26/12-2026)."""
    return not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()


def delete_senses(user_id: str) -> dict[str, Any]:
    """Tøm Sansernes Arkiv for denne bruger.

    P1 (26/12-2026): fortrydelseskopien arkiveres FØR sletningen — kan den ikke sikres,
    kastes ``DeletionStopped`` og intet er slettet (transaktionen ruller tilbage).
    """
    from core.runtime.db import connect
    from core.services import deletion_undo
    from core.services import derived_data_erasure as dde
    deletion_undo.assert_deletions_allowed()
    uid = (user_id or "").strip()
    final = _FINAL.get()
    pre = _PREARCHIVED.get()
    derived: dict[str, int] = {}
    undo_key = deletion_undo.encryption_key(uid) if uid else None   # FØR transaktionen: get_user_key læser DB
    undo: dict[str, Any] = {"saved": False, "reason": "final" if final else "no_content"}
    try:
        with connect() as conn:
            if _table_missing(conn, "sensory_memories"):
                return {"layer": "senses", "deleted": 0, "failed": 0, "derived": {}, "undo": undo}
            if uid:
                if pre is not None and "senses" in pre:
                    undo = pre["senses"]
                elif not final:
                    try:
                        snap = deletion_undo.snapshot_rows(conn, "sensory_memories", "user_id=?", (uid,))
                    except Exception as exc:
                        raise deletion_undo.DeletionStopped(
                            "read_failed", layer="senses", detail=f"{type(exc).__name__}: {exc}") from exc
                    undo = deletion_undo.archive_or_stop(
                        conn, uid, "senses", tables={"sensory_memories": snap}, key=undo_key)
                derived = dde.erase_sense_derived(conn, uid)   # embeddings FØR kilderne (ejerskab via source_id)
                cur = conn.execute("DELETE FROM sensory_memories WHERE user_id = ?", (uid,))
            else:
                # Owner uden eksplicit uid: hans egne poster bærer NULL/tom scope.
                cur = conn.execute(
                    "DELETE FROM sensory_memories WHERE user_id IS NULL OR user_id = ''")
            try:
                conn.commit()
            except Exception as exc:
                conn.rollback()
                raise deletion_undo.DeletionStopped(
                    "commit_failed", layer="senses", detail=f"{type(exc).__name__}: {exc}") from exc
    except deletion_undo.DeletionStopped:
        raise
    except Exception as exc:
        raise deletion_undo.DeletionStopped(
            "write_failed", layer="senses", detail=f"{type(exc).__name__}: {exc}") from exc
    return {"layer": "senses", "deleted": int(cur.rowcount or 0), "failed": 0, "derived": derived,
            "undo": undo}


def delete_brain(user_id: str) -> dict[str, Any]:
    """Slet det han selv har udledt om brugeren.

    P1 (26/12-2026): fortrydelseskopien arkiveres FØR sletningen — kan den ikke sikres,
    kastes ``DeletionStopped`` og intet er slettet (transaktionen ruller tilbage).
    """
    from core.runtime.db import connect
    from core.services import deletion_undo
    from core.services import derived_data_erasure as dde
    deletion_undo.assert_deletions_allowed()
    uid = (user_id or "").strip()
    final = _FINAL.get()
    pre = _PREARCHIVED.get()
    derived: dict[str, int] = {}
    undo_key = deletion_undo.encryption_key(uid) if uid else None   # FØR transaktionen: get_user_key læser DB
    undo: dict[str, Any] = {"saved": False, "reason": "final" if final else "no_content"}
    try:
        with connect() as conn:
            if _table_missing(conn, "private_brain_records"):
                return {"layer": "brain", "deleted": 0, "failed": 0, "derived": {}, "undo": undo,
                        "unattributed_residue": unattributed_residue()}
            if uid:
                if pre is not None and "brain" in pre:
                    undo = pre["brain"]
                elif not final:
                    try:
                        snap = deletion_undo.snapshot_rows(
                            conn, "private_brain_records", "user_id=?", (uid,))
                    except Exception as exc:
                        raise deletion_undo.DeletionStopped(
                            "read_failed", layer="brain", detail=f"{type(exc).__name__}: {exc}") from exc
                    undo = deletion_undo.archive_or_stop(
                        conn, uid, "brain", tables={"private_brain_records": snap}, key=undo_key)
                # Afledte lag FØR kilderne: embeddings, retained/growth/promotion, agent-hukommelse, skrivekø,
                # graf-kanter og kandidater finder deres ejer via brain-recordens id/run_id.
                derived = dde.erase_brain_derived(conn, uid)
                cur = conn.execute("DELETE FROM private_brain_records WHERE user_id = ?", (uid,))
            else:
                cur = conn.execute(
                    "DELETE FROM private_brain_records WHERE user_id IS NULL OR user_id = ''")
            try:
                conn.commit()
            except Exception as exc:
                conn.rollback()
                raise deletion_undo.DeletionStopped(
                    "commit_failed", layer="brain", detail=f"{type(exc).__name__}: {exc}") from exc
    except deletion_undo.DeletionStopped:
        raise
    except Exception as exc:
        raise deletion_undo.DeletionStopped(
            "write_failed", layer="brain", detail=f"{type(exc).__name__}: {exc}") from exc
    return {"layer": "brain", "deleted": int(cur.rowcount or 0), "failed": 0, "derived": derived,
            "undo": undo, "unattributed_residue": unattributed_residue()}


def reset_identity(user_id: str) -> dict[str, Any]:
    """Nulstil MEMORY.md og USER.md — hans billede af brugeren.

    Filerne FJERNES (27/12-2026). De blev før tømt til en tom fil, men en
    efterladt tom fil er ikke til at skelne fra ejerens egen tomme fil — fx en
    åben fd han endnu ikke har skrevet til. Fortrydelsen kunne derfor ikke fylde
    den uden at frigive navnet og tabe hans skriv (Codex' tre prøver). En
    manglende fil er utvetydig: ``read_text_for_path`` giver None og
    prompt-sektionen udelader den, så intet kræver at filen findes.

    USER.md står på _PROTECTED_FILES for at forhindre at Jarvis komprimerer den
    autonomt. Det værn gælder HAM, ikke brugeren: at bede om at blive glemt er
    ikke det samme som at systemet glemmer af sig selv.

    P1 (26/12-2026): fortrydelseskopien læses og arkiveres FØR nogen fil fjernes.
    Kan kopien ikke sikres, kastes ``DeletionStopped`` og intet er ændret.
    """
    from core.services import deletion_undo
    from core.services import derived_data_erasure as dde
    from core.services.workspace_crypto import read_text_for_path

    deletion_undo.assert_deletions_allowed()
    cleared, failed = [], []
    final = _FINAL.get()
    pre = _PREARCHIVED.get()
    uid = (user_id or "").strip()
    targets = [p for p in _identity_paths(user_id)
               if p.exists() or p.with_name(p.name + ".enc").exists()]
    undo: dict[str, Any] = {"saved": False, "reason": "final" if final else "no_content"}
    # Fingerprint af hver fil vi arkiverer, taget FØR læsningen. Fjernelsen må kun
    # ramme den version der står i arkivet (se deletion_undo.remove_archived_file);
    # en fil ejeren har skrevet siden, bliver liggende.
    fingerprints: dict[str, str] = {}
    if pre is not None and "identity" in pre:
        undo = pre["identity"]
        fingerprints = dict(pre.get("_file_fingerprints") or {})
    elif final:
        pass
    elif uid:
        fingerprints = deletion_undo.archive_fingerprints(
            [str(p) for p in targets] + [str(p) for p in dde.daily_memory_files(uid)])
        snapshot: dict[str, str] = {}
        for path in targets:
            try:
                snapshot[str(path)] = read_text_for_path(path) or ""
            except Exception as exc:  # ulaeselig identitetsfil = læsefejl → STOP, intet tømmes uden kopi
                raise deletion_undo.DeletionStopped(
                    "read_failed", layer="identity",
                    detail=f"{path.name}: {type(exc).__name__}: {exc}") from exc
        # workspaces/<user>/memory/daily/* — samme krypterede sti som MEMORY.md/USER.md (workspace_crypto).
        # P1 (26/12-2026): ulaeselig daglig fil → STOP, intet tømmes uden kopi (Codex' probe).
        try:
            snapshot.update(dde.read_daily_snapshot_strict(uid))
        except Exception as exc:
            raise deletion_undo.DeletionStopped(
                "read_failed", layer="identity",
                detail=f"memory/daily: {type(exc).__name__}: {exc}") from exc
        if snapshot:
            from core.runtime.db import connect
            undo_key = deletion_undo.encryption_key(uid)   # FØR transaktionen: get_user_key læser DB
            try:
                with connect() as conn:
                    undo = deletion_undo.archive_or_stop(conn, uid, "identity", files=snapshot, key=undo_key)
                    conn.commit()
            except deletion_undo.DeletionStopped:
                raise
            except Exception as exc:
                raise deletion_undo.DeletionStopped(
                    "commit_failed", layer="identity", detail=f"{type(exc).__name__}: {exc}") from exc
    verify = bool(uid) and not final   # alm. sletning: kun den arkiverede version må fjernes
    # Karantæne-rester fra en afbrudt tidligere sletning af PRÆCIS disse stier ryddes
    # FØR den nye sletning. Navnet bærer stien, og opslaget rammer også når den
    # levende fil ikke findes (den ligger så i karantænen).
    sweep = [str(c) for p in _identity_paths(user_id)
             for c in (p, p.with_name(p.name + ".enc"))]
    rec = deletion_undo.recover_leftover_quarantines(
        sweep, final=bool(final), fingerprints=fingerprints)
    failed.extend(["karantaene"] * int(rec["failed"]))
    for path in targets:
        kept_path = False
        try:
            # Begge varianter: member-filen er .enc (krypteret), ellers plaintext.
            # Navnet frigives ved en atomisk rename og versionen efterprøves mod
            # arkivets fingerprint, så en nyere ejerfil bevares urørt.
            for cand in (path, path.with_name(path.name + ".enc")):
                if not (cand.exists() or cand.is_symlink()):
                    continue
                status = (deletion_undo.remove_archived_file(cand, fingerprints.get(str(cand)))
                          if verify else deletion_undo.remove_file_now(cand))
                if status not in ("deleted", "absent"):
                    kept_path = True
                    break
            (failed if kept_path else cleared).append(path.name)
        except OSError:
            failed.append(path.name)
    out: dict[str, Any] = {"layer": "identity", "cleared": cleared, "failed": failed,
                           "deleted": len(cleared)}
    if uid:
        daily = dde.erase_daily_files(uid, fingerprints=fingerprints, final=bool(final))
        out.update(daily)
        out["failed"] = list(failed) + (["memory/daily"] * int(daily["daily_files_failed"]))
    out["undo"] = undo
    return out


# P1 (26/12-2026, GPT/Codex-kontrakt): rester som ikke kan knyttes til en ejer.
# Rapporten er en FAST liste over de kendte lag — aldrig betinget af DB-indhold:
# en anden ejers aktivitet må ikke ændre svarets kategorier, og ingen globale
# antal lækker ind i brugerens svar (operatør-audit kan måle dem under ACL).
_UNATTRIBUTED_RESIDUE_LAYERS = (
    "private_retained_memory_records",
    "memory_write_queue",
    "memory_entities",
)


def unattributed_residue() -> list[dict[str, Any]]:
    """Ærlig rest-rapport: lag hvor en uattribuerbar rest kan stå tilbage."""
    return [
        {"layer": layer, "attribution": "unknown", "count": None,
         "manual_review_required": True}
        for layer in _UNATTRIBUTED_RESIDUE_LAYERS
    ]


_DELETERS = {
    "sessions": delete_sessions,
    "senses": delete_senses,
    "brain": delete_brain,
    "identity": reset_identity,
}


def delete_layer(user_id: str, layer: str) -> dict[str, Any]:
    """Slet ét lag. Ukendt lag → fejl frem for tavshed."""
    fn = _DELETERS.get(str(layer or "").strip())
    if fn is None:
        raise ValueError(f"ukendt lag: {layer!r}")
    from core.services import deletion_undo
    deletion_undo.assert_deletions_allowed()     # flaget kan stoppe sletning; det genskaber aldrig noget
    require_cache_epoch_bump(user_id)            # pre-bump-gate: fejler den, afbryd FOER mutation
    with deletion_undo.owner_restore_lock(user_id):
        try:
            out = fn(user_id)
        except deletion_undo.DeletionPaused:
            raise                                # intet skridt taget: ingen cache at invaldiere
        except deletion_undo.DeletionStopped:
            raise                                # stoppet FØR datatab: intet er ændret, cachen er stadig gyldig
        except Exception:  # ukendt udfald midt i sletningen: noget kan vaere aendret → invalider foer fejlen gives videre
            invalidate_owner_caches(user_id)
            raise
        if isinstance(out, dict):
            out.update(invalidate_owner_caches(user_id))
    return out


def _scoped_dm_session_ids(uid: str) -> set[str]:
    """Sessioner med eksplicit kanonisk DM-ejer (samme udvælgelse som delete_sessions)."""
    from core.runtime.db_core import connect
    with connect() as conn:
        columns = {row[1] for row in conn.execute('PRAGMA table_info(chat_sessions)')}
        rows = (conn.execute("SELECT session_id FROM chat_sessions WHERE owner_user_id=? AND discord_dm_binding IS NOT NULL AND discord_dm_binding<>''", (uid,)).fetchall()
                if 'discord_dm_binding' in columns else [])
        journal = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='discord_dm_attachment_journal'").fetchone()
        if journal:
            rows = list(rows) + list(conn.execute("SELECT DISTINCT session_id FROM discord_dm_attachment_journal WHERE owner_user_id=? AND state='deleting'", (uid,)).fetchall())
    return {str(row[0]) for row in rows}


def _sessions_undo_tables(uid: str) -> dict[str, Any]:
    """Læs fortrydelseskopi af alle brugerens samtalers base-rækker (kun læsning)."""
    from core.services.chat_sessions import list_chat_sessions
    sessions = list_chat_sessions(user_id=uid) or []
    dm_ids = _scoped_dm_session_ids(uid)
    plain = [str(s.get("id") or s.get("session_id") or "").strip() for s in sessions]
    plain = [sid for sid in plain if sid and sid not in dm_ids]
    tables: dict[str, Any] = {}
    for sid in [*sorted(dm_ids), *plain]:
        snap = _snapshot_session(sid, False)
        for tbl, spec in (snap or {}).items():
            if spec:
                cur = tables.setdefault(tbl, {"columns": spec["columns"], "rows": []})
                cur["rows"].extend(spec["rows"])
    return tables


def _table_undo_tables(uid: str, table: str) -> dict[str, Any]:
    from core.runtime.db import connect
    from core.services import deletion_undo
    with connect() as conn:
        if _table_missing(conn, table):
            return {}
        return {table: deletion_undo.snapshot_rows(conn, table, "user_id=?", (uid,))}


def _identity_undo_files(uid: str) -> dict[str, str]:
    from core.services.workspace_crypto import read_text_for_path
    from core.services import deletion_undo
    from core.services import derived_data_erasure as dde
    snap: dict[str, str] = {}
    for path in _identity_paths(uid):
        if not path.exists() and not path.with_name(path.name + ".enc").exists():
            continue
        try:
            snap[str(path)] = read_text_for_path(path) or ""
        except Exception as exc:
            raise deletion_undo.DeletionStopped(
                "read_failed", layer="identity",
                detail=f"{path.name}: {type(exc).__name__}: {exc}") from exc
    try:
        snap.update(dde.read_daily_snapshot_strict(uid))
    except deletion_undo.DeletionStopped:
        raise
    except Exception as exc:
        raise deletion_undo.DeletionStopped(
            "read_failed", layer="identity",
            detail=f"memory/daily: {type(exc).__name__}: {exc}") from exc
    return snap


def _identity_undo_spec(uid: str) -> dict[str, Any]:
    """Filer + fingerprints for identitetslaget. Fingerprints tages FØR læsningen:
    en fil der ændres undervejs må ikke kunne fjernes uden at være arkiveret."""
    from core.services import deletion_undo
    from core.services import derived_data_erasure as dde
    fingerprints = deletion_undo.archive_fingerprints(
        [str(p) for p in _identity_paths(uid)] + [str(p) for p in dde.daily_memory_files(uid)])
    return {"files": _identity_undo_files(uid), "fingerprints": fingerprints}


def _collect_all_undo(uid: str) -> dict[str, dict[str, Any]]:
    """Læs fortrydelsesgrundlaget for alle fire lag (KUN læsning). Læsefejl → DeletionStopped FØR mutation."""
    from core.services import deletion_undo
    out: dict[str, dict[str, Any]] = {}
    readers = (
        ("sessions", lambda: {"tables": _sessions_undo_tables(uid)}),
        ("senses", lambda: {"tables": _table_undo_tables(uid, "sensory_memories")}),
        ("brain", lambda: {"tables": _table_undo_tables(uid, "private_brain_records")}),
        ("identity", lambda: _identity_undo_spec(uid)),
    )
    for layer, read in readers:
        try:
            out[layer] = read()
        except deletion_undo.DeletionStopped:
            raise
        except Exception as exc:
            raise deletion_undo.DeletionStopped(
                "read_failed", layer=layer, detail=f"{type(exc).__name__}: {exc}") from exc
    return out


def _archive_all_undo(uid: str, collected: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Skriv ALLE lags krypterede fortrydelseskopier i ÉN transaktion FØR nogen sletning.

    Manglende nøgle, krypteringsfejl, skrive- eller commitfejl → DeletionStopped og
    transaktionen rulles tilbage, så intet er slettet og tidligere arkiver er urørte.
    """
    from core.runtime.db import connect
    from core.services import deletion_undo
    undo_by_layer: dict[str, dict[str, Any]] = {}
    key = deletion_undo.encryption_key(uid)   # FØR transaktionen: get_user_key læser DB
    try:
        with connect() as conn:
            for layer in ("sessions", "senses", "brain", "identity"):
                spec = collected.get(layer) or {}
                undo_by_layer[layer] = deletion_undo.archive_or_stop(
                    conn, uid, layer, tables=spec.get("tables"), files=spec.get("files"), key=key)
            # Fingerprints følger arkivet videre i hukommelsen, så fjernelsen i
            # reset_identity kan efterprøve at den version der fjernes er den arkiverede.
            undo_by_layer["_file_fingerprints"] = dict(
                (collected.get("identity") or {}).get("fingerprints") or {})
            try:
                conn.commit()
            except Exception as exc:
                conn.rollback()
                raise deletion_undo.DeletionStopped(
                    "commit_failed", detail=f"{type(exc).__name__}: {exc}") from exc
    except deletion_undo.DeletionStopped:
        raise
    except Exception as exc:
        raise deletion_undo.DeletionStopped(
            "archive_failed", detail=f"{type(exc).__name__}: {exc}") from exc
    return undo_by_layer


def delete_all(user_id: str, *, final: bool = False) -> dict[str, Any]:
    """Alle fire lag. En sammensætning af de enkelte — ikke en femte vej.

    P1 (26/12-2026, Bjørn/GPT-mandat): for ALMINDELIG sletning sikres alle lags
    krypterede fortrydelseskopier i ÉN transaktion FØR nogen sletning. Fejler én
    kopi (nøgle, læsning, kryptering, skrivning, commit), kastes ``DeletionStopped``
    og INTET lag er slettet. Endelig sletning (``final=True``) er uændret: ingen ny
    kopi, straks fjernelse af eksisterende kopier.
    """
    from core.services import deletion_undo
    deletion_undo.assert_deletions_allowed()
    require_cache_epoch_bump(user_id)            # pre-bump-gate: fejler den, afbryd FOER foerste lag
    uid = (user_id or "").strip()
    # Ejer-låsen omslutter HELE sletningen — inkl. endelig og arkiv-purgen — så en samtidig
    # restore (eller en anden sletning) først kommer ind bagefter og ser den færdige tilstand.
    with deletion_undo.owner_restore_lock(uid):
        pre: dict[str, dict[str, Any]] | None = None
        if not final and uid:
            pre = _archive_all_undo(uid, _collect_all_undo(uid))
        results = []
        token = _FINAL.set(bool(final))
        token_pre = _PREARCHIVED.set(pre)
        try:
            for key in ("sessions", "senses", "brain", "identity"):
                try:
                    results.append(_DELETERS[key](user_id))
                except Exception as exc:
                    results.append({"layer": key, "deleted": 0, "failed": 1,
                                    "error": f"{type(exc).__name__}: {exc}"})
        finally:
            _FINAL.reset(token)
            _PREARCHIVED.reset(token_pre)
        out: dict[str, Any] = {"results": results, "completed_at": _now(), "final": bool(final),
                               "unattributed_residue": unattributed_residue()}
        if final and uid:
            # ENDELIG sletning: fortrydelsesarkivet ryddes STRAKS og resten af de 7 dage ophæves.
            try:
                from core.runtime.db import connect
                with connect() as conn:
                    out["undo_archive_purged"] = deletion_undo.purge_user(conn, uid)
                    conn.commit()
            except Exception as exc:
                out["undo_archive_purged"] = 0
                results.append({"layer": "undo_archive", "deleted": 0, "failed": 1,
                                "error": f"{type(exc).__name__}: {exc}"})
        out.update(invalidate_owner_caches(uid))  # ogsaa ved delvise fejl: er noget slettet, maa cachen ikke baere det
    return out


# ── Eksport (GDPR: ret til dataportabilitet) ─────────────────────────────────

def _export_raa(user_id: str) -> dict[str, Any]:
    """Alt vi har om brugeren, URØRT. PRIVAT med vilje.

    Det offentlige navn er `export_all`, og det GÅR gennem redaktøren. Sådan
    er redaktionen obligatorisk i praksis og ikke kun i beskrivelsen: en
    kalder der vil uden om, skal række efter et understreget navn og forklare
    hvorfor. Da jeg byggede laget, brugte den eneste eksisterende kalder
    netop `export_all` direkte — havde det navn peget på den rå form, var
    laget født forbikoblet.

    Eksporten er bevidst RÅ og fuldstændig frem for pæn: formålet er at kunne
    tage sine data med, ikke at læse dem i appen. Fejler ét lag, får det sin
    egen fejl-note i stedet for at vælte hele eksporten — en delvis eksport er
    mere værd end ingen.
    """
    out: dict[str, Any] = {
        "exported_at": _now(),
        "user_id": user_id or "(owner)",
    }

    try:
        from core.services.chat_sessions import (
            list_chat_sessions, recent_chat_session_messages,
        )
        sessions = list_chat_sessions(user_id=user_id or None) or []
        out["sessions"] = [
            {**s, "messages": recent_chat_session_messages(
                str(s.get("id") or ""), limit=10_000) or []}
            for s in sessions
        ]
    except Exception as exc:
        out["sessions"] = {"error": f"{type(exc).__name__}: {exc}"}

    try:
        from core.runtime.db_sensory import list_sensory_memories
        out["senses"] = list_sensory_memories(limit=1_000_000) or []
    except Exception as exc:
        out["senses"] = {"error": f"{type(exc).__name__}: {exc}"}

    # Loftet er sat HØJT og kontrolleres bagefter. Første udgave brugte 100.000
    # og tav om resten: målt på Bjørns runtime var der 128.550 poster, så
    # eksporten tabte 28.550 UDEN at sige det. En eksport der stiltiende er
    # ufuldstændig, er værre end en der siger fra — man opdager det aldrig.
    try:
        from core.runtime.db_private_brain import list_private_brain_records
        cap = 1_000_000
        rows = list_private_brain_records(limit=cap) or []
        out["brain"] = rows
        if len(rows) >= cap:
            out["brain_truncated"] = {
                "limit": cap,
                "note": "Eksporten ramte loftet. Kontakt ejeren for resten.",
            }
    except Exception as exc:
        out["brain"] = {"error": f"{type(exc).__name__}: {exc}"}

    identity: dict[str, Any] = {}
    for path in _identity_paths(user_id):
        try:
            identity[path.name] = path.read_text(encoding="utf-8") if path.exists() else ""
        except Exception as exc:
            identity[path.name] = f"(kunne ikke læses: {type(exc).__name__})"
    out["identity"] = identity
    return out


def _redigér_træet(vaerdi: Any, taeller: list[int]) -> Any:
    """Kør redaktøren over HVER streng i eksporten, uanset hvor dybt den ligger.

    Rekursivt, fordi eksporten er nøstet: sessioner rummer beskeder, hjernen
    rummer poster, identiteten rummer filtekst. En redaktion der kun ramte
    topniveauet ville se ud til at virke og lade alt det vigtige passere.
    """
    from core.services.secret_redaction import redact

    if isinstance(vaerdi, str):
        ny = redact(vaerdi)
        if ny != vaerdi:
            taeller[0] += 1
        return ny
    if isinstance(vaerdi, dict):
        return {k: _redigér_træet(v, taeller) for k, v in vaerdi.items()}
    if isinstance(vaerdi, (list, tuple)):
        return [_redigér_træet(v, taeller) for v in vaerdi]
    return vaerdi


def export_all(user_id: str) -> dict[str, Any]:
    """Eksporten som den forlader huset — med hemmeligheder fjernet.

    OBLIGATORISK, ikke valgfri (fase 10). En eksport forlader systemets
    beskyttelse: den lander i en fil, bliver sendt videre, lagt op. MÅLT
    10/9-2026 på Bjørns runtime: 50 af 40.000 chat-beskeder indeholder noget
    redaktøren fjerner. Uden dette lag ville de gå ud i klartekst.

    Tallet står i eksporten. En redaktion man ikke kan se, kan man heller ikke
    kontrollere — og modtageren skal vide at hans egne nøgler stadig findes i
    systemet, de er bare ikke i denne kopi.
    """
    taeller = [0]
    from core.services.mcp_app_legacy_redaction import redact
    from core.services.legacy_html_egress import redact_tree
    ud = redact_tree(redact(_redigér_træet(_export_raa(user_id), taeller)))
    from core.services.agentic_checkpoints import _unclassified_checkpoint_restricted
    projected = _unclassified_checkpoint_restricted()
    if projected and isinstance(ud.get("sessions"), list):
        for session in ud["sessions"]:
            if isinstance(session, dict) and isinstance(session.get("messages"), list):
                from core.services.routine_classified_response import PREFIX, read as read_classified_response
                messages = []
                for message in session["messages"]:
                    if not isinstance(message, dict) or message.get("role") == "tool":
                        continue
                    item = {key: message[key] for key in ("message_id", "role", "content", "created_at", "user_id") if key in message}
                    content = item.get('content')
                    if item.get('role') == 'assistant' and isinstance(content, str) and content.startswith(PREFIX):
                        try:
                            text = read_classified_response(content, session_id=str(session.get('id') or ''))
                            item['content'] = _redigér_træet(text, taeller)
                        except Exception:
                            item['content'] = 'Svaret er ikke længere tilgængeligt.'
                    messages.append(item)
                session["messages"] = messages
    ud["redaction"] = {
        "applied": True,
        "values_redacted": taeller[0],
        "note": ("Hemmeligheder (nøgler, tokens, passwords) er fjernet fra "
                 "DENNE KOPI. De findes stadig i systemet — eksporten er en "
                 "kopi, ikke en flytning."),
    }
    if projected:
        ud["redaction"]["tool_results_omitted"] = True
        ud["redaction"]["unclassified_message_fields_omitted"] = True
    return ud


def export_json(user_id: str) -> str:
    """JSON-eksporten. Går altid gennem redaktøren — det er den kopi der
    forlader huset."""
    return json.dumps(export_all(user_id), ensure_ascii=False, indent=2)
