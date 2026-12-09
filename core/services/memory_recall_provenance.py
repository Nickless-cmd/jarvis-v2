"""Compact source identity for already-authorized same-turn recall results."""


def source_label(item: dict) -> str:
    """Preserve available lineage without inventing timestamps or authorship."""
    def bounded(value, limit):
        return ' '.join(str(value or '').split())[:limit]
    parts = [bounded(item.get('source') or 'memory', 24)]
    if item.get('ref'):
        parts.append('ref=' + bounded(item['ref'], 80))
    if item.get('source_at'):
        parts.append('at=' + bounded(item['source_at'], 32))
    if item.get('source_role'):
        parts.append('author=' + bounded(item['source_role'], 16))
    return '; '.join(parts)
