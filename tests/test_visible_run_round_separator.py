from core.services.visible_run_round_separator import round_separator_event


def test_separator_does_not_claim_the_next_text_block_identity():
    assert round_separator_event("run-1") == {
        "type": "delta", "run_id": "run-1", "delta": "\n\n", "round_separator": True,
    }
