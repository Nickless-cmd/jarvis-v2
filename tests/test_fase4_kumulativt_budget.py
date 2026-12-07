"""Fase 4, H4: et nyt forsoeg maa ikke faa det FULDE budget igen.

HVORFOR (7/12-2026, fase 4-gaten): gaten kraever at «cumulative attempt, elapsed-time,
token, quota and economic budget survives new assignment/model/transport/recovery» og
at der ikke sker «reset by fallback».

MAALT I DRIFT foer denne fil: 79 assignments havde mere end ét forsoeg, og mindst seks
havde overskredet deres eget ``budget_json.tokens`` — ét med 9 forsoeg og 1.127.399
tokens mod et loft paa 20.000 (56x). ``begin_failover_attempt`` kopierede ``policy_json``
og ``input_payload_json`` til det nye forsoeg, men summerede aldrig forbruget: hvert
modelskift startede forfra med det fulde loft.

DEN NEGATIVE KONTROL er det vigtigste her: et failover UNDER loftet skal stadig virke.
En spaerring der rammer legitimt arbejde er ikke en rettelse.
"""
from __future__ import annotations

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
                       (__import__("json").dumps(budget or {}), acc["assignment_id"]))
            cn.commit()
            return acc

        def brug(self, run_id: str, tokens: int) -> None:
            """Skriv faktisk forbrug paa et forsoeg, som en koerende worker ville."""
            cn = self.c_._conn()
            cn.execute("UPDATE agent_runs SET input_tokens=?, output_tokens=0 WHERE run_id=?",
                       (tokens, run_id))
            cn.commit()

    return H()


def test_kumulativt_forbrug_summerer_over_forsoeg(at):
    """Forbruget hoerer paa assignmentet, ikke paa det enkelte forsoeg."""
    acc = at.agent(budget={"tokens": 100_000})
    aid = acc["assignment_id"]

    assert at.A_.cumulative_usage(aid)["tokens"] == 0

    at.brug(acc["run_id"], 30_000)
    foerste = at.A_.cumulative_usage(aid)
    assert foerste["tokens"] == 30_000
    assert foerste["attempts"] == 1

    nyt = at.A_.begin_failover_attempt(
        from_run_id=acc["run_id"], reason="model nede",
        decision={"provider": "kilo", "model": "m2", "route_source": "cheap_lane_fallback"})
    at.brug(nyt["run_id"], 20_000)

    efter = at.A_.cumulative_usage(aid)
    assert efter["tokens"] == 50_000, "summen skal spaende over BEGGE forsoeg"
    assert efter["attempts"] == 2
    assert efter["last_attempt_no"] == 2


def test_admission_afviser_naar_loftet_er_naaet(at):
    """Admissionen svarer deny med de faktiske tal i grunden — ikke en tavs spaerring."""
    acc = at.agent(budget={"tokens": 10_000})
    at.brug(acc["run_id"], 10_000)

    adm = at.A_.retry_admission(acc["assignment_id"])
    assert adm["admission"] == "deny"
    assert "budget_exhausted" in adm["reason"]
    assert "10000" in adm["reason"]
    assert adm["usage"]["tokens"] == 10_000


def test_admission_tillader_under_loftet(at):
    """NEGATIV KONTROL: legitimt arbejde maa ikke spaerres."""
    acc = at.agent(budget={"tokens": 60_000})
    at.brug(acc["run_id"], 5_000)

    adm = at.A_.retry_admission(acc["assignment_id"])
    assert adm["admission"] == "allow"
    assert adm["reason"] == ""


def test_manglende_loft_spaererr_ikke(at):
    """Uden en politik er der intet at haandhaeve — fravaer maa ikke blive en tavs spaerring."""
    acc = at.agent(budget={})
    at.brug(acc["run_id"], 10_000_000)

    assert at.A_.retry_admission(acc["assignment_id"])["admission"] == "allow"


def test_failover_afvises_ved_udtoemt_budget_og_intet_skifter(at):
    """Kernen: forsoeg N+1 maa ikke aabnes naar loftet er brugt — og INTET maa skifte."""
    acc = at.agent(budget={"tokens": 20_000})
    aid = acc["assignment_id"]
    at.brug(acc["run_id"], 25_000)

    with pytest.raises(at.c_.ContractError) as fejl:
        at.A_.begin_failover_attempt(
            from_run_id=acc["run_id"], reason="model nede",
            decision={"provider": "kilo", "model": "m2", "route_source": "cheap_lane_fallback"})

    assert at.A_.BUDGET_CODE in str(fejl.value)

    cn = at.c_._conn()
    runs = cn.execute("SELECT COUNT(*) FROM agent_runs WHERE assignment_id=?", (aid,)).fetchone()[0]
    assert runs == 1, "der maa ikke vaere aabnet et nyt forsoeg"
    status = cn.execute("SELECT status FROM agent_runs WHERE run_id=?", (acc["run_id"],)).fetchone()[0]
    assert status == "running", "det eksisterende forsoeg maa ikke vaere lukket af en afvisning"
    assert at.A_.cumulative_usage(aid)["attempts"] == 1


def test_failover_under_loftet_aabner_naeste_forsoeg(at):
    """NEGATIV KONTROL paa selve failover-stien: under loftet skal den stadig skifte model."""
    acc = at.agent(budget={"tokens": 60_000})
    at.brug(acc["run_id"], 1_000)

    nyt = at.A_.begin_failover_attempt(
        from_run_id=acc["run_id"], reason="model nede",
        decision={"provider": "kilo", "model": "m2", "route_source": "cheap_lane_fallback"})

    assert nyt["attempt_no"] == 2
    assert nyt["run_id"] != acc["run_id"]
    cn = at.c_._conn()
    nyt_run = cn.execute("SELECT status, provider FROM agent_runs WHERE run_id=?",
                         (nyt["run_id"],)).fetchone()
    assert nyt_run["status"] == "running"
    assert nyt_run["provider"] == "kilo"
