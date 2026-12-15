"""Serialize prompt capture with the classified-source pilot switch.

Old workers do not honor this lock. Deployment still requires a worker barrier.
"""
from contextlib import contextmanager, closing
import json


@contextmanager
def allowed():
    """Hold the database writer lock through a capture; unknown means denied."""
    from core.runtime.db_core import connect
    from core.services.routine_classified_provider_scope import private_provider_call
    if private_provider_call.get():
        yield False
        return
    with closing(connect()) as conn:
        conn.execute('BEGIN IMMEDIATE')
        try:
            row = conn.execute(
                "SELECT value_json FROM runtime_state_kv WHERE key='routine_classified_source_pilot'"
            ).fetchone()
            value = json.loads(row[0]) if row else False
            yield value is False
        finally:
            conn.rollback()
