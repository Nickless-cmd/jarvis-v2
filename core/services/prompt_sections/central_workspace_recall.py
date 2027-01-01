"""Hand off workspace vectors at publication and fit lexical search while idle.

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


def _numeric(matrix):
    if (type(matrix) is not np.ndarray or matrix.ndim != 2 or matrix.dtype != np.float32
            or not matrix.flags.c_contiguous or matrix.nbytes > 96 * 1024**2):
        return None
    from core.services import memory_search as ms
    frozen = matrix.copy()
    frozen.setflags(write=False)
    unit = ms._normalized_rows(frozen)
    unit.setflags(write=False)
    return frozen, unit


def _markers(chunks):
    from core.services import memory_search as ms
    corpus = tuple(c.text for c in chunks)
    return corpus, tuple(i for i, text in enumerate(corpus) if ms._candidate_er_primaer(text))


def replace_index(tmp, path, fh, data):
    """Prepare before renaming. Only the API writing the owner's file may publish."""
    global _ready
    from core.services import memory_search as ms

    staged = None
    try:
        owner = _owner_index() if _enabled() else None
        if owner and owner[0] == path:
            numeric = _numeric(data.get("embeddings"))
            if numeric:
                markers = _markers(data["chunks"])
                if _enabled() and _owner_index() == owner:
                    staged = _Prepared(owner[1], (), id(data), *numeric)
    except Exception as exc:
        _log.debug("workspace staging skipped (%s)", type(exc).__name__)
    if staged is None:
        os.replace(tmp, path)
        return
    # Keep the new inode open across the rename. Another writer's file must
    # never acquire these in-memory rows, even with an identical mtime.
    with ms._INDEX_LOCK:
        os.replace(tmp, path)
        try:
            version = _version(path)
            if version != ms._index_version(os.fstat(fh.fileno())):
                return
            ms._MEM_INDEX[str(path)] = {
                "data": data, "version": version, "central_penalties": markers,
            }
            _ready = replace(staged, version=version)
        except Exception as exc:
            _log.debug("workspace publication skipped (%s)", type(exc).__name__)
            return
    _log.info("central-workspace-recall switch origin=writer semantic=1")


def _adopt(root, matrix):
    """Use the first bound search's normalisation when another process wrote the file."""
    global _ready
    from core.identity import workspace_context as wc
    from core.services import memory_search as ms
    from core.services.prompt_assembly_runtime import visible_prompt_assembly_active
    from core.services.prompt_sections.central_prompt_recall import verified_read_binding

    if (not visible_prompt_assembly_active() or wc.current_role() != "owner"
            or not _enabled() or not verified_read_binding(index=True)):
        return None
    path = ms._cache_path(root)
    binding = owner_source._binding(path, wc.current_user_id(), wc.current_workspace_name())
    if _owner_index() != (path, binding):
        return None
    version = _version(path)
    with ms._INDEX_LOCK:
        mem = ms._MEM_INDEX.get(str(path))
        if (not mem or mem["version"] != version
                or mem["data"].get("embeddings") is not matrix):
            return None
    numeric = _numeric(matrix)
    if not numeric or not np.array_equal(matrix, numeric[0]):
        return None
    if not _enabled() or not verified_read_binding(index=True) or _owner_index() != (path, binding):
        return None
    with ms._INDEX_LOCK:
        if ms._MEM_INDEX.get(str(path)) is not mem or version != _version(path):
            return None
        if _ready and (_ready.binding, _ready.version, _ready.generation) == (
                binding, version, id(mem["data"])):
            return _ready  # A concurrent reader or idle preparation won.
        _ready = _Prepared(binding, version, id(mem["data"]), *numeric)
        published = _ready
    _log.info("central-workspace-recall switch origin=reader semantic=1")
    return published


def prepare() -> bool:
    """Never hold a foreground search or fitting lock while doing heavy work."""
    global _ready
    try:
        from core.services import memory_search as ms
        from core.services.visible_stream_gate import visible_streaming
        if visible_streaming():
            return False
        owner = _owner_index() if _enabled() else None
        if not owner:
            return False
        path, binding = owner
        key = str(path)
        with ms._INDEX_LOCK:
            mem = ms._MEM_INDEX.get(key)
            if not mem or mem["version"] != _version(path):
                return False
            version = mem["version"]
            data = mem["data"]
            staged = _ready
        if not staged or (staged.binding, staged.version, staged.generation) != (binding, version, id(data)):
            staged = _Prepared(binding, version, id(data))
        elif staged.lexical:
            return True

        def current():
            return ms._MEM_INDEX.get(key) is mem and _version(path) == version

        if staged.normalized is None:
            numeric = _numeric(data.get("embeddings"))
            if numeric:
                staged = replace(staged, original=numeric[0], normalized=numeric[1])
                if visible_streaming() or not _enabled() or _owner_index() != owner:
                    return False
                with ms._INDEX_LOCK:
                    if not current():
                        return False
                    _ready = staged
        if visible_streaming() or not _enabled():
            return False
        corpus, penalties = _markers(data["chunks"])
        if not corpus:
            return False
        lexical = ms._fit_tfidf(list(corpus))
        if visible_streaming() or not _enabled() or _owner_index() != owner:
            return False
        with ms._INDEX_LOCK:
            if not current():
                return False
            mem["central_lexical"] = (corpus, lexical)
            mem["central_penalties"] = (corpus, penalties)
            _ready = replace(staged, lexical=True)
        _log.info("central-workspace-recall ready semantic=%d lexical=1", staged.normalized is not None)
        return True
    except Exception as exc:
        # A late fit must never evict a newer generation.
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
        ready = _match(root) or _adopt(root, matrix)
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
