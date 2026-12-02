"""`vaelg_flade` skal være SYNLIG for ejeren — ikke kun tilladt.

MÅLT 2/12-2026: `vaelg_flade` stod i `TOOL_DEFINITIONS` (538 poster) og i
`_TOOL_HANDLERS`, havde et fuldt skema og blev beskrevet i chat-mode-prompten.
Alligevel kunne den ikke kaldes: `allowed_tool_names` er en hvidliste-snitsnit
(`& names`), og navnet stod i ingen af mode-listerne. Maalt konsekvens: 114
værktøjer i chat-scope, ingen af dem denne — saa hele `decide_surface`-porten
(tolv fladetyper, html inklusive) var uopnaaelig fra en samtale.

Samme fejlform som `vis_graf`/`vis_widget` (27/10-2026), `git_status` (27/10),
`suggest_next_task` (16/11) og `central_query` (30/11): bygget, korrekt,
testet — og usynlig dér hvor arbejdet foregaar.

To funktioner svarer på to FORSKELLIGE spørgsmaal, og det er ikke en konflikt:

- `allowed_tool_names` / `filter_tool_definitions` = hvad jeg SER (hvidliste).
- `is_tool_allowed` = hvad jeg MÅ kalde (for owner: altid True).

Testen her værner den første. Uden den er flade-porten død igen ved næste
oprydning i listerne, og det vil intet menneske opdage: værktøjet findes jo.
"""
from __future__ import annotations

from core.tools.simple_tools_definitions import TOOL_DEFINITIONS
from core.tools.tool_scoping import _fn_name, filter_tool_definitions


def _navne(role: str, scope: str) -> list[str]:
    ud = filter_tool_definitions(TOOL_DEFINITIONS, role=role, scope=scope)
    return [_fn_name(d) for d in ud]


def test_vaelg_flade_findes_i_definitionerne():
    """Forudsætningen: den er bygget. Fejler den, er fejlen et andet sted."""
    assert "vaelg_flade" in [_fn_name(d) for d in TOOL_DEFINITIONS]


def test_ejeren_ser_vaelg_flade_i_chat():
    """Chat er den mode samtalen foregaar i — porten skal kunne naas dér."""
    assert "vaelg_flade" in _navne("owner", "chat")


def test_ejeren_ser_vaelg_flade_i_code():
    assert "vaelg_flade" in _navne("owner", "code")


def test_husstanden_faar_den_ikke():
    """Den bygger en blok af data kalderen giver den — men den er ejerens
    beslutningslag, og member/guest skal ikke kunne forme flader i hans navn."""
    assert "vaelg_flade" not in _navne("member", "chat")
    assert "vaelg_flade" not in _navne("member", "code")
    assert "vaelg_flade" not in _navne("guest", "chat")
    assert "vaelg_flade" not in _navne("guest", "code")


def test_den_er_ikke_alene_om_at_mangle_naar_tegnevaerktoejerne_er_der():
    """Negativ kontrol paa FORMEN, ikke paa navnet: de tre tegne-værktøjer har
    staaet i listerne siden 27/10. Staar porten ikke ved siden af dem, er det
    fordi nogen har ryddet op i listen — ikke fordi den blev fjernet med vilje."""
    chat = _navne("owner", "chat")
    for soeskende in ("vis_graf", "vis_widget", "render_mermaid"):
        assert soeskende in chat, f"{soeskende} forsvandt — listen er ændret"
    assert "vaelg_flade" in chat, "porten forsvandt fra samme liste"
