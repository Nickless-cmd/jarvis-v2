from pathlib import Path
import subprocess
import sys

from core.services.flade_log_reader import log_lines


def test_rotation_during_read_keeps_both_current_generations(tmp_path, monkeypatch):
    path = tmp_path / 'telemetry.jsonl'
    previous = path.with_suffix('.jsonl.1')
    previous.write_text('old\n')
    path.write_text('before-rotation\n')
    original_open = Path.open
    rotated = False

    def opening(candidate, *args, **kwargs):
        nonlocal rotated
        if candidate == path and not rotated:
            rotated = True
            subprocess.run([sys.executable, '-c',
                            "import pathlib, sys; p = pathlib.Path(sys.argv[1]); "
                            "p.replace(p.with_suffix('.jsonl.1')); p.write_text('after-rotation\\n')",
                            str(path)], check=True)
        return original_open(candidate, *args, **kwargs)

    monkeypatch.setattr(Path, 'open', opening)
    assert list(log_lines(path)) == ['before-rotation\n', 'after-rotation\n']


def test_missing_or_unreadable_file_does_not_hide_other_file(tmp_path, monkeypatch):
    path = tmp_path / 'telemetry.jsonl'
    previous = path.with_suffix('.jsonl.1')
    previous.write_text('previous\n')
    assert list(log_lines(path)) == ['previous\n']
    path.write_text('current\n')
    original_open = Path.open

    def opening(candidate, *args, **kwargs):
        if candidate == previous:
            raise PermissionError('denied')
        return original_open(candidate, *args, **kwargs)

    monkeypatch.setattr(Path, 'open', opening)
    assert list(log_lines(path)) == ['current\n']


def test_repeated_rotation_reports_partial_read(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from core.services import flade_adoption as adoption

    path = tmp_path / 'telemetry.jsonl'
    path.write_text('{}\n')
    monkeypatch.setattr(adoption, '_LOG_PATH', path)
    original_stat = Path.stat

    def changed(candidate, *args, **kwargs):
        value = original_stat(candidate, *args, **kwargs)
        if candidate == path:
            return SimpleNamespace(st_dev=value.st_dev, st_ino=value.st_ino + 1)
        return value

    monkeypatch.setattr(Path, 'stat', changed)
    assert adoption.maal()['status'] == 'partial'
