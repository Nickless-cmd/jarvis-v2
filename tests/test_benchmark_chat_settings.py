from scripts.benchmark_chat_settings import CASES, MODELS, build_messages, run_case


def test_frozen_corpus_and_context_bounds():
    assert len(CASES) == 4
    assert MODELS == ('qwen3:8b', 'qwen3.5:2b')
    for case in CASES:
        short = build_messages(case, False)
        long = build_messages(case, True)
        assert len(long) == 122  # system + 60 synthetic user/assistant pairs + target
        assert len(short) == 2
        assert long[-1]['content'] == case['prompt']
        assert 'denne brugers samtalestil' in long[0]['content']
        assert sum(len(m['content'].encode()) + 16 for m in long) <= 8000


def test_each_generation_is_capped_and_keeps_raw_and_normalized_outputs():
    requests = []
    def send(payload):
        requests.append(payload)
        return {'message': {'content': 'Hej 😀 igen 😃'}, 'prompt_eval_count': 123, 'eval_count': 8, 'done_reason': 'stop'}
    row = run_case(MODELS[0], CASES[0], False, send)
    assert requests[0]['options']['num_predict'] == 512
    assert requests[0]['keep_alive'] == 0
    assert requests[0]['think'] is False
    assert row['raw'] == 'Hej 😀 igen 😃'
    assert row['normalized'] == 'Hej 😀 igen '
    assert row['semantic_review'] == 'pending_independent_review'
    assert row['status'] == 'ok'


def test_timeout_and_input_limit_are_counted_as_failure():
    def timeout(_payload):
        raise TimeoutError('timed out')
    assert run_case(MODELS[0], CASES[0], False, timeout)['status'] == 'failed'
    row = run_case(MODELS[0], CASES[0], False, lambda _p: {'message': {'content': 'Answer'}, 'prompt_eval_count': 8001})
    assert row['status'] == 'input_limit_exceeded'
