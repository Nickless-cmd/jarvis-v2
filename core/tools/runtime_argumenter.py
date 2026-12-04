"""`_runtime_`-navnerummet i værktøjsargumenter tilhører runtime, ikke afsenderen.

Målt 4/12-2026 på 47f150f29: modellens egne `_runtime_trust_mode`,
`_runtime_trust_all` og `_runtime_user_id` overlevede hele vejen ind i
værktøjet, fordi stemplingen kun TILFØJER nøgler. `_runtime_trust_mode` springer
kortet for skrivning uden for workspace over, `_runtime_trust_all` bash'
approval-klasse. Hver indgang hvor argumenterne er skrevet af en model eller en
klient (samtale, subagent, flade-widget) skal derfor skære navnerummet væk FØR
runtime stempler sine egne værdier.
"""
from __future__ import annotations

from typing import Any

PRAEFIKS = "_runtime_"


def uden_runtime_noegler(argumenter: dict[str, Any] | None) -> dict[str, Any]:
    """Ny dict uden nøgler i `_runtime_`-navnerummet; inputtet røres ikke."""
    return {k: v for k, v in (argumenter or {}).items()
            if not str(k).startswith(PRAEFIKS)}
