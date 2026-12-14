"""A refused lease must not start a child, even for an otherwise valid route."""
import pytest


@pytest.mark.parametrize('state', ['stale', 'different_assignment', 'lost_during_preparation', 'current', 'legacy'])
def test_lease_is_checked_before_child_start(monkeypatch, tmp_path, state):
    from core.services import agent_cli_backend as backend, agentic_checkpoints
    from core.runtime import db_agent_lease

    live = {'assignment_id': 'asg-test', 'token': 7, 'current': True}
    stale = {**live, 'current': False}
    calls = []
    spawned = []

    def current():
        calls.append(True)
        if state == 'legacy':
            return None
        if state == 'different_assignment':
            return {**live, 'assignment_id': 'asg-other'}
        if state == 'stale' or (state == 'lost_during_preparation' and len(calls) > 1):
            return stale
        return live

    class SpawnReached(Exception):
        pass

    def popen(*args, **kwargs):
        spawned.append(True)
        raise SpawnReached

    monkeypatch.setattr(db_agent_lease, 'current_lease', current)
    monkeypatch.setattr(backend, 'resolve_executable', lambda _: '/bin/true')
    monkeypatch.setattr(backend, 'admission_reason', lambda _: '')
    monkeypatch.setattr(backend, '_assignment', lambda _: {'assignment_id': 'asg-test'})
    monkeypatch.setattr(backend, '_working_root', lambda *args: (str(tmp_path), True))
    monkeypatch.setattr(backend, '_command', lambda *args, **kwargs: ['/bin/true'])
    monkeypatch.setattr(backend, '_claude_spawn_env', lambda _: {})
    monkeypatch.setattr(backend, '_codex_git_env', lambda *args, **kwargs: {})
    monkeypatch.setattr(backend, '_identitet_til_barn', lambda: {})
    monkeypatch.setattr(agentic_checkpoints, 'cli_resume_decision', lambda *args, **kwargs: {'decision': 'fresh'})
    monkeypatch.setattr(backend.subprocess, 'Popen', popen)
    # Keep the existing final-message path inside the test directory.
    import tempfile
    original = tempfile.mkstemp
    monkeypatch.setattr(backend.tempfile, 'mkstemp', lambda **kw: original(dir=tmp_path, **kw))
    try:
        backend.run_task_cli(agent={'agent_id': 'agent-test', 'provider': 'claude-cli',
                                    'tool_policy': 'worktree-write'}, prompt='test', run_id='run-test')
    except SpawnReached:
        pass  # Deliberate sentinel stops the allowed control before any real process.
    except backend.CliBackendError as exc:
        assert exc.error_code == 'LEASE_LOST'
        assert exc.error_phase == 'lease'
    assert bool(spawned) == (state in {'current', 'legacy'})
