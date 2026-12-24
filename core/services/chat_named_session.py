"""Creation of named autonomous chat sessions."""
from datetime import UTC, datetime

def _system_silo_ejer(session_id: str) -> str:
    """Kanonisk ejer for en system-silo — '' for alle andre.

    En silo (`auto-*`, `dreaming-*`, `autonomous-*`) er ikke et sted et menneske
    sidder; der findes ingen anden ejer at hente end den kanoniske. Samme
    praecedens som `agent_contract_tools._system_silo_ejer`.
    """
    try:
        from core.services.autonomous_sessions import is_system_session
        if not is_system_session(session_id):
            return ""
        from core.identity.owner_resolver import owner_user_id
        from core.services.inbox_binding import canonical_owner
        return canonical_owner(str(owner_user_id() or ""))
    except Exception:  # import/resolver-fejl maa ikke vaelte oprettelsen
        return ""


def get_or_create_named_session(session_id: str, title: str, ejer: str = "") -> str:
    """Idempotent: sikr at en session med EKSPLICIT id findes (opret hvis ny).

    Bruges til deterministiske, roterende autonome sessioner (`auto-{origin}-{dato}`)
    så autonome runs ikke længere funneler ind i én udødelig "Autonomous"-silo. Betinget INSERT → race-fri på tværs af api+runtime-processer. Returnerer session_id.
    Self-safe: ved fejl returneres id'et alligevel (kalder bruger det som session).
    """
    from core.runtime.db import _ensure_chat_session_workspace_columns
    from core.services import chat_sessions as facade
    now = datetime.now(UTC).isoformat()
    normalized_title = facade._normalize_title(title) or "Autonomous"
    # System-siloen stemples med den kanoniske ejer (23/12-2026). Uden stemplet
    # var `owner_user_id` tom, og `inbox_binding._session_scope` afviste den —
    # heartbeat-sessionen kunne ikke laese sin egen indbakke.
    # rev. 24/12-2026: ejeren er en INVARIANT (`core/services/session_owner.py`). En system-silo stemples med den kanoniske ejer; alle andre
    # navngivne sessioner (fx `routine-*`) MÅ kun oprettes med en eksplicit `ejer` fra kalderen. Før rettelsen fik alt der ikke var en
    # silo tom ejer — 205 routine-sessioner fra november. Kan ejeren ikke afgøres, oprettes der INTET (højlydt), ikke en ejerløs række.
    from core.services import session_owner as _so
    try:
        owner = _so.kanonisk_session_ejer(str(ejer or "").strip() or _system_silo_ejer(session_id), tillad_system=True)
    except _so.SessionEjerAfvist as exc:
        import logging
        logging.getLogger(__name__).error("named session %s IKKE oprettet: %s", session_id, exc)
        return session_id
    try:
        with facade.connect() as conn:
            _ensure_chat_session_workspace_columns(conn)
            sql = """
                INSERT INTO chat_sessions
                    (session_id, title, created_at, updated_at, owner_user_id)
                SELECT ?, ?, ?, ?, ? WHERE NOT EXISTS (SELECT 1 FROM chat_sessions WHERE session_id=?)
                """
            args = (session_id, normalized_title, now, now, owner, session_id)
            try:
                conn.execute(sql, args)
            except Exception as exc:
                # `owner_user_id` kommer fra den dovne migration `_sikr_flag_kolonner`, som migrerer ved at PRØVE ALTER og sluge «duplicate
                # column» (seks fejlede forsøg pr. kald). Den køres derfor KUN når INSERT'en viser at kolonnen mangler — ikke ved hvert kald
                # (heartbeat-siloerne kalder dette løbende, og det gjorde `test_named_session_reuse_has_no_conflicting_insert` rød).
                if "owner_user_id" not in str(exc):
                    raise
                facade._sikr_flag_kolonner(conn)
                conn.execute(sql, args)
    except Exception:
        pass
    return session_id

