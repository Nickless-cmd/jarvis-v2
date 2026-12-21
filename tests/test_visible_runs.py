"""Tests for visible_runs post-process flow.

2026-05-22 (Claude): Added after finding that _post_process was guarded
behind `if visible_output_text:` which made empty-output runs skip
text_preview write, memory postprocess, and continuation detection —
the actual root cause of "Jarvis silently completes a run".

This file's tests are structural/contract — full integration tests
of visible_runs sit in test_visible_runs_continuation_detector.py and
other targeted files. The enforcement hook just needs a matching
test_<module>.py to exist for any core/ file we touch.
"""
from __future__ import annotations

import importlib

from core.services import visible_runs


class TestVisibleRunsModuleSurface:
    """Sanity-check: the post-process pipeline functions exist."""

    def test_module_imports(self):
        # Reimport to surface any syntax/import errors quickly
        importlib.reload(visible_runs)
        assert visible_runs is not None

    def test_preview_text_helper_present(self):
        """_preview_text is what writes the visible_run text_preview column."""
        assert hasattr(visible_runs, "_preview_text")

    def test_preview_text_empty_input(self):
        """Helper must handle empty input without raising."""
        assert visible_runs._preview_text("") == ""
        assert visible_runs._preview_text(None) == ""  # type: ignore[arg-type]

    def test_stuck_active_run_auto_clear(self, monkeypatch):
        """Regression-guard for 'No response content returned' loop.

        When a run dies without unregister_visible_run() (process restart
        mid-run, error before finally-block, autonomous run that exits
        uncleanly), the active_run state stays in DB. Every subsequent
        chat then gets routed as a 'midway nudge' which yields nothing
        visible. User sees empty responses until manual cleanup.

        Auto-clear logic: when active_run state is present but its
        controller is NOT in _VISIBLE_RUN_CONTROLLERS, and the run has
        been 'active' for >5 min, clear it on the next start_visible_run.
        """
        from datetime import datetime, timedelta, UTC

        stale_id = "visible-stale-12345"
        # No controller in process memory
        monkeypatch.setattr(visible_runs, "_VISIBLE_RUN_CONTROLLERS", {})

        # Inject a fake 10-minute-old active_run via DB-backed setter
        stale_started = (datetime.now(UTC) - timedelta(minutes=10)).isoformat()
        captured = {}
        def fake_get():
            return captured.get("state", {
                "active": True,
                "run_id": stale_id,
                "session_id": "chat-x",
                "started_at": stale_started,
                "cancelled": False,
            })
        def fake_set(payload):
            captured["state"] = payload or {}
        monkeypatch.setattr(visible_runs, "_get_active_visible_run_state", fake_get)
        monkeypatch.setattr(visible_runs, "_set_active_visible_run", fake_set)

        # Cap downstream side-effects: we only want to verify the clear path
        monkeypatch.setattr(visible_runs, "load_settings", lambda: type("S", (), {
            "primary_model_lane": "primary",
            "visible_model_provider": "deepseek",
            "visible_model_name": "test",
        })())
        monkeypatch.setattr(visible_runs, "_stream_visible_run", lambda run, **_kw: iter([]))

        # Call site of interest — the stale state should be cleared, NOT
        # routed as a midway nudge.
        _ = visible_runs.start_visible_run(
            message="hello",
            session_id="chat-x",
            approval_mode="approve",
            thinking_mode="none",
        )

        assert captured.get("state") == {}, (
            f"Stale active_run should have been auto-cleared, got: {captured.get('state')}"
        )

    def test_hung_active_run_clears_even_with_controller(self, monkeypatch):
        """Extension of the auto-clear: pause-pattern auto-continuation runs
        register their controller in the SAME process that handles incoming
        chat (jarvis-api). The original >5min+no-controller check missed
        them — they'd hang indefinitely while chat-stream returned empty.

        Tier 2: ANY run older than 10 minutes is hung regardless of whether
        the controller is in memory. Real visible runs complete in seconds
        to a couple of minutes.
        """
        from datetime import datetime, timedelta, UTC

        stale_id = "autonomous-hung-67890"
        # Mock controller — has a cancel() method we expect to be called
        cancel_called = {"v": False}
        class FakeController:
            def cancel(self): cancel_called["v"] = True
        controllers = {stale_id: FakeController()}
        monkeypatch.setattr(visible_runs, "_VISIBLE_RUN_CONTROLLERS", controllers)
        monkeypatch.setattr("core.services.run_event_log.is_open", lambda _rid: False)

        # 12-minute-old run that's still "active" with controller in memory
        stale_started = (datetime.now(UTC) - timedelta(minutes=12)).isoformat()
        captured = {}
        def fake_get():
            return captured.get("state", {
                "active": True,
                "run_id": stale_id,
                "session_id": "chat-x",
                "started_at": stale_started,
                "cancelled": False,
            })
        def fake_set(payload):
            captured["state"] = payload or {}
        monkeypatch.setattr(visible_runs, "_get_active_visible_run_state", fake_get)
        monkeypatch.setattr(visible_runs, "_set_active_visible_run", fake_set)
        monkeypatch.setattr(visible_runs, "load_settings", lambda: type("S", (), {
            "primary_model_lane": "primary",
            "visible_model_provider": "deepseek",
            "visible_model_name": "test",
        })())
        monkeypatch.setattr(visible_runs, "_stream_visible_run", lambda run, **_kw: iter([]))

        _ = visible_runs.start_visible_run(
            message="hello",
            session_id="chat-x",
            approval_mode="approve",
            thinking_mode="none",
        )

        assert captured.get("state") == {}, (
            f"Hung active_run (>10min) should clear even with controller; got: {captured.get('state')}"
        )
        assert cancel_called["v"], "Controller should have been cancelled to stop zombie work"

    def test_old_active_run_is_never_cancelled_while_relay_is_open(self, monkeypatch):
        from datetime import datetime, timedelta, UTC

        run_id = "visible-long-running"
        cancel_called = {"v": False}

        class FakeController:
            def cancel(self):
                cancel_called["v"] = True

        monkeypatch.setattr(
            visible_runs, "_VISIBLE_RUN_CONTROLLERS", {run_id: FakeController()},
        )
        monkeypatch.setattr("core.services.run_event_log.is_open", lambda rid: rid == run_id)
        old_started = (datetime.now(UTC) - timedelta(minutes=30)).isoformat()
        state = {
            "active": True,
            "run_id": run_id,
            "session_id": "chat-long",
            "started_at": old_started,
            "cancelled": False,
        }
        monkeypatch.setattr(visible_runs, "_get_active_visible_run_state", lambda: state)
        cleared = []
        monkeypatch.setattr(visible_runs, "_set_active_visible_run", lambda payload: cleared.append(payload))

        result = visible_runs.start_visible_run(
            message="status", session_id="chat-long",
            approval_mode="approve", thinking_mode="none",
        )

        assert result is not None
        assert cleared == []
        assert cancel_called["v"] is False

    def test_levende_run_i_anden_proces_ryddes_ikke(self, monkeypatch):
        """Et LEVENDE run i en ANDEN proces må ikke ryddes som zombie.

        Målt 27/10-2026 i jarvis-api-loggen: 13 gange på 14 dage ryddede
        api-processen slottet for et wakeup-run der kørte i jarvis-runtime,
        og startede dermed et PARALLELT run i samme samtale. Begge tests i
        rydde-grenen (`_VISIBLE_RUN_CONTROLLERS` og `_relay_owns_open_run`)
        er lokale for processen, så de kan ikke se det.

        Beviset er ikke «slottet bestod» alene — det kunne også betyde at
        koden gav op. Beviset er at beskeden blev knyttet til det KØRENDE
        run (push_nudge) i stedet for at føde et nyt.
        """
        from datetime import datetime, timedelta, UTC

        run_id = "autonomous-wakeup-abc123"
        monkeypatch.setattr(visible_runs, "_VISIBLE_RUN_CONTROLLERS", {})
        monkeypatch.setattr(visible_runs, "_relay_owns_open_run", lambda _rid: False)
        # Journalen — den DELTE sandhed — siger runnet lever.
        monkeypatch.setattr(
            "core.services.in_flight_runs.levende_koersler",
            lambda **_kw: [{
                "run_id": run_id,
                "session_id": "chat-wakeup",
                "status": "running",
            }],
        )

        started = (datetime.now(UTC) - timedelta(seconds=20)).isoformat()
        state = {
            "active": True,
            "run_id": run_id,
            "session_id": "chat-wakeup",
            "started_at": started,
            "cancelled": False,
        }
        monkeypatch.setattr(visible_runs, "_get_active_visible_run_state", lambda: state)
        cleared: list = []
        monkeypatch.setattr(
            visible_runs, "_set_active_visible_run", lambda p: cleared.append(p),
        )

        nudges: list = []
        monkeypatch.setattr(
            "core.services.outbound_nudges.push_nudge",
            lambda **kw: nudges.append(kw),
        )
        monkeypatch.setattr(
            "core.runtime.settings.load_settings",
            lambda: type("S", (), {"nudge_system_enabled": True})(),
        )

        visible_runs.start_visible_run(
            message="kør videre", session_id="chat-wakeup",
            approval_mode="approve", thinking_mode="none",
        )

        assert cleared == [], f"Levende run må ikke ryddes, fik: {cleared}"
        assert len(nudges) == 1, f"Beskeden skulle knyttes til runnet, fik: {nudges}"
        assert nudges[0]["parent_message_id"] == run_id

    def test_levende_run_overlever_baade_to_og_ti_minutter(self, monkeypatch):
        """Alderen er målt lokalt og må ikke alene dræbe et levende run.

        Der er TRE rydde-grene i `start_visible_run`: >300 s, >600 s og
        >120 s. Retter man kun den første, flytter hullet sig blot til
        næste tærskel — derfor måles alle tre. Journalen afgør, og et run
        der rører sig er levende uanset hvor længe det har kørt.
        """
        from datetime import datetime, timedelta, UTC

        run_id = "autonomous-wakeup-lang"
        monkeypatch.setattr(visible_runs, "_VISIBLE_RUN_CONTROLLERS", {})
        monkeypatch.setattr(visible_runs, "_relay_owns_open_run", lambda _rid: False)
        monkeypatch.setattr(
            "core.services.in_flight_runs.levende_koersler",
            lambda **_kw: [{
                "run_id": run_id,
                "session_id": "chat-wakeup-lang",
                "status": "running",
            }],
        )

        nudges: list = []
        monkeypatch.setattr(
            "core.services.outbound_nudges.push_nudge",
            lambda **kw: nudges.append(kw),
        )
        monkeypatch.setattr(
            "core.runtime.settings.load_settings",
            lambda: type("S", (), {"nudge_system_enabled": True})(),
        )

        for minutter in (8, 15):
            started = (datetime.now(UTC) - timedelta(minutes=minutter)).isoformat()
            state = {
                "active": True,
                "run_id": run_id,
                "session_id": "chat-wakeup-lang",
                "started_at": started,
                "cancelled": False,
            }
            monkeypatch.setattr(
                visible_runs, "_get_active_visible_run_state", lambda s=state: s,
            )
            cleared: list = []
            monkeypatch.setattr(
                visible_runs, "_set_active_visible_run", lambda p, c=cleared: c.append(p),
            )
            nudges.clear()

            visible_runs.start_visible_run(
                message="status?", session_id="chat-wakeup-lang",
                approval_mode="approve", thinking_mode="none",
            )

            assert cleared == [], (
                f"Et levende run på {minutter} min må ikke ryddes, fik: {cleared}"
            )
            assert len(nudges) == 1, (
                f"Ved {minutter} min skulle beskeden knyttes til runnet, fik: {nudges}"
            )

    def test_doedt_run_ryddes_stadig_naar_journalen_er_tom(self, monkeypatch):
        """Fixet må ikke gøre en ægte zombie udødelig.

        Journalen svarer «ingen» — så er runnet dødt, og den gamle adfærd
        (ryd + start frisk) skal stadig gælde. Uden denne test ville fixet
        kunne læses som «ryd aldrig».
        """
        from datetime import datetime, timedelta, UTC

        monkeypatch.setattr(visible_runs, "_VISIBLE_RUN_CONTROLLERS", {})
        monkeypatch.setattr(visible_runs, "_relay_owns_open_run", lambda _rid: False)
        monkeypatch.setattr(
            "core.services.in_flight_runs.levende_koersler", lambda **_kw: [],
        )

        started = (datetime.now(UTC) - timedelta(minutes=10)).isoformat()
        state = {
            "active": True,
            "run_id": "visible-doed-999",
            "session_id": "chat-doed",
            "started_at": started,
            "cancelled": False,
        }
        monkeypatch.setattr(visible_runs, "_get_active_visible_run_state", lambda: state)
        cleared: list = []
        monkeypatch.setattr(
            visible_runs, "_set_active_visible_run", lambda p: cleared.append(p),
        )
        monkeypatch.setattr(visible_runs, "load_settings", lambda: type("S", (), {
            "primary_model_lane": "primary",
            "visible_model_provider": "deepseek",
            "visible_model_name": "test",
        })())
        monkeypatch.setattr(visible_runs, "_stream_visible_run", lambda run, **_kw: iter([]))

        visible_runs.start_visible_run(
            message="hello", session_id="chat-doed",
            approval_mode="approve", thinking_mode="none",
        )

        assert cleared == [{}], f"Dødt run skal stadig ryddes, fik: {cleared}"

    def test_preview_text_truncates(self):
        """Long input gets truncated to a single bounded line."""
        long_text = "x" * 1000
        out = visible_runs._preview_text(long_text, limit=64)
        assert len(out) <= 64
        # Newlines should be normalised
        assert "\n" not in out


class TestCacheTokenPlumbing:
    """2026-05-22: cost.recorded must include cache_hit/miss tokens.

    Before this fix, DeepSeek's prompt_cache_hit_tokens were parsed by
    cheap_provider_runtime but dropped at VisibleModelResult layer, so
    every cost.recorded event showed 0% cache hit even when DeepSeek
    was serving cached prefixes.
    """

    def test_visible_model_result_has_cache_fields(self):
        from core.services.visible_model import VisibleModelResult
        r = VisibleModelResult(
            text="test",
            input_tokens=100,
            output_tokens=10,
            cost_usd=0.001,
            cache_hit_tokens=80,
            cache_miss_tokens=20,
        )
        assert r.cache_hit_tokens == 80
        assert r.cache_miss_tokens == 20

    def test_visible_model_result_defaults_to_zero(self):
        """Old callers (and providers without cache) should default to 0."""
        from core.services.visible_model import VisibleModelResult
        r = VisibleModelResult(
            text="t", input_tokens=10, output_tokens=2, cost_usd=0.0,
        )
        assert r.cache_hit_tokens == 0
        assert r.cache_miss_tokens == 0


def test_is_visible_run_alive_truthful():
    """is_visible_run_alive er den autoritative liveness-test (Bjørn 2026-06-13,
    robust-streaming): kun runs hvis controller faktisk lever i processen.
    Klienten afstemmer mod denne i stedet for at TRO den arbejder til en
    message_stop-frame lander → et dødt run efterlader ikke UI'et hængende."""
    from core.services import visible_runs as vr

    assert vr.is_visible_run_alive("") is False
    assert vr.is_visible_run_alive("nonexistent-run") is False

    # Indsæt en fake controller → nu "i live"; fjern igen → død.
    vr._VISIBLE_RUN_CONTROLLERS["run-xyz"] = object()  # type: ignore[assignment]
    try:
        assert vr.is_visible_run_alive("run-xyz") is True
    finally:
        vr._VISIBLE_RUN_CONTROLLERS.pop("run-xyz", None)
    assert vr.is_visible_run_alive("run-xyz") is False


def test_is_visible_run_alive_cross_process_heartbeat():
    """Cross-proces: et autonomt run lever i runtime-processen (ikke i api's
    controller-dict). Liveness skal kunne aflæses fra den DELTE DB-heartbeat
    (last_activity_at) — frisk = i live, gammel = dødt (Bjørn 2026-06-13)."""
    from datetime import UTC, datetime, timedelta
    from unittest.mock import patch
    from core.services import visible_runs as vr

    fresh = {"run_id": "auto-1", "session_id": "s1",
             "last_activity_at": datetime.now(UTC).isoformat()}
    stale = {"run_id": "auto-1", "session_id": "s1",
             "last_activity_at": (datetime.now(UTC) - timedelta(seconds=200)).isoformat()}
    cancelled = {"run_id": "auto-1", "session_id": "s1", "cancelled": True,
                 "last_activity_at": datetime.now(UTC).isoformat()}

    with patch.object(vr, "_get_active_visible_run_state", return_value=fresh):
        assert vr.is_visible_run_alive("auto-1") is True
    with patch.object(vr, "_get_active_visible_run_state", return_value=stale):
        assert vr.is_visible_run_alive("auto-1") is False  # heartbeat for gammel
    with patch.object(vr, "_get_active_visible_run_state", return_value=cancelled):
        assert vr.is_visible_run_alive("auto-1") is False
    with patch.object(vr, "_get_active_visible_run_state", return_value=fresh):
        assert vr.is_visible_run_alive("other-run") is False  # andet run_id


class TestTruthGateC4Removal:
    """TruthGate C4 (2026-06-22): de gamle post-done effekt-gates (claim-block,
    fact_gate, diagnosis) er FJERNET fra _post_process — enforcement gøres pre-done
    af TruthGate v2. Detektions-logikken lever videre via central().decide
    (gate_truth-adaptere = ren observabilitet).

    To load-bearing invarianter låses her via kildeinspektion + AST:
    1. _post_process er IKKE længere en generator (alle yields forsvandt med de
       gamle gates) → den køres som normal Thread, ikke drainet. Dét dræber
       CRITICAL-generator-støjen og fjerner generator-i-tråd-fælde-risikoen.
    2. central().decide('truth') (observabilitet) består — det ENESTE post-done
       truth-spor efter C4."""

    def _vr(self):
        from core.services import visible_runs as vr
        return vr

    def _post_process_source(self):
        import inspect
        src = inspect.getsource(self._vr())
        return src[src.index("def _post_process("):]

    def test_post_process_is_not_a_generator(self):
        import ast
        import inspect
        src = inspect.getsource(self._vr())
        tree = ast.parse(src)
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == "_post_process":
                yields = [n for n in ast.walk(node)
                          if isinstance(n, (ast.Yield, ast.YieldFrom))]
                assert yields == [], "C4: _post_process må ikke have yields (generator)"
                return
        raise AssertionError("_post_process ikke fundet")

    def test_old_effect_gates_removed(self):
        body = self._post_process_source()
        # ingen rester af de gamle effekt-gates eller C2-sentinel-stilladset
        assert "_C2GateSkip" not in body
        assert "_tv2_on" not in body
        assert "_fact_gate_enforce" not in body
        assert "diagnosis_gate_enforce" not in body
        assert "detect_fabricated_work_claims" not in body

    def test_observability_decide_preserved(self):
        body = self._post_process_source()
        # central().decide('truth', ...) + det hoistede _executed_tool_names der
        # fodrer den skal bestå — det er nu det eneste post-done truth-spor.
        assert '.decide(' in body and '"truth"' in body
        assert "_executed_tool_names" in body


class TestCommitClusterMigration:
    """Commit-cluster ÆGTE migration (2026-06-22): decision_gate's enforcement ruttes
    GENNEM central().decide → fuld catch+flag+notify+trace i ÉT pas (erstatter det inline
    check_decision_gate-kald, intet dobbelt-run). Arbitragen blev udskilt til
    commit_gate_arbiter (Boy Scout, 2026-07-08) + governed pr. gate (gate_enforcement)."""

    def _arbiter_source(self):
        import inspect
        from core.services import commit_gate_arbiter as cga
        return inspect.getsource(cga)

    def _vr_source(self):
        import inspect
        from core.services import visible_runs as vr
        return inspect.getsource(vr)

    def _executor_source(self):
        # _execute_simple_tool_calls (incl. the soft-warn surfacing) was extracted
        # to simple_tool_executor (Boy Scout, 2026-07-08) — inspect it there.
        import inspect
        from core.services import simple_tool_executor as ste
        return inspect.getsource(ste)

    def test_decision_gate_routed_through_central_decide(self):
        # Arbitragen (nu i commit_gate_arbiter) ruter decision_gate gennem central().decide.
        src = self._arbiter_source()
        assert "from core.services.gate_commit import commit_gate" in src
        assert 'cluster="commit"' in src
        # det gamle inline check_decision_gate-kald er VÆK (kører nu kun inde i commit_gate)
        assert "_decision_allowed, _decision_reason = check_decision_gate" not in src

    def test_call_site_honors_graded_degrees(self):
        # Gaten håndhæver med GRADER (som Truth), ikke binært: arbiteren skal
        # honorere RED (hård blok), YELLOW (blød — kør men advar) og GREEN.
        arb = self._arbiter_source()
        assert "Decision.RED" in arb and "_decision_blocked = True" in arb  # hård
        assert "Decision.YELLOW" in arb and "_decision_soft_warn" in arb     # blød
        # kald-stedet (nu i simple_tool_executor efter Boy Scout-udtrækning) surfacer den
        # bløde advarsel i tool-resultatet (tool KØRER, warn prefixes med ⚠).
        exe = self._executor_source()
        assert "if soft_warn:" in exe and "⚠" in exe


class TestTrackerCascadeFix:
    """Kaskade-bug-fix (2026-06-22): FØR afsluttede hver tracker-blok i
    _track_runtime_candidates med `except: return` → én fejlende tracker forlod HELE
    funktionen og sprang alle downstream-trackers over, usynligt. NU: _track_step_failed()
    logger + central-trace og FORTSÆTTER. Review/Memory/Proactivity fælles fejl-catcher."""

    def _fn_source(self):
        # KUN _track_runtime_candidates' egen krop. Funktionen bor efter Boy Scout-
        # udtrækningen (2026-07-07) i core/services/visible_runs_cognitive.py men
        # re-eksporteres på visible_runs — hent kildekoden via funktions-objektet så
        # testen er robust mod hvilket modul den fysisk bor i.
        import inspect
        from core.services import visible_runs as vr
        return inspect.getsource(vr._track_runtime_candidates)

    def test_no_cascade_return_remains(self):
        body = self._fn_source()
        # ingen 'except: return' (kaskade) tilbage i funktionen
        assert "    except Exception:\n        return" not in body
        # hver except-blok kalder nu fejl-catcheren
        assert body.count("_track_step_failed()") == 61

    def test_step_failed_continues_does_not_raise(self):
        # _track_step_failed må ALDRIG kaste (ellers genindføres kaskaden)
        from core.services import visible_runs as vr
        try:
            raise RuntimeError("simuleret tracker-fejl")
        except Exception:
            vr._track_step_failed()  # skal sluge + logge, ikke re-raise

    def test_early_guard_return_preserved(self):
        # den ene legitime return (session_id-guard) skal bestå
        body = self._fn_source()
        assert "if not run.session_id:\n        return" in body


class TestAutonomousStreamFallback:
    """Task 10: en fejlet AUTONOM (heartbeat) model-stream faldes igennem til
    den GRATIS cheap-lane pool så den autonome loop ikke knækker. Synlige
    (bruger-tilstedeværende) runs rører ALDRIG fallback'en."""

    def _autonomous_run(self):
        return visible_runs.VisibleRun(
            run_id="auto-1",
            lane="autonomous",
            provider="ollama",
            model="qwen3:8b",
            user_message="beat",
            session_id="sess-auto",
            autonomous=True,
        )

    def _visible_run(self):
        return visible_runs.VisibleRun(
            run_id="vis-1",
            lane="primary",
            provider="deepseek",
            model="deepseek-chat",
            user_message="hej",
            session_id="sess-vis",
            autonomous=False,
        )

    def test_autonomous_stream_failure_falls_to_pool(self, monkeypatch):
        """Autonomt run, stream rejser → helper leverer pool-dict (indhold),
        beslutnings-seam returnerer den (status vil blive 'completed')."""
        pool_dict = {"text": "pool-answer", "lane": "cheap", "provider": "groq"}

        def fake_fallback(*, message, primary_call, run_is_autonomous, task_kind):
            # Bevis: seam kalder faktisk helperen med de rigtige args.
            assert run_is_autonomous is True
            assert task_kind == "autonomous"
            assert message == "beat"
            return pool_dict

        monkeypatch.setattr(
            visible_runs, "run_non_visible_with_fallback", fake_fallback,
        )
        run = self._autonomous_run()
        result = visible_runs._maybe_fallback_for_autonomous(
            run, RuntimeError("ollama boom"),
        )
        assert result == pool_dict

    def test_visible_run_never_uses_fallback(self, monkeypatch):
        """Synligt run (autonomous=False): fallback må ALDRIG kaldes, og
        beslutnings-seam returnerer None så exception propagerer som i dag."""
        called = {"hit": False}

        def sentinel_fallback(**_kw):
            called["hit"] = True
            raise AssertionError("fallback må ALDRIG ramme synlige runs")

        monkeypatch.setattr(
            visible_runs, "run_non_visible_with_fallback", sentinel_fallback,
        )
        run = self._visible_run()
        result = visible_runs._maybe_fallback_for_autonomous(
            run, RuntimeError("provider down"),
        )
        assert result is None
        assert called["hit"] is False

    def test_in_session_wakeup_never_falls_to_cheap_lane(self, monkeypatch):
        """Vækning i en samtale med valgt model skal blive på samtalens model —
        ikke falde til cheap-lane-poolen når first-pass fejler.

        Målt 21/12-2026: first-pass fejlede, poolen svarede tomt, og vækningen
        forsvandt i et blink."""
        from core.services import session_model_pin

        monkeypatch.setattr(
            session_model_pin, "choice_for_conversation",
            lambda sid: ("deepseek", "deepseek-v4-flash") if sid == "chat-abc" else None,
        )
        called = {"hit": False}

        def sentinel_fallback(**_kw):
            called["hit"] = True
            raise AssertionError("in-session-vækning må ALDRIG ramme cheap lane")

        monkeypatch.setattr(
            visible_runs, "run_non_visible_with_fallback", sentinel_fallback,
        )
        run = visible_runs.VisibleRun(
            run_id="auto-2",
            lane="primary",
            provider="deepseek",
            model="deepseek-v4-flash",
            user_message="[SELF-WAKEUP FIRED — wakeup_id=wake-x]",
            session_id="chat-abc",
            autonomous=True,
        )
        result = visible_runs._maybe_fallback_for_autonomous(
            run, RuntimeError("first-pass boom"),
        )
        assert result is None
        assert called["hit"] is False

    def test_background_wakeup_without_session_model_still_falls_to_pool(self, monkeypatch):
        """auto-*-silo uden samtale-model bruger fortsat poolen som før."""
        from core.services import session_model_pin

        monkeypatch.setattr(
            session_model_pin, "choice_for_conversation", lambda sid: None,
        )
        pool_dict = {"text": "pool-answer", "lane": "cheap", "provider": "groq"}

        def fake_fallback(*, message, primary_call, run_is_autonomous, task_kind):
            return pool_dict

        monkeypatch.setattr(
            visible_runs, "run_non_visible_with_fallback", fake_fallback,
        )
        run = visible_runs.VisibleRun(
            run_id="auto-3",
            lane="autonomous",
            provider="ollama",
            model="qwen3:8b",
            user_message="beat",
            session_id="auto-heartbeat-20261221",
            autonomous=True,
        )
        assert visible_runs._maybe_fallback_for_autonomous(
            run, RuntimeError("stream failed"),
        ) == pool_dict

    def test_autonomous_flag_off_reraises_returns_none(self, monkeypatch):
        """Flag OFF: helperen re-raiser den fangede exc → seam får None →
        kaldstedet kører sin uændrede fejl-sti (også for autonome runs)."""
        def reraising_fallback(*, message, primary_call, run_is_autonomous, task_kind):
            # Efterligner helperens flag-OFF-gren: kald primary_call som re-raiser.
            return primary_call()

        monkeypatch.setattr(
            visible_runs, "run_non_visible_with_fallback", reraising_fallback,
        )
        run = self._autonomous_run()
        result = visible_runs._maybe_fallback_for_autonomous(
            run, RuntimeError("stream failed"),
        )
        assert result is None

    def test_completion_generator_emits_completed_with_pool_text(self, monkeypatch):
        """_complete_visible_run_from_fallback emitterer pool-teksten som delta
        og et done-event med status 'completed' (ikke 'failed')."""
        # Isolér fra DB/bus-sideeffekter — vi tester kun SSE-outputtet.
        monkeypatch.setattr(
            visible_runs, "_persist_session_assistant_message",
            lambda *a, **k: None,
        )
        monkeypatch.setattr(
            visible_runs, "set_last_visible_run_outcome", lambda *a, **k: None,
        )
        monkeypatch.setattr(
            visible_runs, "_update_visible_execution_trace", lambda *a, **k: None,
        )
        monkeypatch.setattr(
            visible_runs, "_visible_trace_payload", lambda run: {"run_id": run.run_id},
        )
        monkeypatch.setattr(
            visible_runs, "get_visible_run_controller", lambda rid: None,
        )
        monkeypatch.setattr(
            visible_runs.event_bus, "publish", lambda *a, **k: None,
        )

        run = self._autonomous_run()
        fb = {"text": "pool-answer", "lane": "cheap", "provider": "groq"}

        # Sync-generator (samme form som _fail_visible_run), konsumeres med
        # et plain 'for' på kaldstedet.
        chunks = list(visible_runs._complete_visible_run_from_fallback(run, fb))
        blob = "".join(chunks)
        assert "pool-answer" in blob          # pool-indhold nået consumeren
        assert '"status": "completed"' in blob  # terminal = completed, ikke failed
        assert '"status": "failed"' not in blob


def test_loop_logger_lander_faktisk_i_journalen():
    """Løkkens exit-årsag er blevet skrevet for HVER kørsel — og gået i gulvet.

    `logging.getLogger(__name__)` har ingen handler i denne proces; kun
    uvicorn's egen fejl-logger har. Linjen
    «agentic-loop-exit run_id=… reason=… rounds_done=…» er det eneste sted
    systemet siger HVORFOR en tur sluttede, og uden den er enhver cutoff-jagt
    gætteri. Samme fælde er dokumenteret i heartbeat_scheduler.py.
    """
    import core.services.visible_runs as vr

    assert vr.logger.name == "uvicorn.error", (
        "et modulnavn går i gulvet — så tier løkken om hvorfor den stoppede"
    )


def test_vaerktoejs_persist_draeber_ikke_turen():
    """En tur der ikke kan gemme et værktøjssvar må ikke dø af det.

    Målt 11/9-2026: fem ture døde på `append_chat_message` →
    `ValueError("chat session not found")`, 6–17 sekunder inde, alle FØR den
    agentiske løkke. Værktøjet havde allerede kørt — bash havde ændret filer —
    men turen døde før nogen kunne se hvad der skete.

    Kontrakten fandtes allerede: `_append_chat_message_with_retry` dokumenterer
    at permanente fejl propageres «til caller, som fyrer persist_failed-nerven».
    To kaldesteder honorerede den. Dette gjorde ikke.
    """
    import inspect
    import core.services.visible_runs as vr
    src = inspect.getsource(vr._stream_visible_run)
    i = src.index('role="tool"')
    # find try/except omkring kaldet
    foer = src[max(0, i - 700):i]
    efter = src[i:i + 2000]
    assert "try:" in foer, "værktøjs-persist er uvogtet — en DB-fejl dræber turen"
    assert "_observe_persist_failed" in efter, "nerven fyres ikke"


def test_BEGGE_vaerktoejs_persist_kaldesteder_er_vogtet():
    """Klassen, ikke instansen.

    Jeg rettede ét kaldested og skrev at klassen var lukket. Den var ikke: det
    AGENTISKE kaldested stod uvogtet, og en tekstscanning baglæns efter `try:`
    gav mig et forkert svar fordi den ikke så at blokkene allerede var lukket.
    AST afgjorde det.

    Testen spørger derfor skemaet, ikke teksten — så en ny `role="tool"`-
    skrivning et tredje sted ikke kan smutte forbi."""
    import ast
    src = open("core/services/visible_runs.py", encoding="utf-8").read()
    træ = ast.parse(src)

    maal = [i + 1 for i, l in enumerate(src.splitlines()) if 'role="tool"' in l]
    assert len(maal) >= 2, f"forventede mindst to tool-skrivninger, fandt {maal}"

    for linje in maal:
        omsluttende = {
            n.lineno for n in ast.walk(træ) if isinstance(n, ast.Try)
            for krop in n.body
            if getattr(krop, "lineno", 0) <= linje <= getattr(krop, "end_lineno", 0)
        }
        # 1542 er funktionsniveauets try — den ENDER i `_fail_visible_run`.
        assert omsluttende - {1542}, (
            f"tool-skrivning på linje {linje} er kun vogtet af funktionsniveauet "
            f"— en persist-fejl dér dræber hele turen"
        )


def test_retry_wrapperen_kan_baere_et_vaerktoejssvar():
    """Før tog den kun `session_id/role/content/reasoning/content_json`, så den
    kunne ikke bruges til et værktøjssvar. Assistentens svar var beskyttet to
    gange; værktøjsresultaterne — det eneste bevis på hvad turen GJORDE — nul."""
    import inspect
    from core.services.visible_runs_outcomes import _append_chat_message_with_retry
    p = inspect.signature(_append_chat_message_with_retry).parameters
    for felt in ("tool_name", "tool_arguments", "full_content"):
        assert felt in p, f"retry-wrapperen kan ikke bære {felt}"
