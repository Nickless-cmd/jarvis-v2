"""MCP discovery follows the same principal contract as direct calls."""
import asyncio

import pytest
from fastmcp import Client

from apps.api.jarvis_api import mcp_server
from core.services import mcp_capabilities as caps


@pytest.mark.parametrize('uid,role', [('bjorn', 'owner'), ('mikkel', 'member'),
                                    ('visitor', 'guest'), (None, None)])
def test_discovery_only_returns_authorized_definitions(monkeypatch, uid, role):
    monkeypatch.setattr(mcp_server, '_principal_fra_request', lambda: (uid, role))

    async def discover():
        async with Client(mcp_server.mcp) as client:
            return (await client.list_tools(), await client.list_resources(),
                    await client.list_resource_templates())

    tools, resources, templates = asyncio.run(discover())
    assert {tool.name for tool in tools} == {
        name for name in caps.TOOL_CAPABILITIES if caps.authorize_tool(role, name, uid)[0]
    }
    assert {str(resource.uri) for resource in resources} == {
        uri for uri in caps.RESOURCE_CAPABILITIES
        if '{' not in uri and caps.authorize_resource(role, uri, uid)[0]
    }
    assert {template.uriTemplate for template in templates} == {
        uri for uri in caps.RESOURCE_CAPABILITIES
        if '{' in uri and caps.authorize_resource(role, uri, uid)[0]
    }
