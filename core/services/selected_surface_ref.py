"""Kompakt, serververificeret reference til brugerens aktivt valgte flade.

Modellen faar kun en kort linje (id, revision, run, koordinater, digest-praefiks)
- aldrig DOM eller fladeindhold. Referencen er ren tekst: den udvider ingen
autoritet. Klientens pastand verificeres mod provenance + run-ejerskab; alt der
ikke kan bevises udelades (modellen faar saa ingen reference, aldrig en gaetning).
Intet her kalder en model, og et lokalt valg i UI naar aldrig serveren foer send.
"""
from __future__ import annotations

import logging
import re

logger = logging.getLogger(__name__)

_ID = re.compile(r'^[A-Za-z0-9_.:\-]{1,200}$')
_KEYS = ('run_id', 'surface_id', 'revision')
_COORDS = ('block_index', 'start', 'end')
MAX_REF_CHARS = 400


def resolve_selected_surface(selected: object, session_id: str) -> str | None:
    """Return the compact reference line, or None if not provably authorized."""
    if not isinstance(selected, dict) or not isinstance(session_id, str) or not session_id:
        return None
    if any(k not in selected for k in _KEYS):
        return None
    run, sid = selected['run_id'], selected['surface_id']
    nums = {k: selected[k] for k in ('revision', *_COORDS) if k in selected}
    if (not isinstance(run, str) or not _ID.match(run) or not isinstance(sid, str) or not _ID.match(sid)
            or any(type(v) is not int or v < 0 for v in nums.values()) or nums['revision'] < 1):
        return None
    from core.services.run_stream_locator import locate_run
    if locate_run(run).session_id != session_id:  # kun flader fra brugerens egen samtale
        return None
    from core.services.flade_surface_provenance import provenance
    coords = provenance.locate(run, sid, nums['revision'])
    if not coords or any(coords[k] != v for k, v in nums.items()):
        return None
    nums = coords
    if not provenance.verify(run, [coords]):
        return None
    digest = provenance.verified_digest(run, coords)
    if not digest:
        return None
    line = (f"[valgt flade: id={sid} rev={nums['revision']} run={run} blok={nums['block_index']} "
            f"[{nums['start']},{nums['end']}) sha={digest[:12]}]")
    return line if len(line) <= MAX_REF_CHARS else None


def apply_selected_surface(model_message: str, selected: object, session_id: str) -> str:
    """Prepend the verified reference to the model-facing message only."""
    try:
        ref = resolve_selected_surface(selected, session_id)
    except Exception as exc:  # en visningsdetalje maa aldrig vaelte en tur
        logger.warning("valgt flade ikke tilfoejet: %s", exc)
        ref = None
    return f"{ref}\n{model_message}" if ref else model_message
