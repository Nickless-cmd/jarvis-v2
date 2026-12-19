# Classified routine fields: experimental source contract

`routine_classified_fields` is a source prototype, not a model or surface feature.
An additional default-OFF `routine_classified_source_pilot` permits the native
routine-list handler to create a process-local, short-lived, single-consumption
handoff for its first visible routine. It is bound to the server execution
scope and the same in-process stream capability. The active chat model and client do not consume its fields. Its private source descriptor travels with the neutral followup copy, but is not part of the active chat prompt.
The handoff keeps a weak reference to the exact native result and a keyed
in-memory digest. Its 300-second deadline denies late lookup, but metadata may
remain until the result is collected or a subsequent handoff evicts it;
existing gateway consumers can independently retain that result.
The contract returns only a private routine's name and status after a
fresh verified owner, workspace, session-generation and routine-generation
check. Source descriptors contain identifiers and a per-owner keyed proof; they
are internal and are not approved for clients or model prompts. Revalidation
also checks current bearer revocation, key availability, deletion and the
routine library's hidden legacy-history condition.

It currently relies on both the routine-pause and client-projection pilot flags,
the pause authority's owner-only/headless-key scope and the installed routine
generation triggers. The trigger installation requires the same stopped-worker
and rollback protections as the pause pilot. A source from an older database,
owner, workspace, session generation, routine generation or encryption key is
not transferable. Routine source revocation takes effect on the next resolve;
this by itself cannot revoke bytes already sent to a client.

The handoff binds the exact in-memory result occurrence and rejects a copy or
modified result. It does not survive restart or proxying. An experimental
AES-GCM response envelope binds text to one source and the current owner key;
the history projector and JSON/ZIP exports reauthorize that source before
opening it. Source changes invalidate conditional history cache responses.
Stored envelopes are opaque to older readers, including when projection is off.

A disconnected experimental model step can produce an envelope after buffering a
synthetic-provider followup and revalidating its source. It is not connected to
active chat, streaming, or runtime persistence. Its DeepSeek adapter path
suppresses raw transport, HTTP and request-build exceptions; other provider and
side-sink paths are not established. Before
integration, the complete dependency set must follow every model-generated or
bound value. Live emission, persisted messages, eventlog/replay and exports
need authorization at their own disclosure boundary, including concurrent
revocation and failure handling. Already delivered bytes cannot be recalled.
The current neutral model fallback remains in place. The prototype alone does
not classify arbitrary tool fields, protect model paraphrases, authorize a new
tool, or provide a complete revocation guarantee. Each envelope currently causes
a separate SQLite transaction on history/export reads and requires performance
work before use with long conversations.

The producer compares the first tool result with a fresh generation-bound
resolve after capture; a concurrent edit between the list and capture is
therefore denied instead of certifying the stale row. With either source or tool projection pilot on (or an unreadable flag), new
agentic checkpoints omit exchanges, partial text, exit details and evidence;
working conclusions are not written. A marked checkpoint remains neutral on later
saves. This is a conservative availability tradeoff, not a complete durable
dependency system: legacy/older workers and concurrent file read-modify-write
are not fenced. Existing checkpoints are not reclassified and are unavailable
to resume/model prompts while the source pilot is on; OFF keeps legacy behavior.

The same conservative model-history boundary with either security pilot on
omits unclassified compact summaries, approval details and old assistant prose
and reasoning; historical tool content remains neutral. Automatic compaction
is suspended. These fallbacks reduce conversation continuity; they do not
establish source provenance for prior model text. Prompt audit captures and
legacy dumps are refused while the source pilot is active. The current capture
writer holds the SQLite writer lock across the flag check and file write, but
older workers do not honor this fence. Existing capture files are not changed.

Without source-aware revocation, per-turn memory postprocessing, runtime
candidate tracking and unclassified previews are suppressed under either
security pilot; run errors also receive neutral previews. This prevents those
writes from retaining new derivations but reduces memory and diagnostics.
It does not retroactively erase data written by older workers and does not
cover every model-output sink.

Historical tool recall and legacy member assistant turns are also neutralized
for model input while either pilot is enabled. This does not classify memories
that were distilled from older tool output: independently persisted memory,
other prompt sections, and arbitrary historical model prose remain a wider
audit requirement.

## Historical model-input audit

The direct transcript builders in `prompt_sections/transcript_sections.py` and
the separate member prompt apply the neutral fallback to unclassified tool,
approval, assistant and reasoning content. Legacy compact summaries and
unclassified agentic checkpoints/working conclusions are unavailable while
either pilot is on. The `memory_recall` bundle, query-matched prepared
associations, recent tool-recall lines, brain summary/facts and rolling daily
notes are likewise withheld. These are broad interim restrictions; source-aware
authorization and revocation are required to restore useful access.

The main visible assembler also includes workspace `MEMORY.md` selection,
`USER.md` learned/profile sections, lessons, user-model/considerations,
proactive candidates and resurfaced private memories. Their complete origin and
field-level revocation are not established by the current work. Workspace
files are a protected source of truth and have not been disabled or claimed
safe merely because they live in the workspace. `past_context_router` is
currently a compatibility no-op. No general assertion is made for independent
background consumers or older workers.

The experimental source and pause decisions now also bind the canonical user
row generation and the shared session authority epoch. Ordinary account role,
workspace, identity and deletion changes and session owner/identity changes
advance the epoch; an A→B→A change invalidates earlier intent and source
proofs. Old intentions without an epoch and old source proof formats fail closed.
Initialization installs exact verified SQLite triggers under the migration
transaction. Both pilots use one epoch; existing known late-ticket epoch triggers
are replaced atomically while their identity cleanup is retained. Missing or
changed triggers deny source/decision and ticket authority.

To prevent SQLite `INSERT OR REPLACE` bypassing deletion triggers with
`recursive_triggers=OFF`, the shared migration rejects conflicting inserts on
user and session unique keys. This also rejects `INSERT OR IGNORE` and upsert
attempts on existing rows. The named-session and claimed-routine session paths
now use conditional inserts, but other writers and older binaries still need a
fleet-wide compatibility audit and an enforced stopped-worker/rollback
sequence. These triggers are not a guarantee against schema tampering, restored
old backups or older processes that alter the schema. Keep both pilots OFF until
those deployment and remaining source/egress requirements are met.

The isolated provider step keeps a private execution scope even if the source
flag changes during generation; prompt capture and legacy dump are denied in
that scope. Source resolve, envelope seal and envelope read also recheck the
source flag under the database lock. Turning the flag off therefore makes old
envelopes unavailable and prevents a newly completed response from being sealed.
This does not prove propagation to threads or processes that do not inherit
the context, or protection in an unclassified provider implementation.

A synthetic-provider integration test now drives the native routine tool and
real DeepSeek-compatible adapter, manually stores its sealed response, and reads
it through authenticated history and both account export formats. A second
account cannot read the response; a routine change invalidates history even
with the previous ETag and removes it from both exports. This is a persistence
and read-boundary fixture, not an active chat producer, a detached stream or a
reconnect/browser proof. The provider step disables its automatic exhaustion
retry and private prompt/delta/cache-observer capture; cost and latency metadata
and other provider/side-sink classifications remain open.

## Security-flag combinations and remaining egress

The neutral fallback now applies when either `routine_classified_source_pilot`
or `tool_client_projection_pilot` is enabled (including an unreadable or
malformed security flag). The tested boundaries are native model followups,
XML capability grounding and fallback, side-task owner filtering at the tool
gate, tool result/argument/trace projection, client history and exports, SSE
projection including the internal legacy proxy, and unclassified widget and
native reference binding. With both flags OFF these particular boundaries retain
their legacy behaviour. The four combinations have focused tests in
`tests/test_classified_source_model_gate.py`; the HTTP flag-matrix tests use
mock access checks, while separate bearer tests exercise authenticated history
and exports. A real bearer HTTP test now covers history and both export formats
under all four flag combinations. Background shell resume is also disabled
under either pilot: it neither consumes offsets nor emits its output alert;
this intentionally removes automatic shell continuation until the source can
be classified and reauthorized.

This is a neutral fallback, not source-aware model access. In particular,
source ON plus tool projection OFF now applies conservative SSE and history
projection. A synthetic-provider direct HTTP stream exercises route-level run
identity, a surface release and an ACK offer in that combination; browser,
detached, reconnect and registered-card parity are still unproven. Keep the source pilot
OFF. The active producer still does not call `routine_classified_model.generate`.
Raw frames can enter `run_follow` and `run_event_log` before subscriber
projection, and the outcome/eventbus path can carry entire messages. The
settlement shadow reads the event log via `emitted_prefix`; Discord's existing
transport also reads `run_follow`. A safe live design needs run- and
session-bound encrypted occurrences, a verified principal at each disclosure,
reauthorization on replay and a checked persistence/eventbus boundary before
model-derived text can enter any of those sinks. An envelope carrying only a
source proof is insufficient evidence of the original producing run.
