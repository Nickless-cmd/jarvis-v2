"""Fail-closed owner-id-migration for chat_sessions (P1 i Intelligent UI v2).

chat_sessions.owner_user_id bærer to slags værdier for de samme mennesker: det
kanoniske ``users.user_id`` og — for ældre rækker — den eksterne Discord-id.
Join'et i ``capture_generation`` (``flade_late_tickets``) og
``flade_ack_authority`` kræver det kanoniske id, så en session med Discord-id i
``owner_user_id`` kan ikke oprette en flade-ACK.

Migrationen henfører KUN rækker hvor ``resolve_canonical_identity`` giver præcis
ét aktivt kanonisk bruger-id. Alt andet — tomt, ``system``, ukendt, flertydigt —
står urørt: et gæt på en ejer ville være værre end en manglende ACK.

Målt 23/12-2026: 193 rækker (184 Bjørn, 5 Mikkel, 4 Michelle) af 1217.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_REPORT_DIRNAME = "chat_session_owner_migration"


def _connect() -> sqlite3.Connection:
    from core.runtime import db_core

    conn = sqlite3.connect(str(db_core.DB_PATH), timeout=0.1, isolation_level=None)
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def _report_dir() -> Path:
    from core.runtime import db_core

    return Path(db_core.DB_PATH).parent / _REPORT_DIRNAME


def classify(conn: sqlite3.Connection | None = None) -> dict[str, Any]:
    """Kandidater til migration. Rører intet; bruger kun kanonisk opslag."""
    from core.services import routine_migration

    own = conn is None
    conn = conn or _connect()
    try:
        kendte = {str(row[0]) for row in conn.execute("SELECT user_id FROM users")}
        rows = conn.execute("SELECT session_id, owner_user_id FROM chat_sessions").fetchall()
        moves: list[dict[str, str]] = []
        skips: dict[str, int] = {}
        for session_id, owner in rows:
            token = str(owner or "").strip()
            if not token:
                skips["tom"] = skips.get("tom", 0) + 1
                continue
            if token in kendte:
                skips["allerede_kanonisk"] = skips.get("allerede_kanonisk", 0) + 1
                continue
            kanonisk = routine_migration.resolve_canonical_identity(token)
            if not isinstance(kanonisk, str) or not kanonisk or kanonisk == token or kanonisk not in kendte:
                skips["kan_ikke_henfoeres"] = skips.get("kan_ikke_henfoeres", 0) + 1
                continue
            moves.append({"session_id": str(session_id), "old": token, "new": kanonisk})
        return {"total": len(rows), "moves": moves, "skips": skips}
    finally:
        if own:
            conn.close()


def _write_report(plan: dict[str, Any]) -> Path:
    folder = _report_dir()
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    token = f"{stamp}-{id(plan) & 0xFFFF:04x}"
    path = folder / f"{token}.json"
    payload = {"created_at": datetime.now(UTC).isoformat(), "moves": plan["moves"], "skips": plan["skips"]}
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def apply(conn: sqlite3.Connection | None = None) -> dict[str, Any]:
    """Anvend migrationen i ÉN transaktion. Rowcount pr. række skal være 1."""
    own = conn is None
    conn = conn or _connect()
    try:
        plan = classify(conn)
        if not plan["moves"]:
            return {"updated": 0, "report": "", "by_owner": {}, "already_applied": True}
        report = _write_report(plan)
        conn.execute("BEGIN IMMEDIATE")
        try:
            updated = 0
            for move in plan["moves"]:
                cur = conn.execute(
                    "UPDATE chat_sessions SET owner_user_id = ? WHERE session_id = ? AND owner_user_id = ?",
                    (move["new"], move["session_id"], move["old"]),
                )
                if cur.rowcount != 1:
                    raise RuntimeError(f"rowcount {cur.rowcount} for {move['session_id']}")
                updated += cur.rowcount
            if updated != len(plan["moves"]):
                raise RuntimeError(f"updated {updated} != plan {len(plan['moves'])}")
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        by_owner: dict[str, int] = {}
        for move in plan["moves"]:
            by_owner[move["new"]] = by_owner.get(move["new"], 0) + 1
        return {"updated": updated, "report": str(report), "by_owner": by_owner, "already_applied": False}
    finally:
        if own:
            conn.close()


def rollback(report_path: str, conn: sqlite3.Connection | None = None) -> dict[str, Any]:
    """Gendan de migrerede rækker fra rapporten. Kræver at de stadig bærer new."""
    payload = json.loads(Path(report_path).read_text(encoding="utf-8"))
    moves = payload.get("moves") or []
    own = conn is None
    conn = conn or _connect()
    try:
        conn.execute("BEGIN IMMEDIATE")
        try:
            restored = 0
            for move in moves:
                cur = conn.execute(
                    "UPDATE chat_sessions SET owner_user_id = ? WHERE session_id = ? AND owner_user_id = ?",
                    (move["old"], move["session_id"], move["new"]),
                )
                if cur.rowcount != 1:
                    raise RuntimeError(f"rowcount {cur.rowcount} for {move['session_id']}")
                restored += cur.rowcount
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        return {"restored": restored, "report": str(report_path)}
    finally:
        if own:
            conn.close()
