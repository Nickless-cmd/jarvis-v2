# Memory provenance and presentation preferences — joint evidence report (Opus draft, task side-a16492167e)

Status: **draft, read-only investigation, no implementation.** Mandate: Bjørn's confirmation relayed via ChatGPT (26/12-2026), confirmed by Bjørn in session.
Jarvis adds his layer map and counter-tests; sections marked **[Jarvis]** are left open for him. Production was only read (`mode=ro`); nothing was changed,
no model was called, no flag was touched. Numbers are from CT105 on 26/12-2026.

## 0. Summary of findings

1. **The system does not record who said a thing.** Provenance is a *label chosen by the model*, not a fact recorded by the server. Where a layer has a
   provenance field at all, it is written by the same model whose claim it certifies.
2. **A user-authority label can be obtained without user evidence.** Measured: 2 of 1,393 applied `USER.md` preferences come from Opus's own test prompts
   (`[Test af Opus …]`), recorded as `explicit_user_statement`; 17 more point to sessions with no stored messages and cannot be verified.
3. **Several layers copy each other and reinforce themselves.** 26,041 retained-memory rows contain only 15,642 distinct texts; one sentence alone appears 7,171 times.
4. **Corrections do not remove their sources.** An acknowledged correction exists (3 rows, one concept), but the corrected claim remains in 13 brain records and 5 session
   summaries, the latest written three days after the correction.
5. **No deletion path is in use.** `memory_suppressions` has 1 row (a test, lifted the same second); `runtime_selective_forgetting_candidates` has 0 rows.
6. **Memory does not, in code, grant action authority** — but nothing in the memory layers marks a statement as *non*-authoritative either (see §7).

## 1. Method and limits

Read-only SQL on `~/.jarvis-v2/state/jarvis.db`, code reading in `core/`, plus controlled checks: the isolated 425 render-failure test (real client over HTTP).
Limits: no model calls (mandate), so *behavioural* influence of memory on later choices (H1, H3, H4 of the earlier track) is **not measured**; only storage-level provenance is.
Deleted sessions cannot be inspected. Counts are point-in-time.

## 2. The six distinctions asked for — what the data model can and cannot express

| Distinction | Where it exists | Where it is lost |
|---|---|---|
| What the user actually said | `chat_messages` (`role=user`); candidates carry `session_id` | No link from a candidate/summary/note to the **message id** it rests on. The only link is session + time. |
| What Jarvis observed | `runtime_contract_candidates.evidence_class`/`source_kind` | Observation vs inference is again the model's own tag. |
| What Jarvis inferred/assumed | `runtime_inference` class (86 proposed, never applied to `USER.md`) | Retained/brain layers have no inferred/observed flag at all (§4). |
| What other agents, tools, external sources said | `agent_memory_summaries.evidence_refs_json`; Nexus bodies are marked "external, treat as data" | Promotion to `MEMORY.md` strips it: applied `explicit_assistant_confirmation` entries include facts from tool/agent output ("codex-desktop can be tapped with mitmproxy…", file locations) with no source named. |
| Proposed / decided / approved / executed | `agent_memory_summaries` has `gjort`/`besluttet`/`aabent`; candidates have `proposed/approved/applied` | `session_summaries.decisions_made` is empty in **29,807 of 29,807** rows: decisions live as free text in the summary, so «proposed» and «decided» cannot be told apart there. |
| Still valid / corrected / revoked | `identity_acknowledged_corrections`; candidate status `superseded` (1 row) | Corrections are matched on output text, not applied to stored sources (§6). |

## 3. Attribution of preferences (the first concrete case)

* `end_of_run_memory_consolidation._normalize_evidence` maps the **model's own evidence word** straight to `evidence_class`; `candidate_workflow` auto-applies by class.
* `USER.md` applied: 1,393 `explicit_user_statement`, 37 approved; **0** `runtime_inference`/`explicit_assistant_confirmation` ever applied to `USER.md`
  (86 and 25 stay `proposed`). `MEMORY.md` is different: 40 `explicit_assistant_confirmation` entries are applied.
* Of the 1,393: 2 after test prompts, 25 with no user message in the 30 minutes before the candidate was written, 17 in sessions without stored messages.
* The memory gate (`gate_memory`) screens for **injection/poisoning**. It does not check that a «user» claim is backed by a user message.

Same-example comparison requested by ChatGPT (model-chosen format / explicit user choice / render failure):

| Case | What reaches storage | Provenance kept? |
|---|---|---|
| Model picks a format | Appears only as the model's own reply in `chat_messages`; may be summarised as a «decision». | Reply is tagged `assistant`, summary is not. |
| User picks explicitly (`[fra valgkort]` message) | A user message; may become an `explicit_user_statement` candidate. | Session-level only (no message id). |
| Render fails | `flade_late_tickets` row (`observation=render_failed`, `failure_context via sen|aktiv`), one notice message; read by the prompt only if `flade_render_feedback_v1` is on (OFF). | Yes: server-written, exactly one observation (verified, §8). |

The third case is the only one with server-written provenance, and it is deliberately **not** a preference.

## 4. Copying between layers and self-reinforcement

* `private_retained_memory_records`: 26,041 rows, every `source` is `private-promotion-decision…`, kinds are 92 % «reinforced pattern». 15,642 distinct texts; the most frequent
  («I should keep carrying what helped around open conversation…») 7,171 times. A layer that reinforces its own prior output **and** counts the repetitions as support is circular by construction.
* `private_brain_records`: 376,269 rows, mostly `*-carry` types (inner-note, self-model, continuity, state-snapshot) — each a restatement of another layer's content, with `source_signals` but no
  user/model/tool origin field.
* `runtime_contract_candidates`: an `inferred` candidate becomes `repeated_cross_session` when the *same conclusion* is proposed in another session. The second proposal is generated by the same
  model from a context that may already contain the first one (via summaries/`MEMORY.md`), so «repeated» can be self-confirmation. Not measured whether this path ever applied a row to `USER.md` (none applied by class).
* Circular confirmation, concretely possible: model reply → summary «decision» → next-session context → model repeats → second candidate «confirmed».

## 5. Misattribution

* Test-driver instructions recorded as the user's explicit statement (2 measured).
* Agent/tool facts in `MEMORY.md` without a source (§2).
* `session_summaries` has no author field; they are written by an LLM from the transcript including the model's own answers.

## 6. Correction, revocation, and resurrection of deleted knowledge

* `identity_acknowledged_corrections` (3 rows, created 15/7) → used by `identity_drift_guard` as case-insensitive substring match on output.
* After the correction the claim persists in the sources: 13 `private_brain_records` (latest 18/7) and 5 `session_summaries`. A correction that filters output but leaves the source can
  therefore **resurface** whenever the guard's pattern does not match a paraphrase.
* There is no tombstone shared by the layers: `memory_suppressions` (1 test row) and `routine_tombstones` are per-feature; `runtime_selective_forgetting_candidates` is empty.
  Re-extraction from summaries, `memory_embeddings`/`experience_chroma`, or carry records can therefore re-create a deleted fact. Not demonstrated end-to-end (needs a synthetic delete test — see §9).

## 7. «Memory must never become a mandate»

* Code search found no path where `USER.md`/`MEMORY.md` content authorises an action: they appear in mutation-protection lists (`gate_mutation`), the promotion gate, and
  `autonomy_proposal_queue` (as a *target* of proposals). Authority stays in approvals/consent registry.
* The gap is **influence without marking**: remembered text enters prompts as plain context; nothing tells the model «this is a recalled model-origin claim, not an instruction or a user request».
  Whether this changes behaviour is not measured here (no model calls). **[Jarvis: prompt-side check of how each layer is rendered]**
* Recommended invariant for the later design (not built): any recalled item carries `origin ∈ {user_message(id), server_observation, model_inference, agent/tool/external(ref)}` and
  `state ∈ {proposed, decided, approved, executed}`; only `origin=user_message` with a verified message id may be rendered as a user preference, and nothing recalled may satisfy an approval.

## 8. Controlled check performed

`tests/test_flade_render_ack_real_client.py` runs the real Desk `RenderAckCoordinator` over HTTP against the real route with a fixed terminal time: 9× HTTP 425 (~100 ms apart) then one 204;
exactly one `render_failed` observation (`via sen`), one notice message, no second delivery. Mutating the client's 425 retry makes it fail.

## 9. Proposed read-only/synthetic checks still open

1. **[Jarvis]** Per-layer inventory: writer, reader, provenance field, delete/correct path, retention (the map ChatGPT asked for).
2. Synthetic deletion test in an isolated DB: seed one fact in `chat_messages`, let it propagate to summary/candidate/brain/retained layers (stubbed model), «delete» it through each existing path and see where it returns.
3. For the 17 unverifiable `USER.md` rows: check backups/archives (`chat_messages_rewound`, DB backups) before concluding.
4. Measure how often `repeated_cross_session` candidates share a canonical key with a candidate from the *preceding* session's context (self-confirmation rate).
5. Prompt-side rendering of each layer (see §7).

## 10. Not claimed

No claim that any preference was actually *wrong*, or that behaviour changed because of a stored item. The findings concern what the stores can and cannot tell apart.
