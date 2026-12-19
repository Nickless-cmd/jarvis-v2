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
    assert "run_id" not in linjer[0]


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


def test_to_brudte_blokke_i_samme_svar_taelles_hver_en_gang(log_sti):
    svar = normalisér(BRUDT + "\n\n" + BRUDT, run_id="run-test-4")
    assert len(_linjer(log_sti)) == 2
    normalisér(svar, run_id="run-test-4")
    assert len(_linjer(log_sti)) == 2


def test_taelling_aggregerer(log_sti):
    taeller.noter("degraderet", fejl="død blok", run_id="r1")
    taeller.noter("degraderet", fejl="død blok", run_id="r2")
    taeller.noter("repareret", fejl="json repareret: x", run_id="r3")

    t = taeller.taelling()
    assert t["i_alt"] == 3
    dag = next(iter(t["pr_dag"]))
    assert t["pr_dag"][dag]["degraderet"] == 2
    assert t["pr_dag"][dag]["repareret"] == 1
    assert t["fejl"]["degraderet"] == 2


def test_taelling_markerer_mulige_tab_naar_dagsloftet_er_naaet(log_sti, monkeypatch):
    monkeypatch.setattr(taeller, "_MAKS_PR_DAG", 2)
    for _ in range(3):
        taeller.noter("degraderet")
    result = taeller.taelling()
    assert result["i_alt"] == 2
    assert result["status"] == "partial"


def test_taelling_uden_fil_er_tom(tmp_path, monkeypatch):
    monkeypatch.setattr(taeller, "_LOG_PATH", tmp_path / "findes_ikke.jsonl")
    t = taeller.taelling()
    assert t["i_alt"] == 0
    assert t["pr_dag"] == {}
    assert t["status"] == "unavailable"


# ---------------------------------------------------------------------------
# Dækning — det andet tal (3/12-2026)
#
# `taelling()` måler render-succes blandt render-FORSØG (77,1 % målt 2/12).
# Dækning er noget andet: andelen af alle svar der overhovedet bærer en flade.
# De to blev forvekslet i MEMORY, hvor 77 % stod som «flade-andelen».
# ---------------------------------------------------------------------------


def _falsk_db(tmp_path, monkeypatch, raekker):
    """Byg en ægte sqlite-fil med samme kolonner som chat_messages."""
    import sqlite3
    from datetime import datetime, timezone

    from core.runtime import db_core

    db = tmp_path / "chat.db"
    con = sqlite3.connect(db)
    con.execute(
        "CREATE TABLE chat_messages (id INTEGER PRIMARY KEY, role TEXT, "
        "content TEXT, content_json TEXT, created_at TEXT, encrypted INTEGER, "
        "workspace_name TEXT DEFAULT 'bjorn')"
    )
    nu = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    con.executemany(
        "INSERT INTO chat_messages (role,content,content_json,created_at,encrypted,workspace_name) "
        "VALUES (?,?,?,?,?,?)",
        [(r[0], r[1], r[2], nu, r[3], r[4] if len(r) > 4 else "bjorn") for r in raekker],
    )
    con.commit()
    con.close()

    def _forb():
        c = sqlite3.connect(db)
        c.row_factory = sqlite3.Row
        return c

    monkeypatch.setattr(db_core, "connect", _forb)


def test_daekning_taeller_begge_kolonner(tmp_path, monkeypatch):
    """Målt 3/12: 91 af 115 flader lå KUN i `content_json`.

    En måling på `content` alene gav 2,6 % hvor den sande dækning var 10,4 %.
    Testen fejler hvis nogen senere fjerner json-grenen.
    """
    _falsk_db(tmp_path, monkeypatch, [
        ("assistant", "kun prosa", '{"blocks":[{"type":"jarvis-ui"}]}', 0),
        ("assistant", "```jarvis-ui\n{}\n```", None, 0),
        ("assistant", "ingen flade", None, 0),
    ])
    d = taeller.daekning(dage=7)
    assert d["svar"] == 3
    assert d["med_flade"] == 2, "en flade der kun står i content_json blev ikke talt"
    assert d["andel"] == pytest.approx(66.7, abs=0.1)


def test_daekning_udelader_krypterede_og_brugere(tmp_path, monkeypatch):
    """113 af 1.949 rækker er krypterede — de kan ikke læses og må ikke trække ned."""
    _falsk_db(tmp_path, monkeypatch, [
        ("assistant", "```jarvis-ui\n{}\n```", None, 0),
        ("assistant", "krypteret", None, 1),
        ("user", "```jarvis-ui\n{}\n```", None, 0),
    ])
    d = taeller.daekning(dage=7)
    assert d["svar"] == 1, "krypterede eller bruger-rækker kom med i nævneren"
    assert d["andel"] == 100.0
    assert d["status"] == "partial"


def test_daekning_ved_db_fejl_rejser_ikke(monkeypatch):
    from core.runtime import db_core

    def _braek():
        raise RuntimeError("SENSITIVE_DB_ERROR")

    monkeypatch.setattr(db_core, "connect", _braek)
    d = taeller.daekning(dage=7)
    assert d["svar"] == 0
    assert d["status"] == "unavailable"
    assert "SENSITIVE_DB_ERROR" not in repr(d)


def test_daekning_afgraenser_til_aktuel_workspace(tmp_path, monkeypatch):
    """Samtaler fra andre workspaces (og 'default'/'') må ikke indgå i tællingen."""
    _falsk_db(tmp_path, monkeypatch, [
        ("assistant", "```jarvis-ui\n{}\n```", None, 0, "bjorn"),
        ("assistant", "ingen flade", None, 0, "michelle"),
        ("assistant", "ingen flade", None, 0, "default"),
        ("assistant", "ingen flade", None, 0, ""),
    ])
    d = taeller.daekning(dage=7)
    assert d["svar"] == 1
    assert d["med_flade"] == 1
    assert d["andel"] == 100.0


def test_daekning_tom_workspace_giver_nul_raekker(tmp_path, monkeypatch):
    """Fail-closed: tom workspace-streng må ALDRIG give alle rækker eller ''-rækker."""
    _falsk_db(tmp_path, monkeypatch, [
        ("assistant", "```jarvis-ui\n{}\n```", None, 0, "bjorn"),
        ("assistant", "```jarvis-ui\n{}\n```", None, 0, ""),
    ])
    monkeypatch.setattr(taeller, "aktuel_samtale_workspace", lambda: "")
    d = taeller.daekning(dage=7)
    assert d["svar"] == 0
    assert d["med_flade"] == 0
    assert d["pr_dag"] == {}
    assert "fejl" not in d
    assert d["status"] == "unavailable"


def test_daekning_uses_same_calendar_window_and_excludes_future(tmp_path, monkeypatch):
    from core.runtime import db_core

    _falsk_db(tmp_path, monkeypatch, [("assistant", "today", None, 0)])
    with db_core.connect() as conn:
        for days in (-7, -6, 1):
            conn.execute(
                "INSERT INTO chat_messages (role,content,created_at,encrypted,workspace_name) "
                "VALUES ('assistant','row',date('now', ?),0,'bjorn')", (f"{days:+d} days",),
            )
    d = taeller.daekning(dage=7)
    assert d["svar"] == 2  # today and six days ago
    assert d["status"] == "ok"
