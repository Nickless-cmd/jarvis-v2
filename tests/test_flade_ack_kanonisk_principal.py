"""Regressionstests for kanonisk principal i render-ACK-scope (23/12-2026).

Fundet: ``RunScope.principal`` blev bygget fra tokenets ``sub`` / ``run.user_id``
(Discord-id), mens ``chat_sessions.owner_user_id`` efter P1-migrationen er det
kanoniske ``users.user_id``. Join'et i ``capture_generation`` fejlede derfor
(``gate=generation``) og intet tilbud blev udstedt.
"""
from __future__ import annotations

from core.services import flade_render_ack_state as ack
from core.services import flade_active_recovery as far


def test_canonical_principal_henfoerer_discord_id(monkeypatch):
    from core.services import routine_migration as rm
    monkeypatch.setattr(rm, "resolve_canonical_identity",
                        lambda v: "canonical-1" if v == "discord-1" else None)
    assert ack.canonical_principal("discord-1") == "canonical-1"


def test_canonical_principal_ukendt_eller_fejl_er_fail_closed(monkeypatch):
    from core.services import routine_migration as rm

    def boom(*a, **k):
        raise RuntimeError("db nede")

    monkeypatch.setattr(rm, "resolve_canonical_identity", boom)
    assert ack.canonical_principal("discord-1") == ""
    assert ack.canonical_principal("") == ""


def test_scope_bruger_kanonisk_principal(monkeypatch):
    from core.services import routine_migration as rm
    monkeypatch.setattr(rm, "resolve_canonical_identity",
                        lambda v: "canonical-1" if v == "discord-1" else None)
    monkeypatch.setattr(far, "current_workspace_name", lambda: "bjorn", raising=False)

    class Run:
        user_id = "discord-1"
        session_id = "chat-1"
        run_id = "visible-1"

    scope = far._scope(Run())
    assert scope.principal == "canonical-1"


def test_ukendt_principal_falder_tilbage_til_raa_og_afvises_af_join(monkeypatch):
    from core.services import routine_migration as rm
    monkeypatch.setattr(rm, "resolve_canonical_identity", lambda v: None)
    monkeypatch.setattr(far, "current_workspace_name", lambda: "bjorn", raising=False)

    class Run:
        user_id = "ukendt-id"
        session_id = "chat-1"
        run_id = "visible-1"

    scope = far._scope(Run())
    assert scope.principal == "ukendt-id"
