"""Attachment executors: ownership gate, own-eyes path and error mapping."""
from fastapi import HTTPException

from core.tools import attachment_tools as tools


def test_read_attachment_requires_an_id():
    assert tools._exec_read_attachment({}) == {"status": "error", "text": "attachment_id is required"}


def test_read_attachment_is_denied_when_the_pilot_rejects_the_session(monkeypatch):
    from core.services import attachment_authorization, attachment_service, session_context_resolve
    monkeypatch.setattr(attachment_service, "resolve_attachment_id", lambda a: a)
    monkeypatch.setattr(attachment_authorization, "pilot_enabled", lambda: True)
    monkeypatch.setattr(attachment_authorization, "current_verified_principal", lambda: "u1")
    monkeypatch.setattr(session_context_resolve, "aktiv_session_id", lambda: "s1")

    def _deny(*a, **k):
        raise HTTPException(status_code=403, detail="no")

    monkeypatch.setattr(attachment_authorization, "require_session_attachments", _deny)
    out = tools._exec_read_attachment({"attachment_id": "att-1"})
    assert out == {"status": "error", "text": "Attachment access denied"}


def test_a_seeing_model_gets_the_image_itself(monkeypatch):
    from core.services import attachment_authorization, attachment_service, vision_backend
    monkeypatch.setattr(attachment_service, "resolve_attachment_id", lambda a: a)
    monkeypatch.setattr(attachment_authorization, "pilot_enabled", lambda: False)
    monkeypatch.setattr(vision_backend, "active_visible_target", lambda: ("p", "seende-model"))
    monkeypatch.setattr(vision_backend, "model_can_see", lambda m: True)
    monkeypatch.setattr(attachment_service, "image_data_url",
                        lambda a: "data:image/png;base64,AAA")
    monkeypatch.setattr(attachment_service, "get_attachment", lambda a: {"filename": "billede.png"})
    out = tools._exec_read_attachment({"attachment_id": "att-1"})
    assert out["status"] == "ok"
    assert out["image_data_url"].startswith("data:image/png")
    assert "billede.png" in out["text"]


def test_a_text_model_gets_header_and_question(monkeypatch):
    from core.services import attachment_authorization, attachment_service, vision_backend
    monkeypatch.setattr(attachment_service, "resolve_attachment_id", lambda a: a)
    monkeypatch.setattr(attachment_authorization, "pilot_enabled", lambda: False)
    monkeypatch.setattr(vision_backend, "active_visible_target", lambda: ("p", "tekst-model"))
    monkeypatch.setattr(vision_backend, "model_can_see", lambda m: False)
    monkeypatch.setattr(
        attachment_service, "read_attachment_content",
        lambda aid, question="": {"status": "ok", "content": "indhold", "type": "text/plain",
                                   "filename": "a.txt", "question": question},
    )
    out = tools._exec_read_attachment({"attachment_id": "att-1", "question": "hvad står der?"})
    assert out["status"] == "ok"
    assert out["text"].startswith("[a.txt — text/plain] spørgsmål: hvad står der?")


def test_an_error_result_is_mapped_to_attachment_error(monkeypatch):
    from core.services import attachment_authorization, attachment_service, vision_backend
    monkeypatch.setattr(attachment_service, "resolve_attachment_id", lambda a: a)
    monkeypatch.setattr(attachment_authorization, "pilot_enabled", lambda: False)
    monkeypatch.setattr(vision_backend, "active_visible_target", lambda: ("p", "tekst-model"))
    monkeypatch.setattr(vision_backend, "model_can_see", lambda m: False)
    monkeypatch.setattr(attachment_service, "read_attachment_content",
                        lambda aid, question="": {"status": "error", "reason": "not found"})
    out = tools._exec_read_attachment({"attachment_id": "att-1"})
    assert out == {"status": "error", "text": "Attachment error: not found"}


def test_list_attachments_rejects_a_foreign_session_when_the_pilot_is_on(monkeypatch):
    from core.services import attachment_authorization, session_context_resolve
    monkeypatch.setattr(attachment_authorization, "pilot_enabled", lambda: True)
    monkeypatch.setattr(session_context_resolve, "aktiv_session_id", lambda: "s1")
    out = tools._exec_list_attachments({"session_id": "s2"})
    assert out == {"status": "error", "text": "Attachment access denied"}


def test_list_attachments_returns_the_session_items(monkeypatch):
    from core.services import attachment_authorization, attachment_service, discord_dm_authority
    monkeypatch.setattr(attachment_authorization, "pilot_enabled", lambda: False)
    monkeypatch.setattr(attachment_service, "list_attachments",
                        lambda sid, limit=20: [{"attachment_id": "a1", "filename": "f.txt"}])
    monkeypatch.setattr(discord_dm_authority, "bound_session", lambda: False)
    out = tools._exec_list_attachments({"session_id": "s1", "limit": 5})
    assert out["status"] == "ok"
    assert out["count"] == 1
