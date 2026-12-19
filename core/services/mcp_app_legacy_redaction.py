"""Remove disabled MCP App descriptors from historical client-facing data.

This does not identify secrets copied into free-form model text, or revoke data
already delivered to an old client. It handles structured MCP blocks only.
"""
from __future__ import annotations

import json
import re
from typing import Any

_FALLBACK = {'type': 'text', 'text': 'MCP App er midlertidigt utilgængelig.'}
_PROFILE = re.compile(r'(?:^|;)\s*profile\s*=\s*["\']?mcp-app(?:["\']?\s*(?:;|$))', re.I)


def is_mcp_profile(mime: object) -> bool:
    return bool(_PROFILE.search(str(mime or '')))


def redact(value: Any) -> Any:
    if isinstance(value, dict):
        mime = str(value.get('mime_type') or value.get('mimeType') or '')
        metadata = value.get('metadata')
        if ('mcp_app' in value or (isinstance(metadata, dict) and 'mcp_app' in metadata)
                or is_mcp_profile(mime)):
            return dict(_FALLBACK)
        result = {}
        for key, item in value.items():
            if key == 'content_json' and isinstance(item, str):
                try:
                    parsed = json.loads(item)
                except ValueError:
                    result[key] = item
                else:
                    result[key] = json.dumps(redact(parsed), ensure_ascii=False)
            else:
                result[key] = redact(item)
        return result
    if isinstance(value, list):
        return [redact(item) for item in value]
    return value


def redact_frame(frame: str) -> str:
    lines = frame.splitlines()
    data = '\n'.join(line[5:].lstrip() for line in lines if line.startswith('data:'))
    try:
        value = json.loads(data)
    except (ValueError, TypeError, RecursionError):
        # Unparseable frames cannot safely carry a structured descriptor.
        if 'mcp_app' in frame.lower() or 'mcp-app' in frame.lower():
            return ''
        return frame
    try:
        safe = redact(value)
    except RecursionError:
        return ''
    if safe == value:
        return frame
    header = [line for line in lines if not line.startswith('data:')]
    return '\n'.join(header + ['data: ' + json.dumps(safe, ensure_ascii=False)]) + '\n\n'

