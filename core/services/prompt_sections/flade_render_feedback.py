"""Struktureret, kompakt feedback om en SEN render-fejl — tilgængelig i første modelrequest i næste tur (25/12-2026).

HVORFOR
Naar klientens ``render_failed`` kommer efter at turen er terminal (maalt: en flade i det endelige svar frigives < 0,2 s foer terminal), kan den aktive
korrektionsvej ikke bruges, og turen genaabnes ikke. ``flade_late_followup.deliver`` skriver kun en tekstnotits som assistentbesked; i næste request staar den
som om modellen selv havde sagt den, uden fladens identitet. Her laeses i stedet TICKETENS egen evidens (``observation = 'render_failed'`` + ``failure_context``,
skrevet i samme transaktion som notitsen) og gives som en kort systemnote i den dynamiske hale — foer brugerens naeste besked, ikke som modellens egen tekst.

REGLER
* Samme binding som resten af ticketmekanismen: principal, workspace, session, sessionsgeneration og authority-epoch skal matche (ingen anden brugers/sessions fejl).
* AKTUALITET: højst til næste brugerbesked og aldrig efter ticketens udløb. Ingen permanent injektion, ingen ekstra ventetid og ingen modelrunde.
* RELEVANS: kun fejl med committet ``failure_context``: SEN fejl (``deliver``, via='sen') eller en UAFKLARET fejl i den aktive tur (``active_render_notice``, via='aktiv').
  En fejl observeret i den aktive tur som korrektionsrunden HÅNDTEREDE (``flade_ack_authority`` saetter også ``observation='render_failed'``) har ingen kontekst og
  må ikke blive en gammel «nyhed» næste tur. Én ticket-række pr. flade ⇒ aldrig dobbelt-injektion fra de to veje.
* DEDUPLIKERING: én linje pr. fladetype (nyeste vinder); højst ``_MAX`` linjer.
* Fremstilling: proveniens og «ikke din egen observation» står eksplicit; ingen faktaudsagn ud over det klienten rapporterede.
* Self-safe: enhver fejl giver tom streng.
"""
from __future__ import annotations

import json
import logging
import sqlite3
import time

logger = logging.getLogger(__name__)

_MAX = 3
_MAX_ID = 24


def _linjer(raekker: list[tuple]) -> list[str]:
    set_typer: set[str] = set()
    ud: list[str] = []
    for surface_id, revision, ctx_raa, run_id in raekker:           # nyeste først
        try:
            ctx = json.loads(ctx_raa) if ctx_raa else {}
        except ValueError:  # beskadiget kontekst-JSON: linjen bevares uden type/titel
            ctx = {}
        typ = str(ctx.get('type') or '')
        noegle = typ or str(surface_id)
        if noegle in set_typer:
            continue
        set_typer.add(noegle)
        titel = str(ctx.get('title') or '')
        via = 'uafklaret under turen' if ctx.get('via') == 'aktiv' else 'efter turens afslutning'
        ud.append(f'- flade {str(surface_id)[:_MAX_ID]} rev {int(revision)}'
                  + (f' type={typ}' if typ else ' type=ukendt')
                  + (f' titel="{titel}"' if titel else '')
                  + f' status=render_failed ({via}; tur {str(run_id)[-8:]})')
        if len(ud) >= _MAX:
            break
    return ud


_STATE_KEY = 'flade_render_feedback_v1'
_ENV = 'JARVIS_FLADE_RENDER_FEEDBACK'


def enabled() -> bool:
    """Udrulnings-flag, DEFAULT FRA: env (hvis sat) ellers runtime-state; enhver laesefejl = FRA (fail-closed)."""
    import os
    env = os.environ.get(_ENV)
    if env is not None and env.strip().lower() in ('1', 'true', 'yes', 'on', '0', 'false', 'no', 'off'):
        return env.strip().lower() in ('1', 'true', 'yes', 'on')
    try:
        # FRISK laesning (ingen proces-cache): flaget kan skiftes af en anden proces (api/runtime) og skal virke fra naeste tur.
        from core.runtime import db_core
        from core.runtime.readonly_shared import shared_readonly
        conn = shared_readonly(db_core.DB_PATH)
        try:
            row = conn.execute('SELECT value_json FROM runtime_state_kv WHERE key=?', (_STATE_KEY,)).fetchone()
        finally:
            conn.close()
        return row is not None and json.loads(row[0]) is True
    except Exception:  # noqa: BLE001 — kan flaget ikke laeses, er sektionen slukket
        return False


def flade_render_feedback_section() -> str | None:
    """Noten til halen, eller ``None`` naar der intet relevant er (eller flaget er FRA)."""
    if not enabled():
        return None
    try:
        from core.identity.workspace_context import current_session_id, current_user_id, current_workspace_name
        from core.runtime import db_core
        from core.services.flade_render_ack_state import canonical_principal
        raa, session, workspace = str(current_user_id() or ''), str(current_session_id() or ''), str(current_workspace_name() or '')
        if not (raa and session and workspace):
            return None
        principal = canonical_principal(raa) or raa
        with sqlite3.connect(str(db_core.DB_PATH), timeout=0.2) as conn:
            # Notitsen er anker for sene fejl, også ved forsinket levering.
            # En aktiv fejl har kun den oprindelige assistentbesked. Sammenlign
            # med næstnyeste brugerbesked, så genbygning i samme tur er stabil.
            # Ingen kvittering ved læsning og ingen hentning af beskedtekst.
            raekker = conn.execute('''SELECT t.surface_id, t.revision, t.failure_context, t.run_id FROM flade_late_tickets t
                JOIN chat_sessions s ON s.session_id=t.session_id AND s.id=t.session_generation
                  AND s.flade_authority_epoch=t.authority_epoch AND s.owner_user_id=t.principal
                JOIN users u ON u.user_id=t.principal AND u.workspace=t.workspace AND u.deleted_at IS NULL
                WHERE t.principal=? AND t.workspace=? AND t.session_id=? AND t.terminal=1 AND t.expires>?
                  AND t.observation='render_failed' AND t.failure_context IS NOT NULL
                  AND CASE WHEN t.followup_id != '' THEN (
                    SELECT m.id FROM chat_messages m WHERE m.message_id=t.followup_id
                      AND m.session_id=t.session_id AND m.role='assistant'
                  ) ELSE (
                    SELECT m.id FROM chat_messages m WHERE m.session_id=t.session_id
                      AND m.run_id != '' AND m.run_id=t.producer_run AND m.role='assistant'
                    ORDER BY m.id DESC LIMIT 1
                  ) END > COALESCE((
                    SELECT id FROM chat_messages WHERE session_id=? AND role='user'
                    ORDER BY id DESC LIMIT 1 OFFSET 1
                  ), 0)
                ORDER BY t.rowid DESC LIMIT 12''', (principal, workspace, session, time.time(), session)).fetchall()
    except Exception:  # noqa: BLE001 — en prompt-sektion maa aldrig vaelte en tur
        logger.debug('flade_render_feedback: kunne ikke laese', exc_info=True)
        return None
    linjer = _linjer(raekker)
    if not linjer:
        return None
    return '\n'.join([
        'FLADE-RENDERFEJL RAPPORTERET AF KLIENTEN (runtime-evidens fra tidligere tur — ikke din egen observation):',
        *linjer,
        'Proveniens: klientens render_failed-kvittering for en flade du leverede (tidspunkt i parentesen); kvitteret af serveren og bundet til denne session. '
        'Brugeren fik i stedet en tekstgengivelse (notitsen i samtalen er systemets, ikke din).',
        'Fladetypen/-formen kunne ikke tegnes i denne klient; det siger intet om andre typer. Vælg selv: en anden fladetype eller prosa/tabel kan bære '
        'indholdet — brug samme type igen kun hvis brugeren beder om netop den, og sig i så fald kort at den ikke blev tegnet sidst. '
        'Det er evidens, ikke en opgave, og den udløber.',
    ])
