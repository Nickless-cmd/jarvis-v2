"""Raw candidate operations. Final scores, access checks and filtering run live."""
from __future__ import annotations

from contextlib import closing
import os
import sqlite3

from core.services.brain_search import recall_timing
from core.services.prompt_sections.central_prompt_recall import collect, reading


def _vector(vec):
    return vec.dtype.str, vec.shape, vec.strides, vec.tobytes()


def workspace_scores(rows, query, compute):
    """Only for the immutable matrix checked against current rows by Centralen."""
    def stamp():
        if rows.flags.writeable:
            return None
        # Pin the frozen object for this assembly so its id cannot be recycled.
        return id(rows), rows, _vector(query)

    return collect("workspace", stamp, lambda: [compute()])[0]


@recall_timing.measured("candidates")
def private_candidates(index, query, *, source_tables, modalities, owner_ids, keep):
    """Only share the numerical search. Authorize and resolve every hit again."""
    def read():
        return index.search(query, source_tables=source_tables, modalities=modalities,
                            owner_ids=owner_ids, keep=keep)

    def stamp():
        if not owner_ids or source_tables != ["private_brain_records"] or not index.lock.acquire(False):
            return None
        try:
            return (index, index.version, index.generation, _vector(query), tuple(source_tables),
                    tuple(modalities or ()), tuple(owner_ids), keep)
        finally:
            index.lock.release()

    return collect("private_brain", stamp, read)


@recall_timing.measured("records")
def live_records(raw, allowed, keep, resolvers):
    """Batch only the stock private resolver, after live authorization, on every call."""
    table = "private_brain_records"
    if not reading() or not allowed.get(table) or any(row[1] != table for row in raw):
        return None
    from core.runtime import db_private_brain
    if resolvers.get(table) is not db_private_brain.get_private_brain_record:
        return None
    ids = [row[2] for row in raw if row[2] in allowed[table]][:keep]
    try:
        return db_private_brain.scoped_private_brain_records(ids)
    except Exception:  # Retry through the original resolver with its ordinary error handling.
        return None


def _files(brain, ids):
    path = brain.index_db_path().resolve(strict=True)
    uri = path.as_uri() + "?mode=ro"
    marks = ",".join("?" for _ in ids)
    with closing(sqlite3.connect(uri, uri=True, timeout=0)) as conn:
        rows = {eid: (name, level) for eid, name, level in conn.execute(
            f"SELECT id, path, visibility FROM brain_index WHERE id IN ({marks})", ids)}
    root = brain._workspace_root().resolve(strict=True)
    files = []
    for eid in ids:
        name, level = rows[eid]
        file = root / name
        if not file.is_relative_to(root) or file.resolve(strict=True) != file or not os.access(file, os.R_OK):
            return None
        info = file.stat()
        files.append((eid, level, file, info.st_dev, info.st_ino, info.st_size,
                      info.st_mtime_ns, info.st_ctime_ns))
    return path, tuple(files)


@recall_timing.measured("entries")
def brain_entries(brain, scored, visibility):
    """Revalidate the ordered live matches. Missing files inhibit publication."""
    if not scored:
        return []
    ids = tuple(eid for _, eid in scored)

    def stamp():
        files = _files(brain, ids)
        return (visibility, files) if files else None

    def read():
        entries = []
        for eid in ids:
            try:
                entries.append(brain.read_entry(eid))
            except Exception:  # As in recall, omit a missing file without fallback data.
                entries.append(None)
        return entries

    return collect("brain", stamp, read)
