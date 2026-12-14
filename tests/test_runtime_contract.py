"""Bölge 2 (identitet → Central): runtime_contract pulser egress-frit til Centralen.

KUN present/expected/pending/capability-tællinger + bootstrap-label krydser —
ALDRIG fil-indhold.
"""
from __future__ import annotations

import inspect

import core.identity.runtime_contract as mod


def test_module_imports():
    assert hasattr(mod, "build_runtime_contract_state")
    assert hasattr(mod, "_observe_runtime_contract")


def test_derived_contract_reports_real_paths_and_optional_chronicle(isolated_runtime, tmp_path, monkeypatch):
    (tmp_path / "memory" / "daily").mkdir(parents=True)
    monkeypatch.setattr(mod, "ensure_default_workspace", lambda name="default": tmp_path)
    result = mod.build_runtime_contract_state()
    files = {item["name"]: item for item in result["files"]["derived"]}
    assert set(files) == {"memory/daily/", "memory/curated/", "CHRONICLE.md"}
    assert files["CHRONICLE.md"]["optional"] is True
    assert all(item["present"] or item["optional"] for name, item in files.items()
               if name != "memory/curated/")
    assert result["summary"]["derived_present"] == 1
    assert result["summary"]["derived_expected"] == 2
    (tmp_path / "memory" / "curated").mkdir()
    (tmp_path / "CHRONICLE.md").write_text("chronicle", encoding="utf-8")
    result = mod.build_runtime_contract_state()
    assert result["summary"]["derived_present"] == result["summary"]["derived_expected"] == 2
    assert all(item["present"] or item["optional"] for item in result["files"]["derived"])


def test_uses_record_private_egress_free():
    src = inspect.getsource(mod)
    assert "record_private" in src
    assert "central().observe" not in src
    assert "event_bus" not in src
    assert "_emit(" not in src


def test_observe_is_self_safe(monkeypatch):
    # Selv hvis record_private kaster, må observe-helperen aldrig kaste videre.
    import core.services.central_private_observe as cpo

    def _boom(*a, **k):
        raise RuntimeError("central down")

    monkeypatch.setattr(cpo, "record_private", _boom)
    # Skal returnere None uden at kaste.
    assert mod._observe_runtime_contract(
        canonical_present=4,
        canonical_expected=8,
        pending_write_count=0,
        capabilities_available=3,
        capabilities_gated=1,
        bootstrap_status="retired",
    ) is None
