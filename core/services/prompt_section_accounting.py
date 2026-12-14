"""Opt-in accounting of existing section decisions; never selects content."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field

from core.services.prompt_capture_store import digest, grant, write_record


@dataclass
class Accounting:
    events: list = field(default_factory=list)
    overflow: int = 0


_active: ContextVar[Accounting | None] = ContextVar('prompt_section_accounting', default=None)


def note(name: str, stage: str, outcome: str, content=None, *, reason: str = '') -> None:
    try:
        account = _active.get()
        if account is None:
            return
        if len(account.events) >= 4096:
            account.overflow += 1
            return
        text = content if isinstance(content, str) else None
        account.events.append({'name': name, 'stage': stage, 'outcome': outcome, 'reason': reason,
                               'chars': len(text) if text is not None else None,
                               'sha256': digest(text.encode()) if text is not None else None})
    except Exception:  # Optional diagnostics must not interrupt inference or expose raw data.
        pass


@contextmanager
def collect():
    from core.services.run_autonomy_context import current_run_id
    account = Accounting() if grant(current_run_id()) else None
    token = _active.set(account)
    try:
        yield account
    finally:
        _active.reset(token)


def final_parts(parts: list[str]) -> None:
    if _active.get() is not None:
        for i, text in enumerate(parts):
            note(str(i), 'assembly-output', 'included' if text else 'empty', text)


def snapshot(account: Accounting | None) -> dict | None:
    if account is None:
        return None
    return {'events': list(account.events), 'overflow': account.overflow,
            'coverage': 'observed decisions and final assembly parts; unexecuted branches are not inferred'}


def persist(assembly, *, cache_hit: bool, provider: str, model: str, session_id: str | None) -> None:
    try:
        from core.services.run_autonomy_context import current_run_id
        from core.tools.tool_scoping import current_tool_scope
        rid = current_run_id()
        if grant(rid) is None:
            return
        write_record(rid, 'assembly', {
            'provider': provider, 'model': model, 'session_id': session_id,
            'scope': current_tool_scope(), 'cache_hit': cache_hit,
            'accounting': getattr(assembly, 'section_audit', None),
            'accounting_available': getattr(assembly, 'section_audit', None) is not None,
            'text': assembly.text, 'text_sha256': digest(assembly.text.encode()),
            'attention_trace': assembly.attention_trace,
            'excluded_files': assembly.excluded_files,
        })
    except Exception:  # Optional diagnostics must not interrupt inference or expose raw data.
        pass
