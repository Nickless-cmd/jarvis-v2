from core.tools.surface_tools import _exec_vaelg_flade

def test_capability_discovery_is_bounded_and_does_not_count_as_a_choice(monkeypatch):
 calls=[]
 monkeypatch.setattr('core.services.flade_adoption.noter_valg',lambda **kw:calls.append(kw))
 out=_exec_vaelg_flade({'opgave':'catalog','fladetype':'box'})
 assert 'columns' in out['text'] and 'spans' in out['text']
 assert 'blok' not in out and not calls
 out=_exec_vaelg_flade({'opgave':'catalog'})
 assert 'box' in out['types'] and 'tabs' in out['types']
 assert 'html' not in out['types'] and 'tool' not in out['types']
 assert _exec_vaelg_flade({'opgave':'catalog','fladetype':'html'})['status']=='unavailable'


def test_catalog_covers_every_available_type_without_hidden_html_recipe():
 for typ in _exec_vaelg_flade({'opgave':'catalog'})['types']:
  result=_exec_vaelg_flade({'opgave':'catalog','fladetype':typ})
  assert result['status']=='ok' and result['text'].startswith(typ+' {')
  assert 'html {' not in result['text']

