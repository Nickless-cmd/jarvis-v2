"""Optional box layout contract shared by the existing guard and native renderer."""
def layout_error(data: dict) -> str:
    if 'layout' not in data:
        return ''
    layout = data['layout']
    if not isinstance(layout, dict) or set(layout) - {'columns', 'spans'}:
        return 'layout skal være {columns, spans?}'
    columns = layout.get('columns')
    if type(columns) is not int or not 1 <= columns <= 3 or data.get('retning') != 'grid':
        return 'layout kræver grid og 1-3 heltalskolonner'
    children = data.get('children')
    if not isinstance(children, list) or not 1 <= len(children) <= 8:
        return 'layout kræver 1-8 børn'
    if 'spans' in layout:
        spans = layout['spans']
        if not isinstance(spans, list) or len(spans) != len(children) or any(type(v) is not int or not 1 <= v <= columns for v in spans):
            return 'layout.spans skal matche børn og ligge mellem 1 og columns'
    return ''


def strict_descendants(data: dict, depth: int, diagnose) -> bool:
    """Explicit layouts must not hide rejected descendants inside legacy containers."""
    remaining = 40

    def check(node, level):
        nonlocal remaining
        remaining -= 1
        if remaining < 0 or level > 4 or not isinstance(node, dict):
            return False
        kind = node.get('type')
        groups = []
        if kind in ('box', 'tabs') and level > 3:
            return False
        if kind == 'box':
            groups = [node.get('children')]
        elif kind == 'tabs':
            tabs = node.get('tabs')
            if not isinstance(tabs, list) or not 2 <= len(tabs) <= 5:
                return False
            for tab in tabs:
                if not isinstance(tab, dict) or not isinstance(tab.get('label'), str) or not 1 <= len(tab['label'].strip()) <= 60:
                    return False
                groups.append(tab.get('children'))
        for children in groups:
            if not isinstance(children, list) or not 1 <= len(children) <= 8:
                return False
            if not all(check(child, level + 1) for child in children):
                return False
        return diagnose(node, level)[0] == 'ok'

    return all(check(child, depth + 1) for child in data['children'])
