"""`mermaid_render` — server-side mermaid → SVG.

Målt 7/10-2026: mermaid kan IKKE rende i ren node. Den kræver `document`,
`CSSStyleSheet` og en layout-motor til `getBBox()`. jsdom har ingen layout, så
hver shim avler den næste fejl (seks forsøg, sidste viewBox 26 px i stedet for
115). Playwrights chromium-binær rendrede korrekt i første forsøg — derfor er
vejen en browser, og disse tests holder den der.

Testene dækker de led der kan knække tavst: at binærerne findes, at
tilgængeligheds-tjekket siger sandt når de gør, og at en tom eller for stor
kilde afvises med en læsbar fejl i stedet for at kaste ukendt.
"""
from __future__ import annotations

import pytest

from core.services.mermaid_render import (
    MAX_KILDE_BYTES,
    MermaidFejl,
    find_chrome,
    find_mermaid,
    render,
    tilgaengelig,
)

#: Rendering kraever Playwrights chromium. Den ligger i
#: `~/.cache/ms-playwright/chromium-1208` paa CT105 og typisk INGEN andre
#: steder — heller ikke paa udviklermaskinen.
#:
#: Foer 7/10-2026 fejlede de tests bare dér. Otte roede i hver koersel betyder
#: at suiten ikke kan bruges som vagt paa den maskine man udvikler paa, og det
#: er ikke en teoretisk pris: samme dag laa 16 AEGTE fejl usete blandt dem.
#:
#: Et skip er ikke det samme som at opgive kravet. Kravet om at binaeren ER
#: installeret hoerer til den vaert der serverer mermaid, og det hoerer i et
#: deploy-tjek — ikke i en unittest der koerer alle mulige steder. Her maales i
#: stedet det der KAN maales overalt: at `tilgaengelig()` fortaeller sandheden.
KRAEVER_CHROMIUM = pytest.mark.skipif(
    find_chrome() is None,
    reason="Playwrights chromium findes ikke paa denne vaert "
           "(se CHROME_STIER) — rendering kan ikke proeves her",
)


def test_tilgaengelig_fortaeller_sandheden_om_binaeren():
    """Vaert-uafhaengig: begge udfald paastaas, saa opdagelsen selv er vogtet.

    Den gamle udgave var `assert find_chrome() is not None` — altsaa et
    DEPLOY-tjek forklaedt som en unittest. Den sagde intet om hvorvidt koden
    virker; kun om maskinen var den rigtige. Her maales i stedet at
    `tilgaengelig()` ikke kan lyve nogen af vejene.
    """
    sti = find_chrome()
    klar, grund = tilgaengelig()
    if sti is None:
        assert klar is False
        assert "chromium" in grund.lower(), grund
    else:
        assert sti.is_file()
        # mermaid.js kan stadig mangle — saa skal grunden sige DET, ikke
        # chromium.
        if find_mermaid() is None:
            assert klar is False and "mermaid" in grund.lower(), grund
        else:
            assert klar is True, grund


def test_mermaid_js_findes():
    """Mermaid genbruges fra desk's node_modules — ikke en kopi til serveren."""
    sti = find_mermaid()
    assert sti is not None, "mermaid.js ikke fundet (se MERMAID_STIER)"
    assert sti.is_file()


@KRAEVER_CHROMIUM
def test_tilgaengelig_siger_klar_naar_binaererne_er_der():
    klar, grund = tilgaengelig()
    assert klar is True, f"rendereren er ikke klar: {grund}"


def test_tom_kilde_afvises():
    with pytest.raises(MermaidFejl, match="tom"):
        render("   ")


def test_for_stor_kilde_afvises():
    """Et diagram er en visning, ikke en applikation — samme ånd som widgeten."""
    with pytest.raises(MermaidFejl, match="bytes"):
        render("x" * (MAX_KILDE_BYTES + 1))


@KRAEVER_CHROMIUM
def test_gyldig_kilde_giver_svg():
    """Den ægte ende-til-ende-test: mermaid-syntaks ind, SVG ud."""
    svg = render("flowchart LR\n  A[En] --> B[To]")
    assert "<svg" in svg
    assert "viewBox" in svg


@KRAEVER_CHROMIUM
def test_ugyldig_kilde_giver_laesbar_fejl():
    """Dårlig syntaks skal give en MermaidFejl med en brugbar besked.

    KRAEVER chromium, selvom den «bestod» uden: `render` rejser samme
    `MermaidFejl` naar binaeren mangler, saa testen fangede sin egen
    forudsaetning i stedet for daarlig syntaks. En test der bestaar af den
    forkerte grund er vaerre end en der fejler.
    """
    with pytest.raises(MermaidFejl):
        render("flowchart TD\n  A[Start --> B")


# ── Gantt-kolonner (companion-paritet 27/12-2026) ─────────────────────
# Samme eksempler som desk-testen for rensGanttKolonner: reglen findes to
# steder (desk rendrer klient-side, mobilen server-side), så eksemplerne
# skal være de samme, ellers driver de to regler fra hinanden tavst.

from core.services.mermaid_render import rens_gantt_kolonner


def test_gantt_titel_med_kolon_renses():
    kilde = "gantt\n  title Plan: Q1\n  Opgave :a1, 2026-01-01, 3d"
    assert "title Plan： Q1" in rens_gantt_kolonner(kilde)


def test_gantt_sektion_og_opgavenavn_med_kolon_renses_metadata_staar():
    kilde = (
        "gantt\n  section Fase: 1\n"
        "  Review: kode :a1, 2026-01-01, 3d\n"
        "  Anden :after a1, 2d"
    )
    renset = rens_gantt_kolonner(kilde)
    assert "section Fase： 1" in renset
    assert "Review： kode :a1, 2026-01-01, 3d" in renset
    assert "Anden :after a1, 2d" in renset


def test_gantt_uden_tekstkolonner_er_uroert():
    kilde = "gantt\n  dateFormat YYYY-MM-DD\n  Opgave :done, a1, 2026-01-01, 3d"
    assert rens_gantt_kolonner(kilde) == kilde


def test_gantt_klokkeslaet_er_uroert():
    """Gyldig HH:mm-gantt må ikke ødelægges af rensningen.

    Den gamle regel tog den SIDSTE kolon som metadata-kolon; i
    ``QA :t2, 10:00, 11:15`` er det klokkeslætets kolon, metadataen
    efter den (``15``) lignede ikke metadata, og ALLE kolonner blev
    fuldbredde — også metadata-kolonnet selv.
    """
    kilde = (
        "gantt\n  dateFormat HH:mm\n  axisFormat %H:%M\n"
        "  Dev :t1, 09:00, 10:00\n"
        "  QA :t2, 10:00, 11:15\n"
        "  Efter :after t2, 1h"
    )
    assert rens_gantt_kolonner(kilde) == kilde


def test_gantt_klokkeslaet_med_tekstkolon_i_navnet():
    """Tekst-kolon renses, men klokkeslæt og metadata står urørt."""
    kilde = "gantt\n  dateFormat HH:mm\n  QA: tjek :t2, 10:00, 11:15"
    assert rens_gantt_kolonner(kilde) == (
        "gantt\n  dateFormat HH:mm\n  QA： tjek :t2, 10:00, 11:15"
    )
    # Klokkeslæt i selve navnet: dets kolon er tekst og renses, mens
    # metadataens klokkeslæt står.
    kilde2 = "gantt\n  Moede 10:00 :t2, 11:00, 12:00"
    assert rens_gantt_kolonner(kilde2) == "gantt\n  Moede 10：00 :t2, 11:00, 12:00"


def test_gantt_dato_med_klokkeslaet_og_status_er_uroert():
    kilde = (
        "gantt\n  dateFormat YYYY-MM-DD HH:mm\n"
        "  QA :crit, t2, 2026-01-01 10:00, 2026-01-01 11:15\n"
        "  Uden id :10:00, 11:15"
    )
    assert rens_gantt_kolonner(kilde) == kilde


def test_ikke_gantt_er_uroert():
    kilde = "flowchart TD\n  A[Plan: Q1] --> B[Tid: nu]"
    assert rens_gantt_kolonner(kilde) == kilde
    sekvens = "sequenceDiagram\n  A->>B: Hej: der"
    assert rens_gantt_kolonner(sekvens) == sekvens
