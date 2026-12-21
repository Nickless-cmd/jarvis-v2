"""Read an already canonical routine owner without external-ID lookup or key creation."""
from core.runtime.db_core import connect
from core.services.routine_identity import UnresolvedRoutinePrincipal
from core.services.routine_types import RoutinePrincipal


def resolve_canonical_principal_readonly(owner_user_id: str) -> RoutinePrincipal:
    owner = str(owner_user_id or '').strip()
    if not owner:
        raise UnresolvedRoutinePrincipal('canonical owner required')
    with connect() as conn:
        row = conn.execute('SELECT user_id,role,deleted_at FROM users WHERE user_id=?', (owner,)).fetchone()
    if row is None or row['deleted_at'] is not None or row['user_id'] != owner:
        raise UnresolvedRoutinePrincipal('canonical owner unavailable')
    return RoutinePrincipal(canonical_user_id=owner, role=str(row['role'] or ''), actor_kind='user')
