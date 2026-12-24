"""Sene klient-kvitteringer som kontekst for EFTERFØLGENDE ture (Q, 24/12-2026).

En positiv render-kvittering der kom EFTER runtime-terminal (`flade_late_positive`) har ingen runde at lande i i den tur den hører til. Den er stadig
evidens modellen kan bruge næste gang: «den flade du leverede sidst blev faktisk tegnet (og var betjenelig)». Denne funktion læser den og lægger den
som RAADGIVNING i halen — samme kontrakt som `flade_delivery_projection`: read-only, kompakt, fjernes når grundlaget er væk.

* Kun ticket-rækker for SAMME principal/workspace/session, andre runs end det aktuelle, uudløbne og med samme session-autoritet som udstedelsen.
* Levetid = ticketens levetid (`flade_late_tickets._TERMINAL_SECONDS`): derefter er evidensen væk, og modellen får intet — ukendt er ikke fejl.
* Dette er IKKE closed-loop-feedback inden terminal (det gør `flade_delivery_projection`/`flade_active_recovery` i selve turen).
"""
from __future__ import annotations

import logging
import sqlite3
import time

logger = logging.getLogger(__name__)

_MAX_LINJER = 6
_MAX_ID = 24
_NAVN = 'flade_sene_kvitteringer'


def notice(scope, *, aktuelt_run: str = '') -> str:
    """Kompakt tekst, eller '' når der intet er."""
    try:
        from core.runtime import db_core
        from core.services.flade_render_ack_state import RunScope
        if not isinstance(scope, RunScope):
            return ''
        with sqlite3.connect(str(db_core.DB_PATH), timeout=0.2) as conn:
            rows = conn.execute('''SELECT t.run_id, t.surface_id, t.revision, t.observation FROM flade_late_tickets t
                JOIN chat_sessions s ON s.session_id=t.session_id AND s.id=t.session_generation
                  AND s.flade_authority_epoch=t.authority_epoch AND s.owner_user_id=t.principal
                JOIN users u ON u.user_id=t.principal AND u.workspace=t.workspace AND u.deleted_at IS NULL
                WHERE t.principal=? AND t.workspace=? AND t.session_id=? AND t.run_id<>? AND t.terminal=1 AND t.expires>?
                  AND t.observation IN ('rendered','interactive_ready')
                ORDER BY t.rowid DESC LIMIT ?''',
                (scope.principal, scope.workspace, scope.session, aktuelt_run, time.time(), _MAX_LINJER)).fetchall()
    except Exception:  # noqa: BLE001 — en note må aldrig vælte en runde
        logger.debug('flade_sene_kvitteringer: kunne ikke læse', exc_info=True)
        return ''
    if not rows:
        return ''
    linjer = ['FLADEKVITTERINGER FRA TIDLIGERE TUR (klient-evidens modtaget efter at turen var afsluttet):']
    for _run, sid, rev, obs in reversed(rows):
        linjer.append(f'- flade {str(sid)[:_MAX_ID]} rev {int(rev)}: {obs}'
                      + (' (tegnet og betjenelig)' if obs == 'interactive_ready' else ' (tegnet)'))
    linjer.append('Manglende linje betyder ukendt — ikke at fladen fejlede. Det er evidens, ikke en opgave.')
    return '\n'.join(linjer)


def opdater_hale(tur_hale, run) -> bool:
    """Læg/fjern noten på turens hale (én vedvarende blok der opdateres, aldrig ophobes)."""
    fjern = getattr(tur_hale, 'fjern_vedvarende', None)
    try:
        from core.services.flade_active_recovery import _scope
        from core.services.flade_delivery_projection import enabled as projektion_aktiv
        from core.services.flade_render_ack_state import enabled as ack_aktiv
        tekst = ''
        if ack_aktiv() and projektion_aktiv():
            tekst = notice(_scope(run), aktuelt_run=str(getattr(run, 'run_id', '') or ''))
        opdater = getattr(tur_hale, 'opdater_vedvarende', None)
        if tekst and callable(opdater):
            from core.services.run_trailing import RAADGIVNING
            opdater(_NAVN, aktuel_status=tekst, art=RAADGIVNING)
            return True
    except Exception:  # noqa: BLE001
        logger.debug('flade_sene_kvitteringer: hale-opdatering fejlede', exc_info=True)
    if callable(fjern):
        try:
            fjern(_NAVN)
        except Exception:  # noqa: BLE001
            pass
    return False
