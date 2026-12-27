"""Session history: 404, ETag/304 og versioneret JSON."""
import pytest
from fastapi import HTTPException, Response


class _Headers(dict):
    def get(self, key, default=None):
        for k, v in self.items():
            if k.lower() == key.lower():
                return v
        return default


class _Request:
    def __init__(self, headers=None):
        self.headers = _Headers(headers or {})


def _patches(monkeypatch, *, projection=False):
    monkeypatch.setattr("core.services.agentic_checkpoints._unclassified_checkpoint_restricted",
                        lambda: projection)
    # Isolér cachedata. versioneret_json_svar binder cached_by_version ved
    # første import og ville ellers beholde en mock efter testens teardown.
    monkeypatch.setattr("core.services.central_projection_cache._VERSIONED", {})
    monkeypatch.setattr("core.services.central_projection_cache._STATS", {"hits": 0, "misses": 0})
    monkeypatch.setattr("core.services.mcp_app_legacy_redaction.redact", lambda s: s)
    monkeypatch.setattr("core.services.legacy_html_egress.redact_tree", lambda s: s)
    monkeypatch.setattr("core.identity.workspace_context.effective_role", lambda: "")
    monkeypatch.setattr("core.identity.workspace_context.current_role", lambda: "")
    seen = {}

    def fake_svar(**kw):
        seen.update(kw)
        return Response(content=b"{}", status_code=200)

    monkeypatch.setattr("core.services.versioneret_json_svar.versioneret_json_svar", fake_svar)
    return seen


def test_missing_session_is_404_after_both_checks(monkeypatch):
    from apps.api.jarvis_api.routes.chat_history_response import render_session_history
    _patches(monkeypatch)
    calls = []
    with pytest.raises(HTTPException) as exc:
        render_session_history(
            "s1", _Request(), Response(),
            access_check=lambda sid: calls.append(("access", sid)),
            remote_check=lambda sid, req: calls.append(("remote", sid)),
            get_version=lambda sid: None,
            get_session=lambda sid: None,
        )
    assert exc.value.status_code == 404
    assert calls == [("access", "s1"), ("remote", "s1")]


def test_matching_etag_returns_304_without_a_body(monkeypatch):
    from apps.api.jarvis_api.routes.chat_history_response import render_session_history
    _patches(monkeypatch)
    etag = 'W/"5:mcp-disabled-v1:html-enabled-v2"'
    resp = render_session_history(
        "s1", _Request({"if-none-match": etag}), Response(),
        access_check=lambda sid: None, remote_check=lambda sid, req: None,
        get_version=lambda sid: 5, get_session=lambda sid: {"id": sid},
    )
    assert resp.status_code == 304
    assert resp.headers["ETag"] == etag
    assert resp.headers["Cache-Control"] == "no-cache"


def test_returns_versioned_json_with_the_session(monkeypatch):
    from apps.api.jarvis_api.routes.chat_history_response import render_session_history
    seen = _patches(monkeypatch)
    resp = render_session_history(
        "s1", _Request({"accept-encoding": "gzip"}), Response(),
        access_check=lambda sid: None, remote_check=lambda sid, req: None,
        get_version=lambda sid: 5, get_session=lambda sid: {"id": sid},
    )
    assert resp.status_code == 200
    assert seen["etag"] == 'W/"5:mcp-disabled-v1:html-enabled-v2"'
    assert seen["accept_encoding"] == "gzip"
    assert seen["indhold"]() == {"session": {"id": "s1"}}


def test_projected_session_carries_contract_and_cache_scope(monkeypatch):
    from apps.api.jarvis_api.routes.chat_history_response import render_session_history
    seen = _patches(monkeypatch, projection=True)
    monkeypatch.setattr("core.services.chat_session_projection_scope.authorized_cache_scope",
                        lambda sid: "scope1")
    monkeypatch.setattr("core.services.tool_client_projection.project_historical_session",
                        lambda raw, session_id=None, client_catalog=None: raw)
    resp = render_session_history(
        "s1", _Request(), Response(),
        access_check=lambda sid: None, remote_check=lambda sid, req: None,
        get_version=lambda sid: 5, get_session=lambda sid: {"id": sid},
    )
    assert resp.status_code == 200
    assert seen["etag"].startswith('W/"5:') and seen["etag"].endswith('-projected:scope1"')
    assert seen["indhold"]()["presentation_contract"] == "registered_cards_v1"


def test_parallel_polls_share_work_but_recheck_access_and_version(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    from apps.api.jarvis_api.routes.chat_history_response import render_session_history
    from core.services import central_projection_cache as cache

    monkeypatch.setattr("core.services.agentic_checkpoints._unclassified_checkpoint_restricted", lambda: False)
    monkeypatch.setattr("core.identity.workspace_context.effective_role", lambda: "")
    monkeypatch.setattr("core.identity.workspace_context.current_role", lambda: "")
    started, release, waiting = Event(), Event(), Event()
    reads, checks, versions, redactions = [], [], [], []
    monkeypatch.setattr("core.services.legacy_html_egress.redact_tree",
                        lambda v: redactions.append(v["id"]) or v)

    def read(sid):
        reads.append(sid)
        if sid == "parallel-a":
            started.set()
            assert release.wait(5)
        return {"id": sid}

    def poll(sid, waiter=False):
        if waiter:
            waiting.set()
        return render_session_history(
            sid, _Request(), Response(), access_check=checks.append,
            remote_check=lambda s, r: None, get_version=lambda s: versions.append(s) or "v1",
            get_session=read,
        ).body

    cache.invalidate("chat:session:parallel-")
    try:
        with ThreadPoolExecutor(3) as pool:
            first = pool.submit(poll, "parallel-a")
            try:
                assert started.wait(5)
                second = pool.submit(poll, "parallel-a", True)
                assert waiting.wait(5)
                assert b"parallel-b" in pool.submit(poll, "parallel-b").result(timeout=3)
            finally:
                release.set()
            assert first.result() == second.result()
        assert reads.count("parallel-a") == redactions.count("parallel-a") == 1
        assert checks.count("parallel-a") == versions.count("parallel-a") == 2
    finally:
        cache.invalidate("chat:session:parallel-")
