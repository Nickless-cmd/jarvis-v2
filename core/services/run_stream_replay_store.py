"""Bounded terminal surface frames stored in the existing run journal."""
from __future__ import annotations

from typing import Any


def record_frame(
    identity: str,
    *,
    replay_run_id: str,
    session_id: str,
    frame_index: int,
    frame: str,
    terminal: bool = False,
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
            except (TypeError, ValueError, IndexError):
                return False
        frames.append([frame_index, frame])
        replay["terminal"] = terminal
        return True

    return bool(journal._mutate(change))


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
