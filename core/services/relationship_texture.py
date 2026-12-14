"""Relationship Texture — tracks the quality of the relationship over time.

Not just facts about the user, but HOW interactions flow:
humor, corrections, trust trajectory, inside references, unspoken rules.
"""

from __future__ import annotations

import json
import logging
import threading
from datetime import UTC, datetime

from core.eventbus.bus import event_bus
from core.runtime.db import (
    get_latest_cognitive_relationship_texture,
    upsert_cognitive_relationship_texture,
)

logger = logging.getLogger(__name__)

_CORRECTION_MARKERS = [
    "nej", "forkert", "ikke det", "det er stadig", "hold nu",
    "det virker ikke", "prøv igen", "forkert fil", "glem det",
    "det er ikke", "du har misforstået",
]

_HUMOR_MARKERS = [
    # Originale
    "haha", "lol", "😂", "😄", "sjovt", "godt fundet", "den var god", "humor",
    # Bredere detection
    ":)", ":-)", ";)", "ha ha", "hihi", "hehe", "morsomt", "ironisk",
    "absurd", "klovn", "fjollet", "skørt", "kreativ", "hold da op",
    "du milde", "nårh", "haha ja", "😅", "😆", "🤣", "😉", "😏",
    "experiment-hatten", "tænke ud af boksen", "ud af boksen",
    "wow", "fedt fundet", "smart",
]

_TRUST_POSITIVE = [
    "perfekt", "godt arbejde", "præcis", "fedt", "flot",
    "tak", "ja forsæt", "godkendt",
]


def update_relationship_from_run(
    *,
    fence: "tuple[str, str, int] | None" = None,
    run_id: str,
    user_message: str,
    assistant_response: str,
    outcome_status: str,
    turn_count: int = 1,
) -> dict[str, object] | None:
    """Analyze a run and update relationship texture."""
    current = get_latest_cognitive_relationship_texture()
    msg_lower = user_message.lower()

    # Parse current state
    humor_freq = float(current.get("humor_frequency", 0.0)) if current else 0.0
    inside_refs = _safe_json_list(current.get("inside_references") if current else None)
    corrections = _safe_json_list(current.get("correction_patterns") if current else None)
    trust_traj = _safe_json_list(current.get("trust_trajectory") if current else None)
    productive = _safe_json_dict(current.get("productive_hours") if current else None)
    conv_rhythm = _safe_json_dict(current.get("conversation_rhythm") if current else None)
    unspoken = _safe_json_list(current.get("unspoken_rules") if current else None)

    changed = False

    # Detect corrections
    is_correction = any(marker in msg_lower for marker in _CORRECTION_MARKERS)
    if is_correction:
        # Extract what they corrected (first 60 chars of their message)
        correction_note = user_message[:60].strip()
        if correction_note and correction_note not in corrections:
            corrections.append(correction_note)
            corrections = corrections[-15:]  # cap at 15
        changed = True

    # Detect humor
    has_humor = any(marker in msg_lower for marker in _HUMOR_MARKERS)
    if has_humor:
        humor_freq = min(1.0, humor_freq + 0.02)
        changed = True
    else:
        humor_freq = max(0.0, humor_freq - 0.005)  # slow decay

    # Trust trajectory
    trust_delta = 0.0
    if is_correction:
        trust_delta = -0.02
    elif any(marker in msg_lower for marker in _TRUST_POSITIVE):
        trust_delta = 0.01
    elif outcome_status in ("completed", "success"):
        trust_delta = 0.005

    if trust_delta != 0.0:
        current_trust = trust_traj[-1] if trust_traj else 0.5
        new_trust = max(0.0, min(1.0, current_trust + trust_delta))
        trust_traj.append(round(new_trust, 3))
        trust_traj = trust_traj[-50:]  # keep last 50
        changed = True

    # Productive hours tracking
    hour = datetime.now(UTC).hour
    hour_key = str(hour)
    productive[hour_key] = productive.get(hour_key, 0) + 1
    changed = True

    # Inside references — detect distinctive phrases
    _COMMON_WORDS = {
        "ikke", "også", "stadig", "andre", "noget", "meget", "altid",
        "bare", "lidt", "kunne", "skulle", "ville", "have", "været",
    }
    # Bigrams (two-word phrases that are distinctive)
    words = msg_lower.split()
    for i in range(len(words) - 1):
        phrase = f"{words[i]} {words[i+1]}".strip(".,:;!?")
        if len(phrase) < 7:
            continue
        if any(w in _COMMON_WORDS for w in phrase.split()):
            continue
        # Add to inside_refs if not already there
        if phrase not in inside_refs and len(inside_refs) < 30:
            inside_refs.append(phrase)
            changed = True
    # Distinctive single words (longer than 7 chars, not common)
    for word in words:
        word = word.strip(".,:;!?")
        if len(word) >= 7 and word not in _COMMON_WORDS and word not in inside_refs:
            if len(inside_refs) < 30:
                inside_refs.append(word)
                changed = True

    # Conversation rhythm
    if turn_count > 0:
        avg_turns = float(conv_rhythm.get("avg_turns", 0))
        count = int(conv_rhythm.get("session_count", 0))
        new_count = count + 1
        new_avg = ((avg_turns * count) + turn_count) / new_count
        conv_rhythm["avg_turns"] = round(new_avg, 1)
        conv_rhythm["session_count"] = new_count
        changed = True

    if not changed:
        return None

    result = upsert_cognitive_relationship_texture(
        fence=fence,
        humor_frequency=humor_freq,
        inside_references=json.dumps(inside_refs, ensure_ascii=False),
        correction_patterns=json.dumps(corrections, ensure_ascii=False),
        trust_trajectory=json.dumps(trust_traj, ensure_ascii=False),
        productive_hours=json.dumps(productive, ensure_ascii=False),
        conversation_rhythm=json.dumps(conv_rhythm, ensure_ascii=False),
        unspoken_rules=json.dumps(unspoken, ensure_ascii=False),
    )

    event_bus.publish(
        "cognitive_relationship.texture_updated",
        {"run_id": run_id, "trust_delta": trust_delta, "was_correction": is_correction},
    )
    return result


def update_relationship_async(**kwargs) -> threading.Thread:
    """Start opdateringen i en tråd og returnér tråden.

    Tråden returneres (7/12-2026, GPT-review) så kalderen kan vente på
    EFFEKTEN i stedet for på trådstarten; ``fejl`` bæres af tråden via
    :func:`_safe`. Kaldere der ignorerer returværdien er upåvirkede.
    """
    thread = threading.Thread(
        target=lambda: _safe(update_relationship_from_run, **kwargs),
        daemon=True,
    )
    thread.start()
    return thread


def track_pushback_outcome(
    *, jarvis_disagreed: bool, user_was_right: bool, topic: str = "",
) -> None:
    """Track when Jarvis disagrees — and who was right."""
    if not jarvis_disagreed:
        return
    try:
        from core.runtime.db import insert_cognitive_conflict_memory
        from uuid import uuid4
        insert_cognitive_conflict_memory(
            conflict_id=f"conf-{uuid4().hex[:8]}",
            topic=topic[:200],
            jarvis_position="disagreed",
            user_position="insisted",
            resolution="user_correct" if user_was_right else "jarvis_correct",
            lesson=(
                "Brugeren havde ret — kalibrér ned" if user_was_right
                else "Jarvis havde ret — styrk rygrad"
            ),
        )
    except Exception:
        pass


def derive_appropriate_autonomy_level() -> str:
    """Derive autonomy level from trust trajectory."""
    current = get_latest_cognitive_relationship_texture()
    if not current:
        return "bounded"
    trust_traj = _safe_json_list(current.get("trust_trajectory"))
    if not trust_traj:
        return "bounded"
    latest_trust = trust_traj[-1]
    corrections = _safe_json_list(current.get("correction_patterns"))
    if latest_trust > 0.8 and len(corrections) < 3:
        return "proactive"
    if latest_trust > 0.6:
        return "balanced"
    if latest_trust < 0.4 or len(corrections) > 8:
        return "cautious"
    return "bounded"


def build_relationship_texture_surface() -> dict[str, object]:
    current = get_latest_cognitive_relationship_texture()
    if not current:
        return {"active": False, "current": None, "summary": "No relationship data yet"}
    trust_traj = _safe_json_list(current.get("trust_trajectory"))
    latest_trust = trust_traj[-1] if trust_traj else 0.5
    corrections = _safe_json_list(current.get("correction_patterns"))
    return {
        "active": True,
        "current": current,
        "summary": (
            f"v{current.get('version', 0)}, trust={latest_trust:.2f}, "
            f"{len(corrections)} corrections tracked"
        ),
    }


def _safe(fn, **kwargs):
    try:
        fn(**kwargs)
    except Exception as exc:
        # Fejlen haenges paa traaden, saa kalderen kan afgoere om EFFEKTEN
        # landede. En tavs debug-linje gjorde en fejlende producent til en
        # «faerdig» post-run-stage (GPT-review 7/12-2026).
        threading.current_thread().fejl = exc
        logger.warning("relationship_texture: async opdatering fejlede", exc_info=True)


def _safe_json_list(value) -> list:
    if isinstance(value, list):
        return list(value)
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            if isinstance(parsed, list):
                return parsed
        except Exception:
            pass
    return []


def _safe_json_dict(value) -> dict:
    if isinstance(value, dict):
        return dict(value)
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass
    return {}
