"""ÉT ægte modelkald gennem den RIGTIGE rute (POST /chat/stream/v2, med lifespan/bootstrap, auth og persistens), runtime-services slået fra
som i jarvis-api-enheden. Køres INDE I bwrap med HOME=<sandbox> (trace_run.sh). Skriver legacy-ligt ikke: kun SSE v2 + persisteret."""
import json, os, sqlite3, sys, time
os.environ['JARVIS_ENABLE_RUNTIME_SERVICES'] = '0'
out = sys.argv[1]; os.makedirs(out, exist_ok=True)
sb = os.environ['HOME']; assert sb.startswith('/media/projects/.claude-trace')
PROMPT = 'Brug bash-værktøjet til at køre kommandoen `echo hej`. Skriv derefter præcis ét ord som svar: færdig.'
from fastapi.testclient import TestClient
from apps.api.jarvis_api.app import app
frames = []; t0 = time.monotonic()
with TestClient(app, base_url='http://127.0.0.1') as c:
    rs = c.post('/chat/sessions', json={'title': 'trace-sandbox'}); print('session', rs.status_code)
    sid = (rs.json().get('id') or rs.json().get('session_id') or (rs.json().get('session') or {}).get('id')) if rs.status_code < 300 else ''
    body = {'session_id': sid, 'message': PROMPT, 'approval_mode': 'trust', 'thinking_mode': 'think', 'mode': 'code', 'surface': 'desk'}
    with c.stream('POST', '/chat/stream/v2', json=body, headers=json.loads(os.environ.get('TRACE_HEADERS', '{}'))) as r:
        print('status', r.status_code)
        if r.status_code != 200:
            print(r.read()[:300]); sys.exit(2)
        buf = ''
        for chunk in r.iter_text():
            buf += chunk
            while '\n\n' in buf:
                f, buf = buf.split('\n\n', 1)
                frames.append({'t': round(time.monotonic() - t0, 3), 'raw': f + '\n\n'})
with open(os.path.join(out, 'sse_v2.jsonl'), 'w') as f:
    for r in frames: f.write(json.dumps(r, ensure_ascii=False) + '\n')
cn = sqlite3.connect(f'{sb}/.jarvis-v2/state/jarvis.db')
rows = cn.execute("select id, role, content, content_json from chat_messages order by rowid").fetchall()
json.dump([{'id': r[0], 'role': r[1], 'content': r[2], 'content_json': json.loads(r[3]) if r[3] else None} for r in rows],
          open(os.path.join(out, 'persisteret.json'), 'w'), ensure_ascii=False, indent=1)
print('frames', len(frames), 'beskeder', len(rows), 'sek', round(time.monotonic() - t0, 1))
