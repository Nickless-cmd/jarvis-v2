from __future__ import annotations

from datetime import datetime, timedelta, timezone

NOW = datetime(2026, 12, 28, 20, 0, tzinfo=timezone.utc)
OWNER = "u-bjorn"
PARTNER = "u-michelle"
GUEST = "u-gaest"
OTHER = "u-mikkel"


def _share(**kw):
    from core.services.family_sharing import create_share
    base = dict(owner_user_id=OWNER, item_kind="memory", item_id="m1",
                recipients=[{"user_id": PARTNER, "role": "partner"}], now=NOW)
    base.update(kw)
    return create_share(**base)


def test_private_by_default_no_leak(isolated_runtime) -> None:
    from core.services.family_sharing import can_read, who_can_see
    assert who_can_see(item_kind="memory", item_id="m1", owner_user_id=OWNER)["visibility"] == "private"
    assert can_read(user_id=OWNER, item_kind="memory", item_id="m1", owner_user_id=OWNER)
    assert not can_read(user_id=PARTNER, item_kind="memory", item_id="m1", owner_user_id=OWNER)


def test_shared_named_recipient_only(isolated_runtime) -> None:
    from core.services.family_sharing import can_read, who_can_see
    _share()
    seen = who_can_see(item_kind="memory", item_id="m1", owner_user_id=OWNER, now=NOW)
    assert seen["visibility"] == "shared"
    assert seen["recipients"] == [{"user_id": PARTNER, "role": "partner"}]
    assert seen["expires_at"] is not None  # udloeb som standard
    assert can_read(user_id=PARTNER, item_kind="memory", item_id="m1", owner_user_id=OWNER, now=NOW)
    assert not can_read(user_id=OTHER, item_kind="memory", item_id="m1", owner_user_id=OWNER, now=NOW)


def test_guest_expires_and_access_closes(isolated_runtime) -> None:
    from core.services.family_sharing import can_read
    _share(visibility="guest", recipients=[{"user_id": GUEST, "role": "guest"}], expires_days=1)
    assert can_read(user_id=GUEST, item_kind="memory", item_id="m1", owner_user_id=OWNER, now=NOW)
    later = NOW + timedelta(days=2)
    assert not can_read(user_id=GUEST, item_kind="memory", item_id="m1", owner_user_id=OWNER, now=later)


def test_guest_cannot_be_eternal(isolated_runtime) -> None:
    import pytest
    with pytest.raises(ValueError):
        _share(visibility="guest", recipients=[{"user_id": GUEST, "role": "guest"}], eternal=True)


def test_access_log_visible_to_owner_only(isolated_runtime) -> None:
    from core.services.family_sharing import list_access_log, record_access
    _share()
    assert record_access(user_id=PARTNER, item_kind="memory", item_id="m1", owner_user_id=OWNER, now=NOW)["allowed"]
    assert not record_access(user_id=OTHER, item_kind="memory", item_id="m1", owner_user_id=OWNER, now=NOW)["allowed"]
    log = list_access_log(owner_user_id=OWNER, item_kind="memory", item_id="m1")
    assert [(e["user_id"], e["allowed"]) for e in log] == [(PARTNER, True), (OTHER, False)]
    assert list_access_log(owner_user_id=PARTNER) == []


def test_revoke_propagates_to_each_surface_with_receipt(isolated_runtime) -> None:
    from core.services import family_sharing as fs
    _share()
    fs.record_access(user_id=PARTNER, item_kind="memory", item_id="m1", owner_user_id=OWNER, now=NOW)
    hits: list[str] = []
    for name in fs.KNOWN_SURFACES:
        fs.register_surface(name, lambda rec, n=name: hits.append(n))
    try:
        receipt = fs.revoke_share(owner_user_id=OWNER, item_kind="memory", item_id="m1", now=NOW)
    finally:
        fs._SURFACES.clear()
    assert hits == list(fs.KNOWN_SURFACES)
    assert receipt["surfaces"] == {n: "invalidated" for n in fs.KNOWN_SURFACES}
    assert receipt["already_seen_count"] == 1
    assert not fs.can_read(user_id=PARTNER, item_kind="memory", item_id="m1", owner_user_id=OWNER, now=NOW)


def test_revoke_unregistered_surface_is_named_not_silent(isolated_runtime) -> None:
    from core.services.family_sharing import revoke_share
    _share()
    receipt = revoke_share(owner_user_id=OWNER, item_kind="memory", item_id="m1", now=NOW)
    assert set(receipt["surfaces"].values()) == {"not_registered"}


def test_only_owner_can_revoke(isolated_runtime) -> None:
    import pytest
    from core.services.family_sharing import revoke_share
    _share()
    with pytest.raises(ValueError):
        revoke_share(owner_user_id=PARTNER, item_kind="memory", item_id="m1", now=NOW)
