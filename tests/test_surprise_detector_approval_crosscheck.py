"""Krydsjekket i sult-detektoren: fyr kun på LEVENDE kort.

Målt 1/12-2026: `_check_approval_starvation()` tæller kort i
`pending_approvals.json` som «ventende» uden at krydsjekke `approval_claims`,
og tærsklen var lig kort-TTL — så signalet fyrede strukturelt kun på udløbne
kort (10 fyr, alle støj). Denne test låser de fire kontrakt-cases fra
side-opgaven: (a) expired → ingen fyr, (b) pending + fremtidig expires_at +
gammel created → fyr, (c) pending men expires_at passeret (gråzone) → ingen
fyr, (d) sweep-produceren kaster ikke når DB er utilgængelig.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest

import core.services.surprise_detector as sd
from core.runtime import db_approval_bridge as bridge


@pytest.fixture
def env(tmp_path, monkeypatch):
    import core.runtime.db_core as dbc
    monkeypatch.setattr(dbc, "DB_PATH", tmp_path / "t.db", raising=False)
    published = []
    monkeypatch.setattr(sd, "_publish", lambda k, s, d=None: published.append((k, d)))
    store = {}
    monkeypatch.setattr(sd, "load_json", lambda k, d=None: store.get(k, d))
    monkeypatch.setattr(sd, "save_json", lambda k, v: store.__setitem__(k, v))
    return store, published


def _card(store, aid, age_min):
    created = (datetime.now(UTC) - timedelta(minutes=age_min)).isoformat()
    store.setdefault("pending_approvals", {})[aid] = {
        "created_at": created, "tool_name": "bash"}
    return created


def _claim(aid, age_min, ttl_s, state=bridge.PENDING):
    created = datetime.now(UTC) - timedelta(minutes=age_min)
    with bridge.connect() as conn:
        bridge._ensure(conn)
        conn.execute(
            "INSERT INTO approval_claims (approval_id, tool_name, invocation_digest, "
            "state, created_at, expires_at) VALUES (?,?,?,?,?,?)",
            (aid, "bash", "d", state, created.isoformat(),
             (created + timedelta(seconds=ttl_s)).isoformat()))


def test_a_expired_claim_fyrer_ikke(env):
    """(a) DB-row state='expired' → ingen fyr, selv om filen stadig bærer kortet."""
    store, pub = env
    _card(store, "a1", 70)
    _claim("a1", 70, 3600, state=bridge.EXPIRED)
    assert sd._check_approval_starvation() == 0
    assert pub == []


def test_b_live_pending_over_threshold_fyrer(env):
    """(b) state='pending' + expires_at fremtidig + created ældre end tærskel → fyr."""
    store, pub = env
    _card(store, "b1", 30)
    _claim("b1", 30, 3600)  # pending, udløber om 30 min (fremtidig)
    assert sd._check_approval_starvation() == 1
    assert pub and pub[0][1]["approval_id"] == "b1"


def test_c_pending_men_udloebet_fyrer_ikke(env):
    """(c) state='pending' men expires_at passeret (gråzone) → ingen fyr."""
    store, pub = env
    _card(store, "c1", 70)
    # pending, men expires_at er 10 min i fortiden (gråzone mellem expires og settle)
    _claim("c1", 70, 3600, state=bridge.PENDING)
    assert sd._check_approval_starvation() == 0
    assert pub == []


def test_d_sweep_producer_kaster_ikke_naar_db_utilgaengelig(env):
    """(d) sweep_expired() kaster ikke når DB er utilgængelig — den returnerer en status.

    Produceren `approval_sweep` kalder `sweep_expired()` direkte; selve fejningen
    er skrevet til begge processer og «kaster aldrig» (egen try/except). En
    utilgængelig DB må derfor ikke vælte kadencen — den skal give en dict tilbage.
    """
    from core.services.approval_runtime import sweep_expired
    with patch("core.services.visible_runs.godkendelser_nu",
               side_effect=RuntimeError("db nede")):
        result = sweep_expired()
    assert isinstance(result, dict)
    assert result.get("fejet") == 0
