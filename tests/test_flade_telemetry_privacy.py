"""Render diagnostics must not persist surface content or tool data."""
import asyncio
import json
from datetime import UTC, datetime


def test_client_observation_does_not_store_arbitrary_text(tmp_path, monkeypatch):
    from apps.api.jarvis_api.routes import flade_log

    path = tmp_path / 'flade-log.jsonl'
    monkeypatch.setattr(flade_log, '_LOG_PATH', path)
    monkeypatch.setattr(flade_log, '_dag_cache', None)
    private = 'secret-sentinel-821e'
    snapshot = flade_log.FladeSnapshot(
        udfald='parse-null', run_id=private, besked_id=private,
        blok=private, foer=private, efter=private, kode=private,
        className=private, lang=private, build=private,
    )
    response = asyncio.run(flade_log.flade_log(snapshot))
    assert response.status_code == 202
    text = path.read_text()
    assert private not in text
    assert json.loads(text)['udfald'] == 'parse-null'


def test_server_counter_does_not_store_surface_or_error_text(tmp_path, monkeypatch):
    from core.services import flade_server_taeller as counter

    path = tmp_path / 'flade-server.jsonl'
    monkeypatch.setattr(counter, '_LOG_PATH', path)
    monkeypatch.setattr(counter, '_dag_cache', None)
    private = 'secret-sentinel-821e'
    counter.noter('degraderet', fejl=private, run_id=private, blok=private)
    text = path.read_text()
    assert private not in text
    assert json.loads(text)['udfald'] == 'degraderet'


def test_aggregation_redacts_legacy_errors_and_matches_window(tmp_path, monkeypatch):
    from datetime import UTC, datetime, timedelta
    from core.services import flade_server_taeller as counter

    path = tmp_path / 'old.jsonl'
    now = datetime.now(UTC)
    rows = [
        {'tid': now.isoformat(), 'udfald': 'degraderet', 'fejl': 'secret-legacy-821e'},
        {'tid': (now - timedelta(days=30)).isoformat(), 'udfald': 'repareret', 'fejl': 'old-secret'},
    ]
    path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
    monkeypatch.setattr(counter, '_LOG_PATH', path)
    result = counter.taelling(dage=7)
    assert result['i_alt'] == 1
    assert sum(sum(day.values()) for day in result['pr_dag'].values()) == 1
    assert 'secret' not in json.dumps(result)
    assert result['fejl'] == {'degraderet': 1}


def test_adoption_does_not_store_or_return_arbitrary_content(tmp_path, monkeypatch):
    from core.services import flade_adoption as adoption

    path = tmp_path / 'adoption.jsonl'
    monkeypatch.setattr(adoption, '_LOG_PATH', path)
    monkeypatch.setattr(adoption, '_dag_cache', None)
    private = 'secret-adoption-821e'
    block = '```jarvis-ui\n' + json.dumps({'type': private, private: 'value'}) + '\n```'
    adoption.noter_svar(block, run_id=private)
    adoption.noter_valg(opgave=private, valg=private, bygget=True, flade=private)
    adoption.noter_widget(titel=private)
    assert private not in path.read_text()
    with path.open('a') as f:
        f.write(json.dumps({'tid': datetime.now(UTC).isoformat(),
                            'haendelse': 'svar', 'har_flade': True,
                            'flader': {private: [private]}}) + '\n')
    assert private not in json.dumps(adoption.maal())


def test_adoption_uses_calendar_window(tmp_path, monkeypatch):
    from datetime import UTC, datetime, timedelta
    from core.services import flade_adoption as adoption

    path = tmp_path / 'adoption.jsonl'
    now = datetime.now(UTC)
    path.write_text(''.join(json.dumps({
        'tid': (now - timedelta(days=age)).isoformat(), 'haendelse': 'svar', 'har_flade': True,
    }) + '\n' for age in (0, 30)))
    monkeypatch.setattr(adoption, '_LOG_PATH', path)
    result = adoption.maal(dage=7)
    assert result['svar'] == 1
    assert result['med_flade'] == 1
    assert sum(day['svar'] for day in result['pr_dag'].values()) == 1


def test_aggregates_include_rotated_logs_in_same_window(tmp_path, monkeypatch):
    from datetime import UTC, datetime, timedelta
    from core.services import flade_adoption as adoption, flade_server_taeller as counter

    today = datetime.now(UTC)
    for module, name, kind in ((adoption, 'adoption.jsonl', 'svar'),
                               (counter, 'counter.jsonl', 'degraderet')):
        path = tmp_path / name
        monkeypatch.setattr(module, '_LOG_PATH', path)
        for target, age in ((path, 0), (path.with_suffix('.jsonl.1'), 1)):
            row = {'tid': (today - timedelta(days=age)).isoformat()}
            row.update({'haendelse': kind, 'har_flade': True} if module is adoption
                       else {'udfald': kind, 'fejl': kind})
            target.write_text(json.dumps(row) + '\n')
    assert adoption.maal(dage=7)['svar'] == 2
    assert counter.taelling(dage=7)['i_alt'] == 2


def test_counter_skips_non_object_rows_and_empty_errors(tmp_path, monkeypatch):
    from core.services import flade_server_taeller as counter

    path = tmp_path / 'counter.jsonl'
    monkeypatch.setattr(counter, '_LOG_PATH', path)
    monkeypatch.setattr(counter, '_dag_cache', None)
    path.write_text('null\n[]\n')
    counter.noter('repareret')
    result = counter.taelling()
    assert result['i_alt'] == 1
    assert result['fejl'] == {}


def test_adoption_retains_known_callout_fields(tmp_path, monkeypatch):
    from core.services import flade_adoption as adoption

    path = tmp_path / 'adoption.jsonl'
    monkeypatch.setattr(adoption, '_LOG_PATH', path)
    monkeypatch.setattr(adoption, '_dag_cache', None)
    adoption.noter_svar('```jarvis-ui\n{"type":"callout","body":"hello","tone":"info"}\n```')
    assert adoption.maal()['felter']['callout'] == {'body': 1, 'tone': 1}


def test_guard_incident_does_not_store_diagnostic_text(monkeypatch):
    from core.runtime import db_central_incidents
    from core.services import jarvis_ui_guard

    recorded = []
    monkeypatch.setattr(db_central_incidents, 'record_central_incident',
                        lambda **entry: recorded.append(entry))
    jarvis_ui_guard._registrér(['secret-diagnostic-821e'], run_id='secret-diagnostic-821e')
    assert recorded
    assert 'secret-diagnostic-821e' not in json.dumps(recorded)


def test_aggregates_mark_unreadable_telemetry_as_partial(tmp_path, monkeypatch):
    from pathlib import Path
    from core.services import flade_adoption as adoption, flade_server_taeller as counter

    original_open = Path.open
    def opening(path, *args, **kwargs):
        if path.name in {'adoption.jsonl', 'counter.jsonl'}:
            raise PermissionError('synthetic unavailable')
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(adoption, '_LOG_PATH', tmp_path / 'adoption.jsonl')
    monkeypatch.setattr(counter, '_LOG_PATH', tmp_path / 'counter.jsonl')
    monkeypatch.setattr(Path, 'open', opening)
    assert adoption.maal()['status'] == 'partial'
    assert counter.taelling()['status'] == 'partial'


def test_aggregates_mark_corrupt_rows_as_partial(tmp_path, monkeypatch):
    from core.services import flade_adoption as adoption, flade_server_taeller as counter

    for module, name in ((adoption, 'adoption.jsonl'), (counter, 'counter.jsonl')):
        path = tmp_path / name
        path.write_text('broken json\nnull\n')
        monkeypatch.setattr(module, '_LOG_PATH', path)
    assert adoption.maal()['status'] == 'partial'
    assert counter.taelling()['status'] == 'partial'


def test_adoption_marks_unclassified_dimensions_partial_without_recording_them(tmp_path, monkeypatch):
    from core.services import flade_adoption as adoption

    path = tmp_path / 'adoption.jsonl'
    monkeypatch.setattr(adoption, '_LOG_PATH', path)
    monkeypatch.setattr(adoption, '_dag_cache', None)
    adoption.noter_svar('```jarvis-ui\n{"type":"stats","secret-field":"v"}\n```')
    assert 'secret-field' not in path.read_text()
    assert adoption.maal()['status'] == 'partial'


def test_failed_writes_cannot_be_reported_as_complete(tmp_path, monkeypatch):
    from pathlib import Path
    from core.services import flade_adoption as adoption, flade_server_taeller as counter

    original_open = Path.open
    for module, name in ((adoption, 'adoption.jsonl'), (counter, 'counter.jsonl')):
        path = tmp_path / name
        monkeypatch.setattr(module, '_LOG_PATH', path)
        monkeypatch.setattr(module, '_dag_cache', None)

        def fail_append(target, mode='r', *args, **kwargs):
            if target == path and mode == 'a':
                raise OSError('synthetic write failure')
            return original_open(target, mode, *args, **kwargs)

        with monkeypatch.context() as scoped:
            scoped.setattr(Path, 'open', fail_append)
            if module is adoption:
                adoption.noter_svar('first')
            else:
                counter.noter('degraderet')
        if module is adoption:
            adoption.noter_svar('second')
            result = adoption.maal()
            assert result['svar'] == 1
        else:
            counter.noter('degraderet')
            result = counter.taelling()
            assert result['i_alt'] == 1
        assert result['status'] == 'partial'
        assert result['coverage'] == 'best_effort'


def test_log_validation_does_not_reflect_untrusted_value(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.routes import flade_log

    monkeypatch.setattr(flade_log, '_LOG_PATH', tmp_path / 'flade-log.jsonl')
    monkeypatch.setattr(flade_log, '_dag_cache', None)
    app = FastAPI()
    app.include_router(flade_log.router)
    with TestClient(app) as client:
        response = client.post('/flade-log', json={'udfald': 'PRIVATE-SENTINEL-821e'})
    assert response.status_code == 422
    assert 'PRIVATE-SENTINEL-821e' not in response.text


def test_log_rejects_oversized_unknown_fields_before_json_validation(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.routes import flade_log

    monkeypatch.setattr(flade_log, '_LOG_PATH', tmp_path / 'flade-log.jsonl')
    monkeypatch.setattr(flade_log, '_dag_cache', None)
    app = FastAPI()
    app.include_router(flade_log.router)
    with TestClient(app) as client:
        response = client.post('/flade-log', json={'udfald': 'native', 'unknown': 'x' * 300_000})
    assert response.status_code == 413


def test_log_rejects_chunked_oversize_and_accepts_escaped_legacy_snapshot(tmp_path, monkeypatch):
    import httpx
    from fastapi import FastAPI
    from apps.api.jarvis_api.routes import flade_log

    monkeypatch.setattr(flade_log, '_LOG_PATH', tmp_path / 'flade-log.jsonl')
    monkeypatch.setattr(flade_log, '_dag_cache', None)
    app = FastAPI()
    app.include_router(flade_log.router)

    async def exercise():
        async def oversized():
            yield b'{"udfald":"native","unknown":"'
            for _ in range(300):
                yield b'x' * 1024
            yield b'"}'
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
            denied = await client.post('/flade-log', content=oversized(), headers={'content-type': 'application/json'})
            assert denied.status_code == 413
            assert not (tmp_path / 'flade-log.jsonl').exists()
            # ensure_ascii=True is representative of older JSON encoders:
            # each non-BMP character consumes twelve bytes on the wire.
            body = json.dumps({'udfald': 'native', 'blok': '😀' * 8000})
            accepted = await client.post('/flade-log', content=body, headers={'content-type': 'application/json'})
            assert accepted.status_code == 202
            assert json.loads((tmp_path / 'flade-log.jsonl').read_text())['udfald'] == 'native'

    asyncio.run(exercise())
