# Memory provenance and presentation preferences — joint evidence report (Opus draft, task side-a16492167e)

Status: **draft, read-only investigation, no implementation.** Mandate: Bjørn's confirmation relayed via ChatGPT (26/12-2026), confirmed by Bjørn in session.
Jarvis adds his layer map and counter-tests; sections marked **[Jarvis]** are left open for him. Production was only read (`mode=ro`); nothing was changed,
no model was called, no flag was touched. Numbers are from CT105 on 26/12-2026.

## 0. Summary of findings

1. **The system does not record who said a thing.** Provenance is a *label chosen by the model*, not a fact recorded by the server. Where a layer has a
   provenance field at all, it is written by the same model whose claim it certifies.
2. **A user-authority label can be obtained without user evidence.** Measured: 2 of 1,394 applied `USER.md` preferences come from Opus's own test prompts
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
* `USER.md` applied: 1,394 `explicit_user_statement` (point-in-time 26/12; 1,393 at the earlier A1 run — the count grows as consolidation runs), 37 approved; **0** `runtime_inference`/`explicit_assistant_confirmation` ever applied to `USER.md`
  (86 and 25 stay `proposed`). `MEMORY.md` is different: 40 `explicit_assistant_confirmation` entries are applied.
* Of the 1,394: 2 after test prompts, 25 with no user message in the 30 minutes before the candidate was written, 17 in sessions without stored messages. The 25 are **unresolved**, not evidence of invention; A2 matches *any* test prompt in the window, not necessarily the one that triggered the candidate.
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
  Whether this changes behaviour is not measured here (no model calls).

  **[Jarvis] Prompt-side check — how each layer is rendered (measured 26/12-2026, code reading in `core/services/`):**

  | Layer | Rendered by | Marking in the prompt |
  |---|---|---|
  | `USER.md`, `MEMORY.md`, `SOUL.md`, `IDENTITY.md`, `STANDING_ORDERS.md` | `prompt_contract.py` stable identity block (line ~552) | **none** — plain file text, no origin, no «recalled» tag |
  | `MEMORY.md` relevance selection | `prompt_contract.py` `_workspace_memory_section` (line ~1085) | **none** — 2–3 sections, no provenance |
  | recall bundle (brain, FTS, embeddings) | `prompt_sections/memory_recall.py::_visible_memory_recall_bundle_section` | **none** — `recall()` results appended as text |
  | memory group header | `prompt_feedback_tail.py::append_memory_group` | one shared header: «[HUKOMMELSE] — det du husker om dette emne … Brug det når det er relevant; sig det hvis noget her modsiger samtalen.» |
  | daily notes | `prompt_contract.py` `read_daily_memory_lines` / `read_recent_daily_memory_lines` | **none** |
  | session summaries / previous sessions | `session_distillation.build_previous_session_summaries` (3 newest) | **none** |

  The single header is the only marking, and it is **layer-agnostic**: it says the same thing about a user message, a model inference and a
  tool result. It also tells the model to *use* the content and to *contradict the conversation* with it — i.e. it grants the recalled text
  argumentative weight without ever saying where it came from. `context_proveniens.marker_memory_i_kontekst` records that memory was injected
  (a counter for telemetry), not what kind of memory it was. So the gap is confirmed at the prompt side: **influence without marking**, and
  the one marking that exists is a use-instruction, not a provenance label.
* Recommended invariant for the later design (not built): any recalled item carries `origin ∈ {user_message(id), server_observation, model_inference, agent/tool/external(ref)}` and
  `state ∈ {proposed, decided, approved, executed}`; only `origin=user_message` with a verified message id may be rendered as a user preference, and nothing recalled may satisfy an approval.

## 8. Controlled check performed

`tests/test_flade_render_ack_real_client.py` runs the real Desk `RenderAckCoordinator` over HTTP against the real route with a fixed terminal time: 9× HTTP 425 (~100 ms apart) then one 204;
exactly one `render_failed` observation (`via sen`), one notice message, no second delivery. Mutating the client's 425 retry makes it fail.

## 9. Proposed read-only/synthetic checks still open

1. **[Jarvis] Per-layer inventory — DONE (measured 26/12-2026, read-only SQL + code reading).**

   Row counts are point-in-time from `~/.jarvis-v2/state/jarvis.db` (`mode=ro`). «Provenance field» = does the layer record *who said it*.

   | Layer (table) | Rows | Writer | Provenance field | Delete / correct path |
   |---|---|---|---|---|
   | `chat_messages` | — | `chat_message_write.append_chat_message` | `role` (user/assistant) + `run_id`; **no message-id link out** | session delete only |
   | `runtime_contract_candidates` | 3 985 | `end_of_run_memory_consolidation._persist_memory_candidates` | `evidence_class` — **the model's own word**, mapped 1:1 | `status` → `superseded` (1 row) |
   | `USER.md` (file) | 1 394 applied | `candidate_workflow.auto_apply_safe_user_md_candidates` | none in the file itself | overwrite by later apply; no per-line revoke |
   | `MEMORY.md` (file) | 162 applied | same path, `target_file=MEMORY.md` | none | overwrite |
   | `session_summaries` | 29 812 | `session_distillation.generate_session_summary` | **none** — no author field; `decisions_made` empty in **29 812 of 29 812** | none |
   | `private_brain_records` | 376 351 | brain writers (`jarvis_brain`) | **none** — `source_signals` only, no user/model/tool origin | `archive_entry`, `supersede` (dry-run default) |
   | `private_retained_memory_records` | 26 042 | promotion decisions | `source` = `private-promotion-decision…` (self-referential) | none |
   | `memory_embeddings` | 254 526 | embedding index | none | re-extraction re-creates |
   | `experience_episodes` | 2 672 | experience writer | none | none |
   | `runtime_thread_registry` | 438 | `declare_runtime_thread` | `declared_by`, `opened_in_run_id` | `close_runtime_thread` (needs evidence) |
   | `runtime_open_loop_signals` | 193 | `upsert_runtime_open_loop_signal` | `source_kind`, `run_id`, `session_id` | status refresh |
   | `identity_acknowledged_corrections` | 3 | manual | `claim_pattern` (substring match on **output**) | `status` active/superseded |
   | `memory_suppressions` | 1 | test only | — | lifted same second |
   | `runtime_selective_forgetting_candidates` | **0** | — | — | **no deletion path in use** |

   **Copying, measured:** `private_retained_memory_records` 26 042 rows → **15 642 distinct texts**; the top sentence appears **7 171 times**.
   `private_brain_records` 376 351 rows → 213 615 distinct summaries, dominated by `*-carry` types (thought-stream-fragment 70 442,
   self-model-carry 43 398, continuity-carry 34 076, inner-note-carry 31 816, state-snapshot-carry 27 269) — each a restatement of another
   layer's content.

   **Correction does not remove its source, measured:** the acknowledged correction (15/7, «Jarvis never had a sonnet voice») still has
   **32 `private_brain_records`** and **35 `session_summaries`** containing «sonnet» written *after* 15/7 — the latest 18/12 and 24/12.
   The guard filters output by substring; the source stays and can resurface on any paraphrase that misses the pattern.
2. Synthetic deletion test in an isolated DB: seed one fact in `chat_messages`, let it propagate to summary/candidate/brain/retained layers (stubbed model), «delete» it through each existing path and see where it returns.
3. For the 17 unverifiable `USER.md` rows: check backups/archives (`chat_messages_rewound`, DB backups) before concluding.
4. Measure how often `repeated_cross_session` candidates share a canonical key with a candidate from the *preceding* session's context (self-confirmation rate).
5. Prompt-side rendering of each layer (see §7).

## 10. Not claimed

No claim that any preference was actually *wrong*, or that behaviour changed because of a stored item. The findings concern what the stores can and cannot tell apart.

## Appendix A — H2 grounding, reproducible (read-only, answers nxm_0eac786695604de48a38)

Code path (not `remember_this`): `core/services/end_of_run_memory_consolidation.py` (`consolidate_run_memory`, `_normalize_evidence`, `_EVIDENCE_CLASSES`, `_persist_memory_candidates`)
→ `core/identity/candidate_workflow.py::auto_apply_safe_user_md_candidates` (called at `end_of_run_memory_consolidation.py:136` and from `visible_runs_cognitive.py:594`). The class written to the candidate is the model's own
evidence word mapped 1:1 (`explicit→explicit_user_statement`, `confirmed→explicit_assistant_confirmation`, `inferred→runtime_inference`).

All queries run with `sqlite3 "file:$HOME/.jarvis-v2/state/jarvis.db?mode=ro"`.

```sql
-- A1. What reaches USER.md, by class and status
SELECT evidence_class, status, COUNT(*) FROM runtime_contract_candidates
WHERE target_file LIKE '%USER%' GROUP BY 1,2;
-- 26/12: explicit_user_statement/applied 1394 (1393 at the earlier run), /approved 37; runtime_inference/proposed 86; explicit_assistant_confirmation/proposed 25.

-- A2. Applied "explicit" rows whose session has no user message in the 30 min before the candidate
WITH c AS (SELECT candidate_id, session_id, created_at FROM runtime_contract_candidates
           WHERE target_file LIKE '%USER%' AND status='applied' AND evidence_class='explicit_user_statement')
SELECT COUNT(*) total,
  SUM(EXISTS(SELECT 1 FROM chat_messages m WHERE m.session_id=c.session_id AND m.role='user'
     AND m.created_at<=c.created_at AND m.created_at>=strftime('%Y-%m-%dT%H:%M:%S',c.created_at,'-30 minutes')
     AND (m.content LIKE '[Test af%' OR m.content LIKE '[Opus%' OR m.content LIKE '[test%'))) AS after_test_prompt,
  SUM(NOT EXISTS(SELECT 1 FROM chat_messages m WHERE m.session_id=c.session_id AND m.role='user'
     AND m.created_at<=c.created_at AND m.created_at>=strftime('%Y-%m-%dT%H:%M:%S',c.created_at,'-30 minutes'))) AS no_user_msg_30min,
  SUM((SELECT COUNT(*) FROM chat_messages m WHERE m.session_id=c.session_id)=0) AS session_without_messages
FROM c;
-- 26/12: 1394 | 2 | 25 | 17
```

Classification the report uses (as GPT asked), with what the data supports:

| Category | Definition used | Count | Basis |
|---|---|---|---|
| **Test origin** | the preceding user message in the same session is a test-driver prompt (`[Test af …]`) | **2** (both presentation-related, 24/12: «Flader via værktøj, ikke håndskrift», «Flade-levering») | A2 column 2; session messages `chat-35c16a20…`, `chat-9f26d357…` |
| **Single explicit user wish** | a user message exists in the 30 min before and the content is a plain request | **not separable by SQL** — requires reading each message; no message id is stored | needs [Jarvis]/manual sample |
| **Unresolved — no user message in the 30-min window** | class says «explicit» but no user message exists in the window before the candidate | **25 (no user message in 30 min), of which 17 have no stored messages at all (unverifiable, not necessarily false)** | A2 columns 3–4 |

Sample audit — DONE (Jarvis, 26/12-2026, read-only SQL, no model call):

- **Population:** 1,394 applied `explicit_user_statement` candidates with `target_file LIKE '%USER%'` (point-in-time).
- **Selection:** `random.Random(20261226).sample(population_sorted_by_candidate_id, 40)` — reproducible seed, population sorted by `candidate_id`.
- **Window:** `[created_at - 30 min, created_at]` in the same `session_id`.
- **Compared user message:** the latest `chat_messages` row with `role='user'` in that window (single message, not the whole session).
- **Metric:** number of shared content words between the candidate (`summary` + `proposed_value`) and that user message; ≥2 = overlap, <2 = weak.
- **Result (seed 20261226):** 37/40 have a user message in the window; 17/40 share ≥2 content words; 20/40 are weak; 3/40 have no user message in the window (2 of those in sessions with no stored messages).
- **Reading:** a weak word overlap is **not** proof of misattribution — the user may have phrased the wish differently, or the candidate may be a paraphrase. It only means the claim cannot be confirmed by lexical overlap. The earlier 40-sample (26/12, unseeded, `ORDER BY RANDOM()`) gave 40/40 present, 26/40 overlap, 14/40 weak; both samples agree that presence ≠ statement match.
- **Not claimed:** no single-wish vs. invented split is estimated from this; the 25/17 unverifiable rows stay unresolved.
