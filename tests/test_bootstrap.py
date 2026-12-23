"""bootstrap.ensure_settings_file opretter runtime.json 0600 fra første øjeblik (sikkerhedsspor runtime-config-skriveren)."""
from __future__ import annotations

import os
import stat


def test_bootstrap_opretter_runtime_json_0600(tmp_path, monkeypatch):
    from core.runtime import bootstrap
    sti = tmp_path / "config" / "runtime.json"
    gammel = os.umask(0o000)
    try:
        monkeypatch.setattr(bootstrap, "SETTINGS_FILE", sti)
        bootstrap.ensure_settings_file()
    finally:
        os.umask(gammel)
    assert sti.exists() and stat.S_IMODE(os.stat(sti).st_mode) == 0o600
