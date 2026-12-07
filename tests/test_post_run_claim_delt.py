"""Post-run-claimet skal holde på tværs af processer — ikke kun i én.

Vagten var en dict i processen (``_POST_RUN_SEEN``). api og runtime kalder
begge ``_persist_visible_run_outcome`` for samme kørsel, så hver proces havde
sit eget claim — og den dobbeltfyring vagten skulle fjerne, kunne overleve den.
Målt 7/12-2026: op til fire kald pr. run, 1.639 ``personality_vector``-kald på
13 run-id'er, $8,00 i ugen.

Kolonnen ``visible_runs.post_run_claimed_at`` er det afgørende svar. Testen
måler netop det der fejlede før: at claimet stadig holder når processens
hukommelse er væk.
"""
from __future__ import annotations

import uuid

import pytest

from core.runtime.db import connect
from core.runtime.db_visible import claim_post_run, ensure_visible_tables
from core.services import visible_runs_outcomes as vro


@pytest.fixture(scope="module", autouse=True)
def _skema():
    """Kolonnen er doven-migreret ved opstart; testen må ikke afhænge af det."""
    with connect() as c:
        ensure_visible_tables(c)
        c.commit()


@pytest.fixture
def run_id():
    rid = f"claim-{uuid.uuid4().hex[:8]}"
    with connect() as c:
        c.execute(
            "INSERT INTO visible_runs "
            "(run_id, lane, provider, model, status, started_at, finished_at, user_id) "
            "VALUES (?, 'visible', 'proeve', 'proeve', 'completed', "
            "datetime('now'), datetime('now'), '')",
            (rid,),
        )
        c.commit()
    yield rid
    with connect() as c:
        c.execute("DELETE FROM visible_runs WHERE run_id = ?", (rid,))
        c.commit()


def test_kolonnen_er_migreret():
    with connect() as c:
        kolonner = {r[1] for r in c.execute("PRAGMA table_info(visible_runs)")}
    assert "post_run_claimed_at" in kolonner


def test_claimet_overlever_at_processens_hukommelse_forsvinder(run_id):
    """Hele pointen: en ANDEN proces må ikke få den samme kæde igen."""
    assert vro._claim_post_run(run_id) is True
    vro._POST_RUN_SEEN.clear()          # simulerer en anden proces
    assert vro._claim_post_run(run_id) is False


def test_to_kald_uden_om_hukommelsen_faar_kun_et_ja(run_id):
    """Uden om dict-forvagten afgør databasen — og kun ét kald vinder."""
    assert [claim_post_run(run_id), claim_post_run(run_id)] == [True, False]


def test_ukendt_raekke_standser_ikke_kaeden():
    """En manglende projektionsrække må ikke tabe indre noter og self-review."""
    assert claim_post_run(f"findes-ikke-{uuid.uuid4().hex[:8]}") is True


def test_et_claim_der_ikke_kan_skrives_lader_kaeden_koere(run_id, monkeypatch):
    """Fail-open er valget: dobbeltfyring er billigere end tabte data."""
    def sprang(_rid):
        raise OSError("databasen er låst")

    monkeypatch.setattr("core.runtime.db_visible.claim_post_run", sprang)
    assert vro._claim_post_run(run_id) is True
