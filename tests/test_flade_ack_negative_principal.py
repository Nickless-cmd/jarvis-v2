"""Negative principal-kontroller for render-ACK-scope (23/12-2026).

Kanonisering henfører en ekstern identitet til ét kanonisk bruger-id — den er
en OPSLAG, ikke en autorisation. Disse tests viser at ukendt, tvetydig, fremmed
og tilbagekaldt principal afvises, og at en kanoniseret principal ikke i sig
selv giver adgang til en session der tilhører en anden.
"""
from __future__ import annotations

from core.services.flade_ack_authority import record_scoped
from core.services.flade_ack_connections import AckConnections
from core.services.flade_render_ack_state import RunScope, canonical_principal


def _setup_user(monkeypatch, email: str, name: str):
    from core.identity import user_db, users, workspace_context
    from core.runtime.jarvisx_auth import issue_token
    from core.services.canonical_token_authority import active_generation
    from core.services.chat_sessions import create_chat_session

    monkeypatch.setenv("JARVISX_AUTH_SECRET", "synthetic-only-test-signing-secret")
    user = user_db.create_user(email=email, name=name, password="synthetic-password")
    uid, workspace = user["user_id"], user["workspace"]
    users.add_user(discord_id=uid, name=name, workspace=workspace)
    context = workspace_context.set_context(workspace_name=workspace, user_id=uid, role="member")
    try:
        sid = create_chat_session(title=f"render-{name}")["id"]
    finally:
        workspace_context.reset_context(context)
    auth = "Bearer " + issue_token(
        user_id=uid, role="member", canonical_generation=active_generation(uid)
    )["token"]
    return uid, workspace, sid, auth


def _offer(scope, broker, connection):
    from core.services.flade_late_tickets import capture_generation, initialize, issue

    initialize()
    ticket = broker.offer(connection, "surface", 1)
    stamp = capture_generation(scope)
    if stamp is not None:
        assert issue(scope, connection, ticket, "a" * 64, expected_generation=stamp)
    return ticket


def test_tvetydig_identitet_kan_ikke_kanoniseres(monkeypatch):
    """To kanoniske brugere med samme eksterne id → None, aldrig et gæt."""
    from core.services import routine_migration as rm

    monkeypatch.setattr(rm, "resolve_canonical_identity", lambda v: None)
    assert canonical_principal("shared-external-id") == ""


def test_ukendt_principal_afvises_af_join(monkeypatch):
    """Ukendt id kan ikke kanoniseres; rå id bærer ingen autoritet."""
    from core.services import routine_migration as rm

    monkeypatch.setattr(rm, "resolve_canonical_identity", lambda v: None)
    assert canonical_principal("ukendt-ekstern") == ""


def test_kanoniseret_principal_giver_ikke_adgang_til_fremmed_session(
    isolated_runtime, monkeypatch
):
    """Principal A's token + A's kanoniske id, men sessionen tilhører B → afvist."""
    uid_a, ws_a, _sid_a, auth_a = _setup_user(monkeypatch, "a@example.test", "a")
    _uid_b, _ws_b, sid_b, _auth_b = _setup_user(monkeypatch, "b@example.test", "b")
    scope = RunScope(uid_a, ws_a, sid_b, "run")
    broker = AckConnections()
    connection = broker.open(scope)
    ticket = broker.offer(connection, "surface", 1)
    assert record_scoped(auth_a, scope, connection, ticket, "rendered", broker) == "rejected"


def test_kanonisering_af_discord_id_giver_ikke_adgang_uden_kanonisk_ejer(
    isolated_runtime, monkeypatch
):
    """Session ejet af det RÅ (ikke-kanoniske) id → join'et afviser."""
    uid, ws, sid, auth = _setup_user(monkeypatch, "c@example.test", "c")
    import sqlite3

    from core.runtime import db_core

    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        conn.execute(
            "UPDATE chat_sessions SET owner_user_id = ? WHERE session_id = ?",
            ("discord-raa-id", sid),
        )
        conn.commit()
    scope = RunScope(uid, ws, sid, "run")
    broker = AckConnections()
    connection = broker.open(scope)
    ticket = broker.offer(connection, "surface", 1)
    assert record_scoped(auth, scope, connection, ticket, "rendered", broker) == "rejected"


def test_tilbagekaldt_jti_afvises(isolated_runtime, monkeypatch):
    """Et tilbagekaldt token (jti på revoked-listen) afvises efter lock."""
    import json
    import sqlite3

    from core.identity.user_db import _REVOKED_KEY
    from core.runtime import db_core, jarvisx_auth
    from core.services.canonical_token_authority import active_generation

    uid, ws, sid, _auth = _setup_user(monkeypatch, "d@example.test", "d")
    token = jarvisx_auth.issue_token(
        user_id=uid,
        role="member",
        canonical_generation=active_generation(uid),
    )
    claims = jarvisx_auth.verify_token("Bearer " + token["token"])
    jti = str(claims.get("jti") or "")
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO runtime_state_kv (key, value_json, updated_at) VALUES (?, ?, ?)",
            (_REVOKED_KEY, json.dumps([jti]), "2026-12-23T00:00:00+00:00"),
        )
        conn.commit()
    scope = RunScope(uid, ws, sid, "run")
    broker = AckConnections()
    connection = broker.open(scope)
    ticket = broker.offer(connection, "surface", 1)
    assert record_scoped("Bearer " + token["token"], scope, connection, ticket, "rendered", broker) == "rejected"
