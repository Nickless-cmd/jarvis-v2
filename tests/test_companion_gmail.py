"""Den private Gmail-række gennem den rigtige autentifikations-middleware."""
import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
from apps.api.jarvis_api.routes.companion import router
from core.services import connectors, gmail_connector, oauth_store

PATH = "/companion/gmail/important"
LABELS = ["INBOX", "IMPORTANT", "UNREAD"]


def _headers(role="member"):
    from core.runtime.jarvisx_auth import issue_token

    bearer = issue_token(user_id="tester", role=role)["token"]
    return {"Authorization": f"Bearer {bearer}", "X-JarvisX-User": "other"}


@pytest.fixture
def feed(monkeypatch):
    app = FastAPI()
    app.middleware("http")(jarvisx_user_routing_middleware)
    app.include_router(router)
    calls = []
    grants = {
        "tester": {"access_token": "fixture", "scope": " ".join(connectors.oauth_request_for("gmail")[1])}
    }
    settings = {"tester": {"gmail": True}}

    def token(uid, provider):
        assert provider == "google"
        return grants.get(uid)

    def transport(self, request):
        calls.append(request)
        mid = request.url.path.split("/")[-1]
        if mid == "messages":
            return httpx.Response(200, json={"messages": [{"id": i} for i in "abcd"]})
        if mid == "b":
            return httpx.Response(404)
        return httpx.Response(200, json={
            "id": mid, "labelIds": LABELS if mid == "a" else LABELS[:2],
            "internalDate": "123", "snippet": "private",
            "payload": {"body": "private", "headers": [
                {"name": "From", "value": "Test <private@example.org>"},
                {"name": "Subject", "value": "Hej\r\n fra\u202e testen"},
            ]},
        })

    monkeypatch.setattr(connectors, "_enabled_store", lambda: settings)
    monkeypatch.setattr(oauth_store, "get_token", token)
    monkeypatch.setattr(gmail_connector, "get_fresh_token", token)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", transport)
    return TestClient(app), calls, grants, settings


def test_only_verified_users_with_gmail_permission(feed):
    client, calls, _, _ = feed
    assert client.get(PATH, headers={"X-JarvisX-User": "tester"}).status_code == 401
    assert client.get(PATH, headers=_headers("guest")).status_code == 403
    assert not calls


def test_only_own_metadata_and_still_unread(feed):
    client, calls, _, _ = feed
    response = client.get(PATH + "?user_id=other", headers=_headers())
    assert response.status_code == 200
    assert response.headers["cache-control"] == "private, no-store"
    assert response.json() == {"items": [{
        "id": "a", "sender": "Test", "subject": "Hej fra testen", "received_ms": 123,
    }], "more": True}
    assert len(calls) == 4
    assert all(r.method == "GET" and r.url.host == "gmail.googleapis.com" for r in calls)
    assert calls[0].url.params.get_list("labelIds") == LABELS
    for request in calls[1:]:
        assert request.url.params["format"] == "metadata"
        assert request.url.params.get_list("metadataHeaders") == ["From", "Subject"]
        assert "snippet" not in request.url.params["fields"]


@pytest.mark.parametrize("reason", ["disabled", "disconnected", "calendar", "expired"])
def test_not_connected_or_disabled_skips_google(feed, reason):
    client, calls, grants, settings = feed
    if reason == "disabled":
        settings["tester"]["gmail"] = False
    if reason == "disconnected":
        grants.clear()
    if reason == "calendar":
        grants["tester"]["scope"] = "calendar"
    if reason == "expired":
        grants["tester"]["expires_at"] = 1
    assert client.get(PATH, headers=_headers()).json() == {"items": []}
    assert not calls


def test_account_changed_before_result(feed, monkeypatch):
    client, calls, _, _ = feed
    initial = oauth_store.get_token
    monkeypatch.setattr(oauth_store, "get_token", lambda *args: {} if calls else initial(*args))
    assert client.get(PATH, headers=_headers()).json() == {"items": []}
    assert calls


def test_generic_error_without_provider_details(feed, monkeypatch):
    client, _, _, _ = feed
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", lambda *_: httpx.Response(500, text="private"))
    response = client.get(PATH, headers=_headers())
    assert response.status_code == 503
    assert "private" not in response.text
