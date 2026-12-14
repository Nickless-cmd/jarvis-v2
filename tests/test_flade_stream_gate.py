"""Test af flade-frigivelsesgaten (2/12-2026).

Gaten er streaming-projektionen af den autoritative præsentationskontrakt:
en ``jarvis-ui``-fence må ikke nå skærmen som rå JSON, og det skærmen ser skal
være det samme som persistensen gemmer. Den sidste egenskab testes ved at køre
SAMME input gennem gatens vej og gennem persistens-vejen (``normalisér``) og
kræve identisk udfald.
"""

from __future__ import annotations

from core.services.flade_stream_gate import (
    _DEGRADERET,
    FladeReleaseGate,
    _uafsluttet_markor,
)

# Den ægte brudte blok fra besked 332067: `values`-arrayet i rækken «Rollover»
# mangler sin lukkende `]` før `}`. Det er ikke en konstrueret fixture.
BRUDT = (
    '```jarvis-ui\n{"type":"comparison","title":"Pro-kreditten",'
    '"columns":["A","B"],"rows":[{"label":"Rollover","values":["$100","—"}'
    "]}\n```"
)

GYLDIG = (
    '```jarvis-ui\n{"type":"stats","title":"Vejr","items":'
    '[{"label":"Nu","value":"6,0 °C"}]}\n```'
)


def test_prosa_frigives_straks():
    """Almindelig tekst må ikke forsinkes af gaten."""
    gate = FladeReleaseGate()
    assert gate.feed("Hej ") == "Hej "
    assert gate.feed("verden.") == "verden."
    assert gate.flush() == ""
    assert gate.degraderet == 0


def test_gyldig_fence_holdes_og_frigives():
    """En flade kan ikke rendres før den er komplet — så den holdes, intet andet."""
    gate = FladeReleaseGate()
    assert gate.feed("Foer\n```jarvis-ui\n{") == "Foer\n"
    assert gate.holder is True
    assert gate.feed('"type":"stats","title":"T","items":[{"label":"a",') == ""
    ud = gate.feed('"value":"b"}]}\n```\nEfter\n')
    assert ud.startswith("```jarvis-ui")
    assert ud.endswith("Efter\n")
    assert gate.holder is False
    assert gate.degraderet == 0


def test_brudt_fence_degraderes_og_raa_json_slipper_ikke_ud():
    gate = FladeReleaseGate()
    ud = gate.feed(BRUDT)
    assert "values" not in ud, "rå JSON må ikke nå skærmen"
    assert ud.strip() == _DEGRADERET
    assert gate.degraderet == 1


def test_uafsluttet_fence_degraderes_ved_flush():
    gate = FladeReleaseGate()
    assert gate.feed("Foer\n```jarvis-ui\n{") == "Foer\n"
    assert gate.flush().strip() == _DEGRADERET
    assert gate.degraderet == 1
    assert gate.flush() == ""


def test_ufuldstaendig_markor_holdes_til_den_er_afgjort():
    """En delta kan slutte midt i markøren; halen må ikke frigives som prosa."""
    assert _uafsluttet_markor("tekst ```jar") == 6
    assert _uafsluttet_markor("tekst") == 0
    gate = FladeReleaseGate()
    assert gate.feed("Foer ```jar") == "Foer "
    assert gate.feed("vis-ui\n" + GYLDIG.split("\n", 1)[1]) == GYLDIG


def test_loft_degraderer_runaway():
    """Et loft skal forhindre at en fence der aldrig lukker hænger streamen."""
    gate = FladeReleaseGate(maks_hold=50)
    ud = gate.feed("```jarvis-ui\n" + "x" * 100)
    assert ud.strip() == _DEGRADERET
    assert gate.holder is False


def test_degraderet_markor_matcher_guarden():
    """To strenge der skal være ens, må ikke kunne drive fra hinanden."""
    from core.services.jarvis_ui_guard import _DEGRADERET as GUARDENS

    assert _DEGRADERET == GUARDENS


def test_gaten_er_idempotent_over_for_guarden():
    """Kører guarden igen på gatens udfald, må intet ændres — ellers er der to kontrakter."""
    from core.services.jarvis_ui_guard import normalisér

    gate = FladeReleaseGate()
    ud = gate.feed(GYLDIG)
    assert normalisér(ud) == ud


def test_stream_og_persistens_er_samme_projektion():
    """Live-visning og persistens skal give IDENTISK udfald for samme input.

    Persistens-vejen er ``normalisér`` på den rå tekst; stream-vejen er gaten.
    Divergensen 2/12-2026 opstod netop fordi disse to ikke var samme funktion.
    """
    from core.services.jarvis_ui_guard import normalisér

    for raa in (BRUDT, GYLDIG, "Ingen flade her."):
        stream = FladeReleaseGate().feed(raa)
        persistens = normalisér(raa)
        assert stream == persistens, f"divergens for input: {raa[:40]!r}"
