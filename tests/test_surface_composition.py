import json
from copy import deepcopy
import pytest
from core.tools.surface_tools import _exec_vaelg_flade

A={'type':'stats','items':[{'label':'RAM','value':'24 GiB'}]}
B={'type':'keyvalue','items':[{'key':'Kilde','value':'Fixture'}]}
def box(): return {'children':[deepcopy(A),deepcopy(B)],'retning':'grid','layout':{'columns':2,'spans':[1,1]}}

def test_builds_composition_without_promoting_or_reordering_children():
 out=_exec_vaelg_flade({'opgave':'compose','indhold':box()})
 assert out['valg']=='box'
 data=json.loads(out['blok'].split('\n')[1])
 assert [x['type'] for x in data['children']]==['stats','keyvalue']
 assert data['layout']=={'columns':2,'spans':[1,1]}
 assert out['blok'] in out['text']

def test_builds_tabs_through_same_guard():
 out=_exec_vaelg_flade({'opgave':'compose','indhold':{'type':'tabs','tabs':[{'label':'A','children':[A]},{'label':'B','children':[B]}]}})
 assert out['valg']=='tabs' and 'blok' in out

@pytest.mark.parametrize('bad',[{}, {'children':[A]}, {'type':'html','html':'<p>x</p>','children':[A,B]}, {'children':[A,{'type':'unknown'}]}, {'children':[A,{'type':'tool','tool':'execute','label':'Run','arguments':{}}]}, {'children':[A,{'type':'box','children':[{'type':'html','html':'<p>x</p>'}]}]}, {'children':[A]*13}])
def test_invalid_or_authority_bypassing_compositions_never_build(bad):
 out=_exec_vaelg_flade({'opgave':'compose','antal':9,'indhold':bad})
 assert 'blok' not in out
 assert out['valg']=='prosa'

def test_already_shown_never_builds_again():
 out=_exec_vaelg_flade({'opgave':'compose','allerede_vist':True,'indhold':box()})
 assert out['valg']=='prosa' and 'blok' not in out

def test_composition_respects_child_type_opt_out(monkeypatch):
 monkeypatch.setattr('core.identity.workspace_context.current_user_id',lambda:'owner-a')
 monkeypatch.setattr('core.services.message_feedback.flade_praeferencer_for_bruger',lambda **kw:{'pr_type':{'stats':{'up':0,'down':3}},'fravalgte':['stats'],'foretrukne':[]})
 out=_exec_vaelg_flade({'opgave':'compose','indhold':box()})
 assert out['valg']=='prosa' and 'blok' not in out



def test_nested_depth_is_rejected_before_recursive_schema_validation(monkeypatch):
 def tabs(child): return {'type':'tabs','tabs':[{'label':'A','children':[child]},{'label':'B','children':[B]}]}
 data=tabs(tabs(tabs(tabs(A))))
 out=_exec_vaelg_flade({'opgave':'compose','indhold':data})
 assert out['valg']=='prosa' and 'blok' not in out

@pytest.mark.parametrize('bad',[{'type':'tabs','tabs':[None,None]},{'type':'tabs','tabs':[{'label':'A','children':[A]*9},{'label':'B','children':[B]}]}])
def test_malformed_tab_containers_remain_bounded(bad):
 out=_exec_vaelg_flade({'opgave':'compose','indhold':bad})
 assert out['valg']=='prosa' and 'blok' not in out

def test_tab_label_limit_is_explicit_and_never_silently_truncated():
 out=_exec_vaelg_flade({'opgave':'compose','indhold':{'type':'tabs','tabs':[{'label':'x'*61,'children':[A]},{'label':'B','children':[B]}]}})
 assert out['valg']=='prosa' and 'blok' not in out
 assert '60' in _exec_vaelg_flade({'opgave':'catalog','fladetype':'tabs'})['text']
