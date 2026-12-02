"""Isoleret HTTP-harness til A1/A2: den ÆGTE MCP-server bag den ÆGTE middleware.

Startes som subprocess af `tests/test_mcp_real_transport_a1.py`. Argumenter:
  argv[1] = workspace-mappe (tmp)   argv[2] = port

ISOLERING (målt 2/12-2026, commit e2f521b6e's opfølgning)
----------------------------------------------------------
`tests/conftest.py` har elleve autouse-værn, men de virker kun IN-PROCESS.
Et subprocess arver ingen af dem, og harness'en kunne derfor skrive til den
levende `events`-tabel gennem `event_bus.publish` — hvert værktøjskald i en
sikkerhedstest efterlod spor i produktionssystemets evidensgrundlag.

Rettelsen er ikke at stube hver enkelt skriver. Den er at flytte hele roden:
`core/runtime/config.py:4` beregner `JARVIS_HOME = Path.home() / ".jarvis-v2"`,
og `Path.home()` læser `HOME`. Sætter man `HOME` FØR `core.runtime.config`
importeres, flytter config, state, logs, cache, sessions, tool_results,
auth og workspaces med — fordi de alle er afledt af `JARVIS_HOME`.

Rækkefølgen er hele pointen, og derfor er den håndhævet: scriptet nægter at
starte hvis `JARVIS_TEST_ISOLATED_HOME` mangler, og nægter at fortsætte hvis
`JARVIS_HOME` efter import ikke ligger under den. En harness der tror den er
isoleret, men ikke er det, er værre end ingen harness — den giver grønne
tests der forurener.

Eventbus stub bes eksplicit: `publish` skriver asynkront til SQLite via en
writer-tråd (`core/eventbus/bus.py:127`), så en DB-omdirigering alene ville
flytte forureningen, ikke fjerne den. Recorderen samler i en liste og gør
den læsbar gennem probe-værktøjet — så testen kan SE hvad der blev publiceret.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

# ── 1. ISOLERING FØR ALT ANDET ────────────────────────────────────────────
# Denne blok kører før nogen import af `core.*`. Gør den ikke det, er
# `JARVIS_HOME` allerede låst til den ægte sti og hele scriptet er meningsløst.
_ISO_ROOT = os.environ.get("JARVIS_TEST_ISOLATED_HOME", "").strip()
if not _ISO_ROOT:
    sys.stderr.write(
        "HARNESS-ISOLERING MANGLER: JARVIS_TEST_ISOLATED_HOME er ikke sat. "
        "Harness'en nægter at starte, fordi den ellers ville læse og skrive i "
        "den levende ~/.jarvis-v2/ (state/jarvis.db, events, config, auth).\n"
    )
    raise SystemExit(2)

_ISO = Path(_ISO_ROOT)
os.environ["HOME"] = str(_ISO / "home")
(_ISO / "home").mkdir(parents=True, exist_ok=True)

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

WORKSPACE = Path(sys.argv[1])
PORT = int(sys.argv[2])

# Recorderen fyldes af eventbus-stubben og læses af probe-værktøjet.
EVENTS: list[dict] = []


def _verificér_isolation() -> None:
    """Fail-closed: stemmer virkeligheden ikke med hensigten, stop processen."""
    from core.runtime import config as _cfg

    jarvis_home = Path(_cfg.JARVIS_HOME).resolve()
    forventet = (_ISO / "home" / ".jarvis-v2").resolve()
    if jarvis_home != forventet:
        sys.stderr.write(
            "HARNESS-ISOLERING FEJLEDE: JARVIS_HOME peger på "
            f"{jarvis_home}, forventet {forventet}. Processen stopper frem for "
            "at skrive i den levende tilstand.\n"
        )
        raise SystemExit(3)

    from core.runtime import db_core

    db_sti = Path(str(db_core.DB_PATH)).resolve()
    if not str(db_sti).startswith(str(_ISO.resolve())):
        sys.stderr.write(
            f"HARNESS-ISOLERING FEJLEDE: DB_PATH peger på {db_sti}, som ligger "
            "uden for testroden. Processen stopper.\n"
        )
        raise SystemExit(4)

    # Auth-laget beregner sin sti ved import; den skal også være flyttet.
    from core.runtime import jarvisx_auth

    auth_sti = Path(str(jarvisx_auth._SETTINGS_FILE)).resolve()
    if not str(auth_sti).startswith(str(_ISO.resolve())):
        sys.stderr.write(
            f"HARNESS-ISOLERING FEJLEDE: auth-settings peger på {auth_sti}. "
            "Processen stopper.\n"
        )
        raise SystemExit(5)


def main() -> None:
    _verificér_isolation()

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

    # --- isolation: eventbus (recorder i stedet for SQLite-writer) -------
    # `publish` skriver asynkront til den kørende DB. Uden denne stub ville
    # hvert værktøjskald i en sikkerhedstest efterlade rækker i `events` —
    # også selv om DB_PATH er flyttet, fordi writer-tråden ejer sin egen
    # forbindelse. Recorderen giver desuden testen mulighed for at SE
    # attributionen, hvilket er hele pointen med A3's aktør-felt.
    from core.eventbus.bus import event_bus as _bus

    def _record_publish(kind, payload=None, **_kw):
        EVENTS.append({"kind": str(kind), "payload": dict(payload or {})})
        return len(EVENTS)

    _bus.publish = _record_publish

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

    # --- probe: hvad kan et værktøj se, og er isolationen ægte? ---------
    # Registreres KUN i harness-processen. Den bærer to målinger: kaldets
    # identitet (A3's design) og isoleringens tilstand (denne test).
    @ms.mcp.tool
    def _a1_probe_kontekst() -> str:
        """A1-probe: kaldets identitet, isoleringens tilstand og eventbus-fangst."""
        import json as _json

        from fastmcp.server.dependencies import get_http_request

        from core.runtime import config as _cfg
        from core.runtime import db_core as _dbc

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
                "isolering": {
                    "jarvis_home": str(_cfg.JARVIS_HOME),
                    "db_path": str(_dbc.DB_PATH),
                    "under_testrod": str(_cfg.JARVIS_HOME)
                    .startswith(str(_ISO)),
                    "events_fanget": len(EVENTS),
                },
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
