from __future__ import annotations
import core.services.central_injection_registry as reg
import core.services.central_injection_units as units


def test_default_units_registered():
    reg._REGISTRY.clear()
    units._REGISTERED = False
    units.register_default_units()
    keys = set(reg.registered_keys())
    assert {"rule_conclusions", "cognitive_state"} <= keys
    # idempotent
    units.register_default_units()
    assert len(reg.registered_keys()) == len(keys)


def test_pilot_units_have_callable_compose():
    reg._REGISTRY.clear(); units._REGISTERED = False
    units.register_default_units()
    for k in ("rule_conclusions", "cognitive_state"):
        u = reg._REGISTRY[k]
        assert callable(u.compose_fn)
        assert u.max_age_s > 0


def test_cognitive_refresh_precedes_expiry_and_never_renews_a_failed_snapshot(monkeypatch):
    """Et langsomt tick må ikke skabe det gamle hul ved den normale 60 s rytme."""
    state = {}
    calls = []
    binding = ["a"]
    now = [1000.]
    monkeypatch.setattr(reg, "_REGISTRY", {})
    monkeypatch.setattr(units, "_REGISTERED", False)
    monkeypatch.setattr(reg, "_kv_get", state.get)
    monkeypatch.setattr(reg, "_kv_set", state.__setitem__)
    monkeypatch.setattr(reg, "_owner_binding", lambda **kw: binding[0])
    monkeypatch.setattr(reg, "_nerve_latest", lambda k: 0.1)
    monkeypatch.setattr(reg.time, "time", lambda: now[0])
    units.register_default_units()
    unit = reg._REGISTRY["cognitive_state"]
    monkeypatch.setattr(reg, "_REGISTRY", {"cognitive_state": unit})
    unit.compose_fn = lambda: calls.append(now[0]) or "ready"
    reg.refresh_dirty(now[0])
    now[0] += 60
    reg.refresh_dirty(now[0])
    assert len(calls) == 1
    now[0] += 60
    reg.refresh_dirty(now[0])
    assert calls == [1000., 1120.]
    now[0] += 95
    assert reg.read_injection("cognitive_state") == "ready"
    unit.compose_fn = lambda: ""
    reg.refresh_dirty(now[0])
    binding[0] = "b"
    assert not reg.read_injection("cognitive_state")
    binding[0] = "a"
    now[0] = 1301.
    assert not reg.read_injection("cognitive_state")
