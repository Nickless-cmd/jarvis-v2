"""Reviewer tests can write scratch files while the reviewed tree stays protected."""
import tomllib

import pytest

from core.services import agent_cli_backend as backend


@pytest.mark.parametrize('resume_id', ['', 'session-id'])
def test_reviewer_command_uses_isolated_permissions(tmp_path, resume_id):
    scratch = tmp_path / 'scratch'
    scratch.mkdir()
    root = tmp_path / 'builder'
    root.mkdir()
    cmd = backend._command(
        'codex-cli', 'codex', 'default', str(root), 'review',
        policy='read-only-runtime', output_path=str(tmp_path / 'output'),
        resume_id=resume_id, reviewer_temp=str(scratch),
    )
    overrides = {}
    for i, arg in enumerate(cmd):
        if arg == '-c':
            key, value = cmd[i + 1].split('=', 1)
            overrides[key] = tomllib.loads('v = ' + value)['v']
    assert '--sandbox' not in cmd
    assert 'sandbox_mode' not in overrides
    profile = overrides['default_permissions']
    assert overrides[f'permissions.{profile}.filesystem'] == {'/': 'read', str(scratch): 'write'}
    assert overrides[f'permissions.{profile}.network.enabled'] is False
    for key in ('TMPDIR', 'TEMP', 'TMP'):
        assert overrides[f'shell_environment_policy.set.{key}'] == str(scratch)
    assert overrides['shell_environment_policy.set.PYTHONDONTWRITEBYTECODE'] == '1'
    assert 'no:cacheprovider' in overrides['shell_environment_policy.set.PYTEST_ADDOPTS']


def test_reviewer_temp_is_private_and_cleaned_when_spawn_fails(monkeypatch, tmp_path):
    from pathlib import Path
    from core.services import agentic_checkpoints

    monkeypatch.setattr(backend, 'resolve_executable', lambda provider: 'codex')
    monkeypatch.setattr(backend, 'admission_reason', lambda *args: '')
    monkeypatch.setattr(backend, '_assignment', lambda agent_id: {'assignment_id': 'review-a'})
    monkeypatch.setattr(backend, '_validate_cli_lease', lambda assignment_id: None)
    monkeypatch.setattr(backend, '_working_root', lambda *args: (str(tmp_path), False))
    monkeypatch.setattr(backend, '_claude_spawn_env', lambda provider: {})
    monkeypatch.setattr(backend, '_identitet_til_barn', lambda: {})
    monkeypatch.setattr(agentic_checkpoints, 'cli_resume_decision', lambda *args, **kwargs: {'decision': 'fresh'})
    scratch_paths = []

    def fail_spawn(cmd, **kwargs):
        value = next(arg for arg in cmd if arg.startswith('shell_environment_policy.set.TMPDIR='))
        scratch = Path(tomllib.loads('v=' + value.split('=', 1)[1])['v'])
        assert scratch.is_dir()
        assert scratch.stat().st_mode & 0o777 == 0o700
        assert not scratch.is_relative_to(tmp_path)
        scratch_paths.append(scratch)
        raise OSError('spawn failed')

    monkeypatch.setattr(backend.subprocess, 'Popen', fail_spawn)
    for _ in range(2):
        with pytest.raises(OSError, match='spawn failed'):
            backend.run_task_cli(
                agent={'agent_id': 'a', 'role': 'reviewer', 'provider': 'codex-cli',
                       'tool_policy': 'read-only-runtime'},
                prompt='review', run_id='review-run',
            )
        assert not scratch_paths[-1].exists()
    assert scratch_paths[0] != scratch_paths[1]


@pytest.mark.integration
def test_reviewer_profile_runs_pytest_in_native_codex_sandbox(tmp_path):
    import subprocess
    import sys

    executable = backend.resolve_executable('codex-cli')
    if not executable:
        pytest.skip('codex-cli is not installed')
    root = tmp_path / 'builder'
    root.mkdir()
    scratch = tmp_path / 'scratch'
    scratch.mkdir(mode=0o700)
    (root / 'test_green.py').write_text(
        'def test_green(tmp_path):\n'
        '    (tmp_path / "proof").write_text("ok")\n'
    )
    options = backend._codex_reviewer_options(str(scratch))
    result = subprocess.run(
        [executable, 'sandbox', '-C', str(root), *options, '-P', 'jarvis_reviewer',
         '--', sys.executable, '-c',
         'import pathlib, subprocess, sys, tempfile; '
         'assert pathlib.Path(tempfile.gettempdir()) == pathlib.Path(sys.argv[1]); '
         'assert subprocess.run([sys.executable, "-m", "pytest", "-q", "test_green.py"]).returncode == 0; '
         'assert subprocess.run(["touch", "forbidden"]).returncode != 0; '
         'assert subprocess.run(["touch", sys.argv[2]]).returncode != 0',
         str(scratch), str(tmp_path / 'outside')],
        cwd=root, capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert '1 passed' in result.stdout
    assert not (root / 'forbidden').exists()
    assert not (tmp_path / 'outside').exists()
