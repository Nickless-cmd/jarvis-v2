"""Conservative client SSE boundary for live and previously buffered frames.

Model text remains model text; this does not classify what a model repeats.
Tool events and unclassified system events are omitted under the pilot;
locally proven surface releases retain only their classified coordinates.
"""
from __future__ import annotations

import codecs
import json
import re
from collections.abc import AsyncIterator

_OMITTED = 'event: system_event\ndata: {"type":"system_event","kind":"projection_omitted","payload":{}}\n\n'


def _reserved_card(frame: str) -> bool:
    # The client dispatches by JSON `type`, not by the SSE event name.
    data = '\n'.join(line[5:].lstrip() for line in frame.splitlines() if line.startswith('data:'))
    try:
        value = json.loads(data)
    except (ValueError, TypeError):  # ikke-JSON er ikke et reserveret kort — intet at bevare
        return False
    return isinstance(value, dict) and value.get('type') == 'system_event' and value.get('kind') == 'registered_tool_card'


def _project(frame: str, trusted_run_id: str = '', stream_capability: object = None,
             frame_evidence: object = None, trusted_session_id: str = '',
             catalog_mode: str = 'cards') -> str:
    lines = frame.splitlines()
    event = next((line[6:].strip() for line in lines if line.startswith('event:')), '')
    data = '\n'.join(line[5:].lstrip() for line in lines if line.startswith('data:'))
    try:
        value = json.loads(data)
    except (ValueError, TypeError):  # ikke-JSON kan ikke projiceres — udelades
        return _OMITTED
    if not isinstance(value, dict):
        return _OMITTED
    from core.services.projected_frame_provenance import verify_frame
    typed = verify_frame(frame_evidence, run_id=trusted_run_id, capability=stream_capability)
    safe = None
    index = value.get('index')
    valid_index = isinstance(index, int) and not isinstance(index, bool) and 0 <= index < 1000000
    if event in {'delta', 'reasoning_delta'} and isinstance(value.get('delta'), str):
        safe = {'type': event, 'delta': value['delta']}
    elif event == 'done':
        safe = {'type': 'done', 'status': 'completed' if value.get('status') == 'completed' else 'interrupted'}
    elif event == 'message_start':
        safe = {'type': event, 'message': {'id': trusted_run_id, 'model': '', 'provider': '', 'lane': '', 'usage': {}}}
    elif event == 'message_delta':
        safe = {'type': event, 'delta': {'stop_reason': 'end_turn'}, 'usage': {}}
    elif event in {'message_stop', 'ping'}:
        safe = {'type': event}
    elif event == 'system_event' and value.get('kind') == 'relay_gap':
        idx = value.get('resume_idx')
        if isinstance(idx, int) and not isinstance(idx, bool) and idx >= 0:
            safe = {'type': event, 'kind': 'relay_gap', 'resume_idx': idx, 'payload': {}}
    elif event == 'system_event' and value.get('kind') == 'registered_tool_card':
        from core.services.registered_tool_cards import verify_delivery
        payload = value.get('payload')
        try:
            valid = bool(trusted_run_id and trusted_session_id and verify_delivery(
                payload, session_id=trusted_session_id, run_id=trusted_run_id))
        except Exception:
            valid = False
        if valid:
            card = payload['card']
            from core.services.tool_presentation_registry import label_for
            label = label_for(card['tool'])
            if label and catalog_mode == 'text':
                # Ukendt klient-/katalogversion: det verificerede korts tekst
                # leveres som en almindelig tekstblok på kortets plads.
                safe = {'type': 'content_block_start', 'index': payload['index'],
                        'content_block': {'type': 'text', 'text': f"{label}: {card['text']}"}}
                event = 'content_block_start'
            elif label:
                from core.services.ui_catalog_version import CATALOG_VERSION
                safe = {'type': event, 'kind': 'registered_tool_card', 'payload': {
                    'index': payload['index'], 'run_id': trusted_run_id, 'id': 'card-' + card['id'],
                    'name': card['tool'], 'label': label, 'result': card['text'],
                    'catalog_version': CATALOG_VERSION,
                }}
    elif event == 'system_event' and typed and value.get('kind') == 'routine_pause_available':
        payload = value.get('payload')
        if isinstance(payload, dict) and payload.get('run_id') == trusted_run_id and trusted_run_id:
            safe = {'type': event, 'kind': 'routine_pause_available', 'payload': {'run_id': trusted_run_id}}
    elif event == 'system_event' and typed and value.get('kind') in {
        'text_phase_update', 'final_answer_start', 'code_answer_boundary'
    }:
        payload = value.get('payload')
        kind = value['kind']
        if isinstance(payload, dict) and payload.get('run_id') == trusted_run_id:
            data = {'run_id': trusted_run_id}
            idx = payload.get('index')
            if kind == 'final_answer_start':
                safe = {'type': event, 'kind': kind, 'payload': data}
            elif type(idx) is int and 0 <= idx < 1000000:
                data['index'] = idx
                if kind == 'code_answer_boundary':
                    safe = {'type': event, 'kind': kind, 'payload': data}
                elif payload.get('phase') in {'commentary', 'final_answer'}:
                    data['phase'] = payload['phase']
                    safe = {'type': event, 'kind': kind, 'payload': data}
    elif event == 'system_event' and value.get('kind') == 'working_step':
        # KUN serverens egen fremdriftsramme (fast tekst, rigtigt run). Alle andre
        # working_step-former udelades som foer: deres detaljer er interne. Felterne
        # bygges forfra, saa intet ekstra kan følge med.
        from core.services.stream_progress import is_progress_payload
        payload = value.get('payload')
        if trusted_run_id and is_progress_payload(payload):
            safe = {'type': event, 'kind': 'working_step', 'payload': {
                'action': payload['action'], 'status': 'running',
                'detail': payload['detail'], 'er_vaerktoej': False,
                'elapsed_s': payload['elapsed_s']}}
    elif event == 'system_event' and value.get('kind') == 'flade_surface_release':
        # A replay frame cannot establish its own provenance.  Only a release
        # bound locally by the producer and translator to this authorised run
        # may cross the boundary; a proxy or expired proof remains unknown.
        from core.services.flade_surface_provenance import provenance
        payload = value.get('payload')
        if isinstance(payload, dict):
            surfaces = payload.get('surfaces')
            run = payload.get('run_id')
            from core.services.run_event_log import is_durable_surface_frame
            durable = is_durable_surface_frame(frame_evidence, trusted_run_id)
            verified = (bool(trusted_run_id) and run == trusted_run_id
                        and (durable or provenance.verify(trusted_run_id, surfaces)))
            if not trusted_run_id and stream_capability is not None:
                verified = provenance.verify_stream(run, surfaces, stream_capability)
            if verified:
                fields = ('surface_id', 'revision', 'block_index', 'start', 'end')
                safe = {'type': event, 'kind': 'flade_surface_release', 'payload': {
                    'run_id': run,
                    'surfaces': [{key: item[key] for key in fields} for item in surfaces],
                }}
    elif event == 'system_event' and typed and value.get('kind') == 'scan_correction':
        from core.services.flade_surface_provenance import provenance
        payload = value.get('payload')
        if isinstance(payload, dict) and payload.get('run_id') == trusted_run_id:
            fields = ('surface_id', 'revision', 'block_index', 'start', 'end')
            surface = {key: payload.get(key) for key in fields}
            corrected, previous = payload.get('corrected'), payload.get('previous')
            block_id = payload.get('block_id')
            if (_er_blok_id(block_id) and provenance.verify(trusted_run_id, [surface])
                    and isinstance(corrected, str) and 0 < len(corrected) <= 20000
                    and previous == '*(en flade kunne ikke vises — dataene passede ikke sammen)*'):
                safe = {'type': event, 'kind': 'scan_correction', 'payload': {
                    'run_id': trusted_run_id, **surface, 'block_id': block_id, 'previous': previous,
                    'corrected': corrected,
                    'reason': ('client_render' if payload.get('reason') == 'client_render'
                               else 'server_validation'),
                }}
    elif event == 'content_block_start' and valid_index:
        block = value.get('content_block')
        if isinstance(block, dict) and block.get('type') in {'text', 'thinking'}:
            kind = block['type']
            safe = {'type': event, 'index': index, 'content_block': {'type': kind, kind: ''}}
            if block == {'type': 'text', 'text': 'MCP App er midlertidigt utilgængelig.'}:
                safe['content_block']['text'] = 'MCP App er midlertidigt utilgængelig.'
            if typed:
                target = safe['content_block']
                if kind == 'text':
                    if block.get('phase') in {'commentary', 'final_answer'}:
                        target['phase'] = block['phase']
                    if type(block.get('code_answer_protocol')) is int and block['code_answer_protocol'] == 1:
                        target['code_answer_protocol'] = 1
                    if block.get('code_answer_start') is True:
                        target['code_answer_start'] = True
                    if _er_blok_id(block.get('blok_id')):
                        target['blok_id'] = block['blok_id']
                round_key = block.get('round_key')
                if isinstance(round_key, str) and re.fullmatch(re.escape(trusted_run_id) + r':round:[0-9]{1,6}', round_key):
                    target['round_key'] = round_key
    elif event == 'content_block_delta' and valid_index:
        delta = value.get('delta')
        if isinstance(delta, dict):
            kind = delta.get('type')
            field = {'text_delta': 'text', 'thinking_delta': 'thinking'}.get(kind)
            if field and isinstance(delta.get(field), str):
                safe = {'type': event, 'index': index, 'delta': {'type': kind, field: delta[field]}}
    elif event == 'content_block_stop' and valid_index:
        safe = {'type': event, 'index': index}
    if safe is None:
        return _OMITTED
    return f'event: {event}\ndata: {json.dumps(safe, ensure_ascii=False)}\n\n'


def _er_blok_id(value: object) -> bool:
    return isinstance(value, str) and re.fullmatch(r'blk_[A-Za-z0-9_-]{1,40}', value) is not None


async def project_sse_stream(source: AsyncIterator[str | bytes], *, trusted_run_id: str = '',
                             stream_capability: object = None, trusted_session_id: str = '',
                             terminal_origin: object = None, terminal_subscriber: object = None,
                             client_catalog: object = None) -> AsyncIterator[str]:
    """Frame arbitrary chunks and re-check policy at every frame boundary.

    ``client_catalog`` er værdien af ``X-Jarvis-UI-Catalog`` (se
    ``ui_catalog_version``); en ukendt version giver tekst i stedet for kort.
    """
    from core.services.ui_catalog_version import mode_for
    catalog_mode = mode_for(client_catalog)
    from core.services.agentic_checkpoints import _unclassified_checkpoint_restricted
    decoder = codecs.getincrementaldecoder('utf-8')('replace')
    pending = ''
    from core.services.flade_surface_provenance import stream_capability as context_capability
    from core.services.legacy_html_egress import FrameFilter
    html_filter = FrameFilter()
    iterator = source.__aiter__()
    try:
        while True:
            reset = context_capability.set(stream_capability)
            try:
                try:
                    part = await anext(iterator)
                except StopAsyncIteration:  # strømmen er slut — det er ikke en fejl
                    break
            finally:
                context_capability.reset(reset)
            old_pending = pending
            pending += decoder.decode(part) if isinstance(part, bytes) else part
            while delimiter := re.search(r'\r?\n\r?\n', pending):
                full, pending = pending[:delimiter.end()], pending[delimiter.end():]
                evidence = part if not old_pending and not pending and isinstance(part, str) and full == part else None
                if _unclassified_checkpoint_restricted():
                    out = _project(full, trusted_run_id, stream_capability, evidence, trusted_session_id, catalog_mode)
                else:
                    from core.services.projected_frame_provenance import verify_frame
                    verify_frame(evidence, run_id=trusted_run_id, capability=stream_capability)
                    from core.services.mcp_app_legacy_redaction import redact_frame
                    out = _OMITTED if _reserved_card(full) else redact_frame(full)
                old_pending = full
                if out:
                    if (evidence is not None and terminal_origin is not None and terminal_subscriber is not None
                            and getattr(terminal_origin, 'session', None) == trusted_session_id
                            and out == evidence):
                        from core.services.flade_terminal_provenance import transfer
                        out = transfer(evidence, terminal_origin, getattr(terminal_origin, 'capability', None), terminal_subscriber, destination_run=trusted_run_id)
                    for safe_out in html_filter.apply(out):
                        yield safe_out
        # Incomplete frames are never sent under the security pilot.
        pending += decoder.decode(b'', final=True)
        # An incomplete SSE event is not dispatchable and may contain a partial descriptor.
    finally:
        close = getattr(iterator, 'aclose', None)
        if close is not None:
            await close()
