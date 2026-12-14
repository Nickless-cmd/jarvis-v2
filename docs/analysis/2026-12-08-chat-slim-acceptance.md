# Chat slim: matched construction and behavior baseline

Status: partial acceptance; production construction and behavior measured observationally, causal effect unproven.
Kind: evidence for side-4c82ed83a4.
Exclusions: no changes to Code/heartbeat/agent prompts, no live model probes,
no removal of facts or memory, no claimed production savings from fixtures.

## Real builder regression

The existing real-visible-builder fixture now fixes the clock, cognitive-state
producer and Matrix producer, primes runtime registration once, then compares
Chat slim, restored Chat, Code with slim on/off, and restored Chat again.
The two restored Chat prompts are byte-identical; Code is byte-identical across
the switch. The separate real heartbeat test also remains byte-identical.
All 45 focused Chat, curated-index, self-signal, sensory and meta-learning tests passed. The transport guard blocked incidental
background inference/embedding network attempts; no successful external model
call is evidence for this test.

The fixture's full assembled prompt measures 46,526 characters restored versus
46,223 slim: -303 (-0.651%). This uses short producer sentinels, NOT production
content. It verifies composition and rollback; it is not an estimate of actual
production savings. Per-section before/after counts are exported separately.
The first awareness part includes its wrapper, so removing its first block
changes the next block's telemetry label. A label disappearing does not alone
prove its content vanished: the fixed Matrix content remains in both prompts.

## Read-only production behavior baseline

Captured 2026-12-08T19:42:12Z (UTC), bounded from 7 December. Eleven completed
human Chat runs have exact assistant-block linkage through the run ID in
`round_key`; no timestamp-proximity join was used. Median observed content
rounds: 2; median final_answer text length: 1,016 characters; median total text
block length: 2,304 characters. These are distinct metrics: tool results,
thinking and summary blocks are excluded from text lengths.

Six runs have recorded prompt-round rows (median 3.5); five have no rows and
are unknown in that table, not zero-round calls. Content round identities show
the initial round as well; do not compare this table's row count directly to
all content rounds. The routine-origin Chat run is kept separately from human
chat in the evidence export.

After the final meta-learning deployment at 2026-12-08T19:01:48Z there are ZERO
recorded human Chat runs in this sample. There is therefore no after-population
for answer length or rounds, and no basis for a causal before/after claim.

## QUICK_FACTS source review

The current secret-redacted source has 17,198 characters. Unlike the original
problem description, it already routes cache evidence to MEMORY.md and contains
mostly operational facts, warnings and measured-date provenance. Dates occur
inside useful instructions (service to restart, capacity thresholds, network
boundaries and tool prerequisites). A blanket deletion of dated or "measured"
lines would remove facts the task expressly requires keeping.

No QUICK_FACTS bytes were changed. Remaining work is a reviewed separation of
any genuinely historical spans with archive evidence, a Chat-only projection
and per-block rollback where applicable. Until that is settled, the fifth
compression and full production acceptance remain open. The fixture numbers
above do not conceal this outstanding work.

## Follow-up at 2026-12-08T20:35:50Z

Five completed, exactly linked human Chat runs now exist after the deployment cutoff. This follow-up excludes running/failed or unlinked runs from both cohort medians. Original baseline capture is retained separately. The source query explicitly selects tool_scope=chat; the ongoing Code conversation is excluded.

| Metric | Before (11 runs) | After (5 runs) | Change |
| --- | ---: | ---: | ---: |
| Median observed content rounds | 2 | 2 | 0 |
| Median final-answer characters | 1,016 | 755 | -261 (-25.69%) |
| Median all text-block characters | 2,304 | 1,198 | -1,106 (-48.00%) |
| Median recorded prompt-round rows, available records only | 3.5 | 3 | -0.5 |

Prompt-round rows exist for 6/11 before and 4/5 after; missing records are unknown, not zero. All five after runs have exactly one linked assistant message and nonempty final-answer text. No raw message content is exported. These are small, observational cohorts of different tasks with no randomized assignment or matched questions. The measured answer length fell; observed content rounds did not. No causal effect or general improvement is established.

Evidence: `2026-12-08-chat-behavior-followup.json`, including per-run counts, cutoff and capture time. No inference calls were made.

Read-only QUICK_FACTS recheck: 17,197 stripped characters, 144 lines; redacted source SHA-256 `45bf64ffe3c8cfc6b6d302da91e625ec33f238035344f3e2b695bfff585910c3`. The cache-evidence archive reference exists in QUICK_FACTS and its matching heading text exists in MEMORY. Measured-date lines still carry useful operational facts. This does not justify deleting those lines; no workspace bytes changed. A complete reviewed Chat-only QUICK_FACTS projection and actual per-block production prompt comparison remain open.


## Exact production manifest comparison (9 December)

All 16 runs in the existing human Chat cohort have a persisted prompt manifest.
The read-only query joins **exact run_id** and verifies session identity: 11 before,
5 after the same 8 December 19:01:48 UTC deployment cutoff. Each run contributes
its last persisted assembly once. Journal prewarming and duplicate builds are
excluded; this is not a timestamp-proximity attribution. No prompt builder or
model was invoked, and no section text was exported.

| Recorded metric, median | Before (11) | After (5) |
| --- | ---: | ---: |
| Full assembled prompt characters | 120,617 | 116,658 |
| Section count | 67 | 62 |
| QUICK_FACTS | 17,274 | 17,274 |
| Curated memory index | 6,272 | 4,386 |
| Self-signals | 406 | 59 |
| Chronicle label | 900 | 0 |
| Agent Smith label | 155 | 0 |
| Room entities label | 0 | 0 |

Room entities occur in 5/11 before manifests and 0/5 after; the median alone
hides that difference. Zero means no matching recorded label, not evidence
that its producer ran successfully. Content-derived labels can move with
wrappers, so senses, meta-learning and central hypotheses are not assigned
isolated savings from this export. The full ordered section counts are retained
with hashed labels to avoid publishing private content from first lines.

The full-prompt median difference is -3,959 characters (-3.28%). This is an
observed cohort difference, not a causal saving: the tasks, sessions and runtime
state differ. Block medians need not sum to the total median. Section characters
come from secret-redacted storage; the full assembly count is recorded before
redaction and includes separators. Neither number is a provider token count or
invoice saving. The previous answer-length and round-count comparison remains
valid with its stated limits.

Evidence: `2026-12-09-chat-production-blocks.json`; reproducible aggregation in
`2026-12-09-measure-chat-manifests.py`. The production per-block measurement gap
is now narrowed to producers without unambiguous labels. The reviewed QUICK_FACTS
projection is still outstanding; no facts or workspace bytes were removed.

## QUICK_FACTS projection implementation (9 December)

The chat-only projection now removes a line only when all four checks match:
(1) over 180 characters, (2) an explicit date, (3) measurement/review wording,
and (4) first-person or narrative wording. It retains Markdown headings and
all other lines; for a removed line it retains the date as an `Evidence date`
marker. The source file is never edited. Secret redaction and the legacy capacity
notice/truncation run first. The projection is applied identically in the stable
prefix warmer and live builder. `prompt_chat.slim` and the `quick_facts` block
switch govern it; non-Chat, master-off, or legacy-restored calls return the
legacy block byte-for-byte.

Focused tests cover the predicate, retention of short operational facts and
non-narrative dated measurements, master/block rollback, non-Chat behavior,
capacity reporting, and warmer/live cache-prefix parity: 53 passed. No provider
call was made. This proves control behavior, not production savings. The
existing production manifest baseline reports median QUICK_FACTS at 17,274
characters, but no after-deploy human Chat manifest exists yet. Production
per-block size, answer length, and round behavior therefore remain unmeasured;
this task stays open pending naturally occurring post-deploy Chat runs and
review of the measured projection count.
