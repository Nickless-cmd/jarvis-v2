"""Final outbound request measurements used by the existing prompt_dump facade."""
from __future__ import annotations

import json
import time
from dataclasses import dataclass
from functools import lru_cache

from core.services.prompt_capture_store import digest, encoded, grant, write_record, redact_review


@lru_cache(maxsize=1)
def source_provenance() -> dict:
    """First-capture disk evidence; deliberately not a loaded-code attestation."""
    from core.runtime.config import PROJECT_ROOT
    import subprocess
    names = ('prompt_contract.py', 'prompt_assembly_runtime.py', 'prompt_mode_layout.py',
             'cheap_provider_runtime_streaming.py', 'visible_followup_adapters.py',
             'visible_followup_request.py', 'prompt_request_capture.py',
             'prompt_capture_store.py', 'prompt_section_accounting.py',
             'prompt_future_resolution.py', 'attention_budget.py')
    hashes = {name: digest((PROJECT_ROOT / 'core/services' / name).read_bytes()) for name in names}
    revision = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=PROJECT_ROOT,
                              capture_output=True, text=True, timeout=2, check=True).stdout.strip()
    return {'disk_revision': revision, 'file_hashes': hashes,
            'evidence': 'disk at first capture in this process; not loaded-module attestation'}


@dataclass(frozen=True)
class Capture:
    id: str
    run_id: str
    started: float


def _run_id(explicit: str = '') -> str:
    if explicit:
        return explicit
    from core.services.run_autonomy_context import current_run_id
    return str(current_run_id() or '')


def capture_request(payload: dict, *, provider: str, phase: str, encoding: str,
                    run_id: str = '', round_index: int | None = None,
                    wire_body: bytes | None = None) -> Capture | None:
    """Observe an already-final payload without modifying it or request headers.

    httpx-json uses the installed httpx encoder; urllib-json takes the exact
    bytes supplied to urllib. This is client JSON serialization, not evidence
    of the provider's internal cache-token order or successful dispatch.
    """
    try:
        rid = _run_id(run_id)
        if grant(rid) is None:
            return None
        if encoding == 'httpx-json':
            import httpx
            wire_body = httpx.Request('POST', 'https://capture.invalid', json=payload).content
        elif encoding != 'urllib-json' or wire_body is None:
            return None
        snapshot = json.loads(wire_body)
        from core.services.inference_identity import current_identity
        from core.services.run_autonomy_context import current_round_key, is_autonomous
        from core.tools.tool_scoping import current_tool_scope
        from core.services.provider_adapter import resolve_profile
        model = str(snapshot.get('model', ''))
        profile = resolve_profile(provider, model)
        messages = snapshot.get('messages', [])
        tools = snapshot.get('tools', [])
        components = [{'ordinal': i, 'role': m.get('role', ''),
                       'bytes': len(encoded(m)), 'sha256': digest(encoded(m))}
                      for i, m in enumerate(messages)]
        token = write_record(rid, 'request', {
            'state': 'prepared', 'provider': provider, 'model': model, 'phase': phase,
            'round_index': round_index, 'round_key': current_round_key(),
            'scope': current_tool_scope(), 'autonomous': is_autonomous(),
            'profile_id': profile.id, 'inference_identity': current_identity(),
            'source': source_provenance(),
            'encoding': encoding, 'wire_body_utf8': wire_body.decode('utf-8'),
            'wire_sha256': digest(wire_body), 'wire_bytes': len(wire_body),
            'payload': snapshot, 'redacted_payload_sha256': digest(encoded(redact_review(snapshot))),
            'messages': components, 'tools_sha256': digest(encoded(tools)),
            'tools_bytes': len(encoded(tools)), 'usage': None,
        })
        return Capture(token, rid, time.monotonic()) if token else None
    except Exception:  # Optional diagnostics must not interrupt inference or expose raw data.
        return None


def capture_result(capture: Capture | None, *, usage: dict, observed_model: str = '',
                   first_event_ms: float | None = None, outcome: str = 'completed') -> None:
    """Separate append-only outcome; absent usage/latency stays unknown."""
    if capture is None:
        return
    try:
        write_record(capture.run_id, 'result', {
            'request_capture_id': capture.id, 'outcome': outcome,
            'usage': usage, 'observed_model': observed_model,
            'first_event_ms': first_event_ms,
            'elapsed_ms': round((time.monotonic()-capture.started)*1000, 3),
        })
    except Exception:  # Optional diagnostics must not interrupt inference or expose raw data.
        pass


def compare_wire(a: bytes, b: bytes) -> dict:
    """Exact UTF-8/JSON byte difference, not a provider-token cache prediction."""
    common = next((i for i,(x,y) in enumerate(zip(a,b)) if x != y), min(len(a),len(b)))
    return {'identical': a == b, 'common_prefix_bytes': common,
            'first_differing_byte': None if a == b else common,
            'a_sha256': digest(a), 'b_sha256': digest(b), 'a_bytes': len(a), 'b_bytes': len(b)}
