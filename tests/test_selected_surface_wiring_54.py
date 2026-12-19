"""Raekke 54: klient->server-wiring og at modellen ikke faar DOM, kun den verificerede reference."""
import pathlib

from tests.test_selected_surface_ref import SEL, SRC, prov, ssr  # noqa: F401


def test_extra_dom_fields_from_client_never_reach_the_model(prov):
    dirty = {**SEL, 'dom': '<div>HTML-DUMP</div>', 'html': '<b>x</b>', 'text': SRC, 'outerHTML': 'X'}
    msg = ssr.apply_selected_surface('hvilken flade?', dirty, 's1')
    assert msg.endswith('hvilken flade?') or 'hvilken flade?' in msg
    assert '[valgt flade:' in msg
    for forbidden in ('HTML-DUMP', '<div>', '<b>', 'outerHTML', SRC):
        assert forbidden not in msg
    assert len(msg) - len('hvilken flade?') <= ssr.MAX_REF_CHARS + 2


def test_unverified_selection_leaves_message_untouched(prov):
    assert ssr.apply_selected_surface('q', {**SEL, 'run_id': 'andet-run'}, 's1') == 'q'
    assert ssr.apply_selected_surface('q', SEL, 'fremmed-session') == 'q'


def test_route_gates_reference_on_session_owner_and_model_message_only():
    src = pathlib.Path('apps/api/jarvis_api/routes/chat_stream_v2.py').read_text()
    block = src[src.index('if getattr(request, "selected_surface"'):]
    block = block[:block.index('Samtykke-klassifikatoren')]
    assert 'require_session_owner(session_id, verified_principal(http_request))' in block
    assert 'model_message = apply_selected_surface(model_message,' in block
    assert 'effective_message' not in block  # brugerens egen tekst/consent/lager roeres ikke


def test_desk_client_sends_the_fields_the_server_verifies():
    ts = pathlib.Path('apps/jarvis-desk/src/lib/streamClient.ts').read_text()
    assert 'selected_surface: request.selectedSurface' in ts
    ctx = pathlib.Path('apps/jarvis-desk/src/contexts/StreamContext.tsx').read_text()
    assert "selection?.sessionId === opts.sessionId ? selection.surface : undefined" in ctx  # kun egen session
    ident = pathlib.Path('apps/jarvis-desk/src/components/rich/SurfaceIdentities.tsx').read_text()
    assert '{ run_id: runId, ...surface }' in ident  # run_id, surface_id, revision = serverens noegler
    assert ssr._KEYS == ('run_id', 'surface_id', 'revision')
