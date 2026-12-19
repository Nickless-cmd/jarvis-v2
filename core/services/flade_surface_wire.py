"""Translate a verified terminal release into conservative v2 surface offsets.

This event contains public stream identity only. It is not a connection ticket,
render acknowledgement, or authorization to mutate anything.
"""
from dataclasses import asdict

from core.services.flade_stream_gate import GateResult, SurfaceOccurrence
from core.services.flade_surface_remap import MAX_SURFACES, TextPart, remap_surfaces


def map_terminal_release(source: str, raw: object, block_index: int, start: int, text: str) -> list[dict]:
    if not isinstance(raw, list) or not 0 < len(raw) <= MAX_SURFACES:
        return []
    try:
        surfaces = tuple(SurfaceOccurrence(item['surface_id'], item['revision'], item['start'], item['end'])
                         for item in raw if isinstance(item, dict))
        if len(surfaces) != len(raw):
            return []
        result = remap_surfaces(GateResult(source, surfaces), [TextPart(block_index, start, text)])
        if len(result) != len(surfaces):
            return []
        return [asdict(item) for item in result]
    except (KeyError, TypeError, ValueError, UnicodeError):
        return []
