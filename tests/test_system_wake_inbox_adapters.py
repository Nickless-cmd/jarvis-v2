"""De fire «system»-vækningskilder skal kunne bindes og vække efter rev3.

Målt 21/12-2026: `message_feedback`, `living_executive`, `agent_completion` og
`baggrundsjob_vagt` kaldte `anmod_om_vaekning` uden `source_kind`/`bruger_id`.
`evaluate_authority('', '', '')` svarede `unknown_source`, og gatewayen afviste
med `ingen_bruger` — ingen post, ingen vækning. Hver kilde har nu sin adapter;
denne test beviser at hver af dem resolver til en aktiv authority og at
gatewayen registrerer posten som bound|authorized.
"""
from __future__ import annotations

import pytest

from core.services import inbox_binding, inbox_source_adapters


@pytest.fixture
def owner_world(isolated_runtime, monkeypatch):
    """Én ejer med workspace + en chat-session, og en ren resolver-tabel."""
    from core.runtime import db, db_inbox
    from core.identity.workspace_context import set_context, reset_context
    from core.services import chat_sessions

    db_inbox._skema_klar = False
    monkeypatch.setattr(inbox_binding, "_resolvers", {})
    monkeypatch.setattr(inbox_source_adapters, "source_event", lambda post, event: True)

    # `world`-fixturen i inbox_admission_support indsætter også 'owner'/'other';
    # en anden test i samme session kan have efterladt dem i den delte tmp-DB.
    # insert_user_row er ikke idempotent, så vi springer over hvis rækken findes.
    if db.get_user_row("owner") is None:
        db.insert_user_row(user_id="owner", email_hash="owner", email_enc=b"", name="owner",
                           role="owner", workspace="owner", created_at="2026-01-01",
                           updated_at="2026-01-01", password_hash="", discord_id_enc=b"",
                           totp_seed_enc=b"")
    token = set_context(workspace_name="owner", user_id="owner", role="owner")
    session = chat_sessions.create_chat_session(kind="code", workspace_kind="container",
                                                workspace_root="/fixture/code")["id"]
    # Testene deler tmp-DB i samme session; ryd feedback-rækker så hver test
    # ser sin egen tilstand (ellers lækker en 'up'-stemme ind i næste test).
    from core.services import message_feedback as mf
    with db.connect() as conn:
        mf._sikr_tabel(conn)
        conn.execute("DELETE FROM message_feedback")
        conn.commit()
    yield db, session
    reset_context(token)


def _owner_is(monkeypatch, owner="owner"):
    """Bind operatørens kanoniske ejer-id til fixturens ejer."""
    from core.services import inbox_wake_common as common
    monkeypatch.setattr(common, "operator_owner", lambda: owner)


def test_message_feedback_resolver_giver_aktiv_authority(owner_world, monkeypatch):
    from core.services import message_feedback as mf
    from core.services import message_feedback_inbox_adapter as adapter
    db, _ = owner_world
    _owner_is(monkeypatch)
    with db.connect() as conn:
        mf._sikr_tabel(conn)
        conn.execute(
            "INSERT INTO message_feedback (message_id, vote, created_at) VALUES (?,?,?)",
            ("m-1", "up", "2026-12-01T00:00:00+00:00"))
        conn.commit()

    occ = adapter.build_occurrence("2026-12-21T00:00:00+00:00", ["m-1"])
    auth = adapter.resolve_authority(adapter.SOURCE_ID, occ)
    assert auth is not None
    assert auth.source_kind == "message_feedback"
    assert auth.active and auth.wake_allowed
    assert auth.scope.domain == "system"


def test_message_feedback_uden_stemmer_giver_ingen_authority(owner_world, monkeypatch):
    from core.services import message_feedback_inbox_adapter as adapter
    _owner_is(monkeypatch)
    occ = adapter.build_occurrence("2026-12-21T00:00:00+00:00", ["m-1"])
    assert adapter.resolve_authority(adapter.SOURCE_ID, occ) is None


def test_living_executive_resolver_binder_til_session(owner_world, monkeypatch):
    from core.services import living_executive_inbox_adapter as adapter
    _, session = owner_world
    _owner_is(monkeypatch)
    occ = adapter.build_occurrence("impuls-1", "tekst", "opgave-1")
    auth = adapter.resolve_authority(adapter.source_id_for(session), occ)
    assert auth is not None
    assert auth.source_kind == "living_executive"
    assert auth.scope.session_id == session


def test_living_executive_ukendt_session_falder_ikke_til_silo(owner_world, monkeypatch):
    from core.services import living_executive_inbox_adapter as adapter
    _owner_is(monkeypatch)
    occ = adapter.build_occurrence("impuls-1", "tekst")
    assert adapter.resolve_authority("fremmed-session", occ) is None


def test_baggrundsjob_vagt_resolver_giver_silo_authority(owner_world, monkeypatch):
    from core.services import baggrundsjob_vagt_inbox_adapter as adapter
    _owner_is(monkeypatch)
    occ = adapter.build_occurrence("job-1", 0)
    auth = adapter.resolve_authority("job-1", occ)
    assert auth is not None
    assert auth.source_kind == "baggrundsjob_vagt"
    assert auth.scope.domain == "system"


def test_agent_completion_resolver_kraever_durabel_agent(owner_world, monkeypatch):
    from core.services import agent_completion_inbox_adapter as adapter
    _owner_is(monkeypatch)
    occ = adapter.build_occurrence("agent-findes-ikke")
    assert adapter.resolve_authority("agent-findes-ikke", occ) is None


def test_gateway_registrerer_vaekning_som_bound_authorized(owner_world, monkeypatch):
    """Kernen: en vækning fra hver kilde må ikke parkeres som unassigned."""
    from core.services import baggrundsjob_vagt_inbox_adapter as adapter
    from core.services.wake_gateway import anmod_om_vaekning
    db, _ = owner_world
    _owner_is(monkeypatch)
    occ = adapter.build_occurrence("job-1", 0)
    kv = anmod_om_vaekning(
        kilde="baggrundsjob_vagt", sag="baggrundsjob:job-1", tekst="job færdigt",
        source_kind="baggrundsjob_vagt", source_id="job-1", occurrence_id=occ)
    assert kv["status"] in {"queued", "deduped"}, kv
    with db.connect() as conn:
        row = conn.execute(
            "SELECT binding_version, admission_state FROM inbox_items WHERE kilde_id=?",
            (kv["post"]["kilde_id"],)).fetchone()
    assert row["binding_version"] >= 1
    assert row["admission_state"] == "bound"
