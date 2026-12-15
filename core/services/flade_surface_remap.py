"""Conservative mapping of one gate release through order-preserving transforms.

The default-off v2 stream uses this only when both transformation stages prove
unchanged, unmixed output. The producer/projection provenance registry separately
binds the resulting positions. Equality alone is not proof of provenance,
especially when text is repeated. Ambiguous boundaries produce no mappings.
"""
from __future__ import annotations

from dataclasses import dataclass

from core.services.flade_stream_gate import GateResult


def _utf16_length(text: str) -> int:
    return len(text.encode('utf-16-le', errors='surrogatepass')) // 2


@dataclass(frozen=True, slots=True)
class TextPart:
    block_index: int
    start: int  # UTF-16 code units within the v2 block
    text: str


@dataclass(frozen=True, slots=True)
class MappedSurface:
    surface_id: str
    revision: int
    block_index: int
    start: int
    end: int


# Hard limits bound CPU and memory even when a caller hands us untrusted data.
MAX_PARTS = 4096
MAX_SURFACES = 32
MAX_TEXT_CHARS = 1_000_000


def remap_surfaces(result: GateResult, parts: list[TextPart]) -> tuple[MappedSurface, ...]:
    """Map only proven, unchanged releases in linear time; otherwise return ()."""
    if (result.identity_overflow or len(parts) > MAX_PARTS
            or len(result.surfaces) > MAX_SURFACES or len(result.text) > MAX_TEXT_CHARS):
        return ()
    offsets: list[tuple[int, int, TextPart]] = []
    position = 0
    previous: TextPart | None = None
    for part in parts:
        if type(part.block_index) is not int or part.block_index < 0 or type(part.start) is not int or part.start < 0:
            return ()
        if previous is not None:
            if part.block_index < previous.block_index:
                return ()
            if (part.block_index == previous.block_index
                    and part.start != previous.start + _utf16_length(previous.text)):
                return ()
        end = position + len(part.text)
        if end > len(result.text) or result.text[position:end] != part.text:
            return ()
        offsets.append((position, end, part))
        position = end
        previous = part
    if position != len(result.text):
        return ()

    previous_end = 0
    identities: set[str] = set()
    for surface in result.surfaces:
        if (not isinstance(surface.surface_id, str) or not surface.surface_id
                or surface.surface_id in identities or type(surface.revision) is not int
                or surface.revision < 1 or type(surface.start) is not int or type(surface.end) is not int
                or not previous_end <= surface.start < surface.end <= len(result.text)):
            return ()
        identities.add(surface.surface_id)
        previous_end = surface.end

    index = 0
    part_cursor = 0
    units = 0

    def locate(offset: int, *, start_boundary: bool) -> tuple[int, int] | None:
        nonlocal index, part_cursor, units
        while index < len(offsets):
            a, b, part = offsets[index]
            if offset < b or (offset == b and not start_boundary and a < b):
                local = offset - a
                if local < part_cursor:
                    return None
                units += _utf16_length(part.text[part_cursor:local])
                part_cursor = local
                return part.block_index, part.start + units
            index += 1
            part_cursor = units = 0
        return None

    mapped: list[MappedSurface] = []
    for surface in result.surfaces:
        start = locate(surface.start, start_boundary=True)
        end = locate(surface.end, start_boundary=False)
        if start is None or end is None or start[0] != end[0]:
            continue
        mapped.append(MappedSurface(surface.surface_id, surface.revision, start[0], start[1], end[1]))
    return tuple(mapped)
