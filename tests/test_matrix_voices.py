"""One observation per source, scoped to a single prompt."""
from collections import Counter
from unittest.mock import Mock

import pytest

from core.services import central_matrix_ensemble as matrix
from core.services.prompt_sections.matrix_voices import build_matrix_voices_section_for_prompt as build


@pytest.fixture
def ensemble(tmp_path, monkeypatch):
    monkeypatch.setattr(matrix, "_LIFECYCLE_PATH", tmp_path / "life.json")
    monkeypatch.setattr(matrix, "_UNBALANCED_PATH", tmp_path / "counts.json")
    counts = Counter()

    def source(name):
        counts[name] += 1
        if name == "broken":
            raise ValueError("unavailable")
        return {"felt": f"{name}-{counts[name]}"}

    names = ["first", "next", "broken", "silent"]
    monkeypatch.setattr(matrix, "_CHARACTERS", [
        {"id": name, "label": f"[{name}]", "check": lambda s: not s["felt"].startswith("silent"),
         "behov": lambda s: s["felt"]} for name in names
    ])
    monkeypatch.setattr(matrix, "_SURFACE_BUILDERS",
                        {n: lambda n=n: source(n) for n in names})
    return counts


def test_one_snapshot_for_ageing_and_display_then_fresh_input_on_next_prompt(ensemble):
    text = build()
    assert ensemble == dict.fromkeys(["first", "next", "broken", "silent"], 1)
    assert "[first] first-1" in text and "[next] next-1" in text
    state = matrix._load_lifecycle()
    assert state["first"] == {"behov": "first-1", "set": 1, "opgivet": False, "sagt": 1}
    assert "broken" not in state and "silent" not in state
    # Within the minute the lifecycle tick is skipped, observations must still refresh.
    assert "[first] first-2" in build()
    assert ensemble == dict.fromkeys(ensemble, 2)
    assert matrix._load_lifecycle()["first"]["set"] == 1


def test_empty_snapshot_is_final_for_this_prompt(ensemble, monkeypatch):
    monkeypatch.setattr(matrix, "_CHARACTERS", matrix._CHARACTERS[2:])
    assert build() is None
    assert ensemble == {"broken": 1, "silent": 1}


def test_ranking_and_escalation_share_one_count_read(ensemble, monkeypatch):
    load = Mock(return_value={"next": 3})
    monkeypatch.setattr(matrix, "_load_unaddressed", load)
    text = build()
    assert text.index("[next]") < text.index("[first]")
    assert "3 gange" in text
    load.assert_called_once_with()


def test_stable_input_preserves_silence_repetition_and_retirement(ensemble, monkeypatch):
    monkeypatch.setattr(matrix, "_SURFACE_BUILDERS", {"first": lambda: {"felt": "stable"}})
    monkeypatch.setattr(matrix, "_ALDRES_MIN_SEKUNDER", 0)
    visible = []
    for _ in range(matrix._GIV_OP_SEEN + 1):
        visible.append(bool(build()))
    assert visible[0] and not visible[1] and visible[matrix._GENTAG_HVER - 1]
    assert not visible[-1]
    state = matrix._load_lifecycle()["first"]
    assert state["opgivet"] and state["sagt"] == sum(visible)


def test_prefetched_observation_is_used_once_and_lifecycle_waits_for_render(ensemble):
    from core.services.prompt_sections.matrix_voices import observe_matrix

    facts = observe_matrix()
    assert not matrix._load_lifecycle().get('first')
    assert '[first] first-1' in build(grundlag=facts)
    assert ensemble == dict.fromkeys(['first', 'next', 'broken', 'silent'], 1)
    assert matrix._load_lifecycle()['first']['sagt'] == 1
