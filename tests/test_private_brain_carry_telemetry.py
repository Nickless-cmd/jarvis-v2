"""side-a5ad7f8512: snapshot-telemetri må ikke tælle i private-brain-carry-vinduet."""
from __future__ import annotations

import core.services.session_distillation as sd

_TELEMETRI = [
    "threshold_gate_snapshot",
    "pressure_snapshot",
    "impulse_executor_snapshot",
    "pressure_snapshot",
    "threshold_gate_snapshot",
]


def _records() -> list[dict[str, str]]:
    return (
        [{"record_type": t, "summary": "tick", "focus": "f"} for t in _TELEMETRI]
        + [
            {"record_type": "inner-note-carry", "summary": "ægte tanke"},
            {"record_type": "diary-carry", "summary": "ægte dagbog"},
        ]
    )


def _patch(monkeypatch, recs: list[dict[str, str]]) -> dict[str, object]:
    captured: dict[str, object] = {}

    def _fake_list(**kwargs):
        captured.update(kwargs)
        excl = set(kwargs.get("exclude_record_types") or ())
        filtered = [r for r in recs if r.get("record_type") not in excl]
        return filtered[: kwargs["limit"]]

    monkeypatch.setattr(sd, "list_private_brain_records", _fake_list)
    return captured


def test_telemetri_holdes_ude_af_vinduet(monkeypatch):
    captured = _patch(monkeypatch, _records())
    r = sd.build_private_brain_context(limit=4)
    assert "impulse_executor_snapshot" in set(captured["exclude_record_types"])
    assert r["record_count"] == 2
    assert set(r["by_type"]) == {"inner-note-carry", "diary-carry"}
    assert not any("snapshot" in e["type"] for e in r["excerpts"])


def test_kun_telemetri_giver_inaktivt_vindue(monkeypatch):
    _patch(monkeypatch, [{"record_type": t, "summary": "x"} for t in _TELEMETRI])
    r = sd.build_private_brain_context(limit=4)
    assert r["active"] is False
    assert r["record_count"] == 0


def test_aegte_poster_er_upaavirkede(monkeypatch):
    _patch(
        monkeypatch,
        [
            {"record_type": "inner-note-carry", "summary": "a"},
            {"record_type": "diary-carry", "summary": "b"},
        ],
    )
    assert sd.build_private_brain_context(limit=4)["record_count"] == 2
