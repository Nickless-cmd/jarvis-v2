from __future__ import annotations

from datetime import datetime, timedelta, timezone

NOW = datetime(2026, 12, 28, 20, 0, tzinfo=timezone.utc)
OWNER = "u-bjorn"
PARTNER = "u-michelle"
GUEST = "u-gaest"
GUEST2 = "u-gaest2"
OTHER = "u-mikkel"
ROLES = {OWNER: "owner", PARTNER: "partner", GUEST: "guest",
         GUEST2: "guest", OTHER: "member"}
KIND = "chat_document"


def _share(**kw):
    from core.services.family_sharing import create_share
    base = dict(owner_user_id=OWNER, item_kind=KIND, item_id="d1",
                object_version=3,
                recipients=[{"user_id": PARTNER}], now=NOW,
                role_resolver=ROLES.get)
    base.update(kw)
    return create_share(**base)


def _can(uid, **kw):
    from core.services.family_sharing import can_read
    base = dict(user_id=uid, item_kind=KIND, item_id="d1",
                owner_user_id=OWNER, object_version=3, now=NOW,
                role_resolver=ROLES.get)
    base.update(kw)
    return can_read(**base)


# Krav 1: een objekttype, ejer/version/rolle fra kilden, log i laesevejen
def test_only_chat_document_supported(isolated_runtime) -> None:
    import pytest
    with pytest.raises(ValueError):
        _share(item_kind="memory")


def test_role_comes_from_source_not_client(isolated_runtime) -> None:
    rec = _share(recipients=[{"user_id": PARTNER, "role": "owner"}])
    assert rec["recipients"][0]["role"] == "partner"


def test_unknown_recipient_role_fails_closed(isolated_runtime) -> None:
    import pytest
    with pytest.raises(ValueError):
        _share(recipients=[{"user_id": "u-ukendt"}])


def test_share_bound_to_object_version(isolated_runtime) -> None:
    _share()
    assert _can(PARTNER)
    assert not _can(PARTNER, object_version=4)  # ny version = ny deling


def test_record_access_in_read_path_decides_and_logs(isolated_runtime) -> None:
    from core.services.family_sharing import list_access_log, record_access
    _share()
    ok = record_access(user_id=PARTNER, item_kind=KIND, item_id="d1",
                       owner_user_id=OWNER, object_version=3, now=NOW,
                       role_resolver=ROLES.get)
    no = record_access(user_id=OTHER, item_kind=KIND, item_id="d1",
                       owner_user_id=OWNER, object_version=3, now=NOW,
                       role_resolver=ROLES.get)
    assert ok["allowed"] and not no["allowed"]
    assert ok["generation"] == 1 and ok["object_version"] == 3
    log = list_access_log(owner_user_id=OWNER, item_kind=KIND, item_id="d1")
    assert [(e["user_id"], e["allowed"]) for e in log] == [(PARTNER, True), (OTHER, False)]
    assert list_access_log(owner_user_id=PARTNER) == []


def test_private_by_default_no_leak(isolated_runtime) -> None:
    from core.services.family_sharing import who_can_see
    seen = who_can_see(item_kind=KIND, item_id="d1", owner_user_id=OWNER,
                       object_version=3, now=NOW, role_resolver=ROLES.get)
    assert seen["visibility"] == "private" and seen["recipients"] == []
    assert _can(OWNER) and not _can(PARTNER)


# Krav 2: ejer/objekt/generation med transaktioner
def test_replacement_bumps_generation_and_drops_old_recipients(isolated_runtime) -> None:
    first = _share()
    second = _share(recipients=[{"user_id": OTHER}])
    assert (first["generation"], second["generation"]) == (1, 2)
    assert not _can(PARTNER) and _can(OTHER)


def test_same_item_other_owner_is_separate(isolated_runtime) -> None:
    _share()
    _share(owner_user_id=OTHER, recipients=[{"user_id": PARTNER}])
    assert _can(PARTNER)
    assert _can(PARTNER, owner_user_id=OTHER)
    from core.services.family_sharing import revoke_share
    revoke_share(owner_user_id=OTHER, item_kind=KIND, item_id="d1", now=NOW)
    assert _can(PARTNER)  # ejerens post uroert
    assert not _can(PARTNER, owner_user_id=OTHER)


def test_only_owner_can_revoke_and_generation_moves(isolated_runtime) -> None:
    import pytest
    from core.services.family_sharing import revoke_share
    _share()
    with pytest.raises(ValueError):
        revoke_share(owner_user_id=PARTNER, item_kind=KIND, item_id="d1", now=NOW)
    assert _can(PARTNER)
    receipt = revoke_share(owner_user_id=OWNER, item_kind=KIND, item_id="d1", now=NOW)
    assert receipt["generation"] == 2
    assert not _can(PARTNER)


def test_revoke_propagates_to_each_surface_with_receipt(isolated_runtime) -> None:
    from core.services import family_sharing as fs
    _share()
    fs.record_access(user_id=PARTNER, item_kind=KIND, item_id="d1",
                     owner_user_id=OWNER, object_version=3, now=NOW,
                     role_resolver=ROLES.get)
    hits: list[str] = []
    for name in fs.KNOWN_SURFACES:
        fs.register_surface(name, lambda rec, n=name: hits.append(n))
    try:
        receipt = fs.revoke_share(owner_user_id=OWNER, item_kind=KIND,
                                  item_id="d1", now=NOW)
    finally:
        fs._SURFACES.clear()
    assert hits == list(fs.KNOWN_SURFACES)
    assert receipt["surfaces"] == {n: "invalidated" for n in fs.KNOWN_SURFACES}
    assert receipt["already_seen_count"] == 1


def test_revoke_unregistered_surface_is_named_not_silent(isolated_runtime) -> None:
    from core.services.family_sharing import revoke_share
    _share()
    receipt = revoke_share(owner_user_id=OWNER, item_kind=KIND, item_id="d1", now=NOW)
    assert set(receipt["surfaces"].values()) == {"not_registered"}


# Krav 3: gaesteudloeb pr. modtager, fail-closed, hvem-kan-se-hvad ved objektet
def test_guest_expiry_per_recipient(isolated_runtime) -> None:
    _share(visibility="guest", recipients=[
        {"user_id": GUEST, "expires_days": 1},
        {"user_id": GUEST2, "expires_days": 10}])
    later = NOW + timedelta(days=2)
    assert not _can(GUEST, now=later)
    assert _can(GUEST2, now=later)


def test_invalid_time_bound_fails_closed_on_create(isolated_runtime) -> None:
    import pytest
    for bad in (0, -1, "snart", 1.5, True):
        with pytest.raises(ValueError):
            _share(visibility="guest",
                   recipients=[{"user_id": GUEST, "expires_days": bad}])


def test_corrupt_stored_expiry_fails_closed_on_read(isolated_runtime) -> None:
    from core.runtime.db import connect
    from core.services.family_sharing import who_can_see
    _share(visibility="guest", recipients=[{"user_id": GUEST, "expires_days": 5}])
    with connect() as conn:
        conn.execute(
            "UPDATE family_shares SET recipients_json=?",
            ('[{"user_id": "u-gaest", "role": "guest", "expires_at": "snart"}]',))
        conn.commit()
    assert not _can(GUEST)
    seen = who_can_see(item_kind=KIND, item_id="d1", owner_user_id=OWNER,
                       object_version=3, now=NOW, role_resolver=ROLES.get)
    assert seen["visibility"] == "private" and seen["recipients"] == []


def test_guest_cannot_be_eternal(isolated_runtime) -> None:
    import pytest
    with pytest.raises(ValueError):
        _share(visibility="guest", recipients=[{"user_id": GUEST}], eternal=True)


def test_who_can_see_at_object_shows_recipient_expiry(isolated_runtime) -> None:
    from core.services.family_sharing import who_can_see
    _share(visibility="guest", recipients=[{"user_id": GUEST, "expires_days": 2}])
    seen = who_can_see(item_kind=KIND, item_id="d1", owner_user_id=OWNER,
                       object_version=3, now=NOW, role_resolver=ROLES.get)
    assert seen["visibility"] == "guest"
    assert seen["recipients"][0]["user_id"] == GUEST
    assert seen["recipients"][0]["expires_at"] is not None
    assert seen["generation"] == 1 and seen["object_version"] == 3


# Codex-genreview: gaest i blandet gruppe, rolle-genbekraeftelse, generation
def test_guest_in_mixed_shared_group_cannot_be_eternal(isolated_runtime) -> None:
    import pytest
    with pytest.raises(ValueError):
        _share(visibility="shared", eternal=True, recipients=[
            {"user_id": PARTNER}, {"user_id": GUEST, "expires_days": 5}])


def test_guest_in_mixed_shared_group_requires_explicit_expiry(isolated_runtime) -> None:
    import pytest
    with pytest.raises(ValueError):
        _share(visibility="shared", recipients=[
            {"user_id": PARTNER}, {"user_id": GUEST}])
    rec = _share(visibility="shared", recipients=[
        {"user_id": PARTNER}, {"user_id": GUEST, "expires_days": 1}])
    assert rec["recipients"][1]["expires_at"] is not None
    assert _can(GUEST)
    assert not _can(GUEST, now=NOW + timedelta(days=2))
    assert _can(PARTNER, now=NOW + timedelta(days=2))


def test_role_change_at_read_fails_closed(isolated_runtime) -> None:
    _share(visibility="shared", eternal=True, recipients=[{"user_id": PARTNER}])
    assert _can(PARTNER)
    # Partner bliver gaest: evig deling maa ikke overleve rolle-skiftet.
    assert not _can(PARTNER, role_resolver=lambda uid: "guest")
    # Slettet/ukendt rolle lukker ogsaa.
    assert not _can(PARTNER, role_resolver=lambda uid: None)


def test_guest_promoted_at_read_must_reshare(isolated_runtime) -> None:
    _share(visibility="guest", recipients=[{"user_id": GUEST, "expires_days": 5}])
    assert _can(GUEST)
    assert not _can(GUEST, role_resolver=lambda uid: "member")


def test_already_seen_counts_only_revoked_generation(isolated_runtime) -> None:
    from core.services.family_sharing import record_access, revoke_share
    _share()
    for _ in range(2):
        record_access(user_id=PARTNER, item_kind=KIND, item_id="d1",
                      owner_user_id=OWNER, object_version=3, now=NOW,
                      role_resolver=ROLES.get)
    first = revoke_share(owner_user_id=OWNER, item_kind=KIND, item_id="d1", now=NOW)
    assert first["revoked_generation"] == 1
    assert first["already_seen_count"] == 1  # unikke modtagere
    assert first["already_seen_access_count"] == 2
    # Genudgivelse (ny generation) uden laesning: naeste tilbagekaldelse = 0.
    _share()
    second = revoke_share(owner_user_id=OWNER, item_kind=KIND, item_id="d1", now=NOW)
    assert second["revoked_generation"] == 3
    assert second["already_seen_count"] == 0
    assert second["already_seen_access_count"] == 0


# Codex-review efb392c0d: faelles frist maa ikke gaa tabt i API-et
def test_common_expiry_applies_to_partner_and_guest(isolated_runtime) -> None:
    rec = _share(expires_days=2, recipients=[
        {"user_id": PARTNER}, {"user_id": GUEST}])
    assert [r["expires_at"] for r in rec["recipients"]] == [
        "2026-12-30T20:00:00Z", "2026-12-30T20:00:00Z"]


def test_route_omits_unset_recipient_expiry(monkeypatch) -> None:
    import asyncio

    from apps.api.jarvis_api.routes import family_sharing as route
    from core.services import family_sharing as service

    captured = {}

    def fake_create_share(**kwargs):
        captured.update(kwargs)
        return {"ok": True}

    monkeypatch.setattr(route, "_uid", lambda: OWNER)
    monkeypatch.setattr(route, "_document_source", lambda item_id, uid: (OWNER, 3))
    monkeypatch.setattr(service, "create_share", fake_create_share)
    body = route.CreateShare(
        item_id="d1", expires_days=2, recipients=[
            {"user_id": PARTNER},
            {"user_id": GUEST, "expires_days": None},
            {"user_id": GUEST2, "expires_days": 5}])
    asyncio.run(route.create_share_route(body))
    # Uden individuel frist skal noeglen mangle helt, saa den faelles
    # expires_days=2 gaelder i stedet for None (partner 30 dage / gaest 400).
    # Udeladt og eksplicit null behandles ens: begge arver faelles frist.
    assert captured["recipients"] == [
        {"user_id": PARTNER}, {"user_id": GUEST},
        {"user_id": GUEST2, "expires_days": 5}]
    assert captured["expires_days"] == 2
