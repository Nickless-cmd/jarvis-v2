from core.services.jarvis_ui_guard import _diagnosticér


def test_flashcard_deck_validated_by_existing_delivery_guard():
    assert _diagnosticér({'type': 'flashcard', 'cards': [{'front': 'Q', 'back': 'A'}]}) == ('ok', [])
    for cards in ([], [{'front': 'Q'}], [None], [{'front': 'Q', 'back': 'A'}] * 21):
        assert _diagnosticér({'type': 'flashcard', 'cards': cards})[0] == 'død'
    assert _diagnosticér({'type': 'flashcard', 'front': 'Q', 'back': 'A'}) == ('ok', [])


def test_extended_chart_goes_through_existing_guard():
    assert _diagnosticér({'type': 'chart', 'kind': 'pie', 'series': [{'values': [2, 3]}]})[0] == 'ok'
    assert _diagnosticér({'type': 'chart', 'kind': 'pie', 'series': [{'values': [-2, 3]}]})[0] == 'død'


def test_shared_rejects_nonbox_and_invalid_bindings():
    assert _diagnosticér({'type': 'callout', 'body': 'x', 'shared': {}})[0] == 'død'
    assert _diagnosticér({'type': 'box', 'children': [{'type': 'callout', 'body': 'x'}], 'shared': {}})[0] == 'død'


def test_tile_sources_are_reserved_for_explicit_map_consent():
    for src in ('https://tile.openstreetmap.org/0/0/0.png', '//tile.openstreetmap.org/0/0/0.png'):
        for typ in ('image', 'lottie'):
            assert _diagnosticér({'type': typ, 'src': src})[0] == 'død'
        assert _diagnosticér({'type':'carousel','items':[{'label':'Tile','src':src}]})[0] == 'død'
