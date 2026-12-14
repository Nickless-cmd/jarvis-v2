"""Beslutningsvaerktoejerne i chat-scope uden at bryde DeepSeek-cachen.

Maalt 1/12-2026: `load_more_tools(query="decision")` -> "not permitted in scope
'chat'". De skal i det STATISKE basis-saet (ikke on-demand), saa praefikset er
identisk fra runde 1 til runde N.
"""
from __future__ import annotations

import json

from core.services.session_tool_pin import clear
from core.services.turens_vaerktoejer import vaerktoejer_for_turen
from core.tools.simple_tools import get_tool_definitions
from core.tools.tool_scoping import CHAT_MODE_TOOLS_BASE, allowed_tool_names

DECISION = (
    "decision_create", "decision_update", "decision_list",
    "decision_get", "decision_review", "decision_revoke",
)


def _navn(d):
    return (d.get("function") or d).get("name")


def _chat_katalog():
    alle = get_tool_definitions()
    tilladt = allowed_tool_names(
        role="owner", scope="chat", all_names=[_navn(d) for d in alle])
    return [d for d in alle if _navn(d) in tilladt]


def test_seks_beslutningsvaerktoejer_er_i_statisk_chat_scope():
    for n in DECISION:
        assert n in CHAT_MODE_TOOLS_BASE, f"{n} mangler i CHAT_MODE_TOOLS_BASE"
    navne = {_navn(d) for d in _chat_katalog()}
    assert set(DECISION) <= navne, sorted(set(DECISION) - navne)


def test_beslutningsvaerktoejer_er_ikke_mutation_gate():
    from core.services.verification_gate import _MUTATION_TOOLS
    from core.tools.tool_scoping import OWNER_ONLY_TOOLS  # noqa: F401
    assert not (set(DECISION) & set(_MUTATION_TOOLS))


def test_praefikset_er_byte_identisk_mellem_runder():
    katalog = _chat_katalog()
    sid = "decision-chat-prefix"
    clear(sid)
    try:
        r1 = vaerktoejer_for_turen(katalog, user_message="hej", session_id=sid)
        r2 = vaerktoejer_for_turen(
            katalog, user_message="lav en beslutning om noget helt andet",
            session_id=sid)
        r3 = vaerktoejer_for_turen(katalog, user_message="", session_id=sid)
        ser = [json.dumps(r, sort_keys=False, ensure_ascii=False) for r in (r1, r2, r3)]
        assert ser[0] == ser[1] == ser[2], "vaerktoejs-praefikset aendrer sig mellem runder"
        assert [_navn(d) for d in r1] == [_navn(d) for d in r2]
    finally:
        clear(sid)
