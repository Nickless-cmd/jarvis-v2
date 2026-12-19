"""Scenarie 79 «same-window counters reconciled» — samlet afstemning.

Samme dagsdata køres gennem produktionsstien (`normalisér` → server-tæller, og
`noter_svar` på det normaliserede svar, som `visible_runs_outcomes` gør) og skrives som
chat_messages-rækker. Derefter krydsafstemmes de tre aggregatorer
`flade_server_taeller.taelling()`, `flade_server_taeller.daekning()` og `flade_adoption.maal()`.
Kun midlertidige filer/DB; ingen live-data.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from core.services import flade_adoption as adoption
from core.services import flade_server_taeller as taeller
from core.services.jarvis_ui_guard import normalisér

GYLDIG = '```jarvis-ui\n{"type":"stats","items":[{"label":"a","value":"1"}]}\n```'
REPARERBAR = '```jarvis-ui\n{"type":"stats","items":[{"label":"a","value":"1"},]}\n```'
BRUDT = '```jarvis-ui\n{"type":"stats","items":[{"label":"a","value":"1"}\n```'
PROSA = 'Bare tekst uden flade.'

#: (tekst, antal) — samme dagsdata til alle tre aggregatorer.
DAGSDATA = [(PROSA, 3), (GYLDIG, 2), (REPARERBAR, 2), (BRUDT, 2)]


@pytest.fixture
def vindue(tmp_path, monkeypatch):
    from core.runtime import db_core
    from core.services import jarvis_ui_guard as guard

    monkeypatch.setattr(guard, '_registrér', lambda *a, **k: None)
    monkeypatch.setattr(taeller, '_LOG_PATH', tmp_path / 'server.jsonl')
    monkeypatch.setattr(taeller, '_dag_cache', None)
    monkeypatch.setattr(adoption, '_LOG_PATH', tmp_path / 'adoption.jsonl')
    monkeypatch.setattr(adoption, '_dag_cache', None)

    db = tmp_path / 'chat.db'
    con = sqlite3.connect(db)
    con.execute('CREATE TABLE chat_messages (id INTEGER PRIMARY KEY, role TEXT, content TEXT, '
                'content_json TEXT, created_at TEXT, encrypted INTEGER, workspace_name TEXT)')
    nu = datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')
    for tekst, antal in DAGSDATA:
        for _ in range(antal):
            normaliseret = normalisér(tekst, run_id='r')     # skriver server-tælleren
            adoption.noter_svar(normaliseret, run_id='r')    # skriver adoptionsloggen
            con.execute("INSERT INTO chat_messages (role,content,content_json,created_at,encrypted,workspace_name) "
                        "VALUES ('assistant',?,NULL,?,0,'bjorn')", (normaliseret, nu))
    # Uden for vinduet / ikke-medregnet: må ikke flytte nogen tæller.
    gammel = (datetime.now(UTC) - timedelta(days=30)).strftime('%Y-%m-%dT%H:%M:%SZ')
    con.execute("INSERT INTO chat_messages (role,content,content_json,created_at,encrypted,workspace_name) "
                "VALUES ('assistant',?,NULL,?,0,'bjorn')", (GYLDIG, gammel))
    con.execute("INSERT INTO chat_messages (role,content,content_json,created_at,encrypted,workspace_name) "
                "VALUES ('user',?,NULL,?,0,'bjorn')", (GYLDIG, nu))
    con.commit()
    con.close()

    def _forb():
        c = sqlite3.connect(db)
        c.row_factory = sqlite3.Row
        return c

    monkeypatch.setattr(db_core, 'connect', _forb)
    return datetime.now(UTC).date().isoformat()


def test_79_three_aggregators_reconcile_on_same_day_data(vindue):
    dag = vindue
    antal = {t: n for t, n in DAGSDATA}
    total = sum(antal.values())
    forventet_med = antal[GYLDIG] + antal[REPARERBAR]      # repareret blok bevarer sin flade
    forventet_degraderet = antal[BRUDT]
    forventet_repareret = antal[REPARERBAR]

    t = taeller.taelling(dage=7)
    d = taeller.daekning(dage=7)
    m = adoption.maal(dage=7)

    # 1) Samme nævner: svar i DB-dækning == svar i adoption.
    assert d['svar'] == m['svar'] == total
    # 2) Samme tæller: svar ≥ med_flade, og de to målinger af «med flade» er ens.
    assert d['svar'] >= d['med_flade']
    assert m['svar'] >= m['med_flade']
    assert d['med_flade'] == m['med_flade'] == forventet_med
    assert d['andel'] == m['daekning_pct']
    # 3) Samme dag i alle tre, med samme pr.-dag-tal.
    assert set(d['pr_dag']) == set(m['pr_dag']) == {dag}
    assert d['pr_dag'][dag]['svar'] == m['pr_dag'][dag]['svar'] == total
    assert d['pr_dag'][dag]['med_flade'] == m['pr_dag'][dag]['med_flade'] == forventet_med
    # 4) Server-tæller: degraderet/repareret er præcis hvad dagsdata indeholder.
    assert set(t['pr_dag']) == {dag}
    assert t['pr_dag'][dag].get('degraderet', 0) == forventet_degraderet
    assert t['pr_dag'][dag].get('repareret', 0) == forventet_repareret
    assert t['i_alt'] == forventet_degraderet + forventet_repareret
    # 5) Degraderet+repareret mod adoption: hver blok der blev rørt tilhører ét svar, så summen kan
    #    ikke overstige svar; degraderede svar har mistet fladen, repareredes har den stadig.
    assert t['i_alt'] <= m['svar']
    assert m['svar'] - m['med_flade'] >= forventet_degraderet
    assert m['med_flade'] >= forventet_repareret
    assert m['uparsebare_blokke'] == 0   # degraderede blokke er væk før adoption ser teksten
    # 6) Samme kalendervindue og begge flader ærlige om fuldstændighed.
    assert t['dage'] == d['dage'] == m['dage'] == 7
    assert t['status'] == 'partial' and m['status'] == 'partial' and d['status'] == 'ok'


@pytest.mark.parametrize('dage', [1, 3, 7])
def test_79_window_length_does_not_split_the_three_counters(vindue, dage):
    """Dagens data ligger i alle vinduer; ingen aggregator må give et andet svar-tal end de andre."""
    d, m = taeller.daekning(dage=dage), adoption.maal(dage=dage)
    t = taeller.taelling(dage=dage)
    assert d['svar'] == m['svar']
    assert d['med_flade'] == m['med_flade']
    assert t['i_alt'] == 4   # 2 degraderet + 2 repareret
