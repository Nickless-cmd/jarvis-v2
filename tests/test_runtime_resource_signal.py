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
