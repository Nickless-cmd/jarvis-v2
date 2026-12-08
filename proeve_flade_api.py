"""Isoleret API til browser-verifikation af G5.

Monterer den FAKTISKE rute-router fra worktreen paa en egen port, med
JARVIS_STATE_DIR peget paa en tmp-mappe — saa en proeve aldrig skriver i
den levende tilstand. En middleware saetter den samme workspace-kontekst
som den koerende API's auth-lag goer, saa `_kraev_owner` og
`_kraev_workspace` maales ad den faktiske vej.
"""
from __future__ import annotations

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from apps.api.jarvis_api.routes import flade_revision_rute as rute
from core.identity.workspace_context import reset_context, set_context

app = FastAPI(title="flade-proeve")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5174", "http://localhost:5174"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def _kontekst(request: Request, call_next):
    token = set_context(
        workspace_name="bjorn",
        user_id="bjorn",
        user_display_name="Bjørn",
        role="owner",
        channel="desk",
        session_id=request.query_params.get("session_id", ""),
    )
    try:
        return await call_next(request)
    finally:
        reset_context(token)


app.include_router(rute.router)

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8101, log_level="warning")
