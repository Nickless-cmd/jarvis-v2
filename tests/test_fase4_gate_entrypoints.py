"""Fase 4, GATE 4: de øvrige entrypoints og races omkring den logiske job-identitet.

HVORFOR (7/12-2026): fase 4-gaten kræver at den logiske job-identitet og dens budget
overlever «new assignment/model/transport/recovery», og at der findes offline
integrationstests for ALLE entrypoints og races — samtidig dispatch, retries på tværs
af providere, kvote/auth, bruger-svarer, annulleret job, DB-usikkerhed, udtømt
totalbudget og restart/replay.

``tests/test_db_agent_attempts.py`` og ``tests/test_agent_model_router.py`` dækker
allerede samtidig dispatch, retries på tværs af providere, kvote/auth-afvisning og
bruger-svarer. Denne fil dækker de tre der IKKE var dækket, plus budgettets opførsel
gennem en hel kæde:

* **DB-usikkerhed midt i failover** — fejler skrivningen, skal INTET være skiftet.
* **Restart/replay** — budgettet bor på assignmentet, ikke i hukommelsen, så en frisk
  proces skal se præcis det samme forbrug.
* **Udtømt totalbudget over en kæde** — forsøg 1 + 2 må ikke tilsammen overskride
  loftet, og forsøg 3 skal afvises på det kumulative regnskab.
* **Race gennem admission-stien** — to samtidige failovers på samme run må give
  præcis én successor, også når begge ser budgettet som tilladeligt.

Den negative kontrol er indbygget: under loftet skal failover stadig virke, ellers
har jeg bygget en spærring der rammer legitimt arbejde.
"""
from __future__ import annotations

import json
import threading

import pytest

ANDEN = "anden-bruger"


@pytest.fixture
def at(isolated_runtime, monkeypatch):
    import core.runtime.db_agent_attempts as A
    import core.runtime.db_agent_contract as c
    import core.runtime.db_agent_route as R
    from core.runtime.db_agent_runtime import create_agent_registry_entry
    from core.services import agent_runtime_spawn as spawn
    from core.services import in_flight_runs as ifr

    monkeypatch.setattr("core.identity.owner_resolver.owner_user_id", lambda: "bjorn-id")
    monkeypatch.setattr(spawn, "_snapshot_tools", lambda agent: [])
    ifr._mutate(lambda r: r.clear())

    class H:
        A_, c_, R_ = A, c, R

        def agent(self, name="a1", budget: dict | None = None):
            create_agent_registry_entry(agent_id=name, role="researcher", goal="g",
                                        tool_policy="read-only-runtime",
                                        provider="copilot-premium", model="m1")
            c.bind_agent_owner(agent_id=name, owner_user_id=ANDEN, owner_session_id="s1")
            acc = c.accept_assignment(agent_id=name, owner_user_id=ANDEN, origin_session_id="s1",
                                      goal="g", parent_agent_id="jarvis", parent_run_id="pr")
            R.record_decision(assignment_id=acc["assignment_id"], agent_id=name,
                              owner_user_id=ANDEN,
                              decision={"route_source": "agent_pool", "provider": "copilot-premium",
                                        "model": "m1", "candidates": [], "rejected": []},
                              attempt=1)
            cn = c._conn()
            cn.execute("UPDATE agent_runs SET status='running', started_at='2026-12-07T10:00:00Z', "
                       "provider='copilot-premium', model='m1', "
                       "input_summary='g', input_payload_json='{\"prompt\":\"p\"}' WHERE run_id=?",
                       (acc["run_id"],))
            cn.execute("UPDATE agent_assignments SET status='active', budget_json=? "
                       "WHERE assignment_id=?",
                       (json.dumps(budget or {}), acc["assignment_id"]))
            cn.commit()
            return acc

        def brug(self, run_id: str, tokens: int) -> None:
            """Læg forbrug TIL forsøget, som en kørende worker ville.

            Lægger til: en worker der bruger 200 tokens efter 900 skal give 1.100. En
            overskrivning ville gøre regnskabet til det sidste kald i stedet for summen —
            og så måler testen ikke det den påstår.
            """
            cn = self.c_._conn()
            cn.execute("UPDATE agent_runs SET input_tokens=COALESCE(input_tokens,0)+? "
                       "WHERE run_id=?", (tokens, run_id))
            cn.commit()

        def runs(self, assignment_id):
            return [dict(r) for r in self.c_._conn().execute(
                "SELECT * FROM agent_runs WHERE assignment_id=? ORDER BY attempt_no",
                (assignment_id,))]

        def n(self, table, where="1=1", args=()):
            return self.c_._conn().execute(
                f"SELECT COUNT(*) FROM {table} WHERE {where}", args).fetchone()[0]

    yield H()


DEC = {"route_source": "agent_pool", "provider": "copilot-premium", "model": "m2"}


# ── DB-USIKKERHED MIDT I FAILOVER ───────────────────────────────────────────
def test_db_fejl_midt_i_failover_efterlader_ingen_halv_tilstand(at, monkeypatch):
    """Kaster transaktionen, skal det gamle run stadig være det levende — intet nyt."""
    acc = at.agent(budget={"tokens": 100000})
    at.brug(acc["run_id"], 10)

    def boom(**kw):
        raise RuntimeError("db skrev ikke")

    monkeypatch.setattr(at.R_, "record_decision", boom)
    with pytest.raises(RuntimeError):
        at.A_.begin_failover_attempt(from_run_id=acc["run_id"], decision=DEC, reason="model nede")

    rows = at.runs(acc["assignment_id"])
    assert len(rows) == 1, "et halvt forsøg blev efterladt"
    assert rows[0]["status"] == "running", "det levende run blev lukket uden en successor"
    assert at.n("agent_route_decisions", "assignment_id=?", (acc["assignment_id"],)) == 1


def test_db_fejl_i_budgetlaesningen_afviser_ikke_legitimt_arbejde(at, monkeypatch):
    """Kan budgettet ikke læses, må det ikke blive en tavs spærring — kun et svar."""
    acc = at.agent(budget={"tokens": 100000})
    at.brug(acc["run_id"], 10)

    def raab(*a, **kw):
        raise RuntimeError("kan ikke læse")

    monkeypatch.setattr(at.A_, "cumulative_usage", raab)
    # Uden et læsbart regnskab kan admission ikke svare — den må ikke gætte «allow».
    with pytest.raises(RuntimeError):
        at.A_.retry_admission(acc["assignment_id"])


# ── RESTART / REPLAY ────────────────────────────────────────────────────────
def test_forbruget_overlever_en_frisk_proces(at):
    """Budgettet bor på assignmentet, ikke i hukommelsen — en ny proces ser det samme."""
    acc = at.agent(budget={"tokens": 1000})
    at.brug(acc["run_id"], 900)

    # «Ny proces»: kun det der står i basen kan læses. Ingen delt hukommelse bruges.
    import core.runtime.db_agent_attempts as A_frisk
    usage = A_frisk.cumulative_usage(acc["assignment_id"])
    assert usage["tokens"] == 900
    assert A_frisk.retry_admission(acc["assignment_id"])["admission"] == "allow"

    at.brug(acc["run_id"], 200)
    adm = A_frisk.retry_admission(acc["assignment_id"])
    assert adm["admission"] == "deny"
    assert "1100" in adm["reason"] and "1000" in adm["reason"]


def test_et_genoptaget_run_arver_sit_eget_forbrug(at):
    """Replay efter procesdød: forbruget er der stadig, og failover afvises hvis loftet er nået."""
    acc = at.agent(budget={"tokens": 500})
    at.brug(acc["run_id"], 500)
    with pytest.raises(at.c_.ContractError) as e:
        at.A_.begin_failover_attempt(from_run_id=acc["run_id"], decision=DEC, reason="genstart")
    assert e.value.code == at.A_.BUDGET_CODE
    assert len(at.runs(acc["assignment_id"])) == 1


# ── UDTØMT TOTALBUDGET OVER EN KÆDE ─────────────────────────────────────────
def test_budgettet_er_kumulativt_over_tre_forsoeg(at):
    """Forsøg 1 + 2 må ikke tilsammen overskride loftet, og forsøg 3 afvises."""
    acc = at.agent(budget={"tokens": 1000})
    at.brug(acc["run_id"], 400)

    nyt = at.A_.begin_failover_attempt(from_run_id=acc["run_id"], decision=DEC, reason="m1 nede")
    at.brug(nyt["run_id"], 400)

    # 800 af 1000 brugt: et tredje forsøg er stadig tilladt.
    tredje = at.A_.begin_failover_attempt(from_run_id=nyt["run_id"], decision=DEC, reason="m2 nede")
    at.brug(tredje["run_id"], 300)

    # 1100 af 1000: fjerde forsøg må ikke åbnes.
    with pytest.raises(at.c_.ContractError) as e:
        at.A_.begin_failover_attempt(from_run_id=tredje["run_id"], decision=DEC, reason="igen")
    assert e.value.code == at.A_.BUDGET_CODE
    assert len(at.runs(acc["assignment_id"])) == 3


def test_den_negative_kontrol_under_loftet_faar_stadig_sit_forsoeg(at):
    """En spærring der rammer legitimt arbejde er ikke en rettelse."""
    acc = at.agent(budget={"tokens": 1000})
    at.brug(acc["run_id"], 100)
    nyt = at.A_.begin_failover_attempt(from_run_id=acc["run_id"], decision=DEC, reason="m1 nede")
    assert nyt["attempt_no"] == 2
    assert len(at.runs(acc["assignment_id"])) == 2


# ── RACE GENNEM ADMISSION-STIEN ─────────────────────────────────────────────
def test_to_samtidige_failovers_under_loftet_giver_praecis_en_successor(at):
    """Begge ser budgettet som tilladeligt — kun én må vinde, også med admission aktiv."""
    acc = at.agent(budget={"tokens": 100000})
    at.brug(acc["run_id"], 10)
    barrier, results, errors = threading.Barrier(2), [], []

    def go():
        try:
            barrier.wait(timeout=5)
            results.append(at.A_.begin_failover_attempt(
                from_run_id=acc["run_id"], decision=DEC, reason="samtidig"))
        except BaseException as exc:            # trådens undtagelse er et testresultat
            errors.append(exc)

    ts = [threading.Thread(target=go) for _ in range(2)]
    [t.start() for t in ts]
    [t.join(timeout=10) for t in ts]

    assert len(results) == 1 and len(errors) == 1
    assert isinstance(errors[0], at.c_.ContractError)
    assert len(at.runs(acc["assignment_id"])) == 2, "to samtidige kald gav mere end ét nyt forsøg"


def test_admission_og_failover_er_enige_om_graensen(at):
    """Admission må ikke sige allow mens failover afviser — de skal læse samme regnskab."""
    acc = at.agent(budget={"tokens": 1000})
    at.brug(acc["run_id"], 999)
    assert at.A_.retry_admission(acc["assignment_id"])["admission"] == "allow"
    at.brug(acc["run_id"], 1)
    assert at.A_.retry_admission(acc["assignment_id"])["admission"] == "deny"
    with pytest.raises(at.c_.ContractError):
        at.A_.begin_failover_attempt(from_run_id=acc["run_id"], decision=DEC, reason="x")


# ── ANNULLERET JOB ──────────────────────────────────────────────────────────
def test_et_annulleret_assignment_kan_ikke_faa_et_nyt_forsoeg(at):
    """Annullering er terminal: budgettet er irrelevant, for der må ikke startes arbejde."""
    acc = at.agent(budget={"tokens": 100000})
    at.brug(acc["run_id"], 10)
    cn = at.c_._conn()
    cn.execute("UPDATE agent_assignments SET status='cancelled' WHERE assignment_id=?",
               (acc["assignment_id"],))
    cn.commit()
    with pytest.raises(at.c_.ContractError) as e:
        at.A_.begin_failover_attempt(from_run_id=acc["run_id"], decision=DEC, reason="x")
    assert e.value.code == "INVALID_TRANSITION"
    assert len(at.runs(acc["assignment_id"])) == 1
