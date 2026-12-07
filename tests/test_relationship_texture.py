"""Tests for core/services/relationship_texture.py — async-wrapperens kontrakt.

HVORFOR DENNE FIL FINDES (7/12-2026, GPT-review):
``update_relationship_async`` returnerede ``None``, saa post-run-kæden kunne
ikke se om opdateringen landede og stemplede cognitive-stagen færdig på en
formodning. Testene her beviser den nye kontrakt: tråden kommer retur, og den
bærer producentens fejl.
"""

from __future__ import annotations

import threading

from core.services import relationship_texture


def test_async_wrapper_returnerer_traaden(monkeypatch):
    """Uden tråden retur kan kalderen ikke vente på effekten."""
    monkeypatch.setattr(
        relationship_texture, "update_relationship_from_run", lambda **_kwargs: None
    )

    traad = relationship_texture.update_relationship_async(
        run_id="r1", user_message="hej", assistant_response="svar",
        outcome_status="completed",
    )

    assert isinstance(traad, threading.Thread), (
        "wrapperen skal returnere sin traad, ikke None"
    )
    traad.join(timeout=5)
    assert not traad.is_alive()


def test_fejl_baeres_tilbage_paa_traaden(monkeypatch):
    """Producenten sluger sin fejl, saa den skal bæres videre et sted."""

    def kaster(**_kwargs):
        raise RuntimeError("relationship fejlede")

    monkeypatch.setattr(relationship_texture, "update_relationship_from_run", kaster)
    traad = relationship_texture.update_relationship_async(
        run_id="r1", user_message="hej", assistant_response="svar",
        outcome_status="completed",
    )
    traad.join(timeout=5)

    fejl = getattr(traad, "fejl", None)
    assert isinstance(fejl, RuntimeError), (
        "en fejlende producent skal saette `fejl` paa traaden, saa "
        f"post-run-kaeden kan frigive stagen (fik {fejl!r})"
    )


def test_vellykket_koersel_saetter_ingen_fejl(monkeypatch):
    """Det modsatte tilfaelde: uden fejl maa `fejl` ikke saettes."""
    monkeypatch.setattr(
        relationship_texture, "update_relationship_from_run", lambda **_kwargs: None
    )

    traad = relationship_texture.update_relationship_async(
        run_id="r1", user_message="hej", assistant_response="svar",
        outcome_status="completed",
    )
    traad.join(timeout=5)

    assert getattr(traad, "fejl", None) is None, (
        "en vellykket producent maa ikke markeres som fejlet"
    )
