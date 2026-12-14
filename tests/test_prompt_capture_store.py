from tests.test_prompt_request_capture import armed, payload, store, capture


def test_failed_pair_write_removes_partial_records(armed, monkeypatch):
    _, root = armed
    original = store._write
    def fail_raw(directory, name, data):
        if name.endswith('.raw.json'):
            raise OSError('fixture full disk')
        original(directory, name, data)
    monkeypatch.setattr(store, '_write', fail_raw)
    assert capture.capture_request(payload(), provider='deepseek', phase='test',
                                   encoding='httpx-json', run_id='audit-a') is None
    assert list(root.iterdir()) == []

