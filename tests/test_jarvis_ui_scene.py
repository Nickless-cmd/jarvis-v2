"""Scene geometry bounds: finite numbers, slider-space sampling, polygons."""
from core.services import jarvis_ui_scene as scene


def test_endeligt_tal_rejects_nan_and_inf():
    assert scene._endeligt_tal(1.5) is True
    assert scene._endeligt_tal(float("nan")) is False
    assert scene._endeligt_tal(float("inf")) is False
    assert scene._endeligt_tal(True) is False
    assert scene._endeligt_tal("3") is False


def test_scene_tal_accepts_number_in_range():
    v, grund = scene._scene_tal(50, {}, lo=0, hi=100)
    assert v == 50.0 and grund == ""


def test_scene_tal_rejects_out_of_range():
    v, grund = scene._scene_tal(150, {}, lo=0, hi=100)
    assert v is None and "uden for" in grund


def test_scene_tal_evaluates_expression():
    v, grund = scene._scene_tal("{a * 2}", {"a": 10}, lo=0, hi=100)
    assert v == 20.0 and grund == ""


def test_scene_tal_rejects_string_without_expression():
    v, grund = scene._scene_tal("halvtreds", {}, lo=0, hi=100)
    assert v is None and "streng uden" in grund


def test_scene_tal_reports_division_by_zero():
    v, grund = scene._scene_tal("{1 / 0}", {}, lo=0, hi=100)
    assert v is None and "kan ikke regnes" in grund


def test_scene_tilstande_empty_sliders_gives_one_state():
    assert scene._scene_tilstande([]) == [{}]


def test_scene_tilstande_includes_min_max_and_start():
    states = scene._scene_tilstande([("a", 0.0, 100.0, 40.0)])
    vals = {s["a"] for s in states}
    assert 0.0 in vals and 100.0 in vals and 40.0 in vals


def test_scene_tilstande_respects_loft():
    states = scene._scene_tilstande([("a", 0.0, 100.0, 0.0), ("b", 0.0, 100.0, 0.0)], loft=10)
    assert len(states) <= 10


def test_scene_maal_reports_state_where_it_breaks():
    states = scene._scene_tilstande([("a", 0.0, 100.0, 0.0)])
    grund = scene._scene_maal({"v": "{a * 2}"}, "v", states, lo=0, hi=100)
    assert "ved" in grund


def test_scene_punkter_requires_list():
    assert scene._scene_punkter({}, [{}])[0].startswith("points mangler")


def test_scene_punkter_rejects_too_few():
    assert "mindst 3" in scene._scene_punkter({"points": [[0, 0], [1, 1]]}, [{}])[0]


def test_scene_punkter_rejects_too_many():
    pts = [[i, i] for i in range(13)]
    assert "kun 12" in scene._scene_punkter({"points": pts}, [{}])[0]


def test_scene_punkter_accepts_valid_triangle():
    assert scene._scene_punkter({"points": [[0, 0], [50, 0], [25, 50]]}, [{}]) == []


def test_scene_punkter_rejects_bad_pair():
    fejl = scene._scene_punkter({"points": [[0, 0], [50], [25, 50]]}, [{}])
    assert any("ikke et [x, y]-par" in f for f in fejl)
