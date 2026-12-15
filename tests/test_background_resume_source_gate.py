import pytest


@pytest.mark.asyncio
@pytest.mark.parametrize('source,projection', [(False, False), (False, True), (True, False), (True, True)])
async def test_background_output_is_not_consumed_or_sent_to_model_under_security_pilot(
    isolated_runtime, monkeypatch, source, projection
):
    from core.runtime import db_core
    from core.services import background_resume
    from core.tools import operator_background

    db_core.set_runtime_state_value('routine_classified_source_pilot', source)
    db_core.set_runtime_state_value('tool_client_projection_pilot', projection)
    shell = {'shell_id': 'shell', 'offset': 5, 'done': False, 'startet': 1}
    monkeypatch.setattr(background_resume, 'tracked', lambda _: [shell])
    monkeypatch.setattr(background_resume, '_load', lambda: {})
    saves = []
    alerts = []
    reads = []
    monkeypatch.setattr(background_resume, '_save', saves.append)
    monkeypatch.setattr(background_resume, '_sig_til_hvis_lang', lambda *args: alerts.append(args))

    async def read_async(**kwargs):
        reads.append(kwargs)
        return {'output': 'PRIVATE_BACKGROUND_SENTINEL', 'running': False, 'offset': 32}

    monkeypatch.setattr(operator_background, 'read_async', read_async)
    result = await background_resume.poll_async('session', 'user')
    if source or projection:
        assert result == ''
        assert reads == [] and saves == [] and alerts == []
        assert shell['offset'] == 5 and not shell['done']
    else:
        assert 'PRIVATE_BACKGROUND_SENTINEL' in result
        assert len(reads) == len(saves) == len(alerts) == 1
