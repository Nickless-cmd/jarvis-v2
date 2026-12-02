"""Kvote for Antigravity CLI: ``agy usage`` -> samme preflight som Claude og Codex.

Fixturen er ægte ``agy usage``-output (agy 1.5.22, CT105, 2/12-2026).
"""
from __future__ import annotations

import subprocess

import pytest

USAGE = (
    "Gemini Models\tWeekly Limit Remaining\t99%\t2026-12-09T18:39:51Z\n"
    "Gemini Models\tFive Hour Limit Remaining\t99%\t2026-12-02T23:39:51Z\n"
    "Claude and GPT models\tWeekly Limit Remaining\t100%\t1970-01-01T00:00:00Z\n"
    "Claude and GPT models\tFive Hour Limit Remaining\t100%\t1970-01-01T00:00:00Z\n"
)


def test_agy_usage_is_parsed_as_used_not_remaining_and_epoch_zero_is_unknown():
    from core.services.dispatch_quota_agy import parse_usage

    assert parse_usage(USAGE) == {
        "gemini_weekly_pct": 1.0, "gemini_weekly_resets_at": "2026-12-09T18:39:51Z",
        "gemini_five_hour_pct": 1.0, "gemini_five_hour_resets_at": "2026-12-02T23:39:51Z",
        "claude_gpt_weekly_pct": 0.0, "claude_gpt_weekly_resets_at": "",
        "claude_gpt_five_hour_pct": 0.0, "claude_gpt_five_hour_resets_at": "",
    }


@pytest.mark.parametrize("five_left, week_left, allow, severity", [
    ("99%", "99%", True, "ok"),
    ("8%", "99%", True, "warn"),
    ("0%", "99%", False, "block"),
    ("99%", "0%", False, "block"),
])
def test_agy_preflight_uses_the_same_thresholds_as_claude_and_codex(monkeypatch, five_left, week_left, allow, severity):
    from core.services import dispatch_quota as q

    out = (f"Gemini Models\tWeekly Limit Remaining\t{week_left}\t2026-12-09T18:39:51Z\n"
           f"Gemini Models\tFive Hour Limit Remaining\t{five_left}\t2026-12-02T23:39:51Z\n")
    monkeypatch.setattr("core.services.dispatch_quota_agy.subprocess.run",
                        lambda *a, **k: subprocess.CompletedProcess(a, 0, out, ""))
    monkeypatch.setattr("core.services.dispatch_quota_agy._executable", lambda: "/bin/agy")
    q.reset_cache()
    pre = q.quota_preflight("agy")
    assert (pre["allow"], pre["severity"]) == (allow, severity)
    assert "Antigravitys 5-timers-vindue (Gemini)" in pre["reason"]
    assert "ugentlige vindue" in pre["reason"]


@pytest.mark.parametrize("run, error", [
    (lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "ikke logget ind"), "sluttede med 1: ikke logget ind"),
    (lambda *a, **k: subprocess.CompletedProcess(a, 0, "ukendt format\n", ""), "uventet format"),
])
def test_an_unmeasurable_agy_quota_does_not_block_and_is_never_read_as_zero(monkeypatch, run, error):
    from core.services import dispatch_quota as q

    monkeypatch.setattr("core.services.dispatch_quota_agy.subprocess.run", run)
    monkeypatch.setattr("core.services.dispatch_quota_agy._executable", lambda: "/bin/agy")
    q.reset_cache()
    pre = q.quota_preflight("agy")
    assert (pre["allow"], pre["severity"], pre["pct"]) == (True, "unknown", None)
    assert error in pre["reason"]


def test_agy_advisory_reports_both_windows(monkeypatch):
    from core.services import dispatch_quota as q

    monkeypatch.setattr("core.services.dispatch_quota_agy.subprocess.run",
                        lambda *a, **k: subprocess.CompletedProcess(a, 0, USAGE, ""))
    monkeypatch.setattr("core.services.dispatch_quota_agy._executable", lambda: "/bin/agy")
    q.reset_cache()
    adv = q.quota_advisory("agy")
    assert adv["measured"] is True and adv["backend"] == "agy"
    assert [(w["label"], w["pct"]) for w in adv["windows"]] == [
        ("Antigravitys 5-timers-vindue (Gemini)", 1.0), ("Antigravitys ugentlige vindue (Gemini)", 1.0)]
