"""Loopback-only endpoint serving the current process' run frame log."""
from __future__ import annotations

import hmac
import logging

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, StreamingResponse, Response

from core.services.jarvisx_bridge import (
    _INTERNAL_TOKEN_HEADER,
    internal_dispatch_token,
)
from core.services.run_stream_proxy import local_frame_generator

from apps.api.jarvis_api.middleware.internal_loopback import require_loopback

router = APIRouter(dependencies=[Depends(require_loopback)])
logger = logging.getLogger(__name__)
_LOCALHOST_HOSTS = {"127.0.0.1", "::1", "localhost"}


def _bind_owner_context(source, request: Request, session_id: str):
    """Giv ejerprocessens projektion samme bruger-/workspace-kontekst som en lokal abonnent.

    /api/internal er undtaget fra brugerrouting-middlewaren, så uden dette ser
    `verify_delivery` en tom principal og kasserer ethvert kort som
    `projection_omitted`. Kontekst bindes kun når den verificerede principal
    (forwarded bearer) er sessionens stemplede ejer; ellers forbliver den tom.
    """
    from core.identity.workspace_context import reset_context, set_context
    from core.services.attachment_authorization import (
        bind_verified_principal, current_verified_principal, reset_verified_principal)

    async def bound():
        principal_token = bind_verified_principal(request.headers.get('authorization', ''))
        context_token = None
        try:
            try:
                from core.identity import user_db
                from core.services.chat_sessions import get_session_owner
                principal = current_verified_principal()
                user = user_db.get_user(principal) if principal else None
                if principal and user and get_session_owner(session_id) == principal:
                    context_token = set_context(workspace_name=str(user.get('workspace') or ''), user_id=principal)
            except Exception:  # fail-closed: uden verificeret ejer forbliver konteksten tom
                logger.warning("internal-run-stream owner context unavailable", exc_info=True)
            async for frame in source:
                yield frame
        finally:
            for token, reset in ((context_token, reset_context), (principal_token, reset_verified_principal)):
                if token is not None:
                    try:
                        reset(token)
                    except ValueError:  # token fra anden kontekst ved afbrudt strøm
                        pass
    return bound()


@router.post('/api/internal/run-render-ack')
async def internal_render_ack(request: Request):
    """Record only an authenticated owner's live, per-subscriber ticket."""
    import asyncio
    import json
    from core.services import run_event_log
    from core.services.flade_ack_authority import record_scoped
    from core.services.flade_ack_connections import connections
    from core.services.flade_render_ack_state import RunScope, Ticket, enabled
    from apps.api.jarvis_api.routes.chat_stream_v2 import RenderAckBody

    expected = internal_dispatch_token()
    provided = request.headers.get(_INTERNAL_TOKEN_HEADER, '')
    if (not request.client or request.client.host not in _LOCALHOST_HOSTS
            or request.headers.get('x-forwarded-for') or request.headers.get('forwarded')
            or not expected or not provided or not hmac.compare_digest(provided, expected) or not enabled()):
        return Response(status_code=404, headers={'Cache-Control': 'no-store'})
    raw = bytearray()
    async for chunk in request.stream():
        if len(chunk) > 4096 - len(raw):
            return Response(status_code=404, headers={'Cache-Control': 'no-store'})
        raw.extend(chunk)
    try:
        payload = json.loads(raw)
        body = RenderAckBody.model_validate(payload)
        scope = RunScope(payload['principal'], payload['workspace'], body.session_id, body.run_id)
        if (run_event_log.session_for_run(scope.run) != scope.session
                or not run_event_log.is_open(scope.run)):
            raise ValueError('run unavailable')
        ticket = Ticket(body.surface_id, body.revision, body.nonce)
    except Exception:  # ugyldig ack-krop afvises som 404 — samme svar som et ukendt run
        return Response(status_code=404, headers={'Cache-Control': 'no-store'})
    result = await asyncio.to_thread(record_scoped, request.headers.get('authorization', ''), scope,
                                     body.connection_id, ticket, body.outcome, connections)
    return Response(status_code=204 if result in ('accepted', 'duplicate') else 425 if result == 'pending_terminal' else 404,
                    headers={'Cache-Control': 'no-store'})


@router.get("/api/internal/run-stream/{run_id}")
async def internal_run_stream(
    request: Request,
    run_id: str,
    from_idx: int = 0,
):
    client_host = request.client.host if request.client else None
    if client_host not in _LOCALHOST_HOSTS:
        logger.warning("internal-run-stream rejected non-localhost host=%s", client_host)
        return JSONResponse({"error": "forbidden"}, status_code=403)
    if request.headers.get("x-forwarded-for") or request.headers.get("forwarded"):
        logger.warning("internal-run-stream rejected proxy-forwarded request")
        return JSONResponse({"error": "forbidden"}, status_code=403)

    expected = internal_dispatch_token()
    provided = request.headers.get(_INTERNAL_TOKEN_HEADER, "")
    if not expected or not provided or not hmac.compare_digest(provided, expected):
        logger.warning("internal-run-stream rejected bad/missing token")
        return JSONResponse({"error": "unauthorized"}, status_code=401)

    from core.services import run_event_log

    # Local lookup only. Never consult the cross-process locator here: doing so
    # could proxy back to the caller and create a forwarding loop.
    session_id = run_event_log.session_for_run(run_id)
    if session_id is None:
        return JSONResponse({"error": "run_not_local"}, status_code=404)
    from core.services.ui_catalog_version import raw_header_for_request, response_headers
    catalog = raw_header_for_request(request)
    encoded_scope = request.headers.get('x-jarvis-render-scope', '')
    if encoded_scope:
        from core.services.flade_render_ack_state import RunScope, enabled
        if not enabled() or len(encoded_scope) > 1600:
            return JSONResponse({'error': 'stream_unavailable'}, status_code=404)
        try:
            import base64
            import json
            raw = base64.b64decode(encoded_scope.encode('ascii'), altchars=b'-_', validate=True)
            values = json.loads(raw)
            if not isinstance(values, list) or len(values) != 4:
                raise ValueError('invalid scope')
            scope = RunScope(*values)
            if scope.run != run_id or scope.session != session_id:
                raise ValueError('scope mismatch')
        except (ValueError, TypeError, UnicodeError):  # forfalsket eller ugyldigt scope afvises som 404
            return JSONResponse({'error': 'stream_unavailable'}, status_code=404)
        from core.services.projected_sse_output import project_sse_stream
        from core.services.flade_ack_connections import connections
        from apps.api.jarvis_api.routes.flade_ack_stream import with_private_offers
        from core.services.flade_terminal_provenance import detached_origin
        terminal_origin = detached_origin(run_id, session_id)
        terminal_subscriber = object() if terminal_origin is not None else None
        async def public_source():
            import re
            # Frame first: the replay source may split or combine SSE events.
            # Only the per-subscriber wrapper may emit this private event.
            source = project_sse_stream(local_frame_generator(run_id, from_idx), trusted_run_id=run_id, trusted_session_id=session_id,
                                        terminal_origin=terminal_origin, terminal_subscriber=terminal_subscriber, client_catalog=catalog)
            async for frame in source:
                if re.search(r'^event\s*:\s*flade_ack_offer\s*$', frame, re.MULTILINE):
                    continue
                yield frame
        return StreamingResponse(_bind_owner_context(with_private_offers(public_source(), scope, connections, terminal_subscriber=terminal_subscriber, terminal_origin=terminal_origin), request, session_id), media_type='text/event-stream',
                                 headers={'Cache-Control': 'no-store', 'X-Run-Id': run_id,
                                          'X-Jarvis-Render-Scoped': 'v1', **response_headers(request)})
    from core.services.projected_sse_output import project_sse_stream
    # Recheck at each frame: a pilot may be enabled after subscription starts.
    source = project_sse_stream(local_frame_generator(run_id, from_idx),
                                trusted_run_id=run_id, trusted_session_id=session_id, client_catalog=catalog)
    return StreamingResponse(
        _bind_owner_context(source, request, session_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Run-Id": run_id, **response_headers(request)},
    )
