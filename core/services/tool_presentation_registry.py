"""Server-owned, narrow descriptors for registered read-only tool presentations.

The caller must supply a freshly verified principal. This registry does not
provide authorization, execute tools, or promote arbitrary metadata to policy.

Registret ER kontrakten: værktøjsnavn, version, feltliste, resultatnøgle og
projektor står ét sted. Kort-modulet og forseglingen må ikke kende navnene —
de slår op her, så et nyt værktøj registreres uden at røre kort-koden.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

REFUSAL = 'Resultatet kan ikke vises sikkert.'

#: Lukkede enums (række 03/04). Kun serveren sætter dem — aldrig data-kilden som fritekst.
OUTCOMES = ('ok', 'pending', 'partial', 'failed')
VERIFICATIONS = ('verified', 'reported')
_OUTCOME_TEXT = {
    'ok': 'Udført',
    'pending': 'Afventer — endnu ikke gennemført',
    'partial': 'Delvist gennemført',
    'failed': 'Mislykkedes',
}
_VERIFICATION_TEXT = {
    'verified': 'bekræftet ved aflæsning',
    'reported': 'kun rapporteret af værktøjet, ikke aflæst',
}


@dataclass(frozen=True, slots=True)
class Descriptor:
    tool: str
    version: int
    component: str
    audience: str
    fields: tuple[str, ...]
    list_key: str
    projector: Callable[..., str]
    label: str = ''
    #: Felter projektoren må vise pr. klasse (række 12). Alt andet er uklassificeret → afvist.
    field_classes: tuple[tuple[str, str], ...] = ()


def _envelope(raw: Any, list_key: str) -> list | None:
    """Konvolut-tjekket alle deskriptorer deler: status ok og en liste under egen nøgle."""
    if not isinstance(raw, dict) or raw.get('status') != 'ok':
        return None
    items = raw.get(list_key)
    return items if isinstance(items, list) else None


def project_side_tasks(raw: Any, *, principal: str) -> str:
    """Semantic fallback for exact-owner side tasks; never expose raw fields."""
    from core.services.side_task_lifecycle import VALID_STATUSES

    if not isinstance(principal, str) or not principal.strip() or principal != principal.strip():
        return REFUSAL
    items_all = _envelope(raw, 'side_tasks')
    if items_all is None:
        return REFUSAL
    items = [item for item in items_all if isinstance(item, dict)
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
        return 'Ingen af dine sideopgaver at vise.' if not items else REFUSAL
    return '\n'.join(lines) + ('\nFlere opgaver findes.' if len(items) > 20 else '')


def project_routines(raw: Any, *, principal: str = '') -> str:
    """Rutinelisten er ikke ejerfiltreret: kilden er allerede brugerens egne rutiner."""
    del principal
    items = _envelope(raw, 'items')
    if items is None:
        return REFUSAL
    allowed_status = {'draft', 'active', 'paused', 'stopped', 'archived', 'deleted'}
    lines = []
    for item in items[:20]:
        if not isinstance(item, dict) or not isinstance(item.get('name'), str):
            continue
        name = ' '.join(item['name'].split())[:160]
        state = item.get('status') if item.get('status') in allowed_status else 'ukendt'
        if name:
            lines.append(f'{name} — {state}')
    if not lines:
        return 'Ingen rutiner at vise.' if not items else REFUSAL
    return '\n'.join(lines) + ('\nFlere rutiner findes.' if raw.get('more') is True else '')


SIDE_TASKS = Descriptor('list_side_tasks', 1, 'native_tool_text.v1', 'owner',
                        ('title', 'status'), 'side_tasks', project_side_tasks, 'Sideopgaver')
ROUTINES = Descriptor('list_my_routines', 1, 'native_tool_text.v1', 'owner',
                      ('name', 'status'), 'items', project_routines, 'Rutiner')
REGISTRY = {descriptor.tool: descriptor for descriptor in (SIDE_TASKS, ROUTINES)}


def descriptor(tool: object) -> Descriptor | None:
    """Den registrerede kontrakt for et værktøj — None når værktøjet ikke har nogen."""
    return REGISTRY.get(tool) if isinstance(tool, str) else None


def label_for(tool: object) -> str | None:
    """Den server-ejede korttitel. None når værktøjet er uregistreret eller uden titel."""
    found = descriptor(tool)
    return found.label or None if found is not None else None


def project(tool: object, raw: Any, *, principal: str) -> str | None:
    """Én indgang: tjek konvolutten deskriptoren erklærer, og lad dens projektor formatere.

    Returnerer None for et værktøj uden registreret kontrakt. Kalderen må ikke
    opfinde en projektion for et værktøj der aldrig har erklæret en.
    """
    found = descriptor(tool)
    if found is None:
        return None
    if _envelope(raw, found.list_key) is None:
        return REFUSAL
    return found.projector(raw, principal=principal)


def classify_outcome(raw: Any) -> tuple[str, str]:
    """(outcome, verification) ud fra en lukket enum — fail-closed.

    outcome: ukendt/fejlformet → 'failed'. 'ok' kræver status == 'ok'; 'pending'/'partial'
    kræver at kilden eksplicit siger det i feltet `outcome` (kun enum-værdier accepteres).
    verification: 'verified' KUN når kilden har sat `verified` til True (aflæsning);
    alt andet er 'reported'. Et 'failed' udfald kan aldrig være 'verified'.
    """
    if not isinstance(raw, dict) or raw.get('status') != 'ok':
        return 'failed', 'reported'
    declared = raw.get('outcome', 'ok')
    outcome = declared if declared in OUTCOMES and declared != 'failed' else 'failed'
    verified = raw.get('verified') is True and outcome == 'ok'
    return outcome, 'verified' if verified else 'reported'


def project_outcome(raw: Any, *, subject: str = '') -> str:
    """Sandfærdig, enum-styret statuslinje. Viser aldrig rå felter; subject renses og kappes."""
    outcome, verification = classify_outcome(raw)
    line = _OUTCOME_TEXT[outcome]
    if outcome != 'failed':
        line += f' ({_VERIFICATION_TEXT[verification]})'
    name = ' '.join(subject.split())[:160] if isinstance(subject, str) else ''
    return f'{name} — {line}' if name else line


def unclassified_fields(found: Descriptor, item: Any) -> tuple[str, ...]:
    """Felter i `item` som deskriptoren ikke har klassificeret (række 12) — deny by default."""
    if not isinstance(item, dict):
        return ()
    known = {name for name, _ in found.field_classes} | set(found.fields)
    return tuple(sorted(k for k in item if k not in known))
