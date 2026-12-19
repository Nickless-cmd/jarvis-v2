from scripts.flade_fold import vurder


def _wire(rounds_before_answer: int):
    return [
        {"type": "content_block_start", "content_block": {
            "type": "tool_use", "round_key": f"run:round:{i}",
        }}
        for i in range(rounds_before_answer)
    ] + [{"type": "content_block_start", "content_block": {
        "type": "text", "code_answer_start": True,
    }}]


def test_fold_acceptance_requires_two_real_rounds_before_answer():
    measurement = {"chat": {"wire": _wire(1)}, "kode": {"wire": _wire(2)}}
    checks = {name: ok for ok, name, _ in vurder(measurement, 0)}
    assert checks["fold[chat]: to arbejdsrunder før autoritativt svar"] is False
    assert checks["fold[kode]: to arbejdsrunder før autoritativt svar"] is True
