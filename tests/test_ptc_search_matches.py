"""Exercise the actual run_code bridge and search, including the Desk 72249 fallback."""
import pytest

from core.services import ptc_bridge, ptc_runtime
from core.tools.simple_tools_web import _exec_search


@pytest.mark.parametrize("confined", [False, True])
def test_search_lines_survive_matches_fallback_without_duplicating_inspected_text(tmp_path, confined):
    (tmp_path / "central_inbox.py").write_text('SOURCE_KIND = "central"\n# central\n')
    (tmp_path / "other.py").write_text("central\n")

    def dispatch(call):
        assert call.tool == "search"
        args = {**call.arguments, "path": str(tmp_path)}
        if confined:
            args["_runtime_confine_root"] = str(tmp_path)
        result = _exec_search(args)
        return ptc_bridge.DispatchResult(True, result)

    e = ptc_runtime.execute("""
        const [r, z] = await Promise.all(["central", "absent"].map(pattern =>
          tools.search({pattern, glob: "*inbox*.py"})));
        inspect({n: (r.matches || []).length, sample: (r.matches || []).slice(0, 10)});
        inspect(r);
        inspect({empty: z.matches, count: z.match_count, reason: z.text.startsWith("[no matches]")});
    """, bindings=["search"], dispatch=dispatch)
    assert e.result["status"] == "ok", e.result
    prefix = "" if confined else "./"
    lines = [prefix + 'central_inbox.py:1:SOURCE_KIND = "central"', prefix + "central_inbox.py:2:# central"]
    raw = {"text": "\n".join(lines), "match_count": 2, "status": "ok"}
    if confined:
        raw["confined"] = True
    assert e.inspected == ({"n": 2, "sample": lines}, raw, {"empty": [], "count": 0, "reason": True})


def test_denied_search_is_an_error_and_unrelated_tool_keeps_its_shape():
    def dispatch(call):
        if call.tool == "search":
            return ptc_bridge.DispatchResult(False, error="denied")
        return ptc_bridge.DispatchResult(True, {"status": "ok", "text": "a", "match_count": 1})

    e = ptc_runtime.execute("""
        try { await tools.search({pattern: "a"}); inspect("false success"); }
        catch (err) { inspect(err.message); }
        const other = await tools.find_files({});
        inspect({matches: "matches" in other, text: other.text});
    """, bindings=["search", "find_files"], dispatch=dispatch)
    assert e.result["status"] == "ok", e.result
    assert e.inspected == ("denied", {"matches": False, "text": "a"})
