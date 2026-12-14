"""Aktør-attribution i eventbus og DB — uden HTTP, uden den kørende runtime.

HVAD DER MÅLES HER, OG HVORFOR DET IKKE KAN MÅLES GENNEM TRANSPORTEN
--------------------------------------------------------------------
`tests/test_mcp_real_transport_a1.py` beviser at `CapabilityGate` sætter den
VERIFICEREDE principal som aktør, og at den når frem til `publish()`. Det er
transport-grænsen.

Denne fil måler de to ting transporten ikke kan:

1. **Persistensen.** Aktøren skal fastholdes INDEN eventet overdrages til den
   asynkrone writer. Opløses den først i writer-tråden, er den væk — og
   `EventBus()` tager ingen sti, så writer-tråden åbner sin EGEN forbindelse.
2. **Migrationen.** `events` havde fire kolonner indtil 2/12-2026. En ældre
   base skal kunne migreres uden at historiske rækker får en opdigtet aktør.

ContextVar'ens execution-grænser (worker-tråd, samtidige tasks, oprydning)
måles i `tests/test_context.py`, som hører til `core/eventbus/context.py`.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from core.eventbus.context import with_actor_context

# ---------------------------------------------------------------------------
# Persistens: aktøren skal fastholdes før den asynkrone writer
# ---------------------------------------------------------------------------


def test_publish_persisterer_aktoren_i_samme_række(tmp_path, monkeypatch) -> None:
    """End-to-end uden HTTP: publish → writer-tråd → SQLite `actor_json`."""
    db = tmp_path / "actor.db"
    conn = sqlite3.connect(db)
    conn.execute(
        "CREATE TABLE events ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, "
        "payload_json TEXT NOT NULL, created_at TEXT NOT NULL, actor_json TEXT)"
    )
    conn.commit()
    conn.close()

    from core.runtime import db_core

    # `EventBus()` tager ingen sti: writer-tråden åbner sin EGEN forbindelse
    # gennem `connect()`, som læser `DB_PATH` fra `db_core`. Stien omdirigeres
    # derfor i stedet — ellers skrev testen til den levende base.
    monkeypatch.setattr(db_core, "DB_PATH", Path(db))

    from core.eventbus import bus as bus_mod

    b = bus_mod.EventBus()
    aktor = {"principal_id": "bjorn", "role": "owner", "kind": "tool", "state": "authorized"}

    with with_actor_context(aktor):
        b.publish("tool.mcp_invoked", {"tool": "jarvis_identity"})

    b.flush(timeout=10.0)
    b.stop()

    conn = sqlite3.connect(db)
    raekke = conn.execute(
        "SELECT kind, payload_json, actor_json FROM events WHERE kind = ?",
        ("tool.mcp_invoked",),
    ).fetchone()
    conn.close()

    assert raekke is not None, "eventet blev aldrig persisteret"
    _kind, payload_json, actor_json = raekke
    assert json.loads(payload_json) == {"tool": "jarvis_identity"}, (
        f"payloaden blev ændret af attributionen: {payload_json}"
    )
    assert actor_json is not None, "aktoren blev tabt mellem publish og writer"
    assert json.loads(actor_json) == aktor, actor_json


def test_publish_uden_aktor_lader_kolonnen_vaere_null(tmp_path, monkeypatch) -> None:
    """Et event uden principal (fx heartbeat) må ikke få en opdigtet aktør."""
    db = tmp_path / "uden_aktor.db"
    conn = sqlite3.connect(db)
    conn.execute(
        "CREATE TABLE events ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, "
        "payload_json TEXT NOT NULL, created_at TEXT NOT NULL, actor_json TEXT)"
    )
    conn.commit()
    conn.close()

    from core.runtime import db_core

    monkeypatch.setattr(db_core, "DB_PATH", Path(db))

    from core.eventbus import bus as bus_mod

    b = bus_mod.EventBus()
    b.publish("heartbeat.tick", {"tick": 1})
    b.flush(timeout=10.0)
    b.stop()

    conn = sqlite3.connect(db)
    raekke = conn.execute(
        "SELECT actor_json FROM events WHERE kind = ?", ("heartbeat.tick",)
    ).fetchone()
    conn.close()

    assert raekke is not None
    assert raekke[0] is None, f"et event uden principal fik en aktør: {raekke[0]}"


# ---------------------------------------------------------------------------
# Migration mod en ældre base
# ---------------------------------------------------------------------------


def test_migration_tilfoejer_kolonne_uden_at_roere_historik(tmp_path, monkeypatch) -> None:
    """En base fra før 2/12-2026 skal migreres uden at opdigte aktører.

    Historiske events har ingen kendt aktør. De skal fortsat være NULL —
    ellers ville migrationen tildele 1,06 mio. rækker en ejer de aldrig havde.
    """
    db = tmp_path / "gammel.db"
    conn = sqlite3.connect(db)
    # Det GAMLE skema: fire kolonner, ingen actor_json.
    conn.execute(
        "CREATE TABLE events ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, "
        "payload_json TEXT NOT NULL, created_at TEXT NOT NULL)"
    )
    conn.execute(
        "INSERT INTO events (kind, payload_json, created_at) "
        "VALUES ('tool.mcp_invoked', '{\"tool\": \"gammel\"}', '2026-11-01T10:00:00+00:00')"
    )
    conn.commit()
    conn.close()

    # Migrationsvejen er den huset bruger — en kopi her ville måle noget andet
    # end produktionen. Kilden læses for at bevise at den stadig tjekker
    # kolonnen før den tilføjer den (ellers fejler anden kørsel).
    import inspect

    from core.runtime import db_schema

    kilde = inspect.getsource(db_schema.init_db)
    assert "actor_json" in kilde, "init_db tilføjer ikke længere aktør-kolonnen"
    assert "PRAGMA table_info(events)" in kilde, (
        "migrationen tjekker ikke om kolonnen findes — den ville fejle på anden kørsel"
    )

    monkeypatch.setattr(db_schema, "connect", lambda: _connect_til(db))
    db_schema.init_db()

    conn = sqlite3.connect(db)
    kolonner = {r[1] for r in conn.execute("PRAGMA table_info(events)")}
    assert "actor_json" in kolonner, f"kolonnen blev ikke tilføjet: {kolonner}"

    gammel = conn.execute(
        "SELECT actor_json FROM events WHERE kind = 'tool.mcp_invoked'"
    ).fetchone()
    assert gammel is not None
    assert gammel[0] is None, f"historisk event fik en opdigtet aktør: {gammel[0]}"
    conn.close()

    # Gentagen migration skal være en no-op, ikke en fejl.
    db_schema.init_db()

    conn = sqlite3.connect(db)
    antal = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
    conn.close()
    assert antal == 1, "gentagen migration ændrede historikken"


def _connect_til(sti):
    """Lille context manager så `init_db` kan køre mod en vilkårlig base."""
    import contextlib

    @contextlib.contextmanager
    def _cm():
        conn = sqlite3.connect(sti)
        # `init_db` læser `row["name"]` fra PRAGMA flere steder. Uden
        # row_factory fejler den med "tuple indices must be integers". Den ægte
        # `connect()` sætter den, så testens forbindelse skal gøre det samme
        # for at måle den ægte migrationsvej — ikke en forenklet kopi.
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    return _cm()
