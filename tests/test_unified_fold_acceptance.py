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


def test_fold_acceptance_rejects_media_inside_work_even_after_manual_open():
    measurement = {"chat": {"timeline": [{"foldet": False, "mediaInWork": 1}]},
                   "kode": {"timeline": [{"foldet": False, "mediaInWork": 0}, {"foldet": True, "mediaInWork": 0}]}}
    checks = {name: ok for ok, name, _ in vurder(measurement, 0)}
    assert checks["fold[chat]: ingen billeder eller videoer i arbejdsrunder"] is False
    assert checks["fold[kode]: ingen billeder eller videoer i arbejdsrunder"] is True


def test_fold_acceptance_rejects_second_automatic_fold():
    measurement = {"chat": {"timeline": [{"foldet": False}, {"foldet": True}, {"foldet": False}, {"foldet": True}]},
                   "kode": {"timeline": [{"foldet": False}, {"foldet": True}, {"foldet": True}]}}
    checks = {name: ok for ok, name, _ in vurder(measurement, 0)}
    assert checks["fold[chat]: præcis én automatisk foldning"] is False
    assert checks["fold[kode]: præcis én automatisk foldning"] is True
