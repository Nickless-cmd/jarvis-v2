"""Inbox coverage for native side-task records and live tool continuations."""
from types import SimpleNamespace

import pytest

from core.identity import workspace_context as wc
from core.services import (
    central_inbox_sources as index, inbox_binding, inbox_prompt_section as formatter,
    inbox_view_scope as view, prompt_assembly_runtime as assembly, side_tasks,
)
from tests.inbox_admission_support import world, register  # noqa: F401
from tests.test_side_task_inbox_adapter import bound_task


@pytest.fixture
def code(world):
    token = wc.set_session_id(world[3])
    visible = assembly._VISIBLE_ASSEMBLY_ACTIVE.set(True)
    try:
        yield inbox_binding.current_inbox_scope()
    finally:
        assembly._VISIBLE_ASSEMBLY_ACTIVE.reset(visible)
        wc.reset_context(token)


@pytest.mark.parametrize("prepared", [False, True])
def test_native_attempt_is_verified_even_with_other_unenrolled_work(world, code, monkeypatch, prepared):
    from core.services import session_mandate
    tid, mid = bound_task(world)
    side_tasks.flag(title="No permission", prompt="Keep private", session_id=code.session_id)
    if prepared:
        monkeypatch.setattr(index, "_enabled", lambda: True)
        monkeypatch.setattr(index, "_ready", None)
        assert index.prepare()
    result = view._read_side_opgaver(code, None)
    assert [(r["side_task_id"], a.occurrence_id) for r, a in result.authorized] == [(tid, "attempt:1")]
    assert result.coverage.complete and result.coverage.known_total == 1
    text = formatter.inbox_prompt_section()
    assert tid in text and "No permission" not in text
    session_mandate.revoke(mid, reason="withdrawn")
    assert not view._read_side_opgaver(code, None).authorized
    assert tid not in (formatter.inbox_prompt_section() or "")


def test_native_unenrolled_tasks_do_not_create_global_uncertainty(world, code):
    side_tasks.flag(title="Local note", prompt="No authority", session_id=code.session_id)
    rows = side_tasks._load_all()
    rows.append(dict(side_task_id="old", title="Legacy note", status="paused",
                     created_at="2025-01-01T00:00:00+00:00", session_id="untrusted"))
    side_tasks._save_all(rows)
    result = view._read_side_opgaver(code, None)
    assert result.coverage.complete and result.coverage.known_total == 0
    assert not result.authorized
    # Raw/injected reader data cannot prove exclusion or supply a trusted attempt.
    assert view._read_side_opgaver(code, lambda _: rows).coverage.has_unresolved


def test_native_bad_binding_remains_unresolved(world, code):
    bound_task(world)
    rows = side_tasks._load_all()
    rows[0]["origin_session_id"] = "elsewhere"
    side_tasks._save_all(rows)
    result = view._read_side_opgaver(code, None)
    assert result.coverage.has_unresolved and not result.authorized
    assert "delvis" in formatter.inbox_prompt_section()


@pytest.mark.asyncio
async def test_verified_empty_still_notices_a_later_arrival(world, code):
    from core.services.visible_runs_sections.round_prompt import _round_prompt
    side_tasks.flag(title="Not admitted", prompt="No grant", session_id=code.session_id)
    receipt = formatter.inbox_prompt_section()
    assert receipt and "komplet" in receipt and "Not admitted" not in receipt
    base = [dict(role="system", content="core"), dict(role="system", content=receipt),
            dict(role="user", content="Current message")]
    post = register(world, world[-1](kind="ci_svar", sid=code.session_id))["post"]
    run = SimpleNamespace(autonomous=False, user_id="owner", session_id=code.session_id,
                          run_id="turn", provider="deepseek", model="deepseek-flash")
    after = await _round_prompt(base, run, 1)
    assert post["id"] in after[-2]["content"] and after[-1] == base[-1]
    assert receipt not in after[-2]["content"]


def test_broken_task_file_cannot_certify_empty(world, code):
    from core.runtime import state_store
    state_store._path("side_tasks").write_text("[{", encoding="utf-8")
    result = view._read_side_opgaver(code, None)
    assert not result.coverage.complete and not result.authorized


@pytest.mark.parametrize("prepared", [False, True])
@pytest.mark.parametrize("bad", [None, 42, False, "ignored", {}, {"status": ""},
                                 {"status": "future"}, {"status": []}])
def test_unreadable_row_cannot_certify_empty_even_after_generation_change(
    world, code, monkeypatch, prepared, bad
):
    from core.runtime import state_store
    monkeypatch.setattr(index, "_enabled", lambda: prepared)
    monkeypatch.setattr(index, "_ready", None)
    for rows in ([], [{"status": "completed"}, {"status": "dismissed"}]):
        state_store.save_json_strict("side_tasks", rows)
        assert index.prepare() is prepared
        result = view._read_side_opgaver(code, None)
        assert result.coverage.complete and result.coverage.known_total == 0
        assert "Ingen poster" in formatter.inbox_prompt_section()
        state_store.save_json_strict("side_tasks", rows + [bad])
        assert index.open_rows() is None
        before = view._read_side_opgaver(code, None)
        assert not before.coverage.complete and not before.coverage.count_exact
        assert not index.prepare() and index.open_rows() is None
        assert view._read_side_opgaver(code, None) == before
        text = formatter.inbox_prompt_section()
        assert "delvis" in text and "Ingen poster" not in text


@pytest.mark.parametrize("prepared", [False, True])
def test_broken_neighbour_keeps_authorized_post_but_not_exact_count(world, code, monkeypatch, prepared):
    from core.runtime import state_store
    monkeypatch.setattr(index, "_enabled", lambda: prepared)
    monkeypatch.setattr(index, "_ready", None)
    tid, _ = bound_task(world)
    rows = side_tasks._load_all()
    assert index.prepare() is prepared
    for bad in (None, {"status": "unknown", "title": "NEVER DISPLAY"}):
        state_store.save_json_strict("side_tasks", rows + [bad])
        result = view._read_side_opgaver(code, None)
        assert not result.coverage.complete and not result.coverage.count_exact
        assert [r["side_task_id"] for r, _ in result.authorized] == [tid]
        assert not index.prepare() and index.open_rows() is None
        text = formatter.inbox_prompt_section()
        assert tid in text and "delvis" in text and "NEVER DISPLAY" not in text
    state_store.save_json_strict("side_tasks", rows)
    assert index.prepare() is prepared
    assert view._read_side_opgaver(code, None).coverage.complete
