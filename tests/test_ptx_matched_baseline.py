"""The baseline script must separate eras by deploy time, match clock windows, split lanes, and call 'outside noise' only beyond the baseline range."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from scripts.ptx_research.matched_baseline import era_vs_baseline, parse, stats


def _line(ts: str, run: str, rnd: int, k: int, names: str = "['bash']", unit: str = "jarvis-api") -> str:
    return f"{ts} Jarvis {unit}[1]: INFO:     agentic-tools-execute-start run_id={run} round={rnd} tool_count={k} names={names}"


def _rows(day: datetime, k: int, n: int, lane: str = "visible", hour: int = 17):
    return [{"t": day.replace(hour=hour, minute=i % 60), "k": k, "names": ["bash"], "lane": lane, "run": "x", "round": i, "unit": "u"} for i in range(n)]


def test_parse_converts_to_utc_splits_lane_and_skips_garbage():
    rows = parse([_line("2026-12-07T18:00:00+01:00", "visible-abc", 1, 3, "['read_file', 'bash', 'bash']"),
                  _line("2026-12-07T18:00:01+01:00", "autonomous-xyz", 2, 1), "garbage", _line("bad", "visible-q", 1, 1)])
    assert [(r["lane"], r["k"]) for r in rows] == [("visible", 3), ("autonomous", 1)]
    assert rows[0]["t"] == datetime(2026, 12, 7, 17, 0, tzinfo=timezone.utc)


def test_stats_thresholds():
    s = stats([{"k": k, "names": ["bash"], "run": "r"} for k in (1, 1, 2, 4, 6)])
    assert (s["n"], s["mean"], s["ge2"], s["ge4"], s["gt5"]) == (5, 2.8, 0.6, 0.4, 0.2)


def test_era_is_compared_with_the_same_clock_window_on_previous_days_and_flags_only_beyond_the_range():
    d0 = datetime(2026, 12, 7, tzinfo=timezone.utc)
    start, end = d0.replace(hour=16), d0.replace(hour=19)
    rows = _rows(d0, 3, 60)                                              # era: mean 3
    for d in range(1, 8):                                                # baseline days: mean 2 every day (same clock window)
        rows += _rows(d0 - timedelta(days=d), 2, 60)
    rows += _rows(d0 - timedelta(days=1), 9, 60, hour=10)                # outside the clock window: must not leak into the baseline
    r = era_vs_baseline(rows, start, end, "visible")
    assert r["baseline_days"] == 7 and r["mean"]["base_min"] == r["mean"]["base_max"] == 2.0
    assert r["mean"]["era"] == 3.0 and r["mean"]["outside_noise"] is True
    # an era equal to the baseline is NOT outside the noise; the other lane has no rounds at all
    same = _rows(d0, 2, 60) + [row for d in range(1, 8) for row in _rows(d0 - timedelta(days=d), 2, 60)]
    assert era_vs_baseline(same, start, end, "visible")["mean"]["outside_noise"] is False
    assert era_vs_baseline(same, start, end, "autonomous")["era"] == {"n": 0}


def test_days_with_too_few_rounds_do_not_count_as_baseline():
    d0 = datetime(2026, 12, 7, tzinfo=timezone.utc)
    rows = _rows(d0, 3, 60) + _rows(d0 - timedelta(days=1), 2, 5)
    assert era_vs_baseline(rows, d0.replace(hour=16), d0.replace(hour=19), "visible")["baseline_days"] == 0
