"""bridge_state_events: payloads, emne og salt. Registrets brug af modulet testes i test_jarvisx_bridge_liveness.py."""
from __future__ import annotations

import pytest

from core.services import bridge_state_events as bse


@pytest.fixture
def emitted(monkeypatch):
    seen: list[tuple[str, dict]] = []
    monkeypatch.setattr(bse, "_submit", lambda kind, payload: seen.append((kind, payload)))
    return seen


def test_offline_baerer_kun_emne_generation_og_aarsag(emitted):
    bse.publish_offline(user_key="u", client_key="c", generation=4, reason="disconnected")
    assert emitted == [("channel.bridge_offline", {"subject": bse.subject_for("u", "c"), "generation": 4,
                                                   "reason": "disconnected"})]


def test_recovered_baerer_baade_den_nye_og_den_forsvundne_generation(emitted):
    bse.publish_recovered(user_key="u", client_key="c", generation=9, previous_generation=4)
    assert emitted == [("channel.bridge_recovered", {"subject": bse.subject_for("u", "c"), "generation": 9,
                                                     "previous_generation": 4})]


def test_samme_forbindelse_har_samme_emne_og_forskellige_forbindelser_har_forskellige():
    assert bse.subject_for("u", "c") == bse.subject_for("u", "c")
    assert len({bse.subject_for("u", "c"), bse.subject_for("u", "d"), bse.subject_for("v", "c")}) == 3


def test_emnet_er_uigennemsigtigt_og_afhaenger_af_procesens_salt(monkeypatch):
    subject = bse.subject_for("bjorn-privat", "enhed-42")
    assert subject.startswith("bridge-") and len(subject) == len("bridge-") + 10
    assert "bjorn" not in subject and "enhed" not in subject
    monkeypatch.setattr(bse, "_NONCE", "et-andet-salt")
    assert bse.subject_for("bjorn-privat", "enhed-42") != subject   # nyt salt (ny proces): nyt emne, intet at slå op i


def test_generationer_tvinges_til_tal(emitted):
    bse.publish_offline(user_key="u", client_key="c", generation="7", reason="x")
    assert emitted[0][1]["generation"] == 7 and isinstance(emitted[0][1]["generation"], int)
