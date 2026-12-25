"""GDPR Art. 17 (ret til at blive glemt) — orkestrering.

Design: docs/superpowers/specs/2026-06-17-data-erasure-design.md

- soft (default): revoke connector-tokens + markér bruger slettet (reversibel i grace-periode).
- hard: derudover DELETE pr. user_id-tabel + workspace-mappe + DEK-nøgle (irreversibel).
- Owner (uid="") kan IKKE self-slettes ad denne vej.
- Audit (user_audit_log i runtime_state KV) overlever altid — det er ikke en user_id-tabel.

delete_user() (user_db) håndterer selv user-row, API-nøgle-revoke, keyring-DEK (hard) og audit.
Denne service lægger connector-revoke + tabel-sweep + workspace-wipe omkring den.
"""
from __future__ import annotations

import shutil

import core.runtime.db_core as dbc

# Tabel-navne der indeholder et af disse ord røres ALDRIG (sporbarhed/lovkrav).
_PROTECTED_SUBSTR = ("audit",)


def _user_id_tables(conn) -> list[str]:
    """Tabeller der HAR en user_id-kolonne (minus beskyttede). Eksplicit opdaget,
    ikke gættet — så vi hverken sletter for lidt eller rammer delt/audit-data."""
    out: list[str] = []
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    for row in rows:
        name = row[0]
        # The canonical account and its key must survive until delete_user,
        # which fences attachment cleanup and handles key and row removal.
        if name in {"users", "user_erasure_jobs"} or any(p in name.lower() for p in _PROTECTED_SUBSTR):
            continue
        cols = [c[1] for c in conn.execute(f"PRAGMA table_info('{name}')").fetchall()]
        if "user_id" in cols:
            out.append(name)
    return out


def _sweep_user_tables(user_id: str, *, connect=dbc.connect) -> dict[str, int]:
    counts: dict[str, int] = {}
    with connect() as conn:
        for tbl in _user_id_tables(conn):
            cur = conn.execute(f"DELETE FROM '{tbl}' WHERE user_id = ?", (user_id,))
            if cur.rowcount:
                counts[tbl] = cur.rowcount
        conn.commit()
    return counts


def _wipe_workspace(user_id: str) -> bool:
    """Slet brugerens workspace-mappe — med STRAM sti-sikkerhed (kun en undermappe
    direkte under .../workspaces/, aldrig roden eller noget udenfor)."""
    try:
        from core.runtime.workspace_paths import workspace_dir
        wd = workspace_dir(user_id)
        if wd.parent.name == "workspaces" and wd.name and wd.name != "workspaces" and not wd.is_symlink():
            if wd.exists():
                shutil.rmtree(wd)
            return not wd.exists() and not wd.is_symlink()
    except Exception:
        pass
    return False


def erase_user(user_id: str, *, mode: str = "soft", actor: str = "owner",
               connect=dbc.connect) -> dict:
    """Slet en brugers data. mode='soft' (reversibel) | 'hard' (permanent)."""
    uid = str(user_id or "").strip()
    if not uid:
        return {"status": "error", "error": "owner_cannot_self_erase"}
    if mode not in ("soft", "hard"):
        return {"status": "error", "error": "invalid_mode"}

    # 1. Revoke connector-tokens straks (uanset mode) — stopper data-adgang hos providers.
    revoked: list[str] = []
    try:
        from core.services.connectors import list_for_user, delete_for_user
        for c in list_for_user(uid):
            if c.get("kind") == "oauth" and c.get("connected"):
                if delete_for_user(uid, c["id"]):
                    revoked.append(c["id"])
    except Exception:
        pass

    swept: dict[str, int] = {}
    workspace_wiped = False
    layers: dict[str, object] = {}
    if mode == "hard":
        # Preserve identity and keys for retry while cleaning the two stores
        # whose explicit canonical owner stamp is independently verifiable.
        from core.identity import user_db
        if user_db.db.get_user_row(uid):
            from core.services.user_erasure_jobs import block_for_unknown_keys, cleanup_explicit_owner_rows
            # Den VERIFICEREDE aliasmængde frosses INDE i tombstone-transaktionen (efter skrivelåsen, før tombstone): se block_for_unknown_keys.
            def _frosne():
                from core.services import inbox_identity
                return list(inbox_identity.verificerede_aliaser(uid))
            block_for_unknown_keys(uid, aliases_fn=_frosne)
            try:
                scoped_cleanup = cleanup_explicit_owner_rows(uid)
            except Exception:
                return {"status": "error", "error": "cleanup_incomplete",
                        "mode": mode, "revoked_connectors": revoked,
                        "key_backend": "unknown"}
            return {"status": "error", "error": "key_backend_provenance_unknown",
                    "mode": mode, "revoked_connectors": revoked,
                    "scoped_cleanup": scoped_cleanup}
        # De fire hukommelses-lag FØRST, gennem deres egne API'er.
        #
        # Fejesken nedenfor finder tabeller på en user_id-kolonne, og det er en
        # god regel — men den efterlod `chat_sessions` urørt, fordi DEN tabel
        # ikke har kolonnen. En hård sletning fjernede altså beskederne og lod
        # samtalerne stå tilbage som tomme skaller (verificeret 3. sept.:
        # chat_messages DÆKKET, chat_sessions IKKE).
        #
        # delete_all rydder sessionerne gennem delete_chat_session og
        # identitetsfilerne gennem workspace_crypto — begge dele kan fejesken
        # ikke gøre. Rækkefølgen er bevidst: den brede fejning bagefter fanger
        # hvad de målrettede kald måtte have misset, aldrig omvendt.
        try:
            from core.services.account_data_controls import delete_all
            layers = delete_all(uid)
        except Exception:
            return {"status": "error", "error": "cleanup_incomplete", "mode": mode,
                    "revoked_connectors": revoked, "memory_layers": {"error": "cleanup_failed"}}
        results = layers.get("results") if isinstance(layers, dict) else None
        if (not isinstance(results, list) or len(results) != 4
                or any(not isinstance(item, dict) or item.get("failed") for item in results)):
            # Keep the canonical account and keys so durable, owner-stamped jobs
            # remain attributable and can be retried after a partial cleanup.
            return {"status": "error", "error": "cleanup_incomplete", "mode": mode,
                    "revoked_connectors": revoked, "memory_layers": layers}
        workspace_wiped = _wipe_workspace(uid)
        if not workspace_wiped:
            return {"status": "error", "error": "cleanup_incomplete", "mode": mode,
                    "revoked_connectors": revoked, "memory_layers": layers,
                    "workspace_wiped": False}
        swept = _sweep_user_tables(uid, connect=connect)

        # Kontinuitetstabellen bærer owner_user_id (ikke user_id) og rammes
        # derfor ikke af kolonne-sweepet ovenfor. Ryd den eksplicit, og lad en
        # fejl stoppe erasuren — uafsluttet oprydning skal ikke se ud som succes.
        from core.services import contextual_resolution_continuity as _kk

        _kr = _kk.purge_owner(uid)
        if _kr.deleted:
            swept["contextual_resolution_turns"] = _kr.deleted
        if not _kr.ok:
            return {"status": "error", "error": "cleanup_incomplete", "mode": mode,
                    "revoked_connectors": revoked, "memory_layers": layers,
                    "swept_tables": swept, "continuity_purge_failed": _kr.error}

    # 2. user-row + API-nøgle-revoke + keyring-DEK (hard) + audit — alt i delete_user.
    from core.identity import user_db
    ok = user_db.delete_user(uid, mode=mode, actor=actor)

    return {
        "status": "ok" if ok else "not_found",
        "mode": mode,
        "revoked_connectors": revoked,
        "swept_tables": swept,
        "workspace_wiped": workspace_wiped,
        "memory_layers": layers,
    }
