"""Bounded terminal surface frames stored in the existing run journal."""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def record_frame(
    identity: str,
    *,
    replay_run_id: str,
    session_id: str,
    frame_index: int,
    frame: str,
    terminal: bool = False,
    release_complete: bool = False,
) -> bool:
    """Persist one release/terminal frame; false means no durable success."""
    rid = str(replay_run_id or "").strip()
    sid = str(session_id or "").strip()
    if (
        not identity
        or not rid
        or not sid
        or type(frame_index) is not int
        or frame_index < 0
        or not isinstance(frame, str)
        or not 0 < len(frame) <= 16_000
        or type(terminal) is not bool
    ):
        return False

    from core.services import in_flight_runs as journal

    def change(records):
        key = journal._record_key(records, identity)
        if key is None:
            return False
        rec = records[key]
        if str(rec.get("session_id") or "") != sid:
            return False
        replay = rec.get("stream_replay")
        if (
            terminal and isinstance(replay, dict) and replay.get("terminal") is True
            and replay.get("run_id") == rid and replay.get("session_id") == sid
            and (replay.get("frames") or [[None, None]])[-1][1] == frame
        ):
            return True  # samme terminal er allerede committet
        if replay is None:
            if terminal:
                return False
            replay = {
                "run_id": rid,
                "session_id": sid,
                "frames": [],
                "terminal": False,
            }
            rec["stream_replay"] = replay
        if (
            not isinstance(replay, dict)
            or replay.get("run_id") != rid
            or replay.get("session_id") != sid
            or replay.get("terminal") is True
        ):
            return False
        frames = replay.get("frames")
        if not isinstance(frames, list) or len(frames) >= 34:
            return False
        if frames:
            try:
                if frame_index <= int(frames[-1][0]):
                    return False
            except (TypeError, ValueError, IndexError):  # korrupt replay afvises, intet skrives
                return False
        frames.append([frame_index, frame])
        if release_complete or terminal:
            replay.pop("release_missing", None)
        replay["terminal"] = terminal
        if terminal:
            # Samme mutation: en udskudt «completed» frigives kun sammen med
            # den gemte terminal.
            journal._promote_pending_completion(records, key)
        return True

    return bool(journal._mutate(change))


def mark_release_missing(identity: str, *, replay_run_id: str, session_id: str) -> bool:
    """Varig markør: et release mangler, så opgaven må ikke blive «completed»."""
    from core.services import in_flight_runs as journal

    def change(records):
        key = journal._record_key(records, identity)
        if key is None or str(records[key].get("session_id") or "") != session_id:
            return False
        flag_release_missing(records[key], replay_run_id, session_id)
        return True

    return bool(journal._mutate(change))


def flag_release_missing(rec: dict, replay_run_id: str, session_id: str) -> None:
    """Sæt markøren på en post (inde i journalens ``_mutate``)."""
    replay = rec.get("stream_replay")
    if not isinstance(replay, dict):
        replay = rec["stream_replay"] = {
            "run_id": replay_run_id, "session_id": session_id,
            "frames": [], "terminal": False,
        }
    if replay.get("terminal") is not True:
        replay["release_missing"] = True


def commit_orphaned_terminals() -> int:
    """Genstarts-retry: færdige runs hvis producent døde før terminalen blev gemt.

    Rører kun poster med ``completion_pending`` (producenten HAR afregnet
    succes) og en beviseligt død ejer; levende producenter retryer selv.
    """
    from core.services import in_flight_runs as journal
    from core.services.run_event_log import SYNTHETIC_MESSAGE_STOP

    committed = 0
    for key, rec in journal._load().items():
        replay = rec.get("stream_replay")
        if not rec.get("completion_pending") or not journal._replay_uncommitted(rec):
            continue
        if journal.owner_still_alive(str(rec.get("owner_proc") or "")) is not False:
            continue
        frames = replay.get("frames")
        if not frames or replay.get("release_missing"):
            continue  # releaset gik tabt med processen: aldrig succes
        try:
            committed += bool(record_frame(
                key,
                replay_run_id=str(replay.get("run_id") or ""),
                session_id=str(replay.get("session_id") or ""),
                frame_index=int(frames[-1][0]) + 1,
                frame=SYNTHETIC_MESSAGE_STOP,
                terminal=True,
            ))
        except Exception:
            logger.warning("replay: terminal retry failed for %s", key, exc_info=True)
    return committed


def load(replay_run_id: str) -> dict[str, Any] | None:
    """Load a complete terminal replay, or ``None`` for partial/invalid state."""
    rid = str(replay_run_id or "").strip()
    if not rid:
        return None
    from core.services import in_flight_runs as journal

    for rec in journal._load().values():
        replay = rec.get("stream_replay")
        if (
            not isinstance(replay, dict)
            or replay.get("run_id") != rid
            or replay.get("terminal") is not True
        ):
            continue
        sid = replay.get("session_id")
        raw_frames = replay.get("frames")
        if (
            not isinstance(sid, str)
            or not sid
            or not isinstance(raw_frames, list)
            or len(raw_frames) < 2
        ):
            return None
        frames: list[tuple[int, str]] = []
        previous = -1
        for item in raw_frames:
            if (
                not isinstance(item, list)
                or len(item) != 2
                or type(item[0]) is not int
                or item[0] <= previous
                or not isinstance(item[1], str)
                or not 0 < len(item[1]) <= 16_000
            ):
                return None
            previous = item[0]
            frames.append((item[0], item[1]))
        if "message_stop" not in frames[-1][1]:
            return None
        return {"run_id": rid, "session_id": sid, "frames": frames}
    return None
