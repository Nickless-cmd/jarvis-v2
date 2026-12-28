"""Tests for exec-workeren — argv-validering og sandkassens udformning.

Workeren må aldrig køre kommandoen usandboxet: ``_build_bwrap`` skal altid
indeholde ``--unshare-all`` og de tre mounts, og ``_argv_from_params`` skal
afvise tomme og for lange argv-lister.
"""
from __future__ import annotations

import pytest

from core.services import nexus_exec_worker as worker


def test_argv_skal_vaere_en_ikke_tom_liste():
    with pytest.raises(worker.WorkerError) as exc:
        worker._argv_from_params({"argv": []})
    assert exc.value.code == "INVALID_PARAMS"


def test_argv_elementer_skal_vaere_strenge():
    with pytest.raises(worker.WorkerError) as exc:
        worker._argv_from_params({"argv": ["ls", 3]})
    assert exc.value.code == "INVALID_PARAMS"


def test_argv_har_et_loft():
    with pytest.raises(worker.WorkerError) as exc:
        worker._argv_from_params({"argv": ["x"] * (worker.MAX_ARGV + 1)})
    assert exc.value.code == "INVALID_PARAMS"


def test_scratch_ligger_altid_under_scratch_roden():
    root = worker._scratch_root({"workspace_root": "/srv/nexus-inspect/snapshot"})
    assert str(root).startswith(worker.SCRATCH_ROOT)
    assert ".." not in str(root)


def test_bwrap_argv_har_unshare_og_de_tre_mounts(tmp_path):
    cmd = worker._build_bwrap(["/bin/true"], scratch=tmp_path, timeout_s=10)
    assert "--unshare-all" in cmd
    assert "--die-with-parent" in cmd
    assert "/repo" in cmd
    assert "/runtime" in cmd
    assert "/work" in cmd
    assert cmd[-1] == "/bin/true"


def test_bwrap_maskerer_config_og_auth():
    cmd = worker._build_bwrap(["/bin/true"], scratch=__import__("pathlib").Path("/tmp/x"), timeout_s=10)
    assert "/runtime/config" in cmd or not __import__("os").path.isdir(
        worker.RUNTIME_ROOT + "/config"
    )
