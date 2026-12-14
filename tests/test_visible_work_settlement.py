"""Terminal parent runs must not leave their work projections recovering."""
import pytest
from core.runtime.db import connect
from core.services import visible_runs_outcomes as outcomes


def seed(rid, status='recovering'):
    with connect() as conn:
        conn.execute("INSERT INTO visible_runs(run_id,lane,provider,model,status,started_at,finished_at) VALUES (?,?,?,?,?,?,?)",
                     (rid,'visible','test','test',status,'start','finish'))
        conn.execute("INSERT INTO visible_work_units(work_id,run_id,status,lane,provider,model,finished_at) VALUES (?,?,?,?,?,?,?)",
                     ('work-'+rid,rid,status,'visible','test','test','finish'))
        conn.execute("INSERT INTO visible_work_notes(note_id,work_id,run_id,status,lane,provider,model,created_at,finished_at) VALUES (?,?,?,?,?,?,?,?,?)",
                     ('note-'+rid,'work-'+rid,rid,status,'visible','test','test','start','finish'))


@pytest.mark.parametrize('status,stamp', [('recovering','stamp_visible_run_superseded'), ('running','stamp_visible_run_interrupted')])
def test_terminal_stamp_settles_work_projection(isolated_runtime, status, stamp):
    seed('projection',status)
    assert getattr(outcomes,stamp)('projection',reason='test')
    with connect() as conn:
        row=conn.execute("SELECT status,finished_at FROM visible_work_units WHERE run_id='projection'").fetchone()
        note=conn.execute("SELECT status,finished_at FROM visible_work_notes WHERE run_id='projection'").fetchone()
    assert tuple(row)==('interrupted','finish')
    assert tuple(note)==('interrupted','finish')


def test_historical_repair_preserves_live_and_terminal_rows_and_timestamps(isolated_runtime):
    from core.services.visible_work_settlement import settle_terminal_work
    for rid in ('old', 'live', 'done', 'other'):
        seed(rid)
    with connect() as conn:
        conn.execute("UPDATE visible_runs SET status='interrupted' WHERE run_id IN ('old','done','other')")
        conn.execute("UPDATE visible_work_units SET status='completed' WHERE run_id='done'")
        first = settle_terminal_work(conn, run_id='old')
        assert first['visible_work_units'] == 1
        assert conn.execute("SELECT status FROM visible_work_units WHERE run_id='other'").fetchone()[0] == 'recovering'
        assert settle_terminal_work(conn)['visible_work_units'] == 1
        assert settle_terminal_work(conn)['visible_work_units'] == 0
        rows = {r['run_id']: (r['status'],r['finished_at']) for r in conn.execute('SELECT * FROM visible_work_units')}
    assert rows == {'old':('interrupted','finish'), 'other':('interrupted','finish'),
                    'live':('recovering','finish'), 'done':('completed','finish')}


def test_outcomes_imports_in_a_fresh_interpreter():
    import subprocess
    import sys
    result = subprocess.run([sys.executable, '-c', 'import core.services.visible_runs_outcomes'],
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
