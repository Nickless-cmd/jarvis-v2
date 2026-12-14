import pytest
from core.runtime import db_core
from core.runtime.db_visible import (
    ensure_visible_tables, claim_post_run, post_run_stages_done,
    mark_post_run_stage_done,
)

@pytest.fixture
def db(tmp_path, monkeypatch):
    p = tmp_path / "t.db"
    monkeypatch.setattr(db_core, "DB_PATH", p)
    with db_core.connect() as c:
        ensure_visible_tables(c)
        c.execute("INSERT INTO visible_runs (run_id, lane, provider, model, status, started_at, finished_at) VALUES ('r1','visible','p','m','completed','2026-12-07T00:00:00Z','2026-12-07T00:01:00Z')")
        c.commit()
    return p

def test_stage_tom_naar_ingen_er_stemplet(db):
    assert post_run_stages_done("r1") == set()

def test_stage_stemples_og_lases(db):
    assert mark_post_run_stage_done("r1", "private_layers") is True
    assert post_run_stages_done("r1") == {"private_layers"}

def test_stage_idempotent(db):
    mark_post_run_stage_done("r1", "private_layers")
    assert mark_post_run_stage_done("r1", "private_layers") is False
    assert post_run_stages_done("r1") == {"private_layers"}

def test_to_stages_bevarer_raekkefoelge(db):
    mark_post_run_stage_done("r1", "private_layers")
    mark_post_run_stage_done("r1", "cognitive")
    assert post_run_stages_done("r1") == {"private_layers", "cognitive"}
    with db_core.connect() as c:
        raw = c.execute("SELECT post_run_stages_done FROM visible_runs WHERE run_id='r1'").fetchone()[0]
    assert raw == "private_layers,cognitive"

def test_ukendt_run_giver_tom_maengde(db):
    assert post_run_stages_done("findes-ikke") == set()

def test_claim_og_stage_er_uafhaengige(db):
    assert claim_post_run("r1") is True
    assert claim_post_run("r1") is False
    assert post_run_stages_done("r1") == set()
    mark_post_run_stage_done("r1", "private_layers")
    assert post_run_stages_done("r1") == {"private_layers"}
