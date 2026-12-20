"""Account language using existing user rows and workspace preferences.

Legacy owners have no users row. Their language uses the same runtime_state_kv
store as output_style, scoped to their workspace. If a user row exists it stays
authoritative; there is no second write or migration of identity records.
"""
from __future__ import annotations

LANGUAGES = ('da', 'en', 'auto')


def language_for_workspace(workspace: str) -> str:
    """Resolve one workspace's account language without consulting another user."""
    from core.runtime.db_users import get_user_row_by_workspace
    from core.runtime.db_core import get_runtime_state_value
    room = str(workspace or '').strip()
    if not room:
        return 'da'
    row = get_user_row_by_workspace(room)
    value = row.get('language') if row else get_runtime_state_value('account_language:' + room, 'da')
    return value if value in LANGUAGES else 'da'


def set_workspace_language(workspace: str, language: str) -> None:
    """Persist language in the authenticated workspace's existing settings store."""
    from core.identity import user_db
    from core.runtime.db_users import get_user_row_by_workspace
    from core.runtime.db_core import set_runtime_state_value
    room = str(workspace or '').strip()
    if not room or language not in LANGUAGES:
        raise ValueError('workspace and supported language required')
    row = get_user_row_by_workspace(room)
    if row:
        if not user_db.set_language(str(row['user_id']), language):
            raise RuntimeError('account language was not saved')
    else:
        set_runtime_state_value('account_language:' + room, language)
