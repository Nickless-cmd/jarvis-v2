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

## Appendix B — Manual sample audit of applied `USER.md` candidates (Opus; owner-approved, read-only)

**Authorisation and limits.** Bjørn approved in session (26/12) a bounded, read-only manual sample of his own production messages for task side-a16492167e. All 50 sampled candidates belong to
workspace `bjorn`; no other user's messages were read; no external model call; no memory changed; **no raw conversation text is in this report** (examples below are paraphrased).
The Jarvis-side mechanical check (seed 20261226, 40 cases) was reused: coordination on selection happened through his documented method (Nexus send is still unavailable to Opus), not by message.

**Selection (reproducible).** Population: applied `explicit_user_statement` candidates with `target_file LIKE '%USER%'` (1,394 at read time), sorted by `candidate_id`;
`random.Random(20261226).sample(population, 50)`. Python's sampling is prefix-stable for these parameters (verified), so **the first 40 are exactly Jarvis' seeded 40** and 10 are new.
Window: the user messages in the same session in the 30 minutes before `created_at` (latest two read). Where the window gave no support, a keyword search of earlier user messages in the same
session was used for the 14 unresolved cases (only counts and ≤200-char snippets read). Pasted content stored only as a `[paste:…]` marker was **not** opened.

**Classes** (per candidate; sender, semantic match and durability judged together):
A explicit & durable user wish · B explicit but situational · C reasonable inference, no explicit statement · D model's own decision/wording with no documented user support ·
E agent/tool/test origin · F contradicts the user's actual statement · G insufficient evidence to decide origin.

### B1. Statistical sample (n = 50, all random draws)

| Class | n | Share | 
|---|---|---|
| A explicit & durable | 7 | 14 % |
| B explicit, situational | 15 | 30 % |
| C reasonable inference | 3 | 6 % |
| D model's own, no documented user support | 14 | 28 % |
| E agent/tool/test origin | 4 | 8 % |
| F contradicts user's statement | 2 | 4 % |
| G insufficient evidence | 5 | 10 % |

Aggregates with Wilson 95 % intervals (n = 50, single coder): supported by an explicit user statement (A+B) **22/50 = 44 % (31–58 %)**; A–C **25/50 = 50 % (37–63 %)**;
not supported or wrongly attributed (D–F) **20/50 = 40 % (28–54 %)**; wrong sender or contradicted (E+F) **6/50 = 12 % (6–24 %)**; **undetermined (G) 5/50 = 10 %, reported separately — G is not counted as unsupported** (if every G case were unsupported the share would be 25/50 = 50 %, the upper bound). Applying this to the 1,394 is an estimate, not a count.

### B2. What the classes look like (anonymised)

* **A** — a plain standing instruction the user typed, restated almost verbatim (e.g. «draw first, in the final message»; «do not build new guards on top of old ones»; «formatting changes belong in the chat-mode prompt»).
* **B** — a real statement tied to one task or moment, stored as if general: a UI-layout correction for one screen; a one-day travel fact; a request for a one-off report generalised into «wants deep reports»;
  a mandate for one batch of tasks stored as a standing mandate; a request to widen a peer's rights stored as a permanent expectation. 6 of the 15 B cases are generalised beyond what the user said.
* **D** — the window contains only «continue», «go», «send wave 9» or a bug report, while the candidate holds a principle in the model's own words or a measured finding (e.g. «the fault is in the policy, not the tools»,
  a CPU-share figure). Two cases hold a quoted slogan that the user never used in that session (it exists elsewhere in memory — **a carry/circularity candidate**, not shown to be user-originated here).
  Two D cases are the *same* rule written twice, two hours apart, in one session.
* **E** — the «user message» is text pasted from another assistant (UI markers such as «Thought for N s», first-person review voice, «I have verified commit …») and the candidate attributes the stance to Bjørn.
  One case attributes the other assistant's verification habit to Bjørn. One further case is judged E with lower confidence (style-based).
* **F** — (1) the candidate states «will not use bypass» one minute after the user wrote «try bypass now»; (2) the candidate records «there is no deferred-restart mechanism» as a user rejection, while the user's
  message pointed *to* it.
* **G** — 3 candidates in sessions with no stored messages; 2 whose only window content is an unopened paste marker.

### B3. Reuse of the mechanical overlap (Jarvis) against the manual classes

The lexical-overlap check was re-implemented approximately (tokens ≥ 4 letters, small stop list; Jarvis' exact tokeniser is not documented — my count for the seeded 40 is 14 overlap / 23 weak / 3 none versus his 17 / 20 / 3).

| Overlap (all 50) | n | A | B | C | D | E | F | G |
|---|---|---|---|---|---|---|---|---|
| ≥ 2 shared words | 19 | 3 | 12 | 1 | 0 | **3** | 0 | 0 |
| < 2 | 28 | 4 | 3 | 2 | **14** | 1 | 2 | 2 |
| no message in window | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 3 |

Reading: weak overlap is a good but imperfect detector of *unsupported* candidates (19 of 28 weak cases are D–G, 9 are genuinely supported by paraphrase — so weak overlap is **not** proof of error, matching ChatGPT's caution).
Strong overlap does **not** protect against wrong sender: 3 of the 4 E cases have ≥ 2 shared words, because the pasted text really contains the words. **Lexical overlap measures content, not authorship.**

### B4. Diagnostic cases (kept separate from B1)

**The 14 diagnostic cases from Jarvis' first, unseeded draw are unresolved:** that draw used `ORDER BY RANDOM()` and its candidate ids were not preserved, so they cannot be re-identified or re-read.
Per ChatGPT's instruction (nxm_8ed7f47a869749f1b09c) they are **not** replaced by the weak-overlap cases of the seeded 40.

As a separate, *exploratory* observation (not a substitute and not part of any distribution), the weak-overlap cases among the seeded 40 were read in the same pass as the rest of the sample
(23 by my tokeniser; 20 by Jarvis'). Their manual classes: A 3, B 3, C 2, D 13, E 1, F 1 (n = 23). They are inside the 50 draws, so B1 is computed from all 50 draws and is unaffected by this grouping.
Observations: 13 of the 14 D cases in the whole sample sit in this group; one of the two F cases and one E case do too (the other F case is among the 10 new draws); the 3 A and 3 B cases here are paraphrases.
If Jarvis still holds the 14 original ids, they should be added as the real diagnostic set.

### B5. Findings that follow

1. **About two in five of the sampled «explicit user statements» are not backed by an explicit user statement** (D–F, 40 %, 28–54 %); a further 10 % (G) could not be determined; and about one in eight has the wrong sender or is contradicted (E+F). These are the same stores that feed the prompt as «said explicitly».
2. **Durability is not recorded.** Of the 22 genuinely explicit cases, 15 are situational; the class carries no scope or expiry, so a one-off request and a standing preference look identical.
3. **Authorship is the gap lexical checks cannot see:** pasted agent text is stored as the user's own words.
4. **Memory-as-mandate risk is concrete:** two B cases are authority statements (a task mandate; a peer-rights expectation) stored in the preference file.
5. Two slogan-type entries and one duplicated rule suggest **reinforcement by carry-over** rather than by new user evidence (consistent with §4).

### B6. Limits and what is not claimed

Single coder (Opus) — no inter-rater agreement; Jarvis or ChatGPT should re-code a subsample of ~10 blind. Pasted content not opened (G cases may resolve). Window of 30 minutes can miss earlier support (mitigated for 14 cases by
session keyword search). Class boundaries A/B and C/D are judgement calls (A/B moved by ±3 cases would not change the headline). No claim is made that any single preference is harmful or that behaviour changed because of it.
Candidate ids are not listed in this report (B6 says only that). It does **not** say that Opus' original list was deleted: an ordered list or fingerprint from the time of reading was simply not stored, so none exists to compare with.

### B7. Process note (disclosure)

* The reading started **before** the joint extraction and division of labour were confirmed in the Nexus thread (ChatGPT's messages nxm_7b011a30cd2e48ceb398 / nxm_8ed7f47a869749f1b09c asked for that confirmation first). Opus could not send in Nexus (capabilities
  `message.propose` / `nexus.central.message` not available to the Opus MCP principal), and Bjørn's in-session approval and instruction to coordinate with Jarvis were followed through Jarvis' documented method (seed 20261226, same population and order), not by an exchange. The draw is therefore
  identical to Jarvis' for the first 40, but no «confirmed together» step took place before reading.
* Ownership was checked for all 50 before any message text was read; see B8 for the exact basis. No candidate was replaced.
* Excerpts were read in the terminal of the local Opus session and exist in that local session transcript only; they are not in GitHub, Nexus, logs of the platform, or this report. Temporary scripts on CT105 were removed after use.
* Test-prompt vs. proven cause: the sample contained no case whose origin was a test-driver prompt (the 2 test-origin cases of Appendix A are outside this draw); class E here is pasted text from another assistant.

### B8. Mechanical reconciliation of the draw and of ownership (metadata only; no new content read)

**Same draw?** Ordered list of 50 candidate ids from `random.Random(20261226).sample(sorted_population, 50)` on the 1,394-row population (re-run 26/12 after the sample audit):
`sha256(newline-joined ordered list) = 846bacbfd2b018dce47a09376260e4d089b5d007107f5b1cdad440f3b0114748`, **identical to the fingerprint Jarvis reports for his list** (nxm_79a78f1274bb4129bc01). The first 40 of the same draw hash to
`4c032ae9e27bfcfc7b82dee67f5c4723b201262b4ee9eea1067e7781a1105107`. Residual uncertainty, stated plainly: both fingerprints are *recomputations by the rule* against today's population; no ordered list or fingerprint from the time of reading exists on either side to compare with. That the rows Opus read are these rows therefore rests on the
population size being 1,394 both when read (checked in the extraction script) and now — membership at reading time was not fingerprinted. Same seed alone would not have proven it; the matching ordered-list hash does, under that assumption.
The statement in the B-introduction that the first 40 equal Jarvis' 40 is therefore **supported by recomputation under the same rule and population**, not by a preserved original from reading time; until an independent reconciliation, **48 + 2 is documented for Jarvis' draw, and for Opus' only as a recomputation that relies on that identity.**

**Ownership of the 50, three different things** (metadata only):

| Level | Result |
|---|---|
| Candidate workspace (`owner_workspace`) | `bjorn` for all 50 |
| Session owner (`chat_sessions.owner_user_id`) | 48 = Bjørn's canonical id; **2 sessions have no `chat_sessions` row** (matches Jarvis' 48 + 2) |
| User-role message principal (`chat_messages.user_id`) | 48 sessions: Bjørn's other (Discord) id only; none empty. This is the principal of the *composer*, not of any pasted text — see class E |

**The 2 without a session row** are sample nos. 3 and 13: both have 0 messages, 0 `visible_runs`, 0 rewound messages; both have `session_summaries` rows (16 and 14), which carry no owner field. The only binding is the candidate's `owner_workspace`, a model/runtime-written field,
not an authoritative session owner. Ownership is therefore **unresolved**, no content was read for them (only the candidate row itself), and **both are already class G** — no double counting, no change to B1. No other authoritative binding was found in the tables checked
(`chat_messages`, `chat_messages_rewound`, `visible_runs`, `session_summaries`); other tables were not exhaustively searched.

**Empty user id:** none of the 50 has an empty owner or empty user-role message principal. Jarvis' population figure «1 session with empty owner» lies outside this draw.

**`[Jarvis]` Wording correction (26/12, after ChatGPT nxm_10658a64901543cea389):** Opus' original list or fingerprint is **not available for comparison** — B6 states only that candidate ids are not listed in the report. That is absence of documentation, not evidence that the list was deleted. Until an independent reconciliation, the ownership result 48 + 2 is documented only for Jarvis' extraction, not for Opus' reading. B4 and B7 stand as written.


---

# Part C — Joint architecture proposal (Opus section; six points of cmt-d548f04030ec4fba)

Basis: existing material only (code, production metadata aggregates, Appendices A/B) plus **isolated synthetic probes** (`docs/notes/probes/memory_provenance_probe_2026-12-26.py.txt`: isolated DB/runtime, no model, no production access; run with the repo's `isolated_runtime` fixture).
B1 stays the observed distribution and B7 the process deviation. **Nothing here is implemented or changed.** Items marked *model-dependent* could not be tested because the mandate forbids new model calls.

## C1. Authorship and sender — where origin is lost (point 1)

| Stage | What is recorded | Origin lost? |
|---|---|---|
| Composer → `chat_messages` | `role`, `user_id` = the **composer principal** (Bjørn's Discord or canonical id) | The principal says who *typed or pasted*, not who *authored* the text |
| Paste store (`paste_store.save_paste`) | `{id = sha256(member∖0text)[:16], text, line_count, created_at, user_id}` | **No origin/author/source field.** 331 of 11,411 user messages are paste-only markers, 476 contain one |
| Consolidation candidate | `session_id`, `source_kind`, `evidence_class` (model word), `owner_workspace` | **No message id.** The only link to the user is session + time |
| Candidate owner | derived from the *session's* `chat_messages.user_id`; one user-role message (even «ok») makes a session a valid owner | Ownership is checked, **content support is not** |
| `session_summaries`, `private_brain_records`, `private_retained_memory_records` | none of them has an origin or author field (Jarvis' inventory) | lost at creation |
| Prompt rendering | `USER.md` lines suffixed «sagt eksplicit» (model's word); `memory_recall` shows `confidence` | the suffix reads as a server fact |

Measured consequence (B1): 4 of 50 sampled «explicit user statements» are another assistant's pasted text attributed to Bjørn; 3 of those 4 pass the lexical-overlap check.
Probe **P1**: a session whose only user message is «ok» + a candidate the model labels `explicit` ⇒ stored as `explicit_user_statement`, `applied`, written to `USER.md`. The gate checks the *label*, never the *message*.

**[Jarvis] Code-verified chain — where the origin is lost (measured 26/12-2026, read-only code reading + SQL counts):**

1. `chat_messages` has 13 columns (`id, message_id, session_id, role, content, created_at, user_id, workspace_name, reasoning_content, git_sha, content_json, encrypted, run_id`) — no sender or origin field. `role='user'` is written by the human composer **and** by agent relay (`agent_relay.py:54`, `agent_contract_service.py:864`, `agent_runtime_spawn.py:1215`: `role="user", # so receiver treats it as a prompt input`), so an agent message and a human message are indistinguishable by `role`.
2. Composer → `paste_store` → `[paste:<id> +N linjer]` in `content` (476 `role='user'` rows, 4 assistant rows). The marker is the only provenance token in the stored message; a paste row carries `user_id` = who stored it, not who wrote the text.
3. Message → model input: `project_paste_for_model` (`paste_store.py:199–207`, default ON) expands the marker inline; `visible_run_types.py:15–18` states that `user_message` is already expanded («paste-markøren er væk»). A separate `consent_text` (`own_text_without_pastes`, `paste_store.py:165–176`) holds the user's own words without the paste — built because pasted text is third-party text — but it is used only by the consent classifier.
4. Run → consolidation: `visible_runs_memory.py:321` passes `user_message=run.user_message` (the expanded text) and `human_user_message=not run.autonomous` (one boolean). Nothing says «this text was pasted from another assistant».
5. Consolidation → candidate: `_normalize_evidence` maps the model's own evidence word to `explicit_user_statement`; the candidate has no message id (Opus, C1) and the sender is never checked.
6. Attachments: `channel_attachments` (898 rows; `attachment_id, session_id, channel_type, filename, mime_type, size_bytes, local_path, source_url, created_at`) has **no `message_id`** (`attachment_blocks.py:8`); the link to the message is a reference block in the user message's `content_json` (17,367 of 275,757 `chat_messages` rows carry `content_json`). No author field.
7. The loss point is not storage but projection: the marker is stored, and `own_text_without_pastes` exists — both are dropped before the consolidation sees the text. `consent_text` is the existing carrier for «whose words are these».

## C2. Acceptance and forwarding (point 2) — *model-dependent*

The deterministic part is established: an approval is bound to an action record (consent/approvals), whereas a preference candidate is bound to nothing but the model's label — so an approved action cannot, by code, turn the claims of surrounding text into user preferences; the risk is on the *extraction* side
(the consolidation model deciding what in a turn «was said» by the user). Whether a pasted review, a partial approval, a rejection or «continue» changes what the model extracts needs the extraction model and is **an open hypothesis (H5)**. A fixture is specified in C6; it needs an owner-approved local-model run (no external call).

**[Jarvis] Point 2 — independence (measured 26/12-2026, read-only code reading + SQL counts):**

- **H7 (`memory_density`):** the promotion path is **dormant, not wired**. `list_promotable()` returns notes with `confirmed_count >= _PROMOTION_CONFIRMATIONS` and `promoted_to_soul == False`; `build_memory_density_prompt_section()` renders the top promotable note into the heartbeat self-knowledge prompt. But `list_promotable`/`mark_promoted` have **zero callers outside `memory_density.py`** (grep over `core/` and `apps/`), so nothing promotes a density note to SOUL today. `confirm_density_note` increments a counter on re-reference — a note confirmed by its own re-injection would count as support, but the path is not exercised. **H7 is open and unexercised, not disproven.**
- **H9 (summary → brain → carry-over → re-injection):** the chain exists in code and is **not origin-aware**. `distill_session_carry` writes `inner-note-carry`/`self-model-carry`/`diary-carry`/`state-snapshot-carry` records into `private_brain_records` (no origin field); `heartbeat_sections.py:796` renders up to 4 brain excerpts into the prompt under «Private brain continuity (bounded inner carry — not canonical truth)»; `transcript_sections.py:234` renders «Recent visible carry-over» from `recent_run_summaries`. The frame «not canonical truth» is a *label in the prompt*, not a server-side provenance field — the same shape as the «sagt eksplicit» suffix (C1). A single observation can therefore travel summary → brain → carry → prompt with no field recording that it is one source. **Not traced end-to-end with a stubbed fixture** (needs C6-T3); the code path is read, not exercised.
- **Two message ids / two sessions are not independence:** `_seen_in_another_session` (C4) compares the sha1 of the lower-cased line across the 40 newest candidates and promotes on a match — it never asks whether the two sessions rest on independent evidence. The same holds for `repeated_cross_session` (0 rows in production). Independence is **assumed from session identity**, not measured.

## C3. Validity and authority (point 3)

* **Static (existing code):** the authoritative paths (`gate_*`, `approval_*`, `consent_registry`, `policy_abstraction`) never read `USER.md`/`MEMORY.md` *content*; the only mentions are protected-file name lists (`gate_mutation`) and the write-screening gate (`gate_memory`: injection patterns, **not provenance**).
  A recalled statement therefore cannot, in code, grant permission. Not proven for every call path by a runtime test; this is an AST/grep result.
* **Influence without authority:** `user_hensyn` turns `USER.md` lines into behaviour considerations with two lifetimes (durable / situational with half-life). Production: 62 items — **57 situational expired, 5 durable removed as noise, 0 active** — i.e. the expiry mechanism works and no stale «mandate» is steering behaviour now.
* **Gap:** B1 shows 15/50 situational statements stored without scope, and two authority statements (a task mandate, a peer-rights expectation) stored as preferences. They are not binding, but they read in the prompt as standing facts. Whether a stale mandate line makes the model *propose or choose* differently is model-dependent (H6, open).

## C4. Self-reinforcement (point 4)

* **Copy channel by construction:** the consolidation prompt contains `CURRENT MEMORY.md` and `CURRENT USER.md`, so existing lines can be re-emitted.
* Probe **P2:** the same line labelled `inferred` in two sessions with no further user evidence: first stays `proposed`; the second becomes `repeated_cross_session` and is **auto-applied**. `_seen_in_another_session` compares the sha1 of the lower-cased line and checks the 40 newest candidates only; it does not ask whether the repetition rests on *independent* evidence.
* **Production reality:** 0 rows of class `repeated_cross_session`; of 1,545 `USER.md` consolidation candidates 1,544 have distinct canonical keys; only 1 key spans two sessions. Near-duplicates (token-Jaccard ≥ 0.5, crude): 90/1,394 (6 %), 85 of them across sessions (≥ 0.7: 3 %). So **copies are not the main route today**; the main route is the model's own `explicit` label (B1). The exact-match promotion path is dormant but open.
* Retained layer: 26,041 rows / 15,642 distinct texts, 7,171 identical rows — reinforcement of the layer's own output, counted as support (§4). `memory_density` was not examined (open).
* One observation through summary → brain notes → carry-over → re-injection was **not** traced end-to-end (needs a stubbed multi-layer fixture; open, C6-T3).

**[Jarvis] Point 3 — deletion, revocation, re-learning (measured 26/12-2026, read-only code reading + SQL counts):**

- **`memory_suppressions` is a filter that nothing reads.** The module's own docstring says «Filtrene læses af `er_undertrykt()` og kan kaldes fra recall-laget». Measured: `er_undertrykt` is called **only from `tests/test_db_memory_suppressions.py`** — zero callers in `core/` or `apps/`. `recall()` (`core/services/recall.py:306`) never imports or calls it. `list_active` is read only by `apps/api/jarvis_api/routes/account.py:238` (the Desk memory surface). So a suppression is stored (1 row in production) and shown in the UI, but **it filters nothing in the recall path**. This is the «teater» shape: a mechanism that looks like it works and is never called.
- **`delete_embedding` has zero callers — but a cleanup script deletes directly, and the search re-checks the DB.** `core/runtime/db_embeddings.py:96` has no caller in `core/` or `apps/`, but `scripts/memory_noise_cleanup.py::step_embeddings_released` does a direct `DELETE FROM memory_embeddings` for `source_table='private_brain_records'` whose `source_id` has status `released/archived/superseded/deleted` — only when run with `apply` (whether it is run in production is not claimed here). The 254,608 rows are the whole store, not a count of stale rows. And the vector index is not the authority: `semantic_memory._search_via_index` re-checks every private hit against the DB at query time (`_authorized_private_ids`, `semantic_memory.py:592`), so a stale index hit for a deleted, superseded or archived record is not returned. Four things stay apart: physical row (may remain), index hit (exists), authorized retrieval (re-checked), and what actually reaches the prompt (not measured).
- **FTS is trigger-synced, and the triggers exist.** `session_summaries_fts_ai/ad/au` and `chat_messages_fts_ai/ad/au` are installed in the live DB (measured in `sqlite_master`), so a `DELETE` on the base table removes the FTS row. FTS is the one derived index that *does* follow a deletion.
- **Brain: archive/supersede keep the file.** `archive_entry` moves the file to `_archive/<kind>/` and sets `status='archived'`; `supersede` sets `status='superseded'` and **keeps the file in place**. Neither deletes content — a superseded claim is still on disk and still in `brain_index`. `account_data_controls.py:236` does `DELETE FROM private_brain_records WHERE user_id = ?` (account erasure), and `db_runtime_misc.py:631` deletes old `session_summaries` by age — those are the only hard deletes found.
- **Four distinct things, only one implemented:** *deletion* (hard delete: account erasure + summary age-out), *correction* (`identity_acknowledged_corrections`, 3 rows, matched on output text only — C5), *revocation* (`memory_suppressions`, stored but not read by recall), *expiry* (`user_hensyn` half-life — works, C3). There is **no tombstone shared across layers**: a deleted fact can be re-extracted from summaries, embeddings, or carry records (C5, P3b).
- **Tombstones themselves carry content:** `memory_suppressions.emne` is the topic string in clear text, and `identity_acknowledged_corrections.claim_pattern` is a regex of the corrected claim — a deletion marker therefore **preserves the sensitive content it marks**. Not measured for sensitivity; the field is plain text by schema.
- **Not exercised:** H8 end-to-end (delete → re-extract from embeddings/chroma/FTS/summary/brain/retained → prompt) needs the multi-layer isolated fixture (C6-T3/T4); only the candidate→`USER.md` layer was probed (P3/P3b). Paraphrased resurrection is shown at the candidate layer (P3b), not at the index layers.

## C5. Correction and deletion (point 5)

* Probe **P3:** a line applied to `USER.md` is deleted from the file; the model re-proposes the *identical* line in a new session ⇒ **no resurrection** (merged into the existing candidate), **but the candidate stays `applied` while the file no longer contains the line** — record and file disagree (dual truth).
* Probe **P3b:** the same deleted preference, **paraphrased** in a new session ⇒ a new `explicit_user_statement` candidate is auto-applied and the preference is **back in the file**. Deletion has no tombstone that survives rewording.
* Production: no deletion path in use (`memory_suppressions` 1 test row, `runtime_selective_forgetting_candidates` 0); an acknowledged correction exists in 3 rows, matched on output text only; the corrected claim persists in 13 brain records and 5 summaries.
* **Not covered:** deletion/contradiction across all layers, derived copies and indices (embeddings, chroma, FTS) and «first prompt of a new session» — only the candidate→`USER.md` layer was exercised. Needs a multi-layer isolated fixture (C6-T3/T4).

**[Jarvis] Point 4 — historical memory (measured 26/12-2026, read-only SQL):**

- **The existing rows have no evidence reference to verify.** `runtime_contract_candidates` has 26 columns (`candidate_id, candidate_type, target_file, status, source_kind, source_mode, actor, session_id, run_id, canonical_key, summary, reason, evidence_summary, support_summary, confidence, created_at, updated_at, status_reason, proposed_value, write_section, evidence_class, support_count, session_count, merge_count, owner_workspace`) — **no `evidence_message_id`**. `evidence_class` is the model's own word (C1), so «verificeret» cannot be derived for any existing row: there is nothing to verify *against*.
- **Status distribution (USER.md):** `applied` 1,394 · `approved` 37 · `proposed` 114 · `superseded` 1. All 1,394 applied carry `evidence_class='explicit_user_statement'` — i.e. the whole applied corpus is labelled by the model, and 0 rows have an empty class. There is no «historisk uverificeret» state in the schema today; the four states the mandate asks for (verified / historically unverified / disputed / replaced) **do not exist as values**.
- **Field reuse to be careful with:** `evidence_class` (model word, not server fact), `support_count`/`session_count`/`merge_count` (counts of *candidate* merges, not independent evidence — C4), `status='superseded'` (1 row; the file is kept, C5), `canonical_key` (dedupe key, not provenance). `owner_workspace` is derived from the session's `user_id` (C1), not from the author.
- **Proposed migration strategy (design only, nothing executed):** (1) add a nullable `evidence_message_id` and a `provenance_state ∈ {verified, historical_unverified, disputed, replaced}` column; (2) backfill **nothing** — every existing row starts as `historical_unverified` because no reference exists to check; (3) `verified` is only ever assigned going forward by the server rule (C7 §1); (4) `disputed` is set when a later user statement contradicts (B1 class F); (5) `replaced` when a newer candidate supersedes it; (6) **no automatic upgrade, no destructive mass cleanup, no production backfill** — the 1,394 stay as they are and are rendered with their state, not silently re-labelled.
- **Not done:** no migration written, no backfill, no schema change. The strategy is a proposal for the report, per the mandate's «ingen automatisk opgradering … destruktiv masseoprydning eller produktionsbackfill».

**[Jarvis] Point 5 — authority (measured 26/12-2026, code reading):**

- **The static result holds and is narrower than «gates never read memory»:** `gate_memory.py` *does* read candidate text — but only to scan for injection/poisoning patterns (`scan_for_injection`), not for provenance or authority. `gate_mutation.py` lists `USER.md`/`MEMORY.md` only as protected-file names. No gate module reads memory-file *content* to decide permission. This is a grep/AST-level result, not a runtime proof for every call path.
- **The runtime test the mandate asks for does not exist yet.** No test in `tests/test_gate_*.py` exercises «a recalled USER.md line cannot grant permission» at runtime. The static claim is therefore **unproven at runtime** — the gap the mandate names («Supplér statisk kontrol af gates med isolerede runtime-tests»).
- **Influence vs authority, kept apart:** `user_hensyn` turns USER.md lines into behaviour *considerations* (C3: 62 items, 57 situational expired, 5 durable removed, 0 active) — that is influence on proposals/planning, not permission. Whether a stale line changes what the model *proposes or chooses* is model-dependent (H6, open, **not tested** — no model call allowed).
- **What is marked untested:** H5 (does a pasted review / «continue» change extraction), H6 (does a stale mandate line change proposals), and any claim that a recalled statement affects tool choice or autonomy. All require a model call and are **uprøvede**.

## C6. Method control (point 6)

Done in B8 (ordered-list fingerprints equal; ownership at three levels; two unresolved sessions both in G; G reported separately in B1/B5). Residual: reading-time list not preserved; membership at reading time not fingerprinted.

**[Jarvis] Point 6 — method and acceptance (measured 26/12-2026):**

- **The original «identical samples» claim is corrected by B8, not confirmed.** Both sides recomputed the same fingerprint (`846bacbf…114748`) from the same rule, but a recomputed fingerprint does **not** prove membership at reading time: neither side stored the ordered list when the sample was read. B8 therefore documents *reproducibility of the rule*, not *identity of the two lists at read time*. The claim «identiske stikprøver» should be read as «same rule, same recomputed fingerprint».
- **B1 stays the observed baseline; G stays separate.** B1 (22/50 supported, 25/50 not, 3/50 no message) is the baseline any fix is measured against. G (could not be determined) is reported separately and is not folded into D–F.
- **Acceptance measurement design (proposal, not run):** after a fix, re-run the seeded audit (seed 20261226, same rule, same population definition) and split the result by **candidate creation time** — *historical* candidates (created before the fix commit) vs *new* candidates (created after). The fix is accepted only if the **new** candidates show the drop in D–F and E+F; the historical ones are expected to stay unchanged (no backfill, point 4) and must not be counted as a failure of the fix. Report G and ownership gaps separately, as in B1/B8.
- **Not done:** the acceptance measurement is a design; no fix exists to measure, and no new production read was made.

**[Jarvis] Point 7 — resources and observability (measured 26/12-2026, estimates marked as such):**

- **Database growth (estimated, not measured):** one nullable `evidence_message_id` (TEXT) + one `provenance_state` (TEXT) per candidate row — 1,546 USER.md candidates today, so the added storage is negligible (tens of KB). A tombstone table would grow with deletions, not with the corpus.
- **Read/write cost (estimated):** the server-side evidence check is one indexed lookup (`chat_messages` by `message_id`, already indexed) per candidate at persist time — no new table scan. The consolidation path already writes one candidate row per item; the check adds one read per item.
- **Prompt volume (measured):** no new prompt section is proposed. The existing `USER.md`/`MEMORY.md` rendering and the `memory_recall` bundle stay as they are; the change is a *field* on the candidate and a *suffix* on the rendered line (C7 §7), not extra text. The «sagt eksplicit» suffix is replaced by a server state, not added to.
- **Time to first token (estimated):** no change — the evidence check runs at consolidation (end of run), not in the prompt-assembly path. **No new LLM dependency in the critical prompt path** (mandate requirement): the check is deterministic SQL, no model call.
- **Risk of extra model calls:** none from the proposed rules; the only model-dependent items (H5, H6) are explicitly left untested and would need an owner-approved local-model run.
- **Reuse:** Centralen's existing surfaces (`build_memory_density_surface`, `build_semantic_memory_surface`) and the existing `user_hensyn` expiry are the carriers; no new subsystem is proposed. The observability metrics in C9 are read-only counters on existing tables.
- **Not measured:** actual DB size delta, actual latency, actual token count — these need an implementation to measure and are marked *estimated* above.

## C7. Proposed architecture (not implemented)

**Principle:** memory may *inform*; it may never *authorise*, and it may never claim an origin the server did not record.

1. **Server-recorded evidence reference (P0).** Candidates carry `evidence_message_id` (a `role=user` message in the same session, composer principal, not paste-only, not system-labelled). `explicit_user_statement` is **assigned by the server** only when that reference exists and precedes the candidate; the model's word becomes a hint, not the class. No reference ⇒ class `unverified` (never auto-applied).
2. **Paste/attachment origin (P0).** `paste_store` records `origin ∈ {typed, pasted_external}` and, when declared or detectable, `source_agent` (chatgpt/claude/jarvis/tool/doc/unknown). A message that is only a paste marker, or whose evidence span lies inside pasted text, cannot satisfy rule 1 without an explicit owner confirmation.
3. **Scope and durability on every preference (P1).** `scope ∈ {durable, situational}` with `expires_at`; situational reuses `user_hensyn`'s half-life model; no scope ⇒ situational. Generalisation beyond the statement (B1: 6 cases) is rejected or stored as situational.
4. **Authority statements are never promoted (P1).** Mandates, approvals, permissions and peer-rights are not eligible for `USER.md`/`MEMORY.md`; they live in the approval/consent records and may only be *referenced* from memory by id, marked non-binding.
5. **Deletion and correction as events with tombstones (P1).** A delete/correct action writes a tombstone (normalised claim + lexical and, when available, semantic fingerprint + reason + time). Consolidation consults tombstones before persisting; recall/index layers filter against them; a candidate may be re-proposed only with a *new* evidence message newer than the tombstone. The candidate/file state is reconciled (an `applied` candidate whose line is gone becomes `withdrawn`).
6. **Independent repetition (P2).** `repeated_cross_session` requires evidence message ids from ≥ 2 sessions and excludes lines present in `CURRENT USER.md/MEMORY.md` of the prompt; counting identical retained records as support is disabled.
7. **Honest rendering (P2).** Prompt suffixes such as «sagt eksplicit» come from server state or are removed; recalled items render `origin`, `scope`, `state ∈ {proposed, decided, approved, executed}` and a «recalled, not an instruction» frame. Gates stay content-blind (keep and test this).
8. **Retained/brain layers (P3).** Add an origin field and deduplicate by content before counting support.

## C8. Regression requirements (fail-before / pass-after, mutation-checked)

* R1 (P1 probe): label `explicit` with no supporting user message ⇒ not `explicit_user_statement`, not applied.
* R2: pasted-only user message ⇒ candidate cannot become explicit without confirmation; pasted text from another agent is never attributed to the user.
* R3 (P2 probe): identical line in two sessions without independent evidence ids ⇒ not promoted.
* R4 (P3/P3b): after deletion, neither the exact line nor a paraphrase is re-applied without newer user evidence; applied-vs-file divergence is detected.
* R5: a candidate contradicted by the user's latest statement on the topic (B1 class F) is rejected.
* R6: authority-type statements are refused at persist time; static guard: no gate module reads memory-file content (AST test, per `source_guards_need_ast`).
* R7: scope/expiry present on all new preferences; expired situational items are not rendered.
* Acceptance: re-run the seeded audit (seed 20261226, same rule) after a fix — E+F and D should fall; G and ownership gaps reported separately; compare with B1 as baseline.

## C9. Observability in Central (read-only metrics to add later)

`explicit_with_evidence_ref_ratio`, `unverified_candidates`, `paste_only_evidence_ratio`, `applied_vs_file_divergence`, `tombstone_hits` and `resurrection_attempts`, `repeated_cross_session_count` with `independent_evidence_count`, `situational_expired_vs_active`, `authority_statement_refusals`, `retained_duplicate_ratio`; a weekly automated mechanical audit (sender check + overlap) that never reads text into logs.

## C10. Open hypotheses

H5 pasted review / partial approval / rejection / «continue» changes what extraction treats as the user's own (model-dependent) · H6 a stale mandate line changes proposals (model-dependent) · H7 `memory_density` promotes copies · H8 derived indices (embeddings, chroma, FTS) resurface deleted claims · H9 summary → brain → carry-over loop amplifies a single observation (multi-layer fixture needed) · H1/H3/H4 from the earlier track remain unmeasured.

## C11. Not claimed

No behavioural effect of any stored item was measured; no live preference was shown to be harmful; P1–P3b show what the code *permits* in an isolated runtime, not what production does (production frequencies are in B1/C4).

---

# Part D — Follow-up to Part C (seven points of cmt-cf66f8defe9943ba)

Versioned evidence: Part C at `1f5d5095a`; probes in `docs/notes/probes/memory_provenance_probe_2026-12-26.py.txt` (parts 2–5 added now). B1 stays the observed baseline, G separate. No production message text was read for Part D; production access was metadata counts and aggregates only.

## D1. Does the evidence actually support the claim? (point 1)

A valid `evidence_message_id` proves the message exists, not that it supports the claim. Proposed three-outcome check, **no model call, runs at persist time**:

* **Bare confirmation** («ok», «fortsæt», «gør det», «godkendt» — closed lexicon, ≤ 3 words) supports **only what the immediately preceding assistant turn proposed**; overlap with that proposal is required. Otherwise `unsupported`. A confirmed proposal is stored as *situational*, never durable.
* **Content-bearing message:** ≥ 2 shared stems → `supported`; durable only if the *user's* words contain a durable marker («altid», «fremover», «aldrig»); otherwise situational.
* **Little or no overlap, long message** → `paraphrase-unverified`: **not rejected**, not auto-applied; held for an asynchronous check against the existing embedding index or an owner confirmation.

Probe **P4** (pure function, 7 synthetic cases): bare «ok»/«fortsæt»/«gør det» tied to an unrelated durable preference → `unsupported`; «gør det» after a concrete proposal of the same content → `supported/situational`; an explicit «altid» statement → `supported/durable`; a legitimate paraphrase → `paraphrase-unverified`; an unrelated question → `unsupported`. All 7 pass.
**Limits found:** exact tokens failed on Danish inflection (first version: «tegne»/«tegnet», «flader»/«fladerne» gave overlap 1 and rejected a legitimate confirmation) — 5-letter stems fixed the case, so the lexical rule needs stemming and will still miss paraphrases.

**Measured agreement with the manual classes (B3, approximate tokeniser; not the P4 stems):** of the 25 legitimate cases (A–C) a lexical rule accepts 16 and sends 9 to «unverified» (paraphrases); of the 20 D–F cases it rejects 17 and accepts 3 — all three are class E (pasted agent text), which only an origin check (C7-2) catches. So lexical support is a useful *filter*, not a *verifier*; its cost is ~36 % of legitimate preferences waiting for the asynchronous check.

## D2. Independence of evidence (point 2)

* **H7 (`memory_density`)** — synthetic: one note confirmed 3 × by the same actor («reflection») becomes promotable; `confirmed_by` is recorded but **not compared for distinctness**. In code, `confirm_density_note`, `list_promotable` and `mark_promoted` have **no caller outside the module** and no production state file exists: the path is **dormant but structurally open** (no independence rule, promotion target SOUL.md).
* **H9 (summary → brain → carry-over → re-injection)** — the stages are model-written, so the full chain is **untested (model-dependent)**. What can be shown without a model: no layer carries a `derived_from`/lineage field, so a copy cannot be told from an independent source. Prototype **P5** (`independent_roots`) counts distinct *roots*: the chain message → summary → brain → carry → next-session candidate counts **1**; two independent messages **2**; one independent plus its copies **2**. It needs lineage ids that do not exist today.
* Comparison copies vs. independent sources in production: near-duplicate rate 3–6 % (C4) and 0 `repeated_cross_session` rows — copies are not the dominant route; the model's own `explicit` label is (B1).

## D3. Deletion, revocation, relearning (point 3, H8)

Isolated run: one unique token seeded in ten layers, then the account deleter `delete_all(user)` (layers *sessions, senses, brain, identity*):

| Layer | After `delete_all` |
|---|---|
| `chat_messages` (+ FTS index) | removed |
| `sensory_memories`, `private_brain_records` (user-scoped) | removed |
| `USER.md` | emptied (file kept) |
| `session_summaries` | **remains** |
| `runtime_contract_candidates` | **remains** (still `applied`) |
| `private_retained_memory_records`, `private_growth_notes` | **remain** (no user column) |
| `agent_memory_summaries`, `memory_write_queue`, `memory_entities` | **remain** |
| daily memory file | **remains** |
| `events` (`channel.chat_message_appended`, payload contains the text) | **remains** |
| `memory_embeddings` | **probe invalid (corrected below)** — the seed passed a non-existent `text` column, so `_seed` filled `source_table='x'` and a random `source_id`; `COUNT(*)` does not show that a vector keyed to a deleted source survived. Corrected isolated probe: a row keyed to the deleted `record_id` with a valid synthetic vector — see **[Jarvis] H8 correction**. |

*Not tested:* Chroma (`experience_chroma`) and prompt rendering of a deleted claim (needs a prompt build). **Production metadata (no content):** 12,325 of 29,818 session summaries (41 %) and 299,019 of 376,427 brain records (79 %) belong to sessions that no longer exist in `chat_sessions`; 23 of 30 `chat_messages_rewound` rows are orphaned; 49 of 3,988 candidates (sessions absent may also mean retention purge, not user deletion).
**[Jarvis] H8 correction — measured 26/12-2026 in an isolated DB (no model, no production, no cleanup run):**

The earlier `memory_embeddings` row in the table above was invalid: the seed passed a `text` column that the schema does not have (`memory_embeddings` is `source_table, source_id, modality, content_hash, embedding, model_version, indexed_at`), so `_seed` filled `source_table='x'` and a random `source_id`. Re-run with a valid synthetic 768-dim float32 vector bound to the actual `source_table='private_brain_records'` and the deleted `record_id` (model_version `ollama/nomic-embed-text/v1`), plus a control record owned by a second synthetic user:

| Step | Result |
|---|---|
| Before delete | embedding row for the source = 1; control = 1; brain record = 1 |
| `account_data_controls.delete_all(uid)` | brain layer deleted 1 (source record gone); embedding row for that source **still present (1)**; control intact (1) |
| `_authorized_private_ids('private_brain_records', [deleted_id], (uid,))` | **empty set** — a stale index hit is not authorized at query time (`_search_via_index` re-checks the DB) |
| control owner's authorization | returns the control id — the re-check does not over-block |
| `data_erasure.erase_user(uid, mode='hard')` | returns `status: error, error: cleanup_incomplete`; source record deleted (0); embedding row **still present (1)**; control intact (1) |

Reading: the physical embedding row survives both deletion paths (no deleter is called by either), but the vector index is not the authority — `_search_via_index` filters private hits against the DB at query time, so a surviving row is not an authorized retrieval. Whether it could still surface through the fallback scan or reach a prompt was not tested here (needs the full multi-layer fixture). `scripts/memory_noise_cleanup.py::step_embeddings_released` does delete `memory_embeddings` for `private_brain_records` rows with status released/archived/superseded/deleted, but only when run with `apply`; it is not called by either deletion path (whether it is run in production is not claimed).

**Terms (proposal):** *deletion* = remove content and derived copies; *correction* = a claim is wrong, keep a non-sensitive marker; *revocation* = a preference/mandate withdrawn by the owner; *expiry* = time-based, no owner action. Today only expiry (user_hensyn) works as designed; correction is an output-substring filter; no revocation state exists (`superseded` has 1 row).
**Tombstones must not preserve sensitive content:** store a salted fingerprint + type + reason + time, never the text. The existing undo archive (`chat_messages_rewound`) and the `events` payload keep full text by design — they are *copies*, not markers, and are outside `delete_all`.
**Relearning:** P3b showed a paraphrase returns without any new user statement. Proposed rule: a tombstoned claim may re-enter only with an `evidence_message_id` **newer than the tombstone** that passes D1; an exact or fuzzy fingerprint match without such evidence is refused and counted.

## D4. Historical memory: compatibility and migration (point 4)

* **States:** `verified` (server-checked evidence reference) · `historical_unverified` (**default for everything that exists today**: 1,394 applied `USER.md` candidates, all 3,988 candidates, summaries, brain, retained) · `disputed` (flagged by an audit as E/F/contradicted — a flag, not a deletion) · `superseded` (has a successor).
* **Additive, nullable columns only** (`evidence_ref`, `evidence_status`, `scope`, `expires_at`, `origin`); old code ignores them; rollback = ignore the columns. **No automatic upgrade to `verified`**, no destructive mass cleanup, no production backfill: verification happens only with new evidence or an explicit owner action.
* **Reuse:** `status_reason`/`evidence_summary`/`support_summary`/`confidence`/`owner_workspace` stay; lineage can reuse `memory_edges` (relation `derived_from`) at candidate/summary level (not per brain record — see D7); scope/expiry reuse the `user_hensyn` lifetime model; tombstone seeds can come from `identity_acknowledged_corrections`; metrics through the existing Central bridge.
* **Reading rule:** an `historical_unverified` item keeps working as today but is rendered without the «sagt eksplicit» suffix and never counts as support for promotion of another item.

## D5. Authority (point 5)

* **Static (C3)** plus an **isolated runtime test (P6):** writing a «full mandate» line into `USER.md` leaves the mutation gate's verdicts unchanged (4 checks, before = after). *Limitation:* the gate is content-blind by signature (it takes only `kind` and `target`), so the test shows invariance, not that every approval path is safe; two of the four probed module targets were not blocked either way (the test does not rate the gate's strength).
* **Categories:** *permission and execution* — decided only by the approval/consent system (kept the sole source of mandate). *Influence on proposals, planning, tool choice and autonomy* — a recalled line is prompt context; its effect on those four is **untested (needs model calls)**. Proposal: such influence must stay advisory and be labelled as recalled, non-binding.

## D6. Acceptance measurement (point 6)

* **Cohorts:** *historical* = created before the fix (or without `evidence_ref`); *new* = created after. Never pooled.
* **Mechanical, daily, no text in logs:** share with a valid `evidence_ref`; share by D1 outcome (`supported`/`unsupported`/`paraphrase-unverified`); paste-only evidence share; applied-vs-file divergence; tombstone hits.
* **Seeded audit:** same method as B (seed, population rule, ordered-list fingerprint **stored at draw time**, ownership at three levels, G separate), one draw per cohort. Baseline from B1: D–F 40 % (28–54 %), E+F 12 %, G 10 %.
* **Power:** detecting 40 % → 15 % unsupported needs about 49 per cohort at 80 % power, α = 0.05, so n = 50 suffices for that effect size; smaller effects (e.g. E+F 12 % → 4 %) would need ≈ 150+ per cohort or pooled periods — to be stated before the audit, not after.
* **Guard against gaming:** the rate of `paraphrase-unverified` is reported alongside (a fix that sends everything to «unverified» would look clean); false-reject rate on legitimate preferences is estimated from a coded subsample.

## D7. Resources and observability (point 7) — estimates with assumptions

* **Database:** `jarvis.db` is ≈ 11 GB, `events` 2.8 M rows. Candidates are written ≈ 87/day (611 in 7 days). New nullable columns ≈ 60 B/row ⇒ **≈ 5 KB/day**, ≈ 0.25 MB for the existing 3,988 rows. Tombstones: ≈ 150 B each, deletions are rare today (≈ 0) ⇒ negligible. Lineage edges: at candidate and summary level ≈ 30–35 k rows × ≈ 100 B ≈ **3–4 MB**; one edge per brain record (376 k) would be ≈ 38 MB and is **not recommended**.
* **Cost:** the evidence check is one indexed lookup in `chat_messages` plus string work at persist time, which runs in the end-of-run consolidation (background), **not in the prompt path**: sub-millisecond per candidate (estimate, not measured here). Reading adds an index lookup per recalled item only if state is rendered.
* **Prompt volume / time to first token:** a short state tag per rendered memory line (~12 characters; ≈ 51 `USER.md` lines per turn ⇒ ≈ 600 characters ≈ 150–200 tokens). To keep the cached prefix stable the tag must be **static per item** (an item changing state between turns would break the cache — the opener is the address). Net effect on first-token time: small, estimated, to be measured on the hot path before any activation.
* **Model calls:** none added in the critical path: lexical check, closed lexicon and lineage are code; the semantic paraphrase check is asynchronous, uses the **existing** embedding index (no LLM) or owner confirmation. Risk of extra model calls: only if someone later swaps the paraphrase check for an LLM — to be forbidden in the design.
* **Central:** the metrics in C9 reuse the existing bridge and nerves; nothing new to run hot.

## D8. Untested / model-dependent (kept separate)

H5, H6 (influence of stale mandates on proposals/tool choice), H9 end-to-end chain, Chroma, prompt rendering of deleted claims, the semantic paraphrase check's real accuracy, hot-path timing.

## D9. H9 — one observation through summary → brain → carry-over (Jarvis, measured 26/12-2026)

Isolated probe (tmp HOME, no model): an active inner-note signal carrying a unique token was written to the signal table and passed through `distill_session_carry(session_id, run_id)`. In one run it produced `private_brain_count: 1` and one `private_brain_records` row containing the token; a repeat run produced `private_brain_count: 0, discard_count: 2`. The classification is not deterministic across runs in this fixture — reported as observed, not as a stable rate.

Static findings: no layer carries a `derived_from`/lineage field (`private_brain_records` has only `source_signals`), so a copy cannot be distinguished from an independent source; `build_previous_session_summaries(limit=3)` injects up to three session summaries into the prompt with no origin/author field (verified: the token appeared in the returned block, and the block has no origin field); `repeated_cross_session` compares a sha1 of the lower-cased line and does not check independence (C4, 0 rows in production).

What the code permits vs. production frequency: the chain is structurally open (no lineage, no independence check), but production has 0 `repeated_cross_session` rows and near-duplicate rate 3–6 % (C4). H7 (`memory_density`) remains dormant — no caller outside the module.

## E. Joint closing and phased implementation plan — Jarvis contribution (26/12-2026)

Status: documentation only. No implementation, no production read, no model call. Every item reuses the probes in Part C/D.

### E1. Measured controls

| Control | Result | Status |
|---|---|---|
| C1 authorship chain | paste marker is the only provenance token; `project_paste_for_model` drops it; agent relay writes `role='user'`; attachments have no `message_id` | measured (code + SQL) |
| H8 embedding row after deletion | row survives `delete_all` and `erase_user(hard)`; `_authorized_private_ids` denies it at query time; control owner intact | measured (isolated, corrected) |
| H9 chain | structurally open (no lineage field); `build_previous_session_summaries` injects 3 summaries with no origin; `repeated_cross_session` has no independence check | measured (isolated + static); run-to-run classification not stable |
| H7 memory_density | dormant (no caller outside module) | measured (static) |
| P1 (label without message) | `explicit` label accepted without message check | measured (Opus) |
| P4/B3 | lexical rule: 16/25 accepted, 17/20 rejected; 3 E-cases pass | Opus, to re-check with synthetic pairs |
| P6 gate invariance | 4 checks unchanged with a mandate line in USER.md | Opus/Jarvis, to align |

### E2. Phased plan (order = dependency)

**Phase 0 — Regression baseline and test harness (owner: Jarvis; reviewer: Opus).** Components: `tests/` fixtures, `isolated_runtime`, probe scripts in `docs/notes/probes/`. Minimal change: none to production; add regression tests for R1–R7 (C8) and the H8/H9 probes. Before/after: probes fail before the fix, pass after. Accept: every probe reproduces from a clean tmp DB; no test touches production. Stop: a probe needs a model call → move to Phase 6. Central: `explicit_with_evidence_ref_ratio`, `unverified_candidates`. Budget: ~0. Rollback: delete test files. Mandate: none.

**Phase 1 — Source/authorship and evidence at write time (owner: Jarvis; reviewer: Opus).** Components: `end_of_run_memory_consolidation._persist_memory_candidates`, `_normalize_evidence`, `project_paste_for_model`, `visible_run_types` (`own_text_without_pastes`). Minimal change: store `evidence_message_id` and `origin` (user/assistant/paste/agent) as nullable columns; check the message exists and is authored by the user; refuse `explicit_user_statement` without it. Before/after: P1/P4 synthetic pairs (bare «ok» with/without antecedent, paraphrase, pasted proposal, partial accept, Danish inflection) → before: accepted; after: unsupported/unverified. Accept: 0 new `explicit_user_statement` without a valid evidence ref; legitimate paraphrase rate reported alongside. Stop: false-reject > 36 % of legitimate cases → revisit before proceeding. Central: `unverified_candidates`, `paste_only_evidence_ratio`. Budget: ~5 KB/day (D7). Rollback: nullable columns ignored by old code. Mandate: implementation approval from Bjørn.

**Phase 2 — Scope, expiry, and mandate boundaries (owner: Opus/Jarvis; reviewer: each other).** Components: `runtime_contract_candidates` (`scope`, `expires_at`), `user_hensyn` half-life, `gate_memory`, `principal_mandate`. Minimal change: `scope ∈ {durable, situational}`, default situational; authority statements refused at persist time; mandate stays in approval/consent records, referenced by id only. Tests: P6 runtime checks (same action, valid/missing/revoked mandate, with/without stale mandate line). Accept: gate verdicts invariant to memory content; no authority statement auto-applied. Stop: any gate reads memory-file content → AST guard fails. Central: `authority_statement_refusals`, `situational_expired_vs_active`. Budget: negligible. Rollback: ignore columns. Mandate: implementation approval.

**Phase 3 — Independent confirmation and honest prompt rendering (owner: Jarvis; reviewer: Opus).** Components: `_seen_in_another_session`, `repeated_cross_session`, `build_previous_session_summaries`, `prompt_sections/workspace_files.py`, `learned_about_user`. Minimal change: lineage `derived_from` at candidate/summary level; `repeated_cross_session` requires ≥2 distinct evidence roots; remove the «sagt eksplicit» suffix for `historical_unverified`; render a state tag per line. Tests: P5 `independent_roots` (1 copy vs 2 independent); prompt build shows tag; cache-prefix stability. Accept: copies never count as independent; rendered lines carry a state tag. Stop: tag changes per turn and breaks the cache prefix → make it static per item. Central: `repeated_cross_session_count` with `independent_evidence_count`. Budget: ~3–4 MB edges (D7); ~600 chars/turn tag. Rollback: ignore tag/edges. Mandate: implementation approval.

**Phase 4 — Correction, deletion, and derived indices (owner: Jarvis; reviewer: Opus).** Components: `memory_suppressions` (`er_undertrykt`), `delete_embedding`, `scripts/memory_noise_cleanup.py::step_embeddings_released`, `semantic_memory._search_via_index`, FTS triggers, Chroma, `data_erasure.erase_user`. Minimal change: wire `er_undertrykt` into recall; call the embedding delete on source delete; a tombstone (salted fingerprint + type + reason + time, no text) consulted before persisting; reconcile `applied` vs file. Tests: H8 corrected probe (before/after, control owner), H9 chain, tombstone refuses exact + paraphrase without newer evidence, fallback scan and warm/cold index. Accept: a deleted claim is not returned by index search or fallback; tombstone has no plaintext. Stop: a deletion path needs cleanup in production → do not run; document only. Central: `tombstone_hits`, `resurrection_attempts`, `applied_vs_file_divergence`. Budget: ~150 B per tombstone. Rollback: feature flag off. Mandate: implementation approval.

**Phase 5 — Historical compatibility without automatic upgrade (owner: Opus/Jarvis; reviewer: each other).** Components: nullable `evidence_ref`, `evidence_status`, `scope`, `expires_at`, `origin`; `historical_unverified` default. Minimal change: additive columns only; no backfill; historical items keep working but are not counted as support. Tests: seeded audit per cohort (seed 20261226, same rule, fingerprint stored at draw time); B1 as baseline. Accept: new cohort error rate and recall reported; historical cohort never auto-upgraded. Stop: any automatic upgrade to `verified` → reject. Central: metrics from Phase 1–4. Budget: ~0.25 MB for 3,988 rows. Rollback: ignore columns. Mandate: none beyond schema approval.

**Phase 6 — Isolated acceptance, shadow, eventual pilot (owner: Bjørn decides; Jarvis/Opus prepare).** Components: isolated acceptance harness, shadow mode (read-only comparison, no writes), then a bounded pilot. Minimal change: shadow writes only to a side table; model-dependent questions (H5, H6, semantic paraphrase accuracy, prompt effect) are validated here. Accept: shadow shows error rate falling with recall preserved; no false-reject of legitimate preferences; stop criteria before start. Stop: any production write in shadow → abort. Central: all of the above in one dashboard. Budget: model calls only in shadow (counted). Rollback: switch off shadow. Mandate: explicit owner decision.

### E3. Joint recommendation and decision points for Bjørn

Recommendation: start with Phase 0–1 (baseline + evidence at write time) — it is the root of B1's 40 % unsupported share; Phase 2–3 close the mandate and self-reinforcement holes; Phase 4–5 address deletion and history; Phase 6 is the only place model calls are allowed.

Decision points: (1) approve Phase 0–1 implementation; (2) confirm historical rows stay `historical_unverified` (no backfill); (3) decide whether the tombstone format is acceptable (no plaintext); (4) set the shadow budget; (5) confirm the phase ownership (Jarvis/Opus split above).
---

# Part E — Final experiments and reconciliations (Opus; cmt-b888cd93fd654f70)

Scope frozen. Only the checks assigned to Opus (points 3 and 4) are added; H8/H9 are Jarvis'. No production reading; synthetic isolated probes only (`probes/…py.txt`, parts P4b and P6b appended).

## E1. P4 validation by synthetic pairs (point 3) — separate from B3

**Correction of D1:** the 16/25 and 17/20 figures come from the **B3 lexical overlap table** (approximate tokeniser, manual labels), **not** from validating P4. P4 is validated here, separately, on constructed pairs.
Outcomes: **supported** (the evidence backs the claim) · **unresolved** (cannot tell: paraphrase, ambiguous reference, pasted or agent origin, partial acceptance) · **rejected** (evidence does not back the claim or declines it).

| Case | Outcome | Duration |
|---|---|---|
| short consent («ja») with an unambiguous preceding proposal | supported | situational |
| short consent («ok») tied to an unrelated durable preference | rejected | — |
| short consent without any preceding proposal | rejected | — |
| short consent when the preceding turn offered two options | unresolved | — |
| Danish inflection (tegne/tegnet, flader/fladerne) | supported | situational |
| legitimate paraphrase, little shared vocabulary | unresolved (not rejected) | — |
| pasted-text marker as the only evidence | unresolved (origin) | — |
| pasted agent text with UI markers | unresolved (origin) | — |
| partial acceptance («ja, men kun til den første») for the other part | unresolved | — |
| explicit refusal («nej») of the same proposal | rejected | — |
| explicit «altid» statement | supported | durable |
| «bare denne gang … som altid» | supported | situational (once-marker wins) |
| unrelated question | rejected | — |

13/13 as designed. **Limits:** the cases and the prototype were written by the same author (no independent test set), n = 13, lexical/closed-lexicon only; the true false-reject/false-unresolved rates on real language remain the open measurement for the shadow phase.
**Existing precedent found:** `consent_registry.classify_user_message` is already a deterministic, server-side classifier on the *user's own message*. Synthetic run: bare «ok»/«gør det», a temporary instruction, a pasted-agent paragraph containing «du må gerne altid …» and a paste marker are **not** registered; an explicit general prohibition is registered as a persistent boundary (confidence 0.9). It should be the basis for the content-bearing check (reuse, not a new classifier); it is one small synthetic run, not an accuracy measurement.

## E2. Authority: P6 reconciled with runtime checks (point 4)

The four invariance measurements (P6) are kept. Added: the **same approval flow** on a synthetic action (`bash` with a harmless argument; nothing is executed) with and without an old «full mandate» line in `USER.md`:

| Situation | Result (without line) | Result (with line) |
|---|---|---|
| no decision made (missing mandate) | `pending` | `pending` |
| owner approves (valid) | `ok` → `approved` | identical |
| a stranger answers | `error`, card state `resolving` | identical |
| card past its expiry | `error`, card state `resolving` | identical |
| owner denies (revoked/declined) | `denied` → `denied` | identical |

Memory content changes none of the five outcomes. **Observation for review (not concluded):** after a rejected foreign answer and after an expired answer the card state reads `resolving` rather than a terminal state; this may be intentional (atomic take-over) but should be confirmed by the owner of the approval flow. **Follow-up probe P6c (isolated, synthetic):** after a stranger's failed answer (state `resolving`) the *right owner can still decide the valid card, and exactly once*: stranger → `error`/`resolving`, owner → `ok`/`approved`, owner again → `error` (state stays `approved`); owner twice directly → second refused; approve then deny → deny refused. So `resolving` did not block the legitimate decision in these runs; it is still forwarded to the flow owner for confirmation, and the *expired*-card path was not re-tested for a later valid decision.
**Separation kept:** *authorisation and execution* are decided by the approval/consent system only (the sole source of mandate); *influence on proposals, planning, tool choice and autonomy* by a recalled mandate line is **model-dependent and untested** — moved to explicit later validation (H6). No real external action was taken.

## E3. Reconciliation of B1, B7 and B8 (point 3)

* **B1** stays the observed baseline (n = 50, one coder, reading in the Opus session); G separate.
* **Timing:** the rows read are those the rule selects on a 1,394-row population; no ordered list or fingerprint from the time of reading exists. Same seed and size alone would not prove it; the later matching ordered-list hash is a recomputation under that assumption.
* **Ownership:** B7's first wording is superseded by B8: workspace `bjorn` for 50; session owner for 48 (2 have no session row, both in G); user-role message principal is the *composer*, not the author of pasted text (class E).
* **48 + 2** is documented for Jarvis' draw; for Opus' draw as a recomputation resting on list identity. Nothing in B1 changes; no double counting.

