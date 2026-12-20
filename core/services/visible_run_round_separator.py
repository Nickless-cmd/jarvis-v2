"""Legacy wire separator between visible work rounds.

The separator is not persisted as a content block and must not consume the
identity reserved for the next authoritative text block.
"""


def round_separator_event(run_id: str) -> dict[str, object]:
    return {"type": "delta", "run_id": run_id, "delta": "\n\n", "round_separator": True}
