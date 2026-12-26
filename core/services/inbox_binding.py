"""Exact inbox homes and closed source policy, backed by existing identity/state.

Resolvers are trusted server adapters, never model/peer-supplied callbacks. They
must reconstruct an authorization from durable source records on every call.
A scope locates work; it does not confer tool permissions or a system mandate.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Callable, Literal

Domain = Literal['chat', 'code', 'system']
SOURCE_DOMAINS = {
    'routine': frozenset({'chat', 'code'}),
    'self_wakeup': frozenset({'chat', 'code'}),
    'reminder': frozenset({'chat', 'code'}),
    'nexus': frozenset({'code', 'system'}),
    'side_task': frozenset({'code', 'system'}),
    'agent_result': frozenset({'code', 'system'}),
    'task_continuation': frozenset({'code', 'system'}),
    'proactive_transfer': frozenset({'chat', 'code'}),
    'recurring': frozenset({'chat', 'code', 'system'}),
    'agent_completion': frozenset({'chat', 'code', 'system'}),
    'living_executive': frozenset({'chat', 'code', 'system'}),
    'message_feedback': frozenset({'system'}),
    'baggrundsjob_vagt': frozenset({'system'}),
    'system_job': frozenset({'system'}),
}


@dataclass(frozen=True)
class InboxScope:
    owner_id: str
    domain: Domain
    session_id: str
    workspace: str
    workspace_kind: str = ''
    workspace_root: str = ''


@dataclass(frozen=True)
class SourceAuthority:
    scope: InboxScope
    source_kind: str
    source_id: str
    occurrence_id: str
    authority_ref: str
    revision: int
    wake_allowed: bool = False
    active: bool = True
    due_at: str = ''
    expires_at: str = ''
    lineage: str = ''


@dataclass(frozen=True)
class AdmissionDecision:
    allowed: bool
    reason: str
    authority: SourceAuthority | None = None


_resolvers: dict[str, Callable[[str, str], SourceAuthority | None]] = {}


def register_source_authority(kind: str, resolver: Callable) -> None:
    """Install a reviewed source adapter; this cannot expand the source policy."""
    if kind not in SOURCE_DOMAINS or not callable(resolver):
        raise ValueError('unknown source authority')
    if kind in _resolvers and _resolvers[kind] is not resolver:
        raise ValueError('source authority already registered')
    _resolvers[kind] = resolver


def canonical_owner(value: str) -> str:
    from core.services.routine_migration import resolve_canonical_identity
    return str(resolve_canonical_identity(value) or '')


def _session_scope(owner: str, session: str) -> InboxScope | None:
    """Only a durable session creation owner is binding evidence.

    Deliberately stronger than interactive session_access's legacy/open/house
    owner rules. Legacy unstamped sessions require explicit reviewed repair.
    """
    from core.runtime.db_core import connect
    from core.runtime import db
    if not owner or not session:
        return None
    user = db.get_user_row(owner)
    if not user or user.get('deleted_at') or not user.get('workspace'):
        return None
    with connect() as conn:
        row = conn.execute(
            'SELECT owner_user_id, kind, archived, workspace_kind, workspace_root '
            'FROM chat_sessions WHERE session_id=?', (session,),
        ).fetchone()
    if not row or row['archived'] or canonical_owner(str(row['owner_user_id'] or '')) != owner:
        return None
    kind = str(row['kind'] or '')
    if kind not in {'chat', 'code'}:
        return None
    wk, wr = str(row['workspace_kind'] or ''), str(row['workspace_root'] or '')
    if kind == 'code' and (not wk or not wr):
        return None
    return InboxScope(owner, kind, session, str(user['workspace']), wk, wr)


def _validate_scope(scope: InboxScope) -> bool:
    if not isinstance(scope, InboxScope) or canonical_owner(scope.owner_id) != scope.owner_id:
        return False
    if scope.domain == 'system':
        from core.runtime import db
        user = db.get_user_row(scope.owner_id)
        return bool(not scope.session_id and user and not user.get('deleted_at')
                    and scope.workspace == user.get('workspace'))
    return _session_scope(scope.owner_id, scope.session_id) == scope


def validate_scope(scope: InboxScope) -> bool:
    try:
        return _validate_scope(scope)
    except Exception:  # self-safe: scope kan ikke valideres → False (afvist), aldrig et gæt
        return False


def capture_authenticated_scope() -> InboxScope | None:
    from core.identity.workspace_context import (
        current_user_id, current_session_id, current_workspace_name, current_role,
    )
    try:
        if current_role() not in {'owner', 'member', 'admin'}:
            return None
        scope = _session_scope(canonical_owner(current_user_id()), current_session_id())
        return scope if scope and scope.workspace == current_workspace_name() else None
    except Exception:  # self-safe: ukendt kontekst eller rolle → ingen scope (None), aldrig et gæt
        return None


current_inbox_scope = capture_authenticated_scope


def capture_booking_scope(origin_session_id: str = '') -> InboxScope | None:
    """Validate an explicit authenticated booking address; never change read scope.

    HTTP booking may carry an origin address without a middleware session. That
    address must still belong to the authenticated principal's current workspace.
    A populated trusted session cannot be replaced by a conflicting address.
    """
    from core.identity.workspace_context import (
        current_user_id, current_session_id, current_workspace_name, current_role,
    )
    try:
        if current_role() not in {'owner', 'member', 'admin'}:
            return None
        current, supplied = current_session_id(), str(origin_session_id or '').strip()
        if current and supplied and current != supplied:
            return None
        scope = _session_scope(canonical_owner(current_user_id()), current or supplied)
        return scope if scope and scope.workspace == current_workspace_name() else None
    except Exception:  # self-safe: ukendt kontekst → ingen scope (None), aldrig et gæt
        return None


def authority_from_dict(raw: dict) -> SourceAuthority:
    fields = dict(raw)
    fields['scope'] = InboxScope(**fields['scope'])
    return SourceAuthority(**fields)


def authority_dict(authority: SourceAuthority) -> dict:
    return asdict(authority)


def evaluate_authority(kind: str, source_id: str, occurrence_id: str, *,
                       expected: SourceAuthority | None = None,
                       action: str = 'wake') -> AdmissionDecision:
    if kind not in SOURCE_DOMAINS:
        return AdmissionDecision(False, 'unknown_source')
    resolver = _resolvers.get(kind)
    if resolver is None:
        try:
            from core.services.inbox_source_adapters import resolver as builtin_resolver
            resolver = builtin_resolver(kind)
        except Exception:  # self-safe: resolver kan ikke slås op → afvist som authority_unavailable (fail-closed)
            return AdmissionDecision(False, 'authority_unavailable')
    if resolver is None or not source_id or not occurrence_id:
        return AdmissionDecision(False, 'unbound')
    try:
        auth = resolver(source_id, occurrence_id)
        if not isinstance(auth, SourceAuthority):
            return AdmissionDecision(False, 'unbound')
        if (auth.source_kind, auth.source_id, auth.occurrence_id) != (kind, source_id, occurrence_id):
            return AdmissionDecision(False, 'source_mismatch')
        if not auth.active or not auth.authority_ref or type(auth.revision) is not int or auth.revision < 1:
            return AdmissionDecision(False, 'inactive_authority')
        if not _validate_scope(auth.scope):
            return AdmissionDecision(False, 'invalid_scope')
        if auth.scope.domain not in SOURCE_DOMAINS[kind]:
            return AdmissionDecision(False, 'source_policy')
        if expected is not None and auth != expected:
            return AdmissionDecision(False, 'authority_changed')
        now = datetime.now(UTC)
        for field, reason, future in [(auth.expires_at, 'expired', False),
                                      (auth.due_at, 'not_due', True)]:
            if field:
                stamp = datetime.fromisoformat(field)
                if stamp.tzinfo is None:
                    return AdmissionDecision(False, 'invalid_time')
                if (stamp > now) if future else (stamp <= now):
                    # A deadline can end dispatch authority, but it does not
                    # erase the outstanding item from its authorized reader.
                    if action == 'wake' or (action == 'register' and reason == 'expired'):
                        return AdmissionDecision(False, reason)
        if action not in {'wake', 'read', 'register'}:
            return AdmissionDecision(False, 'unknown_action')
        if action == 'wake' and auth.wake_allowed is not True:
            return AdmissionDecision(False, 'notify_only', auth)
        if action == 'wake' and kind not in _resolvers:
            from core.services.inbox_source_adapters import adapter
            module = adapter(kind)
            guard = getattr(module, 'wake_gate', None)
            if guard is not None:
                allowed, reason = guard(auth)
                if not allowed:
                    return AdmissionDecision(False, reason, auth)
        return AdmissionDecision(True, 'authorized', auth)
    except Exception:  # self-safe: autoritet kan ikke afgøres → afvist med authority_unavailable (fail-closed)
        return AdmissionDecision(False, 'authority_unavailable')


def ejer_matcher(row_owner: object, scope_owner: object) -> bool:
    """Tilhører rækkens ``bruger_id`` det scope-ejer-id den skal matche? Præcist match, ellers (flag ``inbox_alias_laesning``) kun et
    FRISKT, to-vejs-verificeret alias af netop ``scope_owner``. Ukendt/tvetydigt/tilbagekaldt/slettet/workspace-navn → falsk. Slås kun op ved
    et ikke-præcist match, så en række der allerede matcher aldrig koster en resolver (og ingen cache erstatter den friske kontrol)."""
    r, o = str(row_owner or ''), str(scope_owner or '')
    if r and r == o:
        return True
    if not r or not o:
        return False
    from core.runtime import db_inbox_alias
    return db_inbox_alias.aktiv() and r in db_inbox_alias.kandidater(o)


def decision_for_item(post: dict, *, action: str = 'wake') -> AdmissionDecision:
    try:
        auth = authority_from_dict(post.get('binding') or {})
        if (not ejer_matcher(post.get('bruger_id'), auth.scope.owner_id)
                or post.get('session_id', '') != auth.scope.session_id):
            return AdmissionDecision(False, 'binding_mismatch')
        return evaluate_authority(auth.source_kind, auth.source_id, auth.occurrence_id,
                                  expected=auth, action=action)
    except (TypeError, ValueError, KeyError):  # self-safe: malformet binding → afvist som unbound (fail-closed)
        return AdmissionDecision(False, 'unbound')


def item_in_scope(post: dict, scope: InboxScope) -> bool:
    decision = decision_for_item(post, action='read')
    return bool(decision.allowed and decision.authority.scope == scope)


def scoped_items(scope: InboxScope | None, *, limit: int | None = 50, offset: int = 0) -> dict:
    """Scope before count/limit; unknown differs from empty.

    ``limit=None`` is an internal collector mode for one authorized local scan;
    native read adapters must still bound their response and validate selectors.
    """
    from core.runtime import db_inbox
    if scope is None or not validate_scope(scope):
        return {'status': 'unknown', 'reason': 'invalid_scope', 'items': [], 'total': None}
    try:
        with db_inbox.connect() as conn:
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='inbox_items'").fetchone():
                return {'status': 'ok', 'items': [], 'total': 0, 'known_total': 0,
                        'unresolved': 0, 'count_exact': True}
            from core.runtime import db_inbox_alias
            _ejere = db_inbox_alias.kandidater(scope.owner_id) or (scope.owner_id,)
            rows = conn.execute(
                f"SELECT * FROM inbox_items WHERE bruger_id IN ({','.join('?' for _ in _ejere)}) AND status='aaben' "
                'AND session_id=? ORDER BY id', (*_ejere, scope.session_id),
            ).fetchall()
        selected, unresolved = [], 0
        for row in rows:
            post = db_inbox._post_fra_raekke(row)
            decision = decision_for_item(post, action='read')
            if decision.allowed and decision.authority.scope == scope:
                selected.append(post)
            elif decision.reason in {'authority_unavailable', 'unbound', 'unknown_source',
                                     'invalid_time', 'binding_mismatch', 'authority_changed',
                                     'source_mismatch'}:
                unresolved += 1

        start = max(0, int(offset))
        return {'status': 'partial' if unresolved else 'ok',
                'items': selected[start:] if limit is None else selected[start:start + max(0, min(500, int(limit)))],
                'total': None if unresolved else len(selected),
                'known_total': len(selected), 'unresolved': unresolved,
                'count_exact': not unresolved}
    except Exception:  # self-safe: lager kan ikke læses → status unknown, tom liste, aldrig et gæt
        return {'status': 'unknown', 'reason': 'storage_unavailable', 'items': [], 'total': None}
