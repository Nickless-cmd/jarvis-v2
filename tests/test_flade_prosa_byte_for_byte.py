"""Scenarie 33: final prosa bevares byte-for-byte mellem stream og persistens.

Prosa (alt uden for jarvis-ui-blokken) skal være bit-identisk med inputtet i
både stream-vejen (FladeReleaseGate, uanset fragmentering) og persistens-vejen
(``normalisér``). Ingen DB — kun de rene projektioner.
"""
from __future__ import annotations

import random

import pytest

from core.services.flade_stream_gate import _DEGRADERET, FladeReleaseGate
from core.services.jarvis_ui_guard import normalisér

BLOK = '```jarvis-ui\n{"type":"stats","items":[{"label":"Tal","value":"42"}]}\n```'
FOER = "Hej æøå — «citat» 😀\n\n  indrykket\ttab  \nlinje med mellemrum   \n"
EFTER = "\nSlut: 1 < 2 && `kode` **fed** \r\n\n\n"
PROSA_ALENE = [
    "", "Hej", FOER + EFTER, "Tal $100 og {\"a\":1} er ikke en flade.\n",
    "```python\nprint('x')\n```\nkodeblok er prosa\n", "trailing ws \n\n\n", "\r\nCRLF\r\n",
]


def _stream(parts):
    g = FladeReleaseGate()
    return "".join(g.feed(p) for p in parts) + g.flush()


def _frag(tekst, rng):
    n = len(tekst)
    if n < 2:
        return [tekst]
    b = sorted(rng.sample(range(1, n), rng.randint(1, min(25, n - 1))))
    i = [0, *b, n]
    return [tekst[x:y] for x, y in zip(i, i[1:])]


@pytest.mark.parametrize("prosa", PROSA_ALENE)
def test_ren_prosa_er_byte_identisk_i_stream_og_persistens(prosa):
    rng = random.Random(33)
    assert _stream([prosa]).encode() == prosa.encode()
    assert normalisér(prosa).encode() == prosa.encode()
    for _ in range(50):
        assert _stream(_frag(prosa, rng)).encode() == prosa.encode()


def test_prosa_omkring_gyldig_flade_er_byte_identisk():
    rng = random.Random(34)
    raa = FOER + BLOK + EFTER
    for ud in (normalisér(raa), _stream([raa]), *(_stream(_frag(raa, rng)) for _ in range(100))):
        assert ud.encode() == raa.encode(), "gyldig flade + prosa skal være uændret"
        assert ud.startswith(FOER) and ud.endswith(EFTER)


def test_prosa_omkring_brudt_flade_er_byte_identisk_og_stream_lig_persistens():
    brudt = '```jarvis-ui\n{"type":"stats","private":"HIDDEN",\n```'
    raa = FOER + brudt + EFTER
    forventet = _stream([raa])
    assert forventet.startswith(FOER) and forventet.endswith(EFTER) and "HIDDEN" not in forventet
    assert _DEGRADERET in forventet
    assert normalisér(raa).encode() == forventet.encode()
    rng = random.Random(35)
    for _ in range(100):
        assert _stream(_frag(raa, rng)).encode() == forventet.encode()
