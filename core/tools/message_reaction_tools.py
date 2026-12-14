"""Optional expression in an existing visible turn; never human feedback."""
from typing import Any


def react_to_message(args: dict[str, Any]) -> dict[str, Any]:
    from core.runtime.db import connect
    from core.services.chat_flow_preferences import get_chat_flow_state
    from core.services.message_feedback import registrer_jarvis_reaktion
    sid = str(args.get('_runtime_session_id') or '')
    uid = str(args.get('_runtime_user_id') or '')
    rid = str(args.get('_runtime_turn_id') or '')
    if not sid or not uid or not rid:
        return {'status': 'error', 'error': 'authenticated visible turn required'}
    if not get_chat_flow_state(f'user:{uid}')['message_reactions_enabled']:
        return {'status': 'disabled'}
    with connect() as conn:
        # Bind to this run's start, not a later message arriving during tools.
        run = conn.execute(
            "SELECT started_at FROM visible_runs WHERE run_id = ? AND session_id = ? "
            "AND user_id = ? AND status = 'running' AND finished_at = '' "
            "AND tool_scope IN ('chat', 'code')", (rid, sid, uid),
        ).fetchone()
        if run is None:
            return {'status': 'error', 'error': 'active Chat/Code turn required'}
        target = conn.execute(
            "SELECT message_id FROM chat_messages WHERE session_id = ? AND role = 'user' "
            "AND user_id = ? AND julianday(created_at) <= julianday(?) "
            "ORDER BY julianday(created_at) DESC, rowid DESC LIMIT 1",
            (sid, uid, run['started_at']),
        ).fetchone()
    if target is None:
        return {'status': 'error', 'error': 'no authenticated user message for this turn'}
    result = registrer_jarvis_reaktion(message_id=target['message_id'], session_id=sid,
                                       scope_user_id=uid, reaction=args.get('reaction', ''))
    # Besked-id'et følger med ud, så strømmen kan sende reaktionen til den
    # rigtige boble med det samme i stedet for at vente på næste poll.
    if isinstance(result, dict):
        result.setdefault('message_id', str(target['message_id']))
    return result


MESSAGE_REACTION_TOOL_DEFINITIONS = [{
    'type': 'function', 'function': {
        'name': 'react_to_message',
        'description': (
            'Optionally express one emoji on the user message preceding this Chat/Code turn. '
            'Call it as soon as your reaction is clear — early in the turn, not as a closing gesture. '
            'Sometimes the reaction IS the answer: a joke, a plain statement or a thanks needs no text block. '
            'Use sparingly when it naturally adds expression; skip it when it would be decoration. '
            'No reaction is valid. Empty string retracts your expression. This is not human feedback, '
            'consent, task approval or learning evidence. Never start another turn merely to react.'
        ),
        'parameters': {'type': 'object', 'properties': {
            'reaction': {'type': 'string', 'maxLength': 32,
                         'description': 'One supported emoji, such as 😄, 🤔, 🙏, or empty to retract.'},
        }, 'required': ['reaction'], 'additionalProperties': False},
    },
}]
MESSAGE_REACTION_TOOL_HANDLERS = {'react_to_message': react_to_message}
