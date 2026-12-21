"""Regressionstests for recurring-inbox-adapteren og låse-timeouten (21/12-2026).

To fejl målt i drift efter unified-inbox rev3:
1. `recurring_tasks._fire_due` kaldte `anmod_om_vaekning` uden
   `source_kind`/`source_id`/`occurrence_id` → `unknown_source` → hver
   recurring-vækning blev parkeret som `unassigned` og kunne aldrig vække.
2. `record_activation` og `reconcile_expired_runs` fik «database is locked»
   fordi `busy_timeout` var 5 s og skrivetransaktioner i runtime kan holde
   låsen længere i bursts.
"""
from __future__ import annotations

import sqlite3

import pytest


def test_recurring_er_et_source_domaene():
    from core.services import inbox_binding as binding

    assert "recurring" in binding.SOURCE_DOMAINS
    assert {"chat", "code", "system"} <= set(binding.SOURCE_DOMAINS["recurring"])


def test_builtins_peger_paa_recurring_adapteren():
    from core.services import inbox_source_adapters as adapters

    assert "recurring" in adapters.BUILTINS
    assert adapters.resolver("recurring") is not None
    assert adapters.adapter("recurring") is not None


def test_busy_timeout_er_20_sekunder(isolated_runtime):
    from core.runtime import db_core

    conn = db_core.connect()
    assert conn.execute("PRAGMA busy_timeout").fetchone()[0] >= 20000


def test_resolve_authority_ukendt_task_er_none(isolated_runtime):
    from core.services import recurring_inbox_adapter as adapter

    assert adapter.resolve_authority("rec-findes-ikke", "2026-12-21T00:00:00+00:00") is None


def test_record_activation_skriver_og_laeser(isolated_runtime):
    from core.runtime import db_routine_activation as activation

    activation.record_activation(
        "run-test-1", state="waiting_session", reason_code="test",
    )
    got = activation.get_activation("run-test-1")
    assert got is not None
    assert got["state"] == "waiting_session"
