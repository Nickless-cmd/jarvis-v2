"""bash→bash-målingen: kæde-definitionen og at dagsserien læser rigtig sqlite."""
from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from scripts.maal_bash_kaeder import dagsserie, tael_kaeder


@pytest.mark.parametrize(
    "runder, forventet",
    [
        ([["bash"], ["bash"], ["bash"]], {"runder": 3, "kaeder": 2, "bash_alene": 3}),
        ([["bash"], ["read_file"], ["bash"]], {"runder": 3, "kaeder": 0, "bash_alene": 2}),
        ([["bash", "bash"], ["bash"]], {"runder": 2, "kaeder": 0, "bash_alene": 1}),
        # En runde uden kald (ren tekst) tæller ikke og bryder ikke kæden.
        ([["bash"], [], ["bash"]], {"runder": 2, "kaeder": 1, "bash_alene": 2}),
        ([], {"runder": 0, "kaeder": 0, "bash_alene": 0}),
    ],
)
def test_tael_kaeder(runder, forventet):
    assert tael_kaeder(runder) == forventet


def test_dagsserie_tildeler_kald_til_runden_paa_tidsstempel(tmp_path):
    db = tmp_path / "j.db"
    nu = datetime.now(UTC).replace(microsecond=0)
    t = lambda s: (nu - timedelta(minutes=10) + timedelta(seconds=s)).strftime("%Y-%m-%dT%H:%M:%S")  # noqa: E731
    with sqlite3.connect(db) as c:
        c.execute("create table events (kind text, created_at text, payload_json text)")
        rows = []
        for n, s in ((1, 0), (2, 10), (3, 20)):
            rows.append(("runtime.agentic_round_start", t(s), json.dumps({"run_id": "r", "round": n})))
        # runde 1 og 2: kun bash → kæde; runde 3: bash + read_file → ingen kæde.
        rows.append(("tool.completed", t(1), json.dumps({"run_id": "r", "tool": "bash"})))
        rows.append(("tool.completed", t(11), json.dumps({"run_id": "r", "tool": "bash"})))
        rows.append(("tool.completed", t(21), json.dumps({"run_id": "r", "tool": "bash"})))
        rows.append(("tool.completed", t(22), json.dumps({"run_id": "r", "tool": "read_file"})))
        c.executemany("insert into events values (?,?,?)", rows)
    serie = dagsserie(db, 2)
    assert len(serie) == 1
    d = serie[0]
    assert (d["runs"], d["runder"], d["kaeder"], d["bash_alene"]) == (1, 3, 1, 2)
    assert d["kaede_andel"] == round(1 / 3, 3)


@pytest.mark.parametrize(
    "andele, forventet",
    [
        ([0.10, 0.10, 0.10], "faerre"),
        ([0.25, 0.25, 0.25], "flere"),
        ([0.16, 0.17, 0.15], None),
    ],
)
def test_vurder_kaeder_dom_mod_stoejgulvet(andele, forventet):
    from scripts.batch_maaling_monitor import vurder_kaeder
    serie = [{"runder": 500, "kaede_andel": a} for a in andele]
    dom, snit, dage = vurder_kaeder(serie)
    assert (dom, dage) == (forventet, 3)
    assert snit == pytest.approx(sum(andele) / 3)


def test_vurder_kaeder_kraever_taellende_dage():
    from scripts.batch_maaling_monitor import vurder_kaeder
    stille = [{"runder": 5, "kaede_andel": 0.0}] * 3
    assert vurder_kaeder(stille) == (None, None, 0)
