"""Creation of named autonomous chat sessions."""
from datetime import UTC, datetime

def get_or_create_named_session(session_id: str, title: str) -> str:
    """Idempotent: sikr at en session med EKSPLICIT id findes (opret hvis ny).

    Bruges til deterministiske, roterende autonome sessioner (`auto-{origin}-{dato}`)
    så autonome runs ikke længere funneler ind i én udødelig "Autonomous"-silo. Betinget INSERT → race-fri på tværs af api+runtime-processer. Returnerer session_id.
    Self-safe: ved fejl returneres id'et alligevel (kalder bruger det som session).
    """
    from core.runtime.db import _ensure_chat_session_workspace_columns
    from core.services import chat_sessions as facade
    now = datetime.now(UTC).isoformat()
    normalized_title = facade._normalize_title(title) or "Autonomous"
    try:
        with facade.connect() as conn:
            _ensure_chat_session_workspace_columns(conn)
            conn.execute(
                """
                INSERT INTO chat_sessions
                    (session_id, title, created_at, updated_at)
                SELECT ?, ?, ?, ? WHERE NOT EXISTS (SELECT 1 FROM chat_sessions WHERE session_id=?)
                """,
                (session_id, normalized_title, now, now, session_id),
            )
    except Exception:
        pass
    return session_id

