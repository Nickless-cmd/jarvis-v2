"""Temporary block for documented generated HTML widgets.

This does not classify mislabeled content, old workers, or other file routes.
"""

def blocked_widget(channel_type: object, mime_type: object) -> bool:
    media = str(mime_type or '').partition(';')[0].strip().lower()
    return str(channel_type or '').strip().lower() == 'generated' and media in {
        'text/html', 'application/xhtml+xml',
    }
