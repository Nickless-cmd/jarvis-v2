"""Private, bounded, run-allowlisted storage for prompt_dump audit captures.

No prompt composition or provider behavior belongs here. Configuration is local
and opt-in; a missing/invalid/expired grant disables capture, never inference.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import stat
import uuid
from datetime import datetime, timezone


def _paths():
    from core.runtime.config import CONFIG_DIR, LOG_DIR
    return Path(CONFIG_DIR) / 'prompt_capture.json', Path(LOG_DIR) / 'prompt-captures'


def digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def encoded(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8')


def redact_review(value):
    """Use the shared redactor plus explicit credential-key masking."""
    from core.services.secret_redaction import redact
    if isinstance(value, dict):
        sensitive = {'authorization', 'api_key', 'apikey', 'password', 'passwd',
                     'secret', 'access_token', 'refresh_token', 'client_secret'}
        return {redact(str(k)): '[redacted]' if str(k).lower().replace('-', '_') in sensitive
                else redact_review(v) for k, v in value.items()}
    if isinstance(value, list):
        return [redact_review(v) for v in value]
    return redact(value) if isinstance(value, str) else value


def grant(run_id: str) -> dict | None:
    """Exact IDs only; no fallback to another session or global sentinel."""
    if not run_id:
        return None
    try:
        path, _ = _paths()
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(fd, 'r') as fh:
            st = os.fstat(fh.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
                return None
            data = json.loads(fh.read(65537))
        if data.get('enabled') is not True or run_id not in data.get('run_ids', []):
            return None
        if not isinstance(data.get('run_ids'), list) or not all(isinstance(x, str) and x and '*' not in x for x in data['run_ids']):
            return None
        until = datetime.fromisoformat(data['expires_at'])
        if until.tzinfo is None or until <= datetime.now(timezone.utc):
            return None
        data['max_records'] = max(1, min(int(data.get('max_records', 200)), 1000))
        data['max_record_bytes'] = max(1024, min(int(data.get('max_record_bytes', 8_000_000)), 32_000_000))
        return data
    except Exception:  # Optional diagnostics must not interrupt inference or expose raw data.
        return None


def _private_dir(path: Path) -> int:
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    st = os.fstat(fd)
    if st.st_uid != os.getuid() or st.st_mode & 0o077:
        os.close(fd)
        raise PermissionError('capture directory must be owner-only')
    return fd


def _write(directory: int, name: str, data: bytes) -> None:
    fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=directory)
    with os.fdopen(fd, 'wb') as fh:
        fh.write(data)


def write_record(run_id: str, kind: str, record: dict) -> str | None:
    # Flag changes and the actual file write share the SQLite writer lock.
    # Failure to verify the flag denies capture without touching old files.
    try:
        from core.services.prompt_capture_guard import allowed
        with allowed() as permit:
            return _write_record_allowed(run_id, kind, record) if permit else None
    except Exception:
        return None


def _write_record_allowed(run_id: str, kind: str, record: dict) -> str | None:
    """Append raw+redacted records under one quota lock; never logs raw data.

    The review copy is secret-redacted, NOT anonymized or suitable for automatic
    publication. Both copies retain 0700 directory / 0600 file protection.
    """
    directory = None
    try:
        permission = grant(run_id)
        if permission is None:
            return None
        token = uuid.uuid4().hex
        record = {**record, 'schema_version': 1, 'capture_id': token, 'kind': kind,
                  'run_id': run_id, 'captured_at': datetime.now(timezone.utc).isoformat(),
                  'operator_deployment_label': str(permission.get('deployment_label', ''))}
        raw = encoded(record)
        # Redact decoded wire JSON rather than base64/escaped JSON text.
        review_source = {k:v for k,v in record.items() if k != 'wire_body_utf8'}
        review = redact_review(review_source)
        review['review_notice'] = 'Secret-redacted; may contain personal data. Not original wire bytes.'
        review_bytes = encoded(review)
        if max(len(raw), len(review_bytes)) > permission['max_record_bytes']:
            return None
        _, root = _paths()
        directory = _private_dir(root)
        import fcntl
        fcntl.flock(directory, fcntl.LOCK_EX)
        if len([n for n in os.listdir(directory) if n.endswith('.raw.json')]) >= permission['max_records']:
            return None
        try:
            _write(directory, token + '.review.json', review_bytes)
            _write(directory, token + '.raw.json', raw)
        except Exception:  # Optional diagnostics must not interrupt inference or expose raw data.
            for suffix in ('.review.json', '.raw.json'):
                try:
                    os.unlink(token + suffix, dir_fd=directory)
                except OSError:  # Cleanup is best effort after storage failure.
                    pass
            raise
        return token
    except Exception:  # Optional diagnostics must not interrupt inference or expose raw data.
        return None
    finally:
        if directory is not None:
            os.close(directory)
