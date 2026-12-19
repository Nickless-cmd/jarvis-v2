import tempfile
from pathlib import Path

from core.runtime import db_core as _db_core

# App-importen kalder create_app() → init_db() mod db_core.DB_PATH. Uden en
# syntetisk base FØR importen peger DB_PATH på produktionsbasen, og test-værnet
# (JARVIS_TEST_GUARD) afviser den ved collection. DB_PATH peges tilbage efter
# importen, så den autouse-fixture (_guard_prod_db_path) som hidtil peger
# testene mod sessionens shield.
_SYNTHETIC_DB = Path(tempfile.mkdtemp(prefix="jarvis-test-collection-")) / "jarvis.db"
_orig_db_path = _db_core.DB_PATH
_db_core.DB_PATH = _SYNTHETIC_DB
try:
    from apps.api.jarvis_api.app import create_app
finally:
    _db_core.DB_PATH = _orig_db_path



def test_run_stream_routes_exist_once_after_extraction():
    app = create_app()
    paths = [route.path for route in app.routes]
    for expected in (
        "/chat/active-runs",
        "/chat/runs/{run_id}/subscribe",
        "/chat/sessions/{session_id}/live",
        "/chat/sessions/{session_id}/follow",
    ):
        assert paths.count(expected) == 1


def test_old_chat_module_reexports_stream_handlers():
    from apps.api.jarvis_api.routes import chat, chat_run_streams

    assert chat.chat_active_runs is chat_run_streams.chat_active_runs
    assert chat.chat_run_subscribe is chat_run_streams.chat_run_subscribe
    assert chat.chat_session_live is chat_run_streams.chat_session_live
    assert chat.chat_session_follow is chat_run_streams.chat_session_follow
