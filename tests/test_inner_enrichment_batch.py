"""Direct contract checks for batching admission."""

from core.memory.inner_enrichment_batch import InnerEnrichmentBatcher


def test_undeclared_partition_never_joins_batch_even_when_enabled():
    calls = []

    def single(system, text, **kwargs):
        calls.append((system, text, kwargs))
        return "single response"

    batcher = InnerEnrichmentBatcher(
        call_llm=single,
        sanitize_for_kind=lambda _kind, text: text or "",
        mode_fn=lambda: "on",
        observe=lambda **_kwargs: None,
        window_seconds=lambda: 60,
        kinds={"inner_note"},
    )
    assert batcher.enrich("inner_note", "system", "private text", partition=" ") == "single response"
    assert len(calls) == 1
    assert calls[0][1] == "private text"
    assert not batcher.queues
