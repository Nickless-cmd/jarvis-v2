"""One-use, process-local evidence for a translator-created frame object.

A frame's bytes cannot establish origin. Only the exact object constructed by
this process for the same live stream can carry this bounded evidence; a proxy,
replay, copied string or fragmented frame remains unknown.
"""
from __future__ import annotations

from collections import OrderedDict
import re
import threading
import time

from core.services.flade_surface_provenance import stream_capability


class _ProvenFrame(str):
    pass


_lock = threading.Lock()
_frames: OrderedDict[int, tuple[_ProvenFrame, object, str, float]] = OrderedDict()
_LIMIT, _TTL = 8192, 600.0


def remember_frame(frame: str, *, run_id: str) -> str:
    capability = stream_capability.get()
    if (capability is None or not isinstance(frame, str) or not 0 < len(frame) <= 16000
            or not isinstance(run_id, str) or not re.fullmatch(r'visible-[0-9a-f]{32}', run_id)):
        return frame
    proven = _ProvenFrame(frame)
    now = time.monotonic()
    with _lock:
        while _frames and (next(iter(_frames.values()))[3] <= now or len(_frames) >= _LIMIT):
            _frames.popitem(last=False)
        _frames[id(proven)] = (proven, capability, run_id, now + _TTL)
    return proven


def verify_frame(frame: object, *, run_id: str, capability: object) -> bool:
    if capability is None or not isinstance(frame, _ProvenFrame):
        return False
    with _lock:
        entry = _frames.get(id(frame))
        if not (entry and entry[0] is frame and entry[1] is capability
                and entry[2] == run_id and entry[3] > time.monotonic()):
            return False
        _frames.pop(id(frame), None)
        return True
