"""The probe-series runner: sequential, honest, and never hiding a failure. Driven against a simulated world with a fake clock."""
from __future__ import annotations

import json

import pytest

from core.services.nexus_events import probe_series as ps


class World:
    """A fake clock plus the stores the runner reads. ``behaviour[cid]`` says what the 'conversation' does after an emission."""

    def __init__(self, behaviour):
        self.t = 1_000_000.0
        self.behaviour = behaviour
        self.rows: dict[str, dict] = {}
        self.messages: dict[str, dict] = {}
        self.emitted: list[str] = []
        self.pending: list[tuple[float, callable]] = []
        self.subscriptions = ["sub_standing"]
        self.go_open = True
        self.sleeps = 0

    # ---- injected callables
    def clock(self):
        return self.t

    def sleep(self, seconds):
        """Advance the clock, letting every scheduled event happen AT its own due time (not all at the end of the jump)."""
        self.sleeps += 1
        target = self.t + seconds
        while True:
            due = sorted((p for p in self.pending if p[0] <= target), key=lambda p: p[0])
            if not due:
                break
            when, action = due[0]
            self.pending.remove((when, action))
            self.t = when
            action()
        self.t = target

    def emit(self, cid):
        assert all(self.rows.get(f"e:{c}", {}).get("state") != "pending" or c == cid for c in self.emitted), "a probe was emitted while one was open"
        self.emitted.append(cid)
        if self.behaviour[cid].get("emit_fails"):
            raise RuntimeError("owner tool unavailable")             # nothing was queued: no outbox row exists
        eid = f"evt_{len(self.emitted)}"
        self.rows[f"e:{cid}"] = {"event_id": eid, "subscription_id": "sub_standing", "state": "pending", "attempts": 0, "created_at": self.t,
                                 "body": json.dumps({"data": {"correlation_id": cid}}), "finished_at": None, "last_status": None}
        plan = self.behaviour[cid]
        dead = bool(plan.get("dead"))

        def settle_delivery(cid=cid, dead=dead):
            self.rows[f"e:{cid}"].update(state="dead" if dead else "delivered", attempts=1, finished_at=self.t, last_status=410 if dead else 200)
        self.pending.append((self.t + 0.8, settle_delivery))
        for n, delay in enumerate(plan.get("replies", ()), start=1):
            self.pending.append((self.t + delay, self._reply(cid, n)))
        return {"status": "queued", "event_id": eid}

    def _reply(self, cid, n):
        def deliver():
            self.messages[f"m{cid}{n}"] = {
                "message_id": f"nxm_{cid}_{n}", "correlation_id": cid, "created_at": self.t, "reply_to": f"probe_{cid}", "thread_id": "thr_x",
                "idempotency_key": f"kvittering-{cid}", "message_type": "answer", "sender_principal": "external:chatgpt", "processing_status": "pending"}
        return deliver

    def observe(self, cid):
        return ps.observe(cid, outbox_rows=lambda: dict(self.rows), messages=lambda: dict(self.messages),
                          inbox_lookup=lambda mid: {"kildetype": "nexus", "verificeret_ejer": "ukendt", "kraever_handling": False, "importance": "normal",
                                                    "status": "aaben"}, can_dispatch=lambda kind: False)

    def run(self, ids, **kw):
        return ps.run_series(correlation_ids=ids, emit_probe=self.emit, observe_probe=self.observe, active_subscriptions=lambda: list(self.subscriptions),
                             go=lambda: self.go_open, sleep=self.sleep, clock=self.clock, poll_s=5.0, **kw)


def test_the_plan_gives_unique_ids_fixed_before_anything_is_sent():
    ids = ps.plan(3, stamp="X")
    assert ids == ["probe-serie-X-1", "probe-serie-X-2", "probe-serie-X-3"] and len(set(ps.plan(3))) == 3


def test_three_answered_probes_are_recorded_one_at_a_time_with_everything_the_acceptance_asks_for():
    ids = ps.plan(3, stamp="A")
    world = World({cid: {"replies": [12 + n]} for n, cid in enumerate(ids)})
    report = world.run(ids)
    assert [p["outcome"] for p in report["probes"]] == ["answered"] * 3 and report["answered"] == 3
    assert report["sequential"] is True and report["subscription_survived"] is True and report["gate"]["result"] == "open"
    first = report["probes"][0]
    assert (first["event_id"], first["subscription_id"], first["delivery"]) == ("evt_1", "sub_standing", {"state": "delivered", "attempts": 1, "http_status": 200, "last_error": ""})
    assert first["receipt_count"] == 1 and first["duplicate_receipts"] is False
    receipt = first["receipts"][0]
    assert (receipt["reply_to"], receipt["idempotency_key"], receipt["sender"], receipt["thread_id"]) == (f"probe_{ids[0]}", f"kvittering-{ids[0]}", "external:chatgpt", "thr_x")
    assert first["inbox_row"] == {"kildetype": "nexus", "verificeret_ejer": "ukendt", "kraever_handling": False, "importance": "normal", "status": "aaben", "can_start_a_run": False}
    assert first["latency_s"]["emitted_to_accepted"] == 0.8 and first["latency_s"]["emitted_to_received"] >= 12
    assert all(p["emitted_at"] is not None and p["accepted_at"] is not None and p["received_at"] is not None for p in report["probes"])


def test_the_next_probe_is_never_emitted_before_the_previous_one_is_answered_or_has_timed_out():
    ids = ps.plan(3, stamp="B")
    world = World({ids[0]: {"replies": [40]}, ids[1]: {"replies": [90]}, ids[2]: {"replies": [5]}})
    report = world.run(ids)                      # World.emit asserts that no earlier probe is still open
    assert report["sequential"] is True
    began = [p["began_at"] for p in report["probes"]]
    resolved = [p["resolved_at"] for p in report["probes"]]
    assert all(resolved[i] <= began[i + 1] for i in range(2)) and began == sorted(began)


def test_a_probe_that_is_never_answered_is_reported_as_a_timeout_not_hidden_and_the_series_goes_on():
    ids = ps.plan(3, stamp="C")
    world = World({ids[0]: {"replies": [10]}, ids[1]: {"replies": []}, ids[2]: {"replies": [10]}})
    report = world.run(ids, timeout_s=60.0)
    assert [p["outcome"] for p in report["probes"]] == ["answered", "timeout", "answered"] and report["answered"] == 2
    lost = report["probes"][1]
    assert lost["receipt_count"] == 0 and lost["received_at"] is None and lost["delivery"]["state"] == "delivered"
    assert lost["resolved_at"] - lost["began_at"] >= 60.0                              # it waited the FULL documented timeout
    assert report["probes"][2]["began_at"] >= lost["resolved_at"]


def test_two_receipts_for_one_probe_are_flagged_as_a_duplicate_never_counted_as_one():
    ids = ps.plan(1, stamp="D")
    report = World({ids[0]: {"replies": [10, 11]}}).run(ids)
    probe = report["probes"][0]
    assert (probe["outcome"], probe["receipt_count"], probe["duplicate_receipts"]) == ("answered", 2, True)
    assert [r["idempotency_key"] for r in probe["receipts"]] == [f"kvittering-{ids[0]}"] * 2


def test_a_dead_delivery_ends_the_probe_at_once_instead_of_waiting_out_the_timeout():
    ids = ps.plan(1, stamp="E")
    world = World({ids[0]: {"dead": True}})
    report = world.run(ids, timeout_s=3600.0)
    assert report["probes"][0]["outcome"] == "delivery_failed" and report["probes"][0]["delivery"]["http_status"] == 410
    assert report["probes"][0]["resolved_at"] - report["probes"][0]["began_at"] < 60


def test_a_failed_emission_is_a_row_in_the_report_and_never_aborts_the_series_or_pretends_it_was_sent():
    ids = ps.plan(2, stamp="F")
    world = World({ids[0]: {"emit_fails": True}, ids[1]: {"replies": [5]}})
    report = world.run(ids, timeout_s=30.0)
    assert report["probes"][0]["emit_result"]["status"] == "emit_failed" and "owner tool unavailable" in report["probes"][0]["emit_result"]["error"]
    assert report["probes"][0]["outcome"] == "timeout" and report["probes"][1]["outcome"] == "answered"


def test_nothing_is_sent_until_a_subscription_exists_and_the_owner_has_opened_the_gate():
    ids = ps.plan(1, stamp="G")
    world = World({ids[0]: {"replies": [5]}})
    world.go_open = False
    report = world.run(ids, wait_for_go_s=60.0)
    assert report["gate"]["result"] == "timeout" and report["probes"] == [] and world.emitted == []
    world2 = World({ids[0]: {"replies": [5]}})
    world2.subscriptions = []
    assert world2.run(ids, wait_for_go_s=60.0)["probes"] == [] and world2.emitted == []


def test_the_runner_never_touches_the_subscription_and_reports_honestly_when_it_did_not_survive():
    ids = ps.plan(2, stamp="H")
    world = World({ids[0]: {"replies": [5]}, ids[1]: {"replies": [5]}})
    original_emit = world.emit

    def emit_and_lose_the_subscription(cid):
        out = original_emit(cid)
        if cid == ids[1]:
            world.subscriptions = []                        # the platform (or the owner) drops it mid-series
        return out
    world.emit = emit_and_lose_the_subscription
    report = world.run(ids)
    assert report["subscription_survived"] is False and report["subscriptions_at_end"] == [] and report["subscriptions_at_start" if False else "gate"]["subscriptions_at_start"] == ["sub_standing"]


@pytest.mark.parametrize("missing", ["no_row", "unreadable_body"])
def test_observe_copes_with_a_missing_or_corrupt_outbox_row(missing):
    rows = {} if missing == "no_row" else {"x": {"body": "{not json", "event_id": "e", "subscription_id": "s", "state": "pending", "attempts": 0, "created_at": 1.0}}
    view = ps.observe("c", outbox_rows=lambda: rows, messages=lambda: {}, inbox_lookup=lambda mid: None, can_dispatch=lambda k: False)
    assert (view["event_id"], view["receipt_count"], view["inbox_row"], view["latency_s"]["emitted_to_received"]) == (None, 0, None, None)
