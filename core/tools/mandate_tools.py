"""Mandat-værktøjer — så et mandat holder gennem flere ture.

`mandate_grant`  giv et mandat (tidsbestemt eller for denne session)
`mandate_list`   se hvad der er aktivt lige nu
`mandate_revoke` tilbagekald ét mandat med en grund

Bygget 3/12-2026 fordi Bjørn måtte gentage «du har fuld mandat» hver tur.
Myndigheden skal ikke bo i en tur-instruks; den skal bo i lageret og læses
ind i prompten hver tur indtil den udløber.
"""
from __future__ import annotations

from typing import Any

from core.services import session_mandate


def _exec_mandate_grant(args: dict[str, Any]) -> dict[str, Any]:
    text = str(args.get("text") or "").strip()
    if not text:
        return {"status": "error", "error": "text is required"}
    try:
        record = session_mandate.grant(
            text,
            scope=str(args.get("scope") or "session"),
            session_id=str(args.get("session_id") or ""),
            ttl_seconds=int(args.get("ttl_seconds") or 0),
            # ``granted_by`` saettes ALDRIG fra argumenterne (9/12-2026).
            # Foer kunne en model sende ``granted_by="bjorn"`` og dermed faa
            # ``verify_valid`` til at acceptere sit eget mandat som
            # ejer-udstedt — altsaa udstede delegerbar myndighed til sig selv.
            # Denne indgang er model-vendt: et mandat udstedt herfra baerer
            # prompten, men daekker ingen gate. Ejermyndighed kan kun komme
            # fra den autoritative transport-graense.
            granted_by="model",
            # ``covers`` saettes BEVIDST ikke her. ``session_mandate.grant``
            # kraever en verificeret ejer-rolle og -identitet for maskinlaesbar
            # daekning, netop saa modellen ikke kan udstede et mandat til sig
            # selv. En model-vendt indgang maa ikke vaere den der begaerer
            # den slags myndighed — den skal komme fra den autoritative
            # transport-graense.
        )
    except (ValueError, TypeError) as exc:  # kontrakt: ugyldigt argument bliver et svar til modellen, ikke en kastet fejl
        return {"status": "error", "error": str(exc)}
    return {"status": "ok", "mandate": record}


def _exec_mandate_list(args: dict[str, Any]) -> dict[str, Any]:
    session_id = str(args.get("session_id") or "")
    if args.get("all"):
        rows = session_mandate.list_all()
    else:
        rows = session_mandate.active(session_id)
    return {"status": "ok", "count": len(rows), "mandates": rows}


def _exec_mandate_revoke(args: dict[str, Any]) -> dict[str, Any]:
    mandate_id = str(args.get("mandate_id") or "").strip()
    if not mandate_id:
        return {"status": "error", "error": "mandate_id is required"}
    try:
        record = session_mandate.revoke(
            mandate_id, reason=str(args.get("reason") or "")
        )
    except ValueError as exc:  # kontrakt: ukendt id eller manglende grund bliver et svar, ikke en kastet fejl
        return {"status": "error", "error": str(exc)}
    return {"status": "ok", "mandate": record}


MANDATE_TOOL_HANDLERS: dict[str, Any] = {
    "mandate_grant": _exec_mandate_grant,
    "mandate_list": _exec_mandate_list,
    "mandate_revoke": _exec_mandate_revoke,
}

MANDATE_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "mandate_grant",
        "description": (
            "Giv et mandat der holder gennem flere ture — tidsbestemt "
            "(scope='time' + ttl_seconds) eller for denne session "
            "(scope='session'). Bruges når Bjørn siger «du har fuld mandat» "
            "eller tilsvarende: så skal han ikke gentage det næste tur. "
            "Mandatet læses ind i prompten hver tur indtil det udløber."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "text": {
                    "type": "string",
                    "description": "Hvad mandatet dækker, i Bjørns ord.",
                },
                "scope": {
                    "type": "string",
                    "enum": ["session", "time"],
                    "description": (
                        "'session' = kun denne session indtil tilbagekald. "
                        "'time' = alle sessioner indtil ttl_seconds udløber."
                    ),
                },
                "session_id": {
                    "type": "string",
                    "description": "Påkrævet ved scope='session'.",
                },
                "ttl_seconds": {
                    "type": "integer",
                    "description": "Påkrævet > 0 ved scope='time'.",
                },
                "granted_by": {
                    "type": "string",
                    "description": "Hvem gav mandatet. Default 'bjorn'.",
                },
            },
            "required": ["text"],
        },
    },
    {
        "name": "mandate_list",
        "description": (
            "Se hvilke mandater der er aktive lige nu (standard), eller alle "
            "med all=true — også udløbne og tilbagekaldte."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "session_id": {
                    "type": "string",
                    "description": "Filtrér session-bundne mandater til denne session.",
                },
                "all": {
                    "type": "boolean",
                    "description": "Tag udløbne og tilbagekaldte med.",
                },
            },
        },
    },
    {
        "name": "mandate_revoke",
        "description": (
            "Tilbagekald ét mandat. Kræver en grund — et tavst tilbagekald "
            "kan ikke efterprøves bagefter."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "mandate_id": {"type": "string"},
                "reason": {"type": "string"},
            },
            "required": ["mandate_id", "reason"],
        },
    },
]
