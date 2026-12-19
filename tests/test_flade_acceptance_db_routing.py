"""The probe's independent DB consumers must share its throwaway database."""

import sqlite3
import os
import subprocess
import sys

from scripts import run_flade_acceptance as probe


def test_direct_state_path_and_launcher_path_share_the_same_database(tmp_path):
    home = tmp_path / "home"
    database = tmp_path / "db" / "jarvis.db"
    probe._bind_isolated_db(home, database, tmp_path)
    with sqlite3.connect(database) as conn:
        conn.execute("CREATE TABLE events (id INTEGER)")
        conn.execute("INSERT INTO events VALUES (17)")
    with sqlite3.connect(home / ".jarvis-v2" / "state" / "jarvis.db") as conn:
        assert conn.execute("SELECT id FROM events").fetchone() == (17,)
    code = """
from core.services import theory_of_mind, session_inbox
for service in (theory_of_mind, session_inbox):
    with service._connect() as conn:
        assert conn.execute('SELECT id FROM events').fetchone()[0] == 17
"""
    subprocess.run(
        [sys.executable, "-c", code],
        env={"HOME": str(home), "PATH": os.environ.get("PATH", "")},
        check=True,
        timeout=30,
    )


def test_database_outside_probe_directory_is_refused(tmp_path):
    import pytest

    with pytest.raises(ValueError):
        probe._bind_isolated_db(tmp_path / "home", tmp_path.parent / "foreign.db", tmp_path)
