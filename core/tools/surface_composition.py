"""Bounded composition in vaelg_flade; uses the existing UI guard, no action authority."""
from __future__ import annotations
import json
from typing import Any


def composition_types(data: dict) -> set[str]:
    """Only called after the composition's bounded tree has been validated."""
    result = {str(data.get('type') or 'box')}
    for child in data.get('children', []):
        result.update(composition_types(child))
    for tab in data.get('tabs', []):
        for child in tab.get('children', []):
            result.update(composition_types(child))
    return result


def decide_composition(content: Any, already_rendered: bool) -> dict:
    def prose(reason: str) -> dict:
        return {'flade': None, 'vaerktoej': None, 'navn': 'prosa', 'reason': reason,
                'next': 'giv konklusionen i prosa; medtag kun dokumenterede data'}
    if already_rendered:
        return prose('indholdet er allerede vist på en flade')
    if not isinstance(content, dict):
        return prose('komposition kræver indhold med mindst to komplementære dele')
    kind = content.get('type', 'box')
    if kind not in ('box', 'tabs'):
        return prose('komposition kan kun bruge box eller tabs')
    data = {**content, 'type': kind}
    try:
        serialized = json.dumps(data, ensure_ascii=False, allow_nan=False)
    except (ValueError, TypeError, RecursionError):  # Invalid input becomes an explicit prose decision, never a partial surface.
        return prose('komposition er ikke endelig JSON')
    if len(serialized) > 20000:
        return prose('komposition er større end 20000 tegn')
    parts = data.get('children' if kind == 'box' else 'tabs')
    if not isinstance(parts, list) or len(parts) < 2:
        return prose('komposition kræver mindst to komplementære dele')
    from core.services.jarvis_ui_guard import _diagnosticér
    remaining = 40

    def check(node: Any, depth: int) -> bool:
        nonlocal remaining
        remaining -= 1
        if remaining < 0 or depth > 4 or not isinstance(node, dict):
            return False
        typ = node.get('type')
        if typ in ('html', 'tool'):
            return False  # composition must never bypass the delivery/action gates
        if typ in ('box', 'tabs') and depth > 3:
            return False
        if typ == 'box':
            children = node.get('children')
            if not isinstance(children, list) or not 1 <= len(children) <= 8:
                return False
            if not all(check(c, depth + 1) for c in children):
                return False
        if typ == 'tabs':
            tabs = node.get('tabs')
            if not isinstance(tabs, list) or not 2 <= len(tabs) <= 5:
                return False
            for tab in tabs:
                if not isinstance(tab, dict) or not isinstance(tab.get('label'), str) or not 1 <= len(tab['label'].strip()) <= 60:
                    return False
                children = tab.get('children')
                if not isinstance(children, list) or not 1 <= len(children) <= 8:
                    return False
                if not all(check(c, depth + 1) for c in children):
                    return False
        # All recursion/size bounds are checked before the recursive guard.
        return _diagnosticér(node, depth)[0] == 'ok'
    if not check(data, 1):
        return prose('komposition har ugyldige, for mange eller ikke tilladte dele')
    return {'flade': kind, 'vaerktoej': None, 'navn': 'samlet fremstilling',
            'reason': 'komplementære dele i den angivne læserækkefølge',
            'next': 'giv én kort konklusion; brug enheder, kilder og tydelig usikkerhed uden at gentage data'}
