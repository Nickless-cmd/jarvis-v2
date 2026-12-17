from __future__ import annotations

from types import SimpleNamespace

import asyncio

import pytest
from fastapi import HTTPException


def test_execute_chat_tool_bruger_chat_scope_og_den_normale_gate(monkeypatch) -> None:
    from apps.api.jarvis_api.routes import flade_deferred_turn as route
    from core.tools.tool_scoping import current_tool_scope

    set_scope: list[str] = []

    monkeypatch.setattr(route, "get_tool_definitions", lambda scope=None: [
        {"function": {"name": "weather"}},
    ])

    def fake_execute(name: str, arguments: dict) -> dict:
        set_scope.append(current_tool_scope())
        return {"status": "ok", "name": name, "arguments": arguments}

    monkeypatch.setattr(route, "execute_tool", fake_execute)
    result, allowed = route._execute_chat_tool("weather", {"location": "Svendborg"})

    assert allowed == {"weather"}
    assert set_scope == ["chat"]
    assert result["status"] == "ok"


def test_execute_chat_tool_afviser_ukendt_foer_dispatch(monkeypatch) -> None:
    from apps.api.jarvis_api.routes import flade_deferred_turn as route

    monkeypatch.setattr(route, "get_tool_definitions", lambda scope=None: [])
    monkeypatch.setattr(route, "execute_tool", lambda *_: (_ for _ in ()).throw(AssertionError("bypass")))

    result, allowed = route._execute_chat_tool("bash", {"command": "echo bypass"})
    assert allowed == set()
    assert result is None


def _gemt_weather(monkeypatch, tmp_path, route, arguments):
    import json
    from core.runtime import db_core
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-route-test-key-' * 3)
    monkeypatch.setattr(db_core, "DB_PATH", tmp_path / "test.db")
    with db_core.connect() as conn:
        conn.execute('CREATE TABLE chat_sessions (session_id TEXT PRIMARY KEY)')
    node = {"type": "tool", "tool": "weather", "arguments": arguments, "label": "x"}
    content = "```jarvis-ui\n" + json.dumps(node) + "\n```"
    monkeypatch.setattr(route, "_source_message_content", lambda *_: content)
    from core.services import flade_action_receipt as _receipts
    _receipts.migrate()
    return content


def test_deferred_turn_er_bundet_til_kildebeskeden(monkeypatch, tmp_path) -> None:
    from apps.api.jarvis_api.routes import flade_deferred_turn as route

    content = _gemt_weather(monkeypatch, tmp_path, route, {"location": "Svendborg"})
    from core.services.flade_deferred_turn import erklaerede_nodeidentiteter
    from core.services import flade_action_manifest
    monkeypatch.setattr(flade_action_manifest, "enabled", lambda: False)

    body = route.DeferredToolTurnBody(address={
        "accountId": "owner-1",
        "conversationId": "chat-1",
        "sourceMessageId": "msg-1",
        "widgetInstanceId": erklaerede_nodeidentiteter(
            content, "msg-1", "weather", {"location": "Svendborg"},
        )[0],
        "contentRevision": 0,
    }, tool="weather", arguments={"location": "Svendborg"})
    monkeypatch.setattr(route, "_current_user_id", lambda: "owner-1")
    monkeypatch.setattr(route, "_current_workspace", lambda: "workspace")
    monkeypatch.setattr(route, "_authorise_manifest", lambda *_: None)
    monkeypatch.setattr(route, "_kraev_adgang", lambda _sid: None)
    monkeypatch.setattr(route, "_source_message_belongs", lambda mid, sid: (mid, sid) == ("msg-1", "chat-1"))
    monkeypatch.setattr(route, "_execute_chat_tool", lambda *_: ({"status": "ok", "temperature": 12}, {"weather"}))

    result = asyncio.run(route.flade_deferred_tool_turn(body, SimpleNamespace(
        state=SimpleNamespace(jarvis_user_id="owner-1", jarvis_token_metadata={"status": "verified", "principal": "owner-1"}))))
    assert result["status"] == "delivered"
    assert result["address"]["sourceMessageId"] == "msg-1"
    assert result["address"]["contentRevision"] == 1


def test_deferred_turn_afviser_en_besked_fra_en_anden_samtale(monkeypatch, tmp_path) -> None:
    from apps.api.jarvis_api.routes import flade_deferred_turn as route
    from core.runtime import db_core
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-route-test-key-' * 3)
    monkeypatch.setattr(db_core, 'DB_PATH', tmp_path / 'foreign.db')
    with db_core.connect() as conn:
        conn.execute('CREATE TABLE chat_sessions (session_id TEXT PRIMARY KEY)')
        conn.execute('CREATE TABLE runtime_state_kv (key TEXT PRIMARY KEY, value_json TEXT NOT NULL, updated_at TEXT NOT NULL)')
    from core.services import flade_action_receipt as _receipts
    _receipts.migrate()

    body = route.DeferredToolTurnBody(address={
        "conversationId": "chat-1", "sourceMessageId": "foreign",
        "widgetInstanceId": "widget-1", "contentRevision": 0,
    }, tool="weather", arguments={})
    monkeypatch.setattr(route, "_current_user_id", lambda: "owner-1")
    monkeypatch.setattr(route, "_current_workspace", lambda: "workspace")
    monkeypatch.setattr(route, "_authorise_manifest", lambda *_: None)
    monkeypatch.setattr(route, "_kraev_adgang", lambda _sid: None)
    monkeypatch.setattr(route, "_source_message_belongs", lambda *_: False)

    with pytest.raises(HTTPException) as caught:
        asyncio.run(route.flade_deferred_tool_turn(body, SimpleNamespace(
        state=SimpleNamespace(jarvis_user_id="owner-1", jarvis_token_metadata={"status": "verified", "principal": "owner-1"}))))
    assert caught.value.status_code == 404


def test_flag_off_keeps_legacy_deferred_turn_without_action_id(monkeypatch, tmp_path):
    from core.services import flade_action_manifest
    from apps.api.jarvis_api.routes import flade_deferred_turn as route
    content = _gemt_weather(monkeypatch, tmp_path, route, {})
    from core.services.flade_deferred_turn import erklaerede_nodeidentiteter
    monkeypatch.setattr(route, '_current_workspace', lambda: 'workspace')
    monkeypatch.setattr(flade_action_manifest, 'enabled', lambda: False)
    monkeypatch.setattr(route, '_kraev_adgang', lambda _: None)
    monkeypatch.setattr(route, '_source_message_belongs', lambda *_: True)
    monkeypatch.setattr(route, '_current_user_id', lambda: 'owner')
    monkeypatch.setattr(route, '_execute_chat_tool', lambda *_: ({'status': 'ok', 'temperature': 12}, {'weather'}))
    body = route.DeferredToolTurnBody(address={'conversationId': 'c', 'sourceMessageId': 'm',
                                              'widgetInstanceId': erklaerede_nodeidentiteter(
                                                  content, 'm', 'weather', {},
                                              )[0]}, tool='weather')
    result = asyncio.run(route.flade_deferred_tool_turn(body, SimpleNamespace(state=SimpleNamespace())))
    assert result['status'] == 'delivered'
    assert result['result']['temperature'] == 12


def test_flag_off_keeps_legacy_approval_status(monkeypatch):
    from core.services import flade_action_manifest, visible_runs
    from apps.api.jarvis_api.routes import flade_deferred_turn as route
    monkeypatch.setattr(flade_action_manifest, 'enabled', lambda: False)
    monkeypatch.setattr(route, '_kraev_adgang', lambda _: None)
    monkeypatch.setattr(route, '_source_message_belongs', lambda *_: True)
    monkeypatch.setattr(route, '_current_user_id', lambda: 'owner')
    monkeypatch.setattr(visible_runs, '_get_visible_approval_state', lambda _: {
        'session_id': 'c', 'status': 'approved', 'tool_status': 'ok', 'result_text': 'result'})
    body = route.DeferredApprovalStatusBody(address={'conversationId': 'c', 'sourceMessageId': 'm',
                                                     'widgetInstanceId': 'w'}, approvalId='a')
    result = asyncio.run(route.flade_deferred_tool_status(body, SimpleNamespace(state=SimpleNamespace())))
    assert result['status'] == 'delivered'
    assert result['result']['result'] == 'result'


def test_flag_off_does_not_downgrade_inflight_pilot_action(monkeypatch, tmp_path):
    from core.services import flade_action_manifest
    from apps.api.jarvis_api.routes import flade_deferred_turn as route
    from core.runtime import db_core
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-route-test-key-' * 3)
    monkeypatch.setattr(db_core, 'DB_PATH', tmp_path / 'inflight.db')
    with db_core.connect() as conn:
        conn.execute('CREATE TABLE chat_sessions (session_id TEXT PRIMARY KEY)')
        conn.execute('CREATE TABLE runtime_state_kv (key TEXT PRIMARY KEY, value_json TEXT NOT NULL, updated_at TEXT NOT NULL)')
    from core.services import flade_action_receipt as _receipts
    _receipts.migrate()
    monkeypatch.setattr(flade_action_manifest, 'enabled', lambda: False)
    monkeypatch.setattr(route, '_kraev_adgang', lambda _: None)
    monkeypatch.setattr(route, '_source_message_belongs', lambda *_: True)
    monkeypatch.setattr(route, '_execute_chat_tool', lambda *_: pytest.fail('pilot action downgraded'))
    body = route.DeferredToolTurnBody(actionId='pilot-intent', address={
        'conversationId': 'c', 'sourceMessageId': 'm', 'widgetInstanceId': 'w'}, tool='weather')
    with pytest.raises(HTTPException) as exc:
        asyncio.run(route.flade_deferred_tool_turn(body, SimpleNamespace(state=SimpleNamespace())))
    assert exc.value.status_code == 409
