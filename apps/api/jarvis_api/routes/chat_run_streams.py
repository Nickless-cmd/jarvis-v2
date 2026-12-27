"""Active-run discovery and replayable SSE follow routes.

Extracted from :mod:`routes.chat` before changing cross-process delivery.  The
module deliberately preserves the existing behavior; owner routing and status
classification are layered onto this boundary in the next tasks.
"""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from core.services.projected_sse_output import project_sse_stream

from apps.api.jarvis_api.routes.chat_session_view import kraev_adgang
from core.services.run_stream_locator import (
    RunStreamLocation,
    active_locations,
    live_run_for_session,
    locate_run,
)
from core.services.run_stream_proxy import (
    local_frame_generator,
    proxy_owner_stream,
    stream_error,
)

def _katalog_svar(request) -> dict:
    from core.services.ui_catalog_version import response_headers
    return response_headers(request)

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post('/sessions/{session_id}/runs/{run_id}/surface-identities')
def disclose_surface_identities(session_id: str, run_id: str, request: Request):
    """Explicit request for technical IDs of proven, released surfaces."""
    from fastapi import HTTPException
    from fastapi.responses import JSONResponse
    from core.services.attachment_authorization import verified_principal, require_session_owner
    from core.services.flade_surface_provenance import provenance
    from core.services.run_stream_locator import locate_run

    principal = verified_principal(request)
    require_session_owner(session_id, principal)
    if locate_run(run_id).session_id != session_id:
        raise HTTPException(status_code=403, detail='Access denied')
    surfaces = provenance.public_identities(run_id)
    return JSONResponse({'surfaces': surfaces}, headers={'Cache-Control': 'no-store'})


# 3/10-2026: loft for hvor laenge et AABENT run maa holde indikatoren taendt.
_AKTIVE_RUNS_ALDER_LOFT_S = 600.0

# Stilstands-loft for den DELTE journal (13/10-2026).
_JOURNAL_STILSTAND_LOFT_S = 1800.0


def _journal_sessions() -> list[dict]:
    """Sessioner med et levende run i den delte journal."""
    try:
        from core.services import in_flight_runs as _ifr

        return [
            {
                "session_id": str(record.get("session_id") or ""),
                "run_id": str(record.get("run_id") or ""),
                "status": "working",
            }
            for record in _ifr.levende_koersler(
                max_alder_s=_JOURNAL_STILSTAND_LOFT_S
            )
            if str(record.get("session_id") or "")
        ]
    except Exception:  # journal discovery is best-effort; active-runs remains available
        return []


@router.get("/active-runs")
def chat_active_runs() -> dict:
    """Sessioner med et aktivt visible-run lige nu."""
    from core.runtime.settings import load_settings
    from core.identity.session_access import maa_tilgaa_session

    authoritative = bool(load_settings().server_authoritative_runs)
    session_ids: list[str] = []
    sessions: list[dict] = []
    activity: dict[str, bool] = {}
    access: dict[str, bool] = {}
    degraded: dict | None = None
    try:
        locations = active_locations(max_idle_s=_JOURNAL_STILSTAND_LOFT_S)
    except Exception as exc:
        # En tom liste ligner «ingen kørsler». Fejlen bæres med i svaret.
        locations = []
        degraded = {"degraded": True, "source": "active_locations",
                    "error_type": type(exc).__name__}
    for location in locations:
        session_id = location.session_id
        if not session_id:
            continue
        if session_id not in access:
            try:
                access[session_id] = maa_tilgaa_session(session_id)
            except Exception:
                access[session_id] = False
                degraded = {"degraded": True, "source": "session_access"}
        if not access[session_id]:
            continue
        # The tray needs concurrent work, including a wakeup inside an ordinary
        # chat. Keep the existing single follow target per session unchanged.
        if authoritative and location.run_id:
            activity[location.run_id] = bool(getattr(location, "autonomous", False))
        if session_id in session_ids:
            continue
        session_ids.append(session_id)
        item = {
            "session_id": session_id,
            "run_id": location.run_id if authoritative else "",
            "status": "working",
        }
        # Et navn mennesket kan læse (15/11-2026). Sidebaren viser «Hjerteslag»,
        # ikke «auto-heartbeat-20261115» — id'et er teknisk sandt men ulæseligt.
        try:
            from core.services.autonomous_sessions import origin_label
            from core.services.visible_outcome_text import origin_of_session

            if session_id.startswith("auto-"):
                item["kind"] = "autonom"
                item["label"] = origin_label(origin_of_session(session_id))
            else:
                item["kind"] = "samtale"
        except Exception:  # et manglende navn må ikke skjule den levende kørsel
            item["kind"] = "samtale"
        if authoritative:
            try:
                from core.services.research_store import active_for_session

                research = active_for_session(session_id)
                if research:
                    item.update(
                        {
                            "research_run_id": str(research["id"]),
                            "research_status": str(research["status"]),
                            "research_tier": str(research["tier"]),
                        }
                    )
            except Exception:  # optional research enrichment must not hide the run
                pass
        sessions.append(item)
    payload = {"session_ids": session_ids, "sessions": sessions, **(degraded or {})}
    if authoritative:
        payload["activity"] = [
            {"run_id": run_id, "autonomous": autonomous}
            for run_id, autonomous in activity.items()
        ]
    return payload


def _katalog(request) -> str | None:
    from core.services.ui_catalog_version import raw_header_for_request
    return raw_header_for_request(request)


async def subscribe_authorized(
    location: RunStreamLocation,
    from_idx: int,
    request: Request = None,
):
    """Authorize and resolve one stream without inventing completion."""
    if location.session_id:
        kraev_adgang(location.session_id)
    def offers(source, *, run_id: str = ""):
        if request is None or not location.session_id:
            return source
        from apps.api.jarvis_api.routes.chat_stream_v2 import _render_offer_stream
        from core.services.flade_terminal_provenance import detached_origin
        wire_run = run_id or location.run_id
        origin = detached_origin(location.run_id, location.session_id)
        subscriber = object() if origin is not None else None
        return _render_offer_stream(source, request, location.session_id, wire_run,
                                    terminal_subscriber=subscriber, terminal_origin=origin)
    if location.local_available:
        # Flade-frigivelsen er bundet under log-id'et (det id translate_to_v2
        # fik). Abonnerer klienten på runnets eget id, er det et alias for den
        # samme log — projektion og offer-scope skal bruge log-id'et, ellers
        # afvises rammen som fremmed og provenance.verify fejler. Kan
        # bindingen ikke bevises (ukendt, tvetydig, fremmed, stale), afvises
        # abonnementet frem for at projicere mod et gættet id.
        from core.services import run_event_log as _rel
        wire_run = _rel.log_run_id(location.run_id, session_id=location.session_id)
        if wire_run is None:
            raise stream_error(404, "run_unknown", run_id=location.run_id)
        return StreamingResponse(
            offers(project_sse_stream(local_frame_generator(location.run_id, from_idx), trusted_run_id=wire_run, trusted_session_id=location.session_id, client_catalog=_katalog(request)), run_id=wire_run),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Run-Id": location.run_id, **_katalog_svar(request)},
        )
    if location.lifecycle == "running" and location.producer_process in {
        "api",
        "runtime",
    }:
        scope = None
        if request is not None and request.headers.get('X-Jarvis-Render-Ack') == 'v1':
            from core.services.flade_render_ack_state import enabled
            if enabled():
                from apps.api.jarvis_api.routes.chat_stream_v2 import _verified_render_scope
                try:
                    scope = _verified_render_scope(request, location.session_id, location.run_id)
                except HTTPException:  # ikke-verificeret render-ack-scope falder tilbage til standard-proxy uden offers
                    pass
        catalog = _katalog(request)
        catalog_args = {"client_catalog": catalog} if catalog is not None else {}
        bearer = request.headers.get('authorization', '') if request is not None else ''
        if bearer and bearer.isascii() and bearer.isprintable() and len(bearer) <= 4096:
            catalog_args["authorization"] = bearer
        if scope is not None:
            return await proxy_owner_stream(location, from_idx, render_scope=scope, **catalog_args)
        response = await proxy_owner_stream(location, from_idx, **catalog_args)
        # Ejerprocessen (internal_run_stream) har allerede projiceret med trusted ids og klientkatalog;
        # et andet pass kan ikke verificere det projicerede kort (-> projection_omitted). Som scope-grenen: ingen re-projektion.
        response.body_iterator = offers(response.body_iterator)
        return response
    if location.lifecycle == "running":
        raise stream_error(
            503,
            "stream_unavailable",
            retry_after=1,
            run_id=location.run_id,
        )
    if location.lifecycle in {"terminal", "stale_owner"}:
        raise stream_error(410, "stream_pruned", run_id=location.run_id)
    raise stream_error(404, "run_unknown", run_id=location.run_id)


@router.get("/runs/{run_id}/subscribe")
async def chat_run_subscribe(run_id: str, from_idx: int = 0, request: Request = None):
    """Gen-abonner paa et server-autoritativt run fra et offset."""
    return await subscribe_authorized(locate_run(run_id), from_idx, request)


@router.get("/sessions/{session_id}/live")
async def chat_session_live(session_id: str, request: Request = None):
    """Attach til sessionens aktive run fra offset nul."""
    from fastapi import Response

    kraev_adgang(session_id)
    location = live_run_for_session(session_id)
    if location is None:
        return Response(status_code=204)
    return await subscribe_authorized(location, 0, request)


@router.get("/sessions/{session_id}/follow")
async def chat_session_follow(session_id: str):
    """Token-stream det aktive autonome run i sessionen."""
    import asyncio

    from fastapi.responses import StreamingResponse

    import core.services.run_event_log as rel
    from core.services.run_follow import snapshot_from

    kraev_adgang(session_id)

    async def _gen():
        idx = 0
        empty_polls = 0
        saw_stop = False
        while True:
            frames, done, idx = snapshot_from(session_id, idx)
            for frame in frames:
                if "message_stop" in frame:
                    saw_stop = True
                yield frame
            if done:
                if not saw_stop:
                    run_id = rel.active_run_for_session(session_id) or ""
                    yield rel.synthetic_terminal_frame(
                        run_id, session_id, reason="run_done_no_stop"
                    )
                break
            if frames:
                empty_polls = 0
            else:
                empty_polls += 1
                if empty_polls > 150:
                    run_id = rel.active_run_for_session(session_id) or ""
                    yield rel.synthetic_terminal_frame(
                        run_id, session_id, reason="session_follow_idle"
                    )
                    break
            await asyncio.sleep(0.08)

    return StreamingResponse(project_sse_stream(_gen(), trusted_session_id=session_id), media_type="text/event-stream")


@router.get('/sessions/{session_id}/routine-updates')
def routine_updates(session_id: str, request: Request):
    """Owner-scoped, freshly authenticated routine assistant results."""
    from fastapi import HTTPException
    from fastapi.responses import JSONResponse
    from core.services.attachment_authorization import (bind_verified_principal, current_verified_principal,
                                                        pilot_enabled, reset_verified_principal, verified_principal)
    from core.services.routine_update_poll import capture_scope_generation, confirm_scope, read_updates
    from core.runtime.jarvisx_auth import verify_token
    from core.services.tool_client_projection import _enabled as projection_enabled

    principal = verified_principal(request)
    binding = bind_verified_principal(request.headers.get('authorization', ''))
    try:
        pilot = pilot_enabled()
        if current_verified_principal() != principal:
            raise HTTPException(status_code=403, detail='Access denied')
        try:
            claims = verify_token(request.headers.get('authorization', ''))
            account_generation = claims.get('canonical_generation')
            if claims.get('sub') != principal or type(account_generation) is not int or account_generation <= 0:
                raise ValueError('account generation unavailable')
        except Exception:
            raise HTTPException(status_code=403, detail='Access denied') from None
        session_generation = capture_scope_generation(session_id, principal, account_generation)
        messages, role, workspace, stamp, legacy_alias = read_updates(session_id, principal)
        if pilot_enabled() != pilot or current_verified_principal() != principal:
            raise HTTPException(status_code=403, detail='Access denied')
        confirm_scope(session_id, principal, role, workspace, stamp, legacy_alias,
                      account_generation=account_generation, session_generation=session_generation)
        if projection_enabled():
            messages = [{**message, 'content': 'Rutinesvaret kan ikke vises sikkert i denne visning.'}
                        for message in messages]
        return JSONResponse({'mode': 'scoped' if pilot else 'legacy', 'messages': messages},
                            headers={'Cache-Control': 'no-store'})
    finally:
        reset_verified_principal(binding)
