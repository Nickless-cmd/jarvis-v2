"""Curated-index rendering, separated from prompt assembly."""
from __future__ import annotations

import re

_MONTHS = {name: i for i, name in enumerate(
    "januar februar marts april maj juni juli august september oktober november december".split(), 1)}
_ARCHIVE_TITLE = re.compile(
    r"Sansernes Arkiv — (?:dybdesession|dybde-session|natlig dyk) "
    r"\d{1,2}\. \w+ \d{4}(?: \(morgen\)| \(aften\))?"
)
_ARCHIVE_SLUG = re.compile(
    r"sansernes-arkiv-dybdesession-(\d{1,2})-(\w+)-(\d{4})(?:-(?:morgen|aften))?"
)
_ARCHIVE_ISO = re.compile(
    r"Sansernes Arkiv — dybdesession (\d{4}-\d{2}-\d{2})"
)


def _archive_entry(line: str) -> tuple[str, str] | None:
    from datetime import date

    if not line.startswith("- "):
        return None
    title, sep, slug = line[2:].partition(" · ")
    if not sep:
        slug = title
    iso = _ARCHIVE_ISO.fullmatch(title)
    if iso and sep and slug and not any(c.isspace() for c in slug):
        try:
            return date.fromisoformat(iso.group(1)).isoformat(), slug
        except ValueError:  # Invalid dates are unique text, never foldable series entries.
            return None
    match = _ARCHIVE_SLUG.fullmatch(slug)
    if not match or (sep and not _ARCHIVE_TITLE.fullmatch(title)):
        return None
    try:
        day = date(int(match.group(3)), _MONTHS[match.group(2)], int(match.group(1)))
    except (ValueError, KeyError):  # Unknown months/invalid dates retain the original line.
        return None
    return day.isoformat(), slug


def fold_archive_series(index: str) -> str:
    """Fold only exact dated archive titles, retaining unique/annotated topics.

The source INDEX and topic bodies are untouched. A folded line carries a
search query plus the first topic key, so all dates remain discoverable.
Singletons keep their original bytes; matching is deliberately conservative.
"""
    lines = index.splitlines()
    matches = [(i, entry) for i, line in enumerate(lines)
               if (entry := _archive_entry(line)) is not None]
    if len(matches) < 2:
        return index
    dates = sorted(entry[0] for _, entry in matches)
    first, entry = matches[0]
    folded = (
        f'- Sansernes Arkiv — dybdesession — {len(matches)} emner, {dates[0]}–{dates[-1]}; '
        'search_memory("Sansernes Arkiv dybdesession"); første: '
        f'read_memory_topic("{entry[1]}")'
    )
    # Never expand a short series merely to make its line count smaller.
    if len(folded) >= sum(len(lines[i]) + 1 for i, _ in matches) - 1:
        return index
    removed = {i for i, _ in matches}
    return "\n".join(folded if i == first else line
                     for i, line in enumerate(lines) if i == first or i not in removed)

_CURATED_LINE_RE = re.compile(r"^\s*-\s*\[(.+?)\]\(curated/(.+?)\.md\)(?:\s*—\s*(.*))?$")


def _compact_curated_index(raw: str) -> str:
    """Render the stored curated INDEX.md compactly for the prompt (audit #2,
    2026-07-22). The store keeps '- [title](curated/slug.md) — hook' lines; the
    hook is the topic body's first line at write-time, so it's usually broken
    markdown (table headers, '**', mid-sentence) — pure noise in the prompt, and
    the slug is duplicated inside the markdown link. We re-emit '- title · slug'
    (title = the human hint, slug = the read_memory_topic key). ~48% smaller with
    zero topic loss. Lines that don't match the pattern pass through unchanged."""
    out: list[str] = []
    for line in raw.splitlines():
        if not line.strip():
            continue
        m = _CURATED_LINE_RE.match(line)
        if not m:
            out.append(line.rstrip())
            continue
        title = (m.group(1) or "").strip()
        slug = (m.group(2) or "").strip()
        out.append(f"- {title} · {slug}" if title and title != slug else f"- {slug}")
    return "\n".join(out)


