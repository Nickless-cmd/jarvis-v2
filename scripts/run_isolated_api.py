"""Start the API against a throwaway database — for the standalone live probes.

The pytest suite isolates itself through ``tests/conftest.py``. The probes that
drive a real browser against a real API have no such fixture: they start a
server, and that server would otherwise open the production database and run
its migrations against it. Measured 9/12-2026: an E2E run reached the live
database, and the probe that follows the same path would have done the same.

This launcher is the isolation for that path. It patches ``db_core.DB_PATH``
BEFORE the app is imported, refuses any path that resolves to the production
database, and builds the schema in the temp file. The production database is
never opened, so a probe can never migrate it.

Usage:
    python scripts/run_isolated_api.py --port 8099
    JARVIS_ISOLATED_DB=/tmp/x/jarvis.db python scripts/run_isolated_api.py
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))


def _account_home() -> Path:
    """The account's home directory, even when HOME points somewhere else.

    The probe sets HOME to its throwaway directory so the runtime inside it
    reads isolated config — which also moves ``Path.home()``. The guard must
    still know where the live database is, so it asks the account database
    instead of the environment.
    """
    try:
        import pwd
    except ImportError:  # Windows har ingen pwd-database; miljøets HOME er det nærmeste
        return Path.home()
    try:
        return Path(pwd.getpwuid(os.getuid()).pw_dir)
    except (KeyError, OSError):  # uid uden passwd-post — fald tilbage til miljøets HOME
        return Path.home()


def production_db_path() -> Path:
    """The live database, resolved the same way the runtime resolves it."""
    return (_account_home() / ".jarvis-v2" / "state" / "jarvis.db").resolve()


def resolve_db_path(explicit: str | None = None) -> Path:
    """Return an isolated database path; refuse the production one.

    A probe that points at the live database is not a probe — it is a migration
    of production state under test. This fails closed instead.
    """
    if explicit:
        candidate = Path(explicit).expanduser()
        if not candidate.is_absolute():
            raise RuntimeError(f"isolated DB path must be absolute: {explicit}")
    else:
        candidate = Path(tempfile.mkdtemp(prefix="jarvis-probe-")) / "jarvis.db"
    resolved = candidate.resolve()
    prod = production_db_path()
    if resolved == prod or resolved.parent == prod.parent:
        raise RuntimeError(
            f"refusing to run the API against the production database ({prod}); "
            "point JARVIS_ISOLATED_DB at a throwaway file"
        )
    return resolved


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8099)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument(
        "--db",
        default=os.environ.get("JARVIS_ISOLATED_DB"),
        help="absolute path to a throwaway database (default: a fresh temp dir)",
    )
    args = parser.parse_args(argv)

    db_path = resolve_db_path(args.db)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    # Patch BEFORE the app is imported: any module that binds DB_PATH at import
    # time must bind the isolated path, not the production one.
    from core.runtime import db_core

    db_core.DB_PATH = db_path
    # Same import the app itself uses (``apps/api/jarvis_api/app.py``):
    # ``core.runtime.db`` pulls ``db_users`` in the right order. Importing
    # ``db_schema`` directly raised a circular import inside
    # ``db_users._ensure_users_table`` and the launcher died before binding a
    # port — the probe then talked to whatever else answered there.
    from core.runtime.db import init_db

    init_db()

    # A fresh probe database can receive two feedback reads concurrently on
    # the first page load. Prepare the existing lazy schema before serving so
    # its first-use migration is not raced by the two requests.
    from core.runtime.db import connect
    from core.services.message_feedback import _sikr_tabel
    with connect() as conn:
        _sikr_tabel(conn)

    # Fail closed on a port someone else already owns: a probe must never
    # measure a foreign process that happens to answer on the same port.
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as port_probe:
        try:
            port_probe.bind((args.host, args.port))
        except OSError as exc:
            raise SystemExit(
                f"isolated API: {args.host}:{args.port} is already in use ({exc}); "
                "pick a free port with --port"
            ) from exc

    print(f"isolated API: db={db_path} port={args.port}", file=sys.stderr, flush=True)

    import uvicorn

    probe = os.environ.get("HEADER_PROBE_FILE", "").strip()
    eval_mode = os.environ.get("JARVIS_EVAL_MODE", "").strip()
    if probe or eval_mode == "hermetic":
        import json as _json
        from apps.api.jarvis_api.app import app as _app

        if probe:

            @_app.middleware("http")
            async def _probe_headers(request, call_next):
                if request.url.path.startswith("/chat/stream"):
                    try:
                        with open(probe, "a", encoding="utf-8") as fh:
                            fh.write(_json.dumps({
                                "path": request.url.path,
                                "method": request.method,
                                "render_ack": request.headers.get("x-jarvis-render-ack"),
                                "has_authorization": bool(request.headers.get("authorization")),
                            }) + "\n")
                    except OSError:  # probe-logning er telemetri og må ikke vælte requesten
                        pass
                return await call_next(request)

        if eval_mode == "hermetic":
            # Eval-only credential-binding: sandboxen har kun en pladsholder-
            # nøgle; den rigtige ligger hos proxyen på værten. Den ene providers
            # base-url peges derfor på proxyen her i processen — ingen bred
            # montering af produktions-HOME eller credentials.
            proxy_url = os.environ.get("JARVIS_EVAL_PROVIDER_PROXY", "").strip()
            if proxy_url:
                from core.services import cheap_provider_catalogue as _eval_cat

                _eval_cat.CHEAP_PROVIDER_DEFAULTS["deepseek"]["base_url"] = proxy_url

            # Eval-only krog: den faktiske runtime-clock i DENNE proces. En
            # korrekt JARVIS_EVAL_MODE er nødvendig, men ikke evidens for at
            # clock.now_utc() returnerer den simulerede tid.
            from fastapi import APIRouter

            from core.runtime import clock as _eval_clock

            _eval_router = APIRouter()

            @_eval_router.get("/_eval/clock")
            def _eval_clock_probe():
                return {
                    "now": _eval_clock.now_utc().isoformat(),
                    "pid": os.getpid(),
                    "eval_mode": os.environ.get("JARVIS_EVAL_MODE", ""),
                    "attempt_id": os.environ.get("JARVIS_ATTEMPT_ID", ""),
                }

            _app.include_router(_eval_router)

        uvicorn.run(_app, host=args.host, port=args.port, log_level="warning")
    else:
        uvicorn.run(
            "apps.api.jarvis_api.app:app", host=args.host, port=args.port, log_level="warning"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
