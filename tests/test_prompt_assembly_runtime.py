from __future__ import annotations

from core.services import prompt_assembly_runtime as runtime
from core.services import prompt_assembly_turn_cache as cache


def test_db_fejl_deaktiverer_cachen_i_stedet_for_at_servere_stale(monkeypatch):
    monkeypatch.setattr(
        runtime, "_query_latest_user_msg_id",
        lambda _sid: (_ for _ in ()).throw(RuntimeError("db unavailable")),
    )
    assert runtime.latest_user_msg_id("s1") == 0


def test_samme_besked_id_genbruger_assembly_til_post_tool(monkeypatch, isolated_runtime):
    # Anonymous turns deliberately skip the cache.
    monkeypatch.setattr("core.identity.workspace_context.current_user_id", lambda: "tester")
    cache.clear()
    builds: list[str] = []
    events: list[dict] = []
    monkeypatch.setattr(
        "core.services.prompt_assembly_telemetri.rapporter_cache_lookup",
        lambda **kwargs: events.append(kwargs),
    )

    def builder(**kwargs):
        builds.append(kwargs["user_message"])
        return object()

    common = dict(
        builder=builder,
        latest_message_id=7,
        provider="deepseek",
        model="deepseek-flash",
        user_message="hej",
        session_id="s1",
        name="default",
        runtime_self_report_context=None,
    )
    first = runtime.build_with_turn_cache(**common, caller_phase="initial")
    second = runtime.build_with_turn_cache(**common, caller_phase="post_tool")

    assert first is second
    assert builds == ["hej"]
    assert [event["outcome"] for event in events] == ["miss", "hit"]


def test_memory_reads_keep_the_current_message_session_and_selection_gate(tmp_path):
    from types import SimpleNamespace
    from unittest.mock import Mock

    submit = Mock(side_effect=['selection', 'recall'])
    select, recall = object(), object()
    request = dict(select_memory=select, recall=recall, workspace_dir=tmp_path,
                   compact=False, user_message='Hvad var ordet?', session_id='same')
    assert runtime.submit_memory_reads(
        submit, relevance=SimpleNamespace(include_memory=False), **request
    ) == (None, None)
    submit.assert_not_called()
    assert runtime.submit_memory_reads(
        submit, relevance=SimpleNamespace(include_memory=True), **request
    ) == ('selection', 'recall')
    first, second = submit.call_args_list
    assert first.args == ('memory_selection', select, tmp_path / 'MEMORY.md')
    assert first.kwargs['user_message'] == request['user_message']
    assert second.args == ('recall_bundle', recall)
    assert second.kwargs == {'user_message': request['user_message'], 'session_id': 'same', 'compact': False}
