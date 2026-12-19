from core.services.visible_sse_observations import _parse_legacy_sse
from core.services.visible_runs_sse_v2 import _parse_legacy_sse as compatible_parser


def test_legacy_event_parser_preserves_unicode_payload_and_rejects_incomplete_data():
    assert compatible_parser is _parse_legacy_sse
    assert _parse_legacy_sse('event: delta\ndata: {"delta": "Bjørn"}\n\n') == ('delta', {'delta': 'Bjørn'})
    assert _parse_legacy_sse('event: delta\ndata: not-json\n\n') is None
    assert _parse_legacy_sse('event: delta\ndata: {}') is None


def test_samme_publicerede_reference_fra_to_kald_har_to_kronologiske_pladser():
    from core.services import published_files as pf
    from core.services.visible_sse_observations import _live_udgivne_blokke
    pf._nulstil_for_tests()
    try:
        sent = set()
        pf.note('run', filename='a.png', url='http://test/a.png', tool_use_id='t1')
        first = _live_udgivne_blokke('t1', sent)
        pf.note('run', filename='a.png', url='http://test/a.png', tool_use_id='t2')
        second = _live_udgivne_blokke('t2', sent)
        assert [b['tool_use_id'] for b in first + second] == ['t1', 't2']
        assert _live_udgivne_blokke('t2', sent) == []
    finally:
        pf._nulstil_for_tests()
