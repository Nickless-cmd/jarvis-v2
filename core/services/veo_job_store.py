"""Persistent SQLite job-store for asynkrone Veo-videojobs.

Sikrer genoptagelse efter genstart, idempotens pr. ``idempotency_key``,
bounded retries og fuld lineage mellem job, budget-reservation og artifact.
"""
from __future__ import annotations

from datetime import UTC, datetime
import json
import sqlite3
from typing import Any

from core.runtime.db import connect

TERMINAL_JOB_STATUSES: frozenset[str] = frozenset({
    "completed",
    "failed",
    "cancelled",
})

RESUMABLE_JOB_STATUSES: frozenset[str] = frozenset({
    "submitted",
    "running",
    "downloading",
})

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS veo_video_jobs (
    job_id TEXT PRIMARY KEY,
    idempotency_key TEXT UNIQUE,
    reservation_id TEXT NOT NULL DEFAULT '',
    operation_name TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL,
    prompt TEXT NOT NULL,
    reference_image_path TEXT NOT NULL DEFAULT '',
    provider TEXT NOT NULL DEFAULT 'gemini',
    model TEXT NOT NULL,
    duration_seconds INTEGER NOT NULL,
    aspect_ratio TEXT NOT NULL DEFAULT '16:9',
    resolution TEXT NOT NULL DEFAULT '720p',
    generate_audio INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL,
    retry_count INTEGER NOT NULL DEFAULT 0,
    max_retries INTEGER NOT NULL DEFAULT 2,
    funding_source TEXT NOT NULL DEFAULT 'earmarked_budget',
    estimated_max_usd REAL,
    actual_cost_usd REAL,
    artifact_path TEXT NOT NULL DEFAULT '',
    attachment_id TEXT NOT NULL DEFAULT '',
    sha256 TEXT NOT NULL DEFAULT '',
    bytes INTEGER NOT NULL DEFAULT 0,
    mime_type TEXT NOT NULL DEFAULT 'video/mp4',
    error_message TEXT NOT NULL DEFAULT '',
    provider_payload_json TEXT NOT NULL DEFAULT '{}',
    session_id TEXT NOT NULL DEFAULT '',
    run_id TEXT NOT NULL DEFAULT '',
    user_id TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    completed_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_veo_jobs_status ON veo_video_jobs(status);
CREATE INDEX IF NOT EXISTS idx_veo_jobs_created ON veo_video_jobs(created_at DESC);
"""


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _ensure_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(_SCHEMA_SQL)


def _row_to_job(row: sqlite3.Row) -> dict[str, Any]:
    try:
        payload = json.loads(str(row["provider_payload_json"] or "{}"))
    except Exception:
        payload = {}
    return {
        "job_id": str(row["job_id"]),
        "idempotency_key": str(row["idempotency_key"] or ""),
        "reservation_id": str(row["reservation_id"] or ""),
        "operation_name": str(row["operation_name"] or ""),
        "kind": str(row["kind"]),
        "prompt": str(row["prompt"]),
        "reference_image_path": str(row["reference_image_path"] or ""),
        "provider": str(row["provider"] or "gemini"),
        "model": str(row["model"]),
        "duration_seconds": int(row["duration_seconds"]),
        "aspect_ratio": str(row["aspect_ratio"] or "16:9"),
        "resolution": str(row["resolution"] or "720p"),
        "generate_audio": bool(row["generate_audio"]),
        "status": str(row["status"]),
        "retry_count": int(row["retry_count"] or 0),
        "max_retries": int(row["max_retries"] or 2),
        "funding_source": str(row["funding_source"] or "earmarked_budget"),
        "estimated_max_usd": (
            float(row["estimated_max_usd"]) if row["estimated_max_usd"] is not None else None
        ),
        "actual_cost_usd": (
            float(row["actual_cost_usd"]) if row["actual_cost_usd"] is not None else None
        ),
        "artifact_path": str(row["artifact_path"] or ""),
        "attachment_id": str(row["attachment_id"] or ""),
        "sha256": str(row["sha256"] or ""),
        "bytes": int(row["bytes"] or 0),
        "mime_type": str(row["mime_type"] or "video/mp4"),
        "error_message": str(row["error_message"] or ""),
        "provider_payload": payload,
        "session_id": str(row["session_id"] or ""),
        "run_id": str(row["run_id"] or ""),
        "user_id": str(row["user_id"] or ""),
        "created_at": str(row["created_at"]),
        "updated_at": str(row["updated_at"]),
        "completed_at": str(row["completed_at"]) if row["completed_at"] else None,
    }


def create_job(
    *,
    job_id: str,
    idempotency_key: str,
    reservation_id: str,
    kind: str,
    prompt: str,
    model: str,
    duration_seconds: int,
    aspect_ratio: str,
    resolution: str,
    generate_audio: bool,
    status: str = "reserved",
    max_retries: int = 2,
    funding_source: str = "earmarked_budget",
    estimated_max_usd: float | None = None,
    reference_image_path: str = "",
    provider: str = "gemini",
    session_id: str = "",
    run_id: str = "",
    user_id: str = "",
) -> dict[str, Any]:
    now = _now_iso()
    with connect() as conn:
        _ensure_schema(conn)
        existing = conn.execute(
            "SELECT * FROM veo_video_jobs WHERE idempotency_key = ?",
            (str(idempotency_key),),
        ).fetchone()
        if existing is not None:
            return _row_to_job(existing)
        conn.execute(
            """
            INSERT INTO veo_video_jobs (
                job_id, idempotency_key, reservation_id, operation_name, kind,
                prompt, reference_image_path, provider, model, duration_seconds,
                aspect_ratio, resolution, generate_audio, status, retry_count,
                max_retries, funding_source, estimated_max_usd, actual_cost_usd,
                artifact_path, attachment_id, sha256, bytes, mime_type,
                error_message, provider_payload_json, session_id, run_id, user_id,
                created_at, updated_at, completed_at
            )
            VALUES (?, ?, ?, '', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, NULL, '', '', '', 0, 'video/mp4', '', '{}', ?, ?, ?, ?, ?, NULL)
            """,
            (
                str(job_id),
                str(idempotency_key),
                str(reservation_id),
                str(kind),
                str(prompt),
                str(reference_image_path or ""),
                str(provider or "gemini"),
                str(model),
                int(duration_seconds),
                str(aspect_ratio or "16:9"),
                str(resolution or "720p"),
                1 if generate_audio else 0,
                str(status),
                int(max_retries),
                str(funding_source),
                float(estimated_max_usd) if estimated_max_usd is not None else None,
                str(session_id or ""),
                str(run_id or ""),
                str(user_id or ""),
                now,
                now,
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM veo_video_jobs WHERE job_id = ?", (str(job_id),)
        ).fetchone()
    return _row_to_job(row)


def get_job(job_id: str) -> dict[str, Any] | None:
    with connect() as conn:
        _ensure_schema(conn)
        row = conn.execute(
            "SELECT * FROM veo_video_jobs WHERE job_id = ?", (str(job_id),)
        ).fetchone()
    return _row_to_job(row) if row is not None else None


def get_job_by_idempotency_key(idempotency_key: str) -> dict[str, Any] | None:
    with connect() as conn:
        _ensure_schema(conn)
        row = conn.execute(
            "SELECT * FROM veo_video_jobs WHERE idempotency_key = ?",
            (str(idempotency_key),),
        ).fetchone()
    return _row_to_job(row) if row is not None else None


def update_job(
    job_id: str,
    *,
    status: str | None = None,
    operation_name: str | None = None,
    retry_count: int | None = None,
    actual_cost_usd: float | None = None,
    artifact_path: str | None = None,
    attachment_id: str | None = None,
    sha256: str | None = None,
    bytes_size: int | None = None,
    mime_type: str | None = None,
    error_message: str | None = None,
    provider_payload: dict[str, Any] | None = None,
    mark_completed: bool = False,
) -> dict[str, Any] | None:
    now = _now_iso()
    sets: list[str] = ["updated_at = ?"]
    vals: list[Any] = [now]

    if status is not None:
        sets.append("status = ?")
        vals.append(str(status))
    if operation_name is not None:
        sets.append("operation_name = ?")
        vals.append(str(operation_name))
    if retry_count is not None:
        sets.append("retry_count = ?")
        vals.append(int(retry_count))
    if actual_cost_usd is not None:
        sets.append("actual_cost_usd = ?")
        vals.append(float(actual_cost_usd))
    if artifact_path is not None:
        sets.append("artifact_path = ?")
        vals.append(str(artifact_path))
    if attachment_id is not None:
        sets.append("attachment_id = ?")
        vals.append(str(attachment_id))
    if sha256 is not None:
        sets.append("sha256 = ?")
        vals.append(str(sha256))
    if bytes_size is not None:
        sets.append("bytes = ?")
        vals.append(int(bytes_size))
    if mime_type is not None:
        sets.append("mime_type = ?")
        vals.append(str(mime_type))
    if error_message is not None:
        sets.append("error_message = ?")
        vals.append(str(error_message))
    if provider_payload is not None:
        sets.append("provider_payload_json = ?")
        vals.append(json.dumps(provider_payload, ensure_ascii=False))
    if mark_completed:
        sets.append("completed_at = ?")
        vals.append(now)

    vals.append(str(job_id))
    with connect() as conn:
        _ensure_schema(conn)
        conn.execute(
            f"UPDATE veo_video_jobs SET {', '.join(sets)} WHERE job_id = ?",
            vals,
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM veo_video_jobs WHERE job_id = ?", (str(job_id),)
        ).fetchone()
    return _row_to_job(row) if row is not None else None


def list_jobs(*, limit: int = 25, status: str | None = None) -> list[dict[str, Any]]:
    with connect() as conn:
        _ensure_schema(conn)
        if status:
            rows = conn.execute(
                """
                SELECT * FROM veo_video_jobs
                WHERE status = ?
                ORDER BY created_at DESC, rowid DESC
                LIMIT ?
                """,
                (str(status), max(1, min(int(limit), 200))),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM veo_video_jobs
                ORDER BY created_at DESC, rowid DESC
                LIMIT ?
                """,
                (max(1, min(int(limit), 200)),),
            ).fetchall()
    return [_row_to_job(r) for r in rows]


def list_resumable_jobs(*, limit: int = 50) -> list[dict[str, Any]]:
    """Alle ikke-terminale jobs med et persisteret ``operation_name`` klar til genoptagelse."""
    placeholders = ",".join("?" for _ in RESUMABLE_JOB_STATUSES)
    with connect() as conn:
        _ensure_schema(conn)
        rows = conn.execute(
            f"""
            SELECT * FROM veo_video_jobs
            WHERE status IN ({placeholders}) AND operation_name != ''
            ORDER BY created_at ASC
            LIMIT ?
            """,
            (*sorted(RESUMABLE_JOB_STATUSES), max(1, min(int(limit), 200))),
        ).fetchall()
    return [_row_to_job(r) for r in rows]
