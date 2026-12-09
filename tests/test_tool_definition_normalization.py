from core.tools.tool_definition_normalization import _ensret_tool_definitions


def test_provider_conversion_preserves_last_registered_schema():
    result = _ensret_tool_definitions([
        {'name': 'tool', 'input_schema': {'type': 'object', 'properties': {'old': {}}}},
        {'name': 'tool', 'input_schema': {'type': 'object', 'properties': {'new': {}}}},
    ])
    assert len(result) == 1
    assert result[0]['type'] == 'function'
    assert result[0]['function']['parameters']['properties'] == {'new': {}}
