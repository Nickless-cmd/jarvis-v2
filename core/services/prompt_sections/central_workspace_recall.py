"""Prepare the workspace's two search representations on the idle API worker.

Only consume an index already opened by memory_search. No pickle loading,
embedding requests, query, result, chat or prompt is involved in preparation.
The current reader still selects the chunks and performs the complete ranking.
"""
from __future__ import annotations

import logging
import os
import stat
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np

from core.services.prompt_sections import central_memory_source as owner_source

_log = logging.getLogger("uvicorn.error")


@dataclass(frozen=True)
class _Prepared:
    binding: bytes
    version: tuple
    generation: int
    original: np.ndarray | None = field(default=None, repr=False)
    normalized: np.ndarray | None = field(default=None, repr=False)
    lexical: bool = False


_ready: _Prepared | None = None


def _version(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= 192 * 1024**2:
        raise ValueError("not a bounded workspace index")
    from core.services.memory_search import _index_version
    return _index_version(info)


def _enabled():
    return (os.getenv("JARVIS_CENTRAL_WORKSPACE_RECALL", "1") != "0"
            and owner_source._enabled())


def _owner_index():
    from core.identity import users, workspace_bootstrap
    from core.services import memory_search as ms, workspace_crypto
    owner = users.get_owner()
    if not owner or not owner.discord_id or not owner.workspace:
        return None
    name = owner.workspace
    if name in (".", "..") or Path(name).name != name:
        return None
    root = Path(workspace_bootstrap.WORKSPACES_DIR) / name
    path = ms._cache_path(root)
    if root.is_symlink() or path.parent.is_symlink() or workspace_crypto.member_user_id_for_path(path):
        return None
    return path, owner_source._binding(path, owner.discord_id, name)


def prepare() -> bool:
    """Never hold a foreground search or fitting lock while doing heavy work."""
    global _ready
    try:
        from core.services import memory_search as ms
        from core.services.visible_stream_gate import visible_streaming
        if not _enabled():
            _ready = None
            return False
        if visible_streaming():
            return False
        owner = _owner_index()
        if not owner:
            _ready = None
            return False
        path, binding = owner
        key = str(path)
        with ms._INDEX_LOCK:
            mem = ms._MEM_INDEX.get(key)
        if not mem or mem["version"] != _version(path):
            _ready = None
            return False
        version = _version(path)
        data = mem["data"]
        staged = _ready
        if not staged or (staged.binding, staged.version, staged.generation) != (binding, version, id(data)):
            _ready = None
            staged = _Prepared(binding, version, id(data))
        elif staged.lexical:
            return True

        def current():
            if visible_streaming() or _version(path) != version or not _enabled():
                return False
            with ms._INDEX_LOCK:
                return ms._MEM_INDEX.get(key) is mem

        matrix = data.get("embeddings")
        if (staged.normalized is None and type(matrix) is np.ndarray and matrix.ndim == 2
                and matrix.dtype == np.float32 and matrix.flags.c_contiguous
                and matrix.nbytes <= 96 * 1024**2):
            frozen = matrix.copy()
            frozen.setflags(write=False)
            unit = ms._normalized_rows(frozen)
            unit.setflags(write=False)
            if not current():
                return False
            staged = replace(staged, original=frozen, normalized=unit)
            _ready = staged
        if not current():
            return False
        texts = [c.text for c in data["chunks"]]
        if not texts:
            return False
        lexical = ms._fit_tfidf(texts)
        penalties = tuple(i for i, text in enumerate(texts) if ms._candidate_er_primaer(text))
        if not current():
            return False
        # Keep references to the original immutable strings only with their
        # own loaded generation. Replacement evicts them and the vocabulary.
        corpus = tuple(texts)
        with ms._INDEX_LOCK:
            if ms._MEM_INDEX.get(key) is not mem:
                return False
            mem["central_lexical"] = (corpus, lexical)
            mem["central_penalties"] = (corpus, penalties)
        _ready = replace(staged, lexical=True)
        _log.info("central-workspace-recall ready semantic=%d lexical=1", staged.normalized is not None)
        return True
    except Exception as exc:
        _ready = None
        _log.debug("central-workspace-recall skipped (%s)", type(exc).__name__)
        return False


def _match(root):
    ready = _ready
    if not ready:
        return None
    from core.identity import workspace_context as wc
    from core.services import memory_search as ms
    from core.services.prompt_assembly_runtime import visible_prompt_assembly_active
    if not visible_prompt_assembly_active() or wc.current_role() != "owner" or not _enabled():
        return None
    path = ms._cache_path(root)
    if path.parent.is_symlink() or path.parent.parent.is_symlink():
        return None
    if owner_source._binding(path, wc.current_user_id(), wc.current_workspace_name()) != ready.binding:
        return None
    return ready if _version(path) == ready.version else None


def normalized_rows(root, matrix):
    """Check the actual numerical inputs, including in-place changes."""
    try:
        ready = _match(root)
        if (ready and ready.normalized is not None and type(matrix) is np.ndarray
                and matrix.dtype == ready.original.dtype and matrix.flags.c_contiguous
                and np.array_equal(matrix, ready.original)):
            return ready.normalized
    except Exception as exc:
        _log.debug("central-workspace-recall numeric fallback (%s)", type(exc).__name__)
    return None


def penalty_indices(root, rows, chunks):
    """Only reuse marker positions for the verified matrix and exact ordered texts."""
    ready = _ready
    if rows is None or not ready or rows is not ready.normalized:
        return None
    try:
        from core.services import memory_search as ms
        key = str(ms._cache_path(root))
        if not ms._INDEX_LOCK.acquire(blocking=False):
            return None  # Checking the live markers is cheaper than waiting for a reload.
        try:
            mem = ms._MEM_INDEX.get(key)
            if not mem or mem["version"] != ready.version or id(mem["data"]) != ready.generation:
                return None
            prepared = mem.get("central_penalties")
        finally:
            ms._INDEX_LOCK.release()
        if prepared and prepared[0] == tuple(c.text for c in chunks):
            return prepared[1]
    except Exception as exc:
        _log.debug("central-workspace-recall penalty fallback (%s)", type(exc).__name__)
    return None


def lexical_model(root, texts):
    """Use only the exact ordered text corpus. Return no cached hits."""
    try:
        ready = _match(root)
        if ready and ready.lexical:
            from core.services import memory_search as ms
            key = str(ms._cache_path(root))
            with ms._INDEX_LOCK:
                mem = ms._MEM_INDEX.get(key)
                if not mem or mem["version"] != ready.version or id(mem["data"]) != ready.generation:
                    return None
                corpus, model = mem["central_lexical"]
            if corpus == tuple(texts):
                return model
    except Exception as exc:
        _log.debug("central-workspace-recall lexical fallback (%s)", type(exc).__name__)
    return None
