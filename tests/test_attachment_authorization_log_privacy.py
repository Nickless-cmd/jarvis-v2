"""Authorization failures must not copy exception contents into logs."""
import logging

import pytest
from fastapi import HTTPException


@pytest.mark.parametrize('operation', ['pilot', 'owner', 'attachments', 'gallery'])
def test_authorization_errors_do_not_log_exception_text(operation, monkeypatch, caplog):
    from core.runtime import db, db_core
    from core.services import attachment_authorization as auth

    secret = 'PRIVATE_ATTACHMENT_EXCEPTION_SENTINEL'

    def fail(*_args, **_kwargs):
        raise RuntimeError(secret)

    monkeypatch.setattr(db_core, 'get_runtime_state_value_strict', fail)
    monkeypatch.setattr(db, 'connect', fail)
    if operation == 'attachments':
        monkeypatch.setattr(auth, 'require_session_owner', lambda *_args: None)
    with caplog.at_level(logging.WARNING, logger=auth.__name__):
        if operation == 'pilot':
            assert auth.pilot_enabled() is True
        elif operation == 'owner':
            with pytest.raises(HTTPException):
                auth.require_session_owner('session', 'owner')
        elif operation == 'attachments':
            with pytest.raises(HTTPException):
                auth.require_session_attachments('session', 'owner', ['attachment'])
        else:
            with pytest.raises(HTTPException):
                auth.list_authorized_images('owner')
    assert secret not in caplog.text
