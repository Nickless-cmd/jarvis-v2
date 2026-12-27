"""Additive account pilot. No implicit upgrade, global cutover or logout."""
from types import SimpleNamespace
import pytest

from core.services import flade_render_login as pilot


def request(generation, role="owner"):
    return SimpleNamespace(state=SimpleNamespace(jarvis_render_generation=generation, jarvis_role=role))


@pytest.mark.parametrize("generation", [None, False, True, 0, 7, "8"])
def test_legacy_or_wrong_generation_cannot_receive_an_offer(monkeypatch, generation):
    monkeypatch.setattr(pilot, "selection", lambda: ("owner", 8))
    monkeypatch.setattr("core.services.canonical_token_authority.writer_enabled", lambda: False)
    assert not pilot.request_matches(request(generation), "owner", "owner")


def test_external_id_requires_unique_two_way_alias(monkeypatch):
    from core.services import routine_migration as identities
    monkeypatch.setattr(pilot, "selection", lambda: ("owner", 8))
    monkeypatch.setattr("core.services.canonical_token_authority.writer_enabled", lambda: False)
    monkeypatch.setattr(identities, "canonical_identity_aliases", lambda uid: (uid, "external"))
    monkeypatch.setattr(identities, "resolve_canonical_identity", lambda uid: "owner")
    assert pilot.same_account("owner", "external")
    assert not pilot.request_matches(request(8), "owner", "external")
    assert pilot.request_matches(request(8), "owner", "owner")
    assert not pilot.request_matches(request(8), "owner", "other")
    assert not pilot.request_matches(request(8), "different", "external")
    assert not pilot.request_matches(request(8, "member"), "owner", "external")
    monkeypatch.setattr(identities, "resolve_canonical_identity", lambda uid: None)
    assert not pilot.request_matches(request(8), "owner", "external")
    assert not pilot.same_account("owner", "external")
    assert not pilot.google_subject("test@example.test", "external", "owner")


def test_member_and_other_accounts_keep_original_login(isolated_runtime, monkeypatch):
    from core.services import google_login
    from core.runtime import jarvisx_auth
    from core.identity import user_db
    monkeypatch.setattr(pilot, "selection", lambda: ("selected-owner", 8))
    for role in ("member", "owner"):
        email = f"other-{role}@example.test"
        user = user_db.create_user(email=email, name="other", password="pw", role=role)
        user_db.set_google_email(user["user_id"], email, role=role)
        nonce, state = google_login.begin_login()
        google_login.complete(state, email)
        result = google_login.take_result(nonce)
        assert result["user_id"] == user["user_id"]
        claims = jarvisx_auth.verify_token(result["token"])
        assert "canonical_generation" not in claims
        assert claims["role"] == role


def test_bad_or_stale_selector_is_off(isolated_runtime):
    from core.runtime.db_core import set_runtime_state_value
    set_runtime_state_value("flade_render_ack_pilot", True)
    for value in (True, {}, {"user_id": "missing", "generation": True},
                  {"user_id": "missing", "generation": 1}):
        set_runtime_state_value(pilot.STATE_KEY, value)
        assert pilot.selection() is None


def test_erasure_of_the_linked_identity_stops_issuance(monkeypatch):
    monkeypatch.setattr(pilot, "selection", lambda: ("owner", 8))
    monkeypatch.setattr(pilot, "same_account", lambda *args: True)
    monkeypatch.setattr("core.services.user_erasure_jobs.account_blocked", lambda uid: uid == "external")
    with pytest.raises(ValueError, match="linked account unavailable"):
        pilot.google_subject("test@example.test", "external", "owner")


def test_extra_claims_cannot_supply_render_proof(isolated_runtime):
    from core.runtime import jarvisx_auth
    token = jarvisx_auth.issue_token(user_id="ordinary", role="owner", extra_claims={
        "render_account_v1": {"user_id": "other", "generation": 4}})["token"]
    claims = jarvisx_auth.verify_token(token)
    assert "render_account_v1" not in claims
    assert pilot.render_generation(claims, "other") is None


def test_service_principal_and_render_proof_are_mutually_exclusive(isolated_runtime):
    from core.runtime.jarvisx_auth import issue_token, verify_token
    with pytest.raises(ValueError, match="service principal token not permitted"):
        issue_token(user_id="service", role="owner", ttl_seconds=30,
                    service_principal="service", render_account=("service", 7))
    extras = {"service_principal": "service", "render_account_v1": {"user_id": "service", "generation": 7}}
    token = issue_token(user_id="service", role="owner", extra_claims=extras)
    assert extras.keys().isdisjoint(verify_token(token["token"]))
