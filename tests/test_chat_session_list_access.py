"""Sessionslisten maa aldrig tilbyde en samtale adgangsgaten bagefter afviser."""
from __future__ import annotations

from core.services.chat_sessions import (
    append_chat_message,
    create_chat_session,
    list_chat_sessions,
)


MICHELLE = "1313522677369143429"
BJORN = "1246415163603816499"


def _session(title: str) -> str:
    return str(create_chat_session(title=title)["id"])


def test_listen_beholder_samtalen_naar_kun_assistentstemplet_er_fremmed(isolated_runtime) -> None:
    """En forkert stemplet svar-række må ikke overtage Michelles samtale."""
    egen = _session("egen-med-fremmed-svar")
    append_chat_message(
        session_id=egen, role="user", content="før", user_id=MICHELLE,
    )
    append_chat_message(
        session_id=egen, role="assistant", content="senere", user_id=BJORN,
    )

    ids = {str(row["id"]) for row in list_chat_sessions(user_id=MICHELLE)}

    assert egen in ids


def test_listen_skjuler_en_samtale_der_senere_har_skiftet_bruger(isolated_runtime) -> None:
    """En senere fremmed brugerbesked flytter ejerskabet væk fra Michelle."""
    fremmed = _session("fremmed")
    append_chat_message(
        session_id=fremmed, role="user", content="før", user_id=MICHELLE,
    )
    append_chat_message(
        session_id=fremmed, role="user", content="senere", user_id=BJORN,
    )

    ids = {str(row["id"]) for row in list_chat_sessions(user_id=MICHELLE)}

    assert fremmed not in ids


def test_assistentstempel_alene_giver_ikke_adgang_til_en_fremmed_samtale(isolated_runtime) -> None:
    fremmed = _session("bjorns-med-michelle-svar")
    append_chat_message(
        session_id=fremmed, role="user", content="hej", user_id=BJORN,
    )
    append_chat_message(
        session_id=fremmed, role="assistant", content="svar", user_id=MICHELLE,
    )

    ids = {str(row["id"]) for row in list_chat_sessions(user_id=MICHELLE)}

    assert fremmed not in ids


def test_listen_beholder_brugerens_egen_samtale(isolated_runtime) -> None:
    egen = _session("egen")
    append_chat_message(
        session_id=egen, role="user", content="hej", user_id=MICHELLE,
    )

    ids = {str(row["id"]) for row in list_chat_sessions(user_id=MICHELLE)}

    assert egen in ids


def test_kanonisk_login_ser_historik_stemplet_med_discord_id(isolated_runtime) -> None:
    """Desk-login bruger konto-id; ældre samtaler bruger Discord-id."""
    from core.identity import user_db
    from core.runtime import db

    konto = user_db.create_user(
        email="michelle@example.test", name="Michelle",
        password="password", role="member", workspace="michelle",  # pragma: allowlist secret
    )
    db.update_user_row(
        konto["user_id"],
        {"discord_id_enc": user_db._enc(konto["user_id"], MICHELLE)},
    )
    egen = _session("discord-historik")
    append_chat_message(
        session_id=egen, role="user", content="hej", user_id=MICHELLE,
    )

    ids = {str(row["id"]) for row in list_chat_sessions(user_id=konto["user_id"])}

    assert egen in ids


def test_ejer_stemplet_er_nok_til_at_samtalen_vises(isolated_runtime) -> None:
    """En samtale oprettet af et AUTONOMT run har ingen brugerbesked.

    Målt 23/10-2026: Mikkels morgenrutine skrev sit widget i en samtale den
    selv havde oprettet. Adgangsgaten gav ham lov (den læser
    `chat_sessions.owner_user_id` først), men listen krævede en BRUGERbesked
    og tilbød ham derfor ikke samtalen. Widgetet lå korrekt og var usynligt.
    """
    from core.identity.workspace_context import reset_context, set_context
    from core.services.chat_sessions import append_chat_message

    token = set_context(workspace_name="michelle", user_id=MICHELLE, user_display_name="")
    try:
        autonom = str(create_chat_session(title="autonom-silo")["id"])
    finally:
        reset_context(token)
    # Runnet skriver KUN assistent/tool-rækker — ingen brugerbesked.
    append_chat_message(session_id=autonom, role="assistant", content="widget", user_id=MICHELLE)

    ids = {str(row["id"]) for row in list_chat_sessions(user_id=MICHELLE)}

    assert autonom in ids, (
        "en samtale ejet af brugeren men uden brugerbesked faldt ud af hans liste — "
        "så kan et autonomt runs widget aldrig findes i hans app"
    )


def test_ejer_stemplet_laekker_ikke_en_fremmed_samtale(isolated_runtime) -> None:
    """Ejer-grenen må ikke gøre en andens autonome silo synlig."""
    from core.identity.workspace_context import reset_context, set_context

    token = set_context(workspace_name="bjorn", user_id=BJORN, user_display_name="")
    try:
        bjorns = str(create_chat_session(title="bjorns-silo")["id"])
    finally:
        reset_context(token)

    ids = {str(row["id"]) for row in list_chat_sessions(user_id=MICHELLE)}

    assert bjorns not in ids


def test_ejeropslag_genbruges_kun_inden_for_en_liste(isolated_runtime, monkeypatch) -> None:
    """Hver rå ejer afgøres én gang. En ny anmodning kan have en anden adgang."""
    from collections import Counter

    from core.identity import session_access
    from core.runtime import db
    from core.services import chat_sessions

    stamps = ("account-a", "alias-a", "account-b")
    with db.connect() as conn:
        chat_sessions._sikr_flag_kolonner(conn)
        conn.executemany(
            "INSERT INTO chat_sessions(session_id, title, created_at, updated_at, owner_user_id) "
            "VALUES (?, 'session', '2026', '2026', ?)",
            [(f"{stamp}-{i}", stamp) for stamp in stamps for i in range(3)],
        )

    calls = Counter()
    allowed = {"account-a", "alias-a"}

    def check(stamp, uid):
        calls[stamp, uid] += 1
        return stamp in allowed

    # SQL-kandidater kan have flere ejerstempler. Kun gaten afgør adgang.
    monkeypatch.setattr(session_access, "identitetsaliaser_for_bruger", lambda uid: stamps)
    monkeypatch.setattr(session_access, "ejerstempel_tilhoerer_bruger", check)
    first = list_chat_sessions(user_id="account-a", kind="chat", kun_delte=True)
    assert [row["id"] for row in first] == [
        f"{stamp}-{i}" for stamp in ("alias-a", "account-a") for i in reversed(range(3))
    ]
    assert calls == Counter((stamp, "account-a") for stamp in stamps)

    allowed.clear()
    assert list_chat_sessions(user_id="account-a") == []
    allowed.add("account-b")
    assert [row["id"] for row in list_chat_sessions(user_id="account-b")] == [
        "account-b-2", "account-b-1", "account-b-0",
    ]
    assert calls == Counter({(stamp, uid): n for stamp in stamps
                             for uid, n in (("account-a", 2), ("account-b", 1))})
