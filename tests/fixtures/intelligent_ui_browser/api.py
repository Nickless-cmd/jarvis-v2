import ctypes, errno, json, os, re, sys
from urllib.request import Request, urlopen
sys.path.insert(0, '/repo')
import socket
_orig_lookup=socket.getaddrinfo
_orig_connect=socket.socket.connect
def _local_lookup(host,*args,**kwargs):
    if host not in ('127.0.0.1','localhost',None): raise socket.gaierror('fixture denies non-local name')
    return _orig_lookup(host,*args,**kwargs)
def _local_connect(sock,address):
    if isinstance(address,tuple) and address[0] == '127.0.0.1' and address[1] in (18099,18100): return _orig_connect(sock,address)
    if isinstance(address,str) and address.startswith('/sandbox/'): return _orig_connect(sock,address)
    raise PermissionError('fixture denies non-local socket')
socket.getaddrinfo=_local_lookup
socket.socket.connect=_local_connect
lib=ctypes.CDLL('libseccomp.so.2',use_errno=True)
lib.seccomp_init.argtypes=[ctypes.c_uint32]; lib.seccomp_init.restype=ctypes.c_void_p
lib.seccomp_syscall_resolve_name.argtypes=[ctypes.c_char_p]; lib.seccomp_syscall_resolve_name.restype=ctypes.c_int
lib.seccomp_rule_add.argtypes=[ctypes.c_void_p,ctypes.c_uint32,ctypes.c_int,ctypes.c_uint]; lib.seccomp_rule_add.restype=ctypes.c_int
lib.seccomp_load.argtypes=[ctypes.c_void_p]; lib.seccomp_load.restype=ctypes.c_int
ctx=lib.seccomp_init(0x7fff0000); assert ctx
for name in (b'execve',b'execveat'):
    n=lib.seccomp_syscall_resolve_name(name); assert n >= 0
    assert lib.seccomp_rule_add(ctx,0x00050000 | errno.EPERM,n,0)==0
assert lib.seccomp_load(ctx)==0
from core.runtime import db_core
db_core.DB_PATH = '/sandbox/home/.jarvis-v2/state/jarvis.db'
from pathlib import Path
db_core.DB_PATH=Path(db_core.DB_PATH)
from core.runtime.db import init_db
init_db()
from core.services import visible_runs as vr, visible_followup as vf
from core.services.visible_model_types import VisibleModelDelta, VisibleModelResult, VisibleModelStreamDone, VisibleModelToolCalls
from core.services.visible_followup_events import FollowupDelta, FollowupDone

def fake_stream(**kwargs):
    if os.environ.get('FIXTURE_SELECTED_SURFACE') == '1':
        message = kwargs['message']
        # Synthetic model boundary: record every invocation, not only the HTTP sends.
        with open('/sandbox/row54-model-calls.jsonl', 'a') as log:
            log.write(json.dumps({'kind': 'stream', 'message': message}) + '\n')
        if 'ROW54 hvilken flade valgte jeg?' in message:
            match = re.fullmatch(r'\[valgt flade: id=([A-Za-z0-9_-]{32}) rev=(\d+) run=([^ \n]+) blok=\d+ \[\d+,\d+\) sha=[0-9a-f]{12}\]\nROW54 hvilken flade valgte jeg\?', message)
            result = f'ROW54 valgt ID {match[1]}, revision {match[2]}, run {match[3]}' if match else 'ROW54 reference mangler'
        elif 'ROW54 uden nyt valg' in message:
            result = 'ROW54 ingen reference' if message == 'ROW54 uden nyt valg' else 'ROW54 reference blev genbrugt'
        else:
            result = None
        if result is not None:
            yield VisibleModelDelta(delta=result)
            yield VisibleModelStreamDone(VisibleModelResult(result, 3, 2, 0))
            return
    if os.environ.get('FIXTURE_PAUSE_APPROVAL') == '1':
        args = json.dumps({'routine_id': Path('/sandbox/routine-id').read_text()})
        yield VisibleModelToolCalls([{'id': 'fixture-native-call', 'type': 'function',
                                     'function': {'name': 'prepare_routine_pause', 'arguments': args}}])
        yield VisibleModelStreamDone(VisibleModelResult('', 3, 2, 0))
        return
    card = os.environ.get('FIXTURE_REGISTERED_CARD')
    if card:
        name = 'list_side_tasks' if card == 'side_tasks' else 'list_my_routines'
        yield VisibleModelToolCalls([{'id': 'fixture-native-call', 'type': 'function',
                                     'function': {'name': name, 'arguments': '{}'}}])
        yield VisibleModelStreamDone(VisibleModelResult('', 3, 2, 0))
        return
    req=Request('http://127.0.0.1:18100/api/chat', data=b'{}', headers={'Content-Type':'application/json'})
    parts=[]
    with urlopen(req, timeout=5) as response:
        for raw in response:
            item=json.loads(raw); delta=item.get('message',{}).get('content','')
            if delta: parts.append(delta); yield VisibleModelDelta(delta=delta)
    yield VisibleModelStreamDone(result=VisibleModelResult(text=''.join(parts),input_tokens=3,output_tokens=2,cost_usd=0))

def fake_followup(**kwargs):
    if os.environ.get('FIXTURE_SELECTED_SURFACE') == '1':
        with open('/sandbox/row54-model-calls.jsonl', 'a') as log:
            log.write(json.dumps({'kind': 'followup'}) + '\n')
    result='Fixture answer ready.'
    if os.environ.get('FIXTURE_RENDER_FAILURE') == '1' and os.environ.get('FIXTURE_LATE_RENDER_FAILURE') != '1':
        # The bounded same-turn repair round: a text alternative carrying the same facts.
        result = ('Tekstalternativ: Fixture overblik - Fixture total: 42 - Fixture færdig'
                  if os.environ.get('FIXTURE_BOX') == '1' else 'Tekstalternativ: Fixture total: 42')
    yield FollowupDelta(delta=result)
    yield FollowupDone(text=result)
if os.environ.get('FIXTURE_REGISTERED_CARD') == 'side_tasks':
    from core.services import side_tasks
    side_tasks.list_open = lambda: [
        {'owner_user_id': 'probe-owner', 'title': 'Fixture sideopgave', 'status': 'queued',
         'prompt': 'FIXTURE_TASK_SECRET'},
        {'owner_user_id': 'foreign-owner', 'title': 'FIXTURE_FOREIGN_SECRET', 'status': 'queued'},
    ]
vr.stream_visible_model=fake_stream
vf.stream_visible_followup=fake_followup
from core.services import experience_substrate, assembly_prewarm
experience_substrate.warm_embedder=lambda: False
assembly_prewarm.start_prewarm_loop=lambda: False
from apps.api.jarvis_api.app import app as jarvis_app
import uvicorn

if os.environ.get('FIXTURE_RENDER_ACK') == '1':
    import time
    from apps.api.jarvis_api.routes import chat_stream_v2 as ack_route
    def trace(kind):
        with open('/sandbox/ack-asgi.jsonl', 'a') as log:
            log.write(json.dumps({'at': time.monotonic(), 'kind': kind}) + '\n')
    original_scope = ack_route._verified_render_scope
    def traced_scope(*args, **kwargs):
        trace('scope_start')
        try: return original_scope(*args, **kwargs)
        finally: trace('scope_end')
    ack_route._verified_render_scope = traced_scope
    broker = ack_route._render_ack_connections
    original_record, original_close = broker.record, broker.close
    def traced_record(*args, **kwargs):
        trace('record_start')
        try: return original_record(*args, **kwargs)
        finally: trace('record_end')
    def traced_close(*args, **kwargs):
        trace('close')
        return original_close(*args, **kwargs)
    broker.record, broker.close = traced_record, traced_close

async def app(scope, receive, send):
    if (os.environ.get('FIXTURE_CATALOG_UNKNOWN_SERVER') == '1' and scope.get('type') == 'http'
            and (re.fullmatch(r'/chat/sessions/[^/]+', scope.get('path', ''))
                 or scope.get('path') == '/chat/stream/v2')):
        # Scenarie 90: serveren leverer en ukendt katalogversion. Omskrivningen
        # ligger her og ikke i browseren, saa klienten modtager den aegte version.
        # Historik leveres normalt gzip-komprimeret til Chromium. Bed om JSON
        # uden kompression, så versionen omskrives i både historik og SSE.
        scope = {**scope, 'headers': [(k, v) for k, v in scope.get('headers', [])
                                      if k.lower() != b'accept-encoding']}
        start, pending = {}, b''
        pattern = re.compile(rb'("catalog_version":\s*)1(?=\s*[,}])')

        async def rewritten_send(message):
            nonlocal pending
            if message['type'] == 'http.response.start':
                start.update(message)
                headers = [(k, v) for k, v in start.get('headers', []) if k.lower() != b'content-length']
                await send({**start, 'headers': headers})
                return
            if message['type'] != 'http.response.body':
                return await send(message)
            pending += message.get('body', b'')
            if message.get('more_body'):
                # SSE frames are separated by a blank line; a JSON token never
                # spans two frames, so rewriting whole frames is enough and the
                # stream reaches the browser while the run is still producing.
                cut = pending.rfind(b'\n\n')
                if cut < 0:
                    return
                frame, pending = pending[:cut + 2], pending[cut + 2:]
                await send({'type': 'http.response.body',
                            'body': pattern.sub(rb'\g<1>999', frame), 'more_body': True})
                return
            body = pattern.sub(rb'\g<1>999', pending)
            pending = b''
            await send({'type': 'http.response.body', 'body': body, 'more_body': False})

        await jarvis_app(scope, receive, rewritten_send)
        return
    # Optional synthetic diagnostics: no headers, body, nonce or identifiers.
    if os.environ.get('FIXTURE_RENDER_ACK') != '1' or scope.get('path') != '/chat/render-ack':
        return await jarvis_app(scope, receive, send)
    import time
    def note(kind, **fields):
        with open('/sandbox/ack-asgi.jsonl', 'a') as log:
            log.write(json.dumps({'at': time.monotonic(), 'kind': kind, **fields}) + '\n')
    note('start')
    async def observed_receive():
        note('receive_wait')
        message = await receive()
        note('receive', type=message['type'], size=len(message.get('body', b'')), more=message.get('more_body', False))
        return message
    async def observed_send(message):
        if message['type'] == 'http.response.start':
            if os.environ.get('FIXTURE_SLOW_ACK') == '1' and message['status'] == 204:
                import asyncio
                await asyncio.sleep(3)
            note('response', status=message['status'])
        await send(message)
    await jarvis_app(scope, observed_receive, observed_send)

uvicorn.run(app,host='127.0.0.1',port=18099,log_level='warning')
