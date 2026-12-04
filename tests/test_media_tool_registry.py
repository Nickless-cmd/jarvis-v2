"""Vagt: det samlede medie-lag hænger sammen — hver handler har en definition.

Måler det som ``simple_tools`` faktisk kalder: én liste af definitioner og ét
map af executors. En executor uden definition er usynlig for modellen; en
definition uden executor er et kald der fejler først når nogen bruger den.
Begge er tavse fejl, og begge fanges her.
"""
from __future__ import annotations

from core.tools.media_tool_registry import (
    MEDIA_TOOL_DEFINITIONS,
    MEDIA_TOOL_HANDLERS,
)


def _navne() -> set[str]:
    return {
        str(d.get("function", {}).get("name") or "")
        for d in MEDIA_TOOL_DEFINITIONS
        if isinstance(d, dict)
    }


def test_hver_handler_har_en_definition() -> None:
    defineret = _navne()
    manglende = sorted(n for n in MEDIA_TOOL_HANDLERS if n not in defineret)
    assert not manglende, f"executor uden definition (usynlig for modellen): {manglende}"


def test_hver_definition_har_en_handler() -> None:
    uden_handler = sorted(n for n in _navne() if n and n not in MEDIA_TOOL_HANDLERS)
    assert not uden_handler, f"definition uden executor (fejler ved brug): {uden_handler}"


def test_nano_banana_er_begge_veje_i_kerne_saettet() -> None:
    """Generering og retouch er to selvstændige værktøjer, ikke ét med et flag."""
    navne = _navne()
    assert "nano_banana_image" in navne
    assert "nano_banana_image_edit" in navne
    assert callable(MEDIA_TOOL_HANDLERS["nano_banana_image"])
    assert callable(MEDIA_TOOL_HANDLERS["nano_banana_image_edit"])


def test_nano_banana_definerer_et_billede_input() -> None:
    """Redigerings-værktøjet skal tage en billedreference; generering skal ikke kræve den."""
    ved_navn = {
        str(d.get("function", {}).get("name") or ""): d
        for d in MEDIA_TOOL_DEFINITIONS
        if isinstance(d, dict)
    }
    edit = ved_navn["nano_banana_image_edit"]["function"]
    gen = ved_navn["nano_banana_image"]["function"]
    edit_props = (edit.get("parameters") or {}).get("properties") or {}
    gen_props = (gen.get("parameters") or {}).get("properties") or {}
    assert any("image" in k or "reference" in k for k in edit_props), edit_props.keys()
    assert gen_props, "generering skal have en prompt-parameter"


def test_alle_definitioner_er_funktionsformede() -> None:
    for d in MEDIA_TOOL_DEFINITIONS:
        assert d.get("type") == "function", d
        assert d.get("function", {}).get("name"), d
