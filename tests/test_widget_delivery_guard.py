"""Temporary block for documented generated HTML widgets."""
from apps.api.jarvis_api.routes.widget_delivery_guard import blocked_widget


def test_generated_html_is_blocked():
    assert blocked_widget("generated", "text/html") is True
    assert blocked_widget("Generated", "text/html; charset=utf-8") is True
    assert blocked_widget("generated", "application/xhtml+xml") is True


def test_other_channels_and_types_pass():
    assert blocked_widget("generated", "text/plain") is False
    assert blocked_widget("other", "text/html") is False
    assert blocked_widget(None, None) is False
