"""``POST /api/mermaid/render`` — autentificeret tekst→PNG-konvertering.

Dette er bevidst en generisk, stateless konvertering af klientleveret tekst,
ikke en projektion af et bestemt svar. Ruten læser ingen sessioner. Auth,
streaming body-loft, principal-scopet cache/singleflight, host-global
admission, sandbox og deadline ligger i ``core.services.mermaid_render``;
ruten er kun HTTP-grænsen og må ikke blive en omvej uden om facaden.
"""
from __future__ import annotations

import asyncio
import base64
import threading
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

router = APIRouter(prefix="/api/mermaid", tags=["mermaid"])

_BREDDE = 1400
_MAKS_HOEJDE = 1600


def _error(status: int, detail: str, code: str, retry_after: int | None = None) -> JSONResponse:
    headers = {"Cache-Control": "no-store"}
    if retry_after:
        headers["Retry-After"] = str(retry_after)
    return JSONResponse(
        status_code=status,
        content={"detail": detail, "code": code},
        headers=headers,
    )


def _kraev_bruger(request: Request) -> dict[str, Any] | JSONResponse:
    from core.runtime.jarvisx_auth import AuthError, verify_token

    auth = request.headers.get("authorization") or ""
    if not auth.lower().startswith("bearer "):
        return _error(401, "bearer token required", "unauthorized")
    try:
        claims = verify_token(auth)
    except AuthError as exc:
        # Det reelle interface har kun AuthError; beskeden skelner
        # utilgængelig backend ("... unavailable") fra ugyldig adgang.
        besked = str(exc).lower()
        if "unavailable" in besked:
            return _error(503, "auth authority unavailable", "auth_unavailable", 5)
        if "service principal" in besked:
            return _error(403, "service principal not permitted", "forbidden")
        return _error(401, "invalid token", "unauthorized")
    except Exception:  # uventet auth-fejl er backend, ikke brugerens token
        return _error(503, "auth authority unavailable", "auth_unavailable", 5)
    if not isinstance(claims, dict) or not str(claims.get("sub") or "").strip():
        return _error(401, "invalid token", "unauthorized")
    if claims.get("service_principal"):
        return _error(403, "service principal not permitted", "forbidden")
    return claims


def _render_png(
    kilde: str,
    *,
    principal: str = "route:test",
    generation: Any = None,
    cancel_event: threading.Event | None = None,
) -> tuple[bytes, int, int]:
    from core.services.mermaid_render import render_png

    return render_png(
        kilde,
        principal=principal,
        caller="api",
        generation=generation,
        bredde=_BREDDE,
        maks_hoejde=_MAKS_HOEJDE,
        cancel_event=cancel_event,
    )


@router.post("/render")
async def render_diagram(request: Request) -> JSONResponse:
    claims_or_error = _kraev_bruger(request)
    if isinstance(claims_or_error, JSONResponse):
        return claims_or_error
    claims = claims_or_error

    encoding = (request.headers.get("content-encoding") or "identity").strip().lower()
    if encoding not in {"", "identity"}:
        return _error(415, "content encoding not supported", "unsupported_encoding")

    from core.services.mermaid_render import (
        MAX_BODY_BYTES,
        MermaidFejl,
        _strict_json_object,
    )

    body = bytearray()
    async for chunk in request.stream():
        if len(chunk) > MAX_BODY_BYTES - len(body):
            return _error(413, "request body too large", "body_too_large")
        body.extend(chunk)
    try:
        payload = _strict_json_object(bytes(body).decode("utf-8"))
    except Exception:  # ugyldig JSON mappes til generisk 422 uden kildeekko
        return _error(422, "invalid request body", "invalid_body")
    if set(payload) != {"kilde"} or not isinstance(payload.get("kilde"), str):
        return _error(422, "invalid request body", "invalid_body")

    cancel_event = threading.Event()
    task = asyncio.create_task(asyncio.to_thread(
        _render_png,
        payload["kilde"],
        principal=f"user:{claims['sub']}",
        generation=claims.get("canonical_generation"),
        cancel_event=cancel_event,
    ))
    try:
        while True:
            done, _pending = await asyncio.wait({task}, timeout=0.1)
            if task in done:
                png, bredde, hoejde = task.result()
                break
            if await request.is_disconnected():
                cancel_event.set()
                return _error(499, "client disconnected", "renderer_cancelled")
    except MermaidFejl as exc:  # typed rendererfejl mappes til sin offentlige kode/status
        return _error(exc.http_status, str(exc), exc.code, exc.retry_after)
    except asyncio.CancelledError:
        cancel_event.set()
        raise

    return JSONResponse(
        content={
            "png_base64": base64.b64encode(png).decode("ascii"),
            "bredde": bredde,
            "hoejde": hoejde,
        },
        headers={"Cache-Control": "no-store"},
    )
