"""Kør serverens EGEN translate_to_v2 på en syntetisk legacy-strøm og udskriv hvad der faktisk går på ledningen."""
import asyncio, json, sys
sys.path.insert(0, '.')
from core.services.visible_runs_sse_v2 import translate_to_v2
RUN = 'visible-x'
def ev(name, **p): return f"event: {name}\ndata: {json.dumps({'run_id': RUN, **p}, ensure_ascii=False)}\n\n"
def tool(tid, name='bash'): return [
    ev('working_step', type='working_step', action=name, tool_id=tid, er_vaerktoej=True, status='running', detail='k'),
    ev('capability', capability_id=tid, capability_name=name, status='executed', result_text='ok', type='capability'),
    ev('working_step', type='working_step', action=name, tool_id=tid, er_vaerktoej=True, status='done'),
]
def rc(*ids): return ev('round_complete', round_id=ids[0], tool_use_ids=list(ids))
SCEN = {
 'A: tænk, tekst, kald, (runde 2) tænk, kald, kald (parallelle), (runde 3) tænk, svar': (
   [ev('run', status='started'), ev('reasoning_delta', delta='tænker 1'), ev('delta', delta='Jeg læser filen. ', phase=None)]
   + tool('c0') + [rc('c0'),
   ev('working_step', type='working_step', action='thinking', detail='Tænker videre · runde 2', status='running'),
   ev('reasoning_delta', delta='tænker 2')] + tool('c1') + tool('c2') + [rc('c1', 'c2'),
   ev('working_step', type='working_step', action='thinking', detail='Tænker videre · runde 3', status='running'),
   ev('reasoning_delta', delta='tænker 3'), ev('delivery_committed'), ev('delta', delta='Færdigt.', phase='final_answer', delivery='terminal'), ev('done', status='completed')]),
 'B: to runder uden tekst imellem': (
   [ev('run', status='started'), ev('reasoning_delta', delta='t1')] + tool('c0') + [rc('c0'),
   ev('working_step', type='working_step', action='thinking', detail='Tænker videre · runde 2', status='running')] + tool('c1') + [rc('c1'),
   ev('delivery_committed'), ev('delta', delta='ok', phase='final_answer', delivery='terminal'), ev('done', status='completed')]),
}
SCEN['C: tekst før første kald, så parallelle kald, så svar'] = (
   [ev('run', status='started'), ev('delta', delta='Jeg ser på det. ', phase=None)] + tool('c0') + tool('c1') + [rc('c0', 'c1'),
   ev('delivery_committed'), ev('delta', delta='ok', phase='final_answer', delivery='terminal'), ev('done', status='completed')])
SCEN['D: kun tænkning og svar (ingen kald)'] = (
   [ev('run', status='started'), ev('reasoning_delta', delta='t'), ev('delivery_committed'), ev('delta', delta='svar', phase='final_answer', delivery='terminal'), ev('done', status='completed')])
async def gen(items):
    for i in items: yield i
async def main():
    ud = {}
    for navn, items in SCEN.items():
        ud[navn] = []
        async for frame in translate_to_v2(gen(items), run_id=RUN, ping_interval_s=999):
            lines = frame.strip().split('\n'); name = lines[0].replace('event: ', ''); data = json.loads(lines[1][6:]) if len(lines) > 1 and lines[1].startswith('data: ') else {}
            if name in ('ping',): continue
            ud[navn].append(data)
    json.dump(ud, open(sys.argv[1], 'w'), ensure_ascii=False)
asyncio.run(main())
