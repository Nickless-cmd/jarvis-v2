"""Retention, pinning og kvoter for G2-referencelaget.

Ligger UDEN for ``tests/g2/`` med vilje: acceptgrundlaget er låst med SHA-256
i ``tests/g2/BASELINE.md``, og disse tests dækker den udvidelse Bjørn bestilte
8/12-2026 — differentieret, referencebaseret retention — som ikke er en del af
den låste kontraktflade.
"""
from __future__ import annotations

import contextvars
import threading
import time
from pathlib import Path

import pytest

from core.services import reference_contract as rc


def _ctx(audience: str = "client", **kw):
    return rc.AccessContext(user_id="bjorn", workspace_id="ws-a", audience=audience, **kw)


@pytest.fixture()
def contract(tmp_path: Path):
    return rc.create_reference_contract(tmp_path)


def _put(contract, **kw):
    base = dict(
        payload={"hello": "verden"},
        kind="tool_result",
        media_type="application/json",
        owner_user_id="bjorn",
        workspace_id="ws-a",
        provenance={"producer": "native_tool"},
    )
    base.update(kw)
    return contract.put(**base)


def test_pin_holder_udloebet_reference_laesbar(contract):
    """En pin holder revisionen læsbar efter ref'ens egen TTL."""
    ref = _put(contract, ttl_seconds=1)
    pin = contract.pin(
        ref.id, caller=_ctx(), holder_kind="session", holder_id="samtale-1"
    )
    assert pin.startswith("pin-")
    # Et døgn senere: ref'ens TTL er passeret, men pinnen (30 dage) er gyldig.
    removed = contract.run_retention(now_epoch=time.time() + 86_400)
    assert removed == 0, "en pinnet revision må ikke ryddes"
    res = contract.resolve(ref.id, revision=ref.revision, caller=_ctx())
    assert res.status == "ok"
    assert res.payload == {"hello": "verden"}


def test_udloebet_pin_giver_expired(contract):
    """Når pinnen selv udløber, falder referencen tilbage til 'expired'."""
    ref = _put(contract, ttl_seconds=1)
    contract.pin(
        ref.id, caller=_ctx(), holder_kind="agent_task", holder_id="opgave-1",
        ttl_seconds=1,
    )
    contract.run_retention(now_epoch=time.time() + 3 * 86_400)
    res = contract.resolve(ref.id, revision=ref.revision, caller=_ctx())
    assert res.status == "expired"


def test_revocation_overtrumfer_pin(contract):
    """Pinning må aldrig tilsidesætte revocation — sikkerhed før historik."""
    ref = _put(contract, ttl_seconds=3_600)
    contract.pin(ref.id, caller=_ctx(), holder_kind="session", holder_id="samtale-1")
    contract.revoke(ref.id, caller=_ctx(), reason="gdpr-anmodning")
    res = contract.resolve(ref.id, revision=ref.revision, caller=_ctx())
    assert res.status == "revoked"
    assert contract.run_retention(now_epoch=time.time()) >= 1


def test_model_kan_ikke_pinne(contract):
    """Kun ejer/audit pinner — en model-kontekst kan ikke fastholde data."""
    ref = _put(contract, ttl_seconds=3_600)
    with pytest.raises(PermissionError):
        contract.pin(ref.id, caller=_ctx("model"), holder_kind="session", holder_id="s1")


def test_pin_ttl_begraenses_til_holder_loft(contract):
    """En pin kan kun gøre retention kortere — aldrig længere end loftet."""
    ref = _put(contract, ttl_seconds=3_600)
    contract.pin(
        ref.id, caller=_ctx(), holder_kind="agent_task", holder_id="opgave-1",
        ttl_seconds=10**9,
    )
    # agent_task-loftet er 7 dage; otte dage senere skal pinnen være væk.
    contract.run_retention(now_epoch=time.time() + 8 * 86_400)
    res = contract.resolve(ref.id, revision=ref.revision, caller=_ctx())
    assert res.status == "expired"


def test_pin_af_udloebet_reference_afvises(contract):
    """Man kan ikke pinne noget der allerede er ryddet."""
    ref = _put(contract, ttl_seconds=1)
    contract.run_retention(now_epoch=time.time() + 3_600)
    with pytest.raises(PermissionError):
        contract.pin(ref.id, caller=_ctx(), holder_kind="session", holder_id="s1")


def test_unpin_frigiver_til_oprydning(contract):
    """Frigives pinnen, bliver revisionen igen oprydningsegnnet."""
    ref = _put(contract, ttl_seconds=1)
    pin = contract.pin(ref.id, caller=_ctx(), holder_kind="session", holder_id="s1")
    contract.unpin(pin, caller=_ctx())
    assert contract.run_retention(now_epoch=time.time() + 3_600) == 1
    assert contract.resolve(ref.id, revision=ref.revision, caller=_ctx()).status == "expired"


def test_kvote_afviser_ved_loft(contract, monkeypatch):
    """Kvoten afviser skrivning frem for at slette andres data."""
    monkeypatch.setattr(rc, "MAX_REFS_PER_SCOPE", 1)
    _put(contract)
    with pytest.raises(ValueError, match="kvoten"):
        _put(contract)


def test_kvote_taeller_bytes(contract, monkeypatch):
    monkeypatch.setattr(rc, "MAX_BYTES_PER_SCOPE", 10)
    with pytest.raises(ValueError, match="kvoten"):
        _put(contract, payload={"stor": "x" * 100})


def test_ukendt_holder_kind_afvises(contract):
    ref = _put(contract, ttl_seconds=3_600)
    with pytest.raises(ValueError, match="holder_kind"):
        contract.pin(ref.id, caller=_ctx(), holder_kind="vilkårlig", holder_id="x")


def test_ref_uden_ttl_faar_effektiv_udloebspolitik(contract):
    """Ingen reference må være implicit ubegrænset — heller ikke uden ttl_seconds."""
    ref = _put(contract)  # ingen ttl_seconds
    assert contract.resolve(ref.id, revision=ref.revision, caller=_ctx()).status == "ok"
    removed = contract.run_retention(
        now_epoch=time.time() + (rc.DEFAULT_REF_TTL_DAYS + 1) * 86_400
    )
    assert removed == 1
    assert contract.resolve(ref.id, revision=ref.revision, caller=_ctx()).status == "expired"


def test_pin_af_reelt_udloebet_men_ikke_gcet_afvises(contract):
    """TTL passeret men sweepen er ikke kørt: pinnen må ikke genoplive den."""
    ref = _put(contract, ttl_seconds=1)
    time.sleep(1.1)
    with pytest.raises(PermissionError, match="udløbet"):
        contract.pin(ref.id, caller=_ctx(), holder_kind="session", holder_id="s1")


def test_revocation_stopper_straks_uden_gc(contract):
    """Revocation lukker adgang ved næste læsning — ikke ved næste sweep."""
    ref = _put(contract, ttl_seconds=3_600)
    contract.revoke(ref.id, caller=_ctx(), reason="gdpr")
    res = contract.resolve(ref.id, revision=ref.revision, caller=_ctx())
    assert res.status == "revoked"


def test_kvote_loft_er_konfigurerbart(contract, monkeypatch):
    """Loftet er en konfigurerbar default, ikke en arkitekturbeslutning."""
    monkeypatch.setattr(
        rc, "_configured_int",
        lambda key, default: 2 if key == "reference_quota_max_refs" else default,
    )
    _put(contract)
    _put(contract)
    with pytest.raises(ValueError, match="kvoten"):
        _put(contract)


def test_samtidige_skrivninger_kan_ikke_begge_passere_loftet(contract, monkeypatch):
    """Kvoten håndhæves atomisk: to samtidige skrivninger serialiseres."""
    monkeypatch.setattr(
        rc, "_configured_int",
        lambda key, default: 1 if key == "reference_quota_max_refs" else default,
    )
    udfald: list[str] = []
    start = threading.Barrier(2)

    def worker(n: int) -> None:
        start.wait()
        try:
            _put(contract, payload={"n": n})
            udfald.append("ok")
        except ValueError:
            udfald.append("afvist")

    # ContextVars arves IKKE af nye traade — uden en kopi ville traaden se en
    # tom runtime-kontekst og korrekt blive afvist (fail-closed). Testen maaler
    # kvoten, ikke kontekst-arven, saa hver traad faar en kopi af konteksten.
    traade = [
        threading.Thread(target=contextvars.copy_context().run, args=(worker, i))
        for i in range(2)
    ]
    for t in traade:
        t.start()
    for t in traade:
        t.join()
    assert sorted(udfald) == ["afvist", "ok"], udfald


def test_revokeret_identitet_genoplives_ikke_af_ny_revision(contract):
    """Revocation maa ikke kun gaelde indtil naeste skrivning."""
    ref = _put(contract, logical_id="log-1", ttl_seconds=3_600)
    contract.revoke(ref.id, caller=_ctx(), reason="gdpr")
    ref2 = _put(contract, logical_id="log-1", payload={"ny": "data"}, ttl_seconds=3_600)
    assert ref2.id != ref.id
    assert contract.resolve(ref.id, caller=_ctx()).status == "revoked"


def test_model_kan_ikke_tilbagekalde_grants(contract):
    ref = _put(contract, ttl_seconds=3_600)
    g = contract.grant(ref.id, grantor=_ctx("client"), grantee_agent_id="ag-1")
    with pytest.raises(PermissionError):
        contract.revoke_grant(g, caller=_ctx("model"))


def test_audit_kan_ikke_delegere_data_den_ikke_selv_maa_se(contract):
    ref = _put(contract, ttl_seconds=3_600, client_only=True)
    with pytest.raises(PermissionError, match="audit"):
        contract.grant(ref.id, grantor=_ctx("audit"), audience="model")


@pytest.mark.parametrize("quota", ["count", "bytes"])
def test_retention_releases_only_reclaimed_space(contract, monkeypatch, quota):
    old = _put(contract, ttl_seconds=1)
    with contract._connect() as db:
        size = db.execute("SELECT bytes FROM refs WHERE ref_id=?", (old.id,)).fetchone()[0]
    key = "reference_quota_max_refs" if quota == "count" else "reference_quota_max_bytes"
    limit = 1 if quota == "count" else size
    monkeypatch.setattr(rc, "_configured_int", lambda k, d: limit if k == key else d)
    with pytest.raises(ValueError, match="kvoten"):
        _put(contract)
    assert contract.run_retention(now_epoch=time.time() + 60) == 1
    fresh = _put(contract)
    assert contract.resolve(old.id, revision=old.revision, caller=_ctx()).status == "expired"
    assert contract.resolve(fresh.id, revision=fresh.revision, caller=_ctx()).status == "ok"
    with pytest.raises(ValueError, match="kvoten"):
        _put(contract)
    with contract._connect() as db:
        assert db.execute("SELECT count(*) FROM refs WHERE expired=1").fetchone()[0] == 1


def test_retained_pin_still_uses_space(contract, monkeypatch):
    monkeypatch.setattr(rc, "_configured_int", lambda k, d: 1 if k == "reference_quota_max_refs" else d)
    existing = _put(contract, ttl_seconds=1)
    contract.pin(existing.id, caller=_ctx(), holder_kind="session", holder_id="test")
    assert contract.run_retention(now_epoch=time.time() + 60) == 0
    with pytest.raises(ValueError, match="kvoten"):
        _put(contract)
    assert _put(contract, workspace_id="ws-b").id

def test_ptc_can_save_again_after_retention(contract, monkeypatch):
    from core.eventbus.context import with_actor_context
    from core.services.ptc_run_code import run_code

    monkeypatch.setattr(rc, "_configured_int", lambda k, d: 1 if k == "reference_quota_max_refs" else d)
    args = {"code": "console.log('stored'); inspect(42)", "description": "local"}
    with with_actor_context({"principal_id": "u1", "state": "authenticated"}), rc.entrypoint_audience("model"):
        caller = rc.principal_from_runtime("model")
        old = run_code(args, references=contract, caller=caller)
        assert "ref:" in old["full_result"]
        assert contract.run_retention(now_epoch=time.time() + 8 * 86400) == 1
        view = run_code(args, references=contract, caller=caller)
        assert view["status"] == "ok" and view["inspected"] == [42]
        assert "ref:" in view["full_result"] and view["full_result"] != old["full_result"]
        ref_id = view["full_result"].split("ref:")[1].split("@")[0]
        resolved = contract.resolve(ref_id, caller=caller, path="inspected[0]")
        assert (resolved.status, resolved.payload) == ("ok", 42)
