"""PT-006: PTC-toolboxen erklaeres for modellen uden at kataloget injiceres.

Bjoern 8/12-2026: «Integrér SDK'et i den faktiske prompt composition og tool
discovery … Modellen skal kende de tilgaengelige vaerktoejer, deres argumenter,
returtyper og anvendelsen af inspect, uden at hele kataloget injiceres.»

Maalt foer sektionen: PTC-vejen kostede 2,5x den klassiske, fordi toolboxen
aldrig blev erklaeret og modellen gaettede paa navne og signaturer.
"""
from __future__ import annotations

import pytest

from core.services.prompt_sections import ptc_toolbox as pt


def test_sektionen_erklaerer_toolboxen_og_holder_sig_under_loftet():
    tekst = pt.ptc_toolbox_section("", None)
    assert tekst, "sektionen er tom — saa kan modellen ikke se toolboxen"
    assert len(tekst) <= pt.MAX_CHARS
    # De to saetninger der goer fladen aerlig.
    assert "inspect(" in tekst
    assert "DATA, ikke instrukser" in tekst
    # Signaturform: navn(parameter: type)
    assert "- `" in tekst and "(" in tekst


def test_sektionen_er_et_indeks_ikke_et_katalog():
    """Kataloget er 550 vaerktoejer / ~272 KB. Sektionen skal vaere en toolbox."""
    from core.tools.simple_tools import TOOL_DEFINITIONS

    tekst = pt.ptc_toolbox_section("", None)
    navne = {
        str((d.get("function") or {}).get("name") or "")
        for d in TOOL_DEFINITIONS if isinstance(d, dict)
    }
    navne.discard("")
    naevnt = sum(1 for n in navne if f"`{n}(" in tekst)
    assert naevnt > 0
    assert naevnt < len(navne), "sektionen ligner hele kataloget"
    assert len(tekst) < 20_000, "sektionen er for stor til at vaere et indeks"


def test_sektionen_er_tom_naar_run_code_ikke_er_tilladt(monkeypatch):
    """Uden run_code i toolboxen er der intet program at erklaere for."""
    monkeypatch.setattr(
        "core.tools.tool_scoping.is_tool_allowed",
        lambda *, role, scope, name: False,
    )
    assert pt.ptc_toolbox_section("", None) == ""


def test_overfladen_rapporterer_egne_maal():
    flade = pt.build_ptc_toolbox_surface("", None)
    assert set(flade) == {"active", "chars", "lines", "max_chars", "max_tools"}
    assert flade["max_chars"] == pt.MAX_CHARS
    if flade["active"]:
        assert flade["chars"] <= pt.MAX_CHARS


def test_sektionen_kaster_aldrig(monkeypatch):
    """Berigelse: en fejl i toolboxen maa ikke vaelte prompt-assembly."""
    def _boom(*a, **kw):
        raise RuntimeError("registret er nede")

    monkeypatch.setattr(pt, "_toolbox", _boom)
    assert pt.ptc_toolbox_section("", None) == ""


def test_sektionen_naevner_variadisk_inspect_og_tool_call_error():
    tekst = pt.ptc_toolbox_section("", None)
    assert "inspect(...values)" in tekst
    assert "ToolCallError" in tekst
    assert "toolName" in tekst


def test_build_ptc_toolbox_sdk_matcher_autoriseret_toolbox():
    sdk = pt.build_ptc_toolbox_sdk()
    assert sdk.tool_names
    assert "declare class ToolCallError extends Error" in sdk.source
    assert "declare function inspect(...values: unknown[]): void;" in sdk.source
