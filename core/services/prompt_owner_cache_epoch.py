"""Cross-process invalidation epoch for one owner's visible prompt caches.

The marker outlives every prompt cache TTL. A missing marker is the initial
epoch; a failed read disables cache reuse rather than guessing that epoch.
"""
from __future__ import annotations

import hashlib
import json
import time
from uuid import uuid4


_PREFIX = "prompt_owner_epoch:"
_MARKER_TTL_SECONDS = 86400.0  # Outlives prompt/frame caches and the usual cognitive TTL.


def _key(user_id: str) -> str:
    digest = hashlib.sha256(user_id.encode()).hexdigest()
    return f"{_PREFIX}{digest}"


def owner_prompt_cache_epoch(user_id: str) -> str | None:
    """Return this owner's epoch, or None when cache reuse is unsafe."""
    owner = str(user_id or "").strip()
    if not owner:
        return None
    from core.runtime.db import connect
    from core.services import shared_cache

    shared_cache._ensure_table()
    try:
        with connect() as conn:
            row = conn.execute(
                "SELECT value_json, expires_at FROM shared_cache WHERE cache_key=?",
                (_key(owner),),
            ).fetchone()
        if row is None or float(row[1]) <= time.time():
            return ""  # Before first invalidation; old entries have expired.
        epoch = json.loads(row[0])
        return epoch if isinstance(epoch, str) and epoch else None
    except Exception:
        return None  # DB uncertainty must never make an old key reusable.


def bump_owner_prompt_cache_epoch(user_id: str) -> str:
    """Invalidate one owner's prompt caches in every process; fail on DB error."""
    owner = str(user_id or "").strip()
    if not owner:
        raise ValueError("owner id required for prompt-cache invalidation")
    from core.runtime.db import connect
    from core.services import shared_cache

    shared_cache._ensure_table()
    epoch = uuid4().hex
    now = time.time()
    try:
        from core.runtime.settings import load_settings
        cognitive_ttl = float(load_settings().cognitive_state_cache_ttl)
    except Exception:
        cognitive_ttl = 600.0
    marker_ttl = max(_MARKER_TTL_SECONDS, cognitive_ttl + 60.0)
    with connect() as conn:
        conn.execute(
            "INSERT INTO shared_cache(cache_key, value_json, expires_at, created_at) "
            "VALUES (?, ?, ?, ?) ON CONFLICT(cache_key) DO UPDATE SET "
            "value_json=excluded.value_json, expires_at=excluded.expires_at, "
            "created_at=excluded.created_at",
            (_key(owner), json.dumps(epoch), now + marker_ttl, now),
        )
        conn.commit()
    return epoch
