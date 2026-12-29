"""Owner-checked, cached HTTP session history presentation."""
from __future__ import annotations

import threading
import weakref

from fastapi import HTTPException, Request, Response


# Serialize requests per conversation. A waiter must check access and
# read the current version after waiting, even if the previous request failed.
_lock_guard = threading.Lock()
_history_locks = weakref.WeakValueDictionary()


def render_session_history(session_id: str, request: Request, response: Response, *,
                           access_check, remote_check, get_version, get_session, recent=False):
    """Hent én chat-session ud fra id. 404 hvis den ikke findes; ellers {session: ...}.

    Desk poller dette hvert 6. sekund. Målt 21. aug: 23ms for at bygge svaret,
    6,6ms serialisering og **1,75 MB JSON** pr. kald — 135 MB i kvarteret for at
    vise en samtale der ikke havde ændret sig. Prisen vokser med samtalen, fordi
    ALLE beskeder hentes hver gang (381 i Bjørns session).

    `session_version()` koster 0,6ms og ændrer sig præcis når indholdet gør. Den
    bruges to steder: som ETag, så browseren kan revalidere og få 304 i stedet
    for 1,75 MB, og som cache-nøgle, så payloadet ikke bygges igen unødigt.

    `Cache-Control: no-cache` betyder "gem, men revalidér altid" — browseren
    sender selv If-None-Match og serverer sin egen kopi ved 304. Klienten skal
    derfor ikke ændres; `fetch()` ser stadig et almindeligt 200-svar med data.
    (React Native har ikke den HTTP-cache, så mobil får kun server-gevinsten.)
    """
    # A mobile window must not wait behind Desk serializing a full transcript.
    # Both paths check access, visibility and projection after acquiring a lock.
    lock_key = (session_id, recent)
    with _lock_guard:
        lock = _history_locks.get(lock_key)
        if lock is None:
            lock = threading.Lock()
            _history_locks[lock_key] = lock
    with lock:
        return _render_session_history(
            session_id, request, response, access_check=access_check, remote_check=remote_check,
            get_version=get_version, get_session=get_session, recent=recent,
        )


def _render_session_history(session_id: str, request: Request, response: Response, *,
                           access_check, remote_check, get_version, get_session, recent=False):
    from core.services.tool_client_projection import project_historical_session
    from core.services.agentic_checkpoints import _unclassified_checkpoint_restricted
    projection = _unclassified_checkpoint_restricted()
    cache_scope = ''
    if projection:
        from core.services.chat_session_projection_scope import authorized_cache_scope
        cache_scope = ':' + authorized_cache_scope(session_id)
    access_check(session_id)  # 19/9-2026: «luk hullet i de gamle»
    # 5/12-2026: en session der ikke er delt, findes ikke uden for Desk.
    remote_check(session_id, request)
    version = get_version(session_id)
    if version is None:
        raise HTTPException(status_code=404, detail="Chat session not found")

    # Prewarm-on-return: at åbne en session = intent om at chatte. Varm dens
    # DeepSeek-prefix nu (throttlet 20 min pr. session, _COOLDOWN_S, kun owner→deepseek) så den første besked
    # efter en pause rammer cachen i stedet for cold prefill (~32k). Dækker ALLE
    # klienter (desk, code-view, jarvis-code) uden per-klient-wiring. Self-safe,
    # fire-and-forget. Composer-fokus dækker desuden "vend tilbage til åben session".
    try:
        from core.identity.workspace_context import (
            current_user_id, current_role, effective_role, current_workspace_name,
        )
        try:
            _role = effective_role() or current_role() or ""
        except Exception:
            _role = ""
        if _role == "owner":
            from core.services.session_prewarm import warm_session_prefix_async
            from core.services.session_tool_scope import prewarm_scopes
            for _scope in prewarm_scopes(session_id):
                warm_session_prefix_async(
                    session_id,
                    provider="deepseek", model="deepseek-v4-flash",
                    user_id=current_user_id() or "", role="owner",
                    workspace_name=current_workspace_name() or "bjorn",
                    tool_scope=_scope,
                )
    except Exception:  # prewarm er best-effort: en fejl her maa ikke vaelte historik-svaret
        pass

    from core.services.central_projection_cache import cached_by_version
    from core.services.versioneret_json_svar import versioneret_json_svar
    cache_version = version
    # Projection needs all rows for its authority checks and fingerprint.
    # Never authorize from a listing: it may omit shared archived sessions.
    if recent and not projection:
        from core.services.chat_sessions import RECENT_CODE_ROWS, recent_code_session, session_kind
        if session_kind(session_id) == "code":
            get_session = recent_code_session
            cache_scope = f":recent-{RECENT_CODE_ROWS}"
    session = None
    if projection:
        # Authority may change independently of the session version (key,
        # resource revocation). Re-project before honoring a conditional GET.
        import hashlib
        import json
        raw, _hit = cached_by_version(
            f"chat:session:{session_id}{cache_scope}", version, lambda: get_session(session_id))
        if raw is None:
            raise HTTPException(status_code=404, detail="Chat session not found")
        from core.services.ui_catalog_version import raw_header_for_request
        session = project_historical_session(raw, session_id=session_id, client_catalog=raw_header_for_request(request))
        fingerprint = hashlib.sha256(json.dumps(session, sort_keys=True, ensure_ascii=False,
                                                 separators=(',', ':')).encode()).hexdigest()
        cache_version = f'{version}:{fingerprint}'
    cache_version = f'{cache_version}:mcp-disabled-v1:html-enabled-v2'
    etag = f'W/"{cache_version}{"-projected" if projection else ""}{cache_scope}"'
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers={"ETag": etag, "Cache-Control": "no-cache"})
    if session is None:
        session, _hit = cached_by_version(
            f"chat:session:{session_id}{cache_scope}", version, lambda: get_session(session_id))
        if session is None:
            raise HTTPException(status_code=404, detail="Chat session not found")
    from core.services.mcp_app_legacy_redaction import redact
    from core.services.legacy_html_egress import redact_tree

    def body():
        # Redaction traverses the entire history. Only do it on a JSON cache miss.
        result = {"session": redact_tree(redact(session))}
        if projection:
            result["presentation_contract"] = "registered_cards_v1"
        return result

    return versioneret_json_svar(
        noegle=f"chat:session:{session_id}{':projected' if projection else ''}{cache_scope}", version=cache_version, etag=etag,
        accept_encoding=request.headers.get("accept-encoding"),
        indhold=body)
