"""Rutinens egen samtale — fladen hvor man kan SE hvad den gjorde, og svare den.

MÅLT 15/11-2026: 190 rutine-kørsler, **nul** med en session. Rutinerne kører som
baggrundsrun, så deres arbejde lå udelukkende i ``routine_runs.result`` — usynligt
fra enhver samtaleflade. Bjørn: «så jeg kan aldrig se hvad der sker i sessionerne».

To slags sessioner, fordi to slags rutiner har deres arbejde to forskellige steder:

- **Personlige rutiner** har deres kørsler i ``routine_runs``. De får deres EGEN
  session ``routine-{id}``, og hver kørsel skrives ind i den som opgave + svar.
  Sessionen er et spejl af kørslerne, ikke en ny sandhed: ``routine_runs`` er
  stadig det der blev kørt.
- **System-rutiner** (dream/heartbeat/wakeup) har nul ``routine_runs`` — deres
  spor ligger i de autonome sessioner ``auto-{origin}-{dato}``. Dem peger vi på
  frem for at kopiere: en kopi ville være en anden sandhed end den der kørte.

Skrivningen er idempotent pr. ``run_id``: en kørsel der skrives to gange (fx fordi
workeren genoptog efter et lease-tab) må ikke give to svar i transcripten.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

logger = logging.getLogger(__name__)

SESSION_PREFIX = "routine-"

#: System-rutinernes id bærer deres oprindelse: ``routine_system_heartbeat`` →
#: ``heartbeat``. Bruges som fallback når ``trigger_config.producer`` mangler.
_SYSTEM_ORIGINS = ("dream", "heartbeat", "wakeup")


def routine_session_id(routine_id: str) -> str:
    """Den deterministiske session for én rutine."""
    return f"{SESSION_PREFIX}{str(routine_id or '').strip()}"


def origin_for_routine(routine_id: str, trigger_config: Any = None) -> str:
    """Hvilken autonom oprindelse rutinen arbejder under — eller ``''``.

    ``trigger_config.producer`` er den autoritative kilde. Id-suffikset er
    fallback, fordi de tre system-rutiner blev oprettet før feltet fandtes.
    """
    producer = ""
    if isinstance(trigger_config, dict):
        producer = str(trigger_config.get("producer") or "").strip().lower()
    if producer:
        return producer
    rid = str(routine_id or "").strip().lower()
    for origin in _SYSTEM_ORIGINS:
        if rid.endswith(origin) or f"_{origin}" in rid:
            return origin
    return ""


def ensure_routine_session(routine_id: str, *, title: str, owner_user_id: str = "") -> str:
    """Sikr at rutinens session findes. Idempotent (INSERT OR IGNORE)."""
    from core.services.chat_sessions import get_or_create_named_session

    sid = routine_session_id(routine_id)
    navn = str(title or "").strip() or str(routine_id or "").strip() or "Rutine"
    # Titlen bærer «Rutine · » foran, så den kan kendes i sessionslisten uden at
    # slå rutinen op. Uden mærket ligner den en almindelig samtale.
    if not navn.lower().startswith("rutine"):
        navn = f"Rutine · {navn}"
    try:
        actual = get_or_create_named_session(sid, navn[:200], owner_user_id)
        from core.runtime.db_core import connect
        with connect() as conn:
            exists = conn.execute('SELECT 1 FROM chat_sessions WHERE session_id=?', (actual,)).fetchone()
        if actual != sid or not exists:
            raise RuntimeError('routine session was not persisted')
        return actual
    except Exception as exc:
        logger.warning("routine session create failed for %s: %s", routine_id, type(exc).__name__)
        raise RuntimeError('routine session creation failed') from exc


def create_routine_home(conn, *, routine_id: str, title: str, origin_scope,
                        home_choice: str, actor_role: str):
    """Create/verify the actual home inside the definition booking transaction.

    Never commits or guesses. The transaction owner rolls back both home and
    definition on any failure. A deterministic identity is returned only after
    reading the genuinely inserted row.
    """
    from dataclasses import replace
    from core.services.inbox_binding import canonical_owner
    from core.services.routine_authorization import RoutineForbidden
    from core.services.chat_session_private_metadata import encrypt_session_text
    user = conn.execute('SELECT role,workspace,deleted_at FROM users WHERE user_id=?', (origin_scope.owner_id,)).fetchone()
    origin = conn.execute('SELECT owner_user_id,kind,archived,workspace_kind,workspace_root FROM chat_sessions WHERE session_id=?', (origin_scope.session_id,)).fetchone()
    if (not user or user['deleted_at'] or user['role'] != actor_role
            or actor_role not in {'owner','member','admin'} or user['workspace'] != origin_scope.workspace
            or not origin or origin['archived']
            or canonical_owner(str(origin['owner_user_id'] or '')) != origin_scope.owner_id
            or origin['kind'] != origin_scope.domain
            or str(origin['workspace_kind'] or '') != origin_scope.workspace_kind
            or str(origin['workspace_root'] or '') != origin_scope.workspace_root):
        raise RoutineForbidden('routine booking origin changed')
    if home_choice == 'CURRENT_SESSION':
        return origin_scope
    if home_choice != 'NEW_DEDICATED_SESSION':
        raise ValueError('explicit routine home choice required')
    sid = routine_session_id(routine_id)
    now = datetime.now(UTC).isoformat()
    label = encrypt_session_text(('Rutine · '+str(title))[:200], sid,
                                 user_id=origin_scope.owner_id, workspace_name=origin_scope.workspace)
    from core.services import session_owner as _so
    ejer = _so.kanonisk_session_ejer(origin_scope.owner_id)   # invariant: kanonisk ejer ved persistens
    if ejer != origin_scope.owner_id:
        raise RoutineForbidden('dedicated routine home owner is not canonical')
    conn.execute('INSERT INTO chat_sessions (session_id,title,created_at,updated_at,kind,owner_user_id,workspace_kind,workspace_root,title_origin) VALUES (?,?,?,?,?,?,?,?,?)',
                 (sid,label,now,now,origin_scope.domain,ejer,
                  origin_scope.workspace_kind or None,origin_scope.workspace_root or None,'explicit'))
    home = conn.execute('SELECT owner_user_id,kind,archived,workspace_kind,workspace_root FROM chat_sessions WHERE session_id=?', (sid,)).fetchone()
    if (not home or home['archived'] or home['owner_user_id'] != origin_scope.owner_id
            or home['kind'] != origin_scope.domain
            or str(home['workspace_kind'] or '') != origin_scope.workspace_kind
            or str(home['workspace_root'] or '') != origin_scope.workspace_root):
        raise RoutineForbidden('dedicated routine home was not persisted')
    return replace(origin_scope, session_id=sid)


def _felt(obj: Any, key: str) -> Any:
    """Læs et felt fra både en dataclass/række og en dict."""
    if isinstance(obj, dict):
        return obj.get(key)
    return getattr(obj, key, None)


def _har_identisk(session_id: str, role: str, content: str) -> bool:
    """Findes beskeden allerede i sessionen?

    Indholdsbaseret, fordi ``append_chat_message`` — den vej appen selv bruger —
    genererer sit eget ``message_id``. Det fanger en genoptaget kørsel og en
    gentaget efterfyldning. Det fanger IKKE to forskellige kørsler der gav
    præcis samme tekst; de lægges sammen til én linje i transcripten. Det er
    acceptabelt: ``routine_runs`` er stadig den autoritative log, og alternativet
    (et eget id-marker i ``content_json``) ville blande sig i hvordan klienten
    læser beskeden.
    """
    from core.runtime.db_core import connect

    with connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM chat_messages WHERE session_id=? AND role=? AND content=? LIMIT 1",
            (session_id, role, content),
        ).fetchone()
    return row is not None


def _tom_tekst(status: str, diagnostic_code: str = "") -> str:
    """Hvad fladen siger når kørslen ikke efterlod et svar.

    «(kørslen gav intet svar)» var før den eneste tekst, også for kørsler der
    FEJLEDE eller blev afbrudt — så en fejl så ud som en tavs kørsel. Målt
    15/11-2026: to kørsler med status `failed` stod som «intet svar».
    """
    kode = str(diagnostic_code or "").strip()
    if status == "failed":
        return f"(kørslen fejlede{' — ' + kode if kode else ''})"
    if status in ("cancelled", "cancelling"):
        return "(kørslen blev afbrudt)"
    if status == "waiting_approval":
        return "(kørslen venter på godkendelse)"
    return "(kørslen gav intet svar)"


def append_run(
    session_id: str,
    *,
    run_id: str,
    instruction: str = "",
    result: str = "",
    created_at: str = "",
    status: str = "",
    diagnostic_code: str = "",
) -> bool:
    """Skriv én kørsel ind i rutinens session som opgave + svar.

    Returnerer ``True`` hvis der blev skrevet noget. Fejler aldrig hårdt: en
    manglende transcript-post må ikke vælte den kørsel der faktisk lykkedes.

    Skriver gennem ``append_chat_message`` — samme funktion som ``/chat/stream``
    bruger til at persistere en besked. Målt 15/11-2026: ledger-vejen
    (``ledger_write_path.append_message``) svarede «skrevet» for en ny session,
    men der kom **ingen** række i ``chat_messages``, så fladen ville være tom.
    Den tavse succes er grunden til at denne funktion skriver ad den vej der
    beviseligt materialiserer rækken.
    """
    from core.services.chat_sessions import append_chat_message

    sid = str(session_id or "").strip()
    rid = str(run_id or "").strip()
    if not sid or not rid:
        return False
    ts = str(created_at or datetime.now(UTC).isoformat())
    tekst = str(result or "").strip() or _tom_tekst(status, diagnostic_code)
    try:
        # SVARET er kørselens markør. Opgaven kan ikke være det: hver kørsel af
        # samme rutine har samme instruks, så en indholds-dedup på opgave-linjen
        # ville slette hele historikken efter første kørsel (målt 15/11-2026 —
        # efterfyldningen gav 2 linjer i stedet for 4).
        if _har_identisk(sid, "assistant", tekst):
            return False
        opgave = str(instruction or "").strip()
        if opgave:
            append_chat_message(
                session_id=sid, role="user", content=opgave, created_at=ts,
            )
        append_chat_message(
            session_id=sid, role="assistant", content=tekst, created_at=ts,
        )
        return True
    except Exception as exc:
        logger.warning("routine transcript write failed for %s: %s", rid, type(exc).__name__)
        return False


def backfill(
    session_id: str,
    runs: list[Any] | None,
    *,
    instruction: str = "",
    limit: int = 40,
) -> int:
    """Skriv de seneste kørsler ind i en NY rutine-session.

    Sessionen blev først oprettet 15/11-2026, så alt hvad rutinen lavede før den
    dag findes kun i ``routine_runs``. Uden denne efterfyldning ville fladen se
    tom ud for en rutine der har kørt i ugevis.

    ``limit`` måler antal KØRSLER, ikke beskeder — hver kørsel giver op til to.
    """
    items = list(runs or [])
    if not items:
        return 0
    skrevet = 0
    for run in items[-max(1, int(limit)):]:
        rid = str(_felt(run, "run_id") or "")
        if not rid:
            continue
        svar = _felt(run, "result")
        if isinstance(svar, bytes):
            svar = svar.decode("utf-8", "replace")
        # Den HISTORISKE instruks, ikke rutinens nuværende: en rutine der er
        # redigeret siden, skal stadig vise hvad den blev bedt om den gang.
        opgave = _felt(run, "instruction")
        if opgave is None:
            snapshot = _felt(run, "definition_snapshot") or {}
            if isinstance(snapshot, dict):
                opgave = snapshot.get("instruction")
        if isinstance(opgave, bytes):
            opgave = opgave.decode("utf-8", "replace")
        if append_run(
            session_id,
            run_id=rid,
            instruction=str(opgave or instruction or ""),
            result=str(svar or ""),
            created_at=str(_felt(run, "created_at") or ""),
            status=str(_felt(run, "status") or ""),
            diagnostic_code=str(_felt(run, "diagnostic_code") or ""),
        ):
            skrevet += 1
    return skrevet
