"""Bound input and private validation failures for surface requests.

Pydantic errors can contain arbitrary request values, including malformed
Unicode that JSONResponse cannot encode. Do not reflect them to the client.
"""
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from starlette.responses import JSONResponse

_MAX_REQUEST_BYTES = 1024 * 1024


class PrivateRevisionRoute(APIRoute):
    max_request_bytes = _MAX_REQUEST_BYTES
    oversized_detail = "Revisionsinput er for stort"
    invalid_detail = "Ugyldigt revisionsinput"

    def get_route_handler(self):
        handler = super().get_route_handler()

        async def route(request):
            if request.method == "POST":
                # Count the actual stream, not just Content-Length: requests
                # may arrive in chunks or with an absent/misleading header.
                body = bytearray()
                async for chunk in request.stream():
                    if len(chunk) > self.max_request_bytes - len(body):
                        return JSONResponse(status_code=413, content={"detail": self.oversized_detail})
                    body.extend(chunk)
                # Starlette's Request.body() and stream() share this cache;
                # FastAPI must see the exact validated bytes afterwards.
                request._body = bytes(body)
            try:
                return await handler(request)
            except RequestValidationError:
                return JSONResponse(status_code=422, content={"detail": self.invalid_detail})

        return route


class PrivateFladeLogRoute(PrivateRevisionRoute):
    """Bound diagnostics input and never echo client-provided values."""
    # Legacy clients may escape every non-BMP character as a surrogate pair.
    max_request_bytes = 256 * 1024
    oversized_detail = "Loginput er for stort"
    invalid_detail = "Ugyldigt loginput"
