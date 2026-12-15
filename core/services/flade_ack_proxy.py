"""Private loopback delivery of an ACK to the live stream owner.

Never put the bearer, ticket or scope in a URL or log. A failed or slow owner
is unknown, not evidence that a surface failed.
"""
from __future__ import annotations


async def forward_to_owner(location, scope, authorization: str, body: dict) -> bool | str:
    if (location.local_available or location.lifecycle != 'running'
            or location.producer_process not in {'api', 'runtime'}
            or location.run_id != scope.run or location.session_id != scope.session):
        return False
    try:
        import httpx
        from core.services.jarvisx_bridge import _INTERNAL_TOKEN_HEADER, _port_for_process, internal_dispatch_token
        token = internal_dispatch_token()
        if not token:
            return False
        payload = {**body, 'principal': scope.principal, 'workspace': scope.workspace}
        async with httpx.AsyncClient(timeout=httpx.Timeout(.5, connect=.2), trust_env=False) as client:
            response = await client.post(f'http://127.0.0.1:{_port_for_process(location.producer_process)}/api/internal/run-render-ack',
                                         headers={_INTERNAL_TOKEN_HEADER: token, 'Authorization': authorization}, json=payload)
        return 'pending_terminal' if response.status_code == 425 else response.status_code == 204
    except Exception:
        return False
