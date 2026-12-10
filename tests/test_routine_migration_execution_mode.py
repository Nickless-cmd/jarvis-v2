"""Migrationen skal arve opgavens ÆGTE execution_mode — ikke gætte fra session_id.

MÅLT 29/10-2026: morgenbriefen og medicin-påmindelsen blev migreret som
`background`, fordi migrationen gættede ud fra `recurring_tasks.session_id`,
som er TOM for en opgave sat til `session` (tom betyder «slå den aktive op
nu», ikke «ingen adresse»).

Konsekvensen var ikke kosmetisk: rutine-vejen læser sin EGEN kopi af
klassifikationen (`delivery_policy.classification.execution_mode`), og med
`background` kørte opgaven i en isoleret silo. `routine_runs.status` blev
`succeeded` og `routine_deliveries.status` blev `delivered` — men
`deliver_next` kopierer aldrig resultatteksten til en samtale. Så basen
sagde «leveret» om noget ingen nogensinde så.
"""

from __future__ import annotations

import pytest

from core.services.routine_migration import _definition


def _recurring_row(**overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "source_kind": "recurring",
        "task_id": "rec-test",
        "focus": "Send morgenbrief",
        "interval_minutes": 1440,
        "channel": "auto",
        "session_id": "",
        "execution_mode": "session",
        "user_id": "u1",
        "verified_owner_user_id": "u1",
    }
    row.update(overrides)
    return row


def _mode(definition: dict[str, object]) -> str:
    delivery = dict(definition.get("delivery_policy") or {})
    classification = dict(delivery.get("classification") or {})
    return str(classification.get("execution_mode") or "")


def test_opgavens_egen_mode_vinder_over_tom_session_id() -> None:
    """Kernen i fejlen: `session` + tom `session_id` må ikke blive `background`."""
    definition = _definition(_recurring_row(execution_mode="session", session_id=""))
    assert _mode(definition) == "session"


def test_background_forbliver_background() -> None:
    """Den modsatte retning: en ægte background-opgave må ikke flyttes."""
    definition = _definition(_recurring_row(execution_mode="background", session_id=""))
    assert _mode(definition) == "background"


def test_fallback_til_session_id_naar_kolonnen_mangler() -> None:
    """Rækker fra før kolonnen fandtes: gættet er stadig det bedste vi har."""
    definition = _definition(_recurring_row(execution_mode="", session_id="chat-abc"))
    assert _mode(definition) == "session"


def test_fallback_uden_session_id_giver_background() -> None:
    definition = _definition(_recurring_row(execution_mode="", session_id=""))
    assert _mode(definition) == "background"


def test_ukendt_mode_falder_tilbage_paa_gaettet() -> None:
    """En værdi vi ikke kender må ikke sendes videre som om den var gyldig."""
    definition = _definition(_recurring_row(execution_mode="banana", session_id="chat-abc"))
    assert _mode(definition) == "session"


# ── Den virkelige vej: gennem ``_source_rows`` ──────────────────────────────
#
# Testene ovenfor kalder ``_definition`` med en håndlavet række. Det var
# netop hvorfor fejlen overlevede: ``_source_rows`` leverede hverken
# ``execution_mode`` eller ``session_id`` videre, så ``row.get(...)`` var
# altid ``None`` — og hver recurring-opgave blev migreret som ``background``
# uanset tabellens indhold. En grøn test på komponenten er ikke bevis for
# kæden. Disse to går kilden igennem.


def _recurring_conn(execution_mode: str, session_id: str):
    import sqlite3

    conn = sqlite3.connect(":memory:")
    # ``_selected`` indekserer rækker med kolonnenavn, ligesom ``db_core.connect()``
    # gør i drift. Uden row_factory måler testen sin egen stub, ikke kæden.
    conn.row_factory = sqlite3.Row
    conn.execute(
        """CREATE TABLE recurring_tasks (
            task_id TEXT PRIMARY KEY,
            focus TEXT NOT NULL DEFAULT '',
            source TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'active',
            interval_minutes INTEGER NOT NULL DEFAULT 60,
            channel TEXT NOT NULL DEFAULT 'auto',
            user_id TEXT NOT NULL DEFAULT '',
            structured_recipient TEXT NOT NULL DEFAULT '',
            verified_owner_user_id TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL DEFAULT '',
            execution_mode TEXT NOT NULL DEFAULT 'background',
            session_id TEXT NOT NULL DEFAULT ''
        )"""
    )
    conn.execute(
        "INSERT INTO recurring_tasks "
        "(task_id, focus, user_id, verified_owner_user_id, execution_mode, session_id) "
        "VALUES ('rec-real', 'Send morgenbrief', 'u1', 'u1', ?, ?)",
        (execution_mode, session_id),
    )
    conn.commit()
    return conn


def test_source_rows_baerer_execution_mode_videre() -> None:
    """Kilden skal levere det felt ``_definition`` læser — ellers er læsningen død."""
    from core.services.routine_migration import _source_rows

    rows = _source_rows(_recurring_conn("session", ""))
    recurring = [r for r in rows if r["source_kind"] == "recurring"]
    assert len(recurring) == 1
    assert "execution_mode" in recurring[0], (
        "_source_rows tabte execution_mode — så læser _definition altid None "
        "og migrerer hver opgave som background"
    )
    assert recurring[0]["execution_mode"] == "session"
    assert "session_id" in recurring[0], "fallback-feltet skal også med"


def test_session_opgave_bliver_session_gennem_hele_kaeden() -> None:
    """Kernen i fejlen, målt gennem kilden: ``session`` + tom session_id."""
    from core.services.routine_migration import _source_rows

    rows = _source_rows(_recurring_conn("session", ""))
    recurring = [r for r in rows if r["source_kind"] == "recurring"]
    assert _mode(_definition(recurring[0])) == "session", (
        "en opgave sat til session må ikke migreres som background — det "
        "sendte morgenbriefen i en isoleret silo 29/10-2026"
    )


def test_background_opgave_bliver_background_gennem_hele_kaeden() -> None:
    from core.services.routine_migration import _source_rows

    rows = _source_rows(_recurring_conn("background", ""))
    recurring = [r for r in rows if r["source_kind"] == "recurring"]
    assert _mode(_definition(recurring[0])) == "background"


def _dry_run_row(monkeypatch, **columns: object):
    """Gå gennem `_source_rows` — ikke kun `_classify` — så eksporten testes."""
    import sqlite3

    import core.services.routine_migration as migration

    monkeypatch.setattr(migration, "resolve_canonical_identity", lambda token: token)
    row = {"task_id": "rec-1", "source": "jarvis-tool", "focus": "x",
           "verified_owner_user_id": "u1", "execution_mode": "session",
           "next_fire_at": "2026-12-11T05:15:00+00:00", "weekdays": "",
           "weekday_times": "", "inbox_on_complete": 0, **columns}
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute(f"CREATE TABLE recurring_tasks ({','.join(row)})")
    conn.execute(
        f"INSERT INTO recurring_tasks VALUES ({','.join('?' * len(row))})",
        tuple(row.values()),
    )
    (source,) = migration._source_rows(conn)
    assert {key: source[key] for key in columns} == columns
    assert source["next_fire_at"] == row["next_fire_at"]
    return migration._classify(source)


@pytest.mark.parametrize("columns,reason", [
    ({"execution_mode": "adaptive"}, "adaptive_execution_context"),
    ({"weekdays": "1,2,3,4,5"}, "unsupported_recurrence"),
    ({"weekday_times": '{"1": "06:15"}'}, "unsupported_recurrence"),
    ({"inbox_on_complete": 1}, "unmapped_delivery_semantics"),
])
def test_uudtrykkelige_kilder_quarantines(monkeypatch, columns, reason) -> None:
    owner, classification, _evidence = _dry_run_row(monkeypatch, **columns)
    assert (owner, classification) == (None, reason)


def test_almindelig_kilde_tildeles_stadig(monkeypatch) -> None:
    owner, classification, _evidence = _dry_run_row(monkeypatch)
    assert (owner, classification) == ("u1", "user_private")
