"""Offline audit: real accounting functions, isolated in-memory SQL only."""
import contextlib, json, sqlite3, sys
from types import SimpleNamespace
from unittest.mock import patch
from core.costing import ledger
from core.services.visible_run_cost import bogfoer_koerslens_omkostning
from core.services.llm_pricing import compute_cost_usd
c=sqlite3.connect(':memory:');c.row_factory=sqlite3.Row
cols=['lane','provider','model','input_tokens','output_tokens','cost_usd','cache_hit_tokens','cache_miss_tokens','reasoning_tokens','user_id','run_id','request_id','created_at','attempt_id','producer','purpose','provider_request_id']
c.execute('CREATE TABLE costs ('+', '.join(cols)+')')
@contextlib.contextmanager
def connect():
 yield c
usage=dict(input_tokens=10000,output_tokens=1000,cache_hit_tokens=9000,cache_miss_tokens=1000)
run=SimpleNamespace(run_id='audit-synthetic',lane='visible',provider='deepseek',model='deepseek-v4-flash')
# Avoid runtime observations; provider transport is never invoked.
with patch.object(ledger,'connect',connect), patch.dict(sys.modules,{'core.services.central_llm_egress':SimpleNamespace(observe=lambda **kw:None)}):
 ledger.record_cost(lane='agentic_round',provider=run.provider,model=run.model,run_id=run.run_id,**usage)
 bogfoer_koerslens_omkostning(run,**usage)
 bogfoer_koerslens_omkostning(run,input_tokens=0,output_tokens=0,cache_hit_tokens=0,cache_miss_tokens=0)
rows=[dict(r) for r in c.execute('SELECT lane,input_tokens,output_tokens,cost_usd FROM costs')]
print(json.dumps({'synthetic':True,'real_functions':['core.costing.ledger.record_cost','core.services.visible_run_cost.bogfoer_koerslens_omkostning'],'database':':memory:','provider_calls':0,'rows':rows,'round_plus_summary_cost_ratio':(rows[0]['cost_usd']+rows[1]['cost_usd'])/rows[0]['cost_usd'],'zero_token_control_cost':rows[2]['cost_usd'],'limit':'Shows accounting behavior for supplied totals, not proof a production run counted identical provider usage twice or was billed twice.'},indent=2))
