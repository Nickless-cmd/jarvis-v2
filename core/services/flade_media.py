"""Bounded learning media validation on the existing native surface path."""
from urllib.parse import urlsplit


def consent_gated_map_source(src: object) -> bool:
    if not isinstance(src, str):
        return False
    try:
        host = urlsplit(src).hostname or ""
    except ValueError:  # Malformed URLs are rejected by the ordinary source validator.
        return False
    host = host.lower().rstrip(".")
    return host == "tile.openstreetmap.org" or host.endswith(".tile.openstreetmap.org")



def validate_flashcard(data: dict) -> tuple[str, list[str]]:
    if 'cards' in data:
        cards = data['cards']
        if not isinstance(cards, list) or not 1 <= len(cards) <= 20:
            return 'død', ['flashcard kræver 1-20 kort']
        for card in cards:
            if not isinstance(card, dict) or any(
                not isinstance(card.get(key), str) or not card[key].strip() or len(card[key]) > limit
                for key, limit in (('front', 1200), ('back', 2400))
            ):
                return 'død', ['flashcard kræver front/back inden for 1200/2400 tegn']
        return 'ok', []
    for key in ('front', 'back'):
        if not str(data.get(key) or '').strip():
            return 'død', [f'flashcard mangler {key}']
    return 'ok', []
