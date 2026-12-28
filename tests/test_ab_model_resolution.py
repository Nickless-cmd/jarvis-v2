"""Reproduce the isolated A/B model decision without launching a model."""
import asyncio
import json

import httpx
import pytest


@pytest.mark.strikt_session_ejer
def test_ab_sql_owner_alone_does_not_select_deepseek(isolated_runtime, tmp_path, monkeypatch):
    from apps.api.jarvis_api.routes import chat, chat_stream_v2
    from core.identity import user_db, workspace_context
    from core.runtime import db_core, db_users
    from core.services import central_router_adapt, chat_sessions
    from core.services.visible_runs_sections import detached_run
    from scripts import ab_contextual_resolution as driver, run_isolated_api

    config = isolated_runtime.config
    db_path = run_isolated_api.resolve_db_path(str(db_core.DB_PATH))
    assert db_path.is_relative_to(tmp_path) and config.CONFIG_DIR.is_relative_to(tmp_path)
    settings = {"visible_model_provider": "deepseek", "visible_model_name": "deepseek-flash",
                "server_authoritative_runs": True}
    config.SETTINGS_FILE.write_text(json.dumps(settings), encoding="utf-8")
    actual = chat_stream_v2.load_settings()
    assert (actual.visible_model_provider, actual.visible_model_name) == ("deepseek", "deepseek-flash")
    uid = "synthetic-ab"
    db_users.insert_user_row(
        user_id=uid, email_hash="synthetic", email_enc=b"", name="Eval", role="owner",
        workspace="eval", password_hash="", discord_id_enc=b"", totp_seed_enc=b"",
        created_at="2026-12-24T21:50:16Z", updated_at="2026-12-24T21:50:16Z",
    )
    principal = user_db.get_user(uid)
    assert principal["role"] == "owner" and not principal["discord_id"]
    session_id = chat_sessions.create_chat_session(ejer=uid)["id"]
    requested = ("deepseek", "deepseek-flash")
    member_target = ("ollama", "deepseek-v4.1-flash:cloud")
    monkeypatch.setattr(chat_stream_v2, "_ollama_model_tags", lambda: {member_target[1]})
    observed = []

    class StopBeforeModel(Exception):
        pass

    def stop(**kwargs):
        observed.append(kwargs)
        raise StopBeforeModel

    monkeypatch.setattr(detached_run, "start_or_attach_user_run", stop)

    def send(request):
        assert request.url.path == "/chat/stream/v2"
        body = chat.ChatStreamRequest(**json.loads(request.content))
        assert (body.provider_choice, body.model) == requested
        with pytest.raises(StopBeforeModel):
            asyncio.run(chat_stream_v2.chat_stream_v2(body))
        return httpx.Response(503)  # Deliberately no generated reply or token ledger.

    registry = config.CONFIG_DIR / "users.json"
    token = workspace_context.set_context(
        workspace_name=principal["workspace"], user_id=principal["user_id"], role=principal["role"]
    )
    try:
        for registered, role, expected in [
            (None, None, member_target),
            ("different-id", "owner", member_target),
            (uid, "member", member_target),
            (uid, "owner", requested),
        ]:
            if registered is None:
                registry.unlink(missing_ok=True)
            else:
                registry.write_text(json.dumps({"users": [
                    {"discord_id": registered, "name": "Eval", "role": role, "workspace": "eval"}
                ]}), encoding="utf-8")
            observed.clear()
            with httpx.Client(transport=httpx.MockTransport(send), base_url="http://fixture.invalid") as client:
                result = driver.run_turn(client, session_id=session_id, message="kør E-målingen nu",
                                         token="synthetic", model=requested[1])
            assert result["status"] == 503
            run, = observed
            assert run["force_user_id"] == uid
            assert (run["eff_provider"], run["eff_model"]) == expected
            assert (run["provider_override"], run["model_override"]) == expected
            assert central_router_adapt.resolve_visible_model(
                provider_override=run["provider_override"], model_override=run["model_override"],
                default_provider=settings["visible_model_provider"], default_model=settings["visible_model_name"],
            ) == expected
    finally:
        workspace_context.reset_context(token)
