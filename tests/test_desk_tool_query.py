"""Only the raw query may overlap an eligible build. Compare the real outgoing tools."""
import json
import threading
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from core.identity import workspace_context as wc
from core.services import inbox_binding as ib, session_tool_pin as pin
from core.services import tool_embeddings as emb, tool_router as router
from core.services import visible_model_adapters as adapter
from core.services import visible_model_fence_seam as fence
from core.services.run_autonomy_context import run_identity_scope
from core.services.visible_runs_sections.first_pass_action import action_context
from core.tools import tool_scoping as sc


@pytest.fixture
def case(monkeypatch, isolated_runtime, tmp_path):
    from core.services import cheap_provider_runtime as cheap
    from core.tools.simple_tools import get_tool_definitions
    from core.services import prompt_assembly_runtime as runtime

    run = SimpleNamespace(provider="deepseek", run_id="visible-r", session_id="s",
                          origin="interactive", autonomous=False, surface="desk",
                          user_id="u", tool_scope="code", user_message="Find vejledningen til kalenderen")
    x = SimpleNamespace(run=run, calls=[], requests=[], ranked=[], latest=12, blocked=False,
                        entered=threading.Event(), done=threading.Event(), fail=False)
    scope = ib.InboxScope("u", "code", "s", "w", "project", "/tmp/p")
    monkeypatch.setattr(ib, "capture_booking_scope", lambda _: scope)
    monkeypatch.setattr(ib, "validate_scope", lambda s: s == scope)
    monkeypatch.setattr("core.runtime.db.get_user_row", lambda uid: {"role": "owner"})
    monkeypatch.setattr("core.services.scoped_recall_policy.require_private_scope", lambda _: "u")
    monkeypatch.setattr(runtime, "latest_user_msg_id", lambda _: x.latest)
    monkeypatch.setattr("core.services.agentic_checkpoints._classified_source_restricted",
                        lambda: x.blocked)
    monkeypatch.setattr(fence, "has_active_routine_fence", lambda **kw: False)
    monkeypatch.setattr(cheap, "provider_runtime_defaults", lambda _: {"base_url": "http://test"})
    monkeypatch.setattr("core.runtime.provider_router.load_provider_router_registry", lambda: {})
    monkeypatch.setattr("core.services.unconscious_modulation.compute_unconscious_modulation",
                        lambda **kw: (None, None))
    catalog = get_tool_definitions(role="owner", scope="code")
    monkeypatch.setattr("core.tools.simple_tools.get_tool_definitions", lambda: catalog)
    monkeypatch.setattr(router, "_always_core_set", lambda n: ["read_file", "web_search"])
    monkeypatch.setattr(router, "_persist", lambda sel, *args: x.ranked.append(sel))
    monkeypatch.setattr(emb, "_DB_PATH", tmp_path / "vectors.sqlite")
    monkeypatch.setattr(emb, "_tool_embed_provider", lambda: "openai")
    monkeypatch.delenv("JARVIS_DESK_EARLY_TOOL_VECTOR", raising=False)
    monkeypatch.setattr(pin, "get_pinned", lambda sid: [])
    monkeypatch.setattr(pin, "resolve", lambda sid, names, **kw: (names, "test"))

    def network(text, *, timeout_s):
        x.calls.append((text, timeout_s, threading.current_thread()))
        x.entered.set()
        try:
            if x.fail:
                raise TimeoutError("deadline")
            return [.124578953, .97]
        finally:
            x.done.set()

    def stream(**kw):
        x.requests.append(kw)
        yield {"kind": "done", "full_text": "hej", "finish_reason": "stop"}

    monkeypatch.setattr(emb, "_openai_embedding", network)
    monkeypatch.setattr(cheap, "_iter_openai_compatible_chat_events", stream)

    @contextmanager
    def bound(recovery=False):
        token = wc.set_context(workspace_name="w", session_id="s", role="owner", user_id="u")
        mode = sc.set_tool_scope("code")
        try:
            with run_identity_scope(run.run_id, run.origin), action_context(run, recovery=recovery):
                yield
        finally:
            sc.reset_tool_scope(mode)
            wc.reset_context(token)

    def send(build, recovery=False, controller=None):
        monkeypatch.setattr(adapter, "_build_visible_chat_messages_for_github", build)
        with bound(recovery):
            list(adapter._stream_openai_compatible_model(provider="deepseek", model="deepseek-v4-flash",
                                                       message=run.user_message, session_id="s",
                                                       controller=controller))
    x.send = send
    x.bound = bound
    return x


def messages(message, **kw):
    return [{"role": "system", "content": "IDENTITY"},
            {"role": "assistant", "content": "earlier", "reasoning_content": "replay"},
            {"role": "system", "content": "inbox"}, {"role": "user", "content": message}]


@pytest.mark.parametrize("fail", [False, True])
def test_first_request_is_identical_including_failures_and_late_catalog_updates(case, monkeypatch, fail):
    x = case
    x.fail = fail

    def build(**kw):
        assert x.entered.wait(2), "the vector must start during the actual prompt"
        assert not x.ranked
        with emb._connect() as c:
            c.execute("INSERT INTO tool_embeddings(name,description_hash,embedding,computed_at) "
                      "VALUES (?,?,?,?)", ("bash", "h", emb._pack([.124578953, .97]), 1))
        return messages(**kw)

    x.send(build)
    assert len(x.calls) == len(x.requests) == len(x.ranked) == 1
    assert x.calls[0][2] is not threading.current_thread()
    assert x.ranked[0].embedding_picks == ([] if fail else ["bash"])
    monkeypatch.setenv("JARVIS_DESK_EARLY_TOOL_VECTOR", "0")
    x.send(messages)
    assert len(x.calls) == 2 and x.calls[0][:2] == x.calls[1][:2]
    assert x.calls[1][2] is threading.current_thread()
    for key in ("tools", "messages"):
        assert json.dumps(x.requests[0][key]) == json.dumps(x.requests[1][key])
    assert x.ranked[0].confidence == x.ranked[1].confidence
    assert x.ranked[0].fallback_reason == x.ranked[1].fallback_reason


@pytest.mark.parametrize("why", ["recovery", "autonomous", "member", "scope", "wrong-run", "invalid",
                                 "restricted", "other-provider", "routine", "pinned", "changed-message",
                                 "switch", "cancelled", "local", "no-catalog", "no-router", "other-model"])
def test_no_early_egress_without_a_verified_live_cold_request(case, why, monkeypatch):
    from core.services.desk_tool_query import preparing
    x = case
    message, provider = x.run.user_message, "deepseek"
    if why == "scope":
        x.run.tool_scope = "chat"
    elif why == "invalid":
        monkeypatch.setattr(ib, "validate_scope", lambda _: False)
    elif why == "autonomous":
        x.run.autonomous = True
    elif why == "member":
        monkeypatch.setattr(wc, "current_role", lambda: "member")
    elif why == "routine":
        monkeypatch.setattr(fence, "has_active_routine_fence", lambda **kw: True)
    elif why == "restricted":
        x.blocked = True
    elif why == "pinned":
        monkeypatch.setattr(pin, "get_pinned", lambda sid: ["read_file"])
    elif why == "changed-message":
        message += " enriched"
    elif why == "other-provider":
        provider = "github-copilot"
    elif why == "other-model":
        monkeypatch.setattr(emb, "_tool_embed_provider", lambda: "ollama")
    elif why == "switch":
        monkeypatch.setenv("JARVIS_DESK_EARLY_TOOL_VECTOR", "0")
    elif why == "no-router":
        monkeypatch.setattr(router, "RuntimeSettings", lambda: SimpleNamespace(tool_router_enabled=False))
    elif why == "local":
        x.run.local_tool_exec = True
    elif why == "no-catalog":
        monkeypatch.setattr("core.tools.simple_tools.get_tool_definitions", lambda: [])
    with x.bound(recovery=why == "recovery"):
        if why == "wrong-run":
            monkeypatch.setattr("core.services.run_autonomy_context.current_run_id", lambda: "other")
        ctrl = SimpleNamespace(is_cancelled=lambda: why == "cancelled")
        with preparing(provider, "s", message, ctrl) as prepared:
            assert not prepared
    assert not x.calls


@pytest.mark.parametrize("change", ["target", "model", "query", "timeout", "session", "run", "lane"])
def test_changed_proof_or_query_cannot_claim_a_prepared_vector(case, change, monkeypatch):
    from core.services.desk_tool_query import preparing
    x = case
    with x.bound(), preparing("deepseek", "s", x.run.user_message, None) as prepared:
        assert x.done.wait(2)
        text, timeout, _ = x.calls[0]
        if change == "target":
            x.latest += 1
        elif change == "model":
            monkeypatch.setattr(emb, "_OPENAI_EMBED_MODEL", "new")
        elif change == "query":
            text += "!"
        elif change == "timeout":
            timeout /= 2
        elif change == "run":
            monkeypatch.setattr("core.services.run_autonomy_context.current_run_id", lambda: "other")
        task = prepared["prepared_query"]
        assert task.take(text, timeout, "s" if change != "session" else "new",
                         "visible" if change != "lane" else "autonomous") is None


def test_prompt_failure_never_commits_a_decision_or_reuses_a_vector(case):
    def fail(**kw):
        assert case.done.wait(2)
        raise ValueError("build")
    with pytest.raises(ValueError, match="build"):
        case.send(fail)
    assert not case.ranked and not case.requests
    case.send(messages)
    assert len(case.calls) == 2 and len(case.ranked) == 1


def test_cancel_during_build_does_not_dispatch_again(case):
    cancelled = threading.Event()

    def cancel(**kw):
        assert case.done.wait(2)
        cancelled.set()
        return messages(**kw)

    with pytest.raises(adapter.VisibleModelStreamCancelled):
        case.send(cancel, controller=SimpleNamespace(is_cancelled=cancelled.is_set))
    assert len(case.calls) == 1 and not case.ranked and not case.requests


def test_pin_established_during_build_wins_and_early_vector_is_discarded(case, monkeypatch):
    def build(**kw):
        assert case.done.wait(2)
        monkeypatch.setattr(pin, "get_pinned", lambda sid: ["run_code", "read_file"])
        monkeypatch.setattr("core.services.turens_vaerktoejer._session_extras", lambda names: {"run_code"})
        return messages(**kw)

    case.send(build)
    assert len(case.calls) == len(case.requests) == 1
    assert case.ranked[0].fallback_reason == "session-pin"
    assert case.ranked[0].confidence is None


def test_rejected_worker_submission_uses_the_original_synchronous_query(case, monkeypatch):
    def reject(*args, **kwargs):
        raise RuntimeError("no worker")

    monkeypatch.setattr("core.services.desk_tool_query.ThreadPoolExecutor", reject)
    case.send(messages)
    assert len(case.calls) == len(case.requests) == 1
    assert case.calls[0][-1] is threading.current_thread()


def test_same_query_in_chat_is_one_use_and_not_a_cross_turn_cache(case, monkeypatch):
    from core.services.desk_tool_query import preparing
    from core.tools.simple_tools import get_tool_definitions

    x = case
    scope = ib.InboxScope("u", "chat", "s", "w")
    monkeypatch.setattr(ib, "capture_booking_scope", lambda _: scope)
    monkeypatch.setattr(ib, "validate_scope", lambda s: s == scope)
    from core.tools import tool_definition_listing
    catalog = tool_definition_listing.get_tool_definitions(role="owner", scope="chat")
    assert catalog and get_tool_definitions() != catalog
    monkeypatch.setattr("core.tools.simple_tools.get_tool_definitions", lambda: catalog)
    x.run.tool_scope = "chat"
    x.run.user_message = "Godmorgen"
    with x.bound():
        mode = sc.set_tool_scope("chat")
        try:
            for _ in range(2):
                with preparing("deepseek", "s", x.run.user_message, None) as prepared:
                    task = prepared["prepared_query"]
                    assert task.take(task.query, task.timeout, "s", "visible") == [.124578953, .97]
                    assert task.take(task.query, task.timeout, "s", "visible") is None
                assert task.future is None
        finally:
            sc.reset_tool_scope(mode)
    assert len(x.calls) == 2
