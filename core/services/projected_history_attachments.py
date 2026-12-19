"""Narrow projection of user-uploaded image references in owned sessions."""
from __future__ import annotations


def project_image(block: dict, session_id: str) -> dict:
    """Return a scoped image reference or a neutral, visible fallback.

    This is limited to the attachment pilot: clients must fetch the bytes from
    the separately authorized attachment endpoint, never from a stored path.
    """
    unavailable = {'type': 'text', 'text': '[Vedhæftningen er ikke tilgængelig.]'}
    try:
        from core.services.attachment_authorization import (
            current_verified_principal, pilot_enabled, require_session_attachments,
        )
        from core.services.attachment_service import get_attachment
        aid = block.get('attachment_id')
        if not pilot_enabled() or not isinstance(aid, str) or not aid or len(aid) > 200:
            return unavailable
        principal = current_verified_principal()
        require_session_attachments(session_id, principal, [aid])
        row = get_attachment(aid)
        if not row or row.get('session_id') != session_id:
            return unavailable
        mime = str(row.get('mime_type') or '').lower()
        if mime not in {'image/png', 'image/jpeg', 'image/gif', 'image/webp'}:
            return unavailable
        return {'type': 'image', 'attachment_id': aid, 'filename': 'Vedhæftet billede', 'mime_type': mime}
    except Exception:
        return unavailable
