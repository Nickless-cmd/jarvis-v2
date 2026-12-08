# Chat slim: matched construction and behavior baseline

Status: partial acceptance; production behavior effect remains unmeasured.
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
