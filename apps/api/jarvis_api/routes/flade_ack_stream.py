"""Per-subscriber private render offers, never appended to the run replay log."""
from __future__ import annotations

import time

import json
import sqlite3
import logging
import re
from collections.abc import AsyncIterator

from apps.api.jarvis_api.sse_v2_events import _sse_format
from core.services.flade_ack_connections import AckConnections
from core.services.flade_render_ack_state import RunScope

logger = logging.getLogger(__name__)


_RELEASE_KIND = re.compile(r'"kind"\s*:\s*"flade_surface_release"')


def _er_release_ramme(frame: str) -> bool:
    """Er rammen EN release (system_event, kind ``flade_surface_release``) — og ikke blot en ramme der NÆVNER ordet?

    MAALT 24/12-2026: kontrollen var ``'flade_surface_release' in frame``, en tekstsoegning i hele rammen. Rammer fra vaerktoejsoutput
    (`tool_result`, `tool_output_delta`, `working_step`) og modeltekst (`content_block_*`) der blot omtalte ordet blev talt som afviste
    releases: alle 21 `event_form`-linjer laa i det halve time hvor koden blev laest i chatten. ``kind`` staar i begyndelsen af
    data-linjen; kun den gaelder (en omtale inde i en streng har escapede anfoerselstegn og matcher ikke).
    """
    if "flade_surface_release" not in frame:
        return False
    data_linje = next((linje[6:326] for linje in frame.splitlines() if linje.startswith("data: ")), "")
    return bool(_RELEASE_KIND.search(data_linje))


def _note_render_ack(event: str, reason: str, scope: RunScope, **detail: object) -> None:
    """En afvist release-frame forsvinder ikke lydløst: journal + Centralen.

    Journal-linjen bærer den konkrete årsag; Centralen faar samme grund paa
    den eksisterende observe-kanal, saa en brudt feedback-kontrakt kan ses
    uden at grave i logfiler. Self-safe: observabilitet maa ikke aendre
    streamens udfald.
    """
    tekst = ' '.join(f'{navn}={vaerdi}' for navn, vaerdi in detail.items())
    logger.info('render-ack: %s grund=%s run=%s %s', event, reason, scope.run, tekst)
    try:
        from core.services.central_core import central
        central().observe({
            'cluster': 'flade_ack',
            'nerve': 'render_ack',
            'run_id': scope.run,
            'session_id': scope.session,
            'event': event,
            'reason': reason,
            **{navn: vaerdi for navn, vaerdi in detail.items()
               if isinstance(vaerdi, (str, int, float, bool))},
        })
    except Exception as exc:  # en observe-fejl maa ikke aendre streamens udfald
        logger.debug('render-ack: Centralen-observe fejlede for %s=%s: %s', event, reason, exc)


async def with_deferred_private_offers(source: AsyncIterator[str], scope: RunScope,
                                       broker: AckConnections, *, stream_capability: object = None) -> AsyncIterator[str]:
    """Forward unbound streams without claiming an authenticated offer.

    Gate provenance does not prove a producer's session or terminal outcome.
    """
    try:
        async for frame in source:
            yield frame
    finally:
        await source.aclose()



async def _forbered_gate(initialize, capture_generation, scope):
    """``initialize`` + ``capture_generation`` med op til tre forsøg ved en kortvarig skrivelås (``BEGIN IMMEDIATE`` på den store DB).
    MAALT 24/12-2026: ``gate grund=generation:OperationalError`` kostede en hel tur dens tilbud; efter tre forsøg fejler den stadig lukket."""
    import asyncio
    for forsoeg in range(3):
        try:
            await asyncio.to_thread(initialize)
            return await asyncio.to_thread(capture_generation, scope)
        except sqlite3.OperationalError as exc:
            if forsoeg == 2:
                logger.warning('render-ack: gate-forberedelse fejlede efter 3 forsoeg: %s', str(exc)[:160])
                raise
            await asyncio.sleep(0.15 * (forsoeg + 1))

async def with_private_offers(source: AsyncIterator[str], scope: RunScope,
                              broker: AckConnections, *, terminal_subscriber: object = None, terminal_origin: object = None) -> AsyncIterator[str]:
    import asyncio
    connection = broker.open(scope)
    store_ready = False
    generation = None
    terminal_seen = exhausted = terminal_committed = False
    gate = 'ukendt'
    if connection is None:
        gate = 'forbindelse'
    elif terminal_subscriber is None or terminal_origin is None:
        gate = 'terminal.herkomst'
    else:
        try:
            from core.services.flade_terminal_provenance import detached_origin
            if (getattr(terminal_origin, 'session', None) != scope.session
                    or (getattr(terminal_origin, 'run', None) != scope.run
                        and detached_origin(scope.run, scope.session) is not terminal_origin)):
                raise ValueError('terminal source unavailable')
            from core.services.flade_late_tickets import capture_generation, initialize
            generation = await _forbered_gate(initialize, capture_generation, scope)
            store_ready = generation is not None
            gate = 'klar' if store_ready else 'generation'
        except Exception as exc:  # The active stream stays available; late state is unknown.
            gate = f'generation:{type(exc).__name__}'
    if gate == 'klar':
        logger.info('render-ack: gate=%s klient=ukendt run=%s session=%s ts=%.3f',
                    gate, scope.run, scope.session, time.time())
    else:
        _note_render_ack('gate', gate, scope)
    try:
        next_frame = None
        while True:
            if next_frame is None:
                try:
                    frame = await anext(source)
                except StopAsyncIteration:
                    exhausted = True
                    break
            else:
                frame, next_frame = next_frame, None
            terminal_seen = False
            if store_ready:
                from core.services.flade_terminal_provenance import delivered
                terminal_seen = delivered(frame, scope.run, scope.session, terminal_subscriber)
            if terminal_seen:
                # Completion is proven only when the producer ends cleanly.
                # Complete the ticket before exposing stop to the client.
                try:
                    next_frame = await asyncio.wait_for(anext(source), timeout=.25)
                except StopAsyncIteration:
                    exhausted = True
                    from core.services.flade_late_tickets import finish
                    terminal_committed = await asyncio.to_thread(
                        finish, scope, connection, terminal=not broker.was_recovered(scope))
                except TimeoutError:
                    terminal_seen = False
                    exhausted = True
            yield frame
            if exhausted:
                break
            er_release = _er_release_ramme(frame)
            if er_release and (not store_ready or connection is None or len(frame) > 16000):
                _note_render_ack('release afvist',
                                 'lag_ikke_klar' if not store_ready else ('forbindelse' if connection is None else 'ramme_for_stor'),
                                 scope, bytes=len(frame))
                continue
            if not store_ready or connection is None or not er_release or len(frame) > 16000:
                continue
            try:
                raw = next(line[6:] for line in frame.splitlines() if line.startswith('data: '))
                event = json.loads(raw)
                payload = event.get('payload', {})
                surfaces = payload.get('surfaces')
                if (event.get('type') != 'system_event' or event.get('kind') != 'flade_surface_release'
                        or payload.get('run_id') != scope.run or not isinstance(surfaces, list)
                        or not 0 < len(surfaces) <= 32):
                    _note_render_ack('release afvist', 'event_form', scope,
                                     type=str(event.get('type')), kind=str(event.get('kind')))
                    continue
                from core.services.flade_surface_provenance import provenance
                if not provenance.verify(scope.run, surfaces):
                    _note_render_ack('release afvist', 'provenance', scope, antal=len(surfaces))
                    continue
                for item in surfaces:
                    if not isinstance(item, dict):
                        continue
                    index, start, end = item.get('block_index'), item.get('start'), item.get('end')
                    if (type(index) is not int or index < 0 or type(start) is not int or start < 0
                            or type(end) is not int or end <= start):
                        _note_render_ack('release afvist', 'item_koordinat', scope)
                        continue
                    producer_run = getattr(terminal_origin, 'producer_run', '') or scope.run
                    digest = provenance.verified_digest(scope.run, item, producer_run=producer_run) if terminal_origin is not None else None
                    if terminal_origin is not None and not digest:
                        _note_render_ack('release afvist', 'digest', scope, producer_run=producer_run)
                        continue
                    ticket = broker.offer(connection, item.get('surface_id'), item.get('revision'))
                    if ticket is None:
                        _note_render_ack('release afvist', 'broker_offer', scope, rev=str(item.get('revision')))
                        continue
                    from core.services.flade_late_tickets import issue
                    issued = await asyncio.to_thread(issue, scope, connection, ticket, digest,
                                                     producer_run=producer_run, expected_generation=generation)
                    if not issued:
                        _note_render_ack('release afvist', 'issue', scope,
                                         gen=str(getattr(generation, 'generation', None)),
                                         epoch=str(getattr(generation, 'epoch', None)))
                        continue
                    # B0/ACK-log (26/12-2026, fase 0B): tilbuddet er naevneren.
                    # Klienten sender ingen identifikation i dag, og flade-itemet
                    # baerer ingen type — begge felter logges som ukendt, saa
                    # hullet kan maales i stedet for at vaere usynligt. Ingen
                    # indhold, ingen payload.
                    logger.info('render-ack: offer udstedt klient=ukendt fladetype=ukendt '
                                'run=%s surface=%s rev=%s ts=%.3f', scope.run,
                                ticket.surface_id, ticket.revision, time.time())
                    yield _sse_format('flade_ack_offer', {
                        'type': 'flade_ack_offer', 'session_id': scope.session, 'run_id': scope.run,
                        'connection_id': connection, 'surface_id': ticket.surface_id,
                        'revision': ticket.revision, 'nonce': ticket.nonce,
                        'block_index': index, 'start': start, 'end': end,
                    })
            except (StopIteration, TypeError, ValueError, json.JSONDecodeError) as exc:  # en ramme der ikke kan læses som release er ikke et tilbud: spring den over og læs videre
                _note_render_ack('release afvist', 'parse', scope, fejl=type(exc).__name__)
                continue
    finally:
        try:
            if store_ready and not terminal_committed:
                try:
                    from core.services.flade_late_tickets import finish
                    await asyncio.shield(asyncio.to_thread(finish, scope, connection,
                                                          terminal=exhausted and terminal_seen and not broker.was_recovered(scope)))
                except Exception:  # finish fejlede: den in-memory offer ryddes stadig i den ydre finally, og den durable tilstand forbliver uafklaret
                    pass
        finally:
            # Cancellation can interrupt the shielded wait; never leave an
            # in-memory offer live merely because durable cleanup is pending.
            if connection is not None:
                broker.close(connection)
            await source.aclose()
