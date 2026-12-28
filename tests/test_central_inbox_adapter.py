"""Den nye `central`-kildetype og piloten: approval_expiry_daemon → indbakken.

Kildetypen er bygget i fire lag: politikken (`SOURCE_DOMAINS`), adapteren
(`central_inbox_adapter`), registreringen (`register_occurrence` giver posten
kildetype `central`) og piloten (daemonen der faktisk publicerer).
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from core.runtime import db_approval_bridge as B
from core.runtime.db import connect
from core.services import approval_expiry_daemon as D
from core.services import central_inbox_adapter as C
from tests.inbox_admission_support import world  # noqa: F401 — fixture


@pytest.fixture
def central(world, monkeypatch):
    D._nulstil_for_tests()
    monkeypatch.setattr(C.common, "operator_owner", lambda: "owner")
    yield C
    D._nulstil_for_tests()


def test_kildetypen_er_i_politikken_og_har_en_adapter():
    from core.services import inbox_binding, inbox_source_adapters
    assert "central" in inbox_binding.SOURCE_DOMAINS
    assert inbox_source_adapters.adapter("central") is not None


def test_publish_opretter_en_central_post_i_indbakken(world, central):
    svar = central.publish(source_id="approval_expiry:2026-12-28",
                           text="2 godkendelser udløb uden behandling")
    assert svar["status"] == "queued", svar
    with connect() as c:
        r = c.execute("SELECT kildetype, beskrivelse FROM inbox_items WHERE kilde_id=?",
                      (svar["kilde_id"],)).fetchone()
    assert r is not None
    assert r["kildetype"] == "central"
    assert "udløb" in r["beskrivelse"]


def test_publish_er_idempotent_per_source_id(world, central):
    first = central.publish(source_id="approval_expiry:2026-12-28", text="1 udløb")
    again = central.publish(source_id="approval_expiry:2026-12-28", text="3 udløb")
    assert first["status"] == "queued", first
    assert again["status"] == "deduped", again
    with connect() as c:
        n = c.execute("SELECT COUNT(*) FROM inbox_items WHERE kildetype='central'").fetchone()[0]
    assert n == 1


def test_resolve_authority_svarer_kun_for_en_publiceret_post(world, central):
    assert central.resolve_authority("findes-ikke", central.OCCURRENCE) is None
    central.publish(source_id="approval_expiry:2026-12-28", text="1 udløb")
    auth = central.resolve_authority("approval_expiry:2026-12-28", central.OCCURRENCE)
    assert auth is not None
    assert auth.source_kind == "central"
    assert auth.scope.domain == "system"


def test_daemon_piloten_opretter_en_central_post_naar_en_godkendelse_udloeber(world, central):
    _db, _db_inbox, _binding, a, _b, _state, _add = world
    B.request("a-central", tool_name="gmail_send", arguments={"til": "x"},
              run_id="r1", session_id=a)
    D.tick_approval_expiry_daemon(now=datetime.now(UTC) + timedelta(hours=2))
    with connect() as c:
        rows = c.execute(
            "SELECT session_id, beskrivelse FROM inbox_items WHERE kildetype='central'"
        ).fetchall()
    assert len(rows) == 1
    assert "udløb" in rows[0]["beskrivelse"]
    assert rows[0]["session_id"] == a


def test_posten_er_synlig_i_sessionens_indbakke(world, central):
    """Vagten der manglede: en post i silo-scope findes i basen men vises ikke.

    Indbakken læser den autentificerede session-scope (`_read_default_poster`),
    så posten skal være bundet til sessionen — ikke blot oprettet.
    """
    _db, _db_inbox, binding, a, _b, _state, _add = world
    from core.services.inbox_view_scope import _read_default_poster

    svar = central.publish(source_id="approval_expiry:2026-12-28:" + a,
                           text="1 godkendelse udløb uden behandling", session_id=a)
    assert svar["status"] == "queued", svar

    scope = binding._session_scope("owner", a)
    res = _read_default_poster(scope)
    ids = [row.get("id") for row, _auth in res.authorized]
    assert svar["kilde_id"] in ids


def test_uden_session_lander_posten_i_silo_og_vises_ikke_i_sessionens_indbakke(world, central):
    """Fælden dokumenteret: uden session er posten usynlig i den session-bundne visning."""
    _db, _db_inbox, binding, a, _b, _state, _add = world
    from core.services.inbox_view_scope import _read_default_poster

    svar = central.publish(source_id="approval_expiry:2026-12-28",
                           text="1 godkendelse udløb uden behandling")
    assert svar["status"] == "queued", svar

    scope = binding._session_scope("owner", a)
    res = _read_default_poster(scope)
    ids = [row.get("id") for row, _auth in res.authorized]
    assert svar["kilde_id"] not in ids
