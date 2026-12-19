"""Conservative native-surface policy for unavailable executable HTML.

A client can compile nested children and template strings before rendering.
Until its network boundary is enforced, ambiguous type expressions fail closed.
"""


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
