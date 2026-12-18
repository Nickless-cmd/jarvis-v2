"""Raekke 54: valgt, autoriseret flade som kompakt serververificeret reference."""
import ast
import pathlib
import socket

import pytest

from core.services import selected_surface_ref as ssr
from core.services.flade_surface_provenance import SurfaceProvenance
from core.services.run_stream_locator import RunStreamLocation

SRC = 'hej verden hemmelig tekst'
RUN, SID = 'run-1', 'surf-1'


def _loc(session):
    return lambda run: RunStreamLocation(run, session, 'running', 'api', True, '')


@pytest.fixture
def prov(monkeypatch):
    p = SurfaceProvenance()
    assert p.remember(RUN, SID, SRC)
    assert p.bind(RUN, RUN, SRC, [{'surface_id': SID, 'revision': 1, 'start': 0, 'end': len(SRC)}],
                  [{'surface_id': SID, 'revision': 1, 'block_index': 2, 'start': 0, 'end': len(SRC)}])
    import core.services.flade_surface_provenance as mod
    monkeypatch.setattr(mod, 'provenance', p)
    monkeypatch.setattr('core.services.run_stream_locator.locate_run', _loc('s1'))
    return p


SEL = {'run_id': RUN, 'surface_id': SID, 'revision': 1, 'block_index': 2, 'start': 0, 'end': len(SRC)}


def test_verified_reference_is_compact_and_has_no_content(prov):
    ref = ssr.resolve_selected_surface(SEL, 's1')
    assert ref.startswith('[valgt flade: id=surf-1 rev=1 run=run-1 blok=2')
    assert len(ref) < 200 and '\n' not in ref
    assert 'hemmelig' not in ref and SRC not in ref
    assert prov.verified_digest(RUN, SEL)[:12] in ref


def test_other_session_is_refused(prov):
    assert ssr.resolve_selected_surface(SEL, 'andens-session') is None


@pytest.mark.parametrize('patch', [{'start': 1}, {'block_index': 9}, {'revision': 2}, {'surface_id': 'ukendt'},
                                   {'run_id': 'andet'}, {'end': True}, {'revision': -1}, {'surface_id': 'a b\n'}])
def test_forged_or_unknown_coordinates_refused(prov, patch):
    assert ssr.resolve_selected_surface({**SEL, **patch}, 's1') is None


@pytest.mark.parametrize('bad', [None, 'x', [], {}, {'run_id': RUN}])
def test_malformed_selection_refused(prov, bad):
    assert ssr.resolve_selected_surface(bad, 's1') is None


def test_apply_prepends_only_when_proven(prov):
    assert ssr.apply_selected_surface('spoergsmaal', SEL, 's1').endswith('\nspoergsmaal')
    assert ssr.apply_selected_surface('spoergsmaal', SEL, 'fremmed') == 'spoergsmaal'
    assert ssr.apply_selected_surface('spoergsmaal', None, 's1') == 'spoergsmaal'


def test_apply_never_raises(prov, monkeypatch):
    monkeypatch.setattr(ssr, 'resolve_selected_surface', lambda *a: 1 / 0)
    assert ssr.apply_selected_surface('m', SEL, 's1') == 'm'


def test_resolution_makes_no_network_or_model_call(prov, monkeypatch):
    def boom(*a, **k):
        raise AssertionError('netvaerkskald ved valg')
    monkeypatch.setattr(socket.socket, 'connect', boom)
    assert ssr.resolve_selected_surface(SEL, 's1')


def test_module_imports_no_model_or_provider_code():
    tree = ast.parse(pathlib.Path(ssr.__file__).read_text())
    names = {n.module or '' for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | \
            {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert names <= {'__future__', 're', 'core.services.run_stream_locator', 'logging',
                     'core.services.flade_surface_provenance'}


def test_route_wires_reference_only_into_send_path():
    src = pathlib.Path('apps/api/jarvis_api/routes/chat_stream_v2.py').read_text()
    assert src.count('apply_selected_surface') == 2  # import + ét kald i chat_stream_v2
    assert 'selected_surface' not in pathlib.Path('apps/api/jarvis_api/routes/chat_run_streams.py').read_text()
    assert 'selected_surface: dict | None = None' in pathlib.Path('apps/api/jarvis_api/routes/chat.py').read_text()


def test_identity_only_selection_resolves_server_coordinates(prov):
    identity = {key: SEL[key] for key in ('run_id', 'surface_id', 'revision')}
    assert ssr.resolve_selected_surface(identity, 's1') == ssr.resolve_selected_surface(SEL, 's1')
    assert ssr.resolve_selected_surface(identity, 'foreign') is None
