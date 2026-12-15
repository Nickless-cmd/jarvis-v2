"""Regression: beskaering af `seen` maa bevare de NYESTE noegler (ikke alfabetisk)."""
from __future__ import annotations

import json

from scripts import cutoff_detector as cd


def test_trim_keeps_newest_not_alphabetical(tmp_path, monkeypatch):
    state = tmp_path / "seen.json"
    monkeypatch.setattr(cd, "STATE", str(state))
    seen = cd.load_seen()
    # Den rapporterede session har et alfabetisk TIDLIGT navn og er nyest.
    for i in range(cd.SEEN_CAP + 50):
        seen.add(f"zzz-{i:04d}:m")
    seen.add("chat-0001:m-last")
    cd.save_seen(seen)
    gemt = json.load(open(state))
    assert len(gemt) == cd.SEEN_CAP
    assert "chat-0001:m-last" in gemt
    assert "zzz-0000:m" not in gemt  # aeldste er beskaaret
    assert "chat-0001:m-last" in cd.load_seen()


def test_roundtrip_preserves_order_over_repeated_saves(tmp_path, monkeypatch):
    monkeypatch.setattr(cd, "STATE", str(tmp_path / "seen.json"))
    s = cd.load_seen()
    s.add("chat-a:1")
    cd.save_seen(s)
    for rund in range(3):
        s = cd.load_seen()
        for i in range(cd.SEEN_CAP):
            s.add(f"vr:{rund}-{i}")
        cd.save_seen(s)
    assert "chat-a:1" not in cd.load_seen()  # aeldst, nu legitimt faldet ud
    assert f"vr:2-{cd.SEEN_CAP-1}" in cd.load_seen()
