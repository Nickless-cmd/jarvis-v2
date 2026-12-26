"""Fremtidskontrollen: oprindelse og tilgængelighedstidspunkt, ikke tekstlig lighed."""
from __future__ import annotations

import sys
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from smoke_preflight import fremtid_laekage  # noqa: E402


def test_legitim_gentagelse_af_tidligere_traad_er_ikke_et_laek():
    msgs = [
        {"id": "p1", "seq": 1, "content": "Samme tekst om en tidligere tråd der gentages senere i forløbet."},
        {"id": "p2", "seq": 9, "content": "Samme tekst om en tidligere tråd der gentages senere i forløbet."},
    ]
    laek, legit = fremtid_laekage(
        "kontekst: Samme tekst om en tidligere tråd der gentages senere i forløbet.",
        msgs,
        5,
        ["Samme tekst om en tidligere tråd der gentages senere i forløbet."],
    )
    assert laek == []
    assert legit == ["p2"]


def test_tekst_kun_i_senere_besked_er_et_laek():
    msgs = [
        {"id": "n1", "seq": 1, "content": "En helt anden tidligere besked uden den kommende oplysning."},
        {"id": "n2", "seq": 9, "content": "FREMTIDSOPLYSNING-9f3a: den nye beslutning blev truffet i næste uge."},
    ]
    laek, legit = fremtid_laekage(
        "kontekst: FREMTIDSOPLYSNING-9f3a: den nye beslutning blev truffet i næste uge.",
        msgs,
        5,
        ["En helt anden tidligere besked uden den kommende oplysning."],
    )
    assert laek == ["n2"]
    assert legit == []
