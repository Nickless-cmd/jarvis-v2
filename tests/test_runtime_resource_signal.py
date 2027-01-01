from datetime import UTC, datetime

from core.services import runtime_resource_signal as resource


def test_cost_sample_cannot_masquerade_as_remaining_quota(monkeypatch):
    monkeypatch.setattr(resource,'telemetry_summary',lambda: {})
    monkeypatch.setattr(resource,'recent_costs',lambda limit: [{'created_at':'2026-01-01','model':'example','cost_usd':1}])
    surface=resource.build_runtime_resource_signal_surface()
    assert surface['quota_remaining'] is None
    assert surface['window']=={'kind':'latest_cost_rows','limit':40,'rows':1}
    prompt=resource.build_runtime_resource_prompt_section()
    assert 'not complete daily totals' in prompt
    assert 'not measured provider quota or fatigue' in prompt
    assert 'Remaining quota is unknown' in prompt


def test_prompt_reads_a_fresh_sample_without_summing_the_ledger(monkeypatch):
    class FixedClock:
        @staticmethod
        def now(tz):
            assert tz is UTC
            return datetime(2026, 12, 31, 23, 59, tzinfo=UTC)

    calls = []
    rows = []

    def recent(*, limit):
        calls.append(limit)
        return list(rows)

    def unexpected_summary():
        raise AssertionError("The prompt only shows the recent sample")

    monkeypatch.setattr(resource, "datetime", FixedClock)
    monkeypatch.setattr(resource, "recent_costs", recent)
    monkeypatch.setattr(resource, "telemetry_summary", unexpected_summary)
    assert resource.build_runtime_resource_prompt_section() is None
    rows.extend([
        {"created_at": "2026-12-31T23:59:00Z", "model": "example", "provider": "p",
         "lane": "visible", "input_tokens": 40, "output_tokens": 7, "cost_usd": 1.25},
        {"created_at": "2026-12-30T23:59:00Z", "input_tokens": 900, "cost_usd": 10},
    ])
    prompt = resource.build_runtime_resource_prompt_section()
    assert calls == [40, 40]
    assert prompt.splitlines()[-2:] == [
        "- recent entries dated today (UTC): calls=1 | tokens=47 (in=40/out=7) | cost=$1.2500 | pressure=medium",
        "- latest: lane=visible | provider=p | model=example",
    ]


def test_full_surface_still_exposes_lifetime_totals_without_recent_rows(monkeypatch):
    totals = {"cost_rows": 860, "input_tokens": 5400, "output_tokens": 321, "total_cost_usd": 5.43219}
    monkeypatch.setattr(resource, "recent_costs", lambda limit: [])
    monkeypatch.setattr(resource, "telemetry_summary", lambda: totals)
    surface = resource.build_runtime_resource_signal_surface()
    assert surface["active"] is False
    assert surface["lifetime"] == {
        "rows": 860, "input_tokens": 5400, "output_tokens": 321, "total_cost_usd": 5.4322,
    }
