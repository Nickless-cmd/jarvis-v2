"""Valg af embedder pr. FLADE for de dokument-indekser der selv holder deres vektorer paa disk.

``memory_search`` (workspace-hukommelsen) og ``repo_index`` (kildekoden) gemmer et helt korpus af vektorer i en
pickle, tagget med modellens navn. Hver flade vaelger selv sin embedder med runtime-keyen ``<flade>_embed_provider``
(``openai`` eller tom = den lokale nomic). Skiftet er per flade, for en pickle med 768-dim vektorer kan ikke
sammenlignes med en 1024-dim query — og modelnavnet i pickle'en gør at et skift udloeser en genopbygning i
baggrunden i stedet for en dimensionsfejl.

OpenAI-vektorerne gemmes afkortet til ``DIM`` (1024) og normaliseret: OpenAI's v3-modeller er trænet saa det er
gyldigt (maalt 22/12-2026: score-retention 0,9997), og pickle og matmul bliver en tredjedel saa store.
"""
from __future__ import annotations

import logging
from typing import Callable

import numpy as np

logger = logging.getLogger(__name__)

DIM = 1024
OPENAI_TAG = f"openai/text-embedding-3-large/v1@{DIM}"


def provider(surface: str) -> str:
    try:
        from core.runtime.secrets import read_runtime_key
        return str(read_runtime_key(f"{surface}_embed_provider") or "").strip().lower()
    except Exception:  # ingen runtime.json/nøgle: den lokale embedder, som foer
        logger.debug("embed_surface: kunne ikke laese %s_embed_provider", surface, exc_info=True)
        return ""


def is_openai(surface: str) -> bool:
    return provider(surface) == "openai"


def model_tag(surface: str, local_tag: str) -> str:
    """Navnet pickle'en tagges med — og sammenlignes mod, saa en model skiftet udloeser en genopbygning."""
    return OPENAI_TAG if is_openai(surface) else local_tag


def _shrink(m: np.ndarray) -> np.ndarray:
    m = np.asarray(m, np.float32)[..., :DIM]
    return m / np.maximum(np.linalg.norm(m, axis=-1, keepdims=True), 1e-10)


def embed_corpus(
    surface: str, texts: list[str], local_embed: Callable[[list[str]], "np.ndarray | None"],
) -> np.ndarray | None:
    """(N, D)-matrix, eller ``None`` hvis NOGEN tekst fejlede — kalderne skriver aldrig en cache med huller."""
    if not is_openai(surface):
        return local_embed(texts)
    if not texts:
        return None
    from core.services.brain_embeddings import _openai_embed_texts

    vecs = _openai_embed_texts(list(texts))
    if len(vecs) != len(texts) or any(not v.any() for v in vecs):
        logger.warning("embed_surface[%s]: OpenAI-embed fejlede for mindst én af %d tekster", surface, len(texts))
        return None
    return _shrink(np.stack(vecs))


def embed_query(
    surface: str, text: str, local_embed: Callable[[str], "np.ndarray | None"],
) -> np.ndarray | None:
    if not is_openai(surface):
        return local_embed(text)
    from core.services.brain_embeddings import _openai_embed_cached

    v = _openai_embed_cached([text])[0]
    return _shrink(v) if v.any() else None
