"""One authority for binding producer surface identity to public wire placement."""
from __future__ import annotations

from core.services.flade_surface_provenance import SurfaceProvenance, provenance
from core.services.flade_surface_wire import map_terminal_release


def remember_release(
    producer_run: str,
    source: str,
    raw: object,
    *,
    registry: SurfaceProvenance = provenance,
) -> bool:
    """Remember exact producer spans before any projection can bind them."""
    if not isinstance(raw, (list, tuple)) or not raw:
        return False
    try:
        return all(registry.remember(producer_run, item.surface_id,
                                     source[item.start:item.end]) for item in raw)
    except (AttributeError, TypeError, UnicodeError):  # Ukorrekt gate-metadata bindes aldrig.
        return False


def bind_release(
    producer_run: str,
    wire_run: str,
    source: str,
    raw: object,
    *,
    block_index: int,
    start: int,
    text: str,
    registry: SurfaceProvenance = provenance,
) -> list[dict]:
    """Map and bind a gate-issued identity; return nothing on uncertain proof."""
    mapped = map_terminal_release(source, raw, block_index, start, text)
    if not mapped or not registry.bind(producer_run, wire_run, source, raw, mapped):
        return []
    return mapped


def correction_target(
    wire_run: str,
    surface_id: str,
    revision: int,
    *,
    registry: SurfaceProvenance = provenance,
) -> dict | None:
    """Resolve correction placement only through the provenance registry."""
    return registry.locate(wire_run, surface_id, revision)
