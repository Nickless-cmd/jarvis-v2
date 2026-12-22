"""experience_episodes' embedder følger brain-provideren (2026-12-22).

Chroma-collectionen blev gen-indekseret til OpenAI text-embedding-3-large
(3072-dim) — `_embed_one` må derfor gå gennem `_brain_embed_texts`, ikke den
delte 768-dim nomic-embedder.
"""
from __future__ import annotations

import numpy as np


def test_embed_one_bruger_brain_embedderen(monkeypatch):
    from core.services import experience_episodes as ee

    kaldt: list[list[str]] = []

    def _fake(texts):
        kaldt.append(list(texts))
        return [np.full(3072, 0.5, dtype=np.float32)]

    monkeypatch.setattr("core.services.brain_embeddings._brain_embed_texts", _fake)
    vec = ee._embed_one("intent: test")
    assert kaldt == [["intent: test"]]
    assert len(vec) == 3072
