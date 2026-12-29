# Tool calls per agentic round: isolated diagnosis

Status: candidate on `codex/toolcall-round-diagnostics-20261226`, based on
`origin/main` `604d715c5`. No production access, model request, flag change,
main merge or deploy. All tests use an isolated runtime and synthetic events.

## What the boundary test found

Codex Responses events identify each function call by `item_id`/`call_id` and
give its intended `output_index`. The parser previously emitted a call at
`response.output_item.done`. With four calls added in order 0–3 and their
argument deltas interleaved, `done` in order 3–0 produced tool calls 3–0.
That can reorder dependent actions. The new red probe failed for 2 and 4
calls (1 passed). The parser now buffers completed calls and emits them in
`output_index` order before the final event, keeping each original call ID and
argument object. Incomplete calls remain excluded. All 1/2/4 variants pass.

This is a demonstrated **ordering bug**, not evidence that the model generated
only one call. No frequency claim follows from the synthetic stream.

## Counts and boundaries

| Boundary | Synthetic result | Limit of the result |
|---|---|---|
| Candidate independent reads | 1, 2 and 4 distinct `read_file` requests | Fixture supplies the requests; it cannot measure model choice. |
| Eligible/advertised tools | In an isolated owner fixture without a session pin: Chat 118 eligible / 67 advertised, Code 141 / 67; both advertise `read_file` and `search`. | A real session pin and provider may select a different stable set. |
| Raw → parsed stream calls | 1/2/4 → 1/2/4 in Codex Responses and Chat Completions interleaved-delta fixtures after the fix. | No paid or live model response was sampled. |
| Accepted → executed → returned | 1/2/4 distinct reads → 1/2/4 in the real server batch pump with a synthetic executor; separate four-call Code broker fixture returns four exact IDs despite reverse result arrival. | These are component tests, not one end-to-end live turn. |
| Follow-up replay | Four Codex calls and four outputs keep their exact IDs in the next request's typed input. | Model behaviour on that request is unmeasured. |

`visible_agentic_toolbox` reuses the first-pass selection builder. Session
pinning freezes a tool set; the fallback fixture above does not represent a
specific live pin. The lean transform changes the prompt text on later rounds,
not the tool-call list; without a controlled model sample it cannot be blamed
for call frequency. Codex sends tools with implicit `tool_choice=auto` and no
explicit `parallel_tool_calls` field; provider behaviour for that omission is
not established here. The owner budget defaults to waves of 12 with no total
dispatch cap, and actual settings may differ. The final round deliberately
removes tools to force a final answer. Safe read concurrency is a separate
setting and defaults off; multiple calls in one response still execute in
order. Existing tests cover dependent barriers, gate refusal, failed and
unknown client outcomes, late results and bounded admission. None is a
single-call-per-round rule.

## Verification and next measurement

The focused parser, batch, broker and follow-up suite: **56 passed**. The
broader related suite: **222 passed, 4 deselected**. Those four request-build
tests require a DeepSeek credential absent from the isolated HOME; the
unfiltered run failed at `auth-not-ready` before testing this change. A test
network guard stopped one unrelated attempted localhost connection. No real
provider request was made.

To determine why *real* rounds usually contain one call, collect a bounded
read-only trace from the next owner-authorized natural Chat and Code turns:
per model request, record round index, provider/model, tool-choice/parallel
parameters, lean/full mode, session-pin revision, count and names of advertised
tools, raw function-call count, parsed count, accepted count, executed count,
returned count, result IDs/statuses and loop exit reason. Count independent
subtasks from the user request separately. Omit arguments, outputs and prompt
content. A difference at one boundary identifies a runtime loss; equal counts
with one raw call leave model choice as the unresolved cause. This measurement
requires its own deployment decision and must not change policy or force a
batch.
