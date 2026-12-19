"""Chat-fladers direkte, adresserede tool-turns.

Ruten genbruger ``simple_tools.execute_tool`` og chat-scope. Den kalder aldrig
force-varianten; approval-resultater sendes videre til den eksisterende
approval-runtime.
"""
from __future__ import annotations

from typing import Any

import asyncio
import hashlib
import logging
from types import SimpleNamespace

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from core.tools.simple_tools import execute_tool, get_tool_definitions
from core.tools.tool_scoping import reset_tool_scope, set_tool_scope
from core.tools.tool_execution_gateway import track_dispatch
from core.services.flade_deferred_turn import (
    DeferredTurnAddress,
    kør_deferred_tool,
    aflæs_approval_resultat,
    erklaerede_handlinger,
    erklaerede_nodeidentiteter,
    gammel_handlings_noegle,
    handlings_noegle,
)

router = APIRouter(prefix="/chat", tags=["chat"])
#: Tool-statusser der hverken beviser udført eller ikke udført.
_UAFKLARET = frozenset({"timeout", "partial", "unknown"})
logger = logging.getLogger(__name__)


class DeferredTurnAddressBody(BaseModel):
    accountId: str = ""
    conversationId: str
    sourceMessageId: str
    widgetInstanceId: str
    contentRevision: int = Field(default=0, ge=0)


class DeferredToolTurnBody(BaseModel):
    actionId: str = Field(default="", max_length=128, pattern=r"^[A-Za-z0-9_-]*$")
    address: DeferredTurnAddressBody
    tool: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class DeferredApprovalStatusBody(BaseModel):
    address: DeferredTurnAddressBody
    approvalId: str


def _current_user_id() -> str:
    from core.identity.workspace_context import current_user_id
    return str(current_user_id() or "").strip()


def _current_workspace() -> str:
    from core.identity.workspace_context import current_workspace_name
    return str(current_workspace_name() or "").strip()


def _kraev_adgang(session_id: str) -> None:
    from apps.api.jarvis_api.routes.chat_session_view import kraev_adgang
    kraev_adgang(session_id)


def _source_message_belongs(message_id: str, session_id: str) -> bool:
    from core.runtime.db import connect
    with connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM chat_messages WHERE message_id = ? AND session_id = ? "
            "AND role = 'assistant' LIMIT 1",
            (message_id, session_id),
        ).fetchone()
    return row is not None


def _source_message_content(message_id: str, session_id: str) -> str:
    from core.runtime.db_core import connect
    from core.services.chat_crypto import dekrypter_sessionsraekker
    with connect() as conn:
        row = conn.execute(
            "SELECT content, user_id, workspace_name FROM chat_messages "
            "WHERE message_id = ? AND session_id = ? AND role = 'assistant' LIMIT 1",
            (message_id, session_id),
        ).fetchone()
        if not row:
            return ""
        row = dekrypter_sessionsraekker([dict(row)], session_id, conn=conn)[0]
    return str(row["content"] or "")


def _adresse(body: DeferredTurnAddressBody) -> DeferredTurnAddress:
    return DeferredTurnAddress(
        account_id=body.accountId.strip(),
        conversation_id=body.conversationId.strip(),
        source_message_id=body.sourceMessageId.strip(),
        widget_instance_id=body.widgetInstanceId.strip(),
        content_revision=body.contentRevision,
    )


def _validér_adresse(body: DeferredTurnAddressBody) -> DeferredTurnAddress:
    adresse = _adresse(body)
    if not all((adresse.conversation_id, adresse.source_message_id, adresse.widget_instance_id)):
        raise HTTPException(status_code=400, detail="Deferred-turn-adressen er ufuldstændig")
    _kraev_adgang(adresse.conversation_id)
    bruger = _current_user_id()
    if adresse.account_id and bruger and adresse.account_id != bruger:
        raise HTTPException(status_code=403, detail="Deferred-turn-adressen tilhører en anden konto")
    if not adresse.account_id:
        adresse = DeferredTurnAddress(
            account_id=bruger,
            conversation_id=adresse.conversation_id,
            source_message_id=adresse.source_message_id,
            widget_instance_id=adresse.widget_instance_id,
            content_revision=adresse.content_revision,
        )
    if not _source_message_belongs(adresse.source_message_id, adresse.conversation_id):
        raise HTTPException(status_code=404, detail="Kildebeskeden findes ikke i samtalen")
    return adresse


def _register_approval(
    adresse: DeferredTurnAddress,
    tool_name: str,
    arguments: dict[str, Any],
    raw: dict[str, Any],
    approval_id: str = "",
) -> str:
    """Byg kortet gennem samme approval-runtime som synlige model-runs."""
    import core.services.approval_runtime as approval_runtime
    import core.services.visible_runs as visible_runs

    approval_id = approval_id or approval_runtime.new_id()
    run = SimpleNamespace(
        run_id=f"deferred-{adresse.widget_instance_id}",
        session_id=adresse.conversation_id,
        surface="chat",
        user_id=_current_user_id(),
    )
    kort = approval_runtime.build_request(
        tool_name=tool_name, arguments=arguments, result=raw, run=run,
    )
    visible_runs.saet_godkendelse(approval_id, kort)
    visible_runs._set_visible_approval_state(approval_id, {
        **kort, "approval_id": approval_id, "status": "pending",
    })
    visible_runs._publicer_approval_requested(
        approval_id=approval_id,
        tool=tool_name,
        run_id=run.run_id,
        session_id=run.session_id,
        result=raw,
    )
    return approval_id


def _execute_chat_tool(
    tool_name: str, arguments: dict[str, Any],
) -> tuple[dict[str, Any] | None, set[str]]:
    """Bind chat-scope omkring BÅDE katalogopslag og udførelse."""
    token = set_tool_scope("chat")
    try:
        definitioner = get_tool_definitions(scope="chat")
        tilladte = {
            str((d.get("function") or {}).get("name") or "")
            for d in definitioner if isinstance(d, dict)
        }
        tilladte.discard("")
        if tool_name not in tilladte:
            return None, tilladte
        return execute_tool(tool_name, arguments), tilladte
    finally:
        reset_tool_scope(token)


def _revalidate_token(request: Request, principal: str) -> None:
    from core.runtime.jarvisx_auth import verify_token
    try:
        bearer = str(request.headers.get("authorization") or "")
        if not bearer.lower().startswith("bearer "):
            raise ValueError("missing credential")
        claims = verify_token(bearer)
        jti = str(claims.get("jti") or "").strip()
        if str(claims.get("sub") or "") != principal or not jti:
            raise ValueError("unverifiable subject or revocation identity")
        # The shared helper caches revocation for two seconds across workers.
        # This security boundary needs the current durable list instead.
        import json
        from core.identity.user_db import _REVOKED_KEY
        from core.runtime.db_core import connect
        with connect() as conn:
            row = conn.execute("SELECT value_json FROM runtime_state_kv WHERE key=?", (_REVOKED_KEY,)).fetchone()
        revoked = json.loads(str(row[0])) if row else []
        if not isinstance(revoked, list) or jti in revoked:
            raise ValueError("revoked or invalid revocation state")
    except Exception:
        raise HTTPException(status_code=403, detail="Godkendelsen er ikke længere gyldig.")


def _authorise_manifest(request: Request, adresse: DeferredTurnAddress,
                        workspace: str, body: DeferredToolTurnBody) -> None:
    from core.services.flade_action_manifest import resolve
    manifest = resolve(request, workspace, adresse.conversation_id, adresse.source_message_id)
    if (adresse.widget_instance_id != manifest["id"]
            or body.tool != manifest["tool"] or body.arguments != manifest["arguments"]):
        raise HTTPException(status_code=409, detail="Handlingen eller revisionen er ændret.")


@router.post("/flade/action-manifest")
async def flade_action_manifest(body: DeferredTurnAddressBody, request: Request) -> dict[str, Any]:
    from core.services.attachment_authorization import verified_principal
    from core.services.flade_action_manifest import resolve
    from core.services.flade_action_manifest import enabled
    if not enabled():
        adresse = _validér_adresse(body)
        content = _source_message_content(adresse.source_message_id, adresse.conversation_id)
        return {"mode": "standard", "actions": erklaerede_handlinger(
            content, adresse.source_message_id,
        )}
    verified_principal(request)
    adresse = _validér_adresse(body)
    if not _current_user_id() or not _current_workspace():
        raise HTTPException(status_code=403, detail="Konto eller workspace kan ikke verificeres.")
    manifest = resolve(request, _current_workspace(), adresse.conversation_id, adresse.source_message_id)
    return {"id": manifest["id"], "mode": "pilot"}


def _kort_id(principal: str, workspace: str, conversation: str, action_id: str) -> str:
    """Kortets id udledes af reservationen, så et nyt tryk kan finde det igen."""
    raa = "\0".join((principal, workspace, conversation, action_id)).encode("utf-8")
    return "flade-" + hashlib.sha256(raa).hexdigest()[:32]


def _kort_udfald(kort_id: str) -> str:
    """Hvad godkendelseskortet beviser om reservationen.

    ``pending``: venter stadig. ``delivered``: udført. ``failed``: beviseligt
    aldrig udført (afvist eller udløbet ubesvaret). ``""``: intet bevis.
    """
    import core.services.visible_runs as visible_runs
    from core.services.visible_runs_approvals import _er_udloebet

    try:
        kort = visible_runs._get_visible_approval_state(kort_id)
    except Exception:
        # Sikkerheden hviler ikke på opslaget: reservationen står stadig uafgjort.
        logger.warning("flade-handling: godkendelseskortet kunne ikke læses", exc_info=True)
        return ""
    status = str(kort.get("status") or "").lower() if kort else ""
    if status == "pending":
        return "failed" if _er_udloebet(kort) else "pending"
    if status == "denied":
        return "failed"
    if status == "approved" and str(kort.get("tool_status") or "ok").lower() not in _UAFKLARET | {"error", "failed", "failure"}:
        return "delivered"
    return ""


async def _standard_deferred_turn(
    adresse: DeferredTurnAddress, body: DeferredToolTurnBody,
) -> dict[str, Any]:
    """Standardstien: erklæret handling, aktuel revision, højst én udførelse."""
    from core.services import flade_action_receipt as receipts
    from core.tools.runtime_argumenter import uden_runtime_noegler

    tool = body.tool.strip()
    argumenter = uden_runtime_noegler(body.arguments)
    content = _source_message_content(adresse.source_message_id, adresse.conversation_id)
    try:
        noder = erklaerede_nodeidentiteter(
            content, adresse.source_message_id, tool, argumenter,
        )
    except (ValueError, TypeError, RecursionError):  # uparsbare data er ikke en erklæret handling (409 nedenfor)
        noder = []
    if not noder:
        raise HTTPException(status_code=409, detail="Handlingen findes ikke i den gemte flade.")
    if adresse.widget_instance_id not in noder:
        raise HTTPException(status_code=409, detail="Handlingen tilhører ikke denne flade-instans.")

    principal, workspace = _current_user_id(), _current_workspace()
    samtale = adresse.conversation_id
    noegle = handlings_noegle(adresse.source_message_id, adresse.widget_instance_id)

    gammel = gammel_handlings_noegle(adresse.source_message_id, tool, argumenter)
    from core.services.flade_action_manifest import PILOT_TOOLS
    pilot_effekt = tool in PILOT_TOOLS and not argumenter

    def svar_adresse(revision: int) -> dict[str, Any]:
        return {**adresse.public(), "contentRevision": revision}

    def kort_for(revision: int) -> str:
        return _kort_id(principal, workspace, samtale, f"{noegle}{revision}")

    try:
        aktuel, uafgjort = receipts.node_state(
            principal, workspace, samtale, noegle, gammel, pilot_effect=pilot_effekt)
        # En uafgjort kvittering kan være skrevet med det gamle nøgleformat;
        # dens kort og afgørelse hører så til netop det id.
        plads = uafgjort or f"{noegle}{aktuel}"
        kort_id = _kort_id(principal, workspace, samtale, plads)
        udfald = _kort_udfald(kort_id)
        if udfald in {"delivered", "failed"}:
            try:
                receipts.finish(principal, workspace, samtale, plads, udfald)
            except RuntimeError:  # et samtidigt tryk nåede at afgøre den
                pass
            aktuel, uafgjort = receipts.node_state(
                principal, workspace, samtale, noegle, gammel, pilot_effect=pilot_effekt)
        elif udfald == "pending":
            # Kortet venter: intet nyt claim, klienten følger det samme kort.
            return {"status": "approval_required", "retryable": False,
                    "approvalId": kort_id, "address": svar_adresse(aktuel)}
        if adresse.content_revision != aktuel:
            return {"status": "failed", "code": "stale_revision", "retryable": False,
                    "message": "Visningen var forældet, så dette tryk udførte intet. Handlingen kan "
                               "allerede være udført ved et tidligere tryk.",
                    "address": svar_adresse(aktuel)}
        action_id = f"{noegle}{aktuel}"
        state, previous = receipts.claim_node(principal, workspace, samtale, noegle, gammel, aktuel, {
            "sourceMessageId": adresse.source_message_id, "tool": tool,
            "arguments": argumenter, "contentRevision": aktuel,
        }, pilot_effect=pilot_effekt)
    except Exception:
        raise HTTPException(status_code=503, detail="Handlingen kunne ikke reserveres")
    if state == "conflict":
        raise HTTPException(status_code=409, detail="Handlingen kan ikke verificeres.")
    if state == "complete":
        return {**previous, "address": adresse.public()}
    unknown = {"status": "unknown", "retryable": False, "address": adresse.public(),
               "message": "Handlingens udfald er endnu ikke kendt."}
    if state == "unknown":
        return unknown
    try:
        with track_dispatch() as startede:
            raw, allowed = await asyncio.to_thread(_execute_chat_tool, tool, dict(argumenter))
        result = kør_deferred_tool(
            adresse, tool_name=tool, arguments=argumenter, allowed_tools=allowed,
            execute=lambda _n, _a: raw,
            register_approval=lambda n, a, r: _register_approval(adresse, n, a, r, kort_for(aktuel)),
        )
        status = str(result.get("status") or "unknown")
        raw_status = str(raw.get("status") or "").lower() if isinstance(raw, dict) else ""
        if startede and status != "approval_required" and (status == "failed" or raw_status in _UAFKLARET):
            # Handleren startede: en fejl beviser ikke at effekten udeblev.
            # Reservationen forbliver uafgjort og gen-udføres aldrig.
            logger.warning("flade-handling %r fejlede efter dispatch: udfald ukendt", tool)
            return unknown
        if status != "approval_required":
            # Et ventende kort holder reservationen uafgjort, så ingen kan tage
            # næste revision; næste tryk afgør den ud fra kortets udfald.
            receipts.finish(principal, workspace, samtale, action_id, status)
    except Exception:
        # Reservationen er holdbar; ukendt udfald må aldrig blive et nyt kald.
        logger.warning("flade-handling med ukendt udfald", exc_info=True)
        return unknown
    if status == "failed":
        # Afvist før nogen handler startede: intet skete, så et nyt tryk på den
        # nye revision må gerne udføre.
        result["retryable"] = False
        result["address"] = svar_adresse(aktuel + 1)
    return result


@router.post("/flade/deferred-turn")
async def flade_deferred_tool_turn(body: DeferredToolTurnBody, request: Request) -> dict[str, Any]:
    from core.services import flade_action_receipt as receipts
    if not receipts.migration_verified():
        raise HTTPException(
            status_code=503,
            detail="Kvitteringsvagten er ikke installeret i denne database.",
        )
    from core.services.flade_action_manifest import enabled
    if not enabled():
        if body.actionId:
            raise HTTPException(status_code=409, detail="Pilot-handlingen er ikke længere tilgængelig.")
        return await _standard_deferred_turn(_validér_adresse(body.address), body)
    from core.services.attachment_authorization import verified_principal
    principal = verified_principal(request)
    adresse = _validér_adresse(body.address)
    if not body.actionId:
        raise HTTPException(status_code=409, detail="Opdatér klienten for at udføre handlingen sikkert.")
    context_user = _current_user_id()
    workspace = _current_workspace()
    if not context_user or not workspace:
        raise HTTPException(status_code=401, detail="Autentificeret bruger eller workspace mangler")
    _authorise_manifest(request, adresse, workspace, body)
    from core.tools.runtime_argumenter import uden_runtime_noegler
    from core.services import flade_action_receipt as receipts
    argumenter = uden_runtime_noegler(body.arguments)
    payload = {"address": adresse.public(), "tool": body.tool.strip(), "arguments": argumenter}
    # Transport-id'et dedupliker kun klientens eget genforsøg; effekten er fælles.
    effekt = gammel_handlings_noegle(adresse.source_message_id, body.tool.strip(), argumenter)
    reservation = (principal, workspace, adresse.conversation_id, body.actionId)
    try:
        state, previous, aktuel = receipts.claim_effect(
            *reservation, effekt, adresse.content_revision, payload)
    except (ValueError, TypeError):
        raise HTTPException(status_code=400, detail="Ugyldig action-payload")
    except Exception:
        raise HTTPException(status_code=503, detail="Handlingen kunne ikke reserveres")
    if state == "conflict":
        raise HTTPException(status_code=409, detail="Action-id er allerede brugt til en anden handling")
    if state == "complete":
        return {**previous, "address": adresse.public()}
    unknown = {"status": "unknown", "retryable": False, "address": adresse.public(),
               "message": "Handlingens udfald er endnu ikke kendt."}
    if state == "unknown":
        return unknown
    if state == "stale":
        return {"status": "failed", "code": "stale_revision", "retryable": False,
                "message": "Visningen var forældet, så dette tryk udførte intet. Handlingen kan "
                           "allerede være udført ved et tidligere tryk.",
                "address": {**adresse.public(), "contentRevision": aktuel}}
    try:
        _authorise_manifest(request, adresse, workspace, body)
        _revalidate_token(request, principal)
    except HTTPException:
        try:
            receipts.finish_effect(*reservation, effekt, "failed")
        except Exception:  # reservationen står uafklaret og kan derfor aldrig gen-udføres
            pass
        return {"status": "failed", "code": "component_unavailable", "retryable": False,
                "message": "Handlingen er ikke længere tilgængelig.",
                "address": {**adresse.public(), "contentRevision": aktuel + 1}}
    try:
        raw, allowed = await asyncio.to_thread(
            _execute_chat_tool, body.tool.strip(), dict(argumenter),
        )
        raw_status = str(raw.get("status") or "").strip().lower() if isinstance(raw, dict) else ""
        if body.tool.strip() in allowed and raw_status not in {"ok", "error", "failed", "failure"}:
            if raw_status in {"blocked", "denied", "rejected", "approval_needed"}:
                result = {"status": "failed", "code": "tool_failed", "retryable": False,
                          "message": "Handlingen blev afvist.", "address": adresse.public()}
            else:
                result = unknown
        else:
            result = kør_deferred_tool(
                adresse, tool_name=body.tool, arguments=argumenter, allowed_tools=allowed,
                execute=lambda _navn, _args: raw,
            )
        # Piloten accepterer kun det registrerede tool og dets ejerprojektion.
        if result.get("status") == "delivered":
            from core.services.flade_action_manifest import project
            if body.tool == "list_my_routines":
                from core.services.tool_presentation_registry import project_routines
                result["result"] = project_routines(raw)
            else:
                result["result"] = project(raw, principal=principal)
        elif result.get("status") == "failed":
            result["message"] = "Handlingen kunne ikke gennemføres."
        # En fejl efter dispatch beviser ikke, at der ingen sideeffekt var.
        if result.get("status") == "failed":
            result["retryable"] = False
        udfald = str(result.get("status") or "unknown")
        receipts.finish_effect(*reservation, effekt, udfald)
        if udfald == "failed":  # afgjort: næste bevidste tryk tager den nye revision
            result["address"] = {**adresse.public(), "contentRevision": aktuel + 1}
        return result
    except Exception:
        # Reservationen er holdbar; ukendt udfald må aldrig blive et nyt kald.
        return unknown


@router.post("/flade/deferred-turn/status")
async def flade_deferred_tool_status(body: DeferredApprovalStatusBody, request: Request) -> dict[str, Any]:
    from core.services.flade_action_manifest import enabled
    if not enabled():
        adresse = _validér_adresse(body.address)
        import core.services.visible_runs as visible_runs
        state = visible_runs._get_visible_approval_state(body.approvalId.strip())
        if state and str(state.get("session_id") or "") != adresse.conversation_id:
            raise HTTPException(status_code=404, detail="Godkendelsen hører ikke til samtalen")
        udfald = aflæs_approval_resultat(adresse, state, approval_id=body.approvalId.strip())
        if udfald.get("status") == "failed":
            if (state and str(state.get("status") or "").lower() == "approved"):
                return {"status": "unknown", "retryable": False, "address": adresse.public(),
                        "message": "Handlingens udfald er endnu ikke kendt."}
            # Næste tryk afgør reservationen ud fra kortet og rykker revisionen.
            udfald["retryable"] = False
            udfald["address"] = {**udfald["address"], "contentRevision": adresse.content_revision + 1}
        return udfald
    from core.services.attachment_authorization import verified_principal
    verified_principal(request)
    _validér_adresse(body.address)
    raise HTTPException(status_code=403, detail="Godkendelsens fladebinding kan ikke verificeres.")
