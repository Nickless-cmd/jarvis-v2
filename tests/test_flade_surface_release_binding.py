from core.services.flade_surface_provenance import SurfaceProvenance


def test_release_binding_is_the_single_identity_to_wire_authority():
    from core.services.flade_surface_release_binding import bind_release, correction_target

    registry = SurfaceProvenance()
    marker = '*(en flade kunne ikke vises — dataene passede ikke sammen)*'
    raw = [{'surface_id':'surface-1', 'revision':1, 'start':4, 'end':4 + len(marker)}]
    assert registry.remember('producer', 'surface-1', marker)
    mapped = bind_release('producer', 'wire', 'før ' + marker + ' efter', raw,
                          block_index=3, start=7, text='før ' + marker + ' efter',
                          registry=registry)
    assert mapped == [{'surface_id':'surface-1', 'revision':1, 'block_index':3,
                       'start':11, 'end':11 + len(marker)}]
    assert correction_target('wire', 'surface-1', 1, registry=registry) == mapped[0]
    assert correction_target('wire', 'surface-1', 2, registry=registry) is None
