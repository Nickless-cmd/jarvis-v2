"""Row 89: two independent Chromium clients against real HTTP and pilot-ON DB.

The fixture page runs the production Desk revision and feedback clients and
uses browser fetch for hostile requests a normal Desk UI would never construct. No API responses are
mocked. A server-side rendezvous proves both browsers have outstanding requests
in every paired operation before either is delivered to the real middleware.
"""
from __future__ import annotations

import asyncio
import json
import os
import socket
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import urlencode

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from playwright.async_api import async_playwright


RUNDS = 3
INSTANCE = "shared-block#L1"
SURFACE = "same-surface-id"
_PLAYWRIGHT_BROWSERS_PATH = os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or str(
    Path.home() / ".cache" / "ms-playwright"
)


def _seed_users():
    from core.identity import user_db, users
    from core.identity.workspace_context import reset_context, set_context
    from core.runtime.jarvisx_auth import issue_token
    from core.services.chat_sessions import append_chat_message, create_chat_session

    result = []
    for name in ("alfa", "beta"):
        user = user_db.create_user(email=f"{name}@example.test", name=name,
                                   password="password123")  # pragma: allowlist secret
        uid, workspace = user["user_id"], user["workspace"]
        users.add_user(discord_id=uid, name=name, workspace=workspace)
        context = set_context(workspace_name=workspace, user_id=uid, role="member")
        try:
            session = str(create_chat_session(title=name)["id"])
            source = {"type": "control", "fields": [
                {"kind": "slider", "bind": "x", "label": "X", "min": 0, "max": 100},
            ]}
            content = "```jarvis-ui\n" + json.dumps(source) + "\n```"
            message = append_chat_message(
                session_id=session, role="assistant", content=content,
                content_json=json.dumps([{"type": "text", "text": content,
                                          "blok_id": "shared-block"}]),
                user_id=uid, workspace_name=workspace,
            )
        finally:
            reset_context(context)
        result.append({"uid": uid, "workspace": workspace, "session_id": session,
                       "besked_id": str(message["id"]), "typ": "control",
                       "instans": INSTANCE,
                       "token": issue_token(user_id=uid, role="member")["token"]})
    return result


def _scope(user):
    return {key: user[key] for key in ("workspace", "session_id", "besked_id", "typ", "instans")}


def _query(user):
    return urlencode({**_scope(user), "binds": "x"})


def _app():
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes.chat_feedback import router as feedback_router
    from apps.api.jarvis_api.routes.chat_run_streams import router as run_router
    from apps.api.jarvis_api.routes.flade_revision_rute import router as revision_router

    app = FastAPI()
    app.middleware("http")(jarvisx_user_routing_middleware)
    app.include_router(revision_router)
    app.include_router(feedback_router, prefix="/chat")
    app.include_router(run_router)
    barrier = asyncio.Barrier(2)
    arrivals = []

    @app.middleware("http")
    async def rendezvous(request: Request, call_next):
        if request.url.path.startswith(("/flade/revision", "/chat/")):
            arrivals.append(request.url.path)
            await asyncio.wait_for(barrier.wait(), timeout=10)
        return await call_next(request)

    @app.get("/health")
    async def fixture_page():
        return HTMLResponse("<!doctype html><title>Row 89 browser probe</title>")

    return app, arrivals


def _desk_bundle():
    desk = Path(__file__).resolve().parents[1] / "apps" / "jarvis-desk"
    return subprocess.run(
        [str(desk / "node_modules" / ".bin" / "esbuild"), "--bundle",
         "--platform=browser", "--format=iife", "--global-name=Row89Desk", "--loader=ts"],
        cwd=desk, input=(
            "export {gemFladeRevision, hentFladeRevision, listFladeRevisioner} "
            "from './src/lib/fladeRevision';\n"
            "export {sendSurfaceFeedback, hentSurfaceFeedback} from './src/lib/feedbackApi';"
        ), text=True, capture_output=True, check=True,
    ).stdout


async def _exercise(origin, users, bundle):
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        try:
            contexts = [await browser.new_context() for _ in users]
            pages = [await context.new_page() for context in contexts]
            for page, user in zip(pages, users):
                await page.goto(origin + "/health")
                await page.add_script_tag(content=bundle)
                # Same key and origin, but two independent storage partitions.
                await page.evaluate("token => localStorage.setItem('jarvis:web-auth', "
                                    "JSON.stringify({origin: location.origin, authToken: token}))",
                                    user["token"])
            for page, user in zip(pages, users):
                assert await page.evaluate("JSON.parse(localStorage.getItem('jarvis:web-auth')).authToken") == user["token"]

            async def pair(paths, bodies=(None, None)):
                return await asyncio.gather(*(
                    page.evaluate("""async ({path, body}) => {
                        const headers = {
                            Authorization: 'Bearer ' + JSON.parse(localStorage.getItem('jarvis:web-auth')).authToken,
                            'Content-Type': 'application/json',
                        };
                        const response = await fetch(path, {
                            method: body === null ? 'GET' : 'POST', headers,
                            body: body === null ? undefined : JSON.stringify(body),
                            signal: AbortSignal.timeout(20000),
                        });
                        const text = await response.text();
                        return {status: response.status, body: text ? JSON.parse(text) : null};
                    }""", {"path": path, "body": body})
                    for page, path, body in zip(pages, paths, bodies)
                ))

            async def desk_pair(method, arguments):
                return await asyncio.gather(*(
                    page.evaluate("""async ({method, args}) => {
                        const config = {apiBaseUrl: location.origin,
                            authToken: JSON.parse(localStorage.getItem('jarvis:web-auth')).authToken};
                        return await Row89Desk[method](config, ...args);
                    }""", {"method": method, "args": args})
                    for page, args in zip(pages, arguments)
                ))

            options = [{"workspace": user["workspace"], "identitet": {
                "sessionId": user["session_id"], "beskedId": user["besked_id"],
                "instans": INSTANCE}} for user in users]
            own_queries = [_query(user) for user in users]
            # Positive controls: each authenticated session has an empty revision and no live run.
            assert await pair([f"/flade/revision?{q}" for q in own_queries]) == [
                {"status": 200, "body": None}, {"status": 200, "body": None}]
            assert [r["status"] for r in await pair([
                f"/chat/sessions/{u['session_id']}/live" for u in users])] == [204, 204]
            votes = ["up", "down"]
            for revision in range(1, RUNDS + 1):
                values = [revision, 50 + revision]
                written = await desk_pair("gemFladeRevision", [
                    ["control", {"x": value}, {**opts, "expectedBaseRevision": revision - 1}]
                    for value, opts in zip(values, options)])
                for response, value in zip(written, values):
                    assert response is not None, written
                    assert response["revision"] == revision
                    assert response["state"] == {"x": value}
                assert written[0]["flade_id"] != written[1]["flade_id"]
                assert await desk_pair("hentFladeRevision", [
                    ["control", "x", opts] for opts in options]) == written

                # Both users try the other's exact identity, then forge only the
                # session/message while retaining their own workspace.
                forged = [{**_scope(other), "workspace": own["workspace"]}
                          for own, other in zip(users, reversed(users))]
                for targets in (list(map(_scope, reversed(users))), forged):
                    for path in ("/flade/revision", "/flade/revisioner"):
                        denied = await pair([f"{path}?{urlencode({**target, 'binds': 'x'})}"
                                             for target in targets])
                        _assert_denied(denied)
                    _assert_denied(await pair(["/flade/revision"] * 2, [
                        {**target, "state": {"x": 99}, "expected_base_revision": revision}
                        for target in targets]))

                feedback_paths = [f"/chat/messages/{u['besked_id']}/surface-feedback" for u in users]
                feedback = await desk_pair("sendSurfaceFeedback", [
                    [user["besked_id"], SURFACE, vote, user["session_id"]]
                    for user, vote in zip(users, votes)])
                assert [r["vote"] for r in feedback] == votes, feedback
                _assert_denied(await pair(list(reversed(feedback_paths)), [
                    {"surface_id": SURFACE, "vote": vote} for vote in votes]))
                read_paths = [f"/chat/sessions/{u['session_id']}/surface-feedback" for u in users]
                _assert_denied(await pair(list(reversed(read_paths))))
                _assert_denied(await pair([f"/chat/sessions/{u['session_id']}/live"
                                           for u in reversed(users)]))

            histories = await desk_pair("listFladeRevisioner", [
                ["control", "x", opts] for opts in options])
            for index, history in enumerate(histories):
                assert [(r["revision"], r["state"]) for r in history] == [
                    (revision, {"x": 50 * index + revision}) for revision in range(RUNDS, 0, -1)]
            feedback = await desk_pair("hentSurfaceFeedback", [[u["session_id"]] for u in users])
            for response, user, vote in zip(feedback, users, votes):
                assert response == {user["besked_id"]: {SURFACE: vote}}
        finally:
            await browser.close()


def _assert_denied(responses):
    for response in responses:
        assert response["status"] == 403, response
        assert set(response["body"]) == {"detail"}, response


def test_two_simultaneous_authenticated_browsers_pilot_on(isolated_runtime, monkeypatch):
    from core.runtime.db import get_runtime_state_value, set_runtime_state_value
    from core.runtime.db_core import connect
    from core.services.message_feedback import flade_stemmer_for_session

    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", _PLAYWRIGHT_BROWSERS_PATH)
    monkeypatch.setenv("JARVISX_AUTH_REQUIRED", "1")
    set_runtime_state_value("flade_revision_scope_pilot", True)
    users = _seed_users()
    assert users[0]["uid"] != users[1]["uid"]
    assert users[0]["workspace"] != users[1]["workspace"]
    bundle = _desk_bundle()
    app, arrivals = _app()
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, log_level="error", lifespan="off"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 10
            while not server.started and time.monotonic() < deadline:
                time.sleep(0.05)
            assert server.started
            asyncio.run(_exercise(f"http://127.0.0.1:{port}", users, bundle))
        finally:
            server.should_exit = True
            thread.join(timeout=10)
            assert not thread.is_alive()

    assert len(arrivals) == 2 * (2 + RUNDS * 12 + 2)
    assert get_runtime_state_value("flade_revision_scope_pilot") is True
    with connect() as conn:
        rows = conn.execute("SELECT owner, workspace, session_id, message_id, revision, payload "
                            "FROM flade_scoped_revisions").fetchall()
    assert len(rows) == len(users) * RUNDS
    assert {tuple(row)[:5] for row in rows} == {
        (u["uid"], u["workspace"], u["session_id"], u["besked_id"], revision)
        for u in users for revision in range(1, RUNDS + 1)}
    assert all(isinstance(row["payload"], bytes) for row in rows)
    for user, other in zip(users, reversed(users)):
        assert flade_stemmer_for_session(session_id=user["session_id"], user_id=other["uid"]) == {}
