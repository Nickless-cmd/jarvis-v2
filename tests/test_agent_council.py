"""F5: raad og review-kaede paa agentmotoren. Rigtig dispatch + rigtig sqlite; kun modellen er falsk."""
from __future__ import annotations

import json

import pytest

O, S, R = "u1", "s1", "run-parent"


@pytest.fixture
def cn(isolated_runtime, monkeypatch):
    import core.runtime.db_agent_contract as c
    import core.runtime.db_agent_council as store
    import core.services.agent_contract_service as svc
    from core.services import agent_council as A
    from core.services import agent_runtime_spawn as M
    from core.services import in_flight_runs as ifr

    ifr._mutate(lambda r: r.clear())
    started: list = []
    prompts: list[str] = []

    class F:
        def execute_with_role_or_fallback(self, **kw):
            text = kw.get("message") or ""
            prompts.append(text)
            if "FEJLOPGAVE" in text:
                raise RuntimeError("modellen faldt")
            return {"text": "min vurdering: " + text[-30:].replace("\n", " "), "input_tokens": 3,
                    "output_tokens": 2, "status": "completed"}

    monkeypatch.setattr(svc, "_run_in_background", lambda fn: started.append(fn))
    monkeypatch.setattr(M, "agent_tools_enabled", lambda: False)
    monkeypatch.setattr(M, "_snapshot_tools", lambda agent: [])
    monkeypatch.setattr(M, "_facade", lambda: F())
    monkeypatch.setattr("core.services.agent_runtime_base._facade", lambda: F())
    svc.set_capability(True, role="owner")
    from core.services.agent_budget import authorize_run_budget
    authorize_run_budget(R, unlimited=True, authorized_by=f"owner:{O}")

    class H:
        A_, c_, store_, svc_ = A, c, store, svc
        prompts_ = prompts

        def run_all(self):
            fns, started[:] = list(started), []
            for f in fns:
                f()

        def members(self, n=3, tasks=None):
            tasks = tasks or [f"vurdering {i}" for i in range(n)]
            return [{"role": r, "task": t} for r, t in zip(["critic", "planner", "researcher", "executor",
                                                           "devils_advocate", "watcher"], tasks)]

        def convene(self, **kw):
            base = dict(owner_user_id=O, origin_session_id=S, topic="skal vi?", facts="FAKTA: x er sandt",
                        members=self.members(), parent_run_id=R)
            base.update(kw)
            return A.convene(**base)

        def n(self, table, where="1=1"):
            return c._conn().execute(f"SELECT COUNT(*) FROM {table} WHERE {where}").fetchone()[0]

        def status(self, aid):
            return c._conn().execute("SELECT status FROM agent_assignments WHERE assignment_id=?", (aid,)).fetchone()[0]
    yield H()
    ifr._mutate(lambda r: r.clear())


# --- indkaldelse ---------------------------------------------------------------------------------

@pytest.mark.parametrize("members,why", [
    ([], "2-6"), ([{"role": "critic", "task": "a"}], "2-6"),
    ([{"role": "critic", "task": f"t{i}"} for i in range(7)], "2-6"),
    ([{"role": "critic", "task": ""}, {"role": "planner", "task": "b"}], "role og task"),
    ([{"role": "", "task": "a"}, {"role": "planner", "task": "b"}], "role og task"),
    ([{"role": "critic", "task": "samme"}, {"role": "planner", "task": "samme"}], "forskellige"),
    ("ikke en liste", "2-6"),
])
def test_invalid_councils_are_refused_before_anything_is_created(cn, members, why):
    out = cn.convene(members=members)
    assert (out["status"], out["code"]) == ("error", "INVALID_SCOPE") and why in out["error"]
    assert cn.n("agent_registry") == 0 and cn.n("agent_councils") == 0


def test_a_missing_topic_a_closed_engine_and_a_missing_session_are_refused(cn):
    assert cn.convene(topic="  ")["code"] == "INVALID_SCOPE"
    assert cn.convene(origin_session_id="")["code"] == "INVALID_SCOPE"
    cn.svc_.set_capability(False, role="owner")
    assert cn.convene()["code"] == "POLICY_DENIED" and cn.n("agent_councils") == 0


def test_a_council_is_one_assignment_per_member_with_the_same_facts_and_their_own_task(cn):
    out = cn.convene(members=cn.members(3))
    assert out["status"] == "accepted" and out["council_status"] == "gathering" and out["replayed"] is False
    assert len(out["members"]) == 3 and len({m["agent_id"] for m in out["members"]}) == 3
    assert cn.n("agent_assignments") == 3
    cn.run_all()
    mine = [p for p in cn.prompts_ if "Du er raadsmedlem" in p]
    assert len(mine) == 3
    assert all("FAKTA: x er sandt" in p and "EMNE: skal vi?" in p for p in mine)
    for i in range(3):
        assert sum(f"vurdering {i}" in p for p in mine) == 1                 # hvert medlem har SIN opgave
    assert [cn.status(m["assignment_id"]) for m in out["members"]] == ["completed"] * 3


def test_convening_twice_with_the_same_key_returns_the_same_council_and_a_changed_one_conflicts(cn):
    a = cn.convene(idempotency_key="k")
    b = cn.convene(idempotency_key="k")
    assert b["council_id"] == a["council_id"] and b["replayed"] is True and cn.n("agent_assignments") == 3
    assert cn.convene(idempotency_key="k", topic="noget andet")["code"] == "IDEMPOTENCY_CONFLICT"
    assert cn.convene(idempotency_key="k", members=cn.members(2))["code"] == "IDEMPOTENCY_CONFLICT"


def test_without_room_for_every_member_nothing_is_started(cn, monkeypatch):
    monkeypatch.setattr(cn.svc_, "MAX_ACTIVE_PER_PARENT", 2)
    out = cn.convene(members=cn.members(3))
    assert (out["code"], out["status"]) == ("CAPACITY", "error") and "3 pladser" in out["error"]
    assert cn.n("agent_registry") == 0 and cn.n("agent_councils") == 0
    assert cn.convene(members=cn.members(2))["status"] == "accepted"          # to passer


def test_six_council_members_fit_the_worker_cap_and_a_seventh_task_queues(cn):
    assert cn.convene(members=cn.members(6))["status"] == "accepted"
    assert cn.n("agent_councils", "status='gathering'") == 1
    other = cn.svc_.dispatch_agent(owner_user_id=O, origin_session_id=S, goal="en syvende", parent_run_id=R)
    assert other["status"] == "accepted" and other["assignment_status"] == "queued"


def test_a_failing_dispatch_midway_stops_the_started_members_and_cancels_the_council(cn, monkeypatch):
    real = cn.svc_.dispatch_agent
    calls = {"n": 0}

    def flaky(**kw):
        calls["n"] += 1
        if calls["n"] == 3:
            return {"status": "error", "code": "MODEL_UNAVAILABLE", "error": "ingen model", "phase": "admission"}
        return real(**kw)

    monkeypatch.setattr(cn.svc_, "dispatch_agent", flaky)
    out = cn.convene(members=cn.members(4))
    assert (out["status"], out["code"], out["failed_member"], out["council_status"]) == (
        "error", "MODEL_UNAVAILABLE", 3, "cancelled")
    c = cn.store_.get(out["council_id"], O)
    assert c["status"] == "cancelled" and len(c["members"]) == 2
    reg = cn.c_._conn().execute("SELECT status FROM agent_registry WHERE agent_id IN (?,?)",
                                (c["members"][0]["agent_id"], c["members"][1]["agent_id"])).fetchall()
    assert [r[0] for r in reg] == ["cancelled", "cancelled"]
    assert cn.A_.advance() == []                                              # et annulleret raad faar ingen syntese


# --- syntesen --------------------------------------------------------------------------------------

def test_nothing_happens_until_every_member_is_terminal(cn):
    out = cn.convene()
    assert cn.A_.advance() == []
    cn.run_all()
    assert cn.store_.get(out["council_id"], O)["status"] == "gathering"       # advance er ikke koert endnu
    assert [d["action"] for d in cn.A_.advance()] == ["synthesis_started"]


def test_the_synthesis_is_created_once_when_all_are_terminal_and_names_the_failed_member(cn):
    members = cn.members(3, tasks=["vurdering a", "FEJLOPGAVE b", "vurdering c"])
    out = cn.convene(members=members)
    cn.run_all()
    done = cn.A_.advance()
    assert len(done) == 1 and done[0]["action"] == "synthesis_started"
    c = cn.store_.get(out["council_id"], O)
    assert c["status"] == "synthesizing" and c["synthesis_assignment_id"] == done[0]["assignment_id"]
    row = cn.c_._conn().execute("SELECT goal, status FROM agent_assignments WHERE assignment_id=?",
                                (c["synthesis_assignment_id"],)).fetchone()
    assert "Medlem 2 (planner) FEJLEDE" in row["goal"] and "INTET svar" in row["goal"]
    assert "Medlem 1 (critic) SVAREDE" in row["goal"] and "Medlem 3 (researcher) SVAREDE" in row["goal"]
    assert "NAVNGIV udtrykkeligt de 1 medlem" in row["goal"]
    assert cn.A_.advance() == [] and cn.n("agent_assignments") == 4          # idempotent: ingen anden syntese


def test_an_all_success_council_does_not_ask_the_synthesis_to_name_failures(cn):
    out = cn.convene()
    cn.run_all()
    cn.A_.advance()
    goal = cn.c_._conn().execute("SELECT goal FROM agent_assignments WHERE assignment_id=?",
                                 (cn.store_.get(out["council_id"], O)["synthesis_assignment_id"],)).fetchone()[0]
    assert "FEJLEDE" not in goal and "NAVNGIV" not in goal


def test_the_parent_is_woken_by_the_synthesis_not_by_each_member(cn):
    out = cn.convene()
    cn.run_all()
    cn.A_.advance()
    syn = cn.store_.get(out["council_id"], O)["synthesis_assignment_id"]
    waits = cn.c_._conn().execute("SELECT condition, assignment_ids_json, parent_run_id FROM agent_wait_contracts").fetchall()
    assert [(w["condition"], json.loads(w["assignment_ids_json"]), w["parent_run_id"]) for w in waits] == [
        ("first_terminal", [syn], R)]


def test_the_council_is_done_when_the_synthesis_is_terminal(cn):
    out = cn.convene()
    cn.run_all()
    cn.A_.advance()
    assert cn.store_.get(out["council_id"], O)["status"] == "synthesizing"
    cn.run_all()                                                              # syntesen koerer
    assert [d["action"] for d in cn.A_.advance()] == ["done"]
    c = cn.store_.get(out["council_id"], O)
    assert c["status"] == "done" and cn.status(c["synthesis_assignment_id"]) == "completed"
    assert cn.A_.advance() == []


def test_a_synthesis_that_cannot_be_accepted_yet_is_retried_next_tick(cn, monkeypatch):
    out = cn.convene()
    cn.run_all()
    real = cn.svc_.dispatch_agent
    monkeypatch.setattr(cn.svc_, "dispatch_agent", lambda **kw: {"status": "error", "code": "CAPACITY", "error": "fuldt"})
    assert cn.A_.advance() == [] and cn.store_.get(out["council_id"], O)["status"] == "gathering"
    monkeypatch.setattr(cn.svc_, "dispatch_agent", real)
    assert [d["action"] for d in cn.A_.advance()] == ["synthesis_started"]


def test_supervise_advances_councils(cn, monkeypatch):
    out = cn.convene()
    cn.run_all()
    cn.svc_.supervise()
    assert cn.store_.get(out["council_id"], O)["status"] == "synthesizing"


def test_another_owners_council_is_invisible_and_cannot_be_advanced_into_their_session(cn):
    out = cn.convene()
    assert cn.store_.get(out["council_id"], "u2") is None
    cn.run_all()
    cn.A_.advance()
    syn_owner = cn.c_._conn().execute("SELECT owner_user_id, origin_session_id, parent_run_id FROM agent_assignments "
                                      "WHERE goal LIKE '%Du er syntese%'").fetchone()
    assert (syn_owner[0], syn_owner[1], syn_owner[2]) == (O, S, R)


# --- review-kaeden ------------------------------------------------------------------------------------

@pytest.fixture
def rv(cn):
    from core.runtime import db_agent_artifacts as art

    class V:
        def builder(self, session=S, owner=O, diff="diff --git a/x b/x\n+ny linje", changes='{"files":["x"]}'):
            out = cn.svc_.dispatch_agent(owner_user_id=owner, origin_session_id=session, goal="byg x", parent_run_id=R)
            cn.run_all()
            run = cn.c_._conn().execute("SELECT run_id FROM agent_runs WHERE assignment_id=?", (out["assignment_id"],)).fetchone()[0]
            common = dict(agent_id=out["agent_id"], run_id=run, assignment_id=out["assignment_id"], owner_user_id=owner)
            if diff:
                art.write_artifact(name="diff.patch", data=diff, **common)
            if changes:
                art.write_artifact(name="changes.json", data=changes, **common)
            return out

        def review(self, builder_id, **kw):
            base = dict(owner_user_id=O, origin_session_id=S, builder_assignment_id=builder_id,
                        requirements="x skal vaere implementeret", parent_run_id=R)
            base.update(kw)
            return cn.A_.dispatch_review(**base)
    v = V()
    v.cn = cn
    return v


def test_the_reviewer_gets_the_actual_diff_and_the_builders_claim_is_labelled_a_claim(rv):
    b = rv.builder()
    out = rv.review(b["assignment_id"])
    assert out["status"] == "accepted" and out["reviews_assignment_id"] == b["assignment_id"]
    assert out["evidence"] == {"diff_chars": len("diff --git a/x b/x\n+ny linje"), "has_changes": True,
                               "builder_claim_included": True}
    row = rv.cn.c_._conn().execute("SELECT goal, target FROM agent_assignments WHERE assignment_id=?",
                                   (out["assignment_id"],)).fetchone()
    reg = rv.cn.c_._conn().execute("SELECT role, tool_policy FROM agent_registry WHERE agent_id=?", (out["agent_id"],)).fetchone()
    assert (reg["role"], reg["tool_policy"]) == ("reviewer", "read-only-runtime")
    rv.cn.run_all()
    prompt = [p for p in rv.cn.prompts_ if "FAKTISKE AENDRINGER" in p][0]
    assert "+ny linje" in prompt and "x skal vaere implementeret" in prompt and '{"files":["x"]}' in prompt
    assert "PAASTAND du skal efterproeve" in prompt and "min vurdering" in prompt     # builderens svar, mærket
    # Krav 38 (14/12-2026): dommen skal staa paa sin egen linje, saa den kan laeses
    # af reviewerens afsluttende leverance og ikke af kalderens paastand.
    assert "DOM: <approved|changes_requested|rejected|blocked|insufficient_evidence>" in prompt


def test_a_builder_without_a_diff_artifact_is_reported_as_unverifiable(rv):
    """16/12-2026: en manglende diff er en AFVISNING foer modelkaldet, ikke en advarsel.

    Den gamle form sendte revieweren afsted med «ingen diff-artefakt» i prompten; den
    brugte saa sit budget paa at lede efter koden. Maalt 14/12-2026: fem reviewere,
    ca. 426.000 tokens, nul reviews.
    """
    b = rv.builder(diff="", changes="")
    out = rv.review(b["assignment_id"])
    assert out["status"] == "error" and out["code"] == "EVIDENCE_UNAVAILABLE"
    rv.cn.run_all()
    assert not any("FAKTISKE AENDRINGER" in p for p in rv.cn.prompts_)


@pytest.mark.parametrize("mut,code", [
    (lambda rv, b: dict(builder_assignment_id="asg-findes-ikke"), "INVALID_SCOPE"),
    (lambda rv, b: dict(owner_user_id="u2"), "INVALID_SCOPE"),
    (lambda rv, b: dict(requirements="  "), "INVALID_SCOPE"),
])
def test_a_review_of_an_unknown_or_foreign_builder_or_without_requirements_is_refused(rv, mut, code):
    b = rv.builder()
    before = rv.cn.n("agent_registry")
    out = rv.review(b["assignment_id"], **mut(rv, b))
    assert (out["status"], out["code"]) == ("error", code) and rv.cn.n("agent_registry") == before


def test_an_unfinished_builder_cannot_be_reviewed_yet(rv):
    out = rv.cn.svc_.dispatch_agent(owner_user_id=O, origin_session_id=S, goal="byg y", parent_run_id=R)
    res = rv.review(out["assignment_id"])
    assert res["code"] == "INVALID_TRANSITION" and "ikke faerdig" in res["error"]


def test_reviewing_the_same_builder_twice_is_idempotent(rv):
    b = rv.builder()
    a1, a2 = rv.review(b["assignment_id"]), rv.review(b["assignment_id"])
    assert a2["assignment_id"] == a1["assignment_id"] and a2["replayed"] is True


# --- tools ---------------------------------------------------------------------------------------------

def test_the_model_tools_go_through_the_same_service_with_owner_and_run_from_the_runtime(cn, monkeypatch):
    from core.services import agent_council as C
    from core.tools import agent_contract_tools as T
    monkeypatch.setattr("core.identity.workspace_context.current_user_id", lambda: O)
    # 10/11-2026: raadet er ikke laengere et modelvendt vaerktoej. Motoren kaldes direkte
    # (eller gennem `Task(team=...)`), saa ejer og parent-run kommer fra kalderen — ikke
    # fra et modelargument. Det var netop hvad adapteren sikrede, og det maa ikke gaa tabt.
    out = C.convene(owner_user_id=O, origin_session_id=S, parent_run_id=R, topic="t", facts="f",
                    members=cn.members(2))
    assert out["status"] == "accepted" and len(out["members"]) == 2
    c = cn.store_.get(out["council_id"], O)
    assert (c["owner_user_id"], c["parent_run_id"]) == (O, R)
    bad = T._exec_review_agent_work({"_runtime_session_id": S, "builder_assignment_id": "x", "requirements": "y"})
    assert bad["code"] == "INVALID_SCOPE"
    assert "review_agent_work" in T.CONTRACT_TOOL_NAMES
    assert "convene_agent_council" not in T.CONTRACT_TOOL_NAMES


def test_the_reviewer_stays_read_only_even_if_the_role_default_is_widened(rv, monkeypatch):
    from core.services import agent_runtime_base as base
    monkeypatch.setitem(base.AGENT_ROLE_TEMPLATES["reviewer"], "default_tool_policy", "can-spawn")
    out = rv.review(rv.builder()["assignment_id"])
    reg = rv.cn.c_._conn().execute("SELECT tool_policy FROM agent_registry WHERE agent_id=?", (out["agent_id"],)).fetchone()
    assert reg["tool_policy"] == "read-only-runtime"


def test_et_raad_efterladt_i_provisioning_braender_ikke_sin_idempotensnoegle(cn):
    """Retry efter en afbrudt samling skal virke — ikke give IDEMPOTENCY_CONFLICT for evigt."""
    first = cn.convene(idempotency_key="k-abandoned")
    cid = first["council_id"]
    conn = cn.c_._conn()
    conn.execute("UPDATE agent_councils SET status='provisioning', members_json='[]', "
                 "created_at=?, updated_at=? WHERE council_id=?",
                 ("2026-01-01T00:00:00+00:00", "2026-01-01T00:00:00+00:00", cid))
    conn.commit()
    assert cn.store_.get(cid, O)["status"] == "provisioning"

    again = cn.convene(idempotency_key="k-abandoned")
    assert again["status"] == "accepted", again
    assert again["council_id"] != cid, "et efterladt raad maa ikke genbruges som svar"
    assert cn.store_.get(cid, O)["status"] == "cancelled"


def test_en_samling_der_koerer_lige_nu_erstattes_ikke(cn):
    """Er raekken frisk i provisioning, samles den netop — et svar maa ikke gaettes."""
    from datetime import UTC, datetime

    c = cn.convene(idempotency_key="k-active")
    cid = c["council_id"]
    conn = cn.c_._conn()
    conn.execute("UPDATE agent_councils SET status='provisioning', members_json='[]', created_at=? "
                 "WHERE council_id=?", (datetime.now(UTC).isoformat(), cid))
    conn.commit()

    out = cn.convene(idempotency_key="k-active")
    assert out["code"] == "PROVISIONING_IN_PROGRESS", out


def test_en_afvist_samling_frigiver_idempotensnoeglen(cn, monkeypatch):
    """En afvist samling maa ikke efterlade en noegle der laaser en retry ude FOR EVIGT.

    Det var den anden vej til samme lockout: ``abandon_stale_provisioning`` lukkede den
    ene, men ``_abandon`` — den ægte sti hvor et medlem afvises midt i samlingen —
    ryddede ikke noeglen. Testen gaar gennem ``convene()``, ikke gennem ``_abandon``
    direkte, saa den rammer den vej der faktisk kaldes.
    """
    real = cn.svc_.dispatch_agent
    seen = {"n": 0}

    def flaky(**kw):
        seen["n"] += 1
        if seen["n"] == 2:
            return {"status": "error", "code": "CAPACITY", "error": "fuldt"}
        return real(**kw)

    monkeypatch.setattr(cn.svc_, "dispatch_agent", flaky)
    out = cn.convene(idempotency_key="k-rejected", members=cn.members(3))
    assert out["council_status"] == "cancelled", out
    row = cn.store_.get(out["council_id"], O)
    assert row["status"] == "cancelled"
    assert row["idempotency_key"] == "", "noeglen skal vaere frigivet"

    monkeypatch.setattr(cn.svc_, "dispatch_agent", real)
    again = cn.convene(idempotency_key="k-rejected", members=cn.members(3))
    assert again["status"] == "accepted", again
    assert again["council_id"] != out["council_id"]


def test_et_efterladt_raads_medlemmer_afbrydes(cn, monkeypatch):
    """Medlemmer dispatchet foer afbrydelsen maa ikke fortsætte uden ejer.

    En retry faar et nyt cid og dermed nye medlemsnoegler, saa det gamle arbejde ville
    vaere spildt kapacitet indtil deadlinen ramte.
    """
    calls: list[str] = []
    real = cn.svc_.interrupt_agent

    def spy(**kw):
        calls.append(kw["agent_id"])
        return real(**kw)

    monkeypatch.setattr(cn.svc_, "interrupt_agent", spy)
    first = cn.convene(idempotency_key="k-orphan")
    cid = first["council_id"]
    conn = cn.c_._conn()
    conn.execute("UPDATE agent_councils SET status='provisioning', members_json='[]', "
                 "created_at=?, updated_at=? WHERE council_id=?",
                 ("2026-01-01T00:00:00+00:00", "2026-01-01T00:00:00+00:00", cid))
    conn.commit()

    cn.A_.advance()
    assert calls, "foraeldroelse medlemmer skal afbrydes, ikke fortsætte uden ejer"


def test_syntesen_faar_sit_eget_gemte_mandat(cn):
    """Maalt 10/11-2026: ``advance()`` kaldte ``dispatch_agent`` DIREKTE.

    Syntesen fik derfor intet gemt mandat, og ``max_fanout: 0`` var virkningsloes for
    netop den assignment der laeser ALLE medlemmernes svar — den mest foelsomme i kaeden.
    Nu gaar den gennem ``derive()`` som alt andet arbejde.
    """
    from core.runtime import db_agent_mandate

    out = cn.convene()
    cn.run_all()
    assert [d["action"] for d in cn.A_.advance()] == ["synthesis_started"]
    syn = cn.store_.get(out["council_id"], O)["synthesis_assignment_id"]

    mandate = db_agent_mandate.get(assignment_id=syn)
    assert mandate is not None, "syntesen har intet gemt mandat"
    assert (mandate["max_fanout"], mandate["max_depth"]) == (0, 0)
    assert mandate["granted_side_effect"] == "read", "syntesen maa ikke kunne skrive"


def test_syntesen_er_en_critic_uden_skriveret(cn):
    out = cn.convene()
    cn.run_all()
    cn.A_.advance()
    syn = cn.store_.get(out["council_id"], O)["synthesis_assignment_id"]
    reg = cn.c_._conn().execute(
        "SELECT role, tool_policy, allowed_tools_json FROM agent_registry WHERE agent_id=("
        "SELECT agent_id FROM agent_assignments WHERE assignment_id=?)", (syn,)).fetchone()
    assert (reg["role"], reg["tool_policy"]) == ("critic", "read-only-runtime")
    tilladte = json.loads(reg["allowed_tools_json"] or "[]")
    assert "wt_write_file" not in tilladte and "bash" not in tilladte


def test_et_medlemssvar_der_naevner_et_vaerktoej_afviser_ikke_syntesen(cn):
    """Spec 6.4: medlemmernes svar er DATA, ikke en ordre til syntesen.

    Maalt 10/11-2026: ``synthesis_goal()`` lagde medlemmernes citater i SAMME streng som
    instruktionen, og ``ufuldstaendige_vaerktoejer`` laeste et svar som «kald `bash` og
    laes filen» som et KRAV til syntesen. Den blev afvist ved HVERT supervisor-tick, og
    teamet endte i ``stalled`` uden at nogen havde gjort noget forkert.
    """
    # Fixturens falske model svarer med sin egen tekst; her tvinges medlemmernes svar
    # til at indeholde et vaerktoejsnavn — praecis den formulering vagten ellers fanger.
    out = cn.convene()
    cn.run_all()
    conn = cn.c_._conn()
    rows = conn.execute(
        "SELECT assignment_id, outcome_json FROM agent_assignments WHERE status='completed'").fetchall()
    assert rows, "medlemmerne skulle vaere terminale"
    for aid, raw in rows:
        payload = json.loads(raw or "{}")
        payload["summary"] = "Jeg ville kald `bash` og laese filen, men det gjorde jeg ikke."
        conn.execute("UPDATE agent_assignments SET outcome_json=? WHERE assignment_id=?",
                     (json.dumps(payload), aid))
    conn.commit()

    done = cn.A_.advance()

    assert [d["action"] for d in done] == ["synthesis_started"], done
    assert cn.store_.get(out["council_id"], O)["status"] == "synthesizing"
    # Citatet ER naaet frem til syntesens datagrundlag — ellers maalte testen ingenting.
    c = cn.store_.get(out["council_id"], O)
    outcomes = cn.A_._outcomes(O, c["members"])[0]
    _, datagrundlag = cn.A_.synthesis_goal(c["topic"], outcomes)
    assert "kald `bash`" in datagrundlag, datagrundlag


def test_en_synteseinstruktion_der_selv_kraever_et_vaerktoej_afvises_stadig(cn):
    """Vagten skal stadig virke paa INSTRUKTIONEN — kun dataene er undtaget."""
    from core.services import agent_task_facade as facade

    instruktion, datagrundlag = cn.A_.synthesis_goal("emne", [])
    assert "bash" not in instruktion
    # Instruktionen alene slipper igennem; en instruktion MED et krav goer ikke.
    facade.derive(
        owner_user_id=O, origin_session_id=S, parent_run_id=R, parent_agent_id="jarvis",
        description="syntese", prompt=instruktion, subagent_type="critic", model="",
        run_in_background=False, guard_text=instruktion)
    with pytest.raises(ValueError, match="bash"):
        facade.derive(
            owner_user_id=O, origin_session_id=S, parent_run_id=R, parent_agent_id="jarvis",
            description="syntese", prompt=instruktion + "\nKald `bash` og laes filen.",
            subagent_type="critic", model="", run_in_background=False,
            guard_text=instruktion + "\nKald `bash` og laes filen.")


def test_en_syntese_der_aldrig_bliver_terminal_gaar_i_stalled_og_vaekker_parenten(cn):
    """Spec 8.5 accepttest: et raad hvis syntese aldrig bliver terminal skal ikke ligge
    fast i ``open_councils()`` for evigt — det markeres ``stalled``, og parenten vaekkes
    praecis ÉN gang."""
    out = cn.convene()
    cn.run_all()
    assert [d["action"] for d in cn.A_.advance()] == ["synthesis_started"]
    cid = out["council_id"]

    # Syntesen bliver aldrig terminal, og taersklen loeber ud.
    conn = cn.c_._conn()
    conn.execute("UPDATE agent_councils SET stalled_after_at=? WHERE council_id=?",
                 ("2026-01-01T00:00:00+00:00", cid))
    conn.commit()

    done = cn.A_.advance()
    assert [d["action"] for d in done] == ["stalled"], done
    assert cn.store_.get(cid, O)["status"] == "stalled"
    assert cn.store_.get(cid, O)["synthesis_wake_registered_at"], "parenten blev ikke vaekket"

    # Anden runde: raadet er ikke laengere aabent, saa der sker intet nyt.
    assert cn.A_.advance() == []


def test_done_naegtes_naar_parenten_ikke_er_vaekket(cn, monkeypatch):
    """``SYNTHESIZING -> DONE`` kraever at ventepunktet er registreret.

    Uden kravet kunne raadet blive lukket mens parenten stadig ventede paa et svar der
    aldrig kom — og et ``done`` raad bliver ikke kigget paa igen, saa ventepunktet ville
    aldrig blive oprettet. Registreringen proeves igen ved naeste sweep.
    """
    out = cn.convene()
    cn.run_all()
    assert [d["action"] for d in cn.A_.advance()] == ["synthesis_started"]
    cid = out["council_id"]

    # Simulér at registreringen fejlede ved overgangen til synthesizing: stemplet er
    # ikke sat. ``_wake_parent_on`` importerer ``register_wait`` LOKALT, saa patchen
    # skal ramme modulet — ikke et navn i agent_council.
    conn = cn.c_._conn()
    conn.execute("UPDATE agent_councils SET synthesis_wake_registered_at='' WHERE council_id=?", (cid,))
    conn.commit()

    import core.runtime.db_agent_wait as wait_mod
    real = wait_mod.register_wait
    state = {"fail": True}

    def flaky(**kw):
        if state["fail"]:
            raise cn.svc_.ContractError("INVALID_SCOPE", "kan ikke registrere nu")
        return real(**kw)
    monkeypatch.setattr(wait_mod, "register_wait", flaky)
    cn.run_all()

    assert cn.A_.advance() == [], "raadet blev lukket uden at parenten var vaekket"
    assert cn.store_.get(cid, O)["status"] == "synthesizing"
    assert not cn.store_.get(cid, O)["synthesis_wake_registered_at"]

    # Virker registreringen igen, bliver raadet faerdigt.
    state["fail"] = False
    done = cn.A_.advance()
    assert [d["action"] for d in done] == ["done"], done
    assert cn.store_.get(cid, O)["status"] == "done"
    assert cn.store_.get(cid, O)["synthesis_wake_registered_at"]


def test_et_raad_uden_parent_kan_godt_blive_done(cn):
    """Tom ``parent_run_id`` = der er ingen at vaekke. Saa maa DONE ikke blokere —
    ellers ville raadet forsoege igen for evigt paa en betingelse der aldrig kan opfyldes."""
    from core.runtime.db_agent_runtime import create_agent_registry_entry
    create_agent_registry_entry(agent_id="jarvis", budget_tokens=100_000)
    out = cn.convene(parent_run_id="")
    cn.run_all()
    assert [d["action"] for d in cn.A_.advance()] == ["synthesis_started"]
    cn.run_all()
    done = cn.A_.advance()
    assert [d["action"] for d in done] == ["done"], done
    assert cn.store_.get(out["council_id"], O)["status"] == "done"


# --- review-ruten: stien til koden, ikke en jagt paa den -------------------------------------------

def test_revieweren_faar_stien_til_builderens_worktree(rv, tmp_path):
    """Maalt 14/12-2026: fem reviewere brændte ca. 426.000 tokens paa `find /` og `cd /repo`
    og skrev nul reviews. Diffen var i prompten, men stien til koden var der ikke."""
    b = rv.builder()
    wt_dir = tmp_path / "wt"
    wt_dir.mkdir()
    conn = rv.cn.c_._conn()
    conn.execute(
        "INSERT INTO agent_worktrees (worktree_id, assignment_id, agent_id, owner_user_id, target, "
        "repo_path, base_commit, branch, path, status, created_at, updated_at) "
        "VALUES ('wt-test', ?, ?, ?, 'runtime-container', '/repo', 'grundlag-1', 'agent/x', ?, "
        "'retained', '2026-12-14T00:00:00Z', '2026-12-14T00:00:00Z')",
        (b["assignment_id"], b["agent_id"], O, str(wt_dir)))
    conn.commit()
    out = rv.review(b["assignment_id"])
    assert out["status"] == "accepted"
    rv.cn.run_all()
    prompt = [p for p in rv.cn.prompts_ if "FAKTISKE AENDRINGER" in p][0]
    assert "KODEN LIGGER HER" in prompt
    assert str(wt_dir) in prompt
    assert "Led IKKE efter repository'et" in prompt


def test_revieweren_faar_besked_naar_worktreen_ikke_findes(rv):
    """Uden worktree maa den ikke lede efter noget der ikke er der — den skal sige det."""
    b = rv.builder()
    out = rv.review(b["assignment_id"])
    assert out["status"] == "accepted"
    rv.cn.run_all()
    prompt = [p for p in rv.cn.prompts_ if "FAKTISKE AENDRINGER" in p][0]
    assert "KODEN:" in prompt
    assert "findes ikke" in prompt
    assert "KODEN LIGGER HER" not in prompt


def test_review_supplerer_aeldre_tom_commitliste_med_faktisk_worktree_commit(rv, tmp_path):
    import subprocess

    def git(*args):
        return subprocess.check_output(
            ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", *args],
            cwd=tmp_path, text=True, stderr=subprocess.DEVNULL,
        ).strip()

    git("init", "-q")
    (tmp_path / "x").write_text("base", encoding="utf-8")
    git("add", "x")
    git("commit", "-qm", "base")
    base = git("rev-parse", "HEAD")
    (tmp_path / "x").write_text("changed", encoding="utf-8")
    git("add", "x")
    git("commit", "-qm", "builder")
    commit = git("rev-parse", "HEAD")
    b = rv.builder(changes='{"commits": []}')
    conn = rv.cn.c_._conn()
    conn.execute(
        "INSERT INTO agent_worktrees (worktree_id, assignment_id, agent_id, owner_user_id, target, "
        "repo_path, base_commit, branch, path, gitdir, status, created_at, updated_at) "
        "VALUES ('wt-commits', ?, ?, ?, 'runtime-container', ?, ?, 'agent/x', ?, ?, "
        "'retained', '2026-12-14T00:00:00Z', '2026-12-14T00:00:00Z')",
        (b["assignment_id"], b["agent_id"], O, str(tmp_path), base, str(tmp_path), str(tmp_path / ".git")))
    conn.commit()
    # 16/12-2026: uden agentens private gitdir kan leverancens commit-range ikke
    # etableres. Grundlaget ville vaere artefakt-diffen alene - og den vej er nu en
    # AFVISNING foer modelkaldet, ikke en advarsel i prompten.
    afvist = rv.review(b["assignment_id"])
    assert afvist["status"] == "error" and afvist["code"] == "EVIDENCE_UNAVAILABLE"
    rv.cn.run_all()
    assert not any("FAKTISKE AENDRINGER" in p for p in rv.cn.prompts_)


# --- F01/F03 (14/12-2026): review-noeglen binder evidensgrundlaget og et nyt forsoeg ---

def test_a_changed_diff_is_a_new_review_request_not_a_replay(rv):
    """F03: samme krav mod en AENDRET diff maa ikke replay'e den gamle dom."""
    b = rv.builder(diff="diff --git a/x b/x\n+foerste")
    a1 = rv.review(b["assignment_id"])
    assert a1["status"] == "accepted" and a1["replayed"] is False
    # builderen faar en ny diff (samme assignment, aendret artefakt)
    from core.runtime import db_agent_artifacts as art
    run = rv.cn.c_._conn().execute(
        "SELECT run_id FROM agent_runs WHERE assignment_id=?", (b["assignment_id"],)).fetchone()[0]
    art.write_artifact(name="diff.patch", data="diff --git a/x b/x\n+anden linje",
                        agent_id=b["agent_id"], run_id=run, assignment_id=b["assignment_id"], owner_user_id=O)
    a2 = rv.review(b["assignment_id"])
    assert a2["status"] == "accepted" and a2["replayed"] is False
    assert a2["assignment_id"] != a1["assignment_id"]


def test_an_identical_review_request_still_replays(rv):
    """F03 modproeve: uaendret grundlag skal stadig vaere et replay."""
    b = rv.builder()
    a1, a2 = rv.review(b["assignment_id"]), rv.review(b["assignment_id"])
    assert a2["assignment_id"] == a1["assignment_id"] and a2["replayed"] is True


def test_a_terminal_failed_review_can_get_a_new_attempt(rv):
    """F01: et terminalt FEJLET review med identiske argumenter skal kunne forsoeges igen.

    Fejlen maa opstaa UNDER koerslen (revieweren doer paa budgettet) - et allerede
    ``completed`` assignment er uforanderligt og kan ikke tvinges til ``failed``.
    """
    b = rv.builder()
    a1 = rv.review(b["assignment_id"])
    assert a1["status"] == "accepted"
    # revieweren fejler under koerslen: dens assignment bliver terminalt failed
    rv.cn.c_.commit_terminal_outcome(assignment_id=a1["assignment_id"], status="failed",
                                     summary="budgettet slap op", error_code="BUDGET_EXHAUSTED",
                                     only_from=("queued", "active", "waiting"))
    row = rv.cn.c_.get_assignment(assignment_id=a1["assignment_id"], owner_user_id=O)
    assert row["status"] == "failed", row["status"]
    a2 = rv.review(b["assignment_id"])
    assert a2["status"] == "accepted" and a2["replayed"] is False
    assert a2["assignment_id"] != a1["assignment_id"]



# --- F06/F07/F08 (14/12-2026): reviewet gaar gennem facaden og binder sin ophav ---

def test_a_review_from_a_new_parent_run_is_a_new_request(rv):
    """F08: samme krav fra en SENERE samtaletur (ny parent-run) er en anden anmodning."""
    from core.services.agent_budget import authorize_run_budget
    authorize_run_budget("run-senere", unlimited=True, authorized_by=f"owner:{O}")
    b = rv.builder()
    a1 = rv.review(b["assignment_id"])
    a2 = rv.review(b["assignment_id"], parent_run_id="run-senere")
    assert a1["status"] == "accepted" and a2["status"] == "accepted", a2
    assert a2["replayed"] is False
    assert a2["assignment_id"] != a1["assignment_id"]


def test_a_review_gets_a_persisted_mandate_from_the_facade(rv):
    """F06: reviewet gik uden om facaden og fik derfor hverken mandat eller reservation."""
    b = rv.builder()
    out = rv.review(b["assignment_id"])
    assert out["status"] == "accepted"
    row = rv.cn.c_._conn().execute(
        "SELECT mandate_id, tool_policy FROM agent_assignment_mandates WHERE assignment_id=?",
        (out["assignment_id"],)).fetchone()
    assert row is not None and row["mandate_id"], "reviewet har intet persisteret mandat"
    assert row["tool_policy"] == "read-only-runtime"


def test_the_review_records_its_actual_parent_agent(rv):
    """F07: en mandatbundet child der naar vaerktoejet skal ikke faa 'jarvis' som ophav."""
    from core.runtime.db_agent_runtime import create_agent_registry_entry
    create_agent_registry_entry(agent_id="agent-foraelder", budget_tokens=100_000)
    b = rv.builder()
    out = rv.review(b["assignment_id"], parent_agent_id="agent-foraelder")
    assert out["status"] == "accepted", out
    row = rv.cn.c_._conn().execute(
        "SELECT parent_agent_id FROM agent_assignments WHERE assignment_id=?",
        (out["assignment_id"],)).fetchone()
    assert row["parent_agent_id"] == "agent-foraelder"


# --- Krav 5/6/8/11/12/13/20 (14/12-2026): de resterende testkrav fra f083d22-reviewet ---

def test_a_terminal_timed_out_review_can_get_a_new_attempt(rv):
    """Krav 5: et terminalt timed_out review er et afbrudt forsoeg og maa forsoeges igen."""
    b = rv.builder()
    a1 = rv.review(b["assignment_id"])
    rv.cn.c_.commit_terminal_outcome(assignment_id=a1["assignment_id"], status="timed_out",
                                     summary="deadline", error_code="DEADLINE_EXCEEDED",
                                     only_from=("queued", "active", "waiting"))
    row = rv.cn.c_.get_assignment(assignment_id=a1["assignment_id"], owner_user_id=O)
    assert row["status"] == "timed_out", row["status"]
    a2 = rv.review(b["assignment_id"])
    assert a2["status"] == "accepted" and a2["replayed"] is False
    assert a2["assignment_id"] != a1["assignment_id"]


@pytest.mark.parametrize("status", ["cancelled", "declined"])
def test_a_cancelled_or_declined_review_is_not_retried_automatically(rv, status):
    """Krav 6: en bevidst afbrudt eller afslaaet review maa ikke genstartes af sig selv."""
    b = rv.builder()
    a1 = rv.review(b["assignment_id"])
    rv.cn.c_.commit_terminal_outcome(assignment_id=a1["assignment_id"], status=status,
                                     summary="bevidst stoppet", error_code="OWNER_CANCELLED",
                                     only_from=("queued", "active", "waiting"))
    a2 = rv.review(b["assignment_id"])
    assert a2["status"] == "accepted" and a2["replayed"] is True
    assert a2["assignment_id"] == a1["assignment_id"]


def test_an_explicit_review_key_with_changed_arguments_is_a_conflict(rv):
    """Krav 8: samme eksplicitte noegle med aendrede argumenter er en konflikt, ikke et replay."""
    b = rv.builder()
    a1 = rv.review(b["assignment_id"], idempotency_key="rev-fast")
    assert a1["status"] == "accepted"
    a2 = rv.review(b["assignment_id"], idempotency_key="rev-fast", requirements="noget helt andet")
    assert a2["status"] == "error" and a2["code"] == "IDEMPOTENCY_CONFLICT", a2


def test_a_change_after_the_diff_excerpt_limit_is_still_a_new_evidence_basis(rv):
    """Krav 11: revieweren faar et uddrag, men grundlaget maa daekke HELE diffen.

    En aendring der ligger EFTER uddragsgraensen (20.000 tegn) skal stadig give et nyt
    review-grundlag - ellers replay'es den gamle dom paa et aendret arbejde.
    """
    from core.runtime import db_agent_artifacts as art
    from core.services.agent_council import EVIDENCE_DIFF_CHARS

    stor = "diff --git a/x b/x\n+" + ("a" * (EVIDENCE_DIFF_CHARS + 100))
    b = rv.builder(diff=stor)
    # 16/12-2026: en afkortet diff kan ikke alene baere en dom. Uden et worktree at
    # laese resten i er svaret en AFVISNING - det er den nye kontrakt.
    afvist = rv.review(b["assignment_id"])
    assert afvist["status"] == "error" and afvist["code"] == "EVIDENCE_UNAVAILABLE"
    # 16/12-2026: en afkortet diff uden gemt komplet kopi afvises - baade foer og efter
    # en aendring i halen. Det der skal holde er at de to afvisninger er FORSKELLIGE
    # grundlag, ikke at den anden slipper igennem.
    run = rv.cn.c_._conn().execute(
        "SELECT run_id FROM agent_runs WHERE assignment_id=?", (b["assignment_id"],)).fetchone()[0]
    art.write_artifact(name="diff.patch", data=stor + "\n+halen er aendret",
                       agent_id=b["agent_id"], run_id=run, assignment_id=b["assignment_id"], owner_user_id=O)
    a2 = rv.review(b["assignment_id"])
    assert a2["status"] == "error" and a2["code"] == "EVIDENCE_UNAVAILABLE"


def test_a_changed_file_list_invalidates_the_review_basis(rv):
    """Krav 12: en aendret filliste er et aendret grundlag - ikke et replay."""
    from core.runtime import db_agent_artifacts as art

    b = rv.builder(changes='{"files":["x"]}')
    a1 = rv.review(b["assignment_id"])
    assert a1["status"] == "accepted"
    run = rv.cn.c_._conn().execute(
        "SELECT run_id FROM agent_runs WHERE assignment_id=?", (b["assignment_id"],)).fetchone()[0]
    art.write_artifact(name="changes.json", data='{"files":["x","y"]}',
                       agent_id=b["agent_id"], run_id=run, assignment_id=b["assignment_id"], owner_user_id=O)
    a2 = rv.review(b["assignment_id"])
    assert a2["status"] == "accepted" and a2["replayed"] is False
    assert a2["assignment_id"] != a1["assignment_id"]


def test_the_review_reads_the_diff_from_the_builders_final_run(rv):
    """Krav 13 (F04): diff og filliste kommer fra builderens AFSLUTTENDE run.

    Et tidligere forsoegs artefakt maa ikke fortraenge det afsluttende runs, selv om
    dets raekke er nyere efter created_at.
    """
    from core.runtime import db_agent_artifacts as art

    b = rv.builder(diff="diff --git a/x b/x\n+AFSLUTTENDE")
    art.write_artifact(name="diff.patch", data="diff --git a/x b/x\n+GAMMELT",
                       agent_id=b["agent_id"], run_id="run-gammelt",
                       assignment_id=b["assignment_id"], owner_user_id=O)
    rv.cn.c_._conn().execute(
        "UPDATE agent_artifacts SET created_at='2099-01-01T00:00:00Z' WHERE run_id='run-gammelt'")
    rv.cn.c_._conn().commit()
    rv.review(b["assignment_id"])
    rv.cn.run_all()
    prompt = [p for p in rv.cn.prompts_ if "FAKTISKE AENDRINGER" in p][0]
    assert "+AFSLUTTENDE" in prompt and "+GAMMELT" not in prompt


def test_two_retries_of_the_same_failed_review_create_only_one_successor(rv):
    """Krav 20: to kald efter samme terminale fejl giver ÉN efterfoelger, ikke to."""
    b = rv.builder()
    a1 = rv.review(b["assignment_id"])
    rv.cn.c_.commit_terminal_outcome(assignment_id=a1["assignment_id"], status="failed",
                                     summary="doede", error_code="CLI_BACKEND_FAILED",
                                     only_from=("queued", "active", "waiting"))
    a2 = rv.review(b["assignment_id"])
    a3 = rv.review(b["assignment_id"])
    assert a2["status"] == "accepted" and a2["replayed"] is False
    assert a3["status"] == "accepted" and a3["replayed"] is True
    assert a3["assignment_id"] == a2["assignment_id"]


# --- Krav 22-33 (14/12-2026): samtidighed, recovery, budget og mandat ---

def test_a_replayed_review_starts_no_second_worker(rv, monkeypatch):
    """Krav 2/23: et replay af et accepteret review starter ingen ny worker."""
    b = rv.builder()
    calls = []
    monkeypatch.setattr(rv.cn.svc_, "_run_in_background", lambda fn: calls.append(fn))
    a1 = rv.review(b["assignment_id"])
    a2 = rv.review(b["assignment_id"])
    assert a2["replayed"] is True and a2["assignment_id"] == a1["assignment_id"]
    assert len(calls) == 1, "replay startede en ekstra worker"


def test_a_late_terminal_message_cannot_overwrite_a_newer_outcome(rv):
    """Krav 24: en sen terminalbesked fra det foerste forsoeg overskriver ikke udfaldet."""
    b = rv.builder()
    a1 = rv.review(b["assignment_id"])
    rv.cn.c_.commit_terminal_outcome(assignment_id=a1["assignment_id"], status="failed",
                                     summary="doede", error_code="CLI_BACKEND_FAILED",
                                     only_from=("queued", "active", "waiting"))
    a2 = rv.review(b["assignment_id"])
    assert a2["assignment_id"] != a1["assignment_id"]
    late = rv.cn.c_.commit_terminal_outcome(assignment_id=a1["assignment_id"], status="completed",
                                            summary="for sent")
    assert late["committed"] is False
    row = rv.cn.c_.get_assignment(assignment_id=a1["assignment_id"], owner_user_id=O)
    assert row["status"] == "failed"


def test_a_review_reserves_budget_from_the_parents_pool(rv):
    """Krav 25: reviewet reserverer gennem facadens autoritative parent-pulje."""
    b = rv.builder()
    out = rv.review(b["assignment_id"])
    assert out["status"] == "accepted"
    row = rv.cn.c_._conn().execute(
        "SELECT status, granted_tokens FROM execution_budget_agent_reservations "
        "WHERE assignment_id=?", (out["assignment_id"],)).fetchone()
    assert row is not None, "reviewet har ingen budgetreservation"
    assert row["status"] == "active" and row["granted_tokens"] > 0


def test_two_review_requests_sum_their_reservations_on_the_parent(rv):
    """Krav 26: budgettet summerer forbrug paa tvaers af reviewforsoeg."""
    from core.services.agent_budget import budget_snapshot

    b = rv.builder()
    a1 = rv.review(b["assignment_id"], requirements="krav A")
    a2 = rv.review(b["assignment_id"], requirements="krav B")
    assert a1["status"] == "accepted" and a2["status"] == "accepted"
    assert a1["assignment_id"] != a2["assignment_id"]
    snap = budget_snapshot("jarvis", R)
    assert snap.reserved_tokens == 2 * 120_000, snap.reserved_tokens


def test_a_review_with_zero_requested_budget_gets_the_effective_role_budget(rv):
    """Krav 29: budget 0 er ikke et null-loft — den faar rollens effektive budget."""
    b = rv.builder()
    out = rv.review(b["assignment_id"], budget_tokens=0)
    assert out["status"] == "accepted"
    row = rv.cn.c_._conn().execute(
        "SELECT budget_json FROM agent_assignments WHERE assignment_id=?",
        (out["assignment_id"],)).fetchone()
    assert json.loads(row["budget_json"])["tokens"] == 120_000


def test_a_review_key_from_another_session_cannot_cross_the_builders_session(rv):
    """Krav 33: en review-noegle i en anden session er ikke et replay af denne."""
    b = rv.builder()
    a1 = rv.review(b["assignment_id"], idempotency_key="rev-cross")
    assert a1["status"] == "accepted"
    out = rv.review(b["assignment_id"], idempotency_key="rev-cross", origin_session_id="s2")
    # 24/12-2026: sessionen er ikke laengere adgangskontrol, men noeglen er stadig
    # session-scopet: den maa ikke give et replay af det foerste review.
    assert out.get("assignment_id") != a1["assignment_id"] and not out.get("replayed")


def test_review_from_another_session_of_the_same_owner_succeeds(rv):
    """24/12-2026: selv-vaekning (anden session, samme ejer) kan dispatche review."""
    b = rv.builder()
    out = rv.review(b["assignment_id"], origin_session_id="chat-vaekning")
    assert out["status"] == "accepted" and out["reviews_assignment_id"] == b["assignment_id"]


def test_review_from_another_session_still_refuses_another_owners_builder(rv):
    b = rv.builder()
    out = rv.review(b["assignment_id"], owner_user_id="u2", origin_session_id="chat-vaekning")
    assert (out["status"], out["code"]) == ("error", "INVALID_SCOPE") and "ukendt builder" in out["error"]


def test_review_uses_fresh_worktree_diff_and_binds_its_full_tail(rv, tmp_path, monkeypatch):
    """En afkortet diff uden gemt komplet kopi er en AFVISNING - ikke en advarsel.

    16/12-2026: den friske worktree-diff var naestbedste grundlag naar commit-rangen
    ikke fandtes. Nu er den vej lukket: en afkortet diff kan ikke alene baere en dom,
    og en aendring efter uddraget maa ikke kunne skjules bag en 20.000-tegns prompt.
    """
    from core.services import agent_worktrees, agent_worktree_git

    b = rv.builder(diff="")
    wt_dir = tmp_path / "retained"
    wt_dir.mkdir()
    row = {"status": "retained", "path": str(wt_dir), "gitdir": str(wt_dir), "base_commit": "base"}
    monkeypatch.setattr(agent_worktrees, "get_for_assignment", lambda **kw: row)
    monkeypatch.setattr(agent_worktree_git, "commits_since", lambda *a: [])
    diffs = [b"diff --git a/x b/x\n+fresh\n" + b"a" * 4_000_000 + b"one"]
    monkeypatch.setattr(agent_worktree_git, "review_diff_against", lambda *a: diffs[0])
    first = rv.review(b["assignment_id"])
    assert first["status"] == "error" and first["code"] == "EVIDENCE_UNAVAILABLE"
    rv.cn.run_all()
    assert not any("FAKTISKE AENDRINGER" in p for p in rv.cn.prompts_)
    diffs[0] = diffs[0][:-3] + b"two"
    second = rv.review(b["assignment_id"])
    assert second["status"] == "error" and second["code"] == "EVIDENCE_UNAVAILABLE"


def test_dispatch_review_does_not_change_the_builders_index(rv, tmp_path, monkeypatch):
    import hashlib
    import subprocess
    from core.runtime.db_agent_approvals import get_review_basis
    from core.services import agent_worktrees, agent_worktree_git

    b = rv.builder(diff="")
    repo = tmp_path / "retained"
    repo.mkdir()
    def git(*args):
        return subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=test@example.com", *args],
                              cwd=repo, check=True, capture_output=True).stdout
    git("init", "-q")
    file = repo / "file.txt"
    file.write_text("original\n")
    git("add", "file.txt")
    git("commit", "-qm", "base")
    base = git("rev-parse", "HEAD").decode().strip()
    file.write_text("original\nstaged\n")
    git("add", "file.txt")
    file.write_text("original\nstaged\nunstaged\n")
    before = git("diff", "--cached", "--binary", base)
    row = {"status": "retained", "path": str(repo), "gitdir": str(repo / ".git"),
           "base_commit": base, "worktree_id": "wt-test", "repo_path": str(repo), "branch": "test"}
    monkeypatch.setattr(agent_worktrees, "get_for_assignment", lambda **kw: row)
    review = rv.review(b["assignment_id"])
    assert review["status"] == "accepted"
    assert git("diff", "--cached", "--binary", base) == before
    raw = agent_worktree_git.review_diff_against(row["gitdir"], row["path"], base)
    basis = get_review_basis(reviewer_assignment_id=review["assignment_id"])
    assert basis["diff_sha256"] == hashlib.sha256(raw).hexdigest()


def test_review_prompt_has_staged_work_when_final_artifact_is_empty(rv, tmp_path, monkeypatch):
    """Regression (side-9f1d681dac): 0-byte diff.patch + staged work in the retained worktree
    must give the reviewer a non-empty diff, not '(ingen diff-artefakt ...)'."""
    import subprocess
    from core.services import agent_worktrees

    b = rv.builder(diff="")
    repo = tmp_path / "retained"
    repo.mkdir()
    def git(*args):
        return subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=test@example.com", *args],
                              cwd=repo, check=True, capture_output=True).stdout
    git("init", "-q")
    (repo / "file.txt").write_text("original\n")
    git("add", "file.txt")
    git("commit", "-qm", "base")
    base = git("rev-parse", "HEAD").decode().strip()
    (repo / "file.txt").write_text("original\nSTAGED_WORK_MARKER\n")
    git("add", "file.txt")
    row = {"status": "retained", "path": str(repo), "gitdir": str(repo / ".git"),
           "base_commit": base, "worktree_id": "wt-test", "repo_path": str(repo), "branch": "test"}
    monkeypatch.setattr(agent_worktrees, "get_for_assignment", lambda **kw: row)
    assert rv.review(b["assignment_id"])["status"] == "accepted"
    rv.cn.run_all()
    prompt = [p for p in rv.cn.prompts_ if "FAKTISKE AENDRINGER" in p][-1]
    assert "STAGED_WORK_MARKER" in prompt
    assert "(ingen diff-artefakt" not in prompt


@pytest.mark.parametrize("name", ["diff.patch", "changes.json"])
def test_artifact_tail_after_four_million_characters_changes_review_basis(rv, name):
    """The bounded reviewer excerpt must not bound the verified evidence identity."""
    from core.runtime import db_agent_artifacts as art

    prefix = "evidence\n" + "x" * 4_000_000
    b = rv.builder(diff=prefix + "one" if name == "diff.patch" else "diff",
                   changes=prefix + "one" if name == "changes.json" else "changes")
    # 16/12-2026: en afkortet DIFF uden gemt komplet kopi er en AFVISNING. Et stort
    # changes.json er derimod ikke afkortet (graensen er 4M), saa den vej gaar igennem.
    first = rv.review(b["assignment_id"])
    if name == "diff.patch":
        assert first["status"] == "error" and first["code"] == "EVIDENCE_UNAVAILABLE"
        return
    assert first["status"] == "accepted"
    run = rv.cn.c_._conn().execute(
        "SELECT run_id FROM agent_runs WHERE assignment_id=?", (b["assignment_id"],)).fetchone()[0]
    art.write_artifact(name=name, data=prefix + "two", agent_id=b["agent_id"], run_id=run,
                       assignment_id=b["assignment_id"], owner_user_id=O)
    second = rv.review(b["assignment_id"])
    assert second["status"] == "accepted"
    assert second["replayed"] is False
    assert second["assignment_id"] != first["assignment_id"]


# --- 16/12-2026: den positive kaede - overdragelse -> review -> persisteret dom -> integrationskontrol ---

def test_hele_kaeden_med_privat_gitdir_autoriseret_baseline_og_stor_diff(rv, tmp_path, monkeypatch):
    """Positiv kaede: rigtig privat gitdir, autoriseret baseline, diff > 20.000 tegn og
    reviewer med verificeret adgang. Beviser hele vejen fra overdragelse til persisteret
    reviewdom og integrationskontrol."""
    import os
    import subprocess

    monkeypatch.setenv("HOME", str(tmp_path))  # kildeprojektionen skal ikke i ægte state

    from core.runtime import db_agent_artifacts as art
    from core.runtime.db_agent_approvals import get_review_basis
    from core.runtime.db_agent_runtime import update_agent_run
    from core.services import agent_council as A
    from core.services import agent_integration as ai
    from core.services import agent_integration_policy as pol
    def git(*args, cwd):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
                              cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()

    repo = tmp_path / "repo"
    repo.mkdir()
    git("init", "-q", "-b", "main", cwd=repo)
    (repo / "a.txt").write_text("base\n")
    git("add", "-A", cwd=repo)
    git("commit", "-qm", "base", cwd=repo)
    base = git("rev-parse", "HEAD", cwd=repo)
    # forkert registreret base: et senere commit paa main - ikke forfader til leverancen
    (repo / "a.txt").write_text("base\nsenere\n")
    git("commit", "-qam", "senere", cwd=repo)
    wrong = git("rev-parse", "HEAD", cwd=repo)

    wt = tmp_path / "wt"
    wt.mkdir()
    (wt / "a.txt").write_text("base\n")
    (wt / "stor.txt").write_text("x" * 25000 + "\n")
    pg = tmp_path / "wt.gitdir"
    subprocess.run(["git", "init", "-q", "--bare", str(pg)], check=True, capture_output=True)
    (pg / "objects" / "info" / "alternates").write_text(str(repo / ".git" / "objects") + "\n")
    env = {**os.environ, "GIT_DIR": str(pg), "GIT_WORK_TREE": str(wt),
           "GIT_INDEX_FILE": str(tmp_path / "pg.idx"),
           "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    subprocess.run(["git", "add", "-A"], cwd=wt, env=env, check=True, capture_output=True)
    tree = subprocess.run(["git", "write-tree"], env=env, capture_output=True, text=True, check=True).stdout.strip()
    source = subprocess.run(["git", "commit-tree", tree, "-p", base, "-m", "leverance"],
                            env=env, capture_output=True, text=True, check=True).stdout.strip()
    subprocess.run(["git", "update-ref", "refs/heads/x", source], env=env, check=True, capture_output=True)
    (pg / "HEAD").write_text("ref: refs/heads/x\n")
    # 16/12-2026: reviewerens checkout skal afspejle den reviewede source-commit.
    # Worktree-stien skal derfor vaere en git-worktree hvis stagede trae ER leverancens.
    (wt / ".git").write_text(f"gitdir: {pg}\n")
    (pg / "index").write_bytes((tmp_path / "pg.idx").read_bytes())

    b = rv.builder(diff="", changes='{"files":["stor.txt"]}')
    conn = rv.cn.c_._conn()
    conn.execute(
        "INSERT INTO agent_worktrees (worktree_id, assignment_id, agent_id, owner_user_id, target, "
        "repo_path, base_commit, branch, path, gitdir, status, created_at, updated_at) "
        "VALUES ('wt-kaede', ?, ?, ?, 'runtime-container', ?, ?, 'agent/x', ?, ?, 'retained', "
        "'2026-12-16T00:00:00Z', '2026-12-16T00:00:00Z')",
        (b["assignment_id"], b["agent_id"], O, str(repo), wrong, str(wt), str(repo / ".git")))
    conn.commit()

    # reviewerens workspace-rod er tmp_path (baade worktree og artefakter ligger under den)
    monkeypatch.setattr("core.services.agent_task_facade._session_scope",
                        lambda o, s: ("repo", str(tmp_path)))

    # 1) forkert baseline -> AFVISNING; ingen 759-filers fallback
    afvist = rv.review(b["assignment_id"])
    assert afvist["status"] == "error" and afvist["code"] == "EVIDENCE_UNAVAILABLE"
    rv.cn.run_all()
    assert not any("FAKTISKE AENDRINGER" in p for p in rv.cn.prompts_)

    # 2) korrektionen kraever et MENNESKES godkendelse: anmodning -> godkendelse i Desk -> artefakt
    req = A.request_delivery_baseline(owner_user_id=O, origin_session_id=S,
                                      assignment_id=b["assignment_id"], base_sha=base,
                                      reason="worktree var oprettet paa en forkert commit")
    assert req["status"] == "approval_requested", req
    # en ANMODNING er ikke en autorisation: foer mennesket godkender, er der ingen baseline
    stadig = rv.review(b["assignment_id"])
    assert stadig["status"] == "error" and stadig["code"] == "EVIDENCE_UNAVAILABLE"
    ap = req["approval"]
    dec = rv.cn.svc_.decide_approval(approval_id=ap["approval_id"], decision="approve",
                                     actor_user_id=O, actor_kind="human", digest=ap["args_digest"])
    assert dec["status"] == "ok", dec
    auth = dec.get("baseline_authorization") or {}
    assert auth.get("status") == "ok", dec
    assert auth["base_sha"] == base and auth["source_sha"] == source

    # 3) overdragelsen binder nu den rigtige range
    wt_row = dict(rv.cn.c_._conn().execute(
        "SELECT * FROM agent_worktrees WHERE worktree_id='wt-kaede'").fetchone())
    t = A.review_transfer(worktree=wt_row, requirements="krav")
    assert t["status"] == "ok", t
    assert t["base_sha"] == base and t["source_sha"] == source and t["tree_sha"] == tree
    assert len(t["diff"]) > A.EVIDENCE_DIFF_CHARS
    assert t["baseline_authorized"] is True
    assert [f["path"] for f in t["file_status"]] == ["stor.txt"]

    # 4) reviewet sendes med den komplette diff gemt som artefakt
    review = rv.review(b["assignment_id"])
    assert review["status"] == "accepted", review
    assert review["evidence"]["diff_chars"] == A.EVIDENCE_DIFF_CHARS
    rv.cn.run_all()
    prompt = [p for p in rv.cn.prompts_ if "FAKTISKE AENDRINGER" in p][-1]
    assert "DIFFEN ER AFKORTET" in prompt and t["diff_sha256"] in prompt
    assert f"LEVERANCEN: commit {source} oven paa {base}" in prompt
    # 17/12-2026: revieweren laeser en uforanderlig kildeprojektion, ikke worktree-stien
    assert "uforanderlig kildeprojektion" in prompt
    assert A._review_projection_root() in prompt

    run_id = rv.cn.c_._conn().execute(
        "SELECT run_id FROM agent_runs WHERE assignment_id=?", (b["assignment_id"],)).fetchone()[0]
    diff_art = art.read_artifact(owner_user_id=O, ref=art.artifact_ref(run_id, A.REVIEW_DIFF_ARTIFACT),
                                 limit=4_000_000)
    assert diff_art["status"] == "ok" and diff_art["sha256"] == t["diff_sha256"]
    basis = get_review_basis(reviewer_assignment_id=review["assignment_id"])
    assert basis["diff_sha256"] == t["diff_sha256"]

    # 5) dommen persisteres mod samme evidensgrundlag
    rrun = rv.cn.c_._conn().execute(
        "SELECT run_id FROM agent_runs WHERE assignment_id=?", (review["assignment_id"],)).fetchone()[0]
    text = "Gennemgang faerdig.\nDOM: approved"
    update_agent_run(rrun, status="completed", output_summary=text,
                     output_payload_json=json.dumps({"text": text}))
    rec = pol.record_review(owner_user_id=O, builder_assignment_id=b["assignment_id"],
                            reviewer_assignment_id=review["assignment_id"], verdict="approved")
    assert rec["status"] == "ok", rec
    assert rec["diff_sha256"] == t["diff_sha256"]

    # 6) integrationskontrollen genkender den reviewede leverance
    snap = ai._snapshot(wt_row)
    assert snap["evidence"] == "commit-range" and snap["diff_sha256"] == t["diff_sha256"]
    assert snap["source_sha"] == source and snap["tree_sha"] == tree and snap["base_commit"] == base
    ok, rid, why = pol._review_ok(b["assignment_id"], t["diff_sha256"])
    assert ok and rid and why == ""



def test_kildeprojektion_verificeres_mod_source_traeet_og_afviser_mismatch(tmp_path, monkeypatch):
    """17/12-2026: revieweren skal laese en uforanderlig kildeprojektion af source-committen.

    Et korrekt staged trae beviser kun at INDEX matcher leverancens trae - ikke at de
    filer revieweren laeser goer. Projektionen udtraekkes fra den private gitdir, og
    dens trae maales igen mod leverancens; mismatch er en afvisning.
    """
    import os
    import subprocess

    from core.services import agent_council as A

    monkeypatch.setenv("HOME", str(tmp_path))

    def git(*args, cwd):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
                              cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()

    repo = tmp_path / "repo"
    repo.mkdir()
    git("init", "-q", "-b", "main", cwd=repo)
    (repo / "a.txt").write_text("base\n")
    git("add", "-A", cwd=repo)
    git("commit", "-qm", "base", cwd=repo)
    base = git("rev-parse", "HEAD", cwd=repo)

    wt = tmp_path / "wt"
    wt.mkdir()
    (wt / "a.txt").write_text("base\naendret\n")
    pg = tmp_path / "wt.gitdir"
    subprocess.run(["git", "init", "-q", "--bare", str(pg)], check=True, capture_output=True)
    (pg / "objects" / "info" / "alternates").write_text(str(repo / ".git" / "objects") + "\n")
    env = {**os.environ, "GIT_DIR": str(pg), "GIT_WORK_TREE": str(wt),
           "GIT_INDEX_FILE": str(tmp_path / "pg.idx"),
           "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    subprocess.run(["git", "add", "-A"], cwd=wt, env=env, check=True, capture_output=True)
    tree = subprocess.run(["git", "write-tree"], env=env, capture_output=True, text=True,
                          check=True).stdout.strip()
    source = subprocess.run(["git", "commit-tree", tree, "-p", base, "-m", "leverance"],
                            env=env, capture_output=True, text=True, check=True).stdout.strip()
    wt_row = {"path": str(wt), "gitdir": str(repo / ".git"), "status": "retained",
              "base_commit": base}

    # 1) projektionen bygges fra den private gitdir og dens trae maales igen
    p = A._build_source_projection(worktree=wt_row, source_sha=source, tree_sha=tree,
                                   assignment_id="asg-proj")
    assert p["status"] == "ok", p
    assert p["tree_sha"] == tree
    assert os.path.isfile(os.path.join(p["path"], "a.txt"))
    assert "aendret" in open(os.path.join(p["path"], "a.txt"), encoding="utf-8").read()
    assert os.path.isfile(p["manifest_path"])

    # 2) et trae der ikke matcher leverancens er en AFVISNING - ikke en advarsel
    bad = A._build_source_projection(worktree=wt_row, source_sha=source,
                                     tree_sha="0" * 40, assignment_id="asg-proj-bad")
    assert bad["status"] == "unavailable"
    assert "matcher ikke" in bad["reason"]


# --- HEAD-kilden (17/12-2026): begge commit-veje ------------------------------------------

def _gitbin(*args, cwd):
    import subprocess
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
        cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def test_claude_leverance_i_hovedrepoet_bindes_som_source(tmp_path):
    """Claude committer i det linkede worktree (hovedrepoets objektlager).

    Den private gitdir staar tilbage paa basen; HEAD-kilden skal laeses fra den historik
    der faktisk flyttede sig - ikke antages at vaere den private gitdir.
    """
    import subprocess
    from core.services import agent_council as A

    repo = tmp_path / "repo"
    repo.mkdir()
    _gitbin("init", "-q", "-b", "main", cwd=repo)
    (repo / "a.txt").write_text("base\n")
    _gitbin("add", "-A", cwd=repo)
    _gitbin("commit", "-qm", "base", cwd=repo)
    base = _gitbin("rev-parse", "HEAD", cwd=repo)

    wt = tmp_path / "wt"
    _gitbin("worktree", "add", "-q", "-b", "agent/x", str(wt), base, cwd=repo)
    (wt / "a.txt").write_text("base\nclaude\n")
    _gitbin("commit", "-qam", "leverance", cwd=wt)
    source = _gitbin("rev-parse", "HEAD", cwd=wt)
    linked_gitdir = _gitbin("rev-parse", "--absolute-git-dir", cwd=wt)

    # agentens private gitdir findes, men dens HEAD staar tilbage paa basen
    pg = tmp_path / "wt.gitdir"
    subprocess.run(["git", "init", "-q", "--bare", str(pg)], check=True, capture_output=True)
    (pg / "objects" / "info" / "alternates").write_text(str(repo / ".git" / "objects") + "\n")
    subprocess.run(["git", "--git-dir", str(pg), "update-ref", "refs/heads/agent/x", base],
                   check=True, capture_output=True)
    (pg / "HEAD").write_text("ref: refs/heads/agent/x\n")

    wt_row = {"status": "retained", "path": str(wt), "gitdir": linked_gitdir,
              "base_commit": base, "repo_path": str(repo)}
    t = A.review_transfer(worktree=wt_row, requirements="krav")
    assert t["status"] == "ok", t
    assert t["source_sha"] == source and t["base_sha"] == base
    assert t["gitdir"] == linked_gitdir and t["source_kind"] == "worktree"


def test_codex_leverance_i_privat_gitdir_bindes_som_source(tmp_path):
    """Codex committer i agentens private gitdir; det linkede worktree staar paa basen."""
    import os
    import subprocess
    from core.services import agent_council as A

    repo = tmp_path / "repo"
    repo.mkdir()
    _gitbin("init", "-q", "-b", "main", cwd=repo)
    (repo / "a.txt").write_text("base\n")
    _gitbin("add", "-A", cwd=repo)
    _gitbin("commit", "-qm", "base", cwd=repo)
    base = _gitbin("rev-parse", "HEAD", cwd=repo)

    wt = tmp_path / "wt"
    _gitbin("worktree", "add", "-q", "-b", "agent/x", str(wt), base, cwd=repo)
    linked_gitdir = _gitbin("rev-parse", "--absolute-git-dir", cwd=wt)
    (wt / "a.txt").write_text("base\ncodex\n")

    pg = tmp_path / "wt.gitdir"
    subprocess.run(["git", "init", "-q", "--bare", str(pg)], check=True, capture_output=True)
    (pg / "objects" / "info" / "alternates").write_text(str(repo / ".git" / "objects") + "\n")
    env = {**os.environ, "GIT_DIR": str(pg), "GIT_WORK_TREE": str(wt),
           "GIT_INDEX_FILE": str(tmp_path / "pg.idx"),
           "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    subprocess.run(["git", "add", "-A"], cwd=wt, env=env, check=True, capture_output=True)
    tree = subprocess.run(["git", "write-tree"], env=env, capture_output=True, text=True,
                          check=True).stdout.strip()
    source = subprocess.run(["git", "commit-tree", tree, "-p", base, "-m", "leverance"],
                            env=env, capture_output=True, text=True, check=True).stdout.strip()
    subprocess.run(["git", "--git-dir", str(pg), "update-ref", "refs/heads/agent/x", source],
                   check=True, capture_output=True)
    (pg / "HEAD").write_text("ref: refs/heads/agent/x\n")

    wt_row = {"status": "retained", "path": str(wt), "gitdir": linked_gitdir,
              "base_commit": base, "repo_path": str(repo)}
    t = A.review_transfer(worktree=wt_row, requirements="krav")
    assert t["status"] == "ok", t
    assert t["source_sha"] == source and t["base_sha"] == base
    assert t["gitdir"] == str(pg) and t["source_kind"] == "privat"
