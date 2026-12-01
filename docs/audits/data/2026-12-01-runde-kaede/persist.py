import json, sys
sys.path.insert(0, '.')
from core.services.visible_content_phases import WorkContentProjection
p = WorkContentProjection()
p.add_thinking('t1'); p.add_text('Jeg læser filen. ')
c0 = {'id': 'c0', 'function': {'name': 'bash', 'arguments': {}}}
p.announce_tool(c0); p.settle_tools([c0], [{'tool_use_id': 'c0', 'content': 'ok'}])
p.add_thinking('t2')
c1 = {'id': 'c1', 'function': {'name': 'bash', 'arguments': {}}}; c2 = {'id': 'c2', 'function': {'name': 'bash', 'arguments': {}}}
p.announce_tool(c1); p.announce_tool(c2); p.settle_tools([c1, c2], [{'tool_use_id': 'c1', 'content': 'ok'}, {'tool_use_id': 'c2', 'content': 'ok'}])
p.add_thinking('t3'); p.add_text('Færdigt.')
print(json.dumps([{k: v for k, v in b.items() if k in ('type', 'id', 'tool_use_id', 'phase')} for b in p.snapshot()], ensure_ascii=False))
