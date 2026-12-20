from core.services.flade_chart import validate_chart


def test_null_positions_valid_and_nonfinite_rejected():
    assert validate_chart({'series': [{'values': [1, None, 3]}]}) == ('ok', [])
    assert validate_chart({'series': [{'values': [1, float('inf')]}]})[0] == 'død'


def test_pie_rejects_negative_zero_sum_missing():
    for values in ([0, 0], [-1, 2], [1, None]):
        assert validate_chart({'kind': 'pie', 'series': [{'values': values}]})[0] == 'død'
    assert validate_chart({'kind': 'pie', 'series': [{'values': [0, 2]}]})[0] == 'ok'


def test_axes_domains_and_stacks():
    data = {'kind': 'bar', 'mode': 'stacked', 'series': [{'values': [-2, 4]}, {'values': [-3, 6]}]}
    assert validate_chart(data)[0] == 'ok'
    assert validate_chart({**data, 'yAxis': {'domain': [-4, 10]}})[0] == 'død'
    assert validate_chart({**data, 'xAxis': {'type': 'date', 'values': ['bad', '2026-01-01']}})[0] == 'død'
    assert validate_chart({**data, 'xAxis': {'type': 'number', 'values': [1]}})[0] == 'død'


def test_bounds_aliases_and_invalid_axes():
    assert validate_chart({'series': [{'points': [1, None, 2] + [3] * 40}]})[0] == 'delvis'
    for axis in (None, [], {'type': 'date', 'values': ['2026-02-30', '2026-03-01']}):
        assert validate_chart({'series': [{'values': [1, 2]}], 'xAxis': axis})[0] == 'død'
    assert validate_chart({'series': [{'values': [1e30, 1e30]}]})[0] == 'ok'
    assert validate_chart({'series': [{'values': [True, 1]}]})[0] == 'død'


def test_reference_bands_are_part_of_validated_domain():
    data = {'series': [{'values': [1, 2]}], 'referenceBands': [{'from': -2, 'to': 8, 'label': 'Target'}]}
    assert validate_chart(data)[0] == 'ok'
    assert validate_chart({**data, 'yAxis': {'domain': [0, 3]}})[0] == 'død'


def test_legacy_line_bar_minimum_two_valid_values():
    assert validate_chart({'series': [{'values': [42]}]})[0] == 'død'
    assert validate_chart({'kind': 'bar', 'series': [{'values': [42, None]}]})[0] == 'død'
    assert validate_chart({'kind': 'scatter', 'series': [{'values': [42]}]})[0] == 'ok'


def test_oversized_numeric_input_fails_without_overflow():
    assert validate_chart({'series': [{'values': [10**1000, 1]}]})[0] == 'død'
