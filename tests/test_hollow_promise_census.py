"""Optælling af tomme løfter — den ægte rate, uafhængigt af hvad værnet greb.

Bygget mod en RIGTIG sqlite-database frem for mocks: hele pointen med
folketællingen er SQL'en, og en mock ville teste at jeg kan skrive en mock.
"""
from __future__ import annotations

import sqlite3

import pytest

from core.services import hollow_promise_census as hpc


def _seed(sti):
    """Minimal skygge af de to tabeller optællingen læser."""
    c = sqlite3.connect(sti)
    c.executescript("""
        CREATE TABLE chat_messages (message_id TEXT, session_id TEXT, role TEXT,
                                    content TEXT, created_at TEXT,
                                    workspace_name TEXT DEFAULT 'bjorn');
        CREATE TABLE visible_runs (run_id TEXT, model TEXT,
                                   started_at TEXT, finished_at TEXT, session_id TEXT);
        CREATE TABLE events (kind TEXT, payload_json TEXT, created_at TEXT);
    """)
    return c


def _tid(minut, sekund=0):
    return f"2999-01-01T00:{minut:02d}:{sekund:02d}+00:00"


@pytest.fixture
def db(tmp_path, monkeypatch):
    sti = tmp_path / "t.db"
    c = _seed(str(sti))

    def _forbind():
        forb = sqlite3.connect(str(sti))
        forb.row_factory = None
        return forb

    monkeypatch.setattr(hpc, "connect", _forbind)
    monkeypatch.setattr(hpc, "_since", lambda hours: "2000-01-01T00:00:00+00:00")
    return c


def _tur(c, session, model, minut, svar, med_vaerktoej, workspace="bjorn"):
    c.execute("INSERT INTO visible_runs VALUES (?,?,?,?,?)",
              (f"run-{minut}", model, _tid(minut), _tid(minut + 1), session))
    # Rækkefølgen INDE i turen bærer betydningen: bruger → (værktøj) → svar.
    c.execute("INSERT INTO chat_messages VALUES (?,?,?,?,?,?)",
              (f"u{minut}", session, "user", "gør noget", _tid(minut, 1), workspace))
    if med_vaerktoej:
        c.execute("INSERT INTO chat_messages VALUES (?,?,?,?,?,?)",
                  (f"t{minut}", session, "tool", "[resultat]", _tid(minut, 20), workspace))
    c.execute("INSERT INTO chat_messages VALUES (?,?,?,?,?,?)",
              (f"a{minut}", session, "assistant", svar, _tid(minut, 40), workspace))
    c.commit()


def test_et_loefte_uden_vaerktoej_taelles_som_tomt(db):
    _tur(db, "s1", "vision", 10, "Lad mig tjekke config'en.", med_vaerktoej=False)
    r = hpc.census(24)
    assert r["models"][0]["hollow"] == 1
    assert r["hollow_total"] == 1


def test_samme_loefte_MED_et_vaerktoejskald_er_ikke_tomt(db):
    _tur(db, "s1", "vision", 10, "Lad mig tjekke config'en.", med_vaerktoej=True)
    assert hpc.census(24)["hollow_total"] == 0


def test_et_svar_uden_loefte_er_ikke_tomt(db):
    """Mange svar behøver slet ikke et værktøj. Kun de LOVEDE tæller."""
    _tur(db, "s1", "vision", 10, "Ja, det er rigtigt.", med_vaerktoej=False)
    assert hpc.census(24)["hollow_total"] == 0


def test_raten_regnes_pr_model(db):
    _tur(db, "s1", "vision", 10, "Lad mig tjekke config'en.", med_vaerktoej=False)
    _tur(db, "s1", "vision", 20, "Lad mig hente loggen.", med_vaerktoej=False)
    _tur(db, "s1", "flash", 30, "Lad mig tjekke config'en.", med_vaerktoej=True)
    pr_model = {m["model"]: m for m in hpc.census(24)["models"]}
    assert pr_model["vision"]["hollow_pct"] == 100.0
    assert pr_model["flash"]["hollow_pct"] == 0.0


def test_overlappende_runs_taeller_ikke_samme_svar_flere_gange(db):
    """Første udgave brugte et JOIN og matchede ét svar mod hvert overlappende
    run — 1.959 «ture» hvor der var nogle få snese."""
    _tur(db, "s1", "vision", 10, "Lad mig tjekke config'en.", med_vaerktoej=False)
    db.execute("INSERT INTO visible_runs VALUES (?,?,?,?,?)",
               ("run-overlap", "flash", _tid(9), _tid(30), "s1"))
    db.commit()
    r = hpc.census(24)
    assert sum(m["turns"] for m in r["models"]) == 1


def test_samtidig_anden_session_kan_ikke_overtage_model_eller_runstart(db):
    _tur(db, "s1", "vision", 10, "Lad mig tjekke config'en.", med_vaerktoej=True)
    db.execute("INSERT INTO visible_runs VALUES (?,?,?,?,?)",
               ("andet-run", "flash", _tid(10, 30), _tid(11), "s2"))
    db.commit()
    r = hpc.census(24)
    assert r["models"] == [{"model": "vision", "turns": 1, "hollow": 0, "hollow_pct": 0.0}]
    assert r["unmatched_run_messages"] == 0


def test_svar_uden_match_i_samme_session_vises_som_umaalt(db):
    _tur(db, "s1", "vision", 10, "Lad mig tjekke config'en.", med_vaerktoej=False)
    db.execute("UPDATE visible_runs SET session_id = ''")
    db.commit()
    r = hpc.census(24)
    assert r["models"] == []
    assert r["unmatched_run_messages"] == 1
    assert r["guard_scope"] == "workspace"


def test_en_daarlig_database_giver_tomt_svar_ikke_en_exception(monkeypatch):
    monkeypatch.setattr(hpc, "connect",
                        lambda: (_ for _ in ()).throw(RuntimeError("nede")))
    r = hpc.census(24)
    assert r["available"] is False and r["models"] == []


def test_census_afgraenser_til_aktuel_workspace_og_tom_giver_intet(db, monkeypatch):
    _tur(db, "s1", "vision", 10, "Lad mig tjekke config'en.", med_vaerktoej=False, workspace="bjorn")
    _tur(db, "s2", "vision", 20, "Lad mig tjekke config'en.", med_vaerktoej=False, workspace="michelle")
    _tur(db, "s3", "vision", 30, "Lad mig tjekke config'en.", med_vaerktoej=False, workspace="")
    r = hpc.census(24)
    assert r["hollow_total"] == 1
    assert sum(m["turns"] for m in r["models"]) == 1

    monkeypatch.setattr(hpc, "aktuel_samtale_workspace", lambda: "")
    r_tom = hpc.census(24)
    assert r_tom["available"] is True
    assert r_tom["hollow_total"] == 0
    assert r_tom["models"] == []


# ── Planen, ikke kun resultatet (26/9-2026) ─────────────────────────────


def test_optaellingen_scanner_ikke_hele_visible_runs_pr_raekke(tmp_path):
    """Uden indeks kostede folketællingen en kerne i døgndrift.

    `_MODEL_FOR_MSG` er `? BETWEEN r.started_at AND r.finished_at ORDER BY
    r.started_at DESC LIMIT 1`. Uden et indeks på tidsvinduet gav SQLite
    `SCAN r` + `USE TEMP B-TREE FOR ORDER BY` for HVER ydre række. Målt på
    CT105: 28,4 ms pr. opslag mod 19.883 rækker × 72.224 ydre rækker = 34
    minutter for én gennemgang — og delforespørgslen står tre steder i planen.

    Testen pinner PLANEN og ikke indeksets navn: det er ikke navnet der gør
    arbejdet, og et omdøbt indeks der stadig virker skal ikke fælde den.
    """
    sti = tmp_path / "plan.db"
    c = sqlite3.connect(sti)
    c.executescript("""
        CREATE TABLE visible_runs (run_id TEXT, model TEXT,
                                   started_at TEXT, finished_at TEXT);
        CREATE INDEX idx_visible_runs_vindue ON visible_runs(started_at, finished_at);
    """)
    plan = "\n".join(
        str(r[-1]) for r in c.execute(
            "EXPLAIN QUERY PLAN "
            "SELECT r.model FROM visible_runs r "
            "WHERE ? BETWEEN r.started_at AND r.finished_at "
            "ORDER BY r.started_at DESC LIMIT 1", ("x",))
    )
    c.close()
    assert "SCAN r" not in plan, plan
    assert "TEMP B-TREE" not in plan, plan


def test_indeksene_staar_i_skemaet_saa_en_frisk_db_faar_dem():
    """Et indeks der kun findes i produktionen er ikke et indeks — det er et
    uheld der endnu ikke er sket på den næste maskine."""
    import inspect

    from core.runtime import db_schema, db_visible

    assert "idx_visible_runs_vindue" in inspect.getsource(db_visible.ensure_visible_tables)
    assert "idx_chat_messages_rolle_tid" in inspect.getsource(db_schema)


def test_escaped_er_none_naar_kilderne_modsiger_hinanden(db):
    """MÅLT 12/12-2026: 24 t gav 18 løfter mod 5 fyringer («13 escaped»),
    mens 7 døgn gav ca. 135 mod 238 — differencen bliver NEGATIV.

    Den gamle `max(tomme - detected, 0)` gjorde den uenighed til «nul slap
    forbi»: samme adfærd, modsatrettet konklusion, alt efter vinduet. Et loft
    der klampes i nul kan ikke skelnes fra en ægte nul. Nu er svaret `None`.
    """
    _tur(db, "s1", "vision", 10, "Lad mig tjekke config'en.", med_vaerktoej=False)
    for minut in (11, 12, 13):
        db.execute("INSERT INTO events VALUES (?,?,?)",
                   ("runtime.hollow_promise_detected",
                    '{"workspace_name":"bjorn"}', _tid(minut)))
    db.commit()
    r = hpc.census(24)
    assert r["hollow_total"] == 1
    assert r["guard_detected"] == 3
    assert r["escaped"] is None
    assert r["sources_consistent"] is False


# ── Den autonome tur har ingen bruger at måle «før» imod (13/12-2026) ────────
# MÅLT i drift (7 døgn, 1.181 assistantsvar): 137 flag med den gamle grænse.
# 114 af dem lå i sessioner UDEN nogen bruger-række, og 103 af dem tilhørte
# runs der kaldte værktøjer (tool.completed findes for run_id'et).
# Årsagen er aritmetisk, ikke en vurdering: `MAX(u.created_at)` over nul
# brugermeddelelser er NULL, og `t.created_at > NULL` er NULL — så COUNT blev
# 0 uanset hvor mange værktøjer kørslen faktisk kaldte. Autonome kørsler blev
# dermed pr. konstruktion dømt som «ingen værktøjskald».
# Den første rettelse (`COALESCE` til '') gav 8 af 69 i stedet for 137 af 409,
# men lækkede værktøjer mellem autonome runs. Run-start er den endelige grænse.

def _autonom_tur(c, session, model, minut, svar, med_vaerktoej):
    """En kørsel uden brugermeddelelse — sådan ser auto-heartbeat ud."""
    c.execute("INSERT INTO visible_runs VALUES (?,?,?,?,?)",
              (f"run-{minut}", model, _tid(minut), _tid(minut + 1), session))
    if med_vaerktoej:
        c.execute("INSERT INTO chat_messages VALUES (?,?,?,?,?,?)",
                  (f"t{minut}", session, "tool", "[resultat]", _tid(minut, 20), "bjorn"))
    c.execute("INSERT INTO chat_messages VALUES (?,?,?,?,?,?)",
              (f"a{minut}", session, "assistant", svar, _tid(minut, 40), "bjorn"))
    c.commit()


def test_autonom_tur_der_kaldte_vaerktoejer_er_ikke_tom(db):
    """Uden denne gren dømmer folketællingen hver autonom kørsel som tom."""
    _autonom_tur(db, "auto-1", "vision", 10, "Lad mig tjekke config'en.", med_vaerktoej=True)
    assert hpc.census(24)["hollow_total"] == 0


def test_autonom_tur_helt_uden_vaerktoejer_er_stadig_tom(db):
    """Retningen må ikke blive «alt autonome er fint» — intet kald er intet kald."""
    _autonom_tur(db, "auto-2", "vision", 10, "Lad mig tjekke config'en.", med_vaerktoej=False)
    assert hpc.census(24)["hollow_total"] == 1


# ── side-af453b29a5 / side-82da7dd782 ────────────────────────────────────────

def test_to_autonome_runs_i_samme_session_run_A_frikender_ikke_run_B(db):
    """Kryds-run-lækage: grænsen var '' uden bruger-række, så A's værktøj talte for B."""
    _autonom_tur(db, "auto-samme", "vision", 10, "Lad mig tjekke config'en.", med_vaerktoej=True)
    _autonom_tur(db, "auto-samme", "vision", 20, "Lad mig hente loggen.", med_vaerktoej=False)
    r = hpc.census(24)
    assert r["models"] == [
        {"model": "vision", "turns": 2, "hollow": 1, "hollow_pct": 50.0},
    ]
    assert r["hollow_total"] == 1


def _med_guard(db, antal):
    for i in range(antal):
        db.execute("INSERT INTO events VALUES (?,?,?)",
                   ("runtime.hollow_promise_detected",
                    '{"workspace_name":"bjorn"}', _tid(11, i)))
    db.commit()


def test_escaped_er_aldrig_et_tal_og_kan_ikke_skifte_fortegn_mellem_vinduer(db):
    """Samme data, to «vinduer» (guard-antal under/over census) → samme konklusion."""
    _tur(db, "s1", "vision", 10, "Lad mig tjekke config'en.", med_vaerktoej=False)
    _med_guard(db, 0)
    under = hpc.census(24)
    _med_guard(db, 3)
    over = hpc.census(168)
    for r in (under, over):
        assert r["escaped"] is None
        assert r["sources_consistent"] is False
    assert under["hollow_total"] == over["hollow_total"] == 1


def test_loefte_i_census_og_grebet_taelles_ikke_to_gange(db):
    _tur(db, "s1", "vision", 10, "Lad mig tjekke config'en.", med_vaerktoej=False)
    _med_guard(db, 1)
    r = hpc.census(24)
    assert r["hollow_total"] == 1 and r["guard_detected"] == 1
    assert r["escaped"] is None  # ingen subtraktion af uidentitetsmatchede mængder


def test_guard_tal_afgraenses_til_census_workspace_med_session_fallback(db):
    """Nye events matcher på workspace_name; ældre events uden feltet matcher på session_id."""
    _tur(db, "s1", "vision", 10, "Lad mig tjekke config'en.", med_vaerktoej=False, workspace="bjorn")
    _tur(db, "s2", "vision", 20, "Lad mig tjekke config'en.", med_vaerktoej=False, workspace="michelle")
    db.executemany(
        "INSERT INTO events VALUES (?,?,?)",
        [
            ("runtime.hollow_promise_detected", '{"workspace_name":"bjorn"}', _tid(11)),
            ("runtime.hollow_promise_detected", '{"workspace_name":"michelle"}', _tid(12)),
            ("runtime.hollow_promise_detected", '{"session_id":"s1"}', _tid(13)),
            ("runtime.hollow_promise_detected", '{"session_id":"s2"}', _tid(14)),
            ("runtime.hollow_promise_detected", '{}', _tid(15)),
            ("runtime.hollow_promise_outcome",
             '{"workspace_name":"bjorn","resolved":true}', _tid(16)),
            ("runtime.hollow_promise_outcome",
             '{"workspace_name":"michelle","resolved":true}', _tid(17)),
            ("runtime.hollow_promise_outcome",
             '{"session_id":"s1","resolved":true}', _tid(18)),
        ],
    )
    db.commit()

    r = hpc.census(24)
    assert r["guard_scope"] == "workspace"
    assert r["guard_detected"] == 2
    assert r["guard_resolved"] == 2


def test_overlappende_runs_i_samme_session_bruger_beskedens_run_id(tmp_path, monkeypatch):
    """Når `chat_messages.run_id` er udfyldt, kan et samtidigt run i samme session
    hverken stjæle modelattributionen eller frikende et værktøjsløst run."""
    sti = tmp_path / "run_id.db"
    c = sqlite3.connect(str(sti))
    c.executescript("""
        CREATE TABLE chat_messages (message_id TEXT, session_id TEXT, role TEXT,
                                    content TEXT, created_at TEXT,
                                    workspace_name TEXT DEFAULT 'bjorn',
                                    run_id TEXT NOT NULL DEFAULT '');
        CREATE TABLE visible_runs (run_id TEXT UNIQUE, model TEXT,
                                   started_at TEXT, finished_at TEXT, session_id TEXT);
        CREATE TABLE events (kind TEXT, payload_json TEXT, created_at TEXT);
    """)
    c.execute("INSERT INTO visible_runs VALUES (?,?,?,?,?)",
              ("run-a", "vision", _tid(10, 0), _tid(11, 0), "s1"))
    c.execute("INSERT INTO visible_runs VALUES (?,?,?,?,?)",
              ("run-b", "flash", _tid(10, 10), _tid(11, 30), "s1"))
    # run-b kaldte et værktøj kl. 10:20 — det må IKKE frikende run-a's svar kl. 10:40.
    c.execute("INSERT INTO chat_messages VALUES (?,?,?,?,?,?,?)",
              ("t-b", "s1", "tool", "[resultat]", _tid(10, 20), "bjorn", "run-b"))
    c.execute("INSERT INTO chat_messages VALUES (?,?,?,?,?,?,?)",
              ("a-a", "s1", "assistant", "Lad mig tjekke config'en.", _tid(10, 40), "bjorn", "run-a"))
    c.commit()
    c.close()

    def _forbind():
        forb = sqlite3.connect(str(sti))
        forb.row_factory = None
        return forb

    monkeypatch.setattr(hpc, "connect", _forbind)
    monkeypatch.setattr(hpc, "_since", lambda hours: "2000-01-01T00:00:00+00:00")

    r = hpc.census(24)
    assert r["models"] == [{
        "model": "vision", "turns": 1, "hollow": 1, "hollow_pct": 100.0,
    }]
    assert r["hollow_total"] == 1
    assert r["unmatched_run_messages"] == 0


# ── Spor-klassifikation: annonceret → forsøgt → afsluttet → tomt/fejlet → anvendt → leveret ──
#
# Mandat 29/12-2026: Jarvis sagde at der intet kald var bag løftet, og at det
# var hans turstruktur alene. Sporene understøttede det ikke. Klassifikatoren
# skal svare faktuelt på «brugte du værktøjet, eller gav det tomt resultat?»
# uden at gætte — og give «ukendt» når sporet mangler.


def _spor_db(tmp_path, monkeypatch):
    """Egen DB med run_id-kolonnen og det FAKTISKE skema (uden tool_name).

    Målt 29/12-2026 (PR #71): skemaet i db_schema.py har ingen ``tool_name``.
    En fixture der opfandt kolonnen skjulte at SELECT'et fejlede i drift (1 → 0).
    """
    sti = tmp_path / "spor.db"
    c = sqlite3.connect(str(sti))
    c.executescript("""
        CREATE TABLE chat_messages (message_id TEXT, session_id TEXT, role TEXT,
                                    content TEXT, created_at TEXT,
                                    workspace_name TEXT DEFAULT 'bjorn',
                                    run_id TEXT NOT NULL DEFAULT '');
        CREATE TABLE visible_runs (run_id TEXT UNIQUE, model TEXT,
                                   started_at TEXT, finished_at TEXT, session_id TEXT);
        CREATE TABLE events (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT,
                             payload_json TEXT, created_at TEXT);
    """)
    c.commit()

    def _forbind():
        forb = sqlite3.connect(str(sti))
        forb.row_factory = None
        return forb

    monkeypatch.setattr(hpc, "connect", _forbind)
    return c


def _event(c, kind, payload, tid):
    import json
    c.execute("INSERT INTO events (kind, payload_json, created_at) VALUES (?,?,?)",
              (kind, json.dumps(payload), tid))
    c.commit()


def _besked(c, mid, rolle, indhold, tid, run_id, tool_name=""):
    # tool_name er bevaret i signaturen for eksisterende kald, men skemaet har
    # ingen sådan kolonne — rækken bærer kun sit indhold og sin run_id.
    c.execute("INSERT INTO chat_messages VALUES (?,?,?,?,?,?,?)",
              (mid, "s1", rolle, indhold, tid, "bjorn", run_id))
    c.commit()


def test_loefte_uden_vaerktoej_er_annonceret_ikke_ukendt(tmp_path, monkeypatch):
    """Et løfte uden noget kald er den ægte tomme-løfte-tilstand."""
    c = _spor_db(tmp_path, monkeypatch)
    _besked(c, "a1", "assistant", "Lad mig tjekke config'en.", _tid(10, 40), "run-1")
    r = hpc.klassificer_spor("run-1", final_text="Lad mig tjekke config'en.")
    assert r["tilstand"] == "annonceret"
    assert r["kæde"]["annonceret"] is True
    assert r["kæde"]["forsoegt"] is False


def test_kald_med_ok_status_er_afsluttet(tmp_path, monkeypatch):
    c = _spor_db(tmp_path, monkeypatch)
    _event(c, "tool.completed", {"tool": "read_file", "status": "ok", "run_id": "run-2"}, _tid(10, 20))
    _besked(c, "t2", "tool", "[indhold]", _tid(10, 20), "run-2", "read_file")
    r = hpc.klassificer_spor("run-2", final_text="Lad mig tjekke config'en.")
    assert r["kæde"]["forsoegt"] is True
    assert r["kæde"]["afsluttet"] is True
    assert r["tilstand"] == "afsluttet"


def test_kald_med_fejlstatus_er_tomt_eller_fejlet(tmp_path, monkeypatch):
    """Et fejlet kald er ikke det samme som et afsluttet kald."""
    c = _spor_db(tmp_path, monkeypatch)
    _event(c, "tool.completed", {"tool": "read_file", "status": "error", "run_id": "run-3"}, _tid(10, 20))
    _besked(c, "t3", "tool", "[fejl]", _tid(10, 20), "run-3", "read_file")
    r = hpc.klassificer_spor("run-3", final_text="Lad mig tjekke config'en.")
    assert r["kæde"]["afsluttet"] is False
    assert r["kæde"]["tomt_eller_fejlet"] is True
    assert r["tilstand"] == "tomt_eller_fejlet"


def test_tomt_resultat_er_ikke_et_fejlet_kald(tmp_path, monkeypatch):
    """En tool-række med tomt indhold er «tomt», ikke «fejlet»."""
    c = _spor_db(tmp_path, monkeypatch)
    _event(c, "tool.completed", {"tool": "inbox", "status": "ok", "run_id": "run-4"}, _tid(10, 20))
    _besked(c, "t4", "tool", "   ", _tid(10, 20), "run-4", "inbox")
    r = hpc.klassificer_spor("run-4", final_text="Lad mig tjekke indbakken.")
    assert r["bevis"]["tomme_rows"] == 1
    assert r["kæde"]["tomt_eller_fejlet"] is True


def test_resultat_gemt_naar_modellen_svarede_efter(tmp_path, monkeypatch):
    """En assistant-række efter tool-rækken er «gemt» — ikke «anvendt»/«leveret».

    ChatGPTs modprøve (29/12-2026, PR #71): en tool-række efterfulgt af
    uvedkommende assistant-tekst er ikke belæg for inklusion i næste modelkald.
    """
    c = _spor_db(tmp_path, monkeypatch)
    _event(c, "tool.completed", {"tool": "read_file", "status": "ok", "run_id": "run-5"}, _tid(10, 20))
    _besked(c, "t5", "tool", "[indhold]", _tid(10, 20), "run-5", "read_file")
    _besked(c, "a5", "assistant", "Filen siger X.", _tid(10, 40), "run-5")
    r = hpc.klassificer_spor("run-5", final_text="Filen siger X.")
    assert r["kæde"]["gemt"] is True
    assert r["kæde"]["anvendt"] is False
    assert r["kæde"]["leveret"] is False
    assert r["tilstand"] == "gemt"


def test_assistant_raekke_alene_er_gemt_ikke_leveret(tmp_path, monkeypatch):
    """ChatGPTs modprøve: tom events-tabel + kun én assistant-række → gemt."""
    c = _spor_db(tmp_path, monkeypatch)
    _besked(c, "a6", "assistant", "Jeg undersøger sagen.", _tid(10, 40), "run-a")
    r = hpc.klassificer_spor("run-a", final_text="")
    assert r["kæde"]["gemt"] is True
    assert r["kæde"]["anvendt"] is False
    assert r["kæde"]["leveret"] is False
    assert r["tilstand"] == "gemt"


def test_ukendt_naar_sporet_mangler(tmp_path, monkeypatch):
    """Ingen spor = «ukendt», aldrig «nej»."""
    c = _spor_db(tmp_path, monkeypatch)
    r = hpc.klassificer_spor("run-findes-ikke")
    assert r["tilstand"] == "ukendt"
    assert r["bevis"]["events"] == 0
    assert r["bevis"]["tool_rows"] == 0


def test_ukendt_ved_tomt_run_id(tmp_path, monkeypatch):
    _spor_db(tmp_path, monkeypatch)
    r = hpc.klassificer_spor("")
    assert r["tilstand"] == "ukendt"
    assert r["grund"] == "intet run_id"


def test_et_afsluttet_kald_uden_svar_er_ikke_leveret(tmp_path, monkeypatch):
    """Et afsluttet kald beviser ikke at svaret nåede brugeren."""
    c = _spor_db(tmp_path, monkeypatch)
    _event(c, "tool.completed", {"tool": "read_file", "status": "ok", "run_id": "run-6"}, _tid(10, 20))
    _besked(c, "t6", "tool", "[indhold]", _tid(10, 20), "run-6", "read_file")
    r = hpc.klassificer_spor("run-6", final_text="Lad mig tjekke config'en.")
    assert r["kæde"]["afsluttet"] is True
    assert r["kæde"]["leveret"] is False
    assert r["tilstand"] == "afsluttet"


def test_kun_tool_invoked_er_forsoegt_men_ikke_afsluttet(tmp_path, monkeypatch):
    """ChatGPTs modprøve (29/12-2026, PR #71): et afbrudt forsøg efterlader
    kun tool.invoked og skal tælle som forsøgt uden at blive til afsluttet."""
    c = _spor_db(tmp_path, monkeypatch)
    _event(c, "tool.invoked", {"tool": "read_file", "run_id": "run-7"}, _tid(10, 20))
    r = hpc.klassificer_spor("run-7", final_text="Lad mig tjekke config'en.")
    assert r["kæde"]["forsoegt"] is True
    assert r["kæde"]["afsluttet"] is False
    assert r["kæde"]["tomt_eller_fejlet"] is False
    assert r["tilstand"] == "forsoegt"


def test_tool_raekke_i_det_rigtige_skema_taeller_som_spor(tmp_path, monkeypatch):
    """Fund 1 (29/12-2026, PR #71): chat_messages har ingen tool_name-kolonne.
    En tool-række for runnet skal stadig findes (1 → 1, ikke 1 → 0)."""
    c = _spor_db(tmp_path, monkeypatch)
    _besked(c, "t8", "tool", "[indhold]", _tid(10, 20), "run-8", "read_file")
    r = hpc.klassificer_spor("run-8", final_text="")
    assert r["bevis"]["tool_rows"] == 1
    assert r["kæde"]["forsoegt"] is True


def test_klassifikatoren_er_self_safe_ved_oedelagt_db(tmp_path, monkeypatch):
    monkeypatch.setattr(hpc, "connect",
                        lambda: (_ for _ in ()).throw(RuntimeError("nede")))
    r = hpc.klassificer_spor("run-7")
    assert r["tilstand"] == "ukendt"
    assert "kunne ikke læse spor" in r["grund"]
