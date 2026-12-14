"""Tests for koordinering af samtidige repo-aendringer.

Hver test svarer til en fejlform der er MAALT i drift 3/12-2026 — se modullets
docstring. Den baerende egenskab er ikke «leasen findes», men at en LEVENDE
holder afvises og en DOED ikke blokerer.
"""
from __future__ import annotations

import os
import subprocess
from datetime import UTC, datetime, timedelta

import pytest

from core.runtime import state_store
from core.services import repo_change_coordination as rcc


@pytest.fixture()
def lease_fri(monkeypatch, tmp_path):
    """Isolér lease-filen, saa testene ikke rorer den koerende runtime."""
    monkeypatch.setattr(state_store, "_STATE_DIR", tmp_path)
    return tmp_path


# --- lease ---------------------------------------------------------------------------------

def test_acquire_giver_en_lease_og_release_frigiver(lease_fri) -> None:
    lease = rcc.acquire(actor="jarvis", intent="commit", ttl_s=60)
    assert lease["lease_id"].startswith("rcl-")
    assert lease["actor"] == "jarvis"
    assert lease["pid"] == os.getpid()

    assert rcc.status()["held"] is True
    assert rcc.release(lease, actor="jarvis") is True
    assert rcc.status()["held"] is False


def test_en_levende_holder_afvises_med_navn_og_hensigt(lease_fri, monkeypatch) -> None:
    """Modproeven: to samtidige skrivere er praecis det leasen findes for."""
    forste = rcc.acquire(actor="codex", intent="rebase", ttl_s=600)

    # En anden proces ville have en anden pid; her simulerer vi den som levende.
    monkeypatch.setattr(rcc, "_pid_alive", lambda pid: True)

    with pytest.raises(rcc.RepoBusy) as exc:
        rcc.acquire(actor="jarvis", intent="commit")

    besked = str(exc.value)
    assert "codex" in besked
    assert "rebase" in besked
    assert forste["lease_id"] == exc.value.holder["lease_id"]


def test_en_doed_holder_blokerer_ikke(lease_fri, monkeypatch) -> None:
    """En draebt proces maa ikke laase repoet indtil nogen rydder op i hånden.

    Uden dette ville en container-genstart midt i en commit blokere alt arbejde
    i en time — og det er praecis den slags vaern der bliver slaaet fra i hånden.
    """
    doed = rcc.acquire(actor="codex", intent="commit", ttl_s=600)
    monkeypatch.setattr(rcc, "_pid_alive", lambda pid: False)

    ny = rcc.acquire(actor="jarvis", intent="commit")
    assert ny["lease_id"] != doed["lease_id"]
    assert ny["actor"] == "jarvis"


def test_udloebet_lease_overtages(lease_fri) -> None:
    gammel = rcc.acquire(actor="codex", intent="commit", ttl_s=1)
    # Skub udloebet bagud uden at vente
    state = state_store.load_json("repo_change_lease", {})
    state["expires_at"] = (datetime.now(UTC) - timedelta(seconds=5)).isoformat()
    state_store.save_json_strict("repo_change_lease", state)

    ny = rcc.acquire(actor="jarvis", intent="commit")
    assert ny["lease_id"] != gammel["lease_id"]
    assert rcc.status()["stale"] is False


def test_frigivelse_af_en_overtaget_lease_afvises(lease_fri, monkeypatch) -> None:
    """Den farlige variant: den gamle ejer kommer tilbage og frigiver den NYES lease.

    Uden dette tjek ville en langsom aktor kunne aabne doren for den overskrivning
    leasen findes for — og den ville gore det tavst.
    """
    gammel = rcc.acquire(actor="codex", intent="commit", ttl_s=600)
    aegte = rcc._pid_alive
    monkeypatch.setattr(rcc, "_pid_alive", lambda pid: False)
    ny = rcc.acquire(actor="jarvis", intent="commit")
    # Den NYE holders proces lever. Gendan den aegte laesning for vi maaler —
    # ellers svarer ``status`` «efterladt» om en lease der netop blev taget, og
    # testen ville bevise det modsatte af sit navn.
    monkeypatch.setattr(rcc, "_pid_alive", aegte)

    assert rcc.release(gammel, actor="codex") is False
    assert rcc.status()["held"] is True
    assert rcc.status()["holder"]["lease_id"] == ny["lease_id"]


def test_frigivelse_kraever_rigtig_aktor(lease_fri) -> None:
    lease = rcc.acquire(actor="jarvis", intent="commit")
    assert rcc.release(lease, actor="codex") is False
    assert rcc.status()["held"] is True


# --- base-drift ----------------------------------------------------------------------------

def _git(repo, *args):
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True,
                   env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
                        "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"})


@pytest.fixture()
def repo(tmp_path):
    r = tmp_path / "r"
    r.mkdir()
    _git(r, "init", "-q", "-b", "main")
    (r / "a.txt").write_text("1")
    _git(r, "add", "-A")
    _git(r, "commit", "-q", "-m", "first")
    return str(r)


def test_samme_head_er_ikke_drift(repo) -> None:
    head = rcc.head_of(repo)
    report = rcc.check_base_current(repo, base_commit=head)
    assert report["ok"] is True
    assert report["ahead"] == 0
    rcc.assert_base_current(repo, base_commit=head)      # rejser ikke


def test_bagud_geren_giver_antal_commits_og_filer(repo) -> None:
    base = rcc.head_of(repo)
    (os.path.join(repo, "b.txt"))
    with open(os.path.join(repo, "b.txt"), "w") as fh:
        fh.write("2")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "second")

    report = rcc.check_base_current(repo, base_commit=base)
    assert report["ok"] is False
    assert report["ahead"] == 1
    assert "b.txt" in report["files_changed"]

    with pytest.raises(rcc.StaleBase) as exc:
        rcc.assert_base_current(repo, base_commit=base)
    assert exc.value.ahead == 1
    assert exc.value.files_changed == 1


def test_ukendt_repo_rejser_ikke_men_rapporterer(repo) -> None:
    """En sti der ikke er et repo maa ikke give en falsk «alt er fint»."""
    report = rcc.check_base_current("/nonexistent-xyz", base_commit="abc")
    assert report["ok"] is False


# --- fremmed mutation ----------------------------------------------------------------------

def test_fremmed_aendring_opdages(repo) -> None:
    """Det maalte tilfaelde: nogen skriver en fil jeg ikke selv skrev."""
    before = rcc.tree_fingerprint(repo)
    with open(os.path.join(repo, "fremmed.txt"), "w") as fh:
        fh.write("x")

    result = rcc.detect_foreign_mutation(repo, before, mine=["min_fil.txt"])
    assert result["mutated"] is True
    assert "fremmed.txt" in result["foreign_changes"]
    assert "min_fil.txt" not in result["foreign_changes"]


def test_mine_egne_filer_taelles_ikke_som_fremmede(repo) -> None:
    before = rcc.tree_fingerprint(repo)
    with open(os.path.join(repo, "min.txt"), "w") as fh:
        fh.write("x")

    result = rcc.detect_foreign_mutation(repo, before, mine=["min.txt"])
    assert result["foreign_changes"] == []


def test_head_der_flytter_sig_er_en_mutation(repo) -> None:
    before = rcc.tree_fingerprint(repo)
    with open(os.path.join(repo, "c.txt"), "w") as fh:
        fh.write("3")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "tredje")

    result = rcc.detect_foreign_mutation(repo, before)
    assert result["head_moved"] is True
    assert result["mutated"] is True
