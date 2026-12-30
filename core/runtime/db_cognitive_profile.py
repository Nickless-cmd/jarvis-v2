"""Persistence for the cognitive profile and the signals read by self-knowledge.

All legacy names remain available from db_cognitive and the db facade.
"""
from __future__ import annotations

import logging
import sqlite3

from core.runtime.db_core import connect, _now_iso


def _ensure_cognitive_personality_vector_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS cognitive_personality_vectors (
            vector_id TEXT NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            confidence_by_domain TEXT NOT NULL DEFAULT '{}',
            communication_style TEXT NOT NULL DEFAULT '{}',
            learned_preferences TEXT NOT NULL DEFAULT '[]',
            recurring_mistakes TEXT NOT NULL DEFAULT '[]',
            strengths_discovered TEXT NOT NULL DEFAULT '[]',
            current_bearing TEXT NOT NULL DEFAULT '',
            emotional_baseline TEXT NOT NULL DEFAULT '{}',
            updated_at TEXT NOT NULL,
            PRIMARY KEY (vector_id)
        )
        """
    )
    # DESC preserves the old rowid-ascending tie order for equal versions.
    # Avoid sorting the vector's large payloads just to find the newest one.
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_personality_version "
        "ON cognitive_personality_vectors(version DESC)"
    )


def upsert_cognitive_personality_vector(
    *,
    fence: "tuple[str, str, int] | None" = None,
    confidence_by_domain: str | None = None,
    communication_style: str | None = None,
    learned_preferences: str | None = None,
    recurring_mistakes: str | None = None,
    strengths_discovered: str | None = None,
    current_bearing: str | None = None,
    emotional_baseline: str | None = None,
) -> dict[str, object] | None:
    """Insert a new personality-vector version (auto-incremented from the latest).

    Et felt der IKKE sendes (None) arves fra den seneste række — ellers fra sin
    tomme default. Det er racen-værnet (1/12-2026): tre stille skrivere ændrer
    kun ét felt hver (confidence_by_domain eller emotional_baseline), men læste
    før HELE rækken og skrev alle felter tilbage fra den læsning. En pensioneret
    `recurring_mistakes`-post kunne dermed genoplives af en skriver der havde
    læst sin snapshot FØR pensionen (målt: v57727 pensionerede, v57728 2,3 s
    senere gen-emittede posten uden vector_updated-event). Nu sender de stille
    skrivere kun deres eget felt, og resten arves ATOMMISK inde i samme
    transaktion som læser den seneste række — så en forældet kopi aldrig kan
    vinde over en nyere.

    Writes a fresh versioned row and invalidates the cognitive-state cache so the
    change surfaces in the next prompt assembly. Returns {vector_id, version,
    updated_at}.
    """
    now = _now_iso()
    with connect() as conn:
        _ensure_cognitive_personality_vector_table(conn)
        if fence is not None:
            from core.runtime.db_core import fence_effect_guard
            if not fence_effect_guard(conn, *fence):
                conn.rollback()
                return None
        existing = conn.execute(
            "SELECT * FROM cognitive_personality_vectors ORDER BY version DESC LIMIT 1"
        ).fetchone()
        new_version = (int(existing["version"]) + 1) if existing else 1
        vector_id = f"pv-{new_version}"

        # Arv-semantikken er eksplicit, ikke en locals()-loop: hvert felt får
        # enten sin eksplicitte værdi, den seneste rækkes værdi, eller tom.
        conf = confidence_by_domain
        if conf is None:
            conf = str(existing["confidence_by_domain"]) if existing else "{}"
        comm = communication_style
        if comm is None:
            comm = str(existing["communication_style"]) if existing else "{}"
        lp = learned_preferences
        if lp is None:
            lp = str(existing["learned_preferences"]) if existing else "[]"
        rm = recurring_mistakes
        if rm is None:
            rm = str(existing["recurring_mistakes"]) if existing else "[]"
        sd = strengths_discovered
        if sd is None:
            sd = str(existing["strengths_discovered"]) if existing else "[]"
        cb = current_bearing
        if cb is None:
            cb = str(existing["current_bearing"]) if existing else ""
        eb = emotional_baseline
        if eb is None:
            eb = str(existing["emotional_baseline"]) if existing else "{}"

        conn.execute(
            """INSERT INTO cognitive_personality_vectors
               (vector_id, version, confidence_by_domain, communication_style,
                learned_preferences, recurring_mistakes, strengths_discovered,
                current_bearing, emotional_baseline, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (vector_id, new_version, conf, comm, lp, rm, sd, cb, eb, now),
        )
    # Event-bro (#3, 2026-06-30): personality_vector er det centrale signal for
    # Jarvis' indre tilstand. Alle opdaterere (council/emotion_repair/adjust_mood/
    # run-læring) går her igennem → invalidér cognitive_state-cachen STRAKS, så et
    # ægte indre-liv-skift afspejles i næste prompt assembly i stedet for at vente
    # på TTL/snapshot-detektion. Lazy import (undgår cirkulær) + self-safe: en
    # cache-invalidering må ALDRIG vælte en personality-write.
    try:
        from core.services.cognitive_state_assembly import invalidate_cognitive_state_cache
        invalidate_cognitive_state_cache()
    except Exception:
        logging.getLogger(__name__).debug("Profile committed, state invalidation unavailable")
    return {"vector_id": vector_id, "version": new_version, "updated_at": now}


def _personality_vector_from_row(row: sqlite3.Row) -> dict[str, object]:
    """Én row-mapper for BEGGE læsere.

    HVORFOR (23/11-2026, maalt). `list_cognitive_personality_vectors` havde sin
    egen kopi af mappingen og var drevet fra `get_latest`: den udelod
    `learned_preferences`, `recurring_mistakes` og `strengths_discovered`. En
    læser der brugte list-varianten saa en tom liste og konkluderede «alt er
    rent», mens den nyeste vektor beviseligt havde 16 poster. To kopier af samme
    mapping divergerer uden at nogen skriver det — derfor én funktion.
    """
    return {
        "vector_id": row["vector_id"],
        "version": int(row["version"]),
        "confidence_by_domain": row["confidence_by_domain"],
        "communication_style": row["communication_style"],
        "learned_preferences": row["learned_preferences"],
        "recurring_mistakes": row["recurring_mistakes"],
        "strengths_discovered": row["strengths_discovered"],
        "current_bearing": row["current_bearing"],
        "emotional_baseline": row["emotional_baseline"],
        "updated_at": row["updated_at"],
    }


def get_latest_cognitive_personality_vector() -> dict[str, object] | None:
    """Return the highest-version personality-vector row as a dict, or None if none exist."""
    with connect() as conn:
        _ensure_cognitive_personality_vector_table(conn)
        row = conn.execute(
            "SELECT * FROM cognitive_personality_vectors ORDER BY version DESC LIMIT 1"
        ).fetchone()
    if row is None:
        return None
    return _personality_vector_from_row(row)


def list_cognitive_personality_vectors(*, limit: int = 20) -> list[dict[str, object]]:
    """Return up to `limit` personality-vector rows (newest version first) as dicts."""
    with connect() as conn:
        _ensure_cognitive_personality_vector_table(conn)
        rows = conn.execute(
            "SELECT * FROM cognitive_personality_vectors ORDER BY version DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [_personality_vector_from_row(r) for r in rows]


def _ensure_cognitive_taste_profile_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS cognitive_taste_profiles (
            profile_id TEXT NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            code_taste TEXT NOT NULL DEFAULT '{}',
            design_taste TEXT NOT NULL DEFAULT '{}',
            communication_taste TEXT NOT NULL DEFAULT '{}',
            evidence_count INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (profile_id)
        )
        """
    )


def upsert_cognitive_taste_profile(
    *,
    fence: "tuple[str, str, int] | None" = None,
    code_taste: str = "{}",
    design_taste: str = "{}",
    communication_taste: str = "{}",
    evidence_count: int = 0,
) -> dict[str, object] | None:
    """Insert a new taste-profile version (auto-incremented from the latest).

    Returns {profile_id, version, updated_at}.
    """
    now = _now_iso()
    with connect() as conn:
        _ensure_cognitive_taste_profile_table(conn)
        if fence is not None:
            from core.runtime.db_core import fence_effect_guard
            if not fence_effect_guard(conn, *fence):
                conn.rollback()
                return None
        existing = conn.execute(
            "SELECT * FROM cognitive_taste_profiles ORDER BY version DESC LIMIT 1"
        ).fetchone()
        new_version = (int(existing["version"]) + 1) if existing else 1
        profile_id = f"tp-{new_version}"
        conn.execute(
            """INSERT INTO cognitive_taste_profiles
               (profile_id, version, code_taste, design_taste,
                communication_taste, evidence_count, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (profile_id, new_version, code_taste, design_taste,
             communication_taste, evidence_count, now),
        )
    return {"profile_id": profile_id, "version": new_version, "updated_at": now}


def get_latest_cognitive_taste_profile() -> dict[str, object] | None:
    """Return the highest-version taste-profile row as a dict, or None if none exist."""
    with connect() as conn:
        _ensure_cognitive_taste_profile_table(conn)
        row = conn.execute(
            "SELECT * FROM cognitive_taste_profiles ORDER BY version DESC LIMIT 1"
        ).fetchone()
    if row is None:
        return None
    return {
        "profile_id": row["profile_id"],
        "version": int(row["version"]),
        "code_taste": row["code_taste"],
        "design_taste": row["design_taste"],
        "communication_taste": row["communication_taste"],
        "evidence_count": int(row["evidence_count"]),
        "updated_at": row["updated_at"],
    }


def _ensure_cognitive_relationship_texture_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS cognitive_relationship_textures (
            texture_id TEXT NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            humor_frequency REAL NOT NULL DEFAULT 0.0,
            inside_references TEXT NOT NULL DEFAULT '[]',
            correction_patterns TEXT NOT NULL DEFAULT '[]',
            trust_trajectory TEXT NOT NULL DEFAULT '[]',
            productive_hours TEXT NOT NULL DEFAULT '{}',
            conversation_rhythm TEXT NOT NULL DEFAULT '{}',
            unspoken_rules TEXT NOT NULL DEFAULT '[]',
            updated_at TEXT NOT NULL,
            PRIMARY KEY (texture_id)
        )
        """
    )


def upsert_cognitive_relationship_texture(
    *,
    fence: "tuple[str, str, int] | None" = None,
    humor_frequency: float = 0.0,
    inside_references: str = "[]",
    correction_patterns: str = "[]",
    trust_trajectory: str = "[]",
    productive_hours: str = "{}",
    conversation_rhythm: str = "{}",
    unspoken_rules: str = "[]",
) -> dict[str, object] | None:
    """Insert a new relationship-texture version (auto-incremented from the latest).

    Returns {texture_id, version, updated_at}.
    """
    now = _now_iso()
    with connect() as conn:
        _ensure_cognitive_relationship_texture_table(conn)
        if fence is not None:
            from core.runtime.db_core import fence_effect_guard
            if not fence_effect_guard(conn, *fence):
                conn.rollback()
                return None
        existing = conn.execute(
            "SELECT * FROM cognitive_relationship_textures ORDER BY version DESC LIMIT 1"
        ).fetchone()
        new_version = (int(existing["version"]) + 1) if existing else 1
        texture_id = f"rt-{new_version}"
        conn.execute(
            """INSERT INTO cognitive_relationship_textures
               (texture_id, version, humor_frequency, inside_references,
                correction_patterns, trust_trajectory, productive_hours,
                conversation_rhythm, unspoken_rules, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (texture_id, new_version, humor_frequency, inside_references,
             correction_patterns, trust_trajectory, productive_hours,
             conversation_rhythm, unspoken_rules, now),
        )
    return {"texture_id": texture_id, "version": new_version, "updated_at": now}


def get_latest_cognitive_relationship_texture() -> dict[str, object] | None:
    """Return the highest-version relationship-texture row as a dict, or None if none exist."""
    with connect() as conn:
        _ensure_cognitive_relationship_texture_table(conn)
        row = conn.execute(
            "SELECT * FROM cognitive_relationship_textures ORDER BY version DESC LIMIT 1"
        ).fetchone()
    if row is None:
        return None
    return {
        "texture_id": row["texture_id"],
        "version": int(row["version"]),
        "humor_frequency": float(row["humor_frequency"]),
        "inside_references": row["inside_references"],
        "correction_patterns": row["correction_patterns"],
        "trust_trajectory": row["trust_trajectory"],
        "productive_hours": row["productive_hours"],
        "conversation_rhythm": row["conversation_rhythm"],
        "unspoken_rules": row["unspoken_rules"],
        "updated_at": row["updated_at"],
    }


def _ensure_cognitive_compass_state_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS cognitive_compass_states (
            compass_id TEXT NOT NULL,
            bearing TEXT NOT NULL DEFAULT '',
            rationale TEXT NOT NULL DEFAULT '',
            open_loop_count INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (compass_id)
        )
        """
    )


def upsert_cognitive_compass_state(
    *,
    bearing: str,
    rationale: str = "",
    open_loop_count: int = 0,
) -> dict[str, object]:
    """Upsert the singleton compass state ('compass-current', INSERT OR REPLACE).

    Returns {compass_id, bearing, updated_at}.
    """
    now = _now_iso()
    compass_id = "compass-current"
    with connect() as conn:
        _ensure_cognitive_compass_state_table(conn)
        conn.execute(
            """INSERT OR REPLACE INTO cognitive_compass_states
               (compass_id, bearing, rationale, open_loop_count, updated_at)
               VALUES (?, ?, ?, ?, ?)""",
            (compass_id, bearing, rationale, open_loop_count, now),
        )
    return {"compass_id": compass_id, "bearing": bearing, "updated_at": now}


def get_latest_cognitive_compass_state() -> dict[str, object] | None:
    """Return the most recently updated compass-state row as a dict, or None if none exist."""
    with connect() as conn:
        _ensure_cognitive_compass_state_table(conn)
        row = conn.execute(
            "SELECT * FROM cognitive_compass_states ORDER BY updated_at DESC LIMIT 1"
        ).fetchone()
    if row is None:
        return None
    return {
        "compass_id": row["compass_id"],
        "bearing": row["bearing"],
        "rationale": row["rationale"],
        "open_loop_count": int(row["open_loop_count"]),
        "updated_at": row["updated_at"],
    }


def _ensure_cognitive_rhythm_state_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS cognitive_rhythm_states (
            rhythm_id TEXT NOT NULL,
            phase TEXT NOT NULL DEFAULT 'unknown',
            energy TEXT NOT NULL DEFAULT 'medium',
            social TEXT NOT NULL DEFAULT 'medium',
            recovery_needed INTEGER NOT NULL DEFAULT 0,
            focus_protection INTEGER NOT NULL DEFAULT 0,
            initiative_multiplier REAL NOT NULL DEFAULT 1.0,
            confidence_threshold_delta REAL NOT NULL DEFAULT 0.0,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (rhythm_id)
        )
        """
    )


def upsert_cognitive_rhythm_state(
    *,
    phase: str,
    energy: str = "medium",
    social: str = "medium",
    recovery_needed: bool = False,
    focus_protection: bool = False,
    initiative_multiplier: float = 1.0,
    confidence_threshold_delta: float = 0.0,
) -> dict[str, object]:
    """Upsert the singleton rhythm state ('rhythm-current', INSERT OR REPLACE).

    Booleans (recovery_needed, focus_protection) are stored as ints. Returns
    {rhythm_id, phase, energy, updated_at}.
    """
    now = _now_iso()
    rhythm_id = "rhythm-current"
    with connect() as conn:
        _ensure_cognitive_rhythm_state_table(conn)
        conn.execute(
            """INSERT OR REPLACE INTO cognitive_rhythm_states
               (rhythm_id, phase, energy, social, recovery_needed, focus_protection,
                initiative_multiplier, confidence_threshold_delta, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (rhythm_id, phase, energy, social, int(recovery_needed),
             int(focus_protection), initiative_multiplier,
             confidence_threshold_delta, now),
        )
    return {"rhythm_id": rhythm_id, "phase": phase, "energy": energy, "updated_at": now}


def get_latest_cognitive_rhythm_state() -> dict[str, object] | None:
    """Return the most recently updated rhythm-state row as a dict, or None if none exist."""
    with connect() as conn:
        _ensure_cognitive_rhythm_state_table(conn)
        row = conn.execute(
            "SELECT * FROM cognitive_rhythm_states ORDER BY updated_at DESC LIMIT 1"
        ).fetchone()
    if row is None:
        return None
    return {
        "rhythm_id": row["rhythm_id"],
        "phase": row["phase"],
        "energy": row["energy"],
        "social": row["social"],
        "recovery_needed": bool(row["recovery_needed"]),
        "focus_protection": bool(row["focus_protection"]),
        "initiative_multiplier": float(row["initiative_multiplier"]),
        "confidence_threshold_delta": float(row["confidence_threshold_delta"]),
        "updated_at": row["updated_at"],
    }


def _ensure_cognitive_user_emotional_states_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS cognitive_user_emotional_states (
            state_id TEXT NOT NULL,
            detected_mood TEXT NOT NULL DEFAULT 'neutral',
            confidence REAL NOT NULL DEFAULT 0.5,
            evidence TEXT NOT NULL DEFAULT '',
            user_message_preview TEXT NOT NULL DEFAULT '',
            response_adjustment TEXT NOT NULL DEFAULT '',
            run_id TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            PRIMARY KEY (state_id)
        )
        """
    )
    # A reverse scan gives the prompt both created_at DESC and rowid DESC.
    # Unscoped readers below retain their old rowid-ascending tie order.
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_mood_created "
        "ON cognitive_user_emotional_states(created_at)"
    )


def insert_cognitive_user_emotional_state(
    *,
    state_id: str,
    detected_mood: str,
    confidence: float = 0.5,
    evidence: str = "",
    user_message_preview: str = "",
    response_adjustment: str = "",
    run_id: str = "",
) -> dict[str, object]:
    """Insert or replace a user-emotional-state row keyed by state_id (INSERT OR REPLACE).

    user_message_preview is truncated to 200 chars. Returns {state_id,
    detected_mood, created_at}.
    """
    now = _now_iso()
    with connect() as conn:
        _ensure_cognitive_user_emotional_states_table(conn)
        conn.execute(
            """INSERT OR REPLACE INTO cognitive_user_emotional_states
               (state_id, detected_mood, confidence, evidence,
                user_message_preview, response_adjustment, run_id, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (state_id, detected_mood, confidence, evidence,
             user_message_preview[:200], response_adjustment, run_id, now),
        )
    return {"state_id": state_id, "detected_mood": detected_mood, "created_at": now}


def get_latest_cognitive_user_emotional_state() -> dict[str, object] | None:
    """Return the most recently created user-emotional-state row as a dict, or None if none exist."""
    with connect() as conn:
        _ensure_cognitive_user_emotional_states_table(conn)
        row = conn.execute(
            "SELECT * FROM cognitive_user_emotional_states ORDER BY created_at DESC, rowid ASC LIMIT 1"
        ).fetchone()
    if row is None:
        return None
    return {
        "state_id": row["state_id"],
        "detected_mood": row["detected_mood"],
        "confidence": float(row["confidence"]),
        "evidence": row["evidence"],
        "user_message_preview": row["user_message_preview"],
        "response_adjustment": row["response_adjustment"],
        "run_id": row["run_id"],
        "created_at": row["created_at"],
    }


def list_cognitive_user_emotional_states(*, limit: int = 20) -> list[dict[str, object]]:
    """Return up to `limit` user-emotional-state rows (newest first) as dicts."""
    with connect() as conn:
        _ensure_cognitive_user_emotional_states_table(conn)
        rows = conn.execute(
            "SELECT * FROM cognitive_user_emotional_states ORDER BY created_at DESC, rowid ASC LIMIT ?",
            (limit,),
        ).fetchall()
    return [
        {
            "state_id": r["state_id"],
            "detected_mood": r["detected_mood"],
            "confidence": float(r["confidence"]),
            "evidence": r["evidence"],
            "response_adjustment": r["response_adjustment"],
            "created_at": r["created_at"],
        }
        for r in rows
    ]


def _ensure_cognitive_narrative_identities_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS cognitive_narrative_identities (
            identity_id TEXT NOT NULL,
            narrative TEXT NOT NULL DEFAULT '',
            key_changes TEXT NOT NULL DEFAULT '[]',
            personality_version INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            PRIMARY KEY (identity_id)
        )
        """
    )


def insert_cognitive_narrative_identity(
    *, identity_id: str, narrative: str, key_changes: str = "[]",
    personality_version: int = 0,
) -> dict[str, object]:
    """Insert or replace a narrative-identity keyed by identity_id (INSERT OR REPLACE).

    narrative is truncated to 600 chars. Returns {identity_id, created_at}.
    """
    now = _now_iso()
    with connect() as conn:
        _ensure_cognitive_narrative_identities_table(conn)
        conn.execute(
            """INSERT OR REPLACE INTO cognitive_narrative_identities
               (identity_id, narrative, key_changes, personality_version, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (identity_id, narrative[:600], key_changes, personality_version, now),
        )
    return {"identity_id": identity_id, "created_at": now}


def get_latest_cognitive_narrative_identity() -> dict[str, object] | None:
    """Return the most recently created narrative-identity row as a dict, or None if none exist."""
    with connect() as conn:
        _ensure_cognitive_narrative_identities_table(conn)
        row = conn.execute(
            "SELECT * FROM cognitive_narrative_identities ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
    if row is None:
        return None
    return {
        "identity_id": row["identity_id"], "narrative": row["narrative"],
        "key_changes": row["key_changes"],
        "personality_version": int(row["personality_version"]),
        "created_at": row["created_at"],
    }


def list_cognitive_narrative_identities(*, limit: int = 10) -> list[dict[str, object]]:
    """Return up to `limit` narrative-identity rows (newest first) as dicts."""
    with connect() as conn:
        _ensure_cognitive_narrative_identities_table(conn)
        rows = conn.execute(
            "SELECT * FROM cognitive_narrative_identities ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [{"identity_id": r["identity_id"], "narrative": r["narrative"],
             "personality_version": int(r["personality_version"]),
             "created_at": r["created_at"]} for r in rows]
