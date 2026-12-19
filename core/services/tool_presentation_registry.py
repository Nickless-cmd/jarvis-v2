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
    #: 'list' = liste under list_key; 'outcome' = enkelt create/edit-udfald styret af OUTCOMES/VERIFICATIONS (række 01).
    kind: str = 'list'
    #: True (standard for alle registrerede deskriptorer): element/resultat med uklassificeret felt
    #: afvises (række 12, deny by default). False kun til isoleret test/nedarvning.
    strict: bool = True


def schema_hash(found: Descriptor) -> str:
    """Stabil hash af den kontrakt et kort er signeret mod (række 07).

    Dækker værktøj, version, komponent, felter, feltklasser, listenøgle og art. Ændres
    kontrakten uden versionsbump, ændres hashen alligevel — og gamle kort afvises.
    """
    import hashlib
    import json
    body = json.dumps([found.tool, found.version, found.component, found.audience, list(found.fields),
                       [list(pair) for pair in found.field_classes], found.list_key, found.kind, found.strict],
                      ensure_ascii=False, separators=(',', ':'))
    return hashlib.sha256(body.encode('utf-8')).hexdigest()[:32]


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


def project_routine_change(raw: Any, *, principal: str = '') -> str:
    """Create/edit-succes som enum-styret statuslinje (række 01/03/04); aldrig rå felter."""
    del principal
    if not isinstance(raw, dict):
        return REFUSAL
    if classify_outcome(raw)[0] == 'failed':
        return REFUSAL
    name = raw.get('name') if isinstance(raw.get('name'), str) else ''
    return project_outcome(raw, subject=name)


#: Kendte kilderækkefelter (side_tasks.py/side_task_lifecycle.py/task_continuation.py) der er
#: klassificeret `internal`: de erkendes, men vises aldrig. Alt uden for denne liste afvises (række 12).
SIDE_TASK_INTERNAL_FIELDS = (
    'agent_doed', 'agent_id', 'arbejds_run_id', 'arbejds_session', 'assignment_id', 'authorization',
    'authorization_history', 'authorized_at', 'autonomy_attempts', 'autonomy_exhausted_reported_at',
    'autonomy_last_blocked_reason', 'autonomy_lease_owner', 'autonomy_lease_until', 'autonomy_mode',
    'autonomy_previous_status', 'autonomy_retry_after', 'autonomy_started_at', 'bevis', 'booket',
    'content_hash', 'continuation', 'created_at', 'current_step', 'dismiss_reason', 'evidence',
    'finding_key', 'forrige_assignment_id', 'fortsaettelse', 'handover_key', 'inbox', 'intake',
    'last_progress_at', 'lukket_af', 'mandate_required', 'max_minutes', 'max_tool_calls', 'next_step',
    'not_before', 'origin_session_id', 'parent_id', 'parent_run_id', 'priority', 'prompt', 'prompt_chars',
    'redigeret_at', 'redigeringer', 'resolved_at', 'session_id', 'side_task_id', 'skjult_i_chat',
    'snooze_reason', 'snoozed_at', 'source_run_id', 'stale_at', 'stale_reason', 'state_reason',
    'tilbage_til_venter', 'tldr', 'transition_history', 'updated_at', 'vaagnet', 'vaagnet_at',
    'vaagnet_reason', 'vaekning_id',
)

SIDE_TASKS = Descriptor('list_side_tasks', 1, 'native_tool_text.v1', 'owner',
                        ('title', 'status'), 'side_tasks', project_side_tasks, 'Sideopgaver',
                        field_classes=(('title', 'text'), ('status', 'enum'), ('owner_user_id', 'scope'))
                        + tuple((name, 'internal') for name in SIDE_TASK_INTERNAL_FIELDS),
                        strict=True)
ROUTINES = Descriptor('list_my_routines', 1, 'native_tool_text.v1', 'owner',
                      ('name', 'status'), 'items', project_routines, 'Rutiner',
                      field_classes=(('name', 'text'), ('status', 'enum')))
#: Rutine create/edit-succes (01). Kun `name` er fritekst; udfald/verifikation er lukkede enums.
ROUTINE_CHANGE = Descriptor('routine_change', 1, 'native_tool_text.v1', 'owner',
                            ('name', 'outcome', 'verified'), '', project_routine_change, 'Rutineændring',
                            field_classes=(('name', 'text'), ('outcome', 'enum'), ('verified', 'bool')),
                            kind='outcome')
REGISTRY = {descriptor.tool: descriptor for descriptor in (SIDE_TASKS, ROUTINES, ROUTINE_CHANGE)}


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
    if found.kind == 'outcome':
        if not isinstance(raw, dict) or raw.get('status') != 'ok' or unclassified_fields(
                found, {k: v for k, v in raw.items() if k != 'status'}):
            return REFUSAL
        return found.projector(raw, principal=principal)
    items = _envelope(raw, found.list_key)
    if items is None:
        return REFUSAL
    # Række 12: et element med et uklassificeret felt afvises (deny by default) — pr. element,
    # så øvrige klassificerede elementer stadig vises. Er intet tilbage, afvises hele resultatet.
    clean = [item for item in items if not found.strict or not unclassified_fields(found, item)]
    if len(clean) != len(items):
        if not clean:
            return REFUSAL
        raw = {**raw, found.list_key: clean}
    return found.projector(raw, principal=principal)


def is_trivial(tool: object, raw: Any) -> bool:
    """Række 06: et ok-resultat uden noget at vise (tom liste) fortjener intet kort."""
    found = descriptor(tool)
    if found is None or found.kind != 'list':
        return False
    items = _envelope(raw, found.list_key)
    return items is not None and not any(isinstance(item, dict) for item in items)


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
