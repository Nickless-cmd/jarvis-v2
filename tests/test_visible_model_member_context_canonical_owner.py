"""Ejerens KANONISKE bruger-id maa ikke behandles som et ukendt medlem.

MAALT 21/12-2026 kl. 20:26 paa CT105: en planlagt reminder (autonomous-70c9929a, task
sched-56f0904c3a) fik ``PermissionError: Member prompt requires a known non-owner``
(visible_member_prompt.py:43), fordi runnet var bundet til Bjoerns KANONISKE
``users.user_id`` (en 32-tegns hex-uuid). ``_member_context_user_id`` slog kun op paa Discord-id
(``users.json``), fandt ingen, og tog id'et for et medlem. Fallbacken svarede derefter
UDEN persona og vaerktoejer, og den engelske tekst endte i hans chatvisning. Seks
autonome runs det doegn bar det kanoniske id; 16 bar Discord-id'et og gik godt.
"""
from __future__ import annotations

import pytest

from core.identity import workspace_context
from core.runtime import db
from core.services import visible_model as vm

OWNER_CANON = "canon-owner-0001"
MEMBER_CANON = "canon-member-0002"
PARTNER_CANON = "canon-partner-0003"


def _bind(monkeypatch, uid, *, discord_user=None, db_rows=None):
    monkeypatch.setattr(workspace_context, "current_user_id", lambda: uid)
    from core.identity import users

    monkeypatch.setattr(users, "find_user_by_discord_id", lambda _d: discord_user)
    rows = db_rows or {}
    monkeypatch.setattr(db, "get_user_row", lambda i: rows.get(i))


class _U:
    def __init__(self, role):
        self.role = role


@pytest.mark.parametrize(
    "uid, discord_user, db_rows, forventet",
    [
        # det der gik galt: kanonisk ejer-id, ukendt som Discord-id -> OWNER-prompt
        (OWNER_CANON, None, {OWNER_CANON: {"user_id": OWNER_CANON, "role": "owner"}}, ""),
        # ejerens Discord-id er fortsat ejer
        ("discord-owner-1", _U("owner"), {}, ""),
        # et kendt medlem (Discord-id) er fortsat medlem
        ("discord-member-2", _U("member"), {}, "discord-member-2"),
        # kanonisk id for et MEDLEM: fortsat medlem (fail-closed, aldrig owner-prompt)
        (MEMBER_CANON, None, {MEMBER_CANON: {"user_id": MEMBER_CANON, "role": "member"}}, MEMBER_CANON),
        # helt ukendt id: fortsat medlem -> build_member_prompt naegter (fail-closed)
        ("ukendt-id", None, {}, "ukendt-id"),
        # kanonisk id for en PARTNER: medlem, ikke ukendt (28/12-2026: morgenbrief
        # bar partnerens kanoniske id og døde i member-prompten)
        (PARTNER_CANON, None, {PARTNER_CANON: {"user_id": PARTNER_CANON, "role": "partner"}}, PARTNER_CANON),
        # slettet ejer-konto genkendes IKKE som ejer
        (OWNER_CANON, None, {OWNER_CANON: {"user_id": OWNER_CANON, "role": "owner", "deleted_at": "2026-01-01"}}, OWNER_CANON),
        # intet id: som foer
        ("", None, {}, ""),
    ],
)
def test_member_context_user_id(monkeypatch, uid, discord_user, db_rows, forventet):
    _bind(monkeypatch, uid, discord_user=discord_user, db_rows=db_rows)
    assert vm._member_context_user_id() == forventet


def test_opslag_i_db_der_fejler_giver_fail_closed(monkeypatch):
    _bind(monkeypatch, OWNER_CANON)

    def ned(_i):
        raise RuntimeError("db nede")

    monkeypatch.setattr(db, "get_user_row", ned)
    assert vm._member_context_user_id() == OWNER_CANON, "kan ejerskab ikke bevises, er det IKKE ejeren"


def test_ejerens_kanoniske_id_giver_owner_prompt_ikke_member_prompt(monkeypatch):
    _bind(monkeypatch, OWNER_CANON, db_rows={OWNER_CANON: {"user_id": OWNER_CANON, "role": "owner"}})
    valgt: list[str] = []
    monkeypatch.setattr(vm, "build_visible_chat_prompt_assembly", lambda **kw: valgt.append("owner") or "OWNER")

    from core.services import visible_member_prompt as vmp

    monkeypatch.setattr(vmp, "build_member_prompt", lambda **kw: valgt.append("member") or "MEMBER")
    ud = vm._build_visible_prompt_assembly(provider="p", model="m", user_message="x", session_id="s")
    assert (ud, valgt) == ("OWNER", ["owner"])


def test_kanonisk_partner_i_member_prompt_bygger_prompten(monkeypatch, tmp_path):
    """Morgenbrief-rutinens session ejes af partnerens kanoniske id.

    28/12-2026 døde run'et i `build_member_prompt` fordi opslaget kun kendte
    users.json (Discord-id). Kanonisk id skal slås op i SQLite-tabellen.
    """
    from core.identity import session_access, users
    from core.runtime import workspace_paths
    from core.services import chat_sessions
    from core.services import visible_member_prompt as vmp

    row = {
        "user_id": PARTNER_CANON,
        "name": "Michelle",
        "role": "partner",
        "workspace": "michelle",
        "created_at": "2026-01-01",
    }
    monkeypatch.setattr(users, "find_user_by_discord_id", lambda _d: None)
    monkeypatch.setattr(db, "get_user_row", lambda i: row if i == PARTNER_CANON else None)
    monkeypatch.setattr(session_access, "arbejdsrum_for", lambda _u: "michelle")
    monkeypatch.setattr(chat_sessions, "get_session_owner", lambda _s: PARTNER_CANON)
    monkeypatch.setattr(chat_sessions, "recent_chat_session_messages", lambda _s, limit=60: [])
    monkeypatch.setattr(workspace_paths, "workspace_dir", lambda _u: tmp_path)

    assembly = vmp.build_member_prompt(user_id=PARTNER_CANON, session_id="s", user_message="hej")
    assert "Michelle" in assembly.text


def test_kanonisk_ejer_i_member_prompt_naegtes_stadig(monkeypatch, tmp_path):
    from core.identity import session_access, users
    from core.runtime import workspace_paths
    from core.services import chat_sessions
    from core.services import visible_member_prompt as vmp

    row = {"user_id": OWNER_CANON, "name": "Bjørn", "role": "owner",
           "workspace": "bjorn", "created_at": "2026-01-01"}
    monkeypatch.setattr(users, "find_user_by_discord_id", lambda _d: None)
    monkeypatch.setattr(db, "get_user_row", lambda i: row if i == OWNER_CANON else None)
    monkeypatch.setattr(session_access, "arbejdsrum_for", lambda _u: "bjorn")
    monkeypatch.setattr(chat_sessions, "get_session_owner", lambda _s: OWNER_CANON)
    monkeypatch.setattr(workspace_paths, "workspace_dir", lambda _u: tmp_path)

    with pytest.raises(PermissionError):
        vmp.build_member_prompt(user_id=OWNER_CANON, session_id="s", user_message="hej")
