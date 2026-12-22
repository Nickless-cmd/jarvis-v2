"""Conservative native-surface policy for unavailable executable HTML.

A client can compile nested children and template strings before rendering.
Until its network boundary is enforced, ambiguous type expressions fail closed.
"""


def contains_dynamic_type(value: object) -> bool:
    """Kun type-udtryk med skabelon-placeholdere (`{kind}`) — ikke `html`.

    `html`-fladen blev åbnet igen 22/12-2026: den netværksbarriere typen ventede
    på (værtens `frame-src`-CSP + Electron `will-frame-navigate`) er målt på
    plads. Dynamiske type-udtryk afvises fortsat — klienten udfolder dem først
    ved rendering, så guarden kan ikke se hvad typen bliver.
    """
    pending = [value]
    visited = 0
    while pending:
        item = pending.pop()
        visited += 1
        if visited > 10000:
            return True
        if isinstance(item, dict):
            kind = item.get('type')
            if isinstance(kind, str):
                kind = kind.strip()[:30]
                if '{' in kind or '}' in kind:
                    return True
            pending.extend(item.values())
        elif isinstance(item, list):
            pending.extend(item)
    return False


def contains_html_or_dynamic_type(value: object) -> bool:
    pending = [value]
    visited = 0
    while pending:
        item = pending.pop()
        visited += 1
        if visited > 10000:
            return True
        if isinstance(item, dict):
            kind = item.get('type')
            if isinstance(kind, str):
                kind = kind.strip()[:30]
                if kind == 'html' or '{' in kind or '}' in kind:
                    return True
            pending.extend(item.values())
        elif isinstance(item, list):
            pending.extend(item)
    return False
