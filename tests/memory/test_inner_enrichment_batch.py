"""Slice B tests — same-template micro-batching of inner_enrichment calls.

Covers:
  - batch prompt: numbered sections, JSON-array format override
  - parse: valid array, code fences, missing/duplicate/extra ids, garbage
  - flush at max items -> one batch call, per-item results
  - per-item fallback to single call on missing id / parse failure
  - kind isolation: different kinds never share a batch
  - shadow mode: single call authoritative, batch only measures agreement
  - off mode (default): plain single call, no queueing
  - single item in window: plain single call, no batch overhead
  - output-token budget scales with batch size
  - partition isolation: declared partitions never share a batch;
    no declared partition -> fail-closed single call, never queued
"""
from __future__ import annotations

import json
import threading
import time
from unittest import mock

import core.memory.inner_llm_enrichment as ile


def _reset_batch_state():
    with ile._BATCH_LOCK:
        for timer in ile._BATCH_TIMERS.values():
            timer.cancel()
        ile._BATCH_TIMERS.clear()
        ile._BATCH_QUEUES.clear()


class TestBatchPromptAndParse:
    def test_prompt_has_structured_items_and_format_override(self):
        system, user = ile._build_batch_prompt("SYS", ["first", "second"])
        assert system.startswith("SYS")
        assert "FORMAT OVERRIDE" in system
        # Structured JSON items (F10): no forgeable text markers.
        assert json.loads(user) == [
            {"id": 1, "text": "first"},
            {"id": 2, "text": "second"},
        ]

    def test_parse_valid_array(self):
        text = json.dumps([{"id": 1, "text": "a"}, {"id": 2, "text": "b"}])
        assert ile._parse_batch_response(text, 2) == {1: "a", 2: "b"}

    def test_parse_code_fenced_array(self):
        text = '```json\n[{"id": 1, "text": "a"}]\n```'
        assert ile._parse_batch_response(text, 1) == {1: "a"}

    def test_parse_missing_id_falls_back_per_item(self):
        text = json.dumps([{"id": 1, "text": "a"}])
        assert ile._parse_batch_response(text, 2) == {1: "a"}

    def test_parse_unknown_id_rejects_whole_response(self):
        # F07: unknown id = structurally ambiguous, nothing is accepted.
        text = json.dumps([{"id": 1, "text": "a"}, {"id": 9, "text": "x"}])
        assert ile._parse_batch_response(text, 2) == {}

    def test_parse_duplicate_id_is_invalid(self):
        text = json.dumps(
            [{"id": 1, "text": "a"}, {"id": 1, "text": "b"}, {"id": 2, "text": "c"}]
        )
        assert ile._parse_batch_response(text, 2) == {2: "c"}

    def test_parse_empty_or_nonstring_text_is_invalid(self):
        text = json.dumps([{"id": 1, "text": "  "}, {"id": 2, "text": 3}])
        assert ile._parse_batch_response(text, 2) == {}

    def test_parse_garbage_returns_empty(self):
        assert ile._parse_batch_response("no json here", 2) == {}
        assert ile._parse_batch_response(None, 2) == {}
        assert ile._parse_batch_response('{"id": 1}', 1) == {}


class TestBatchFlush:
    def setup_method(self):
        _reset_batch_state()

    def teardown_method(self):
        _reset_batch_state()

    def _run_concurrent(self, calls):
        """Run _enrich_call per (kind, system, user[, partition]) thread."""
        results: dict[int, str | None] = {}

        def worker(index, kind, system, user, partition="test-partition"):
            results[index] = ile._enrich_call(
                kind, system, user, partition=partition
            )

        threads = [
            threading.Thread(target=worker, args=(i, *call))
            for i, call in enumerate(calls)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=10)
        assert all(not thread.is_alive() for thread in threads)
        return results

    def test_flush_at_max_items_makes_one_batch_call(self):
        calls = []

        def fake_call(system, user, *, max_output_tokens=None, **_kw):
            calls.append((system, user, max_output_tokens))
            return json.dumps(
                [{"id": i, "text": f"note-{i}"} for i in range(1, 6)]
            )

        with mock.patch.object(ile, "_batch_mode", return_value="on"), \
             mock.patch.object(ile, "_call_cheap_llm", side_effect=fake_call), \
             mock.patch.object(ile, "_observe_batch"):
            results = self._run_concurrent(
                [("inner_note", "SYS", f"user-{i}") for i in range(5)]
            )

        assert len(calls) == 1                      # five items, one call
        assert calls[0][2] == ile._MAX_OUTPUT_TOKENS * 5
        assert sorted(results.values()) == [f"note-{i}" for i in range(1, 6)]

    def test_missing_id_falls_back_per_item(self):
        def fake_call(system, user, *, max_output_tokens=None, **_kw):
            if "FORMAT OVERRIDE" in system:
                return json.dumps([{"id": 1, "text": "batched"}])
            return "single-fallback"

        with mock.patch.object(ile, "_batch_mode", return_value="on"), \
             mock.patch.object(ile, "_call_cheap_llm", side_effect=fake_call), \
             mock.patch.object(ile, "_observe_batch"), \
             mock.patch.object(ile, "_BATCH_WINDOW_SECONDS", 0.2):
            results = self._run_concurrent(
                [("inner_note", "SYS", "a"), ("inner_note", "SYS", "b")]
            )

        assert sorted(results.values()) == ["batched", "single-fallback"]

    def test_parse_failure_falls_back_for_all_items(self):
        def fake_call(system, user, *, max_output_tokens=None, **_kw):
            if "FORMAT OVERRIDE" in system:
                return "not json at all"
            return f"single:{user}"

        with mock.patch.object(ile, "_batch_mode", return_value="on"), \
             mock.patch.object(ile, "_call_cheap_llm", side_effect=fake_call), \
             mock.patch.object(ile, "_observe_batch"), \
             mock.patch.object(ile, "_BATCH_WINDOW_SECONDS", 0.2):
            results = self._run_concurrent(
                [("growth_note", "SYS", "a"), ("growth_note", "SYS", "b")]
            )

        assert sorted(results.values()) == ["single:a", "single:b"]

    def test_kinds_never_share_a_batch(self):
        batch_systems = []

        def fake_call(system, user, *, max_output_tokens=None, **_kw):
            if "FORMAT OVERRIDE" in system:
                batch_systems.append(system)
                return json.dumps([{"id": 1, "text": "x"}, {"id": 2, "text": "y"}])
            return "single"

        with mock.patch.object(ile, "_batch_mode", return_value="on"), \
             mock.patch.object(ile, "_call_cheap_llm", side_effect=fake_call), \
             mock.patch.object(ile, "_observe_batch"), \
             mock.patch.object(ile, "_BATCH_WINDOW_SECONDS", 0.2):
            results = self._run_concurrent(
                [
                    ("inner_note", "SYS-A", "a"),
                    ("inner_note", "SYS-A", "b"),
                    ("inner_voice", "SYS-B", "c"),
                ]
            )

        # inner_note pair batched once; lone inner_voice = plain single call.
        assert len(batch_systems) == 1
        assert batch_systems[0].startswith("SYS-A")
        assert "single" in results.values()

    def test_single_item_in_window_is_plain_single_call(self):
        calls = []

        def fake_call(system, user, *, max_output_tokens=None, **_kw):
            calls.append(system)
            return "only"

        with mock.patch.object(ile, "_batch_mode", return_value="on"), \
             mock.patch.object(ile, "_call_cheap_llm", side_effect=fake_call), \
             mock.patch.object(ile, "_BATCH_WINDOW_SECONDS", 0.2):
            result = ile._enrich_call(
                "inner_note", "SYS", "a", partition="test-partition"
            )

        assert result == "only"
        assert calls == ["SYS"]                     # no FORMAT OVERRIDE

    def test_off_mode_is_plain_single_call(self):
        with mock.patch.object(ile, "_batch_mode", return_value="off"), \
             mock.patch.object(
                 ile, "_call_cheap_llm", return_value="single"
             ) as fake:
            assert ile._enrich_call(
                "inner_note", "SYS", "a", partition="test-partition"
            ) == "single"
        fake.assert_called_once_with("SYS", "a", cache_scope="test-partition")
        assert ile._BATCH_QUEUES == {}

    def test_shadow_mode_single_call_is_authoritative(self):
        observed = {}

        def fake_call(system, user, *, max_output_tokens=None, **_kw):
            if "FORMAT OVERRIDE" in system:
                return json.dumps(
                    [
                        {"id": 1, "text": "a quiet steady reflection today"},
                        {"id": 2, "text": "a quiet steady reflection today"},
                    ]
                )
            return "a quiet steady reflection today"

        def fake_observe(*, mode, items, fallbacks, agreed, rejected=0):
            observed.update(
                mode=mode, items=items, fallbacks=fallbacks, agreed=agreed,
                rejected=rejected,
            )

        with mock.patch.object(ile, "_batch_mode", return_value="shadow"), \
             mock.patch.object(ile, "_call_cheap_llm", side_effect=fake_call), \
             mock.patch.object(ile, "_observe_batch", side_effect=fake_observe), \
             mock.patch.object(ile, "_BATCH_WINDOW_SECONDS", 0.2):
            r1 = ile._enrich_call(
                "inner_note", "SYS", "a", partition="test-partition"
            )
            r2 = ile._enrich_call(
                "inner_note", "SYS", "b", partition="test-partition"
            )
            deadline = time.time() + 5
            while not observed and time.time() < deadline:
                time.sleep(0.05)

        assert r1 == r2 == "a quiet steady reflection today"
        assert observed == {
            "mode": "shadow", "items": 2, "fallbacks": 0, "agreed": 2,
            "rejected": 0,
        }


class TestBatchPartition:
    """GPT-reviewkrav (PR #33): partitioner blandes aldrig, og uden
    erklæret partition batches der slet ikke (fail-closed)."""

    def setup_method(self):
        _reset_batch_state()

    def teardown_method(self):
        _reset_batch_state()

    def _run_concurrent(self, calls):
        results: dict[int, str | None] = {}

        def worker(index, kind, system, user, partition):
            results[index] = ile._enrich_call(
                kind, system, user, partition=partition
            )

        threads = [
            threading.Thread(target=worker, args=(i, *call))
            for i, call in enumerate(calls)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=10)
        assert all(not thread.is_alive() for thread in threads)
        return results

    def test_partitions_never_share_a_batch(self):
        batch_users = []

        def fake_call(system, user, *, max_output_tokens=None, **_kw):
            if "FORMAT OVERRIDE" in system:
                batch_users.append(user)
                return json.dumps(
                    [{"id": 1, "text": "x"}, {"id": 2, "text": "y"}]
                )
            return "single"

        with mock.patch.object(ile, "_batch_mode", return_value="on"), \
             mock.patch.object(ile, "_call_cheap_llm", side_effect=fake_call), \
             mock.patch.object(ile, "_observe_batch"), \
             mock.patch.object(ile, "_BATCH_WINDOW_SECONDS", 0.2):
            # Samme kind og system-prompt, to erklærede partitioner.
            self._run_concurrent(
                [
                    ("inner_note", "SYS", "alpha-1", "partition-a"),
                    ("inner_note", "SYS", "alpha-2", "partition-a"),
                    ("inner_note", "SYS", "beta-1", "partition-b"),
                    ("inner_note", "SYS", "beta-2", "partition-b"),
                ]
            )

        # To batch-kald, og intet kald indeholder begge partitioners items.
        assert len(batch_users) == 2
        for user in batch_users:
            assert ("alpha" in user) != ("beta" in user)

    def test_no_partition_is_fail_closed_single_call(self):
        with mock.patch.object(ile, "_batch_mode", return_value="on"), \
             mock.patch.object(
                 ile, "_call_cheap_llm", return_value="single"
             ) as fake:
            assert ile._enrich_call("inner_note", "SYS", "a") == "single"
            assert ile._enrich_call(
                "inner_note", "SYS", "b", partition=None
            ) == "single"
        assert fake.call_count == 2
        for call in fake.call_args_list:
            assert "FORMAT OVERRIDE" not in call.args[0]
        assert ile._BATCH_QUEUES == {}

    def test_blank_partition_is_not_declared(self):
        with mock.patch.object(ile, "_batch_mode", return_value="shadow"), \
             mock.patch.object(
                 ile, "_call_cheap_llm", return_value="single"
             ) as fake:
            assert ile._enrich_call(
                "inner_note", "SYS", "a", partition="   "
            ) == "single"
        fake.assert_called_once_with("SYS", "a", cache_scope="undeclared")
        assert ile._BATCH_QUEUES == {}

    def test_undeclared_item_never_joins_declared_queue(self):
        batch_users = []

        def fake_call(system, user, *, max_output_tokens=None, **_kw):
            if "FORMAT OVERRIDE" in system:
                batch_users.append(user)
                return json.dumps(
                    [{"id": 1, "text": "x"}, {"id": 2, "text": "y"}]
                )
            return "single"

        with mock.patch.object(ile, "_batch_mode", return_value="on"), \
             mock.patch.object(ile, "_call_cheap_llm", side_effect=fake_call), \
             mock.patch.object(ile, "_observe_batch"), \
             mock.patch.object(ile, "_BATCH_WINDOW_SECONDS", 0.2):
            results = self._run_concurrent(
                [
                    ("inner_note", "SYS", "declared-1", "partition-a"),
                    ("inner_note", "SYS", "declared-2", "partition-a"),
                    ("inner_note", "SYS", "undeclared", None),
                ]
            )

        assert len(batch_users) == 1
        assert "undeclared" not in batch_users[0]
        assert "single" in results.values()


class TestHardening20261215:
    """GPT adversarial review F02-F15: deterministic races + integrity."""

    def setup_method(self):
        _reset_batch_state()

    def teardown_method(self):
        _reset_batch_state()

    # F03: valid+empty duplicate is ambiguous in either order.
    def test_parse_duplicate_valid_then_empty_rejected(self):
        text = json.dumps([{"id": 1, "text": "a"}, {"id": 1, "text": ""}])
        assert ile._parse_batch_response(text, 1) == {}

    def test_parse_duplicate_empty_then_valid_rejected(self):
        text = json.dumps([{"id": 1, "text": ""}, {"id": 1, "text": "a"}])
        assert ile._parse_batch_response(text, 1) == {}

    # F07: strict parser.
    def test_parse_extraneous_text_rejected(self):
        assert ile._parse_batch_response(
            'Here you go: [{"id": 1, "text": "a"}]', 1
        ) == {}

    def test_parse_duplicate_json_keys_rejected(self):
        assert ile._parse_batch_response(
            '[{"id": 1, "id": 1, "text": "a"}]', 1
        ) == {}

    def test_parse_bool_and_string_ids_rejected(self):
        assert ile._parse_batch_response(
            json.dumps([{"id": True, "text": "a"}]), 1
        ) == {}
        assert ile._parse_batch_response(
            json.dumps([{"id": "1", "text": "a"}]), 1
        ) == {}

    # F02: six concurrent items seal 5+1, never a batch of six.
    def test_six_items_never_exceed_batch_cap(self):
        batch_sizes = []

        def fake_call(system, user, *, max_output_tokens=None, **_kw):
            if "FORMAT OVERRIDE" in system:
                items = json.loads(user)
                batch_sizes.append(len(items))
                return json.dumps(
                    [{"id": i["id"], "text": f"n{i['id']}"} for i in items]
                )
            return "single"

        results = {}

        def worker(index):
            results[index] = ile._enrich_call(
                "inner_note", "SYS", f"user-{index}",
                partition="test-partition",
            )

        with mock.patch.object(ile, "_batch_mode", return_value="on"), \
             mock.patch.object(ile, "_call_cheap_llm", side_effect=fake_call), \
             mock.patch.object(ile, "_observe_batch"), \
             mock.patch.object(ile, "_BATCH_WINDOW_SECONDS", 0.2):
            threads = [threading.Thread(target=worker, args=(i,))
                       for i in range(6)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=10)

        assert batch_sizes and max(batch_sizes) <= 5
        assert len(results) == 6 and all(results.values())

    # F04: a stale timer callback cannot flush a newer generation.
    def test_stale_flush_generation_is_noop(self):
        batcher = ile._BATCHER
        item = batcher._new_item(
            "p", "inner_note", "SYS", "u", "on",
            time.monotonic() + 60,
        )
        with mock.patch.object(ile, "_BATCH_WINDOW_SECONDS", 60):
            assert batcher._enqueue(item)
        key = ("p", "inner_note", "SYS", "on")
        generation = batcher.queues[key]["generation"]
        batcher._flush(key, generation + 999)  # stale callback
        assert key in batcher.queues  # untouched

    # F06: kind-invalid batch text falls back to a single call.
    def test_growth_format_invalid_batch_item_falls_back(self):
        def fake_call(system, user, *, max_output_tokens=None, **_kw):
            if "FORMAT OVERRIDE" in system:
                return json.dumps([
                    {"id": 1, "text": "no pipe separator here"},
                    {"id": 2, "text": "lesson | helpful"},
                ])
            return "single lesson | single helpful"

        results = {}

        def worker(index, user):
            results[index] = ile._enrich_call(
                "growth_note", "SYS", user, partition="test-partition"
            )

        with mock.patch.object(ile, "_batch_mode", return_value="on"), \
             mock.patch.object(ile, "_call_cheap_llm", side_effect=fake_call), \
             mock.patch.object(ile, "_observe_batch"), \
             mock.patch.object(ile, "_BATCH_WINDOW_SECONDS", 0.2):
            threads = [threading.Thread(target=worker, args=(i, u))
                       for i, u in enumerate(["a", "b"])]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=10)

        assert sorted(results.values()) == [
            "lesson | helpful", "single lesson | single helpful",
        ]

    # F14: OFF before dispatch stops batch dispatch; items drain singly.
    def test_off_before_dispatch_drains_as_singles(self):
        modes = iter(["on", "on", "off", "off", "off"])
        calls = []

        def fake_call(system, user, *, max_output_tokens=None, **_kw):
            calls.append(system)
            return "single"

        results = {}

        def worker(index, user):
            results[index] = ile._enrich_call(
                "inner_note", "SYS", user, partition="test-partition"
            )

        with mock.patch.object(
                 ile, "_batch_mode", side_effect=lambda: next(modes, "off")
             ), \
             mock.patch.object(ile, "_call_cheap_llm", side_effect=fake_call), \
             mock.patch.object(ile, "_observe_batch"), \
             mock.patch.object(ile, "_BATCH_WINDOW_SECONDS", 0.2):
            threads = [threading.Thread(target=worker, args=(i, u))
                       for i, u in enumerate(["a", "b"])]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=10)

        assert all("FORMAT OVERRIDE" not in c for c in calls)
        assert sorted(results.values()) == ["single", "single"]

    # F09: cache key is bound to scope and output budget.
    def test_cache_key_scoped(self):
        base = ile._response_cache_key("S", "U", cache_scope="a")
        assert base != ile._response_cache_key("S", "U", cache_scope="b")
        assert base != ile._response_cache_key(
            "S", "U", cache_scope="a", max_output_tokens=1500
        )

    # F13: pending capacity bound declines queueing.
    def test_pending_capacity_bound(self):
        batcher = ile._BATCHER
        with mock.patch.object(batcher, "max_pending_global", 0):
            item = batcher._new_item(
                "p", "inner_note", "SYS", "u", "on",
                time.monotonic() + 60,
            )
            assert batcher._enqueue(item) is False

    # Codex P2 (PR #35): OFF during a slow fallback for an earlier item
    # must revoke batch acceptance for later items (F14 recheck per item).
    def test_off_during_slow_fallback_revokes_later_acceptance(self):
        from core.memory.inner_enrichment_batch import InnerEnrichmentBatcher

        mode = {"value": "on"}
        observed = {}

        def fake_call(system, user, **_kw):
            if "FORMAT OVERRIDE" in system:
                # Only ID 2 present: item 1 needs a single-call fallback.
                return json.dumps([{"id": 2, "text": "batched-b"}])
            # Slow fallback for item 1; batching is switched OFF meanwhile.
            mode["value"] = "off"
            return f"single-{user}"

        batcher = InnerEnrichmentBatcher(
            call_llm=fake_call,
            sanitize_for_kind=lambda kind, text: text or "",
            mode_fn=lambda: mode["value"],
            observe=lambda **kw: observed.update(kw),
            window_seconds=lambda: 60,
        )
        items = []
        for user in ("a", "b"):
            item = batcher._new_item(
                "p", "inner_note", "SYS", user, "on",
                time.monotonic() + 60,
            )
            item["state"] = "sealed"
            items.append(item)

        batcher._run_batch_bounded(
            "p", "inner_note", "SYS", "on", items
        )

        # Item 2's batch result must NOT become authoritative after OFF;
        # it drains as a single call instead.
        assert items[0]["result"] == "single-a"
        assert items[1]["result"] == "single-b"
        assert observed["fallbacks"] == 2
        assert observed["rejected"] == 0

    # Codex P2 (PR #35): results discarded at the deadline are rejected
    # outcomes, never reported as batch successes (F15 telemetry).
    def test_discarded_late_results_counted_as_rejected(self):
        from core.memory.inner_enrichment_batch import InnerEnrichmentBatcher

        observed = {}
        items = []

        def fake_call(system, user, **_kw):
            # Callers hit their deadlines while the batch is in flight.
            for item in items:
                item["deadline"] = time.monotonic() - 1
            return json.dumps([
                {"id": 1, "text": "late-a"},
                {"id": 2, "text": "late-b"},
            ])

        batcher = InnerEnrichmentBatcher(
            call_llm=fake_call,
            sanitize_for_kind=lambda kind, text: text or "",
            mode_fn=lambda: "on",
            observe=lambda **kw: observed.update(kw),
            window_seconds=lambda: 60,
        )
        for user in ("a", "b"):
            item = batcher._new_item(
                "p", "inner_note", "SYS", user, "on",
                time.monotonic() + 60,
            )
            item["state"] = "sealed"
            items.append(item)

        batcher._run_batch_bounded(
            "p", "inner_note", "SYS", "on", items
        )

        assert [item["result"] for item in items] == [None, None]
        assert observed == {
            "mode": "on", "items": 2, "fallbacks": 0, "agreed": 0,
            "rejected": 2,
        }
        # The observation value excludes rejected outcomes: 0 successes.
        assert (
            observed["items"] - observed["fallbacks"] - observed["rejected"]
            == 0
        )
