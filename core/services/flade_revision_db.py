"""Pilot revisions tied to a persisted assistant surface and live DB authority."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import hmac
import json
import logging

from fastapi import HTTPException

from core.services import flade_revision as fr
from core.services.flade_revision_authority import require_source

logger = logging.getLogger(__name__)


def _unavailable():
    return HTTPException(
        status_code=503, detail="Fladerevision er midlertidigt utilgængelig"
    )


def _source(conn, session_id, message_id, owner, workspace):
    row = conn.execute(
        """SELECT m.content, m.content_json, m.user_id, m.workspace_name
        FROM chat_messages m JOIN chat_sessions s ON s.session_id=m.session_id
        WHERE m.session_id=? AND m.message_id=? AND m.role='assistant'
        AND s.owner_user_id=? AND m.user_id=? AND m.workspace_name=?""",
        (session_id, message_id, owner, owner, workspace),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=403, detail="Adgang afvist")
    return dict(row)


def _surface(source, session_id, typ, instans):
    from markdown_it import MarkdownIt
    from core.services.chat_crypto import dekrypter_sessionsraekker
    from core.services.jarvis_ui_guard import _validér

    row = dekrypter_sessionsraekker([source], session_id)[0]
    # Only explicit persisted block IDs are authoritative. The renderer's
    # fallback index depends on client-side grouping and is not stable.
    if not row.get("content_json"):
        raise _unavailable()
    blocks = json.loads(row["content_json"])
    if not isinstance(blocks, list):
        raise _unavailable()
    block_id, separator, line = instans.rpartition("#L")
    if not separator or not block_id or not line.isdecimal():
        raise _unavailable()
    matching = [
        b for b in blocks if isinstance(b, dict) and b.get("blok_id") == block_id
    ]
    if len(matching) != 1 or matching[0].get("type") != "text":
        raise _unavailable()
    content = matching[0].get("text")
    if not isinstance(content, str):
        raise _unavailable()
    # CommonMark understands nested and outer fences; a quoted example inside
    # another code block cannot be mistaken for an actual jarvis-ui fence.
    for token in MarkdownIt("commonmark").parse(content):
        if token.type != "fence" or token.info.strip() != "jarvis-ui" or not token.map:
            continue
        start, end = token.map
        if str(start + 1) != line:
            continue
        lines = content.splitlines()
        if end > len(lines) or not lines[end - 1].strip().startswith(token.markup):
            raise _unavailable()
        valid, _ = _validér(token.content)
        if valid and json.loads(token.content).get("type") == typ:
            return token.content.encode("utf-8")
    raise _unavailable()


def _schema(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS flade_scoped_revisions (
        owner TEXT NOT NULL, workspace TEXT NOT NULL, session_id TEXT NOT NULL,
        message_id TEXT NOT NULL, flade_id TEXT NOT NULL, source_hash TEXT NOT NULL,
        revision INTEGER NOT NULL, payload BLOB NOT NULL,
        PRIMARY KEY(owner, workspace, session_id, message_id, flade_id, revision)
    )""")
    conn.execute("""CREATE TRIGGER IF NOT EXISTS flade_scoped_revisions_message_delete
        AFTER DELETE ON chat_messages BEGIN DELETE FROM flade_scoped_revisions
        WHERE message_id=OLD.message_id AND session_id=OLD.session_id; END""")
    conn.execute("""CREATE TRIGGER IF NOT EXISTS flade_scoped_revisions_session_delete
        AFTER DELETE ON chat_sessions BEGIN DELETE FROM flade_scoped_revisions
        WHERE session_id=OLD.session_id; END""")


@contextmanager
def _authorized(owner, workspace, session_id, message_id, typ, instans):
    from core.runtime.db_core import connect, _make_connection, ClosingConnection
    from core.services.keyring_store import get_user_key

    try:
        if not require_source(session_id, message_id, workspace, owner):
            raise _unavailable()
        with connect() as conn:
            raw = _source(conn, session_id, message_id, owner, workspace)
        source_bytes = _surface(raw, session_id, typ, instans)
        key = get_user_key(owner)
        digest = hmac.new(key, source_bytes, hashlib.sha256).hexdigest()
        # A separate connection is intentional: the existing authorization
        # helpers open pooled connections, which reset transactions on reuse.
        # BEGIN IMMEDIATE prevents DB revocation or source changes until commit.
        with _make_connection(ClosingConnection) as conn:
            conn.execute("BEGIN IMMEDIATE")
            flag = conn.execute(
                "SELECT value_json FROM runtime_state_kv WHERE key=?",
                ("flade_revision_scope_pilot",),
            ).fetchone()
            if not flag or json.loads(flag[0]) is not True:
                raise _unavailable()
            if not require_source(session_id, message_id, workspace, owner):
                raise _unavailable()
            if _source(conn, session_id, message_id, owner, workspace) != raw:
                raise _unavailable()
            _schema(conn)
            yield conn, digest, key
    except (HTTPException, fr.RevisionFejl):
        raise
    except Exception:
        logger.warning("Scoped revision transaction unavailable")
        raise _unavailable() from None


def _history(conn, scope, digest, key, typ):
    from core.services.encryption import decrypt

    rows = conn.execute(
        """SELECT revision, source_hash, payload FROM flade_scoped_revisions
        WHERE owner=? AND workspace=? AND session_id=? AND message_id=? AND flade_id=?
        ORDER BY revision DESC""",
        scope,
    ).fetchall()
    result = []
    for row in rows:
        if row["source_hash"] != digest:
            raise _unavailable()
        data = json.loads(decrypt(row["payload"], key).decode("utf-8"))
        revision = fr.FladeRevision.fra_json(scope[-1], typ, data)
        if (
            revision.revision != row["revision"]
            or (
                revision.owner,
                revision.workspace,
                revision.session_id,
                revision.besked_id,
            )
            != scope[:4]
        ):
            raise _unavailable()
        result.append(revision)
    return result


def read(typ, flade_id, *, owner, workspace, session_id, message_id, instans):
    scope = (owner, workspace, session_id, message_id, flade_id)
    with _authorized(owner, workspace, session_id, message_id, typ, instans) as (
        conn,
        digest,
        key,
    ):
        return _history(conn, scope, digest, key, typ)


def save(
    typ,
    flade_id,
    state,
    *,
    owner,
    workspace,
    session_id,
    message_id,
    instans,
    expected_base_revision,
    spec,
):
    from core.services.encryption import encrypt

    state = fr._valider_state(state)
    spec = fr._valider_spec(spec)
    scope = (owner, workspace, session_id, message_id, flade_id)
    with _authorized(owner, workspace, session_id, message_id, typ, instans) as (
        conn,
        digest,
        key,
    ):
        history = _history(conn, scope, digest, key, typ)
        latest = history[0].revision if history else 0
        if expected_base_revision is not None and expected_base_revision != latest:
            raise fr.RevisionKonflikt(
                f"revision {expected_base_revision} er ikke nyeste grundlag: {latest}"
            )
        revision = fr.FladeRevision(
            flade_id=flade_id,
            typ=typ,
            revision=latest + 1,
            state=state,
            owner=owner,
            workspace=workspace,
            mandate="desk",
            foraelder=latest or None,
            created_at=datetime.now(timezone.utc).isoformat(),
            session_id=session_id,
            besked_id=message_id,
            spec=spec,
        )
        payload = encrypt(
            json.dumps(revision.til_json(), ensure_ascii=False).encode("utf-8"), key
        )
        conn.execute(
            "INSERT INTO flade_scoped_revisions VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (*scope, digest, revision.revision, payload),
        )
        conn.execute(
            """DELETE FROM flade_scoped_revisions WHERE owner=? AND workspace=?
            AND session_id=? AND message_id=? AND flade_id=? AND revision<=?""",
            (*scope, revision.revision - fr._MAX_REVISIONER_PR_FLADE),
        )
        return revision
