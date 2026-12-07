"""Fase 4, H4: et FEJLET run skal bære sit forbrug — ikke staa paa 0/0.

HVORFOR (7/12-2026, maalt i drift): ``cumulative_usage`` summerer
``agent_runs.input_tokens``/``output_tokens``, og det er den sum budget-porten
laeser. Men den generelle fejl-sti i ``_execute_agent_task_impl`` kaldte
``update_agent_run(status="failed")`` UDEN de to kolonner. Et run der naaede at
bruge tokens og derefter fejlede blev derfor bogfoert som 0/0 — og var usynligt
for budgettet praecis naar det havde brugt af det.

MAALT i den levende DB foer rettelsen: ``run-4be8ed8f57f44050`` og
``run-609d4518392e4898`` stod begge med 0/0. Og under den kontrollerede maaling
7/12 faldt et forsoeg paa ``ModelUnavailable`` og blev ligeledes bogfoert 0/0.

HVORFOR DET IKKE KAN LOESES VED AT SENDE TAL MED UNDTAGELSEN: en ``WorkerError``
baerer kun ``code`` og ``detail`` (``agent_worker_runner.py:50``) — der findes
intet token-tal paa den at videresende. Tallene findes til gengaeld ALLEREDE paa
disken: ``over_budget`` skriver de akkumulerede tal efter hver runde. Fejl-stien
skal altsaa LAESE dem, ikke baere dem.

Testene her maaler den aegte sti i ``_execute_agent_task_impl`` — ikke en streng i
kilden. Modelkaldet patches til at goere praecis det et rigtigt kald goer: skrive
forbruget (som ``over_budget``) og derefter fejle.
"""
from __future__ import annotations


def _agent(db, aid="a", **kw):
    db.create_agent_registry_entry(agent_id=aid, role="r", goal="g", **kw)
    return aid


# ── 1. LAESEREN: de tal der allerede staar paa runnet ──────────────────────────

def test_persisted_usage_laeser_de_skrevne_tokens(isolated_runtime):
    """Det er de tal ``over_budget`` skriver undervejs, laeseren skal give tilbage."""
    import core.runtime.db_agent_runtime as db

    aid = _agent(db, aid="a-persist")
    run = db.create_agent_run(run_id="run-persist", agent_id=aid, status="running")
    assert run["run_id"] == "run-persist"

    db.update_agent_run("run-persist", input_tokens=4000, output_tokens=120,
                        cost_usd=0.25)

    brug = db.persisted_usage("run-persist")
    assert brug["input_tokens"] == 4000
    assert brug["output_tokens"] == 120
    assert brug["cost_usd"] == 0.25


def test_persisted_usage_svarer_nuller_for_et_ukendt_run(isolated_runtime):
    """En ulaeselig/ukendt raekke maa ikke vaekke — kaldestedet falder tilbage
    til det resultat det selv har."""
    import core.runtime.db_agent_runtime as db

    brug = db.persisted_usage("run-findes-ikke")
    assert brug == {"input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0}


# ── 2. FEJL-STIEN: forbruget overlever naar turen fejler ──────────────────────

def _model_der_skrev_og_fejlede(db, *, fejl: str = "udbyderen doede efter forbruget"):
    """Et modelkald der bruger tokens og derefter fejler — den aegte raekkefoelge.

    ``over_budget`` skriver de akkumulerede tal efter hver runde; fejlen kommer
    bagefter. Patchen goer praecis det, saa testen maaler fejl-stiens bogfoering
    og ikke en opdigtet tilstand.
    """
    def _kald(*, run_id, **kw):
        db.update_agent_run(run_id, input_tokens=4000, output_tokens=120)
        raise RuntimeError(fejl)
    return _kald


def test_fejlet_run_bevarer_tokens_der_allerede_er_skrevet(isolated_runtime, monkeypatch):
    """Kernen. For rettelsen: 0/0. Efter: de 4.000/120 der faktisk blev brugt."""
    import core.runtime.db_agent_runtime as db
    import core.services.agent_model_router as router
    import core.services.agent_runtime_spawn as sp

    aid = _agent(db, aid="a-fejl-tokens")
    db.update_agent_registry_entry(aid, status="queued")

    monkeypatch.setattr(sp, "agent_tools_enabled", lambda: False)
    monkeypatch.setattr(sp, "_facade", lambda: None)
    monkeypatch.setattr(router, "call_agent_model",
                        _model_der_skrev_og_fejlede(db))

    sp._execute_agent_task_impl(agent_id=aid)

    runs = db.list_agent_runs(agent_id=aid, limit=1)
    assert len(runs) == 1
    r = runs[0]
    assert r["status"] == "failed", r
    assert r["input_tokens"] == 4000, (
        "fejl-stien smed forbruget vaek — budgettet er blindt for netop dette run")
    assert r["output_tokens"] == 120


def test_fejlet_run_UDEN_forbrug_bogfoerer_nul(isolated_runtime, monkeypatch):
    """Negativ kontrol: fejler turen FOER et modelkald, er 0 det SANDTE svar.
    Rettelsen maa ikke opfinde et forbrug der ikke fandtes."""
    import core.runtime.db_agent_runtime as db
    import core.services.agent_model_router as router
    import core.services.agent_runtime_spawn as sp

    aid = _agent(db, aid="a-fejl-tom")
    db.update_agent_registry_entry(aid, status="queued")

    def _kald(*, run_id, **kw):
        raise RuntimeError("kunne ikke naa udbyderen")

    monkeypatch.setattr(sp, "agent_tools_enabled", lambda: False)
    monkeypatch.setattr(sp, "_facade", lambda: None)
    monkeypatch.setattr(router, "call_agent_model", _kald)

    sp._execute_agent_task_impl(agent_id=aid)

    r = db.list_agent_runs(agent_id=aid, limit=1)[0]
    assert r["status"] == "failed"
    assert r["input_tokens"] == 0 and r["output_tokens"] == 0


def test_result_paa_fejl_stien_vinder_over_de_persisterede_tal(isolated_runtime, monkeypatch):
    """Har ``result`` friske tal, er de sandere end de persisterede — den sidste
    skrivning kan vaere fra en tidligere runde. Rækkefølgen skal vaere
    ``result`` foerst, den persisterede vaerdi som faldback."""
    import core.runtime.db_agent_runtime as db
    import core.services.agent_model_router as router
    import core.services.agent_runtime_spawn as sp

    aid = _agent(db, aid="a-result-vinder")
    db.update_agent_registry_entry(aid, status="queued")

    def _kald(*, run_id, **kw):
        db.update_agent_run(run_id, input_tokens=100, output_tokens=10)
        raise RuntimeError("fejlede efter at have skrevet et lavere tal")

    monkeypatch.setattr(sp, "agent_tools_enabled", lambda: False)
    monkeypatch.setattr(sp, "_facade", lambda: None)
    monkeypatch.setattr(router, "call_agent_model", _kald)

    sp._execute_agent_task_impl(agent_id=aid)

    r = db.list_agent_runs(agent_id=aid, limit=1)[0]
    # `result` er tom her (kaldet kastede), saa de persisterede 100/10 skal staa.
    assert r["input_tokens"] == 100 and r["output_tokens"] == 10


# ── 3. FORBRUGET SKAL SKRIVES HVOR DET OPSTAAR ────────────────────────────────

def test_modelkaldet_persisterer_sit_forbrug_med_det_samme(isolated_runtime, monkeypatch):
    """Grenen der stadig var aaben (7/12-2026): workeren doer MIDT i runde 1.

    ``over_budget`` persisterer efter hver runde. Men naar workeren doer efter
    modelkaldet og FOER runden slutter, findes forbruget kun i ``run_tool_loop``'s
    lokale ``total_input`` — den variabel doer med workeren, ``run_agent_in_worker``
    kaster, og fejl-stien staar tilbage med 0/0.

    Fejl-stien laeser de persisterede tal, saa rettelsen fra tidligere virker kun
    hvis der ER noget at laese. Derfor skal modelkaldet skrive sit forbrug selv,
    med det samme — ikke vente paa runde-slut.
    """
    import core.runtime.db_agent_runtime as db
    import core.services.agent_model_router as router
    from core.services.agent_runtime_base import _InProcessLoopIO

    aid = _agent(db, aid="a-io-model")
    db.create_agent_run(run_id="run-io-model", agent_id=aid, status="running")

    monkeypatch.setattr(router, "call_agent_model", lambda **kw: {
        "text": "svar", "input_tokens": 4000, "output_tokens": 120,
        "cost_usd": 0.5, "tool_calls": []})

    io = _InProcessLoopIO(agent={"agent_id": aid}, run_id="run-io-model")
    io.model(messages=[], tools=[], requires_tools=False, provider="p", model="m")

    brug = db.persisted_usage("run-io-model")
    assert brug["input_tokens"] == 4000 and brug["output_tokens"] == 120, (
        "modelkaldets forbrug blev ikke skrevet hvor det opstod — doer workeren "
        f"foer runde-slut, er det tabt (fik {brug})")


def test_io_model_akkumulerer_over_flere_kald(isolated_runtime, monkeypatch):
    """To kald i samme forsoeg skal laegge sammen, ikke overskrive hinanden."""
    import core.runtime.db_agent_runtime as db
    import core.services.agent_model_router as router
    from core.services.agent_runtime_base import _InProcessLoopIO

    aid = _agent(db, aid="a-io-akk")
    db.create_agent_run(run_id="run-io-akk", agent_id=aid, status="running")

    monkeypatch.setattr(router, "call_agent_model", lambda **kw: {
        "text": "s", "input_tokens": 100, "output_tokens": 10,
        "cost_usd": 0.1, "tool_calls": []})

    io = _InProcessLoopIO(agent={"agent_id": aid}, run_id="run-io-akk")
    for _ in range(3):
        io.model(messages=[], tools=[], requires_tools=False, provider="p", model="m")

    brug = db.persisted_usage("run-io-akk")
    assert brug["input_tokens"] == 300 and brug["output_tokens"] == 30, (
        f"forbruget blev overskrevet i stedet for akkumuleret (fik {brug})")


def test_begge_persisteringsveje_logger_en_distinkt_signatur(
        isolated_runtime, monkeypatch, caplog):
    """De to veje skriver til de SAMME kolonner — kun loglinjen kan skelne dem.

    Maalt i drift 7/12-2026: et fejlet run bar 12.846/199 tokens, men journalen
    kunne ikke afgoere om modelkaldet eller runde-slut skrev dem, fordi begge
    kalder ``update_agent_run`` med de samme felter. En raekke der ser rigtig ud
    er ikke det samme som en vej der er identificeret — og uden det kan fixet
    ikke efterproeves i drift, kun i unit-test.
    """
    import logging as _logging

    import core.runtime.db_agent_runtime as db
    import core.services.agent_model_router as router
    from core.services.agent_runtime_base import _InProcessLoopIO

    aid = _agent(db, aid="a-io-log")
    db.create_agent_run(run_id="run-io-log", agent_id=aid, status="running")

    monkeypatch.setattr(router, "call_agent_model", lambda **kw: {
        "text": "s", "input_tokens": 700, "output_tokens": 30,
        "cost_usd": 0.0, "tool_calls": []})

    io = _InProcessLoopIO(agent={"agent_id": aid}, run_id="run-io-log")
    with caplog.at_level(_logging.INFO):
        io.model(messages=[], tools=[], requires_tools=False, provider="p", model="m")
        io.over_budget(2, 700, 30, 0.0)

    tekst = [r.getMessage() for r in caplog.records]
    persist = [t for t in tekst if "USAGE-PERSIST" in t]
    runde = [t for t in tekst if "USAGE-ROUND" in t]

    assert persist, "modelkaldets persistering skrev intet i journalen — vejen kan ikke isoleres"
    assert runde, "runde-persisteringen skrev intet i journalen — vejene kan ikke skelnes"
    assert "run-io-log" in persist[0] and "700/30" in persist[0], (
        f"USAGE-PERSIST baerer ikke run_id og tallene: {persist[0]!r}")
    assert "USAGE-PERSIST" not in runde[0] and "USAGE-ROUND" not in persist[0], (
        "de to veje deler signatur — saa kan en driftsmaaling ikke se hvem der skrev")


# ── 4. BUDGETTET: det er summen der afgoer, ikke den enkelte raekke ────────────

def test_cumulative_usage_ser_forbruget_for_et_fejlet_run(isolated_runtime):
    """Hele pointen: budget-porten laeser ``cumulative_usage``. Kan den ikke se
    et fejlet runs forbrug, er porten blind netop hvor det gaelder."""
    import json as _json

    import core.runtime.db_agent_runtime as db
    from core.runtime.db_agent_contract import _conn
    from core.runtime.db_agent_attempts import cumulative_usage

    aid = _agent(db, aid="a-budget")
    conn = _conn()
    conn.execute(
        "INSERT INTO agent_assignments (assignment_id, agent_id, owner_user_id, "
        "origin_session_id, status, goal, budget_json, created_at, updated_at) "
        "VALUES ('asg-fejl','a-budget','u','s','active','g',?,?,?)",
        (_json.dumps({"tokens": 60000}), "2026-12-07T10:00:00Z",
         "2026-12-07T10:00:00Z"))
    db.create_agent_run(run_id="run-fejl-budget", agent_id=aid, status="running")
    conn.execute("UPDATE agent_runs SET assignment_id='asg-fejl' WHERE run_id='run-fejl-budget'")
    conn.commit()

    db.update_agent_run("run-fejl-budget", status="failed",
                        input_tokens=4000, output_tokens=120)

    brug = cumulative_usage("asg-fejl")
    assert brug["tokens"] == 4120, (
        "budgettet ser ikke det fejlede runs forbrug — porten er blind")
    assert brug["attempts"] == 1


# ── 5. RESTEN, AFGJORT: et kastende kald har INTET forbrug at bogfoere ────────
#
# Denne gren saa laenge ud som det sidste hul: ``_persist_usage`` ligger efter
# ``try/finally``, saa et kast springer den over. Den er ikke tom af vanvare.
# ``usage`` laves af provider-adapterne UD FRA ET SVAR; kaster kaldet, er der intet
# svar og dermed ingen tokens. Tre af ``ModelCallFailed``-stederne i
# ``non_visible_lane_execution.py`` (159, 183, 212) kaster FOER noget provider-kald,
# og det fjerde (297) fordi kaldet selv fejlede — ikke fordi det svarede.
#
# Testene her binder kontrakten, saa en senere rettelse ikke indsaetter et GAET
# (``_estimate_tokens`` af prompten) som om det var et forbrug.

def test_et_kastende_modelkald_bogfoerer_intet_forbrug(isolated_runtime, monkeypatch):
    """0 er det SAND synlige tal her — ikke blindhed."""
    import core.runtime.db_agent_runtime as db
    import core.services.agent_model_router as router
    from core.services.agent_model_policy import ModelUnavailable
    from core.services.agent_runtime_base import _InProcessLoopIO

    aid = _agent(db, aid="a-kast")
    db.create_agent_run(run_id="run-kast", agent_id=aid, status="running")

    def _kaster(**_kw):
        raise ModelUnavailable("alle kandidater i ruten er afproevet", [])

    monkeypatch.setattr(router, "call_agent_model", _kaster)

    io = _InProcessLoopIO(agent={"agent_id": aid}, run_id="run-kast")
    try:
        io.model(messages=[], tools=[], requires_tools=False, provider="p", model="m")
    except ModelUnavailable:
        pass
    else:
        raise AssertionError("kaldet skulle kaste — ellers maaler testen ingenting")

    brug = db.persisted_usage("run-kast")
    assert brug["input_tokens"] == 0 and brug["output_tokens"] == 0, (
        f"et kastende kald bogfoerte et forbrug der ikke findes: {brug}")


def test_et_kast_sletter_ikke_forbrug_fra_tidligere_kald(isolated_runtime, monkeypatch):
    """Forbruget fra runde 1 skal OVERLEVE at runde 2 kaster.

    Det er den egentlige beskyttelse: persisteringen skriver en akkumulator, saa et
    senere kast ikke maa nulstille det der allerede er brugt. Uden denne test kunne
    en fremtidig omskrivning til ``update_agent_run(..., input_tokens=0)`` i fejl-
    grenen se rigtig ud og alligevel tabe forbruget.
    """
    import core.runtime.db_agent_runtime as db
    import core.services.agent_model_router as router
    from core.services.agent_model_policy import ModelUnavailable
    from core.services.agent_runtime_base import _InProcessLoopIO

    aid = _agent(db, aid="a-kast-efter")
    db.create_agent_run(run_id="run-kast-efter", agent_id=aid, status="running")

    kald = {"n": 0}

    def _foerst_ok_saa_kast(**_kw):
        kald["n"] += 1
        if kald["n"] == 1:
            return {"input_tokens": 4000, "output_tokens": 120, "cost_usd": 0.01,
                    "text": "svar"}
        raise ModelUnavailable("ruten faldt efter foerste runde", [])

    monkeypatch.setattr(router, "call_agent_model", _foerst_ok_saa_kast)

    io = _InProcessLoopIO(agent={"agent_id": aid}, run_id="run-kast-efter")
    io.model(messages=[], tools=[], requires_tools=False, provider="p", model="m")
    try:
        io.model(messages=[], tools=[], requires_tools=False, provider="p", model="m")
    except ModelUnavailable:
        pass

    brug = db.persisted_usage("run-kast-efter")
    assert brug["input_tokens"] == 4000 and brug["output_tokens"] == 120, (
        f"kastet i runde 2 slettede forbruget fra runde 1: {brug}")


# ── 5. WORKER-STIEN: den vej der FAKTISK koerer i dag ─────────────────────────

def test_brokerens_modelkald_persisterer_forbruget(isolated_runtime, monkeypatch):
    """Maalt i drift 7/12-2026: worker-stien rørte aldrig ``self._io``.

    ``_Broker.__init__`` bygger en ``_InProcessLoopIO``, men ``_model`` kaldte
    ``call_agent_model`` direkte. To runs efter genstarten bogfoerte 12.481/444 og
    19.817/430 tokens UDEN én USAGE-PERSIST-linje — forbruget blev altså skrevet af
    en ANDEN vej end den jeg havde rettet. Uden denne test kan den fejl gentages
    uden at nogen ser det: raekken ser rigtig ud, men vejen der bar den er ikke
    den der blev rettet.
    """
    import core.runtime.db_agent_runtime as db
    import core.services.agent_model_router as router
    from core.services.agent_worker_runner import _Broker

    aid = _agent(db, aid="a-broker")
    db.create_agent_run(run_id="run-broker", agent_id=aid, status="running")

    monkeypatch.setattr(router, "call_agent_model", lambda **kw: {
        "text": "svar", "input_tokens": 12846, "output_tokens": 199,
        "cost_usd": 0.0, "tool_calls": []})

    b = _Broker(agent={"agent_id": aid}, run_id="run-broker", prompt="p",
                tools_payload=[], provider="p", model="m", max_tool_calls=4)
    b._model({"messages": [{"role": "user", "content": "hej"}], "tools_mode": "none"})

    brug = db.persisted_usage("run-broker")
    assert brug["input_tokens"] == 12846 and brug["output_tokens"] == 199, (
        "brokerens modelkald persisterede ikke sit forbrug — worker-stien er den "
        f"vej der koerer i dag, saa budgettet er blind der (fik {brug})")


def test_brokerens_tekstkald_persisterer_forbruget(isolated_runtime, monkeypatch):
    """Tekst-grenen i worker-stien gaar ogsaa gennem brokeren, ikke gennem ``_io.model``."""
    import core.runtime.db_agent_runtime as db
    import core.services.agent_model_router as router
    from core.services.agent_worker_runner import _Broker

    aid = _agent(db, aid="a-broker-tekst")
    db.create_agent_run(run_id="run-broker-tekst", agent_id=aid, status="running")

    monkeypatch.setattr(router, "call_agent_model", lambda **kw: {
        "text": "svar", "input_tokens": 5000, "output_tokens": 80, "cost_usd": 0.0})

    b = _Broker(agent={"agent_id": aid}, run_id="run-broker-tekst", prompt="p",
                tools_payload=[], provider="p", model="m", max_tool_calls=4)
    b._model_text({"requires_tools": False})

    brug = db.persisted_usage("run-broker-tekst")
    assert brug["input_tokens"] == 5000 and brug["output_tokens"] == 80, (
        f"brokerens tekstkald persisterede ikke sit forbrug (fik {brug})")


def test_brokerens_kald_logger_USAGE_PERSIST(isolated_runtime, monkeypatch, caplog):
    """Den linje der gjorde maalingen mulig — den skal fyre i den vej der koerer."""
    import logging as _logging

    import core.runtime.db_agent_runtime as db
    import core.services.agent_model_router as router
    from core.services.agent_worker_runner import _Broker

    aid = _agent(db, aid="a-broker-log")
    db.create_agent_run(run_id="run-broker-log", agent_id=aid, status="running")

    monkeypatch.setattr(router, "call_agent_model", lambda **kw: {
        "text": "s", "input_tokens": 700, "output_tokens": 30, "cost_usd": 0.0})

    b = _Broker(agent={"agent_id": aid}, run_id="run-broker-log", prompt="p",
                tools_payload=[], provider="p", model="m", max_tool_calls=4)
    with caplog.at_level(_logging.INFO):
        b._model({"messages": [{"role": "user", "content": "hej"}], "tools_mode": "none"})

    linjer = [r.getMessage() for r in caplog.records if "USAGE-PERSIST" in r.getMessage()]
    assert linjer, "brokerens modelkald skrev ingen USAGE-PERSIST — vejen kan ikke isoleres i drift"
    assert "run-broker-log" in linjer[0] and "700/30" in linjer[0], (
        f"USAGE-PERSIST baerer ikke run_id og tallene: {linjer[0]!r}")


# ── 4. DEN TIDLIGE GREN: legacy-stien uden vaerktoejer ────────────────────────
#
# Maalt i drift 7/12-2026: et run startet AF TJENESTEN
# (``agent-schedprobe-5a88fbd8``, completed, 400 tokens, POST /mc/runtime/agents/{id}/execute)
# skrev NUL ``USAGE-PERSIST`` i journalen. Aarsagen var ikke log-niveauet: i
# ``_run_agent_tool_loop`` returnerer en tom ``tools_payload`` gennem facaden FOER
# ``_InProcessLoopIO`` bygges — saa akkumulatoren fandtes ikke, og forbruget landede
# foerst i ``update_agent_run`` ved afslutning. Et run der doede midt i var derfor
# usynligt for budgettet, praecis naar det havde brugt af det.
#
# Det var samtidig forklaringen paa to tidligere rettelser uden effekt: de ramte
# in-process-loekken og brokeren — to veje denne agenttype slet ikke gaar.

def test_den_tidlige_gren_persisterer_sit_forbrug(isolated_runtime, monkeypatch):
    import core.runtime.db_agent_runtime as db
    import core.services.agent_runtime as facade
    from core.services import agent_runtime_base as b

    aid = _agent(db, aid="a-tidlig")
    db.create_agent_run(run_id="run-tidlig", agent_id=aid, status="running")

    monkeypatch.setattr(b, "_build_agent_tools_payload", lambda allowed: [])
    monkeypatch.setattr(facade, "execute_with_role_or_fallback", lambda **kw: {
        "text": "blaa", "input_tokens": 410, "output_tokens": 12,
        "cost_usd": 0.0, "tool_calls": []})

    b._run_agent_tool_loop(
        agent={"agent_id": aid, "provider": "p", "model": "m", "allowed_tools_json": "[]"},
        prompt="hvilken farve har himlen?", requires_tools=False, run_id="run-tidlig")

    brug = db.persisted_usage("run-tidlig")
    assert brug["input_tokens"] == 410 and brug["output_tokens"] == 12, (
        "den tidlige gren persisterede ikke sit forbrug — den vej tjenesten faktisk "
        f"starter for en legacy-agent er blind for budgettet (fik {brug})")


def test_den_tidlige_gren_logger_USAGE_PERSIST(isolated_runtime, monkeypatch, caplog):
    import logging as _logging

    import core.runtime.db_agent_runtime as db
    import core.services.agent_runtime as facade
    from core.services import agent_runtime_base as b

    aid = _agent(db, aid="a-tidlig-log")
    db.create_agent_run(run_id="run-tidlig-log", agent_id=aid, status="running")

    monkeypatch.setattr(b, "_build_agent_tools_payload", lambda allowed: [])
    monkeypatch.setattr(facade, "execute_with_role_or_fallback", lambda **kw: {
        "text": "blaa", "input_tokens": 433, "output_tokens": 7,
        "cost_usd": 0.0, "tool_calls": []})

    with caplog.at_level(_logging.INFO):
        b._run_agent_tool_loop(
            agent={"agent_id": aid, "provider": "p", "model": "m", "allowed_tools_json": "[]"},
            prompt="p", requires_tools=False, run_id="run-tidlig-log")

    linjer = [r.getMessage() for r in caplog.records if "USAGE-PERSIST" in r.getMessage()]
    assert linjer, ("den tidlige gren skrev ingen USAGE-PERSIST — vejen kan ikke "
                    "isoleres i drift")
    assert "run-tidlig-log" in linjer[0] and "433/7" in linjer[0], (
        f"USAGE-PERSIST baerer ikke run_id og tallene: {linjer[0]!r}")


def test_den_tidlige_gren_bogfoerer_intet_naar_facaden_kaster(isolated_runtime, monkeypatch):
    """Samme kontrakt som i ``model()``: intet svar = intet forbrug at skrive.

    Uden denne kunne en fremtidig omskrivning indsaette et estimat og faa budgettet
    til at spaerre paa tokens der aldrig blev brugt.
    """
    import core.runtime.db_agent_runtime as db
    import core.services.agent_runtime as facade
    from core.services import agent_runtime_base as b

    aid = _agent(db, aid="a-tidlig-kast")
    db.create_agent_run(run_id="run-tidlig-kast", agent_id=aid, status="running")

    monkeypatch.setattr(b, "_build_agent_tools_payload", lambda allowed: [])

    def _kaster(**kw):
        raise RuntimeError("provider svarer ikke")

    monkeypatch.setattr(facade, "execute_with_role_or_fallback", _kaster)

    try:
        b._run_agent_tool_loop(
            agent={"agent_id": aid, "provider": "p", "model": "m", "allowed_tools_json": "[]"},
            prompt="p", requires_tools=False, run_id="run-tidlig-kast")
    except RuntimeError:
        pass

    brug = db.persisted_usage("run-tidlig-kast")
    assert brug["input_tokens"] == 0 and brug["output_tokens"] == 0, (
        f"et kastende facade-kald bogfoerte forbrug — det er et gaet, ikke en maaling ({brug})")


# ── 4. MONOTONI: en anden IO-instans maa ikke nulstille en hoejere sum ─────────

def test_en_anden_io_instans_nulstiller_ikke_en_hoejere_sum(isolated_runtime):
    """Maalt 7/12-2026 under en direkte maaling: ``_persist_usage`` skrev 7/9 over en
    raekke der stod paa 92/308. Funktionen skriver AKKUMULATOREN, ikke et delta, saa en
    IO-instans der starter paa nul overskriver en hoejere sum med en lavere — og
    ``cumulative_usage`` summerer netop den kolonne.

    Der findes ingen situation hvor et run har BRUGT faerre tokens end det der allerede
    er bogfoert. Forbrug er derfor monotont, og skrivningen skal vaere det samme.
    """
    import core.runtime.db_agent_runtime as db
    from core.services.agent_runtime_base import _InProcessLoopIO

    aid = _agent(db, aid="a-mono")
    db.create_agent_run(run_id="run-mono", agent_id=aid, status="running")
    # en anden vej har allerede bogfoert forbruget paa dette run
    db.update_agent_run("run-mono", input_tokens=92, output_tokens=308, cost_usd=0.5)

    io = _InProcessLoopIO(agent={"agent_id": aid}, run_id="run-mono")
    io._persist_usage({"input_tokens": 7, "output_tokens": 9, "cost_usd": 0.01})

    brug = db.persisted_usage("run-mono")
    assert brug["input_tokens"] == 92, f"nulstillet til {brug['input_tokens']}"
    assert brug["output_tokens"] == 308, f"nulstillet til {brug['output_tokens']}"
    assert brug["cost_usd"] == 0.5


def test_en_hoejere_sum_skrives_stadig(isolated_runtime):
    """Det modsatte maa ikke blive konsekvensen: monotoni betyder ikke laast."""
    import core.runtime.db_agent_runtime as db
    from core.services.agent_runtime_base import _InProcessLoopIO

    aid = _agent(db, aid="a-mono-op")
    db.create_agent_run(run_id="run-mono-op", agent_id=aid, status="running")
    db.update_agent_run("run-mono-op", input_tokens=50, output_tokens=10)

    io = _InProcessLoopIO(agent={"agent_id": aid}, run_id="run-mono-op")
    io._persist_usage({"input_tokens": 100, "output_tokens": 20, "cost_usd": 0.0})

    brug = db.persisted_usage("run-mono-op")
    assert brug["input_tokens"] == 100
    assert brug["output_tokens"] == 20


def test_runde_skrivningen_er_ogsaa_monoton(isolated_runtime):
    """``over_budget`` skrev ogsaa akkumulatoren blindt — samme nulstilling, samme fix."""
    import core.runtime.db_agent_runtime as db
    from core.services.agent_runtime_base import _InProcessLoopIO

    aid = _agent(db, aid="a-mono-runde")
    db.create_agent_run(run_id="run-mono-runde", agent_id=aid, status="running")
    db.update_agent_run("run-mono-runde", input_tokens=900, output_tokens=300)

    io = _InProcessLoopIO(agent={"agent_id": aid}, run_id="run-mono-runde")
    io.over_budget(1, 12, 3, 0.0)

    brug = db.persisted_usage("run-mono-runde")
    assert brug["input_tokens"] == 900
    assert brug["output_tokens"] == 300
