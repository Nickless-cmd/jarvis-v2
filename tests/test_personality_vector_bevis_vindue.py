"""Vinduets midte-skelet — dommeren må ikke bedømme fravær i en usynlig midte.

Målt 2/12-2026: et 8.605-tegns svar med «## Indbakken: 24 åbne → 1» midt i
teksten gav posten «i stedet for at have lagt den endelige rydningsstatus
frem» — fordi `_bevis_vindue` kun viser hoved + ægte slutning, og dommeren
konkluderede fravær ud fra fravær i vinduet. Testene låser skelettet fast.
"""

from core.services.personality_vector import _bevis_vindue, _midte_skelet

_FYLD = "fyldtekst uden overskrifter. " * 60


def _lang_med_midte() -> str:
    return (
        "Du valgte den fulde vej: ryd de 24. " + _FYLD
        + "\n\n## Indbakken: 24 åbne → 1\n" + _FYLD
        + "\n\nÉt forbehold: efter-målingen venter. Døgnudsvinget er større end effekten."
    )


def test_midte_skelet_fanger_overskrifter():
    skelet = _midte_skelet(
        "a\n## Indbakken: 24 åbne → 1\nb\n### Undersnit\n", start=1, slut=100
    )
    assert "Indbakken: 24 åbne → 1" in skelet
    assert "Undersnit" in skelet


def test_midte_skelet_tom_naar_ingen_overskrifter():
    assert _midte_skelet("kun brødtekst\n", start=0, slut=100) == ""


def test_vindue_baerer_midtens_overskrifter():
    vindue = _bevis_vindue(_lang_med_midte())
    assert "Midtens afsnitsoverskrifter" in vindue
    assert "Indbakken: 24 åbne" in vindue
    assert "den ægte slutning står nedenfor" in vindue
    # «i stedet for»-værnets egen linje er med
    assert "i stedet for" in vindue


def test_vindue_kort_uaendret():
    kort = "Kort svar."
    assert _bevis_vindue(kort) == kort


def test_vindue_markoerer_tom_midte_eksplicit():
    uden = "Brødtekst uden overskrifter. " * 200  # lang, ingen #-linjer
    vindue = _bevis_vindue(uden)
    assert "Midtens afsnitsoverskrifter: (ingen)" in vindue
