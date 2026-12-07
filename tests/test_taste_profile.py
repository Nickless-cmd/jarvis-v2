"""Tests for core/services/taste_profile.py — async-wrapperens kontrakt.

HVORFOR DENNE FIL FINDES (7/12-2026, GPT-review):
``update_taste_async`` returnerede ``None``. Kalderen i post-run-kæden kunne
derfor ikke afgøre om EFFEKTEN landede — kun at tråden blev startet — og
stemplede cognitive-stagen færdig på det grundlag. Testene her beviser den
nye kontrakt: tråden kommer retur, og den bærer producentens fejl.
"""

from __future__ import annotations

import threading

import pytest

from core.services import taste_profile


def _traad_med_fejl(monkeypatch, exc: BaseException) -> threading.Thread:
    """Kør wrapperen med en underliggende funktion der kaster."""

    def kaster(**_kwargs):
        raise exc

    monkeypatch.setattr(taste_profile, "update_taste_from_run", kaster)
    return taste_profile.update_taste_async(
        run_id="r1",
        user_message="hej",
        was_corrected=False,
        outcome_status="completed",
    )


def test_async_wrapper_returnerer_traaden(monkeypatch):
    """Uden tråden retur kan kalderen ikke vente på effekten."""
    monkeypatch.setattr(
        taste_profile, "update_taste_from_run", lambda **_kwargs: None
    )

    traad = taste_profile.update_taste_async(
        run_id="r1",
        user_message="hej",
        was_corrected=False,
        outcome_status="completed",
    )

    assert isinstance(traad, threading.Thread), (
        "wrapperen skal returnere sin traad, ikke None — ellers kan kalderen "
        "kun se at traaden blev startet, ikke at arbejdet landede"
    )
    traad.join(timeout=5)
    assert not traad.is_alive()


def test_fejl_baeres_tilbage_paa_traaden(monkeypatch):
    """Producenten sluger sin fejl, saa den skal bæres videre et sted."""
    traad = _traad_med_fejl(monkeypatch, RuntimeError("taste fejlede"))
    traad.join(timeout=5)

    assert not traad.is_alive(), "traaden skal vaere faerdig efter join"
    fejl = getattr(traad, "fejl", None)
    assert isinstance(fejl, RuntimeError), (
        "en fejlende producent skal saette `fejl` paa traaden — ellers ser "
        "post-run-kaeden kun en traad der blev startet, og stempler stagen "
        f"faerdig paa en forhaabning (fik {fejl!r})"
    )


def test_vellykket_koersel_saetter_ingen_fejl(monkeypatch):
    """Det modsatte tilfaelde: uden fejl maa `fejl` ikke saettes."""
    monkeypatch.setattr(
        taste_profile, "update_taste_from_run", lambda **_kwargs: None
    )

    traad = taste_profile.update_taste_async(
        run_id="r1",
        user_message="hej",
        was_corrected=False,
        outcome_status="completed",
    )
    traad.join(timeout=5)

    assert getattr(traad, "fejl", None) is None, (
        "en vellykket producent maa ikke markeres som fejlet — det ville "
        "frigive leasen for arbejde der faktisk blev gjort"
    )
