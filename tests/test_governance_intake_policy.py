"""side-4818f75209: automatic Nexus intake + mandate-gated dispatch.

Every positive control has a negative twin that fails if the gate is removed.
Stores are redirected to tmp (isolated_runtime + tmp proposal file).
"""
from __future__ import annotations

import pytest

from core.services import nexus_collaboration as nx

CLAUDE, GPT = "external:claude", "external:chatgpt"


@pytest.fixture()
def env(isolated_runtime, tmp_path, monkeypatch):
    from core.runtime import state_store
    from core.services import governance_policy, session_mandate, side_tasks

    (tmp_path / "state").mkdir()
    monkeypatch.setattr(state_store, "_STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(nx, "_lager", lambda: tmp_path / "nexus_proposals.json")
    class E:
        pass

    e = E()
    e.nx, e.st, e.sm, e.gp = nx, side_tasks, session_mandate, governance_policy
    # in-memory side_tasks store (same technique as the dispatcher tests)
    rows: list = []
    monkeypatch.setattr(side_tasks, "load_json", lambda _k, _d: list(rows))
    monkeypatch.setattr(side_tasks, "save_json", lambda _k, v: rows.__setitem__(slice(None), v))
    e.rows = rows
    e.state_store = state_store
    return e


def submit(env, who=CLAUDE, title="Undersøg X", prompt="Læs og rapportér om X", **kw):
    m = env.nx.resolve_external(who)
    assert m is not None
    return env.nx.submit_proposal(m, title=title, prompt=prompt, **kw)


def owner_mandate(env, covers=("side_task.run",), ttl=3600):
    return env.sm.grant("test-mandat", scope="time", ttl_seconds=ttl, covers=list(covers),
                        owner_role="owner", owner_principal="bjorn")


@pytest.mark.parametrize("who", [CLAUDE, GPT])
def test_authenticated_proposal_becomes_one_pending_task_with_lineage(env, who):
    out = submit(env, who, priority="high")
    rc = out["receipt"]
    assert rc["registered"] and rc["state"] == "awaiting_mandate"
    assert rc["authorized"] is False and rc["activated"] is False
    task = env.st.get(rc["side_task_id"])
    assert task["status"] == "pending" and task["mandate_required"] is True
    assert task["autonomy_mode"] == "none"
    assert task["prompt"] == "Læs og rapportér om X"          # full text preserved
    assert task["intake"]["principal_id"] == who
    assert task["intake"]["payload_hash"] == out["proposal"]["payload_hash"]
    assert task["intake"]["proposal_id"] == out["proposal"]["proposal_id"]
    assert task["priority"] == "high"
    assert out["proposal"]["intake_task_id"] == rc["side_task_id"]
    assert len(env.rows) == 1


def test_unlisted_principal_makes_no_task(env, monkeypatch):
    kopi = dict(env.nx.EXTERNAL_PRINCIPALS)
    out = submit(env)  # claude is listed; now drop it from policy
    env.rows.clear()
    env.gp._put({"intake_principals": [GPT]})
    out = submit(env, CLAUDE, title="andet", prompt="andet indhold")
    assert out["receipt"]["registered"] is False and "eksplicit" in out["receipt"]["reason"]
    assert env.rows == []
    assert kopi  # unused guard


def test_emergency_stop_blocks_intake_and_policy_integration(env):
    env.gp.emergency_stop("test")
    out = submit(env)
    assert out["receipt"]["registered"] is False and env.rows == []
    assert env.gp.policy_integration_enabled() is False
    with pytest.raises(ValueError):
        env.gp.emergency_stop("")


def test_invalid_priority_and_incomplete_text_fail_closed(env):
    m = env.nx.resolve_external(CLAUDE)
    assert env.nx.submit_proposal(m, title="a", prompt="b", priority="urgent!!")["status"] == "error"
    assert env.nx.submit_proposal(m, title="a", prompt="")["status"] == "error"
    assert env.rows == []


def test_replay_of_same_payload_deduplicates_to_one_task(env):
    a = submit(env)["receipt"]
    b = submit(env)["receipt"]          # a new proposal id, identical content
    assert a["side_task_id"] == b["side_task_id"] and b["deduplicated"] is True
    assert len(env.rows) == 1
    c = submit(env, prompt="Læs og rapportér om Y")["receipt"]   # changed payload = new task
    assert c["side_task_id"] != a["side_task_id"] and len(env.rows) == 2


def test_other_principals_same_text_do_not_collide(env):
    a = submit(env, CLAUDE)["receipt"]["side_task_id"]
    b = submit(env, GPT)["receipt"]["side_task_id"]
    assert a != b


def test_registered_task_cannot_be_claimed_activated_or_queued(env):
    tid = submit(env)["receipt"]["side_task_id"]
    # even with autonomy_mode forced to inspect (as the old hand-over did) nothing starts
    env.rows[0]["autonomy_mode"] = "inspect"
    assert env.st.claim_autonomous(worker_id="w") is None
    for decision in ("queued", "activated", "running"):
        out = env.st.resolve(tid, decision=decision, lukket_af="jarvis")
        assert out["status"] == "error" and out["code"] == "AWAITING_MANDATE"
    assert env.rows[0]["status"] == "pending"


def test_intake_does_not_touch_other_tasks(env):
    other = env.st.flag(title="Anden", prompt="p", autonomy_mode="inspect")["side_task_id"]
    submit(env)
    assert env.st.get(other)["status"] == "pending"
    assert env.st.get(other)["autonomy_mode"] == "inspect"
    claimed = env.st.claim_autonomous(worker_id="w")
    assert claimed["side_task_id"] == other                 # the old task is unaffected & claimable


def test_covering_mandate_authorizes_and_claim_works(env):
    tid = submit(env)["receipt"]["side_task_id"]
    man = owner_mandate(env)
    out = env.st.authorize_by_mandate(tid, mandate_id=man["mandate_id"])
    assert out["status"] == "ok"
    assert env.st.governance_state(env.st.get(tid)) == "authorized"
    env.rows[0]["autonomy_mode"] = "inspect"
    assert env.st.claim_autonomous(worker_id="w")["side_task_id"] == tid


def test_mandate_not_covering_expired_revoked_forged_or_text_only_are_refused(env):
    tid = submit(env)["receipt"]["side_task_id"]
    # not covering
    other = owner_mandate(env, covers=("agent_integration:/x",))
    assert env.st.authorize_by_mandate(tid, mandate_id=other["mandate_id"])["code"] == "MANDATE_INVALID"
    # text-only mandate (the old kind, e.g. 'du har fuld mandat') covers nothing
    textonly = env.sm.grant("du har fuld mandat", scope="time", ttl_seconds=3600)
    assert env.st.authorize_by_mandate(tid, mandate_id=textonly["mandate_id"])["status"] == "error"
    # unknown id
    assert env.st.authorize_by_mandate(tid, mandate_id="man_doesnotexist")["status"] == "error"
    # a model cannot mint covers
    with pytest.raises(ValueError):
        env.sm.grant("x", scope="time", ttl_seconds=60, covers=["side_task.run"])
    # forged: covers edited in the store without going through grant()
    forged = env.sm.grant("f", scope="time", ttl_seconds=3600, owner_role="owner", owner_principal="bjorn",
                          covers=["agent_integration:/x"])
    data = env.sm._load()
    data[forged["mandate_id"]]["covers"] = ["side_task.run"]
    env.sm._save(data)
    ok, why = env.sm.verify_coverage(forged["mandate_id"], "side_task.run")
    assert not ok and "segl" in why
    assert env.st.authorize_by_mandate(tid, mandate_id=forged["mandate_id"])["status"] == "error"
    # granted_by not owner
    data = env.sm._load()
    good = owner_mandate(env)
    data = env.sm._load()
    data[good["mandate_id"]]["granted_by"] = "attacker"
    env.sm._save(data)
    assert not env.sm.verify_coverage(good["mandate_id"], "side_task.run")[0]
    # expired
    short = owner_mandate(env, ttl=60)
    assert env.sm.verify_coverage(short["mandate_id"], "side_task.run")[0]
    assert not env.sm.verify_coverage(short["mandate_id"], "side_task.run", now=short["expires_at"] + 1)[0]
    assert env.rows[0].get("authorization") is None


def test_revocation_after_authorization_blocks_dispatch(env):
    tid = submit(env)["receipt"]["side_task_id"]
    man = owner_mandate(env)
    env.st.authorize_by_mandate(tid, mandate_id=man["mandate_id"])
    env.rows[0]["autonomy_mode"] = "inspect"
    env.sm.revoke(man["mandate_id"], reason="owner revoked")
    assert env.st.claim_autonomous(worker_id="w") is None
    assert env.st.governance_state(env.st.get(tid)) == "awaiting_mandate"
    assert env.st.resolve(tid, decision="activated", lukket_af="jarvis")["code"] == "AWAITING_MANDATE"


def test_forged_authorization_dict_on_task_is_refused(env):
    tid = submit(env)["receipt"]["side_task_id"]
    env.rows[0]["authorization"] = {"kind": "mandate", "mandate_id": "man_fake",
                                    "content_hash": env.st.content_hash("Undersøg X", "Læs og rapportér om X")}
    env.rows[0]["autonomy_mode"] = "inspect"
    assert env.st.claim_autonomous(worker_id="w") is None
    env.rows[0]["authorization"] = {"kind": "owner_accept", "accepted_by": "",
                                    "content_hash": env.st.content_hash("Undersøg X", "Læs og rapportér om X")}
    assert env.st.claim_autonomous(worker_id="w") is None


def test_changed_payload_does_not_inherit_authorization(env):
    tid = submit(env)["receipt"]["side_task_id"]
    man = owner_mandate(env)
    env.st.authorize_by_mandate(tid, mandate_id=man["mandate_id"])
    env.rows[0]["autonomy_mode"] = "inspect"
    env.rows[0]["prompt"] = "Læs og SLET alt"       # payload edited after authorization
    assert env.st.claim_autonomous(worker_id="w") is None
    assert env.st.dispatch_gate(env.rows[0])[1].startswith("payload ændret")


def test_owner_accept_requires_verified_owner_and_works(env):
    tid = submit(env)["receipt"]["side_task_id"]
    assert env.st.authorize_by_owner(tid, accepted_by="bjorn", role="assistant")["code"] == "NOT_OWNER"
    assert env.st.authorize_by_owner(tid, accepted_by="", role="owner")["code"] == "NOT_OWNER"
    assert env.st.authorize_by_owner(tid, accepted_by="bjorn", role="owner")["status"] == "ok"
    env.rows[0]["autonomy_mode"] = "inspect"
    assert env.st.claim_autonomous(worker_id="w") is not None


def test_owner_approved_handover_reuses_intake_task_and_authorizes_it(env):
    out = submit(env)
    pid, ph, tid = out["proposal"]["proposal_id"], out["proposal"]["payload_hash"], out["receipt"]["side_task_id"]
    assert env.nx.hand_over(pid, actor="jarvis")["status"] == "error"     # unapproved: nothing
    assert env.nx.approve_proposal(pid, approver="bjorn", expected_hash=ph)["status"] == "ok"
    res = env.nx.hand_over(pid, actor="jarvis")
    assert res["side_task_id"] == tid and len(env.rows) == 1                 # no duplicate
    assert env.st.get(tid)["authorization"]["kind"] == "owner_accept"


def test_handover_of_edited_payload_does_not_authorize_old_intake_task(env):
    out = submit(env)
    pid, tid = out["proposal"]["proposal_id"], out["receipt"]["side_task_id"]
    m = env.nx.resolve_external(CLAUDE)
    env.nx.edit_proposal(m, pid, prompt="helt anden opgave")
    new_hash = env.nx.read_proposal(m, pid)["proposal"]["payload_hash"]
    env.nx.approve_proposal(pid, approver="bjorn", expected_hash=new_hash)
    res = env.nx.hand_over(pid, actor="jarvis")
    assert res["side_task_id"] != tid                                       # old task not reused
    assert env.st.get(tid).get("authorization") is None


def test_task_status_reports_real_state_not_acceptance(env):
    out = submit(env)
    m = env.nx.resolve_external(CLAUDE)
    st = env.nx.task_status(m, out["proposal"]["proposal_id"])
    assert st["governance_state"] == "awaiting_mandate"


def test_plain_review_or_message_surface_creates_no_task(env):
    # Only submit_proposal feeds intake: reading/listing/status never registers anything.
    out = submit(env)
    n = len(env.rows)
    m = env.nx.resolve_external(CLAUDE)
    env.nx.list_proposals(m)
    env.nx.read_proposal(m, out["proposal"]["proposal_id"])
    assert len(env.rows) == n


def test_gate_report_lists_changed_and_unchanged(env):
    rep = env.gp.gate_report()
    assert rep["changed"] and rep["unchanged"] and "emergency_stop" in rep
