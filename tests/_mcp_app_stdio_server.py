"""Rigtig (ekstern) MCP-server over stdio til række 65-testen.

Bygget på den officielle `mcp` SDK (low-level Server), fordi FastMCP 3.x selv
skjuler app-only værktøjer fra tools/list — MCP Apps-værten skal se dem og
filtrere selv. Serveren lister: forecast (model+app), app_refresh (kun app),
model_only (ingen ui-meta), samt to ui://-resources.
"""
import anyio
import mcp.types as t
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

URI = "ui://vejr/app"
OTHER = "ui://vejr/andet"
MIME = "text/html;profile=mcp-app"
srv = Server("vejr")


def _tool(name, vis=None):
    meta = {"ui": {"resourceUri": URI, "visibility": vis}} if vis else None
    return t.Tool(name=name, description=name, inputSchema={"type": "object"}, _meta=meta)


@srv.list_tools()
async def _list():
    return [_tool("forecast", ["model", "app"]), _tool("app_refresh", ["app"]),
            _tool("model_only")]


@srv.call_tool()
async def _call(name, arguments):
    text = {"forecast": f"sol i {(arguments or {}).get('by', 'x')}",
            "app_refresh": "opdateret", "model_only": "kun-model"}[name]
    return [t.TextContent(type="text", text=text)]


@srv.list_resources()
async def _res():
    return [t.Resource(uri=URI, name="app", mimeType=MIME),
            t.Resource(uri=OTHER, name="andet", mimeType=MIME)]


@srv.read_resource()
async def _read(uri):
    from mcp.server.lowlevel.helper_types import ReadResourceContents
    body = "<html><body>vejr-app</body></html>" if str(uri) == URI else \
        "<html><body>HEMMELIG</body></html>"
    return [ReadResourceContents(content=body, mime_type=MIME)]


async def main():
    async with stdio_server() as (r, w):
        await srv.run(r, w, srv.create_initialization_options())


if __name__ == "__main__":
    anyio.run(main)
