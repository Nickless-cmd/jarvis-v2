"""Continuity-v1 §5.1 «Included»: dækningen bindes til den ENDELIGE request.

ChatGPT (review af c574b1848): inklusionen blev målt på assemblyens tekst, men
build_chat_mode_dynamic_tail, trim og serialisering kan fjerne eller omskrive halen
bagefter. Her køres den rigtige `_build_visible_input` med den rigtige assembly; kun
hændelseskilden er stubbet.
"""
from __future__ import annotations

import pytest

from core.services import session_wakeup as sw
from core.services import turn_spans
from core.services import visible_model as vm


def _ev(i, **payload):
    return {"id": i, "kind": "runtime.error", "created_at": f"2026-12-28T09:{i % 60:02d}:00+00:00",
            "payload": payload or {"error": f"fejl {i}"}}


@pytest.fixture
def source(monkeypatch):
    monkeypatch.setattr(sw, "_fetch_since", lambda last_id: [
        e for e in [_ev(7, error="rigtig fejl nr. 7")] if e["id"] > last_id
    ])
    monkeypatch.setattr(sw, "load_json", lambda key, default: default)
    sw._CONFIRMED.clear()


def _build_input():
    attempt, token = turn_spans.begin()
    try:
        items = vm._build_visible_input(
            "hej", session_id="s-final", provider="deepseek", model="deepseek-v4-flash",
        )
    finally:
        turn_spans.release(token)
    return attempt, items


def test_digesten_i_den_endelige_request_bevarer_dækningen(source):
    attempt, items = _build_input()
    assert attempt.manifest is not None
    assert "rigtig fejl nr. 7" in turn_spans._flatten_text(items)
    assert attempt.manifest.included is True
    assert attempt.manifest.covered == frozenset({7})


def test_en_hale_der_fjernes_efter_assembly_kvitteres_ikke(source, monkeypatch):
    """Assemblyens tekst bar digesten; den endelige request gør ikke. Den måling var hullet."""
    monkeypatch.setattr(
        "core.services.visible_chat_pragmatics.build_chat_mode_dynamic_tail",
        lambda tail, **_k: "",
    )
    attempt, items = _build_input()
    assert "rigtig fejl nr. 7" not in turn_spans._flatten_text(items)
    assert attempt.manifest.included is False
    assert attempt.manifest.covered == frozenset()
