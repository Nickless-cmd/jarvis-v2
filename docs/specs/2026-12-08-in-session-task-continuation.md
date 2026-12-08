# In-session task continuation after a voluntary run end (side task `side-4c83d1dac7`)

Status: implemented on `claude/persistent-task-continuation`; see DEVLOG/STATUS for deploy state. Owner mandate: build, commit, merge, deploy at idle.

## 1. What was measured first (spec part A — "measure the actual stop reason before assuming a cause")

Journal `agentic-loop-exit run_id=… reason=… rounds_done=…`, visible lane, 3 days up to 2026-12-08 (410 loop exits):

| exit reason | n | share | rounds (median / max) |
|---|---|---|---|
| `completed` (the model ended its own turn) | 401 | **97.8 %** | 12 / 45 |
| `forced-finalize-unverified` | 5 | 1.2 % | 45 / 45 |
| `pending-tool-intent` | 4 | 1.0 % | 45 / 45 |

The round cap (45) bound in 9 of 410 exits. `visible_runs` over the same window: 447 completed, 28 failed, 15 interrupted, 3 cancelled. **Conclusion:** the existing cap-driven recovery
(`visible_terminal_policy` + `visible_run_recovery_dispatcher`, ≤ 3 automatic resumptions) already covers the forced exits and is not what makes the owner type "continue". The gap is the
**voluntary** end of a turn while an authorised multi-step task is still open. Baseline of the symptom (`scripts/measure_manual_continue.py`, code sessions, 14 days): **82 manual "continue" messages
of 1,508 user messages (5.4 %)**, 1.7–11 % per day, none in chat sessions. (A voluntary end is not proof of cause — the model may be right that the step is done; the design therefore continues
only where the owner explicitly authorised continuation and the task is still open.)

## 2. What already existed and is reused (nothing parallel was built)

* **Side task** (`side_tasks`, `side_task_lifecycle`): durable record, legal state machine (`pending … running/activated … completed/dismissed`, `completed` needs evidence, `paused/blocked/failed` need a reason),
  `dispatch_gate` (mandate / owner-accept re-verified on every call, bound to the content hash), `arbejds_session_for(session)` = "the open task this conversation works on", tool-driven heartbeat.
* **Wake intention** (`agent_wake_intentions.stage_wake`): writes a `recovering` row with a `wake_kind` into the in-flight journal; idempotent on task id; merges with an already pending wake in the conversation;
  per-conversation chain cap (now a parameter).
* **The single dispatcher** (`visible_run_recovery_dispatcher`): API process only; atomic claim with generation and lease; defers while the conversation has a live run; drops a wake when the user wrote after it was staged;
  starts the run via `start_user_run_detached` (origin `agent-wake`).
* **Terminal policy** (`visible_terminal_policy`): the one place deciding what a segment became; forced/failed exits keep their existing recovery.

## 3. Design

```
run ends -> visible_run_segment_exit.afgoer_segment_udfald -> settle (existing) -> task_continuation.consider()
   -> task_continuation_policy.decide(Inputs)            pure; every stop has a stored reason
   -> CONTINUE: stage_wake(wake_kind="task_continue", id "taskcont-<task>-<wave>", max_chain=task cap)
dispatcher (idle conversation) -> claim -> task_continuation.preflight(krav)   mandate/status/switch re-checked AT EXECUTION
   -> start_user_run_detached(origin="agent-wake", force_user_id=authorising user) -> task_continuation.on_wave_started (re-link task to the wave's run)
wave ends -> the same path again
```

* **State** lives on the side-task record, key `continuation`: `enabled, authorised_by, authorised_role, authorised_at, authorised_via_run, scope, max_waves, waves, no_progress, last_decision, last_reason, last_decision_at, lineage[≤10]`;
  plus `next_step` (progress state, outside the content hash). A commit or a report is **not** terminal: only `completed` with evidence is.
* **Authorisation** (`enable`): the task must be active in *this* conversation and pass `dispatch_gate`; the actor is the session's authenticated user supplied by the runtime (not a model argument) and must be the owner or the task's own owner.
  The model switches it on through the existing `activate_side_task` (`continue_in_session`, `max_waves`, `scope`, `next_step`) — the only tool change; the tool text says it is only for an explicit owner request and never new mandate/budget/approval.
* **Stop conditions** (`task_continuation_policy`, table-tested): kill switch off; autonomous run; any exit that is not a voluntary `completed` (forced/failed/cancelled/recovering stay with existing recovery); terminal state not `completed`
  (waiting for user); no task; not authorised; task not active (`paused/blocked/failed/completed/dismissed/pending`); sleeping; authorising user ≠ session user; mandate invalid; **a user message after the run started (the user always wins)**;
  unknown mutation outcome or a pending approval/decision; a wake already staged/running; **hard wave cap** (default 5, never above 10); **no progress** (two consecutive waves that executed no tool → the runtime parks the task `paused` with the reason).
* **Safety.** Continuation is never a new mandate, a budget increase or an approval; the wake message says so, is labelled `[SYSTEM — opgavefortsættelse, ikke en besked fra brugeren]` (history: an earlier auto-continuation fabricated consent by imitating the user), and carries scope and next step.
  Unknown effects are never retried. Authority is checked at staging and again at dispatch. The owner can pause/dismiss the task (existing tools/Desk), or simply type (cancels a staged wake, stops the chain), or set `JARVIS_TASK_CONTINUATION=off` / `settings.extra.task_continuation_enabled=false`.
* **Observability.** Events `task_continuation.{authorised,staged,started,stopped}` (family registered — an unregistered family raises and is swallowed silently, an earlier repo bug); `list_side_tasks` shows `fortsaettelse: til · bølge n/max · sidste: … · næste skridt: …`;
  `task_continuation.describe()` returns authoriser, wave, waves left, last reason, next step and lineage.

## 4. Evidence

`tests/test_task_continuation_policy.py` (29: every stop as a table), `test_task_continuation.py` (36: real side-task / journal / wake / dispatcher stores), `test_task_continuation_tools.py` (8), `test_task_continuation_e2e.py` (13: through the real
`afgoer_segment_udfald` and the real `recover_due_once`; three checkpoints + a forced run limit continue in the same session with zero manual "continue"; paused/dismissed/mandate/cap/no-progress/unknown-outcome/other-user/forced never wake; duplicate agent
wake merged; user-message race drops the wake; restart replay starts once; a wiring test asserts the production call sites). Six mutations (hook, preflight, own-wake exclusion, owner check, user priority, forced-exit guard) each turn tests red.

## 4b. Evidence source (found and fixed during self-review)

"Which tools did this run execute, and did any mutating call end with an unknown outcome?" is read from `tool.completed` events (`run_id`, `status`, `mutating`): the latest 3,000 of that kind (≈ 17 hours on the production host, 6 ms).
The first version read the latest 600 events of *all* kinds, which on production span only ≈ 12 minutes — a long run's tool events would have fallen outside the window, turning real progress into "no progress" and, worse, a missed
unknown outcome into "none". Unreadable evidence now **fails closed** (treated as an unknown outcome; the chain stops).

## 5. Known limits (not hidden)

* The wave is a normal visible run with origin `agent-wake`: the Desk renders it as its own turn; there is no dedicated checkpoint/continuation card yet (data for one is in the events and `describe()`).
* "Progress" is "at least one tool executed in the wave" — a model that loops on read-only tools passes it; the wave cap is the backstop.
* A wake staged while the owner is away is delivered when the conversation is next idle; a deployment restart re-reads the durable journal row (tested), it does not replay executed waves.
* `side_tasks.py` is now 1,974 lines (limit 2,000): the next change there must first extract a cohesive unit (Boy Scout rule).
* Non-owner users: authorisation requires the task's own `owner_user_id`; the wake runs as that user in that conversation. Wakeups outside a user's workspace remain owner-only (unchanged).
