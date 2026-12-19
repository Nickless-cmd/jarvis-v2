"""Attachment tool executors."""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def _exec_read_attachment(args: dict[str, Any]) -> dict[str, Any]:
    attachment_id = str(args.get("attachment_id") or "").strip()
    if not attachment_id:
        return {"status": "error", "text": "attachment_id is required"}
    # Målt 27/9-2026: 18 af 20 kald fejlede, og 16 af dem pegede på en
    # vedhæftning der FANDTES — de sendte bare filnavnet i stedet for id'et.
    # Se `resolve_attachment_id`.
    from core.services.attachment_service import resolve_attachment_id
    attachment_id = resolve_attachment_id(attachment_id)
    from core.services.attachment_authorization import current_verified_principal, pilot_enabled, require_session_attachments
    from core.services.session_context_resolve import aktiv_session_id
    from fastapi import HTTPException
    if pilot_enabled():
        try:
            require_session_attachments(aktiv_session_id(), current_verified_principal(), [attachment_id])
        except HTTPException:
            return {"status": "error", "text": "Attachment access denied"}
    question = str(args.get("question") or "").strip()
    # Egne oejne foerst (2026-09-06): svarer han paa en model der SELV kan se,
    # skal billedet i HANS kontekst — ikke en beskrivelse en anden model skrev
    # foer spoergsmaalet fandtes. Kan modellen ikke se, gaar vi vision-vejen
    # som hidtil. Bjoern besluttede 5/9 at flash UDEN syn er standard, saa den
    # her gren er stille indtil han vaelger en seende model i vaelgeren.
    try:
        from core.services.vision_backend import active_visible_target, model_can_see
        _prov, _mdl = active_visible_target()
        if _mdl and model_can_see(_mdl):
            from core.services.attachment_service import get_attachment, image_data_url
            _url = image_data_url(attachment_id)
            if _url:
                _fn = str((get_attachment(attachment_id) or {}).get("filename") or "")
                return {
                    "status": "ok",
                    "text": f"[{_fn} — billede vedlagt nedenfor; se selv]",
                    "image_data_url": _url,
                }
    except Exception:
        logger.warning("read_attachment: direkte syn fejlede, falder tilbage", exc_info=True)
    try:
        from core.services.attachment_service import read_attachment_content
        result = read_attachment_content(attachment_id, question=question)
        if result.get("status") == "error":
            return {"status": "error", "text": f"Attachment error: {result.get('reason')}"}
        content = result.get("content", "")
        atype = result.get("type", "")
        filename = result.get("filename", "")
        asked = str(result.get("question") or "")
        header = f"[{filename} — {atype}]"
        if asked:
            header = f"{header} spørgsmål: {asked}"
        return {"status": "ok", "text": f"{header}\n{content}"}
    except Exception as exc:
        return {"status": "error", "text": f"read_attachment error: {exc}"}


def _exec_list_attachments(args: dict[str, Any]) -> dict[str, Any]:
    from core.services.attachment_authorization import current_verified_principal, pilot_enabled, require_session_owner
    from core.services.session_context_resolve import aktiv_session_id
    from fastapi import HTTPException
    session_id = str(args.get("session_id") or "").strip() or None
    if pilot_enabled():
        active = aktiv_session_id()
        if session_id and session_id != active:
            return {"status": "error", "text": "Attachment access denied"}
        session_id = active
        try:
            require_session_owner(session_id, current_verified_principal())
        except HTTPException:
            return {"status": "error", "text": "Attachment access denied"}
    limit = min(int(args.get("limit") or 20), 50)
    try:
        from core.services.attachment_service import list_attachments
        if session_id is None:
            try:
                from core.services.chat_sessions import get_active_session_id
                session_id = get_active_session_id() or ""
            except Exception:
                session_id = ""
        items = list_attachments(session_id, limit=limit)
        from core.services.discord_dm_authority import bound_session
        if bound_session():
            try:
                require_session_owner(session_id, current_verified_principal())
            except HTTPException:
                return {"status": "error", "text": "Attachment access denied"}
            fields = ('attachment_id', 'filename', 'mime_type', 'size_bytes', 'created_at')
            items = [{key: item[key] for key in fields if key in item} for item in items]
        return {"status": "ok", "count": len(items), "attachments": items}
    except Exception as exc:
        return {"status": "error", "text": f"list_attachments error: {exc}"}


