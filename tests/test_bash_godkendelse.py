"""Sletning i /tmp følger composerens valg — og intet andet destruktivt gør.

Bjørn 4/12-2026: han skulle godkende hver `rm` i /tmp, også på trust. Reglen:
står samtalen på trust (`_runtime_trust_mode`) og er kommandoen ét rent `rm`
med stier strengt under /tmp, kører den. Autonome runs (`_runtime_trust_all`
alene), ask-samtaler og alt uden for /tmp kræver stadig kortet.
"""
from __future__ import annotations

import os
import shutil
import tempfile
from types import SimpleNamespace

import pytest

import core.tools.simple_tools as st
from core.tools.bash_godkendelse import er_ren_tmp_sletning, godkendelsessvar
from core.tools.owner_approval import ejer_godkendt_kald


@pytest.fixture
def tmpmappe():
    d = tempfile.mkdtemp(prefix="bash-godk-", dir="/tmp")
    os.symlink("/etc", os.path.join(d, "link"))
    yield d
    shutil.rmtree(d, ignore_errors=True)


@pytest.mark.parametrize("cmd", [
    "rm {d}/x",
    "rm -rf {d}/x",
    "rm -r -f -- {d}/a {d}/b",
    "/bin/rm -f {d}/x.log",
    "/usr/bin/rm -Rv {d}/x",
    "rm --recursive --force {d}/x",
    "rm {d}/foo*",
    "rm {d}/*.log",
    "rm '{d}/med mellemrum'",
    "rm {d}",
])
def test_ren_tmp_sletning_tillades(tmpmappe, cmd):
    assert er_ren_tmp_sletning(cmd.format(d=tmpmappe)) is True


@pytest.mark.parametrize("cmd", [
    "rm /tmp",
    "rm /tmp/",
    "rm -rf /tmp/*",
    "rm -rf /tmp/?",
    "rm /tmp/../etc/passwd",
    "rm {d}/x /etc/x",
    "rm {d}/x; rm /etc/x",
    "rm {d}/x && ls",
    "rm {d}/x || ls",
    "rm {d}/x | cat",
    "rm {d}/x & ",
    "rm $(echo /etc)",
    "rm $HOME/x",
    "rm `echo /etc`",
    "rm {d}/x > /etc/y",
    "rm {d}/x < /etc/y",
    "rm ~/x",
    "rm {d}/{{a,b}}",
    "rm relativ/sti",
    "rm --no-preserve-root {d}/x",
    "rm -rfx {d}/x",
    "sudo rm {d}/x",
    "find {d} -delete",
    "shred {d}/x",
    "cat {d}/x",
    "rm /tmp/../tmp/../etc/pass*",
    "rm {d}/*/x",
    "rm",
    "rm -rf",
    "rm -- ",
    "rm '{d}/ufuldendt",
    "rm /tmpx/y",
    "rm {d}/x\nrm /etc/x",
    "rm {d}/x\\ y",
    "rm -rf {d}/link",
    "rm -rf {d}/link/",
    "rm -rf {d}/link/foo*",
    "rm -rf {d}/fo*/",
])
def test_alt_andet_afvises(tmpmappe, cmd):
    assert er_ren_tmp_sletning(cmd.format(d=tmpmappe)) is False


_KORT = {"status": "approval_needed", "classification": "destructive"}


def _destruktiv(cmd: str, **args) -> dict | None:
    return godkendelsessvar(SimpleNamespace(classification="destructive"),
                           cmd, {"command": cmd, **args})


@pytest.mark.parametrize("args, cmd, kører", [
    ({"_runtime_trust_mode": True, "_runtime_trust_all": True}, "rm -rf /tmp/x", True),
    ({"_runtime_trust_mode": True}, "rm -rf /tmp/x", True),
    # Autonome runs har kun trust_all: ingen /tmp-undtagelse.
    ({"_runtime_trust_all": True}, "rm -rf /tmp/x", False),
    ({}, "rm -rf /tmp/x", False),
    ({"_runtime_trust_mode": True, "_runtime_trust_all": True}, "rm -rf /etc/x", False),
    ({"_runtime_trust_mode": True}, "rm -rf /tmp/x; rm /etc/x", False),
    ({"_runtime_trust_mode": False}, "rm -rf /tmp/x", False),
])
def test_destruktiv_gate(args, cmd, kører):
    svar = _destruktiv(cmd, **args)
    if kører:
        assert svar is None
    else:
        assert svar == {**_KORT, "command": cmd,
                        "message": f"Destructive command requires explicit approval: {cmd}"}


def test_ejer_godkendelse_koerer_stadig_alt_destruktivt():
    with ejer_godkendt_kald():
        assert _destruktiv("rm -rf /etc/x") is None


def test_approval_klassen_er_uaendret():
    ec = SimpleNamespace(classification="approval")
    assert godkendelsessvar(ec, "touch /x", {"_runtime_trust_mode": True}) == {
        "status": "approval_needed", "classification": "mutation", "command": "touch /x",
        "message": "This command may modify the system. Please confirm: touch /x"}
    assert godkendelsessvar(ec, "touch /x", {"_runtime_trust_all": True}) is None
    assert godkendelsessvar(SimpleNamespace(classification="read"), "ls", {}) is None


# ── Ende-til-ende gennem den rigtige bash ──────────────────────────────────


@pytest.mark.parametrize("args, slettet", [
    ({"_runtime_trust_mode": True, "_runtime_trust_all": True}, True),
    ({"_runtime_trust_all": True}, False),
    ({}, False),
])
def test_rigtig_bash_sletter_kun_paa_composerens_trust(tmpmappe, args, slettet):
    fil = os.path.join(tmpmappe, "skrald.txt")
    open(fil, "w").close()
    svar = st._exec_bash({"command": f"rm -f {fil}", **args})
    if slettet:
        assert (svar["status"], os.path.exists(fil)) == ("ok", False), svar
    else:
        assert (svar["status"], svar["classification"], os.path.exists(fil)) == (
            "approval_needed", "destructive", True), svar
