"""Kognitive trackers pr. synlig tur — hvilke der stadig kører (blok B, 4/9).

De gamle ordmønster-detektorer er slukket: målt over 30 dage skrev de 1.756
forkastede USER.md-kandidater mod 9 anvendte, og 19.145 forkastede MEMORY.md-
kandidater med Bjørns egen besked ordret som titel.
"""
from __future__ import annotations

import types

import core.services.visible_runs_cognitive as VRC


def _run():
    return types.SimpleNamespace(
        run_id="run-1", session_id="s-1", user_message="ryd stale markers")


def test_detectors_are_off_unless_explicitly_re_enabled(monkeypatch):
    assert VRC._legacy_regex_detectors_enabled() is False
    monkeypatch.setattr(
        "core.runtime.settings.load_settings",
        lambda: types.SimpleNamespace(legacy_regex_learning_detectors_enabled=True))
    assert VRC._legacy_regex_detectors_enabled() is True


def test_settings_lookup_failure_leaves_them_off(monkeypatch):
    def _boom():
        raise RuntimeError("config nede")
    monkeypatch.setattr("core.runtime.settings.load_settings", _boom)
    assert VRC._legacy_regex_detectors_enabled() is False


def test_disabled_detectors_are_never_called(monkeypatch):
    """Den dyre del er ikke gaten — det er de tre trackers bag den."""
    called: list[str] = []
    for name in (
        "track_runtime_user_understanding_signals_for_visible_turn",
        "track_runtime_user_md_update_proposals_for_visible_turn",
        "track_runtime_memory_md_update_proposals_for_visible_turn",
        "track_runtime_contract_candidates_from_memory_md_update_proposals_for_visible_turn",
        "track_runtime_contract_candidates_from_user_md_update_proposals_for_visible_turn",
    ):
        monkeypatch.setattr(VRC._vr, name,
                            lambda _n=name, **_kw: called.append(_n), raising=False)
    monkeypatch.setattr(VRC, "_legacy_regex_detectors_enabled", lambda: False)
    # Alle øvrige trackers stubbes til no-op via den fælles fejl-catcher.
    monkeypatch.setattr(VRC, "_track_step_failed", lambda: None)
    VRC._track_runtime_candidates(_run(), "et svar")
    assert called == []


def test_enabled_detectors_still_run(monkeypatch):
    called: list[str] = []
    for name in (
        "track_runtime_user_understanding_signals_for_visible_turn",
        "track_runtime_user_md_update_proposals_for_visible_turn",
    ):
        monkeypatch.setattr(VRC._vr, name,
                            lambda _n=name, **_kw: called.append(_n), raising=False)
    monkeypatch.setattr(VRC, "_legacy_regex_detectors_enabled", lambda: True)
    monkeypatch.setattr(VRC, "_track_step_failed", lambda: None)
    VRC._track_runtime_candidates(_run(), "et svar")
    assert "track_runtime_user_understanding_signals_for_visible_turn" in called
    assert "track_runtime_user_md_update_proposals_for_visible_turn" in called


def test_heartbeat_contract_writes_honours_the_same_kill_switch():
    """Kill-switchen skal daekke BEGGE kaldeveje. Maalt efter deploy 4/9:
    heartbeat skrev 1.511 forkastede MEMORY.md-kandidater paa fem minutter
    bag ryggen af den slukkede synlige sti."""
    import inspect
    from core.services import heartbeat_runtime
    src = inspect.getsource(heartbeat_runtime)
    marker = 'if action_type == "process_contract_writes":'
    block = src[src.index(marker): src.index(marker) + 3000]
    assert "_legacy_regex_detectors_enabled()" in block
    for name in (
        "track_runtime_user_md_update_proposals_for_visible_turn(",
        "track_runtime_memory_md_update_proposals_for_visible_turn(",
        "track_runtime_contract_candidates_from_user_md_update_proposals_for_visible_turn(",
        "track_runtime_contract_candidates_from_memory_md_update_proposals_for_visible_turn(",
    ):
        call = block.index(name, block.index("_legacy_regex_detectors_enabled()"))
        assert call > 0, f"{name} skal ligge bag gaten"
    # Selfhood-forslag (blok D) og auto-apply maa IKKE vaere slukket.
    guard_end = block.index("selfhood_proposals = ")
    assert "auto_apply_safe_user_md_candidates()" in block[guard_end:]


def test_async_cognitive_update_preserves_session_for_cadence(monkeypatch):
    import threading

    from core.services import visible_runs

    captured: dict[str, object] = {}

    class _InlineThread:
        def __init__(self, *, target, **_kwargs):
            self._target = target

        def start(self):
            self._target()

    monkeypatch.setattr(threading, "Thread", _InlineThread)
    monkeypatch.setattr(
        visible_runs,
        "_run_visible_cadence_updates",
        lambda **values: captured.update(values),
        raising=False,
    )

    visible_runs._update_cognitive_systems_async(
        run_id="run-1",
        session_id="session-real",
        model="visible-model",
        user_message="Inspect the model runtime",
        assistant_response="Inspected.",
        outcome_status="completed",
    )

    assert captured["session_id"] == "session-real"


def test_cognitive_kaeden_koerer_kun_en_gang_pr_run(monkeypatch):
    """Et run maa ikke betale for den tunge cognitive-kaede to gange.

    ``set_last_visible_run_outcome`` kaldes fra ni terminale stier, og et
    autonomt run kan ramme mere end én. Maalt 7/12-2026 i ``costs``: 1639
    personality_vector-kald fordelt paa kun 13 run-id'er — op til fire kald pr.
    run med sekunders mellemrum, $8,01 paa en uge. Signalet er per-run, saa
    den anden koersel er ren spild.
    """
    import threading

    from core.services import visible_runs

    kald: list[dict] = []

    class _InlineThread:
        def __init__(self, *, target, **_kwargs):
            self._target = target

        def start(self):
            self._target()

    monkeypatch.setattr(threading, "Thread", _InlineThread)
    monkeypatch.setattr(
        visible_runs,
        "_run_visible_cadence_updates",
        lambda **values: kald.append(values),
        raising=False,
    )
    monkeypatch.setattr(visible_runs, "_COGNITIVE_SEEN", {}, raising=False)

    def _kald(run_id: str) -> None:
        visible_runs._update_cognitive_systems_async(
            run_id=run_id,
            session_id="session-real",
            model="visible-model",
            user_message="Inspect the model runtime",
            assistant_response="Inspected.",
            outcome_status="completed",
        )

    _kald("run-samme")
    _kald("run-samme")
    _kald("run-samme")
    assert len(kald) == 1, f"kaeden koerte {len(kald)} gange for samme run"

    # Et ANDET run skal stadig behandles — vagten maa ikke blive en bremse.
    _kald("run-andet")
    assert len(kald) == 2, "et nyt run blev fejlagtigt sprunget over"


def test_post_run_kaeden_koerer_kun_en_gang_pr_run(isolated_runtime, monkeypatch):
    """HELE post-run-kaeden — ogsaa de private lag — kun én gang pr. run.

    ``set_last_visible_run_outcome`` kaldes fra ni terminale stier, og hvert
    kald starter sin egen daemon-traad. Foer vagten koerte
    ``write_private_terminal_layers`` ubeskyttet hver gang, mens kun
    cognitive-delen blev fanget. Maalt 7/12-2026: op til fire kald pr. run,
    478 ``daemon``-raekker bogfoert dobbelt.
    """
    from core.services import visible_runs_outcomes as vro

    private: list[str] = []
    kognitiv: list[str] = []

    class _Run:
        run_id = "run-post-run-samme"
        session_id = "session-real"
        provider = "deepseek"
        model = "deepseek-v4-flash"
        lane = "primary"
        user_id = "1246415163603816499"
        tool_scope = ""

    monkeypatch.setattr(vro, "_POST_RUN_SEEN", {}, raising=False)
    monkeypatch.setattr(vro._vr, "get_visible_run_controller", lambda _rid: None)
    monkeypatch.setattr(
        vro._vr, "_get_visible_run_control",
        lambda _rid: {"current_user_message_preview": "sporgsmaal"})
    monkeypatch.setattr(
        vro, "write_private_terminal_layers",
        lambda **kw: private.append(str(kw.get("run_id"))), raising=False)
    monkeypatch.setattr(
        vro._vr, "_update_cognitive_systems_async",
        lambda **kw: kognitiv.append(str(kw.get("run_id"))), raising=False)

    def _kald(run) -> None:
        vro._persist_visible_run_outcome(
            run, status="completed",
            finished_at="2026-12-07T11:00:00Z", text_preview="Et svar.")

    run = _Run()
    _kald(run)
    _kald(run)
    _kald(run)
    assert len(private) == 1, f"private lag koerte {len(private)} gange for samme run"
    assert len(kognitiv) == 1, f"cognitive-kaeden koerte {len(kognitiv)} gange for samme run"

    andet = _Run()
    andet.run_id = "run-post-run-andet"
    _kald(andet)
    assert len(private) == 2, "et nyt run blev fejlagtigt sprunget over"
    assert len(kognitiv) == 2, "et nyt run blev fejlagtigt sprunget over"


def test_uaegte_kald_optager_ikke_pladsen(isolated_runtime, monkeypatch):
    """En koersel der aldrig naaede modellen maa ikke blokere et senere aegte kald."""
    from core.services import visible_runs_outcomes as vro

    private: list[str] = []

    class _Run:
        run_id = "run-no-model-foerst"
        session_id = "session-real"
        provider = "deepseek"
        model = "deepseek-v4-flash"
        lane = "primary"
        user_id = "1246415163603816499"
        tool_scope = ""

    monkeypatch.setattr(vro, "_POST_RUN_SEEN", {}, raising=False)
    monkeypatch.setattr(vro._vr, "get_visible_run_controller", lambda _rid: None)
    monkeypatch.setattr(
        vro._vr, "_get_visible_run_control",
        lambda _rid: {"current_user_message_preview": "sporgsmaal"})
    monkeypatch.setattr(
        vro, "write_private_terminal_layers",
        lambda **kw: private.append(str(kw.get("run_id"))), raising=False)
    monkeypatch.setattr(
        vro._vr, "_update_cognitive_systems_async", lambda **kw: None, raising=False)

    run = _Run()
    vro._persist_visible_run_outcome(
        run, status="completed", finished_at="2026-12-07T11:00:00Z",
        text_preview="", no_model_call=True)
    assert private == [], "et kald uden modelkontakt skrev private lag"

    vro._persist_visible_run_outcome(
        run, status="completed", finished_at="2026-12-07T11:00:01Z",
        text_preview="Et aegte svar.")
    assert len(private) == 1, "det aegte kald blev blokeret af det uaegte"
