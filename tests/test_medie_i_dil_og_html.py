"""DIL + HTML skal kunne bære BÅDE billede og video i en tegning.

## Målingen (3/12-2026, Bjørn)

Bjørn: «husk dil+HTML skal have integreret billede og video tools i dine
tegninger». Målt mod `widget_dokument.CSP` — den funktion BÅDE `vis_widget` og
DIL's html-type pakker gennem, så der er ét sted at se:

    img-src data:    -> TIL STEDE   (et genereret billede kunne bæres)
    media-src        -> MANGLEDE    (al video/lyd faldt tilbage på 'none')

Konsekvensen var halv: `pollinations_video` og `hf_text_to_video` kunne
generere en fil, men en tegning kunne ikke vise den. Stillbillede virkede,
optagelse ikke.

## Hvad testen værner

To ting, og den anden er den vigtige:

1. **At `media-src data:` er der** — ellers er video stadig blokeret.
2. **At `default-src 'none'` stadig står først, og at intet `http`/`https`
   er tilladt.** En CSP der tillader data: må ikke samtidig åbne netværket;
   så ville fixet være en sikkerhedsregression forklædt som en funktion.
"""
from __future__ import annotations

from core.services.widget_dokument import CSP


def test_billede_er_tilladt_som_data_uri():
    """Regression: `img-src data:` må ikke forsvinde i samme ændring."""
    assert "img-src data:" in CSP


def test_video_er_tilladt_som_data_uri():
    """Kernen i fixet: uden `media-src` blokerer `default-src 'none'` alt
    `<video>`/`<audio>`, uanset at værktøjet findes."""
    assert "media-src data:" in CSP, (
        "media-src mangler — så kan en tegning ikke vise den video "
        "pollinations_video eller hf_text_to_video lige har lavet"
    )


def test_intet_netvaerk_blev_aabnet():
    """En CSP der tillader data: må ikke samtidig tillade http(s). Det ville
    gøre fladen i stand til at hente og sende — og fixet ville være en
    sikkerhedsregression der ligner en funktion."""
    for farlig in ("http:", "https:", "img-src *", "media-src *"):
        assert farlig not in CSP, f"{farlig} står i CSP — fladen kan nu hente fra nettet"


def test_default_src_er_stadig_none():
    """Fallback'en er det der holder resten lukket: alt uden en eksplicit
    tilladelse skal fortsat være naegtet."""
    assert "default-src 'none'" in CSP
