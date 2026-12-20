"""PTC progress reuses the supplied description; it never exposes source code."""
import pytest
from core.services.visible_tool_labels import _tool_label

@pytest.mark.parametrize('name', ['run_code', 'operator_run_code'])
def test_ptc_description_is_progress_label(name):
    assert _tool_label(name, {'code': 'inspect(1)', 'description': 'Undersøger agenternes leverancer'}) == 'Undersøger agenternes leverancer'

@pytest.mark.parametrize('description', [None, {}, 7, '', '  ', 'a\nb', 'a\rb', 'inspect(1)', 'run_code'])
def test_bad_ptc_description_uses_readable_fallback(description):
    assert _tool_label('run_code', {'code': 'inspect(1)', 'description': description}) == 'Kører code'

def test_ptc_description_is_bounded_like_existing_hints():
    assert _tool_label('run_code', {'description': 'x' * 200}) == 'x' * 60

@pytest.mark.parametrize('description', ['inspect(1)', 'await tools.read_file({})', 'const values = []'])
def test_code_shaped_description_is_rejected_without_complete_code(description):
    assert _tool_label('run_code', {'description': description}) == 'Kører code'

@pytest.mark.parametrize('description', ['\nCheck\n', 'run-code', 'run_code…'])
def test_unusable_ptc_boundary_forms(description):
    assert _tool_label('run_code', {'description': description}) == 'Kører code'
