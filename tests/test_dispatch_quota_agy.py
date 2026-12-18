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


# ── agy 1.5.29: «disabled» og en manglende nulstillingskolonne ─────────────
# Målt 12/12-2026 på CT105. To ændringer mod 1.5.22: Gemini-familiens
# 5-timers-vindue siger «disabled» i stedet for en procent, og
# Claude/GPT-familien har mistet nulstillingskolonnen. Den gamle parser
# svarede ok=False på det, så hele ruten stod som «uventet format» — og
# preflighten faldt fail-open på en kvote der var 100 % brugt.

USAGE_1529 = (
    "Gemini Models\tWeekly Limit Remaining\t0%\t2026-12-13T00:25:27Z\n"
    "Gemini Models\tFive Hour Limit Remaining\tdisabled\t\n"
    "Claude and GPT models\tWeekly Limit Remaining\t100%\t\n"
    "Claude and GPT models\tFive Hour Limit Remaining\t100%\t\n"
)


def test_disabled_window_is_marked_and_never_read_as_zero_percent_used():
    from core.services.dispatch_quota_agy import parse_usage

    values = parse_usage(USAGE_1529)
    assert values["gemini_weekly_pct"] == 100.0
    assert values["gemini_weekly_resets_at"] == "2026-12-13T00:25:27Z"
    assert values["gemini_five_hour_disabled"] == 1.0
    assert "gemini_five_hour_pct" not in values, "et slået-fra vindue er ikke 0 % brugt"


def test_1529_format_still_produces_a_measurement(monkeypatch):
    from core.services import dispatch_quota_agy as a

    monkeypatch.setattr(a.subprocess, "run",
                        lambda *x, **k: subprocess.CompletedProcess(x, 0, USAGE_1529, ""))
    monkeypatch.setattr(a, "_executable", lambda: "/bin/agy")
    reading = a.load_agy_quota()
    assert reading.ok is True, reading.error


def test_exhausted_weekly_window_blocks_even_when_five_hour_is_disabled(monkeypatch):
    from core.services import dispatch_quota as q

    monkeypatch.setattr("core.services.dispatch_quota_agy.subprocess.run",
                        lambda *x, **k: subprocess.CompletedProcess(x, 0, USAGE_1529, ""))
    monkeypatch.setattr("core.services.dispatch_quota_agy._executable", lambda: "/bin/agy")
    q.reset_cache()
    pre = q.quota_preflight("agy")
    assert (pre["allow"], pre["severity"]) == (False, "block")
    labels = [w["label"] for w in pre["windows"]]
    assert labels == ["Antigravitys ugentlige vindue (Gemini)"], "det slåede-fra vindue må ikke optræde som 0 %"
    assert "5-timers" not in pre["reason"]


# ── To kvotefamilier: en Claude-model maa ikke blokeres af Gemini-vinduet ───
# (18/12-2026) Maalt: Gemini-familiens 5-timers-vindue stod paa 0 % tilbage
# (100 % brugt) mens Claude/GPT-familien var urørt. Preflighten maalte kun
# Gemini — ogsaa for en dispatch med --model claude-sonnet-5-5-high, som
# slet ikke rører Gemini-budgettet. Den blev afvist paa et vindue den ikke
# bruger. Familien skal derfor foelge modellen.

USAGE_TO_FAMILIER = (
    "Gemini Models\tWeekly Limit Remaining\t49%\t2026-12-20T00:25:27Z\n"
    "Gemini Models\tFive Hour Limit Remaining\t0%\t2026-12-18T14:23:04Z\n"
    "Claude and GPT models\tWeekly Limit Remaining\t100%\t\n"
    "Claude and GPT models\tFive Hour Limit Remaining\t100%\t\n"
)


def _mock_usage(monkeypatch, out):
    from core.services import dispatch_quota as q

    monkeypatch.setattr("core.services.dispatch_quota_agy.subprocess.run",
                        lambda *a, **k: subprocess.CompletedProcess(a, 0, out, ""))
    monkeypatch.setattr("core.services.dispatch_quota_agy._executable", lambda: "/bin/agy")
    q.reset_cache()


def test_gemini_model_blocks_when_gemini_window_is_exhausted(monkeypatch):
    from core.services import dispatch_quota as q

    _mock_usage(monkeypatch, USAGE_TO_FAMILIER)
    pre = q.quota_preflight("agy", "gemini-4-neon-high")
    assert (pre["allow"], pre["severity"]) == (False, "block")
    assert "Gemini" in pre["reason"]


def test_claude_model_passes_when_only_gemini_window_is_exhausted(monkeypatch):
    from core.services import dispatch_quota as q

    _mock_usage(monkeypatch, USAGE_TO_FAMILIER)
    pre = q.quota_preflight("agy", "claude-sonnet-5-5-high")
    assert (pre["allow"], pre["severity"]) == (True, "ok")
    assert "Claude/GPT" in pre["reason"]
    assert "Gemini" not in pre["reason"]


def test_no_model_keeps_the_gemini_default(monkeypatch):
    from core.services import dispatch_quota as q

    _mock_usage(monkeypatch, USAGE_TO_FAMILIER)
    pre = q.quota_preflight("agy")
    assert (pre["allow"], pre["severity"]) == (False, "block")
    assert "Gemini" in pre["reason"]


def test_claude_family_exhausted_blocks_a_claude_model(monkeypatch):
    from core.services import dispatch_quota as q

    out = ("Gemini Models\tWeekly Limit Remaining\t99%\t2026-12-20T00:25:27Z\n"
           "Gemini Models\tFive Hour Limit Remaining\t99%\t2026-12-18T14:23:04Z\n"
           "Claude and GPT models\tWeekly Limit Remaining\t0%\t\n"
           "Claude and GPT models\tFive Hour Limit Remaining\t0%\t\n")
    _mock_usage(monkeypatch, out)
    pre = q.quota_preflight("agy", "claude-sonnet-5-5-high")
    assert (pre["allow"], pre["severity"]) == (False, "block")
    assert "Claude/GPT" in pre["reason"]


def test_admission_reason_passes_the_model_to_the_preflight(monkeypatch):
    import core.services.agent_cli_backend as b

    seen: list[tuple] = []
    monkeypatch.setattr(b, "resolve_executable", lambda p: "/bin/agy")
    monkeypatch.setattr("core.services.dispatch_quota.quota_preflight",
                        lambda backend, model="": seen.append((backend, model)) or {"allow": True, "reason": ""})
    assert b.admission_reason("agy-cli", "claude-sonnet-5-5-high") == ""
    assert seen == [("agy", "claude-sonnet-5-5-high")]
