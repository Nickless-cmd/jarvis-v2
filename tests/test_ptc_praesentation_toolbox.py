"""Præsentationsværktøjer i PTC-toolboxen — uden at svække mutationsbarrieren.

Målt 9/12-2026: `vaelg_flade`, `vis_graf` og `render_mermaid` slog alle op som
`unknown`, fordi de hverken stod i `_LÆSENDE_KONTRAKT` eller i
kontraktopslaget. `unknown` behandles som skrivende, så `only_read_only` skar
dem væk — og et PTC-program kunne ikke bygge en flade, uanset at det er hele
pointen med PTC.

Rettelsen er en EGEN klasse, ikke en løgn om at de er læsende: `vis_graf` og
`render_mermaid` skriver faktisk en PNG i workspace'et og registrerer en
vedhæftning, og `vaelg_flade` tæller adoption. Testene her værner den
adskillelse der er let at miste — at eksponering i toolboxen ikke må blive til
«uskadelig» i mutationsbarrieren. Det er netop den forskel GPT krævede
verificeret før klassifikationen måtte ændres.
"""

from __future__ import annotations

import pytest

from core.services import execution_budget as eb
from core.services import ptc_dispatch as pd
from core.services.execution_outcome import _effekt, _er_beviseligt_uskadeligt

PRAESENTATION = ("vaelg_flade", "vis_graf", "render_mermaid")


@pytest.mark.parametrize("navn", PRAESENTATION)
def test_praesentationsvaerktoej_har_egen_klasse(navn: str) -> None:
    assert _effekt(navn, None) == "presentation"


@pytest.mark.parametrize("navn", PRAESENTATION)
def test_praesentation_er_ikke_laesende(navn: str) -> None:
    """`read_only` ville være en løgn: to af dem skriver en fil."""
    effekt = _effekt(navn, None)
    assert not eb.er_laesende(effekt)
    assert eb.er_praesentation(effekt)


@pytest.mark.parametrize("navn", PRAESENTATION)
def test_praesentation_er_ikke_uskadelig_i_barrieren(navn: str) -> None:
    """Det er HELE pointen: synlig i toolboxen, ikke fredet ved afregning."""
    assert not _er_beviseligt_uskadeligt(navn, None)


def test_toolboxen_eksponerer_praesentation_men_ikke_mutation() -> None:
    navne = (*PRAESENTATION, "read_file", "bash", "write_file")
    synlig = pd.toolbox_visible(navne)
    assert set(PRAESENTATION) <= set(synlig)
    assert "read_file" in synlig
    assert "bash" not in synlig
    assert "write_file" not in synlig


def test_barrieren_slipper_kun_det_beviseligt_laesende() -> None:
    """`only_read_only` er barrierens filter og må ikke ændre sig af denne sag."""
    navne = (*PRAESENTATION, "read_file")
    assert pd.only_read_only(navne) == ("read_file",)


def test_toolbox_visible_er_delmaengde_af_det_autoritative() -> None:
    """En binding der ikke står i det autoritative sæt må ikke dukke op her."""
    autoriseret = ("read_file", "vaelg_flade")
    assert set(pd.toolbox_visible(autoriseret)) <= set(autoriseret)


def test_ukendt_vaerktoej_bliver_hverken_synlig_eller_uskadelig() -> None:
    """Konservativ retning: en klasse vi ikke kender må ikke åbne noget."""
    assert _effekt("et-vaerktoej-der-ikke-findes", None) == "unknown"
    assert pd.toolbox_visible(("et-vaerktoej-der-ikke-findes",)) == ()
