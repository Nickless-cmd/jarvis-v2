"""Server-side tælling af degraderede flader — regression for 2/12-2026.

Flade-værnet på den fælles udgang degraderer en brudt `jarvis-ui`-blok, før den
når klienten. Klientloggen kan derfor ikke længere registrere `parse-null` for
den — tælleren her er den anden side af samme måling.

Testen rammer den faktiske søm: `normalisér` kaldes som i drift, og der læses i
den fil tælleren selv skrev.
"""
from __future__ import annotations

import json

import pytest

from core.services import flade_server_taeller as taeller
from core.services.jarvis_ui_guard import normalisér

#: Ægte form: `items`-arrayet lukkes aldrig, så blokken kan hverken parses
#: eller repareres. Det er samme fejlklasse som den målte `comparison`-blok
#: 2/12-2026, hvor `]` manglede i et `values`-array.
BRUDT = '```jarvis-ui\n{"type":"stats","items":[{"label":"a","value":"1"}\n```'
GYLDIG = '```jarvis-ui\n{"type":"stats","items":[{"label":"a","value":"1"}]}\n```'


@pytest.fixture(autouse=True)
def _stille_incident(monkeypatch):
    """Incident-registreringen er en anden kanal — den må ikke skrive i testen."""
    from core.services import jarvis_ui_guard as guard
    monkeypatch.setattr(guard, "_registrér", lambda *a, **k: None)


@pytest.fixture()
def log_sti(tmp_path, monkeypatch):
    sti = tmp_path / "flade_server_log.jsonl"
    monkeypatch.setattr(taeller, "_LOG_PATH", sti)
    monkeypatch.setattr(taeller, "_dag_cache", None)
    return sti


def _linjer(sti) -> list[dict]:
    if not sti.exists():
        return []
    return [
        json.loads(linje)
        for linje in sti.read_text(encoding="utf-8").splitlines()
        if linje.strip()
    ]


def test_brudt_blok_taelles(log_sti):
    ud = normalisér(BRUDT, run_id="run-test-1")
    assert "```jarvis-ui" not in ud, "værnet degraderede ikke blokken"
    linjer = _linjer(log_sti)
    assert len(linjer) == 1
    assert linjer[0]["udfald"] == "degraderet"
    assert linjer[0]["run_id"] == "run-test-1"


def test_gyldig_blok_taelles_ikke(log_sti):
    ud = normalisér(GYLDIG, run_id="run-test-2")
    assert "```jarvis-ui" in ud, "en gyldig blok må ikke degraderes"
    assert _linjer(log_sti) == []


def test_allerede_degraderet_taelles_ikke_igen(log_sti):
    """Idempotens: markøren findes allerede, så andet gennemløb tæller nul."""
    foerste = normalisér(BRUDT, run_id="run-test-3")
    assert _linjer(log_sti), "første gennemløb skulle tælle"
    normalisér(foerste, run_id="run-test-3")
    assert len(_linjer(log_sti)) == 1, "samme blok blev talt to gange"


def test_taelling_aggregerer(log_sti):
    taeller.noter("degraderet", fejl="død blok", run_id="r1")
    taeller.noter("degraderet", fejl="død blok", run_id="r2")
    taeller.noter("repareret", fejl="json repareret: x", run_id="r3")

    t = taeller.taelling()
    assert t["i_alt"] == 3
    dag = next(iter(t["pr_dag"]))
    assert t["pr_dag"][dag]["degraderet"] == 2
    assert t["pr_dag"][dag]["repareret"] == 1
    assert t["fejl"]["død blok"] == 2


def test_taelling_uden_fil_er_tom(tmp_path, monkeypatch):
    monkeypatch.setattr(taeller, "_LOG_PATH", tmp_path / "findes_ikke.jsonl")
    t = taeller.taelling()
    assert t["i_alt"] == 0
    assert t["pr_dag"] == {}
