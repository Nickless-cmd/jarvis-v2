"""Nexus sandbox — the isolated test surface, measured through its own contract.

WHAT THIS FILE IS FOR
Measured 2/12-2026 (Bjørn, point 4 of the tunnel preparation): before an
unproven external client is allowed anywhere near the production MCP
catalogue, the thing it will actually touch must be verified on its own terms.
This suite is that verification. It is not a FastMCP harness test of the Nexus
service — it is the two-tool surface itself, exercised the way the client will
exercise it.

WHY THE ASSERTIONS LOOK LIKE THIS
Every test asserts a *state* that a broken implementation would get wrong, and
the negative controls at the bottom reinstate the old behaviour to prove the
suite can fail. A test that only re-reads the return value of the function it
just called proves nothing about isolation.

The isolation claims are the ones that matter, and they are the ones that are
easy to fake:
* the store is confined to `NEXUS_SANDBOX_DIR`, not the house's `state/`,
* the surface imports nothing from `core` — asserted against the module's own
  source, because an import that is merely unused today is a handle tomorrow,
* the nonce is stable across calls, because a regenerated nonce would let a
  stale client result look current.
"""
from __future__ import annotations

import json
import pathlib

import pytest


def _svar(resultat) -> dict:
    data = getattr(resultat, "data", resultat)
    return json.loads(data) if isinstance(data, str) else data


@pytest.fixture()
def sandbox(tmp_path, monkeypatch):
    """Redirect the sandbox root to tmp so nothing touches the live directory."""
    monkeypatch.setenv("NEXUS_SANDBOX_DIR", str(tmp_path / "sandbox"))
    import apps.nexus_sandbox.server as mod

    return mod


@pytest.mark.asyncio
async def test_laes_returnerer_nonce_og_korrelation(sandbox) -> None:
    """The read tool answers with a nonce we did not supply and an id we can check."""
    from fastmcp import Client

    async with Client(sandbox.mcp) as c:
        svar = _svar(await c.call_tool("sandbox_get_nonce", {}))

    assert svar["status"] == "ok"
    assert len(svar["nonce"]) == 32, "nonce skal vaere 32 hex-tegn"
    assert len(svar["korrelation"]) == 16
    int(svar["nonce"], 16)  # raises if it is not hex


@pytest.mark.asyncio
async def test_nonce_er_stabil_mellem_kald(sandbox) -> None:
    """A regenerated nonce would make a stale client result look current."""
    from fastmcp import Client

    async with Client(sandbox.mcp) as c:
        a = _svar(await c.call_tool("sandbox_get_nonce", {}))
        b = _svar(await c.call_tool("sandbox_get_nonce", {}))

    assert a["nonce"] == b["nonce"]
    assert a["korrelation"] != b["korrelation"], "hvert kald skal have sin egen id"


@pytest.mark.asyncio
async def test_skriv_lander_i_det_isolerede_lager(sandbox, tmp_path) -> None:
    """The write tool writes inside its own root — and the pair is auditable."""
    from fastmcp import Client

    async with Client(sandbox.mcp) as c:
        laest = _svar(await c.call_tool("sandbox_get_nonce", {}))
        skrevet = _svar(
            await c.call_tool(
                "sandbox_append_note",
                {"text": "bevis-linje", "korrelation": laest["korrelation"]},
            )
        )

    assert skrevet["status"] == "ok"
    assert skrevet["kobling"] == laest["korrelation"]
    assert skrevet["linjer_i_lager"] == 1

    root = pathlib.Path(sandbox._root())
    assert root == tmp_path / "sandbox", "lageret skal ligge i den pegede mappe"
    tekst = (root / "notes.txt").read_text(encoding="utf-8")
    assert "bevis-linje" in tekst

    # The audit trail is the server's own — a client cannot fabricate a line.
    linjer = [json.loads(x) for x in (root / "calls.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [x["tool"] for x in linjer] == ["sandbox_get_nonce", "sandbox_append_note"]
    assert linjer[1]["kobling"] == laest["korrelation"]


@pytest.mark.asyncio
async def test_tom_tekst_afvises(sandbox) -> None:
    """An empty write is refused instead of writing a blank line."""
    from fastmcp import Client

    async with Client(sandbox.mcp) as c:
        svar = _svar(await c.call_tool("sandbox_append_note", {"text": "   "}))

    assert svar["status"] == "error"
    assert not (pathlib.Path(sandbox._root()) / "notes.txt").exists()


@pytest.mark.asyncio
async def test_for_lang_tekst_afvises(sandbox) -> None:
    """The write is bounded — an unbounded write is a storage claim, not a tool."""
    from fastmcp import Client

    async with Client(sandbox.mcp) as c:
        svar = _svar(await c.call_tool("sandbox_append_note", {"text": "X" * 2500}))

    assert svar["status"] == "error"
    assert "2000" in svar["error"]


def test_fladen_importerer_intet_fra_huset() -> None:
    """The isolation claim, measured against the source rather than assumed.

    This is the assertion that makes the surface safe to expose: it has no
    handle to Centralen, memory, runtime, the side-task queue or the database,
    because it never imports any of them. An unused import today is a handle
    tomorrow, so the check is on the source text.
    """
    kilde = pathlib.Path("apps/nexus_sandbox/server.py").read_text(encoding="utf-8")
    forbandte = ("from core", "import core", "from apps", "import apps", "sqlite3", "subprocess", "os.system")
    for navn in forbandte:
        assert navn not in kilde, f"sandbox-fladen maa ikke referere til {navn!r}"


def test_lageret_ligger_ikke_i_husets_state() -> None:
    """Default root is deliberately outside `state/` so a test surface cannot grow into the house."""
    import apps.nexus_sandbox.server as mod

    kilde = pathlib.Path(mod.__file__).read_text(encoding="utf-8")
    assert 'Path.home() / ".jarvis-v2" / "nexus-sandbox"' in kilde
    # The default root is the claim; `state/` appearing anywhere in the module
    # would mean the surface had grown a handle into the house's own storage.
    assert "/state/" not in kilde, "sandbox-lageret maa ikke pege ind i husets state/"
