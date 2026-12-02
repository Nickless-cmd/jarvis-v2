#!/usr/bin/env python3
"""Nexus sandbox — the minimal, isolated MCP surface for the first real client test.

WHY THIS FILE EXISTS
Measured 2/12-2026 (Bjørn, point 4 of the tunnel preparation): connecting an
external client straight to the production MCP catalogue would make the very
first handshake the widest possible exposure — eighteen tools, the central
query surface, memory, runtime and shell, all reachable before anything about
the client had been verified. The first thing an unproven client must be able
to do is call two harmless tools and have the result checked on our side.

So this server is deliberately NOT part of the house. It imports nothing from
`core`. It cannot reach Centralen, memory, runtime, the shell, the side-task
queue or the database, because it has no handle to any of them. What it has is
one directory and two tools.

WHAT IT IS NOT
This is not a second collaboration architecture and it is not a Nexus
transport. It is a proving surface for *the client*: does ChatGPT Plus actually
issue a read call and a write call through the tunnel, and can we verify on the
server side that the calls arrived, in order, with a correlation identity we
issued ourselves? Once that is answered, the permanent connection is Nexus —
same service, same identity contract, same mandates, same object boundaries.

THE TWO TOOLS
* `sandbox_get_nonce` — read. Returns the nonce this surface was seeded with
  plus the correlation id of the call. Harmless by construction: the nonce is
  random and carries no house data.
* `sandbox_append_note` — write. Appends one line to a file inside the sandbox
  directory and nothing else. Bounded in length, and it refuses to write
  anywhere outside its own root.

CORRELATION
Every call mints a correlation id and appends it to `calls.jsonl` in the
sandbox root. That is what makes the test verifiable from OUR side rather than
from the client's own claim: the client cannot fabricate a line in that file,
and we can read it back and match it against what the client reported.

ISOLATION OF THE STORE
`NEXUS_SANDBOX_DIR` selects the root. The default is
`~/.jarvis-v2/nexus-sandbox/`, deliberately NOT under `state/` — a test surface
must not be able to grow into the house's own storage by accident.
"""
from __future__ import annotations

import json
import os
import secrets
from datetime import datetime, timezone
from pathlib import Path

from fastmcp import FastMCP

_MAX_NOTE = 2000
_NONCE_FILE = "nonce.txt"
_NOTES_FILE = "notes.txt"
_CALLS_FILE = "calls.jsonl"


def _root() -> Path:
    """The one directory this surface may touch."""
    raw = os.environ.get("NEXUS_SANDBOX_DIR", "").strip()
    base = Path(raw) if raw else Path.home() / ".jarvis-v2" / "nexus-sandbox"
    base.mkdir(parents=True, exist_ok=True)
    return base


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _nonce(root: Path) -> str:
    """Seed the nonce on first use; never regenerate it behind the caller's back.

    A regenerated nonce would make a stale client result look current, which is
    the opposite of what the test is for.
    """
    sti = root / _NONCE_FILE
    if sti.exists():
        return sti.read_text(encoding="utf-8").strip()
    vaerdi = secrets.token_hex(16)
    sti.write_text(vaerdi + "\n", encoding="utf-8")
    return vaerdi


def _record(root: Path, *, tool: str, korrelation: str, detalje: dict) -> None:
    """Append the call to the audit trail the server owns."""
    linje = json.dumps(
        {"at": _now(), "tool": tool, "korrelation": korrelation, **detalje},
        ensure_ascii=False,
    )
    with (root / _CALLS_FILE).open("a", encoding="utf-8") as fh:
        fh.write(linje + "\n")


mcp = FastMCP("nexus-sandbox")


@mcp.tool
def sandbox_get_nonce() -> str:
    """Read the sandbox nonce and the correlation id of this call.

    Harmless by design: the nonce is random, it is not derived from anything in
    the house, and reading it changes nothing.
    """
    root = _root()
    korrelation = secrets.token_hex(8)
    vaerdi = _nonce(root)
    _record(root, tool="sandbox_get_nonce", korrelation=korrelation, detalje={})
    return json.dumps(
        {
            "status": "ok",
            "nonce": vaerdi,
            "korrelation": korrelation,
            "laest_fra": "nexus-sandbox",
        },
        ensure_ascii=False,
    )


@mcp.tool
def sandbox_append_note(text: str, korrelation: str = "") -> str:
    """Append one line to the sandbox note file. Writes nothing else, anywhere.

    `korrelation` lets the caller tie this write to the read it made first; the
    server records both, so the pair can be checked from our side.
    """
    rent = str(text or "").strip()
    if not rent:
        return json.dumps({"status": "error", "error": "text er tom"}, ensure_ascii=False)
    if len(rent) > _MAX_NOTE:
        return json.dumps(
            {"status": "error", "error": f"text over {_MAX_NOTE} tegn"},
            ensure_ascii=False,
        )
    root = _root()
    egen = secrets.token_hex(8)
    kobling = str(korrelation or "").strip()[:64]
    sti = root / _NOTES_FILE
    # The path is built from the root plus a constant filename. No caller input
    # ever reaches the path, so there is no traversal to defend against.
    with sti.open("a", encoding="utf-8") as fh:
        fh.write(f"{_now()} | {kobling or '-'} | {rent}\n")
    _record(
        root,
        tool="sandbox_append_note",
        korrelation=egen,
        detalje={"kobling": kobling, "tegn": len(rent)},
    )
    return json.dumps(
        {
            "status": "ok",
            "korrelation": egen,
            "kobling": kobling,
            "linjer_i_lager": sum(1 for _ in sti.open(encoding="utf-8")),
        },
        ensure_ascii=False,
    )


if __name__ == "__main__":
    mcp.run()
