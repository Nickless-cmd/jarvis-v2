"""Kvitteringer på tværs af rigtige processer: API-opstart, rollback og genstart.

Hver "server" er en ny Python-proces mod samme SQLite-fil. Rollback-versionen
er den faktiske kode fra 1267d3f8a, hentet ud af git.
"""
from __future__ import annotations

import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
OLD_COMMIT = '1267d3f8a'  # pragma: allowlist secret (git-commit)
DESTRUCTIVE = '''CREATE TRIGGER flade_action_receipts_session_delete
    AFTER DELETE ON chat_sessions BEGIN
        DELETE FROM flade_action_receipts WHERE conversation = OLD.session_id;
    END'''


@pytest.fixture(scope='module')
def old_tree(tmp_path_factory):
    target = tmp_path_factory.mktemp('rollback-code')
    archive = subprocess.run(['git', 'archive', OLD_COMMIT, 'core', 'apps/api'],
                             cwd=REPO, check=True, capture_output=True).stdout
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(target, filter='data')
    return target


@pytest.fixture
def server(tmp_path):
    """``run(tree, *command)``: en frisk proces med isoleret HOME."""
    home = tmp_path / 'home'
    home.mkdir()
    driver = tmp_path / 'driver.py'
    shutil.copy(REPO / 'tests' / 'flade_kvittering_proces.py', driver)
    env = {key: value for key, value in os.environ.items()
           if key not in {'PYTHONPATH', 'JARVIS_WORKSPACES_DIR'}}
    env.update(HOME=str(home), JARVISX_AUTH_SECRET='synthetic-process-test-key-' * 3,
               JARVIS_ENABLE_RUNTIME_SERVICES='0')

    def run(tree, *command, expect=0):
        done = subprocess.run([sys.executable, str(driver), str(tree), *map(str, command)],
                              cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120)
        assert done.returncode == expect, done.stdout + done.stderr
        return done

    run(REPO, 'seed')
    run.db = home / '.jarvis-v2' / 'state' / 'jarvis.db'
    return run


def press(server, tree, revision=0, behaviour='ok'):
    startup = 'startup' if tree == REPO else 'router'
    out = server(tree, 'press', revision, behaviour, startup).stdout
    return json.loads(out.rsplit('RESULT ', 1)[1])


def sql(server, statement):
    conn = sqlite3.connect(server.db)
    try:
        with conn:
            return conn.execute(statement).fetchall()
    finally:
        conn.close()


RECEIPTS = 'SELECT action_id, outcome FROM flade_action_receipts ORDER BY action_id'


def install_destructive_trigger(server):
    sql(server, 'DROP TRIGGER IF EXISTS flade_action_receipts_session_delete')
    sql(server, DESTRUCTIVE)


@pytest.mark.parametrize('behaviour', ['ok', 'timeout'])
def test_api_startup_keeps_old_receipts_past_an_existing_destructive_trigger(
        server, old_tree, behaviour):
    press(server, old_tree, behaviour=behaviour)
    before = sql(server, RECEIPTS)
    assert before
    install_destructive_trigger(server)

    server(REPO, 'start')  # intet kvitteringskald, kun opstarten
    sql(server, "DELETE FROM chat_sessions WHERE session_id='c1'")

    assert sql(server, RECEIPTS) == before


def test_without_startup_the_destructive_trigger_does_delete(server, old_tree):
    """Kontrol: triggeren i testen ovenfor sletter faktisk, hvis den får lov."""
    press(server, old_tree)
    install_destructive_trigger(server)
    sql(server, "DELETE FROM chat_sessions WHERE session_id='c1'")
    assert sql(server, RECEIPTS) == []


def test_api_startup_fails_closed_when_the_migration_fails(server):
    done = server(REPO, 'start-broken', expect=1)
    assert 'synthetic migration failure' in done.stderr
    assert 'STARTED' not in done.stdout


@pytest.mark.parametrize('first', ['old', 'new'])
def test_delivered_receipt_protects_across_rollback_and_restart(server, old_tree, first):
    writer, reader = (old_tree, REPO) if first == 'old' else (REPO, old_tree)
    done = press(server, writer)
    assert (done['answer']['status'], done['calls']) == ('delivered', 1)
    for tree in (reader, writer):
        again = press(server, tree)
        assert (again['answer']['code'], again['calls']) == ('stale_revision', 0)


@pytest.mark.parametrize('failure', ['timeout', 'die'])
@pytest.mark.parametrize('first', ['old', 'new'])
def test_unknown_outcome_is_never_executable_across_processes(server, old_tree, first, failure):
    writer, reader = (old_tree, REPO) if first == 'old' else (REPO, old_tree)
    if failure == 'die':
        startup = 'startup' if writer == REPO else 'router'
        assert 'EXECUTED' in server(writer, 'press', 0, 'die', startup, expect=9).stdout
    else:
        done = press(server, writer, behaviour='timeout')
        assert (done['answer']['status'], done['calls']) == ('unknown', 1)
    for tree in (reader, writer):
        for revision in (0, 1):
            again = press(server, tree, revision=revision)
            assert again['calls'] == 0
            if revision == 0:
                assert again['answer']['status'] == 'unknown'
            else:
                assert again['answer']['code'] == 'stale_revision'
                assert again['answer']['address']['contentRevision'] == 0
    assert all(outcome is None for _, outcome in sql(server, RECEIPTS))
