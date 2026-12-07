from __future__ import annotations

import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.services.paste_store import (
    build_paste_reference,
    cleanup_old_pastes,
    expand_paste_references,
    get_paste,
    parse_paste_reference,
    project_paste_for_model,
    save_paste,
)


def test_save_get_round_trip(isolated_runtime) -> None:
    text = "line 1\nline 2\nline 3"
    paste_id = save_paste(text)

    stored = get_paste(paste_id)

    assert stored is not None
    assert stored["id"] == paste_id
    assert stored["text"] == text
    assert stored["line_count"] == 3
    assert isinstance(stored["created_at"], str) and stored["created_at"]


def test_member_paste_is_encrypted_and_scoped(isolated_runtime, monkeypatch) -> None:
    from dataclasses import dataclass
    from core.runtime import config
    import core.identity.users as users
    import core.services.keyring_store as keys

    @dataclass
    class User:
        discord_id: str = "test-member-id"
        role: str = "member"
        workspace: str = "test-member-workspace"

    monkeypatch.setattr(users, "load_users", lambda: [User()])
    monkeypatch.setattr(keys, "get_user_key", lambda _uid: b"x" * 32)
    paste_id = save_paste("private paste text", user_id="test-member-id")
    raw = (config.PASTE_STORE_DIR / f"{paste_id}.json").read_text()
    assert "private paste text" not in raw
    assert "enc:v1:" in raw
    assert get_paste(paste_id, user_id="test-member-id")["text"] == "private paste text"
    assert get_paste(paste_id, user_id="someone-else") is None
    assert get_paste(paste_id) is None
    import core.identity.workspace_context as context
    reference = build_paste_reference(paste_id, line_count=1)
    monkeypatch.setattr(context, "current_user_id", lambda: "someone-else")
    assert expand_paste_references(reference) == reference
    monkeypatch.setattr(context, "current_user_id", lambda: "test-member-id")
    assert expand_paste_references(reference) == "private paste text"


def test_authenticated_member_without_key_cannot_save_paste(isolated_runtime, monkeypatch):
    import core.identity.workspace_context as context
    monkeypatch.setattr(context, "current_role", lambda: "member")
    with pytest.raises(RuntimeError, match="member key"):
        save_paste("private", user_id="unknown")


def test_save_is_idempotent_same_text_same_id_one_file(isolated_runtime) -> None:
    from core.runtime import config

    text = "some pasted content\nwith a couple lines"
    id_a = save_paste(text)
    id_b = save_paste(text)

    assert id_a == id_b

    files = list(config.PASTE_STORE_DIR.glob("*.json"))
    # Exactly one file for the one paste (idempotent — no duplicate).
    assert len(files) == 1


def test_different_text_different_id(isolated_runtime) -> None:
    id_a = save_paste("aaa")
    id_b = save_paste("bbb")
    assert id_a != id_b


def test_build_and_parse_reference_are_symmetric(isolated_runtime) -> None:
    ref = build_paste_reference("deadbeefdeadbeef", line_count=42)
    assert ref == "[paste:deadbeefdeadbeef +42 linjer]"

    parsed = parse_paste_reference(ref)
    assert parsed == {"paste_id": "deadbeefdeadbeef", "line_count": 42}


def test_parse_reference_embedded_in_content(isolated_runtime) -> None:
    content = "her er min kode:\n[paste:abc123 +10 linjer]\ntak"
    parsed = parse_paste_reference(content)
    assert parsed is not None
    assert parsed["paste_id"] == "abc123"
    assert parsed["line_count"] == 10


def test_get_unknown_id_returns_none(isolated_runtime) -> None:
    assert get_paste("does-not-exist") is None
    assert get_paste("") is None


def test_parse_non_reference_returns_none(isolated_runtime) -> None:
    assert parse_paste_reference("just a normal message") is None
    assert parse_paste_reference("") is None


def test_expand_references_inlines_full_text(isolated_runtime) -> None:
    text = "def foo():\n    return 42\n" * 5
    paste_id = save_paste(text)
    ref = build_paste_reference(paste_id, line_count=text.count("\n"))
    message = f"kan du reviewe dette?\n{ref}"

    expanded = expand_paste_references(message)

    assert text in expanded
    assert ref not in expanded


def test_expand_unknown_id_keeps_reference(isolated_runtime) -> None:
    ref = "[paste:unknownid00000 +7 linjer]"
    message = f"se her: {ref}"
    # Degrade, never crash: unresolvable id → reference kept verbatim.
    assert expand_paste_references(message) == message


def test_expand_no_reference_is_identity(isolated_runtime) -> None:
    message = "helt normal besked uden paste"
    assert expand_paste_references(message) == message


def test_project_for_model_default_on_expands(isolated_runtime) -> None:
    text = "big paste\n" * 30
    paste_id = save_paste(text)
    ref = build_paste_reference(paste_id, line_count=30)
    message = f"review dette:\n{ref}"

    # Default (flag unset) = ON → fuld tekst til modellen.
    projected = project_paste_for_model(message)
    assert text in projected
    assert ref not in projected


def test_project_for_model_off_keeps_reference(isolated_runtime) -> None:
    from core.runtime.db import set_runtime_state_value

    text = "big paste\n" * 30
    paste_id = save_paste(text)
    ref = build_paste_reference(paste_id, line_count=30)
    message = f"review dette:\n{ref}"

    set_runtime_state_value("paste_inline_to_model", False)
    projected = project_paste_for_model(message)
    assert projected == message  # reference bevaret, ikke ekspanderet


def test_project_for_model_unknown_id_keeps_reference(isolated_runtime) -> None:
    ref = "[paste:unknownid00000 +7 linjer]"
    message = f"se her: {ref}"
    # Flag ON default, men uopslåeligt id → behold referencen (degradér).
    assert project_paste_for_model(message) == message


def test_cleanup_old_pastes_removes_stale(isolated_runtime) -> None:
    from datetime import UTC, datetime, timedelta

    from core.runtime import config

    paste_id = save_paste("old paste content")
    path = config.PASTE_STORE_DIR / f"{paste_id}.json"
    import json

    data = json.loads(path.read_text(encoding="utf-8"))
    data["created_at"] = (datetime.now(UTC) - timedelta(days=30)).isoformat()
    path.write_text(json.dumps(data), encoding="utf-8")

    removed = cleanup_old_pastes(max_age_days=7)
    assert removed == 1
    assert get_paste(paste_id) is None


# ── local-first paste (side-9264959262): modellen ser den fulde tekst PRÆCIS én gang ──────────
def test_projection_expands_each_reference_exactly_once_in_order(isolated_runtime) -> None:
    """To pastes + brugerens egne ord: hver paste-tekst står PRÆCIS én gang, i den rækkefølge
    referencerne stod, og selve referencerne er væk. Samme paste to gange → samme tekst to
    gange (to forekomster i beskeden er to forekomster — men aldrig en tredje)."""
    a = "alfa linje\n" * 30
    b = "beta linje\n" * 30
    ra = build_paste_reference(save_paste(a), line_count=30)
    rb = build_paste_reference(save_paste(b), line_count=30)
    message = f"læs begge\n\n{ra}\n{rb}"

    projected = project_paste_for_model(message)
    assert projected.count(a) == 1
    assert projected.count(b) == 1
    assert projected.index(a) < projected.index(b)
    assert ra not in projected and rb not in projected
    assert projected.startswith("læs begge")

    dobbelt = project_paste_for_model(f"{ra}\n{ra}")
    assert dobbelt.count(a) == 2


def test_projection_is_not_reapplied_to_already_projected_text(isolated_runtime) -> None:
    """En allerede projiceret besked (ingen referencer tilbage) ændres ikke af en ny projektion —
    pastens tekst kan ikke ende to gange i modellens kontekst af en gentagen opbygning."""
    text = "gamma linje\n" * 30
    ref = build_paste_reference(save_paste(text), line_count=30)
    en_gang = project_paste_for_model(f"se her\n{ref}")
    to_gange = project_paste_for_model(en_gang)
    assert to_gange == en_gang
    assert en_gang.count(text) == 1


def test_local_only_reference_is_never_expanded(isolated_runtime) -> None:
    """Klienten sender kun SERVERreferencer. En lokal identitet (`lp_…`) som aldrig nåede
    serveren er uopslåelig og må ikke gætte sig til noget — referencen bliver ordret stående."""
    message = "se her: [paste:lp_8f3a2c1d00000000 +30 linjer]"
    assert project_paste_for_model(message) == message
    assert expand_paste_references(message) == message


def test_paste_is_scoped_to_the_account_that_saved_it(isolated_runtime, monkeypatch) -> None:
    """En anden konto kan ikke få min pastes tekst ved at kende dens id: den bliver stående som
    reference, og `get_paste` giver None. (Det er serversiden af klientens scope-isolation.)"""
    from core.services import chat_crypto

    monkeypatch.setattr(chat_crypto, "medlem_for_raekke", lambda *, user_id="": user_id or "")
    text = "privat linje\n" * 30
    paste_id = save_paste(text, user_id="member-a")
    assert get_paste(paste_id, user_id="member-a") is not None
    assert get_paste(paste_id, user_id="member-b") is None
    assert get_paste(paste_id, user_id="") is None
