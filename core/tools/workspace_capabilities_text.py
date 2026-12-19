"""Bounded text formatting helpers for workspace capability results."""
from pathlib import Path

from core.tools.workspace_capabilities_const import (
    MAX_EXEC_OUTPUT_CHARS, MAX_FILE_OUTPUT_CHARS, MAX_MATCH_EXCERPT_CHARS,
    MAX_SEARCH_MATCHES,
)


def _read_bounded_text(path: Path) -> str:
    text = path.read_text(encoding='utf-8', errors='replace')
    if len(text) <= MAX_FILE_OUTPUT_CHARS:
        return text
    return text[:MAX_FILE_OUTPUT_CHARS - 1].rstrip() + '…'


def _bounded_exec_output(*, stdout: str, stderr: str) -> str:
    parts = []
    normalized_stdout = str(stdout or '').strip()
    normalized_stderr = str(stderr or '').strip()
    if normalized_stdout:
        parts.append(normalized_stdout)
    if normalized_stderr:
        parts.append(f'[stderr]\n{normalized_stderr}')
    joined = '\n'.join(parts).strip() or '[no output]'
    if len(joined) <= MAX_EXEC_OUTPUT_CHARS:
        return joined
    return joined[:MAX_EXEC_OUTPUT_CHARS - 1].rstrip() + '…'


def _bounded_excerpt(text: str, limit: int = MAX_MATCH_EXCERPT_CHARS) -> str:
    normalized = ' '.join((text or '').split())
    if len(normalized) <= limit:
        return normalized
    return normalized[:limit - 1].rstrip() + '…'


def _search_file_matches(path: Path, query: str) -> list[dict[str, object]]:
    results: list[dict[str, object]] = []
    needle = query.casefold()
    for line_number, raw_line in enumerate(path.read_text(encoding='utf-8', errors='replace').splitlines(), start=1):
        if needle not in raw_line.casefold():
            continue
        results.append({'line': line_number, 'excerpt': _bounded_excerpt(raw_line)})
        if len(results) >= MAX_SEARCH_MATCHES:
            break
    return results
