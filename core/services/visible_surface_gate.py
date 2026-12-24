"""Adapters binding a visible turn's surface gate to its stream payloads."""
from __future__ import annotations


def bind_surface_gate(run, turn, gate):
    """Return the feed, round-flush and release-field functions for one turn."""
    def _gate_feed(text):
        result = gate.feed_structured(text)
        return result.text, result.surfaces, result.degradations

    def _gate_afslut(text):
        """Rundeslut: feed + flush som ét stykke, så flushede markører også får identitet."""
        from dataclasses import replace
        foer, sidst = gate.feed_structured(text), gate.flush_structured()
        def forskudt(poster):
            return tuple(replace(p, start=p.start + len(foer.text), end=p.end + len(foer.text))
                         for p in poster)
        return (foer.text + sidst.text, foer.surfaces + forskudt(sidst.surfaces),
                foer.degradations + forskudt(sidst.degradations))

    def _surface_fields(surfaces, degradations, text):
        fields = {}
        from core.services import flade_release_trace as _rt
        _rt.noter_gate_ud(str(run.run_id or ''), text, surfaces, degradations)
        # Blokkens identitet følger teksten til streamen, som stempler den på sin
        # wire-blok; så er den samme blok den der persisteres og senere rettes.
        if _blok_id := turn.tekst_blok_id():
            fields['blok_id'] = _blok_id
        if surfaces:
            from core.services.flade_active_recovery import note_released_surfaces
            note_released_surfaces(str(run.run_id or ''), turn, text, surfaces)
            fields['flade_release'] = [
                {'surface_id': s.surface_id, 'revision': s.revision, 'start': s.start, 'end': s.end}
                for s in surfaces]
        if degradations:
            from core.services.flade_surface_release_binding import remember_release
            if remember_release(str(run.run_id or ''), text, degradations):
                fields['flade_degradation'] = [
                    {'surface_id': s.surface_id, 'revision': s.revision, 'start': s.start, 'end': s.end}
                    for s in degradations]
        return fields
    return _gate_feed, _gate_afslut, _surface_fields
