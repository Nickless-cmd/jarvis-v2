"""Task 4 (memory repair 2026-09-04): FTS5 over session summaries + chat messages."""
from __future__ import annotations

import sqlite3

import pytest

from core.runtime import db_fts


@pytest.fixture(autouse=True)
def bound_test_user():
    from core.identity.workspace_context import reset_context, set_context

    token = set_context(workspace_name="test", user_id="test-uid")
    try:
        yield
    finally:
        reset_context(token)


def _mem_db() -> sqlite3.Connection:
    c = sqlite3.connect(":memory:")
    c.execute(
        "CREATE TABLE session_summaries (id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL, "
        "run_id TEXT NOT NULL DEFAULT '', summary TEXT NOT NULL, key_topics TEXT NOT NULL DEFAULT '', "
        "decisions_made TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL)"
    )
    c.execute(
        "CREATE TABLE chat_messages (id INTEGER PRIMARY KEY AUTOINCREMENT, message_id TEXT NOT NULL UNIQUE, "
        "session_id TEXT NOT NULL, role TEXT NOT NULL, content TEXT NOT NULL, user_id TEXT NOT NULL DEFAULT '', "
        "workspace_name TEXT NOT NULL DEFAULT '', reasoning_content TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL)"
    )
    return c


@pytest.fixture
def conn(monkeypatch):
    c = _mem_db()

    class _Ctx:
        def __enter__(self):
            return c

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(db_fts, "connect", lambda: _Ctx())
    return c


def test_to_match_query_prefix_or():
    assert db_fts.to_match_query("pfsense nøgle .env") == '"pfsense"* OR "nøgle"* OR "env"*'
    assert db_fts.to_match_query("?") == ""


def test_ensure_creates_tables_and_backfills_existing_rows(conn):
    conn.execute(
        "INSERT INTO session_summaries (session_id, summary, created_at) VALUES ('s1', "
        "'Emne: pfsense api-nøgle flyttet til .env. Resultat: python-dotenv tilføjet.', '2026-09-03T10:00:00')"
    )
    _stempel(conn, "s1", "test-uid")
    ready = db_fts.ensure_fts_tables(conn)
    assert "session_summaries_fts" in ready and "chat_messages_fts" in ready
    hits = db_fts.search_session_summaries("pfsense nøgle")
    assert hits and hits[0]["session_id"] == "s1"
    assert 0 < hits[0]["score"] <= 1


def test_triggers_keep_fts_in_sync(conn):
    db_fts.ensure_fts_tables(conn)
    conn.execute(
        "INSERT INTO chat_messages (message_id, session_id, role, content, user_id, created_at) VALUES "
        "('m1', 'chat-1', 'assistant', 'Vi besluttede at flytte pfsense-nøglen til .env i går.', 'test-uid', '2026-09-03T10:00:00')"
    )
    conn.execute(
        "INSERT INTO chat_messages (message_id, session_id, role, content, user_id, created_at) VALUES "
        "('m2', 'chat-2', 'user', 'hvad med vejret i Svendborg?', 'test-uid', '2026-09-03T10:01:00')"
    )
    hits = db_fts.search_chat_messages("pfsense nøgle")
    assert [h["message_id"] for h in hits] == ["m1"]
    hits = db_fts.search_chat_messages("pfsense", session_id="chat-2")
    assert hits == []
    conn.execute("UPDATE chat_messages SET content = 'helt andet indhold' WHERE message_id = 'm1'")
    assert db_fts.search_chat_messages("pfsense") == []
    conn.execute("DELETE FROM chat_messages WHERE message_id = 'm2'")
    assert db_fts.search_chat_messages("vejret") == []


def test_ensure_is_idempotent(conn):
    a = db_fts.ensure_fts_tables(conn)
    b = db_fts.ensure_fts_tables(conn)
    assert a == b


# ── bruger-scope (privatlivs-lækagen, målt 6/10-2026) ────────────────────


def _stempel(conn, sid: str, uid: str) -> None:
    conn.execute(
        "INSERT INTO chat_messages (message_id, session_id, role, content, user_id, created_at) "
        "VALUES (?, ?, 'user', 'x', ?, '2026-09-03T10:00:00')",
        (f"m-{sid}", sid, uid),
    )


def test_search_scopes_to_current_user(conn):
    """Værn: en anden brugers private session må ikke kunne søges frem.

    Målt 6/10-2026: søgningen havde intet bruger-scope, og `recall` (recall.py:180,
    med `session_summary` i DEFAULT_SOURCES) eksponerede den direkte. Bevist aktiv:
    et recall efter en opskrift returnerede Michelles private samtale som top-hit
    (score 1,00) — for owner. `chat_crypto`'s nordstjerne forbyder det direkte:
    «hverken Bjørn eller Jarvis må kunne læse andres private sessioner».
    """
    from core.identity.workspace_context import reset_context, set_context

    conn.execute(
        "INSERT INTO session_summaries (session_id, summary, created_at) "
        "VALUES ('s-owner', 'Emne: pfsense noegle flyttet til .env', '2026-09-03T10:00:00')"
    )
    conn.execute(
        "INSERT INTO session_summaries (session_id, summary, created_at) "
        "VALUES ('s-other', 'Emne: pfsense noegle i min opskrift', '2026-09-03T11:00:00')"
    )
    _stempel(conn, "s-owner", "owner-uid")
    _stempel(conn, "s-other", "other-uid")
    db_fts.ensure_fts_tables(conn)

    t = set_context(workspace_name="bjorn", user_id="owner-uid")
    try:
        sids = [h["session_id"] for h in db_fts.search_session_summaries("pfsense noegle", limit=10)]
        assert "s-owner" in sids
        assert "s-other" not in sids, "en anden brugers private session lækkede ind i søgningen"
    finally:
        reset_context(t)
    t = set_context(workspace_name="michelle", user_id="other-uid")
    try:
        sids = [h["session_id"] for h in db_fts.search_session_summaries("pfsense noegle", limit=10)]
        assert "s-other" in sids, "ejeren skal kunne finde sin EGEN samtale"
        assert "s-owner" not in sids
    finally:
        reset_context(t)


def test_search_hides_unstamped_legacy_until_ownership_migration(conn):
    """Unowned legacy history is never exposed through scoped recall."""
    from core.identity.workspace_context import reset_context, set_context

    conn.execute(
        "INSERT INTO session_summaries (session_id, summary, created_at) "
        "VALUES ('s-legacy', 'Emne: pfsense noegle uden stempel', '2026-09-03T10:00:00')"
    )
    conn.execute(
        "INSERT INTO session_summaries (session_id, summary, created_at) "
        "VALUES ('s-other', 'Emne: pfsense noegle anden bruger', '2026-09-03T11:00:00')"
    )
    _stempel(conn, "s-other", "other-uid")
    db_fts.ensure_fts_tables(conn)

    t = set_context(workspace_name="bjorn", user_id="owner-uid")
    try:
        sids = [h["session_id"] for h in db_fts.search_session_summaries("pfsense noegle", limit=10)]
        assert "s-legacy" not in sids
        assert "s-other" not in sids
    finally:
        reset_context(t)


def test_search_accepts_legacy_principal_resolving_to_current_owner(conn, monkeypatch):
    """Canonical scope must include the same owner's stored legacy subject."""
    from core.identity.workspace_context import reset_context, set_context
    from core.services import routine_migration

    conn.execute(
        "INSERT INTO session_summaries (session_id, summary, created_at) "
        "VALUES ('s-legacy-owner', 'Emne: pfsense noegle fra gammel konto', '2026-09-03T10:00:00')"
    )
    _stempel(conn, "s-legacy-owner", "legacy-owner-subject")
    db_fts.ensure_fts_tables(conn)
    monkeypatch.setattr(
        routine_migration,
        "canonical_identity_aliases",
        lambda value: ("legacy-owner-subject", "owner-uid"),
    )

    t = set_context(workspace_name="bjorn", user_id="owner-uid")
    try:
        hits = db_fts.search_session_summaries("pfsense noegle", limit=10)
        assert [hit["session_id"] for hit in hits] == ["s-legacy-owner"]
    finally:
        reset_context(t)


def test_chat_search_scopes_to_current_user(conn):
    """Værn: `chat`-kilden i recall må ikke læse en anden brugers sessioner.

    `chat` er opt-in (recall.py:194, `_source_chat`) og ikke i DEFAULT_SOURCES,
    men uden scope kunne et recall med `sources=['chat']` hente en anden brugers
    beskeder. Samme dør i samme væg som session_summary.
    """
    from core.identity.workspace_context import reset_context, set_context

    conn.execute(
        "INSERT INTO chat_messages (message_id, session_id, role, content, user_id, created_at) "
        "VALUES ('m-owner', 's-owner', 'user', 'pfsense noeglen min', 'owner-uid', '2026-09-03T10:00:00')"
    )
    conn.execute(
        "INSERT INTO chat_messages (message_id, session_id, role, content, user_id, created_at) "
        "VALUES ('m-other', 's-other', 'user', 'pfsense noeglen anden', 'other-uid', '2026-09-03T11:00:00')"
    )
    db_fts.ensure_fts_tables(conn)

    t = set_context(workspace_name="bjorn", user_id="owner-uid")
    try:
        mids = [h["message_id"] for h in db_fts.search_chat_messages("pfsense noegle", limit=10)]
        assert "m-owner" in mids
        assert "m-other" not in mids, "en anden brugers chatbesked lækkede ind i chat-kilden"
    finally:
        reset_context(t)

    t = set_context(workspace_name="michelle", user_id="other-uid")
    try:
        mids = [h["message_id"] for h in db_fts.search_chat_messages("pfsense noegle", limit=10)]
        assert "m-other" in mids, "ejeren skal kunne søge sin EGEN chat"
        assert "m-owner" not in mids
    finally:
        reset_context(t)


def test_chat_search_accepts_legacy_principal_but_rejects_foreign_mix(conn, monkeypatch):
    from core.identity.workspace_context import reset_context, set_context
    from core.services import routine_migration

    conn.execute(
        "INSERT INTO chat_messages (message_id, session_id, role, content, user_id, created_at) "
        "VALUES ('m-legacy-owner', 's-legacy-owner', 'user', 'pfsense noeglen min', "
        "'legacy-owner-subject', '2026-09-03T10:00:00')"
    )
    conn.execute(
        "INSERT INTO chat_messages (message_id, session_id, role, content, user_id, created_at) "
        "VALUES ('m-mixed-owner', 's-mixed', 'user', 'pfsense noeglen blandet', "
        "'legacy-owner-subject', '2026-09-03T10:01:00')"
    )
    conn.execute(
        "INSERT INTO chat_messages (message_id, session_id, role, content, user_id, created_at) "
        "VALUES ('m-mixed-other', 's-mixed', 'user', 'pfsense noeglen fremmed', "
        "'other-uid', '2026-09-03T10:02:00')"
    )
    db_fts.ensure_fts_tables(conn)
    monkeypatch.setattr(
        routine_migration,
        "canonical_identity_aliases",
        lambda value: ("legacy-owner-subject", "owner-uid"),
    )

    t = set_context(workspace_name="bjorn", user_id="owner-uid")
    try:
        mids = [hit["message_id"] for hit in db_fts.search_chat_messages("pfsense noegle", limit=10)]
        assert "m-legacy-owner" in mids
        assert "m-mixed-owner" not in mids
        assert "m-mixed-other" not in mids
    finally:
        reset_context(t)



# ── 24/10-2026: ensure_fts_tables må ikke åbne en skrivetransaktion per søgning ──
#
# Målt med py-spy over 135 spidser: `search_session_summaries` stod 10+ sekunder
# i recall-stien ved hver besked, mens det isolerede kald var 13-117 ms.
# `ensure_fts_tables` slutter med `conn.commit()`, så HVER søgning tog
# skrivelåsen — delt med 30+ skrivende tråde, med `busy_timeout` 5 s.
# Fixet er en cache nøglet på databasefilen: tabellerne forsvinder ikke midt i
# en kørsel, og in-memory-forbindelser caches bevidst ikke (ingen fil = ingen nøgle).


def _file_db(path) -> sqlite3.Connection:
    c = sqlite3.connect(str(path))
    c.execute(
        "CREATE TABLE session_summaries (id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL, "
        "run_id TEXT NOT NULL DEFAULT '', summary TEXT NOT NULL, key_topics TEXT NOT NULL DEFAULT '', "
        "decisions_made TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL)"
    )
    c.execute(
        "CREATE TABLE chat_messages (id INTEGER PRIMARY KEY AUTOINCREMENT, message_id TEXT NOT NULL UNIQUE, "
        "session_id TEXT NOT NULL, role TEXT NOT NULL, content TEXT NOT NULL, user_id TEXT NOT NULL DEFAULT '', "
        "workspace_name TEXT NOT NULL DEFAULT '', reasoning_content TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL)"
    )
    c.commit()
    return c


class _CountingConn:
    """Wrapper der tæller DB-arbejdet, så vagten kan se om søgestien rører basen.

    ``PRAGMA``-kald tælles for sig: ``_db_key`` bruger ``PRAGMA database_list``
    (~2 µs, ingen lås), og det er ikke det vagten værner om. Det er
    ``commit()`` — skrivelåsen — og de egentlige CREATE/INSERT der kostede
    sekunder i recall-stien.
    """

    def __init__(self, inner: sqlite3.Connection) -> None:
        self._inner = inner
        self.executes = 0
        self.commits = 0

    def execute(self, *args, **kwargs):
        sql = str(args[0]).lstrip().upper() if args else ""
        if not sql.startswith("PRAGMA"):
            self.executes += 1
        return self._inner.execute(*args, **kwargs)

    def commit(self) -> None:
        self.commits += 1
        self._inner.commit()

    def __getattr__(self, name: str):
        return getattr(self._inner, name)


def test_ensure_fts_tables_gentager_ikke_skrivearbejdet(tmp_path) -> None:
    """Andet kald må ikke røre DB'en: cachen skal fjerne commit fra søgestien."""
    db_fts.reset_fts_ready_cache()
    conn = _CountingConn(_file_db(tmp_path / "fts.db"))

    first = db_fts.ensure_fts_tables(conn)
    assert set(first) == {"session_summaries_fts", "chat_messages_fts"}
    assert conn.executes > 0, "første kald skal oprette tabellerne"
    assert conn.commits == 1, "første kald må committe én gang (den ægte oprettelse)"

    before_exec, before_commit = conn.executes, conn.commits
    second = db_fts.ensure_fts_tables(conn)

    assert set(second) == set(first)
    assert conn.executes == before_exec, (
        f"andet kald lavede {conn.executes - before_exec} DB-kald — "
        "cachen virker ikke, og hver søgning tager stadig skrivelåsen"
    )
    assert conn.commits == before_commit, "andet kald må ikke committe — det er hele pointen"
    db_fts.reset_fts_ready_cache()


def test_ensure_fts_tables_force_omgaar_cachen(tmp_path) -> None:
    """``force=True`` skal køre den ægte vej (brugt af rebuild_fts)."""
    db_fts.reset_fts_ready_cache()
    conn = _CountingConn(_file_db(tmp_path / "fts.db"))

    db_fts.ensure_fts_tables(conn)
    before = conn.executes
    db_fts.ensure_fts_tables(conn, force=True)

    assert conn.executes > before, "force=True blev besvaret ud fra cachen i stedet for at køre"
    db_fts.reset_fts_ready_cache()


def test_ensure_fts_tables_cacher_ikke_en_ufuldstaendig_tilstand(tmp_path) -> None:
    """Mangler base-tabellen, må cachen ikke huske det som 'alt er klar'."""
    db_fts.reset_fts_ready_cache()
    conn = sqlite3.connect(str(tmp_path / "fts.db"))
    conn.execute(
        "CREATE TABLE session_summaries (id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL, "
        "run_id TEXT NOT NULL DEFAULT '', summary TEXT NOT NULL, key_topics TEXT NOT NULL DEFAULT '', "
        "decisions_made TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL)"
    )
    conn.commit()
    # chat_messages findes IKKE endnu
    partial = db_fts.ensure_fts_tables(conn)
    assert partial == ["session_summaries_fts"]

    # Migrationen opretter nu chat_messages → næste kald skal samle den op
    conn.execute(
        "CREATE TABLE chat_messages (id INTEGER PRIMARY KEY AUTOINCREMENT, message_id TEXT NOT NULL UNIQUE, "
        "session_id TEXT NOT NULL, role TEXT NOT NULL, content TEXT NOT NULL, created_at TEXT NOT NULL)"
    )
    conn.commit()
    complete = db_fts.ensure_fts_tables(conn)
    assert set(complete) == {"session_summaries_fts", "chat_messages_fts"}, (
        "cachen huskede en ufuldstændig tilstand — chat_messages_fts blev aldrig oprettet"
    )
    db_fts.reset_fts_ready_cache()


def test_in_memory_forbindelse_caches_bevidst_ikke() -> None:
    """Uden databasefil er der ingen nøgle — så den ægte vej kører hver gang."""
    db_fts.reset_fts_ready_cache()
    conn = _mem_db()
    assert db_fts._db_key(conn) == "", "in-memory skal ikke give en cache-nøgle"
    db_fts.ensure_fts_tables(conn)
    db_fts.ensure_fts_tables(conn)


def test_ejer_filteret_koerer_paa_kandidater_ikke_paa_alle_traef(conn):
    """24/10-2026: ejer-filteret lå i MATCH-grenen, så EXISTS kørte for HVER
    FTS-træffer før LIMIT kunne bide. Målt på den levende DB: 13.463 træffer →
    17.201 ms for ti rækker, og `recall` meldte `partial` i 83 % af alle kald
    fordi session_summary aldrig nåede deadlinen.

    Vagten inspicerer den SQL der faktisk sendes: ejer-filteret skal stå EFTER
    et afgrænset kandidatsæt (WITH hits AS … LIMIT), ikke direkte i MATCH-grenen.
    Flytter nogen det tilbage, bliver testen rød uden at nogen skal huske målingen.
    """
    for i in range(300):
        conn.execute(
            "INSERT INTO session_summaries (session_id, summary, created_at) "
            "VALUES (?, 'Emne: pfsense nøgle flyttet. Resultat: fikset.', '2026-09-03T10:00:00')",
            (f"s{i}",),
        )
        conn.execute(
            "INSERT INTO chat_messages (message_id, session_id, role, content, user_id, created_at) "
            "VALUES (?, ?, 'user', 'hej', 'test-uid', '2026-09-03T10:00:00')",
            (f"m{i}", f"s{i}"),
        )
    db_fts.ensure_fts_tables(conn, force=True)

    fanget: list[str] = []
    original = conn.execute

    class _Fanger:
        def __call__(self, sql, *args, **kwargs):
            if "MATCH ?" in sql:
                fanget.append(sql)
            return original(sql, *args, **kwargs)

    # sqlite3.Connection.execute er read-only; vi wrapper forbindelsen i stedet.
    class _Conn:
        def __getattr__(self, navn):
            return getattr(conn, navn)

        def execute(self, sql, *args, **kwargs):
            if "MATCH ?" in sql:
                fanget.append(sql)
            return original(sql, *args, **kwargs)

    import core.runtime.db_fts as _m

    gammel = _m.connect
    _m.connect = lambda: _Ctx(_Conn())
    try:
        rows = db_fts.search_session_summaries("pfsense nøgle", limit=10)
        db_fts.search_chat_messages("pfsense nøgle", limit=10)
    finally:
        _m.connect = gammel

    assert len(rows) == 10, "filtreringen må ikke tømme resultatet"
    assert fanget, "ingen FTS-SQL blev fanget — vagten måler intet"
    for sql in fanget:
        assert "WITH hits AS" in sql, (
            "ejer-filteret skal køre på et afgrænset kandidatsæt (WITH hits AS …), "
            "ikke direkte i MATCH-grenen — ellers evalueres det for hver træffer"
        )
        foer_filter = sql.split("WHERE EXISTS")[0]
        assert "LIMIT ?" in foer_filter, (
            "kandidat-loftet skal stå FØR ejer-filteret"
        )


class _Ctx:
    def __init__(self, c):
        self._c = c

    def __enter__(self):
        return self._c

    def __exit__(self, *a):
        return False


# ── Krypterede medlems-beskeder (25/11-2026) ────────────────────────────────
#
# `chat_messages_fts` er en external-content-tabel over `chat_messages.content`,
# så for et medlem indekserer den `enc:v1:<base64>` som om det var ord. Målt:
# Michelles egen session gav 0 hit på «opskrift» og «kroket», mens begge ord stod
# i hendes egne beskeder. Fejlen var usynlig fordi `search_session_summaries`
# ligger i klartekst og svarede rigtigt — det så ud som om søgningen virkede,
# indtil nogen søgte efter noget de selv havde skrevet.

_MEDLEM = "1313522677369143429"
_EJER = "1246415163603816499"


def _krypteret_db(monkeypatch) -> sqlite3.Connection:
    from core.services import chat_crypto, keyring_store

    # Kun nøglen og sessionens ejer mockes — de kommer ellers fra keyring og
    # registret. Kryptering, FTS, scope og spærring er den ægte kode.
    monkeypatch.setattr(keyring_store, "get_user_key", lambda uid: b"k" * 32)
    monkeypatch.setattr(
        chat_crypto, "medlem_for_session",
        lambda sid, conn=None: _MEDLEM if sid == "chat-m" else None,
    )
    monkeypatch.setattr(db_fts, "_equivalent_principals", lambda conn, uid: (uid,))

    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.execute(
        "CREATE TABLE chat_messages (id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "message_id TEXT NOT NULL UNIQUE, session_id TEXT NOT NULL, role TEXT NOT NULL, "
        "content TEXT NOT NULL, user_id TEXT NOT NULL DEFAULT '', "
        "workspace_name TEXT NOT NULL DEFAULT '', reasoning_content TEXT NOT NULL DEFAULT '', "
        "created_at TEXT NOT NULL, encrypted INTEGER NOT NULL DEFAULT 0)"
    )
    c.execute("CREATE TABLE chat_sessions (session_id TEXT, title TEXT)")

    c.execute(
        "INSERT INTO chat_messages (message_id, session_id, role, content, user_id, "
        "workspace_name, created_at, encrypted) VALUES (?,?,?,?,?,?,?,?)",
        ("m-krypt", "chat-m", "assistant",
         chat_crypto.krypter("Kroketterne skal have kartoffelmos og hakket kylling.", _MEDLEM),
         _MEDLEM, "michelle", "2026-11-25T11:54:00", 1),
    )
    c.execute(
        "INSERT INTO chat_messages (message_id, session_id, role, content, user_id, "
        "workspace_name, created_at, encrypted) VALUES (?,?,?,?,?,?,?,?)",
        ("b-aaben", "chat-b", "assistant", "Vi byggede kroket-soegningen i dag.",
         _EJER, "bjorn", "2026-11-25T12:00:00", 0),
    )

    monkeypatch.setattr(db_fts, "connect", lambda: _Ctx(c))
    db_fts.reset_fts_ready_cache()
    db_fts.ensure_fts_tables(c)
    return c


def test_krypteret_medlemsbesked_kan_findes_af_ejeren(monkeypatch) -> None:
    from core.identity.workspace_context import reset_context, set_context

    _krypteret_db(monkeypatch)
    token = set_context(workspace_name="michelle", user_id=_MEDLEM, role="partner")
    try:
        hits = db_fts.search_chat_messages("kroket")
    finally:
        reset_context(token)

    ids = [h["message_id"] for h in hits]
    assert "m-krypt" in ids, (
        "medlemmets EGEN krypterede besked blev ikke fundet — søgningen læser "
        f"stadig ciffertekst som om det var ord (hit: {ids})"
    )
    tekst = next(h["content"] for h in hits if h["message_id"] == "m-krypt")
    assert "kartoffelmos" in tekst, "beskeden blev returneret som ciffertekst"
    assert not tekst.startswith("enc:v1:")


def test_krypteret_medlemsbesked_laekker_ikke_til_ejeren(monkeypatch) -> None:
    from core.identity.workspace_context import reset_context, set_context

    _krypteret_db(monkeypatch)
    token = set_context(workspace_name="bjorn", user_id=_EJER, role="owner")
    try:
        hits = db_fts.search_chat_messages("kroket")
    finally:
        reset_context(token)

    ids = [h["message_id"] for h in hits]
    assert "b-aaben" in ids, "ejerens egen klartekst-besked forsvandt"
    assert "m-krypt" not in ids, (
        "ejeren fik adgang til medlemmets private, krypterede besked"
    )


def test_rank_chat_before_reading_bodies_and_keep_owner_filter(conn, monkeypatch):
    """A wide, rejected row must not make it into the ranking sort or final reads."""
    rows = [(f"m{i}", "own" if i % 2 else "foreign", "user", "havn " * 25,
             "test-uid" if i % 2 else "other", f"t{i}") for i in range(1, 481)]
    conn.executemany(
        "INSERT INTO chat_messages (message_id, session_id, role, content, user_id, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)", rows,
    )
    db_fts.ensure_fts_tables(conn)
    monkeypatch.setenv("JARVIS_FTS_READONLY", "1")
    reads = []
    conn.create_function("read_body", 2, lambda mid, body: reads.append(mid) or body)
    conn.execute(
        "CREATE TEMP VIEW chat_messages AS SELECT id, message_id, session_id, role, "
        "read_body(message_id, content) AS content, user_id, created_at, 0 AS encrypted "
        "FROM main.chat_messages"
    )
    hits = db_fts.search_chat_messages("havn", limit=3)
    assert [h["message_id"] for h in hits] == ["m1", "m3", "m5"]
    assert [h["content"] for h in hits] == ["havn " * 25] * 3
    assert [h["created_at"] for h in hits] == ["t1", "t3", "t5"]
    assert reads == ["m1", "m3", "m5"]
    reads.clear()
    assert db_fts.search_chat_messages("havn", role="assistant", limit=1) == []
    assert db_fts.search_chat_messages("havn", session_id="foreign", limit=1) == []
    assert reads == []
    conn.execute("UPDATE main.chat_messages SET user_id='other' WHERE id=479")
    assert db_fts.search_chat_messages("havn", limit=3) == []
    assert reads == []


def test_unfiltered_bm25_reads_session_only_after_candidate_cut(conn, monkeypatch):
    """Match the original join even when ties straddle the cut or an index entry dangles."""
    monkeypatch.setattr(db_fts, "_equivalent_principals", lambda *_: ("me", "alias"))
    conn.executemany(
        "INSERT INTO chat_messages(message_id,session_id,role,content,user_id,created_at) "
        "VALUES (?,?,'user','fjord','other','t')",
        [(str(i), "foreign") for i in range(199)],
    )
    conn.executemany(
        "INSERT INTO chat_messages(message_id,session_id,role,content,user_id,created_at) "
        "VALUES (?,?,'user','fjord',?,'t')",
        [("a", "own", "alias"), ("b", "own", "me"), ("c", "own", "me")],
    )
    db_fts.ensure_fts_tables(conn, force=True)
    monkeypatch.setenv("JARVIS_FTS_READONLY", "1")
    trace = []
    conn.set_trace_callback(trace.append)

    def equivalent():
        # All rows have the same role. The filtered path still joins before ranking.
        reference = db_fts.search_chat_messages("fjord", role="user", limit=3)
        trace.clear()
        assert db_fts.search_chat_messages("fjord", limit=3) == reference
        assert [x["message_id"] for x in reference] == ["a"]
        queries = [x for x in trace if "chat_messages_fts MATCH" in x]
        assert "JOIN chat_messages" not in queries[0].split("LIMIT")[0]
        return len(queries)

    assert equivalent() == 1
    # Simulate a stale FTS index. The unmatched first hit must not consume
    # one slot and displace the authorized row at position 200.
    conn.execute("INSERT INTO chat_messages_fts(rowid,content) VALUES(0,'fjord')")
    assert equivalent() == 2
