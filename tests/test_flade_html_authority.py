"""Native-surface policy: ambiguous or executable HTML types fail closed."""
from core.services.flade_html_authority import contains_html_or_dynamic_type


def test_plain_native_blocks_are_allowed():
    assert contains_html_or_dynamic_type({'type': 'stats', 'items': []}) is False
    assert contains_html_or_dynamic_type([{'type': 'chart'}]) is False
    assert contains_html_or_dynamic_type('plain') is False


def test_html_type_is_rejected():
    assert contains_html_or_dynamic_type({'type': 'html', 'html': '<p>x</p>'}) is True


def test_dynamic_type_expressions_are_rejected():
    assert contains_html_or_dynamic_type({'type': '{kind}'}) is True
    assert contains_html_or_dynamic_type({'type': 'a}b'}) is True


def test_nested_html_is_found():
    assert contains_html_or_dynamic_type({'children': [{'type': 'html'}]}) is True


def test_type_is_stripped_and_non_string_is_ignored():
    assert contains_html_or_dynamic_type({'type': '  html  '}) is True
    assert contains_html_or_dynamic_type({'type': 123}) is False


def test_walk_ceiling_fails_closed():
    wide = [{'type': 'stats'}] * 10001
    assert contains_html_or_dynamic_type(wide) is True
