"""A replaced private state file must not hang the revision service."""
import os
import subprocess
import sys


def test_private_loader_rejects_fifo_without_blocking(tmp_path):
    fifo = tmp_path / "revision.json"
    os.mkfifo(fifo)
    program = """
import sys
from pathlib import Path
from core.runtime import state_store
state_store._path = lambda name: Path(sys.argv[1])
try:
    state_store.load_json_private_strict('revision', {})
except OSError:
    print('rejected')
else:
    raise SystemExit('non-regular file was accepted')
"""
    result = subprocess.run([sys.executable, "-c", program, str(fifo)],
                            capture_output=True, text=True, timeout=3, check=True)
    assert result.stdout.strip() == "rejected"


def test_private_loader_rejects_oversized_regular_file(tmp_path, monkeypatch):
    import pytest
    from core.runtime import state_store

    path = tmp_path / 'revision.json'
    path.write_text('{"payload":"' + 'x' * 100 + '"}')
    monkeypatch.setattr(state_store, '_path', lambda _name: path)
    monkeypatch.setattr(state_store, 'PRIVATE_STATE_MAX_BYTES', 64, raising=False)
    with pytest.raises(OSError):
        state_store.load_json_private_strict('revision', {})


def test_private_loader_reports_excessively_nested_corrupt_file_as_invalid(tmp_path, monkeypatch):
    import pytest
    from core.runtime import state_store

    path = tmp_path / 'revision.json'
    path.write_text('[' * 2000 + '0' + ']' * 2000)
    monkeypatch.setattr(state_store, '_path', lambda _name: path)
    with pytest.raises(ValueError):
        state_store.load_json_private_strict('revision', {})


def test_revision_rejects_growth_past_private_store_limit_without_losing_old_data(tmp_path, monkeypatch):
    import pytest
    from core.runtime import state_store
    from core.services import flade_revision

    monkeypatch.setattr(state_store, '_STATE_DIR', tmp_path)
    monkeypatch.setattr(state_store, 'PRIVATE_STATE_MAX_BYTES', 1024, raising=False)
    args = dict(typ='control', owner='u', workspace='w', mandate='', session_id='s', besked_id='m')
    flade_revision.gem_revision(state={'x': 'first'}, **args)
    path = tmp_path / 'flade_revisioner.json'
    before = path.read_bytes()
    with pytest.raises(flade_revision.RevisionUtilgaengelig):
        flade_revision.gem_revision(state={'x': 'y' * 500}, spec={'title': 'z' * 500}, **args)
    assert path.read_bytes() == before


def test_corrupt_nested_revision_is_not_returned_or_overwritten(tmp_path, monkeypatch):
    import json
    import pytest
    from core.runtime import state_store
    from core.services import flade_revision

    monkeypatch.setattr(state_store, '_STATE_DIR', tmp_path)
    args = dict(typ='control', owner='u', workspace='w', mandate='', session_id='s', besked_id='m')
    revision = flade_revision.gem_revision(state={'x': 'first'}, **args)
    path = tmp_path / 'flade_revisioner.json'
    data = json.loads(path.read_text())
    data[revision.flade_id]['revisioner'][0]['state']['x'] = {'unexpected': 'nested'}
    path.write_text(json.dumps(data))
    before = path.read_bytes()
    with pytest.raises(flade_revision.RevisionUtilgaengelig):
        flade_revision.hent_seneste(revision.flade_id, owner='u', workspace='w')
    with pytest.raises(flade_revision.RevisionUtilgaengelig):
        flade_revision.gem_revision(state={'x': 'next'}, **args)
    assert path.read_bytes() == before
