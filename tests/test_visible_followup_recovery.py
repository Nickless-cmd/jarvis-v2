"""Empty tool delivery across formatting, provider, SSE and persistence."""
import pytest

from core.services import visible_followup as vf, visible_runs as vr
from core.services.visible_followup_events import FollowupDelta, FollowupDone, FollowupToolCalls
from core.services.visible_followup_results import med_react_nudge, to_followup_results
from core.services.visible_model_types import (
    VisibleModelDelta, VisibleModelResult, VisibleModelStreamDone, VisibleModelToolCalls,
)
from core.services.visible_runs_sse_v2 import translate_to_v2
from core.tools.tool_result_format import format_tool_result_for_model
from tests.test_visible_delivery_runtime import parse, runtime  # noqa: F401


def _call(cid, name="get_news"):
    return {"id": cid, "type": "function", "function": {"name": name, "arguments": "{}"}}


def _row(cid, text):
    from core.services.untrusted_fencing import fence

    result = {"status": "ok", "text": text}
    content = format_tool_result_for_model("get_news", result)
    return {"tool_name": "get_news", "call_id": cid, "result": result,
            "result_text": fence("web", content), "status": "ok", "arguments": {}}


@pytest.mark.parametrize("text", ["", "  \n", None, "[no articles found]"])
def test_prompt_distinguishes_empty_from_answer(text):
    row = _row("a", text)
    if text != "[no articles found]":
        assert "intet output" in row["result_text"]
        assert '"text"' not in row["result_text"]
    raw = to_followup_results([_call("a")], [row], {})
    prompt = med_react_nudge(raw)
    assert "gå videre" not in raw[0].content.lower()
    assert "gå videre" in prompt[0].content.split("[/UTROET]")[-1].lower()


@pytest.mark.asyncio
@pytest.mark.parametrize("case", ["empty", "news", "twice", "normal", "no_preface", "second_tool", "late", "blank"])
async def test_visible_recovery(runtime, monkeypatch, case):  # noqa: F811
    opening = "[[jarvis:answer]] Jeg tjekker lige dagens nyheder for dig."
    if case in {"no_preface", "blank", "late"}:
        opening = ""
    if case == "second_tool":
        opening = "[[jarvis:answer]] Jeg henter nyhederne."
    answer = "Søgningen gav ingen artikler, så jeg kan ikke bekræfte nyheden."
    seen, attempts, syntheses = [], [], []

    def first_pass(**kw):
        if opening:
            yield VisibleModelDelta(opening)
        yield VisibleModelToolCalls([_call("a")])
        yield VisibleModelStreamDone(VisibleModelResult(opening, 10, 5, 0))

    def execute(calls, **kw):
        seen.extend(c["id"] for c in calls)
        return [_row(c["id"], "[no articles found]" if case == "news" else "") for c in calls]

    def model(**kw):
        if kw["round_index"] in (901, 903):
            syntheses.append(kw["round_index"])
            if case == "blank" or (case == "late" and kw["round_index"] == 901):
                yield FollowupDone("", finish_reason="stop")
                return
            yield FollowupDelta(answer)
            yield FollowupDone(answer)
            return
        attempts.append((str(kw["trailing_messages"]), list(kw["exchanges"])))
        if len(attempts) == 1 and case in {"news", "second_tool"}:
            progress = "Ingen artikler med det filter. Jeg prøver uden dato."
            yield FollowupDelta(progress)
            yield FollowupToolCalls([_call("b", "web_search")])
            yield FollowupDone(progress)
        elif (case in {"twice", "blank", "late"} or (case in {"empty", "no_preface"} and len(attempts) == 1)
              or case == "second_tool" and len(attempts) == 2):
            yield FollowupDone("", finish_reason="stop")
        else:
            yield FollowupDelta(answer)
            yield FollowupDone(answer)

    monkeypatch.setattr(vr, "stream_visible_model", first_pass)
    monkeypatch.setattr(vr, "_execute_simple_tool_calls", execute)
    monkeypatch.setattr("core.services.simple_tool_executor._execute_simple_tool_calls", execute)
    monkeypatch.setattr(vr, "_update_cognitive_systems_async", lambda *a, **k: None)
    monkeypatch.setattr(vf, "stream_visible_followup", model)
    run = vr.VisibleRun(run_id="r-recover-" + case, session_id="s-recover", lane="primary",
                        provider="deepseek", model="visible-model", user_message="Find dagens nyheder")
    frames = [parse(f) async for f in translate_to_v2(
        vr._stream_visible_run(run), run_id=run.run_id, session_id=run.session_id)]
    assert seen == (["a", "b"] if case in {"news", "second_tool"} else ["a"])
    assert len(attempts) == {"normal": 1, "second_tool": 3}.get(case, 2)
    assert "gå videre" in attempts[0][1][0].results[0].content.lower()
    if case in {"empty", "twice", "no_preface", "late", "blank"}:
        assert "sidste runde" in attempts[1][0].lower()
        assert len(attempts[1][1]) == 1
    assert sum(kind == "message_stop" for kind, _ in frames) == 1
    visible = "".join(d["delta"]["text"] for kind, d in frames
                      if kind == "content_block_delta" and d["delta"]["type"] == "text_delta")
    if case == "blank":
        answer = ("Jeg kørte værktøjerne, men nåede ikke at formulere et "
                  "færdigt svar. Sig til, så fortsætter jeg derfra.")
    if case in {"blank", "late"}:
        assert visible == answer
    assert visible.count(answer) == 1
    assert "sidste runde" not in visible.lower()
    assert syntheses == {"twice": [901], "blank": [901, 903], "late": [901, 903]}.get(case, [])
    assert len(runtime) == 1
    assert runtime[-1][0].endswith(answer)
    assert "sidste runde" not in str(runtime[-1]).lower()
    blocks = runtime[-1][1]["blocks"]
    assert [b["text"] for b in blocks if b.get("delivery") == "terminal"] == [answer]


def test_empty_retry_is_bounded_and_only_for_clean_post_tool_stops():
    from core.services.visible_followup_recovery import empty_reply_nudge

    empty = dict(text=" \n ", after_tools=True, already_tried=False, last_round=False,
                 pending=False, finish_reason="stop")
    assert empty_reply_nudge(**empty)
    for skip in [dict(pending=True), dict(last_round=True), dict(after_tools=False),
                 dict(already_tried=True), dict(finish_reason="length"),
                 dict(finish_reason="content_filter"), dict(text="Ingen nyheder.")]:
        assert not empty_reply_nudge(**(empty | skip))


def test_empty_in_mixed_batch_keeps_evidence_and_instruction_separate():
    calls = [_call("a"), _call("b", "search")]
    rows = [{"call_id": "b", "status": "ok", "result_text": "Tre fund"},
            {"call_id": "a", "status": "ok", "result_text": ""}]
    raw = to_followup_results(calls, rows, {})
    prompt = med_react_nudge(raw)
    assert raw[1].content == "Tre fund"
    assert prompt[1].content.startswith("Tre fund")
    assert sum("Gå videre" in r.content for r in prompt) == 1
    assert "Gå videre" not in med_react_nudge(to_followup_results(calls, rows, {1: "Resultat"}))[-1].content


@pytest.mark.parametrize("opening", ["Jeg tjekker lige nyhederne.", "Jeg henter X.", "Jeg søger efter X.",
                                     "Henter git-loggen og side-opgaverne nu."])
def test_work_marker_is_never_an_answer_in_memory_or_wire(opening):
    from core.services.answer_declaration import declares_answer
    from core.services.visible_content_phases import WorkContentProjection

    raw = "[[jarvis:answer]] " + opening
    assert not declares_answer(raw)
    for split in range(len(raw) + 1):
        content = WorkContentProjection()
        content.add_text(raw[:split])
        content.add_text(raw[split:])
        content.start_round()
        content.add_text("[[jarvis:answer]]Jeg har fundet fire artikler.")
        assert content.declared_closing_answer() == "Jeg har fundet fire artikler."
        assert content.snapshot()[0]["phase"] == "commentary"


def test_real_data_and_status_are_not_lost():
    import json

    fmt = format_tool_result_for_model
    assert json.loads(fmt("search", {"status": "ok", "items": [1]})) == {"items": [1]}
    assert fmt("search", {"status": "ok", "text": "", "text_full": "Full"}, clip=False) == "Full"
    assert "failure" in fmt("search", {"status": "error", "text": "", "error": "failure"})
    assert "intet output" in fmt("search", {"status": "ok"})
    assert "metadata" not in fmt("search", {"status": "ok", "text": "", "trace": "metadata"})


def test_no_instruction_for_missing_or_classified_results(monkeypatch):
    unexecuted = to_followup_results([_call("a")], [], {})
    assert "Gå videre" not in med_react_nudge(unexecuted)[0].content
    monkeypatch.setattr("core.services.agentic_checkpoints._classified_source_restricted", lambda: True)
    row = _row("a", "")
    hidden = med_react_nudge(to_followup_results([_call("a")], [row], {}))[0].content
    assert "Gå videre" not in hidden and "no output" not in hidden
