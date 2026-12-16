"""Kontrakt for handlende chat-flader og deres indholdsrevision.

Modulet udfører ikke værktøjer. Det normaliserer tool-gatens udfald og
bevarer den fulde adresse tilbage til den flade, der startede handlingen.
Dermed er ``retryable`` her en egenskab ved handlingen, ikke ved SSE-streamen.
"""
from __future__ import annotations

import hashlib
import json
import re

import logging
from dataclasses import dataclass, replace
from typing import Any, Callable, Collection

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DeferredTurnAddress:
    account_id: str
    conversation_id: str
    source_message_id: str
    widget_instance_id: str
    content_revision: int = 0

    def public(self) -> dict[str, Any]:
        return {
            "accountId": self.account_id,
            "conversationId": self.conversation_id,
            "sourceMessageId": self.source_message_id,
            "widgetInstanceId": self.widget_instance_id,
            "contentRevision": self.content_revision,
        }


def _fejl(
    adresse: DeferredTurnAddress,
    code: str,
    message: str,
    *,
    retryable: bool,
) -> dict[str, Any]:
    return {
        "status": "failed",
        "retryable": retryable,
        "code": code,
        "message": message,
        "address": adresse.public(),
    }


def afslut_tool_resultat(
    adresse: DeferredTurnAddress,
    raw: Any,
) -> dict[str, Any]:
    """Gør et ægte tool-resultat til en revision af den samme flade."""
    if not isinstance(raw, dict) or not raw:
        return _fejl(
            adresse,
            "invalid_tool_result",
            "Værktøjet returnerede ikke et gyldigt resultat.",
            retryable=False,
        )
    status = str(raw.get("status") or "").strip().lower()
    if status in {"error", "failed", "failure"} or raw.get("error"):
        return _fejl(
            adresse,
            "tool_failed",
            "Værktøjet kunne ikke gennemføre handlingen.",
            retryable=True,
        )
    naeste = replace(adresse, content_revision=adresse.content_revision + 1)
    return {
        "status": "delivered",
        "retryable": False,
        "result": raw,
        "address": naeste.public(),
    }


def kør_deferred_tool(
    adresse: DeferredTurnAddress,
    *,
    tool_name: str,
    arguments: dict[str, Any],
    allowed_tools: Collection[str],
    execute: Callable[[str, dict[str, Any]], Any],
    register_approval: Callable[[str, dict[str, Any], dict[str, Any]], str] | None = None,
) -> dict[str, Any]:
    """Kør gennem en allerede afgjort gate og behold fladens returadresse."""
    navn = str(tool_name or "").strip()
    if not navn or navn not in allowed_tools:
        return _fejl(
            adresse,
            "component_unavailable",
            "Værktøjet er ikke tilgængeligt i denne chat.",
            retryable=False,
        )
    try:
        raw = execute(navn, dict(arguments or {}))
    except Exception:  # exceptions may contain tool arguments or private results
        logger.warning("flade-deferred-turn: værktøjskald fejlede")
        return _fejl(adresse, "tool_failed", "Værktøjets udfald er ukendt.", retryable=False)
    if isinstance(raw, dict) and str(raw.get("status") or "") == "approval_needed":
        if register_approval is None:
            return _fejl(
                adresse,
                "component_unavailable",
                "Godkendelsesvejen er ikke tilgængelig.",
                retryable=False,
            )
        approval_id = register_approval(navn, dict(arguments or {}), raw)
        return {
            "status": "approval_required",
            "retryable": False,
            "approvalId": approval_id,
            "address": adresse.public(),
        }
    return afslut_tool_resultat(adresse, raw)


def aflæs_approval_resultat(
    adresse: DeferredTurnAddress,
    state: Any,
    *,
    approval_id: str = "",
) -> dict[str, Any]:
    """Projicér approval-runtimens delte state tilbage i den oprindelige flade."""
    if not isinstance(state, dict) or not state:
        return _fejl(
            adresse, "component_unavailable",
            "Godkendelsen findes ikke længere.", retryable=False,
        )
    status = str(state.get("status") or "pending").strip().lower()
    if status in {"pending", "resolving"}:
        return {
            "status": "approval_required",
            "retryable": False,
            "approvalId": approval_id or str(state.get("approval_id") or ""),
            "address": adresse.public(),
        }
    if status == "denied":
        return _fejl(
            adresse, "tool_failed", "Godkendelsen blev afvist.", retryable=False,
        )
    if status != "approved":
        return _fejl(
            adresse, "tool_failed",
            "Godkendelsen kunne ikke gennemføres.",
            retryable=True,
        )
    tool_status = str(state.get("tool_status") or "ok").strip().lower()
    raw = {
        "status": tool_status,
        "result": state.get("result_text"),
    }
    return afslut_tool_resultat(adresse, raw)


_FENCE = re.compile(r"^[ \t]*(`{3,}|~{3,})[ \t]*(.*)$")


def _ui_blokke(content: str) -> list[str]:
    """Indholdet af beskedens ``jarvis-ui``-hegn, læst linjevis som klienten gør.

    Hegnet lukkes kun af en linje med samme tegn i mindst samme længde (ellers
    løber det til beskedens slutning). JSON på markør-linjen følger med, ligesom
    klientens ``unfoldJarvisUiFence``.
    """
    blokke: list[str] = []
    linjer = iter(content.split("\n"))
    for linje in linjer:
        aabning = _FENCE.match(linje.rstrip("\r"))
        if not aabning:
            continue
        hegn, info = aabning.group(1), aabning.group(2).strip()
        er_ui = re.match(r"jarvis-ui(?![\w-])", info) is not None
        krop = [info[len("jarvis-ui"):].strip()] if er_ui else []
        if er_ui and krop[0].startswith("{"):
            hale = re.search(r"[ \t]*(`{3,}|~{3,})$", krop[0])
            if hale:  # lukket på samme linje
                blokke.append(krop[0][:hale.start()])
                continue
        for indre in linjer:
            tekst = indre.strip()
            if tekst.startswith(hegn) and not tekst.strip(hegn[0]):
                break
            krop.append(indre)
        if er_ui:
            blokke.append("\n".join(krop))
    return blokke


def erklaeret_handling(content: str, tool: str, arguments: dict[str, Any]) -> bool:
    """Står præcis denne handling som en ``tool``-node i den gemte besked?

    Klientens tool/argumenter er en påstand. Kun den persisterede flade kan
    give en knap lov til at handle, og kun med de argumenter den blev vist med.
    """
    ventende: list[Any] = []
    for blok in _ui_blokke(content or ""):
        try:
            ventende.append(json.loads(blok.strip()))
        except (ValueError, RecursionError):  # en ødelagt flade erklærer ingen handling
            continue
    ønsket = _kanonisk(arguments)
    while ventende:
        node = ventende.pop()
        if isinstance(node, list):
            ventende.extend(node)
            continue
        if not isinstance(node, dict):
            continue
        if (node.get("type") == "tool" and str(node.get("tool") or "").strip() == tool
                and isinstance(node.get("arguments"), dict)
                and _kanonisk(node["arguments"]) == ønsket):
            return True
        ventende.extend(node.values())
    return False


def _ens_tal(value: Any) -> Any:
    """``1.0`` og ``1`` er samme tal: JavaScript sender det første som ``1``."""
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, dict):
        return {k: _ens_tal(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_ens_tal(v) for v in value]
    return value


def _kanonisk(value: Any) -> str:
    return json.dumps(_ens_tal(value), sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def handlings_noegle(source_message_id: str, tool: str, arguments: dict[str, Any]) -> str:
    """Server-afledt identitet for én handling i én besked (uden revision).

    Klientens ``widgetInstanceId`` indgår bevidst ikke: et nyt instans-id må
    ikke kunne købe en ny udførelse. ``std:`` kan ikke kollidere med pilotens
    klient-valgte action-id'er, som ikke må indeholde kolon.
    """
    raa = _kanonisk([source_message_id, tool, arguments]).encode("utf-8")
    return "std:" + hashlib.sha256(raa).hexdigest()[:32] + ":"
