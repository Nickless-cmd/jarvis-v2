# Runtime finalization and visual continuity — 2026-11-28

Status: lifecycle implementation and local integration verified; final full-suite
rerun and the user's visual acceptance are pending. This report supersedes the
remaining-runtime-gap statements in [the initial audit](2026-11-28-agentic-lifecycle.md).
The task remains open until the user approves the actual Desk and PWA experience.

## Preserved checkpoint and integration boundary

The requested old `main` checkout began at `24f2ca517`. The six verified fixes
and regression tests were isolated by checkpoint commit
`86d60f7799ea1b03c3063429aa8673959ce1f09b`; its source was `33f416769`.
See [the checkpoint](2026-11-28-lifecycle-checkpoint.md).

The inspected newer `origin/main` reference was `4f364d8cb`; its merge base with
this checkout was `2bfdcfe35be10db71b954fa6dcabaeda1d8f95e7`. It is not an ancestor.
No merge, rebase, branch replacement, production checkout replacement or push
was performed. Local package version 0.6.392 is older than that branch's
0.6.455; a successful local build is not permission to downgrade deployed clients.

| Newer history | Behavior preserved or adapted on this checkout |
| --- | --- |
| `3e14ed804`, `514832fa0` | Preserve pacing after stop and fold on the first paced terminal text. |
| `5037fd186`, `3d7f89241` | Preserve source order and content identity rather than deriving identity from current position. |
| `1ceef2e46`, `ef6334654` | Adapt monotonic block birth identity and stable answer wrappers; identity survives late run IDs, holes and phase changes. |
| `8d94a8e87`, `06a84a484` | Preserve shared work rounds and coordinated fold duration. |
| `8b21e55e9` | Preserve explicit content roles in live output and persisted blocks; a role cannot terminate work. |
| `6eff3bc3e`, `6184c7192`, `ea2753bf8` | Preserve partial answers, manual disclosure, outside-round exit and restoration in chronological slots. |
| `2f62a2ac5`, `11a3636ed` | Reconcile presentation with the user's requested continuous work header; do not blindly replay later changes that hide it during active work. |
| Later 350-character/marker completion heuristics | Not adopted. Text size and model declarations cannot authorize delivery. |

## Authoritative runtime contract

Tool-enabled output is work. Its default role is commentary; a line-start
`[[jarvis:answer]]` declaration identifies a legitimate partial answer and
`[[jarvis:commentary]]` returns to narration. These declarations only classify
content. Fenced/quoted examples stay literal. The scanner holds only a bounded
possible declaration prefix; normal text streams immediately.

In the existing adapters, prose may arrive before a later tool request. The
runtime can inspect the whole round and run continuation checks only after
provider output has arrived; a Stop hook can then request more work. Consequently
that request cannot provide an authoritative terminal-intent signal before its
first prose token. Holding the whole response would delay real partial answers
and hide buffering. The separately approved finalization phase resolves this
at the runtime/provider boundary: work is explicitly closed before a new request
can produce terminal bytes.

The runtime executes tools and applies its existing continuation policy,
including loop guards, applicable Stop hooks, background results, cancellation,
shutdown and pending-intent handling. Neither provider completion nor a batch's
`round_complete` closes the user's run. At each actual successful runtime exit,
`complete_delivery` obtains a runtime `DeliveryCommit`, emits `delivery_committed`,
and starts a separate tool-free request using the same active visible provider,
model and thinking selection. Governed provider failover is respected.

Only this request can emit `delivery: terminal`. The relay creates its permanent
content slot and emits `final_answer_start` before its first delta. The client
folds when that terminal text first becomes paced and visible. Provider bytes
are forwarded as they arrive through the existing sanitation filters; no whole
answer buffering, provisional replay, backend pacing delay or done-time text
promotion remains. A release-barrier regression proves delivery reaches the
consumer before the provider may finish producing its response.

Actual provider completion is required to complete delivery. Missing completion,
truncation, unexpected tools, mismatched prefixes and transport errors fail
honestly while preserving already visible canonical bytes once. A delivery
failure settles `failed_terminal` and cannot reopen the already closed tool
loop. Cancellation and recovery preserve partials without fabricating terminal
answer delivery. Idle transport does not become successful completion.

Canonical blocks retain lifecycle contract, content role and terminal delivery
status. Recovery's former message-presence test was incorrect: a persisted
partial is not a completed answer. It now requires a run-bound block with
`delivery: terminal` and `delivery_status: completed`. Message-to-run identity
remains independent from that delivery proof.

The common finalizer covers native tool rounds, ordinary first-pass output,
explicit synthesis and the bounded capability/recovery exits. The actual v2
relay no longer contains the legacy pending-answer completion path.

## User lanes and quota scope

The user's visible lanes are **Ollama and DeepSeek API**. Live acceptance testing
is limited to those two. The temporary expansion of the follow-up registry to
the entire cheap-provider catalogue was reverted; no new cheap provider is
activated as a visible continuation path by this task.

Sub-agents, councils and swarms use `non_visible_lane_execution` through
`agent_runtime_base`, not the visible chat finalizer. Their model calls receive
no extra finalization request from this change. Visible autonomous continuations
still use the existing visible-run governance and the same active target.
Provider routing, subscription quotas and agent budgets were not increased.

The approved architecture adds one logical tool-free finalization request to a
successful visible run (existing adapter retry policy still applies). It can
increase latency and provider usage. Ollama's delivery usage is recorded in the
cost ledger; DeepSeek's existing compatible adapter owns its request ledger row.
The old first-pass cost row also estimated the final text, which would count
that delivered output twice. A failing regression reproduced this and the row
now records only first-pass provider output; follow-up/finalization rows own
their own usage. Legacy stream `usage` fields are not a substitute for the
per-request ledger when assessing total multi-round spend.

One early live smoke accidentally used stale local Copilot defaults and failed
at its follow-up auth profile. The follow-up now resolves the same profile as
the first pass. No further live Copilot or other cheap-provider tests were run.
A DeepSeek setup attempt used an invalid Ollama-style model name and was rejected
before generation; the accepted test used the repository's canonical
`deepseek-flash`. No production configuration was changed.

## Verification evidence

- Full checkpoint baseline: **50 failed, 25,857 passed**, fully completed.
  [Exact baseline failures](2026-11-28-lifecycle-python-baseline.md).
  Selecting all 50 failures on original `24f2ca517` and checkpoint `33f416769`
  produced the identical 44 failures on both; the same six passed both targeted
  repeats and are classified as order/environment-sensitive.
- First complete candidate run: **56 failed, 25,887 passed, 13 skipped,
  10 deselected, 6 xfailed**, 1,831.16 seconds. It ran while final corrections
  were still being made. Nine IDs differed from baseline; three baseline IDs
  did not fail. Obsolete source-location guards were updated to follow the
  delegated contract, newly introduced silent handlers were replaced by logging,
  fault-injection fixtures were updated to the new finalizer, generated docs
  were regenerated, stale PWA assets rebuilt, and the recovery-lease test passed
  on repeat. The 441-test affected-path rerun passed; the additional recovery,
  canonical delivery-state, docs and build-freshness checks passed (59 tests).
- Final full-suite rerun: **in progress** on `79cc842f5`, with the small subsequent
  quota correction independently verified by 30 delivery/cost tests. A final
  diagnostic-path correction passed 76 Ollama/delivery regressions and Ruff;
  unstructured post-commit tool intent is covered by 23 delivery/runtime tests.
- Final client suite: **3,602 passed, 2 skipped**, 465 files (464 passed, 1 skipped).
- Structural guards: **166 passed**. TypeScript, ESLint (zero errors, 72 existing
  warnings), Ruff for new modules, compileall, renderer build, web/service-worker
  build and Electron main/preload build passed. Existing chunk-size advisories
  remain. Attributed commits passed all repository hooks.
- Explicit Chromium audits passed in both Desk and web modes: intermediate
  entrance opacity, one entrance per round per rendered surface, stable round
  and synthesis nodes, fold aligned to visible terminal text, no done-time dump,
  manual disclosure and outside-round restoration in original slots.
- Runtime/provider-seam Chromium audits passed **six scenarios per mode**:
  ordinary Ollama/DeepSeek with and without tools plus recovery and cancellation.
  Runtime, policy, projection, persistence and v2 relay are real; provider streams
  are controlled test doubles. Partial delivery precedes commit and survives
  replay; completed answers and manually opened rounds keep their nodes.
- Real isolated provider smoke: DeepSeek **10.1 s / 428 events**, Ollama
  **6.8 s / 369 events**. Each executed two read-only work rounds, emitted one
  delivery commit before one terminal start and ended `completed`. Their saved
  traces also passed Chromium replay in both Desk and PWA renderers, without
  additional model calls. These live traces used commentary; explicit partial
  declarations are covered by the controlled runtime scenarios. Actual persisted
  API histories each contain one completed terminal block and two owned tool IDs;
  completed-delivery proof was also verified from a separate process after restart.

Local evidence: `/tmp/jarvis-lifecycle-final-python-full.log`,
`/tmp/jarvis-lifecycle-checkpoint-python-full.log`,
`/tmp/jarvis-lifecycle-candidate-python-full.log`,
`/tmp/jarvis-lifecycle-final-differences.log`,
`/tmp/jarvis-delivery-quota-{red,green}.log`,
`/tmp/jarvis-lifecycle-ui-final-full.log`,
`/tmp/jarvis-final-workround-{desk,web}/report.json`,
`/tmp/jarvis-final-runtime-{desk,web}/report.json`, and
`/tmp/jarvis-lifecycle-accept/live-browser-report.json`.

## Actual client acceptance setup

The isolated acceptance API serves the actual built PWA at
`http://127.0.0.1:8184/`. Its writable runtime home, fresh database, logs and
client profiles live under `/tmp/jarvis-lifecycle-accept`, protected from other
users. Bubblewrap binds that runtime snapshot onto the canonical runtime-home
path and keeps the repository and production runtime read-only. Production
services and installed client profiles remain untouched.

The initial copied environment also triggered its existing cheap-lane support
and cache-warming calls; these were background application behavior, not additional
provider-coverage cases. Their ledger is retained. The acceptance launcher now
disables optional private-layer enrichment only in this isolated process, and
`session_prewarm_enabled` / `assembly_prewarm_enabled` are false in its staging
DB. Reopening both saved histories was verified to add zero cost-ledger rows. The real
visible runtime, tool policy, providers, ledger and persistence remain active.
Separate authenticated Desk and PWA profiles are prepared. The built PWA has
loaded successfully with HTTP 200 and zero page errors. The actual Electron
main/preload and built renderer have been launched against the isolated API.
Both isolated client windows were opened with the conversations named
`Lifecycle accept — DeepSeek API` and `Lifecycle accept — Ollama`. The actual
PWA's expanded persisted history contains exactly two shared work-round nodes.
To reopen the prepared windows on this desktop, run
`python /tmp/jarvis-lifecycle-accept/open-clients.py` (optional `--only desk` or
`--only pwa`). Do not replace the normal client configuration with this temporary
profile. No new live-provider sampling is needed to inspect the saved conversations.

Final visual approval has **not** been given. The user must inspect both clients
while streaming, including partials, several rounds, manual disclosure, outside
round restoration and reconnect. Passing automation is evidence, not the user's
acceptance. Keep this task open until that approval arrives.
