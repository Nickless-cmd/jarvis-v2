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
    assert "Ét simpelt opslag" in tekst and "Object.keys(tools)" in tekst
    assert "ingen PTC-bindinger" in tekst
    assert "Brug `load_more_tools` for at se dem" not in tekst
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


def test_prompt_describes_the_active_runtime_instead_of_the_standalone_sdk():
    tekst = pt.ptc_toolbox_section("", None)
    assert "inspect(value)" in tekst and "første argument" in tekst
    assert "Promise.allSettled" in tekst
    assert "ToolCallError" not in tekst and "inspect(...values)" not in tekst


def test_build_ptc_toolbox_sdk_matcher_autoriseret_toolbox():
    sdk = pt.build_ptc_toolbox_sdk()
    assert sdk.tool_names
    assert "declare class ToolCallError extends Error" in sdk.source
    assert "declare function inspect(...values: unknown[]): void;" in sdk.source


def test_bash_er_bevidst_udeladt_og_dokumenteret():
    """bash (effektklasse unknown) er ikke en binding; prompten må ikke love den."""
    from core.services import execution_budget as eb
    from core.services import ptc_dispatch as pd

    assert not eb.er_laesende(eb.effektklasse("bash", None))
    assert "bash" not in pd.toolbox_visible(["bash"])
    assert "bash" not in pd.only_read_only(["bash"])

    tekst = pt.ptc_toolbox_section("", None)
    assert "`bash(" not in tekst, "toolbox-listen lover tools.bash"
    assert "bevidst ikke" in tekst and "tools.bash" in tekst


def test_hvert_listet_vaerktoej_er_kaldbart_binding():
    """Alt der staar som `navn(` i listen skal være en tilladt binding."""
    import re
    from core.services import ptc_dispatch as pd

    tekst = pt.ptc_toolbox_section("", None)
    listede = set(re.findall(r"^- `(\w+)\(", tekst, flags=re.M))
    assert listede
    navne, _ = pt._toolbox()
    synlige = set(pd.toolbox_visible(navne))
    assert listede <= synlige, f"lovede men ikke kaldbare: {sorted(listede - synlige)}"


def test_parallel_example_only_mentions_an_available_binding(monkeypatch):
    monkeypatch.setattr("core.tools.tool_scoping.is_tool_allowed", lambda **kw: True)
    for name in ("search", "read_file"):
        monkeypatch.setattr(pt, "_toolbox", lambda: ((name,), [{"function": {"name": name}}]))
        text = pt.ptc_toolbox_section()
        assert bool(text)
        assert ("Promise.allSettled(paths.map" in text) == (name == "read_file")


def test_parallel_example_keeps_successes_and_reports_each_failure(monkeypatch):
    from core.services import ptc_bridge, ptc_runtime

    monkeypatch.setattr("core.tools.tool_scoping.is_tool_allowed", lambda **kw: True)
    monkeypatch.setattr(pt, "_toolbox", lambda: (("read_file",), [{"function": {"name": "read_file"}}]))
    example = next(line.strip("`") for line in pt.ptc_toolbox_section().splitlines()
                   if "Promise.allSettled(paths.map" in line)

    def dispatch(call):
        if call.arguments["path"] == "missing":
            return ptc_bridge.DispatchResult(False, error="file unavailable")
        return ptc_bridge.DispatchResult(True, "excerpt")

    result = ptc_runtime.execute("const paths = ['ok', 'missing'];\n" + example,
                                 bindings=["read_file"], dispatch=dispatch)
    assert result.result["status"] == "ok", result.result["stderr"]
    ok, err = result.inspected
    assert ok == {"path": "ok", "status": "fulfilled", "result": "excerpt"}
    assert err["path"] == "missing" and err["status"] == "rejected"
    assert "file unavailable" in err["result"]


def test_nexus_er_et_direkte_kald_ogsaa_for_nye_beskeder():
    from core.services import ptc_dispatch
    from core.tools.nexus_post_tool import NEXUS_POST_TOOL_DEFINITIONS

    assert not ptc_dispatch.toolbox_visible(['nexus_post'])
    description = NEXUS_POST_TOOL_DEFINITIONS[0]['function']['description']
    assert 'direkte' in description and 'ikke i run_code' in description
    assert 'script i `bash`' in pt.ptc_toolbox_section("", None)


def test_no_fabricated_file_signature_when_schema_is_missing(monkeypatch):
    monkeypatch.setattr(pt, "_toolbox", lambda: (["read_file"], []))
    text = pt.ptc_toolbox_section()
    assert "Object.keys(tools)" in text and "tools.read_file" not in text
    assert "flere" not in text
