"""Opt-in client projection for tool text, arguments, and known history blocks.

This does not classify model text or every event, history, sharing, or export
path. Some model followups use a separate neutral projection; other runtime
and model paths may still receive raw tool results.
"""
from __future__ import annotations

import json
import re
import hashlib
import hmac
from datetime import datetime

_FLAG = 'tool_client_projection_pilot'
REDACTED_RESULT = 'Værktøjsresultatet kan ikke vises sikkert.'


def _enabled() -> bool:
    # Retning: True = ET VÆRN ER TÆNDT (klientprojektion/redaktion). Flaget er
    # derfor ikke en funktionspilot som flade_render_ack_state.enabled(), hvor
    # «lukket» = False. Her er «lukket» = True: et ulæseligt eller forvansket
    # flag skal skjule værktøjsresultater, aldrig vise dem. Begge er fail-closed.
    # Read directly so an enabled security flag is not delayed by the runtime
    # state cache in another worker. A missing flag preserves legacy behaviour;
    # an unreadable or malformed state projects conservatively.
    try:
        from core.runtime.db_core import connect

        with connect() as conn:
            row = conn.execute(
                'SELECT value_json FROM runtime_state_kv WHERE key = ?', (_FLAG,)
            ).fetchone()
        if row is None:
            return False
        value = json.loads(row[0])
        return value if isinstance(value, bool) else True
    except Exception:  # uleseligt flag er ukendt tilstand — luk for præsentation
        return True


def project_tool_result(content: str, status: str) -> str:
    """Return a neutral client value when result fields are unclassified."""
    from core.services.agentic_checkpoints import _unclassified_checkpoint_restricted
    if not _unclassified_checkpoint_restricted():
        return content
    return REDACTED_RESULT


def project_tool_arguments(arguments: dict) -> dict:
    """Hide unclassified arguments on client-only surfaces."""
    from core.services.agentic_checkpoints import _unclassified_checkpoint_restricted
    return {} if _unclassified_checkpoint_restricted() else arguments


def project_visible_trace(trace: dict) -> dict:
    """Keep trace internals out of client streams until individually classified."""
    from core.services.agentic_checkpoints import _unclassified_checkpoint_restricted
    return {'type': 'trace'} if _unclassified_checkpoint_restricted() else trace


def project_historical_session(session: dict, *, session_id: str = '', client_catalog: object = None) -> dict:
    """Project known tool blocks on the HTTP history surface, without mutating storage."""
    # Session metadata, including arbitrary workspace paths and cached last
    # messages, is not automatically a client disclosure contract.
    from core.services.ui_catalog_version import CATALOG_VERSION, mode_for
    catalog_mode = mode_for(client_catalog)
    projected = {}
    if isinstance(session.get('title'), str):
        projected['title'] = session['title']  # user/model text, not classified by this pilot
    for key in ('pinned', 'archived'):
        if type(session.get(key)) is bool:
            projected[key] = session[key]
    for key in ('created_at', 'updated_at'):
        if _is_timestamp(session.get(key)):
            projected[key] = session[key]
    if session_id:
        projected['id'] = session_id  # the already-authorized request target
    messages = []
    opaque_scope = None
    omitted_message = False
    for message in session.get('messages', []):
        if not isinstance(message, dict):
            continue
        from core.services.routine_classified_response import PREFIX, read as read_classified_response
        sealed = (message.get('role') == 'assistant' and isinstance(message.get('content'), str)
                  and message['content'].startswith(PREFIX))
        if sealed:
            try:
                message = {**message, 'content': read_classified_response(message['content'], session_id=session_id),
                           'content_json': []}
            except Exception:
                message = {**message, 'content': 'Svaret er ikke længere tilgængeligt.', 'content_json': []}
        if message.get('role') == 'approval_request':
            try:
                from core.services.routine_pause_transaction import read_surface_for_message
                message_id = message.get('id')
                surface = read_surface_for_message(session_id, message_id)
                messages.append({'id': message_id, 'role': 'assistant', 'content': '',
                                 'content_json': [{'type': 'routine_pause_approval',
                                                   'approval_id': surface['approval_id'],
                                                   'revision': surface['revision'], 'name': surface['name']}]})
            except Exception:
                pass  # old, stale and unverified approval messages remain hidden
            continue
        if message.get('role') not in {'user', 'assistant', 'tool'}:
            continue
        item = {'role': message['role'], 'content': message.get('content') if isinstance(message.get('content'), str) else ''}
        if _is_timestamp(message.get('created_at')):
            item['created_at'] = message['created_at']
        if isinstance(message.get('ts'), str) and re.fullmatch(r'\d{1,2}:\d{2}', message['ts']):
            item['ts'] = message['ts']
        mid = message.get('id')
        if isinstance(mid, str) and re.fullmatch(r'message-[0-9a-f]{32}', mid):
            item['id'] = mid  # current chat writer generates this identifier
        else:
            # Unknown stored identifiers are not a client disclosure contract.
            # An opaque identity is bound to the session instance and actual
            # stored ID, not to the row's position or an expiring ticket.
            if opaque_scope is None:
                opaque_scope = _opaque_history_scope(session_id)
            opaque = _opaque_history_id(opaque_scope, mid)
            if not opaque:
                omitted_message = True
                continue
            item['id'] = opaque
        if item.get('role') == 'tool':
            item['content'] = REDACTED_RESULT
        blocks = []
        source_blocks = message.get('content_json') or []
        if (item['role'] == 'user' and item['content'].strip()
                and any(isinstance(b, dict) and b.get('type') == 'image' for b in source_blocks)
                and not any(isinstance(b, dict) and b.get('type') == 'text' for b in source_blocks)):
            blocks.append({'type': 'text', 'text': item['content']})
        for block in source_blocks:
            if item.get('role') == 'user' and isinstance(block, dict) and block.get('type') == 'image':
                from core.services.projected_history_attachments import project_image
                blocks.append(project_image(block, session_id))
            if item.get('role') == 'assistant' and isinstance(block, dict) and block.get('type') == 'tool_result':
                try:
                    from core.services.registered_tool_cards import verify_card
                    card = block.get('registered_card')
                    from core.services.tool_presentation_registry import label_for
                    label = label_for(card.get('tool')) if isinstance(card, dict) else None
                    if verify_card(card, session_id=session_id) and label:
                        if catalog_mode == 'text':
                            blocks.append({'type': 'text', 'text': f"{label}: {card['text']}"})
                        else:
                            blocks.append({'type': 'registered_presentation', 'id': 'card-' + card['id'],
                                           'name': card['tool'], 'label': label, 'result': card['text'],
                                           'catalog_version': CATALOG_VERSION})
                except Exception:
                    pass  # unprovable historical content stays omitted
            if (item.get('role') != 'tool' and isinstance(block, dict)
                    and block.get('type') == 'text' and isinstance(block.get('text'), str)):
                # Only text is classified; nested metadata and all other block
                # types require an explicit producer-owned contract.
                blocks.append({'type': 'text', 'text': block['text']})
        item['content_json'] = blocks
        messages.append(item)
    if omitted_message:
        messages.append({'id': 'message-projection-unavailable', 'role': 'assistant',
                         'content': 'Nogle tidligere beskeder kan ikke vises sikkert.',
                         'content_json': []})
    projected['messages'] = messages
    projected['message_count'] = len(messages)
    projected['last_message'] = next((str(m.get('content') or '') for m in reversed(messages)
                                      if m.get('role') in {'user', 'assistant'}), '')
    return projected


def _opaque_history_scope(session_id: str) -> tuple:
    """Read the session generation and key once per projected history."""
    if not session_id:
        return ()
    try:
        from core.runtime.db_core import connect
        from core.runtime.secrets import read_runtime_key
        secret = read_runtime_key('jarvisx_auth_secret', env_override='JARVISX_AUTH_SECRET')
        if not isinstance(secret, str) or len(secret) < 32:
            return ()
        with connect() as conn:
            row = conn.execute('SELECT id FROM chat_sessions WHERE session_id=?', (session_id,)).fetchone()
        if not row:
            return ()
        return session_id, row[0], secret.encode()
    except Exception:  # ingen scope = ingen projiceret identitet, aldrig en undtagelse ud
        return ()


def _opaque_history_id(scope: tuple, message_id: object) -> str:
    """Bind stored IDs to the current session instance without disclosure."""
    if not scope or not isinstance(message_id, str) or not message_id:
        return ''
    session_id, epoch, secret = scope
    data = json.dumps([session_id, epoch, message_id], ensure_ascii=False, separators=(',', ':')).encode()
    return 'message-projected-' + hmac.new(secret, b'jarvis:history-message-id:v1\0' + data, hashlib.sha256).hexdigest()


def _is_timestamp(value: object) -> bool:
    if not isinstance(value, str) or len(value) > 40:
        return False
    try:
        datetime.fromisoformat(value.replace('Z', '+00:00'))
        return True
    except ValueError:  # ikke et tidsstempel — feltet skal bare udelades
        return False
