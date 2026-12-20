import pytest
from core.services.jarvis_ui_guard import _diagnosticér

CHILD={'type':'callout','body':'Underbygget resultat'}
@pytest.mark.parametrize('layout',[{'columns':0},{'columns':4},{'columns':True},{'columns':2,'spans':[1]},{'columns':2,'spans':[1,3]},{'columns':2,'spans':[True,1]},{'columns':2,'width':'999vw'},'grid'])
def test_invalid_layout_fails_honestly(layout):
 assert _diagnosticér({'type':'box','retning':'grid','layout':layout,'children':[CHILD,CHILD]})[0]=='død'

def test_layout_requires_grid_and_preserves_legacy_boxes():
 assert _diagnosticér({'type':'box','children':[CHILD]})[0]=='ok'
 assert _diagnosticér({'type':'box','layout':{'columns':2},'children':[CHILD,CHILD]})[0]=='død'
 assert _diagnosticér({'type':'box','retning':'grid','layout':{'columns':3,'spans':[3,2]},'children':[CHILD,CHILD]})[0]=='ok'

def test_explicit_layout_cannot_silently_drop_a_child():
 assert _diagnosticér({'type':'box','retning':'grid','layout':{'columns':2,'spans':[1,1]},'children':[CHILD,{'type':'unknown'}]})[0]=='død'

def test_explicit_layout_rejects_invalid_nested_tab_child():
 tabs={'type':'tabs','tabs':[{'label':'A','children':[CHILD,{'type':'unknown'}]},{'label':'B','children':[CHILD]}]}
 assert _diagnosticér({'type':'box','retning':'grid','layout':{'columns':1},'children':[tabs]})[0]=='død'
