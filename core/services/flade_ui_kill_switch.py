"""Samlet master kill-switch for Intelligent UI-feature-piloter (acceptrække 85).

Slår samtlige Intelligent UI-feature-piloter FRA med ét nøgleskift i
``runtime_state_kv`` (``intelligent_ui_kill_switch``), så den tidligere
stabile UI-sti bevares byte-identisk uden at skulle slukke pilotflag én ad
gangen.

Sikkerheds- og scope-håndhævelsesflag (``tool_client_projection_pilot``,
``flade_revision_scope_pilot``, ``widget_live_scope_pilot``,
``routine_classified_source_pilot``) må ALDRIG svækkes af UI-kill-switchen:
de bevarer deres egen fail-closed håndhævelsesretning.
"""
from __future__ import annotations

import json

KEY = "intelligent_ui_kill_switch"

#: UI-feature-piloter der slukkes samlet når kill-switchen er aktiv.
UI_FEATURE_PILOT_KEYS: tuple[str, ...] = (
    "flade_render_ack_pilot",
    "flade_action_manifest_pilot",
    "routine_card_pilot",
    "routine_pause_approval_pilot",
)

#: Sikkerheds-/scope-flag der IKKE må slukkes af UI-kill-switchen.
PROTECTED_SECURITY_FLAG_KEYS: tuple[str, ...] = (
    "tool_client_projection_pilot",
    "flade_revision_scope_pilot",
    "widget_live_scope_pilot",
    "routine_classified_source_pilot",
)

_TRUE_STRINGS = frozenset({"on", "1", "true", "yes"})
_FALSE_STRINGS = frozenset({"off", "0", "false", "no", ""})


def parse_value(value: object, *, strict: bool = False) -> bool:
    """Fortolk en dekodet kill-switch-værdi.

    Fravær/False/off → False (inaktiv, normale pilotflag gælder).
    True/on/1 → True (aktiv, alle UI-feature-piloter tvangsslukkes).
    Ugyldig værdi → ValueError ved ``strict=True``, ellers True (fail-closed).
    """
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        if value in (0, 1):
            return bool(value)
        if strict:
            raise ValueError("invalid intelligent_ui_kill_switch value")
        return True
    if isinstance(value, str):
        norm = value.strip().lower()
        if norm in _FALSE_STRINGS:
            return False
        if norm in _TRUE_STRINGS:
            return True
        if strict:
            raise ValueError("invalid intelligent_ui_kill_switch value")
        return True
    if strict:
        raise ValueError("invalid intelligent_ui_kill_switch value")
    return True


def parse_row(row: object, *, strict: bool = False) -> bool:
    """Fortolk en rå SQL-række ``(value_json,)`` fra ``runtime_state_kv``."""
    if not row:
        return False
    try:
        decoded = json.loads(str(row[0]))
    except (ValueError, TypeError) as exc:
        if strict:
            raise ValueError("malformed intelligent_ui_kill_switch json") from exc
        return True
    return parse_value(decoded, strict=strict)


def _read_row(conn=None):
    if conn is not None:
        return conn.execute(
            "SELECT value_json FROM runtime_state_kv WHERE key = ?",
            (KEY,),
        ).fetchone()
    from core.runtime.db_core import connect

    with connect() as db_conn:
        return db_conn.execute(
            "SELECT value_json FROM runtime_state_kv WHERE key = ?",
            (KEY,),
        ).fetchone()


def is_active(conn=None) -> bool:
    """Returnér True når master kill-switchen er aktiv (eller ulæselig/ugyldig).

    Fail-closed for UI-feature-piloter: ved læsefejl eller korrupt værdi
    behandles kill-switchen som aktiv, så nye UI-piloter forbliver slukkede.
    """
    try:
        return parse_row(_read_row(conn), strict=False)
    except Exception:  # fail-closed: ulæselig kill-switch holder UI-feature-piloter slukkede
        return True


def is_active_strict(conn=None) -> bool:
    """Som ``is_active``, men kaster ved korrupt værdi eller læsefejl.

    Bruges af stier som ``flade_action_manifest.enabled()``, der eksplicit skal
    svare 503 i stedet for tavst at falde tilbage til legacy-dispatch ved
    beskadiget flag-tilstand.
    """
    return parse_row(_read_row(conn), strict=True)
