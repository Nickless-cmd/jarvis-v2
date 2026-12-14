"""Accounting is scoped, bounded, and preserves producer behavior."""
from concurrent.futures import Future
import time

import pytest
from core.services import prompt_section_accounting as audit
from core.services.prompt_future_resolution import resolve_future


def test_scope_reset_nested_and_bounded(monkeypatch):
    monkeypatch.setattr(audit, 'grant', lambda _: {'enabled': True})
    with audit.collect() as outer:
        audit.note('outer', 'producer', 'available', 'æ')
        with audit.collect() as inner:
            audit.note('inner', 'producer', 'empty', '')
        audit.final_parts(['stable', ''])
        assert len(outer.events) == 3
        assert len(inner.events) == 1
        for _ in range(4100):
            audit.note('bounded', 'producer', 'empty')
        assert len(outer.events) == 4096
        assert outer.overflow == 7
    audit.note('outside', 'producer', 'available')
    assert len(outer.events) == 4096
    assert 'unexecuted branches' in audit.snapshot(outer)['coverage']


def test_disabled_has_no_account(monkeypatch):
    monkeypatch.setattr(audit, 'grant', lambda _: None)
    with audit.collect() as account:
        audit.note('unused', 'producer', 'available', 'secret')
        assert account is None



