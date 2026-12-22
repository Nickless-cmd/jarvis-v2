"""Regressionsevidens for den indsnævrede seks-timers-fejer (`luk_forældede_informerende`).

Fejeren ændrede produktionsadfærd i 758ef7dda: den lukkede før ALLE ikke-gatende poster 6 timer efter visning; nu lukker den
kun poster hvis kildetype IKKE bærer en behandlings-/leveringsforpligtelse. Tabellen herunder er de kildetyper der FAKTISK er
fejet i produktion (målt 23/12-2026, CT105: 1.748 historiske sweeps) — hver med den forventede afgørelse, og hele resultatet
(status, grund, antal) asserteres, ikke kun tælleren.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import pytest

from core.runtime import db_inbox

BRUGER = "cec46ec0-kanonisk"
GRUND = "informerende post — vist og udsat efter 6 timer"

#: (kildetype, antal historisk fejet i produktion, bliver den fejet nu?)
PRODUKTION = [
    ("digest", 848, False), ("nexus", 561, False), ("run_closure", 104, True), ("genstart", 51, True),
    ("vaekning", 33, False), ("dream", 26, True), ("background_attention", 25, True), ("scheduled", 24, False),
    ("worktree_decision", 19, False), ("recurring", 18, True), ("agent_result", 17, False), ("afvist_run", 14, True),
    ("wakeup", 5, False), ("routine_event", 2, False), ("ci_svar", 1, False),
]


@pytest.fixture
def db(monkeypatch, tmp_path):
    sti = tmp_path / "inbox.db"

    @contextmanager
    def _connect():
        k = sqlite3.connect(sti, timeout=5.0)
        k.row_factory = sqlite3.Row
        try:
            yield k
            k.commit()
        finally:
            k.close()

    monkeypatch.setattr(db_inbox, "connect", _connect)
    monkeypatch.setattr(db_inbox, "_skema_klar", False)
    return sti


def _ts(sek: float) -> str:
    return (datetime.now(UTC) + timedelta(seconds=sek)).isoformat()


def _post(kilde: str, kt: str, *, vist: str, kraever: bool = False, bloker: bool = False) -> None:
    db_inbox.opret_eller_hent(bruger_id=BRUGER, kildetype=kt, kilde_id=kilde, kraever_handling=kraever)
    with db_inbox.connect() as c:
        c.execute("UPDATE inbox_items SET vist_at = ?, bloker = ? WHERE kilde_id = ?", (vist, int(bloker), kilde))


def _raekke(kilde: str) -> dict:
    with db_inbox.connect() as c:
        return dict(c.execute("SELECT status, afgjort_grund, kraever_handling FROM inbox_items WHERE kilde_id = ?", (kilde,)).fetchone())


@pytest.mark.parametrize("kt,antal,fejes", PRODUKTION)
def test_hver_produktions_kildetype_faar_den_forventede_afgoerelse(db, kt, antal, fejes):
    assert antal > 0
    _post(f"p-{kt}", kt, vist=_ts(-7 * 3600))
    r = db_inbox.luk_forældede_informerende()
    forventet = ({"status": "drop", "afgjort_grund": GRUND, "kraever_handling": 0} if fejes
                 else {"status": "aaben", "afgjort_grund": "", "kraever_handling": 0})
    assert r == {"status": "ok", "opryddet": 1 if fejes else 0}
    assert {k: (v or "") if k == "afgjort_grund" else v for k, v in _raekke(f"p-{kt}").items()} == forventet


def test_de_beskyttede_typer_daekker_praecis_de_forpligtende_produktionstyper(db):
    beskyttet = {kt for kt, _, fejes in PRODUKTION if not fejes}
    assert beskyttet <= db_inbox.FORPLIGTENDE_KILDETYPER
    assert {kt for kt, _, fejes in PRODUKTION if fejes}.isdisjoint(db_inbox.FORPLIGTENDE_KILDETYPER)


@pytest.mark.parametrize("navn,vist,kraever,bloker", [
    ("under-graense", -5 * 3600, False, False),      # kun 5 t siden visning
    ("aldrig-vist", None, False, False),             # vist_at tom
    ("kraever-handling", -48 * 3600, True, False),
    ("blokerer", -48 * 3600, False, True),
])
def test_graenser_gaelder_ogsaa_for_ikke_forpligtende_typer(db, navn, vist, kraever, bloker):
    _post(navn, "run_closure", vist="" if vist is None else _ts(vist), kraever=kraever, bloker=bloker)
    assert db_inbox.luk_forældede_informerende() == {"status": "ok", "opryddet": 0}
    assert _raekke(navn)["status"] == "aaben"


def test_en_blandet_pulje_fejes_praecis_som_tabellen_siger(db):
    for kt, _, _ in PRODUKTION:
        _post(f"m-{kt}", kt, vist=_ts(-48 * 3600))
    r = db_inbox.luk_forældede_informerende()
    fejet = {kt for kt, _, f in PRODUKTION if f}
    assert r == {"status": "ok", "opryddet": len(fejet)}
    assert {kt for kt, _, _ in PRODUKTION if _raekke(f"m-{kt}")["status"] == "drop"} == fejet
