"""The extracted request type retains the historical import and pickle path."""
import pickle

from core.services import visible_runs, visible_run_types


def test_visible_run_reexport_and_pickle_path():
    cls = visible_runs.VisibleRun
    assert cls is visible_run_types.VisibleRun
    assert cls.__module__ == 'core.services.visible_runs'
    run = cls(run_id='r', lane='l', provider='p', model='m', user_message='hello')
    encoded = pickle.dumps(run)
    assert b'core.services.visible_runs' in encoded
    assert pickle.loads(encoded) == run


def test_runtime_reexport_remains_monkeypatchable(monkeypatch):
    replacement = type('SyntheticVisibleRun', (), {})
    monkeypatch.setattr(visible_runs, 'VisibleRun', replacement)
    assert visible_runs.start_visible_run.__globals__['VisibleRun'] is replacement
