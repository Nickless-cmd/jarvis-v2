from core.services.flade_surface_provenance import SurfaceProvenance


def test_release_must_be_producer_registered_then_bound_to_exact_wire_position():
    p = SurfaceProvenance()
    raw = [{'surface_id':'id', 'revision':1, 'start':1, 'end':4}]
    wire = [{'surface_id':'id', 'revision':1, 'block_index':2, 'start':3, 'end':6}]
    assert not p.bind('producer', 'wire', 'xabcy', raw, wire)
    assert p.remember('producer', 'id', 'abc')
    assert not p.bind('producer', 'wire', 'xBADy', raw, wire)
    assert p.bind('producer', 'wire', 'xabcy', raw, wire)
    assert p.verify('wire', wire)
    assert not p.verify('foreign', wire)
    assert not p.verify('wire', [{**wire[0], 'start':4}])
    assert not p.bind('producer', 'wire', 'xabcy', raw, [{**wire[0], 'start':4}])


def test_provenance_expiry_and_capacity_fail_closed():
    now = [0.0]
    p = SurfaceProvenance(clock=lambda: now[0], capacity=1, ttl=2)
    assert p.remember('run', 'one', 'abc')
    assert not p.remember('run', 'two', 'def')
    raw = [{'surface_id':'one', 'revision':1, 'start':0, 'end':3}]
    wire = [{'surface_id':'one', 'revision':1, 'block_index':0, 'start':0, 'end':3}]
    assert p.bind('run', 'run', 'abc', raw, wire)
    now[0] = 2
    assert not p.verify('run', wire)
    assert p.remember('run', 'two', 'def')
