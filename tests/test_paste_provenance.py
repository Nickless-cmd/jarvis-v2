"""Vagt for strukturel paste-proveniens (P1, Contextual Resolution).

Blokken skrives kun af serveren, efter opslag i paste-storen. Rå tekst-markøren
er ikke autoritativ: en forfalsket eller fremmed reference giver ingen blok.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.services.paste_provenance import (
    merge_user_content_json,
    paste_blocks_in_message,
    verified_paste_blocks,
)
from core.services.paste_store import build_paste_reference, save_paste


def test_verificeret_paste_giver_blok(isolated_runtime) -> None:
    text = "linje 1\nlinje 2\nlinje 3"
    paste_id = save_paste(text, user_id="eier-a")
    content = f"se her: {build_paste_reference(paste_id, line_count=3)}"

    blocks = verified_paste_blocks(content, user_id="eier-a")

    assert blocks == [
        {
            "type": "paste",
            "paste_id": paste_id,
            "line_count": 3,
            "origin": "user_paste",
        }
    ]


def test_ukendt_id_giver_ingen_blok(isolated_runtime) -> None:
    content = "forfalsket [paste:deadbeefdeadbeef +2 linjer] reference"

    assert verified_paste_blocks(content, user_id="eier-a") == []
    assert merge_user_content_json(None, content, user_id="eier-a") is None


def test_fremmed_ejer_giver_ingen_blok(isolated_runtime, monkeypatch) -> None:
    from dataclasses import dataclass
    import core.identity.users as users
    import core.services.keyring_store as keys

    @dataclass
    class User:
        discord_id: str = "test-member-id"
        role: str = "member"
        workspace: str = "test-member-workspace"

    monkeypatch.setattr(users, "load_users", lambda: [User()])
    monkeypatch.setattr(keys, "get_user_key", lambda _uid: b"x" * 32)
    paste_id = save_paste("hemmelig tekst", user_id="test-member-id")
    content = build_paste_reference(paste_id, line_count=1)

    assert verified_paste_blocks(content, user_id="someone-else") == []
    assert verified_paste_blocks(content, user_id="") == []
    assert len(verified_paste_blocks(content, user_id="test-member-id")) == 1


def test_afvigende_linjeantal_giver_ingen_blok(isolated_runtime) -> None:
    paste_id = save_paste("linje 1\nlinje 2", user_id="eier-a")
    content = build_paste_reference(paste_id, line_count=9)

    assert verified_paste_blocks(content, user_id="eier-a") == []


def test_vedhaeftninger_bevares_ved_siden_af_paste(isolated_runtime) -> None:
    paste_id = save_paste("en linje", user_id="eier-a")
    att = json.dumps(
        [{"type": "image", "attachment_id": "att-1", "filename": "b.png", "mime_type": "image/png"}]
    )
    content = f"kig: {build_paste_reference(paste_id, line_count=1)}"

    merged = merge_user_content_json(att, content, user_id="eier-a")
    blocks = paste_blocks_in_message(merged)

    assert [b["type"] for b in json.loads(merged)] == ["image", "paste"]
    assert blocks[0]["paste_id"] == paste_id


def test_almindelig_besked_giver_none(isolated_runtime) -> None:
    assert merge_user_content_json(None, "bare mine egne ord", user_id="eier-a") is None


def test_paste_blocks_in_message_taaler_skrald() -> None:
    assert paste_blocks_in_message(None) == []
    assert paste_blocks_in_message("ikke json") == []
    assert paste_blocks_in_message('{"a": 1}') == []
    assert paste_blocks_in_message('[{"type": "image"}]') == []
