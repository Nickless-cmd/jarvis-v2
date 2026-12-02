"""Isoleret HTTP-harness til A1: den ÆGTE MCP-server bag den ÆGTE middleware.

Startes som subprocess af `tests/test_mcp_real_transport_a1.py`. Argumenter:
  argv[1] = workspace-mappe (tmp)   argv[2] = port

Alt der kan mutere eller læse live-tilstand peges på tmp/stubbe FØR appen
bygges. Scriptet er bevidst selvstændigt: det importerer den produktive
`mcp_server.py` uændret og lægger kun isolation omkring den.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

WORKSPACE = Path(sys.argv[1])
PORT = int(sys.argv[2])


def main() -> None:
    import uvicorn

    from apps.api.jarvis_api import mcp_server as ms

    # --- isolation: workspace -------------------------------------------
    (WORKSPACE / "MEMORY.md").write_text("harness-hukommelse", encoding="utf-8")
    (WORKSPACE / "SOUL.md").write_text("harness-sjael", encoding="utf-8")
    (WORKSPACE / "IDENTITY.md").write_text("harness-identitet", encoding="utf-8")
    (WORKSPACE / "USER.md").write_text("harness-bruger", encoding="utf-8")
    ms.ensure_default_workspace = lambda: WORKSPACE

    # --- isolation: DB-læsere -------------------------------------------
    ms.get_protected_inner_voice = lambda: {"stemme": "stub"}
    ms.get_private_self_model = lambda: {"selv": "stub"}
    ms.get_private_retained_memory_record = lambda: {"post": "stub"}
    ms.recent_private_retained_memory_records = lambda limit=10: [{"post": "stub"}]
    ms.list_chat_sessions = lambda: [{"id": "s1", "title": "stub"}]
    ms.get_chat_session = lambda sid: {"id": sid, "messages": []}
    ms.create_chat_session = lambda title="": {"id": "mcp-stub"}

    # --- isolation: central-terminal (måles, udføres ikke) --------------
    kaldt: list[str] = []

    def _stub_run_command(line: str):
        kaldt.append(str(line))
        return {"executed": True, "line": line, "kaldt": list(kaldt)}

    import core.services.central_terminal as ct

    ct.run_command = _stub_run_command

    # --- isolation: visible run -----------------------------------------
    async def _tom(**_kw):
        yield "event: done\ndata: {}\n\n"

    import core.services.visible_runs as vr

    vr.start_visible_run = _tom

    # --- probe: kan et værktøj overhovedet se HTTP-konteksten? -----------
    # Registreres KUN i harness-processen. Det er den måling A3's design
    # hviler på: hvis identiteten ikke kan nås inde fra funktionen, duer
    # hverken contextvar eller request.state som gate.
    @ms.mcp.tool
    def _a1_probe_kontekst() -> str:
        """A1-probe: hvad kan værktøjet se af kaldets identitet?"""
        import json as _json

        from fastmcp.server.dependencies import get_http_request

        try:
            req = get_http_request()
        except Exception as exc:
            return _json.dumps({"kunne_ikke_hente_request": str(exc)})
        state = {}
        raw = getattr(req.state, "_state", None)
        if isinstance(raw, dict):
            for nøgle, værdi in raw.items():
                if isinstance(værdi, (str, int, float, bool)) or værdi is None:
                    state[nøgle] = værdi
        auth = req.headers.get("authorization", "")
        return _json.dumps(
            {
                "state": state,
                "har_authorization": bool(auth),
                "authorization_laengde": len(auth),
                "jarvisx_headers": sorted(
                    k for k in req.headers if k.lower().startswith("x-jarvisx")
                ),
            },
            ensure_ascii=False,
        )

    # Probe-værktøjet findes KUN i harness-processen, men gaten kræver en
    # deklareret kontrakt — ellers afviser default-deny målingen selv. Det er
    # præcis kontrakten der virker: kontrakten erklæres her, i testkoden.
    from core.services.mcp_capabilities import TOOL_CAPABILITIES

    TOOL_CAPABILITIES["_a1_probe_kontekst"] = ("debug.probe", False)

    # --- den ægte app + den ægte middleware ------------------------------
    from starlette.middleware.base import BaseHTTPMiddleware

    from apps.api.jarvis_api.middleware.jarvisx_user_routing import (
        jarvisx_user_routing_middleware,
    )

    app = ms.mcp.http_app(path="/mcp")

    async def _dispatch(request, call_next):
        return await jarvisx_user_routing_middleware(request, call_next)

    app.add_middleware(BaseHTTPMiddleware, dispatch=_dispatch)

    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="error")


if __name__ == "__main__":
    main()
