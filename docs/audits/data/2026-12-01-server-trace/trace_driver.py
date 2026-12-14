"""ÉT afgrænset ægte modelkald gennem den rigtige kæde (start_visible_run → legacy-events → translate_to_v2), optaget i hvert led.
Køres INDE I bwrap med HOME=<sandbox> (se trace_run.sh). Skriver i <out>: legacy.jsonl, sse_v2.jsonl, persisteret.json, meta.json."""
import asyncio, json, os, sqlite3, sys, time
out = sys.argv[1]
os.makedirs(out, exist_ok=True)
sb = os.environ['HOME']
assert sb.startswith('/media/projects/.claude-trace'), 'sandbox-HOME forventet'
from core.runtime.bootstrap import ensure_runtime_dirs
from core.runtime.db import init_db
from core.identity.workspace_bootstrap import ensure_default_workspace
ensure_runtime_dirs(); init_db(); ensure_default_workspace()
from core.runtime.config import JARVIS_HOME
assert str(JARVIS_HOME).startswith(sb)
from core.services.visible_runs import start_visible_run
from core.services.visible_runs_sse_v2 import translate_to_v2
PROMPT = sys.argv[2] if len(sys.argv) > 2 else ('Brug bash-værktøjet til at køre kommandoen `echo hej`. Skriv derefter præcis ét ord som svar: færdig.')
t0 = time.monotonic()
legacy, v2 = [], []
async def main():
    async def tee(src):
        async for chunk in src:
            legacy.append({'t': round(time.monotonic() - t0, 3), 'raw': chunk})
            yield chunk
    it = start_visible_run(message=PROMPT, session_id=None, approval_mode='trust', thinking_mode='think',
                           provider_override='deepseek', model_override='deepseek-reasoner', origin='trace-sandbox')
    async for frame in translate_to_v2(tee(it), run_id='', ping_interval_s=999):
        v2.append({'t': round(time.monotonic() - t0, 3), 'raw': frame})
asyncio.run(asyncio.wait_for(main(), timeout=240))
for navn, data in (('legacy.jsonl', legacy), ('sse_v2.jsonl', v2)):
    with open(os.path.join(out, navn), 'w') as f:
        for r in data: f.write(json.dumps(r, ensure_ascii=False) + '\n')
c = sqlite3.connect(f'{sb}/.jarvis-v2/state/jarvis.db')
rows = c.execute("select id, role, content, content_json from chat_messages order by rowid").fetchall()
json.dump([{'id': r[0], 'role': r[1], 'content': r[2], 'content_json': json.loads(r[3]) if r[3] else None} for r in rows],
          open(os.path.join(out, 'persisteret.json'), 'w'), ensure_ascii=False, indent=1)
json.dump({'prompt': PROMPT, 'legacy_frames': len(legacy), 'v2_frames': len(v2), 'sekunder': round(time.monotonic() - t0, 1)}, open(os.path.join(out, 'meta.json'), 'w'))
print('frames legacy', len(legacy), 'v2', len(v2), 'beskeder', len(rows))
