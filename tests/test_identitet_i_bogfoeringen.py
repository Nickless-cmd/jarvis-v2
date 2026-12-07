"""Bogføringen bærer sin egen nøgle — også når ContextVar'en er tom.

HVORFOR (7/12-2026): `bind()` blev sat ved tur-start, men målingen i drift efter
deploy viste at `primary` og `agentic_round` stadig stod på 0 % `attempt_id`,
mens cheap-lanerne havde 100 %. Årsagen er ikke at bindingen fejler — den er at
bogføringen sker i en executor-tråd hvis kontekst blev kopieret FØR bindingen,
og at `non_visible_lane_execution` slet ikke sendte nogen identitet.

Rettelsen er at nøglen sendes som et EKSPLICIT argument. `record_cost`
foretrækker et eksplicit felt over ContextVar'en, så rækken kan ikke blive
«kørselsløs» afhængigt af hvilken tråd den skrives fra.

Testen her måler det på den rene funktion — ikke gennem en mock af mekanismen.
Den negative kontrol er `unbind()`: uden nøgle i konteksten SKAL rækken alligevel
have en.
"""
from __future__ import annotations

import pytest

from core.runtime import db_core
from core.services import inference_identity as II
from core.services.visible_run_cost import bogfoer_koerslens_omkostning


@pytest.fixture
def tom_db(tmp_path, monkeypatch):
    """Isoleret base med kun `costs` — nok til at måle bogføringen."""
    p = tmp_path / ".jarvis-v2" / "state" / "jarvis.db"
    p.parent.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(db_core, "DB_PATH", p)
    with db_core.connect() as c:
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS costs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                lane TEXT NOT NULL,
                provider TEXT NOT NULL,
                model TEXT NOT NULL,
                input_tokens INTEGER NOT NULL DEFAULT 0,
                output_tokens INTEGER NOT NULL DEFAULT 0,
                cost_usd REAL NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT '',
                cache_hit_tokens INTEGER NOT NULL DEFAULT 0,
                cache_miss_tokens INTEGER NOT NULL DEFAULT 0,
                user_id TEXT NOT NULL DEFAULT '',
                run_id TEXT NOT NULL DEFAULT '',
                reasoning_tokens INTEGER NOT NULL DEFAULT 0,
                request_id TEXT NOT NULL DEFAULT '',
                attempt_id TEXT NOT NULL DEFAULT '',
                producer TEXT NOT NULL DEFAULT '',
                purpose TEXT NOT NULL DEFAULT '',
                provider_request_id TEXT NOT NULL DEFAULT ''
            )
            """
        )
    return p


class _Run:
    run_id = "visible-test1234"
    lane = "primary"
    provider = "deepseek"
    model = "deepseek-v4-flash"


def _raekker(p):
    with db_core.connect() as c:
        return list(
            c.execute(
                "SELECT lane, run_id, attempt_id, producer, purpose FROM costs"
            )
        )


def test_primary_raekke_faar_noegle_uden_contextvar(tom_db):
    """Den negative kontrol: ingen ContextVar — rækken skal ALLIGEVEL bære en nøgle."""
    II.unbind()
    assert II.current_identity()["attempt_id"] == ""

    bogfoer_koerslens_omkostning(
        _Run(), input_tokens=10, output_tokens=20,
        cache_hit_tokens=0, cache_miss_tokens=10,
    )

    rows = _raekker(tom_db)
    assert len(rows) == 1
    lane, run_id, attempt_id, producer, purpose = rows[0]
    assert lane == "primary"
    assert run_id == "visible-test1234"
    assert attempt_id, "rækken blev kørselsløs — nøglen blev ikke båret eksplicit"
    assert attempt_id == "turn-visible-test1234"
    assert producer == "visible_run"
    assert purpose == "user_turn"


def test_bundet_noegle_bruges_frem_for_fallback(tom_db):
    """Er identiteten bundet, skal den bundne nøgle vinde over fallback'en."""
    with II.attempt("visible_run", "user_turn", attempt_id="att-bundet"):
        bogfoer_koerslens_omkostning(
            _Run(), input_tokens=1, output_tokens=1,
            cache_hit_tokens=0, cache_miss_tokens=1,
        )

    rows = _raekker(tom_db)
    assert len(rows) == 1
    assert rows[0][2] == "att-bundet"


def test_fallback_noegle_er_deterministisk_pr_koersel(tom_db):
    """Samme run skal give samme fallback-nøgle — ikke en ny ved hver skrivning."""
    II.unbind()
    for _ in range(2):
        bogfoer_koerslens_omkostning(
            _Run(), input_tokens=1, output_tokens=1,
            cache_hit_tokens=0, cache_miss_tokens=1,
        )

    rows = _raekker(tom_db)
    assert len(rows) == 2
    assert rows[0][2] == rows[1][2] == "turn-visible-test1234"


def test_frisk_noegle_er_unik():
    """Hvert fysisk forsøg skal kunne skelnes — `new_attempt_id` må ikke genbruge."""
    a = II.new_attempt_id()
    b = II.new_attempt_id()
    assert a and b and a != b
