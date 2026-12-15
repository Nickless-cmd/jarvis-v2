"""Server-owned, narrow descriptors for registered read-only tool presentations.

The caller must supply a freshly verified principal. This registry does not
provide authorization, execute tools, or promote arbitrary metadata to policy.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class Descriptor:
    tool: str
    version: int
    component: str
    audience: str
    fields: tuple[str, ...]


SIDE_TASKS = Descriptor('list_side_tasks', 1, 'native_tool_text.v1', 'owner', ('title', 'status'))
ROUTINES = Descriptor('list_my_routines', 1, 'native_tool_text.v1', 'owner', ('name', 'status'))
REGISTRY = {descriptor.tool: descriptor for descriptor in (SIDE_TASKS, ROUTINES)}


def project_side_tasks(raw: Any, *, principal: str) -> str:
    """Semantic fallback for exact-owner side tasks; never expose raw fields."""
    from core.services.side_task_lifecycle import VALID_STATUSES

    if not isinstance(principal, str) or not principal.strip() or principal != principal.strip():
        return 'Resultatet kan ikke vises sikkert.'
    if not isinstance(raw, dict) or raw.get('status') != 'ok' or not isinstance(raw.get('side_tasks'), list):
        return 'Resultatet kan ikke vises sikkert.'
    items = [item for item in raw['side_tasks'] if isinstance(item, dict)
             and item.get('owner_user_id') == principal]
    lines = []
    for item in items[:20]:
        if not isinstance(item.get('title'), str):
            continue
        title = ' '.join(item['title'].split())[:160]
        state = item.get('status') if item.get('status') in VALID_STATUSES else 'ukendt'
        if title:
            lines.append(f'{title} — {state}')
    if not lines:
        return 'Ingen af dine sideopgaver at vise.' if not items else 'Resultatet kan ikke vises sikkert.'
    return '\n'.join(lines) + ('\nFlere opgaver findes.' if len(items) > 20 else '')


def project_routines(raw: Any) -> str:
    if not isinstance(raw, dict) or raw.get('status') != 'ok' or not isinstance(raw.get('items'), list):
        return 'Resultatet kan ikke vises sikkert.'
    allowed_status = {'draft', 'active', 'paused', 'stopped', 'archived', 'deleted'}
    lines = []
    for item in raw['items'][:20]:
        if not isinstance(item, dict) or not isinstance(item.get('name'), str):
            continue
        name = ' '.join(item['name'].split())[:160]
        state = item.get('status') if item.get('status') in allowed_status else 'ukendt'
        if name:
            lines.append(f'{name} — {state}')
    if not lines:
        return 'Ingen rutiner at vise.' if not raw['items'] else 'Resultatet kan ikke vises sikkert.'
    return '\n'.join(lines) + ('\nFlere rutiner findes.' if raw.get('more') is True else '')
