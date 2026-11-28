# Agentic lifecycle and transition audit — 2026-11-28

Historical checkpoint report. Its remaining-runtime-gap and incomplete-suite
statements describe the first checkpoint, not the current implementation.
See [the runtime finalization report](2026-11-28-runtime-finalization.md) for
subsequent work, completed baseline testing and pending user visual acceptance.

## Investigation scope and evidence

Work was requested on the existing `main` checkout, based on `24f2ca517`.
`AGENTS.md`, the locked charter, build rules, contribution gates and streaming
specifications were read. `docs/CONTEXT.md` does not exist at this revision.
Later fixes were inspected with `git show`; they are not ancestors of this
checkout and were not merged into it as a branch. The shared `Arbejdsforloeb`
rendering point was adapted narrowly to this revision after the user identified
that the first screenshot exercised rows rather than their work-round view.

Relevant history includes `b967bef32` (terminal text promotion), `a859c56e1`
and `7ae402cc6` (fold events on stop/recovery), and the later, non-ancestor
`1d6938f21`, `6184c7192`, `8b21e55e9`, `ea2753bf8` fixes. The newer branch's
350-character answer heuristic is not present on this checkout. It was not
treated as the cause of a defect in this checkout.

The local runtime database was inspected read-only for telemetry structure
and aggregate lifecycle counts. It contains round-start and execution-trace
events, but does not provide a client frame recording proving the reported
visual symptoms. Runtime ordering was therefore reproduced using the actual
async relay and controlled streamed input, followed by real Chromium rendering.

## Verified defects and previous coverage gaps

1. **Header ownership:** the reducer set `finalAnswerStarted` from the text
   phase, and views ORed it with the persistent content lock. An explicit
   answer segment could therefore become a terminal run decision. A phase
   correction could also unset that decision. The content lock remains, while
   only the run-scoped `final_answer_start` event owns terminal delivery.
2. **Connection ownership:** reconnecting/hung states could remove the live
   row, despite the server run remaining active. The presentation now retains
   the live row in those states. Transport inactivity is not run completion.
3. **Round ownership:** individual tool results were available, but an explicit
   completed-batch boundary was absent from the client projection. Round
   retirement depended on later paced text/another section. Runtime now emits
   `round_complete` after the batch has settled, before the next model work.
   Stable batch identity also separates consecutive rounds without synthesis.
4. **Entrance animation:** the active round had `opacity: 1` and a transition,
   with no initial value to transition from. Consecutive chat rounds also
   reused one component. Entries now have a mount-owned CSS animation and
   stable tool-derived round keys; ordinary updates do not replay it.
5. **Content handoff:** ChatView explicitly flushed all remaining paced text at
   `done`. The full client integration test required the resulting dump. That
   flush is removed; the live row stays until pacing completes.
6. **Manual history:** the code fold unmounted its round rows. Revealed rows
   now remain in their original slots behind an animated, inert disclosure.
   Rounds following a partial answer retain their own transcript positions;
   fading them and reopening the main head preserves the same DOM nodes and
   their manual disclosure state. Chat now uses the same shared round component
   in its work fold and source-ordered rounds between explicit partial answers.

Earlier tests included assertions that a content phase caused terminal folding,
that recovery invented answer delivery, and that stop flushed pending text.
Those assertions encoded conflicting lifecycle semantics. Several visual guards
checked final DOM structure or CSS strings, rather than intermediate frames.
These explain why individual fixes did not eliminate the whole regression class.

## Authority and event path

| Boundary | Owner / representation |
| --- | --- |
| Run start | runtime `run`, v2 `message_start`, reducer `activeRunId` |
| Tool batch start | runtime tool announcement, v2 tool block, stable call ID |
| Tool completion | tool result; does not finish a batch/run |
| Round completion | runtime `round_complete`, `run_id`, `round_id`, `tool_use_ids` |
| Inter-round synthesis | commentary text blocks in their source positions |
| Partial answer | text `phase=final_answer`; independent of terminal state |
| Terminal delivery | runtime-committed synthesis delta `delivery=terminal` |
| First visible terminal text | client pacing cursor over the marked content slot |
| Transport/run stop | `message_delta` / `message_stop`, distinct from delivery start |
| Failure/recovery | error/recovery/stop; never fabricates delivery start |

Provider invocation completion alone is not a terminal signal. The two existing
tool-free recovery/final synthesis paths now label terminal deltas at their
runtime call sites. The relay emits the terminal boundary immediately before
the corresponding content. Its `content_index` establishes an empty delivery
slot atomically in the reducer; an earlier visible partial answer cannot cause
an early fold between that event and the following block-start event. The
presentation waits for paced content in this slot before folding.

The path is runtime generator → legacy SSE → `translate_to_v2` → existing stream
transport/replay → reducer projection → pacing → keyed React rows → CSS.
Round IDs are also carried through the accumulator, persisted `content_json`
and `foldToolResults`. SSE remains an ephemeral delivery projection; no new DB,
configuration authority or eventbus completion truth was introduced.

## Regression and visual verification

New tests first failed for phase-as-terminal classification, absent round
settlement, delayed historical retirement, and partial answers moving into
work. They pass after correction. Additional tests cover parallel-call batch
identity, successive rounds without prose, stale/repeated completion frames,
explicit partial answer ordering, persistence, manual reopening of faded
outside rounds, and atomic terminal content-slot creation.

`test_visible_lifecycle_stream.py` pauses a real async source until the relay
has delivered the first terminal delta. It verifies two round-complete events,
commentary and partial answers before the single terminal boundary, incremental
delivery before source completion, and no provisional replay on the explicit
path. Existing relay tests cover cancellation, failure and legacy replay paths.

`scripts/verify-lifecycle.py` drives the real reducer, pacing and MessageRow
components in Chromium through the Vite audit harness. The original screenshot
was insufficient: it forced the code transcript variant while chat history
still used tool-card rows on this older checkout. That screenshot is not evidence
for the requested work-round view. After adapting the shared `Arbejdsforloeb`
component, the audit was repeated in default Desk-renderer and `--mode web`.
It opens the actual chat work fold and verifies the shared round nodes, including
identity through retirement and subsequent rounds. Both modes passed. Measured
opacity progressed through intermediate values to 1; each mounted round had
one entrance event; old round and synthesis nodes survived subsequent rounds;
no sampled frame was folded before the first terminal character was visible
in either presentation; stop did not dump the remainder; manual reopening
restored the same outside-round nodes in both code and chat. Two additional
chat integration tests cover manual round disclosure and chronological partial
answer/round positions. There were no page errors. Reports and active/history
screenshots were written under `/tmp/jarvis-workround-desk` and
`/tmp/jarvis-workround-web`. The secondary code-transcript pane remains an
explicit diagnostic variant, not a claim about deployed view preferences.

## Remaining limitations and acceptance status

**The full task is not certified complete.** In this checkout, ordinary
tool-enabled provider text still lacks authoritative live commentary/partial/
terminal intent. Its legacy relay path retains the pre-existing pending-text
classification and completed-run fallback. The new explicit contract fixes
known committed synthesis paths and accepts explicitly phased deltas; it does
not invent intent for unclassified provider output. Eliminating that fallback
requires a runtime-owned finalization phase or authoritative provider/content
metadata at every producer, with end-to-end persistence support. A model marker,
text-length threshold, lack of pending tools or idle timer would not establish
that runtime continuation policy has finished.

The Chromium audit is a controlled renderer test, not an installed Electron
application or installed PWA connected to a live provider. Safari, real network
reconnect timing, screen recordings from the reported deployment and every
provider-specific producer remain unverified. Browser-mode parity does not
certify native packaging or service-worker deployment/cache behavior.

The broad Python suite was attempted and interrupted to inspect failures after
7,667 passes and 13 failures. It was not completed and must not be reported as
green. All 13 failures were then reproduced in isolation on an untouched
detached checkout of `24f2ca517` (13 failed). The CI structural guard suite
passed (166 tests), the targeted Python group passed (134 tests), and the
complete Desk client suite passed (3,596 tests; 2 skipped). TypeScript, ESLint
(72 existing warnings, zero errors), renderer and web builds and Python syntax checks
passed. Ruff passed on the affected small Python modules and new tests.
