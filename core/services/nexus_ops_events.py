"""Registry access to the existing external MCP Events protocol, without a second store."""
from __future__ import annotations

from typing import Any
from core.services.nexus_operation_contract import Operation
from core.services.nexus_events import rpc, callback_guard, subscriptions


def _call(method: str, mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    from core.services.nexus_collaboration import er_ekstern_principal
    if not mandate or not er_ekstern_principal(str(mandate.get('principal_id') or '')):
        return {'status': 'error', 'code': 'NOT_EXTERNAL', 'error': 'MCP Events subscriptions are for external principals'}
    try:
        return rpc.handle(method, params, mandate, post=callback_guard.post_pinned)
    except subscriptions.RpcError as exc:  # preserve typed protocol refusals in the registry response
        return {'status': 'error', 'code': 'EVENTS_REFUSED', 'rpc_error': exc.as_error()}


def _list(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    return _call('events/list', mandate, params)


def _subscribe(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    return _call('events/subscribe', mandate, params)


def _unsubscribe(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    return _call('events/unsubscribe', mandate, params)


_DELIVERY = {'type': 'object', 'properties': {
    'mode': {'type': 'string', 'enum': ['webhook']},
    'url': {'type': 'string'},
    'secret': {'type': 'string', 'writeOnly': True},
}, 'required': ['mode', 'url', 'secret'], 'additionalProperties': False}
_SUBSCRIBE = {'type': 'object', 'properties': {
    'name': {'type': 'string'}, 'arguments': {'type': 'object'},
    'delivery': _DELIVERY, 'ttlMs': {'type': ['integer', 'null']},
}, 'required': ['name', 'delivery'], 'additionalProperties': False}
_UNSUBSCRIBE = {'type': 'object', 'properties': {
    'name': {'type': 'string'}, 'arguments': {'type': 'object'},
    'delivery': {'type': 'object', 'properties': {'url': {'type': 'string'}}, 'required': ['url']},
}, 'required': ['name', 'delivery'], 'additionalProperties': False}


def _operation(name: str, summary: str, loader: Any, schema: dict[str, Any], mutation: bool) -> Operation:
    return Operation(
        id='events.' + name, version='1', domain='events', summary=summary,
        capability='events.subscribe', mutation=mutation, approval='none',
        principal_scope='external',
        object_boundary='external principal own subscriptions; signed callback verification and existing SSRF guards',
        service='nexus_events.rpc.handle', evidence='existing event catalogue or durable subscription record; never proof of model activation',
        input_schema=schema, status='tested', load=loader,
        limits={'max_subscriptions': subscriptions.MAX_SUBSCRIPTIONS_PER_PRINCIPAL,
                'max_ttl_ms': subscriptions.MAX_TTL_MS},
    )


OPERATIONS = {
    'events.list': _operation('list', 'Discover existing signed webhook event types and argument schemas', _list,
                             {'type': 'object', 'properties': {}, 'additionalProperties': False}, False),
    'events.subscribe': _operation('subscribe', 'Create or refresh your existing MCP Events webhook subscription', _subscribe, _SUBSCRIBE, True),
    'events.unsubscribe': _operation('unsubscribe', 'Idempotently remove only your own webhook subscription', _unsubscribe, _UNSUBSCRIBE, True),
}
