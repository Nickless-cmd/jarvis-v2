"""Terminal release surfaces translate into conservative v2 offsets."""
from core.services.flade_surface_wire import map_terminal_release


def test_invalid_raw_shapes_return_empty():
    assert map_terminal_release("s", None, 0, 0, "text") == []
    assert map_terminal_release("s", [], 0, 0, "text") == []
    assert map_terminal_release("s", "not-a-list", 0, 0, "text") == []
    assert map_terminal_release("s", [{"surface_id": "x"}], 0, 0, "text") == []


def test_valid_surface_is_remapped():
    raw = [{"surface_id": "s1", "revision": 1, "start": 0, "end": 4}]
    result = map_terminal_release("text here", raw, 0, 0, "text here")
    assert isinstance(result, list)
    assert len(result) == 1
    assert result[0]["surface_id"] == "s1"
    assert result[0]["start"] == 0 and result[0]["end"] == 4
