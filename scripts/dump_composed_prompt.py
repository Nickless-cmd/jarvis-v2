#!/usr/bin/env python3
"""Byg den faktisk komponerede visible-prompt for et scope og skriv den ud.

Bruges til at bevise at en regel LANDER i prompten (ikke kun i en kildefil) og
til at maale hvor mange tegn den fylder. Read-only; muterer ingen state.

  python scripts/dump_composed_prompt.py --scope code --out /tmp/code.txt
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scope", choices=("chat", "code"), required=True)
    ap.add_argument("--message", default="undersøg hvorfor målingen svinger og vis mig det")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    from core.tools.tool_scoping import tool_scope
    from core.services.prompt_contract import build_visible_chat_prompt_assembly

    with tool_scope(a.scope):
        asm = build_visible_chat_prompt_assembly(
            provider="ollama", model="deepseek-v4.1-flash:cloud", user_message=a.message,
            session_id=None, name="default",
        )
    parts = [str(getattr(asm, "text", "") or "")]
    for attr in ("system", "instruction", "dynamic_tail", "tail"):
        v = getattr(asm, attr, None)
        if isinstance(v, str) and v and v not in parts:
            parts.append(f"\n\n##### {attr}\n{v}")
    Path(a.out).write_text("\n".join(parts), encoding="utf-8")
    print(a.scope, "tegn:", sum(len(p) for p in parts), "felter:", [k for k in dir(asm) if not k.startswith("_")][:20])


main()
