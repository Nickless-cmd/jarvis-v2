"""Én serverproces til kvitteringstestene: ``python <fil> <kodetræ> <kommando>``.

Køres som selvstændigt script, så ``core``/``apps`` hentes fra det angivne
kodetræ (også en ældre commit) og intet i hukommelsen deles mellem kald.
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(ROOT))

from core.runtime import db_core  # noqa: E402

# Må aldrig kunne ramme den rigtige database.
assert db_core.DB_PATH.is_relative_to(Path(os.environ['HOME'])), db_core.DB_PATH
assert Path(db_core.__file__).is_relative_to(ROOT), db_core.__file__

TOOL = {'type': 'tool', 'tool': 'weather', 'arguments': {'location': 'A'}, 'label': 'Hent'}


def seed():
    from core.runtime.db import init_db
    init_db()
    content = '```jarvis-ui\n' + json.dumps({'type': 'box', 'children': [TOOL]}) + '\n```'
    with db_core.connect() as conn:
        conn.execute("INSERT INTO chat_sessions (session_id, title, created_at, updated_at) "
                     "VALUES ('c1', 't', 'now', 'now')")
        conn.execute("INSERT INTO chat_messages (message_id, session_id, role, content, user_id, "
                     "workspace_name, created_at) VALUES ('m1', 'c1', 'assistant', ?, 'owner', 'ws', 'now')",
                     (content,))


def press(revision, behaviour):
    """Et tryk gennem HTTP-ruten; kun værktøjet og brugeridentiteten er stubbet."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.routes import flade_deferred_turn as route
    calls = []

    def execute(name, arguments):
        calls.append(name)
        print('EXECUTED', flush=True)
        if behaviour == 'die':
            os._exit(9)  # processen dør midt i værktøjskaldet
        if behaviour == 'timeout':
            raise TimeoutError('effect may have happened')
        return {'status': 'ok'}

    route._current_user_id = lambda: 'owner'
    route._current_workspace = lambda: 'ws'
    route._kraev_adgang = lambda _: None
    route.get_tool_definitions = lambda scope=None: [{'function': {'name': 'weather'}}]
    route.execute_tool = execute
    app = FastAPI()
    app.include_router(route.router)
    client = TestClient(app)
    from core.services import flade_action_receipt as _receipts
    _receipts.migrate()
    manifest = client.post('/chat/flade/action-manifest', json={
        'conversationId': 'c1', 'sourceMessageId': 'm1', 'widgetInstanceId': 'discovery'}).json()
    answer = client.post('/chat/flade/deferred-turn', json={
        'address': {'conversationId': 'c1', 'sourceMessageId': 'm1',
                    'widgetInstanceId': manifest['actions'][0]['id'], 'contentRevision': revision},
        'tool': 'weather', 'arguments': TOOL['arguments']}).json()
    print('RESULT', json.dumps({'answer': answer, 'calls': len(calls)}), flush=True)


command = sys.argv[2]
if command == 'seed':
    seed()
elif command == 'start':
    import apps.api.jarvis_api.app  # noqa: F401  (det uvicorn importerer)
elif command == 'start-broken':
    from core.services import flade_action_receipt

    def broken():
        raise RuntimeError('synthetic migration failure')

    flade_action_receipt.migrate = broken
    import apps.api.jarvis_api.app  # noqa: F401
    print('STARTED', flush=True)
elif command == 'press':
    if sys.argv[5] == 'startup':
        import apps.api.jarvis_api.app  # noqa: F401
    press(int(sys.argv[3]), sys.argv[4])
