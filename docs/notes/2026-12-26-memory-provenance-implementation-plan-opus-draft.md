# Memory provenance — phased implementation plan (Opus draft for the joint plan, task side-a16492167e)

**Status: plan only. No implementation mandate exists.** Everything below needs its own mandate before any code, schema, flag or activation. Basis: the joint evidence report (Parts B–E) and the synthetic probes. Jarvis supplies H8/H9 results and reviews this draft; Opus reviews Jarvis' parts. Open items are marked **[Jarvis]**.

## Principles
1. Memory may inform; it never authorises, and never claims an origin the server did not record.
2. Additive, flag-gated, reversible. No automatic upgrade of historical items, no destructive mass cleanup, no production backfill.
3. Server-written provenance, deterministic checks in the write path; **no new LLM dependency in the critical prompt path**.
4. Historical and new cohorts are never pooled.

## Risk ranking (what the findings say hurts most)
1. **Unintended retrieval / data left behind after deletion** (H8: nine layers survive `delete_all`; 41 % of summaries and 79 % of brain records belong to sessions that no longer exist; message text persists in `events`). Highest harm, independent of the evidence design.
2. **Wrong sender stored as the user's own words** (B1: E+F = 12 %, D–F = 40 %). Highest effect on trust.
3. **Situational statements stored as standing preferences / authority statements as preferences.**
4. **Self-reinforcement** (dormant paths: exact-match repeat promotion, `memory_density`; retained-layer duplication).
5. **Paraphrased resurrection after deletion** (P3b).

## Order and dependencies
`P0 baseline & regression` → `P1 deletion coverage (4a)` can start straight after P0 (no dependency on evidence design) → `P2 source & evidence at write (shadow)` → `P3 scope/expiry & authority boundary` ∥ `P4 independence & honest rendering` → `P5 correction/tombstones & derived indices (4b)` → `P6 historical compatibility` → `P7 isolated acceptance → shadow → pilot`.
Rationale: deletion coverage is the largest harm and does not need provenance; evidence-at-write must run in shadow before it gates anything; tombstones need the evidence rule (relearning only with newer evidence) and the deletion inventory.

## Phases (each: owner · reviewer · reuse · minimal change · tests before/after · accept & stop · Central metrics · budget · rollback · mandate)

### P0 — Baseline and regression harness
* **Owner** Opus · **Reviewer** Jarvis · **Reuse** `isolated_runtime`, the versioned probes, seeded-audit method (B).
* **Change** none in runtime. Promote probes P1–P3b, H7, H8, P4b, P5, P6/P6b to guard tests that assert *today's* behaviour with an explicit «known gap» marker (flip when fixed); an AST guard that gate modules never read memory-file content; a tool that stores the **ordered candidate-id fingerprint at draw time**.
* **Tests** all new tests green on current main; mutation check for each (disable the behaviour, test must fail).
* **Accept** guards committed, B1 baseline frozen with fingerprint. **Stop** none. **Metrics** none. **Budget** test time ≈ seconds. **Rollback** delete tests. **Mandate** repo write access for tests/docs only.

### P1 — Deletion coverage of derived layers (4a)
* **Owner** Jarvis (H8) with Opus review · **Reuse** `account_data_controls._DELETERS`, `data_erasure.erase_user` (compare in isolated copies — **[Jarvis]**), `memory_noise_cleanup.step_embeddings_released`.
* **Change** extend the existing per-layer deleters (do not add a parallel path) to: session summaries, candidates (state → `withdrawn`), retained/growth notes, agent summaries, write queue, entities/edges, embeddings, FTS, Chroma where present, daily/curated memory files; decide the policy for `events` payloads and the undo archive (retention vs. erasure).
* **Tests** before: the H8 probe shows survivors; after: per-layer assertions, a second synthetic owner's data intact, cold/warm cache, index search and fallback, first prompt of a new session contains nothing of the deleted claim. **Accept** zero survivors for the deleted owner in every identified layer; other owner unchanged. **Stop** any cross-owner deletion in isolated tests.
* **Metrics** orphan counts per layer, deletion duration, residual-hit counter. **Budget** deletion is rare; cost bounded per user. **Rollback** flag off + restore from the isolated-test snapshot (production: no change before pilot). **Mandate** implementation + schema gate on CT105; no production cleanup without a separate mandate.

### P2 — Source and authorship, evidence at write (shadow only)
* **Owner** Opus · **Reviewer** Jarvis · **Reuse** `consent_registry.classify_user_message` (deterministic user-message classifier), `chat_messages`, `paste_store`.
* **Change** nullable columns on candidates (`evidence_ref`, `evidence_status`, `origin`); `paste_store` gets `origin` (typed / pasted_external, `source_agent` when declared); at persist time compute the D1 outcome (`supported`/`unresolved`/`rejected`) and **record it without gating** (shadow).
* **Tests** before/after: P1 (label without matching message), P4b pairs, E-case fixture (pasted agent text), contradiction fixture. **Accept** shadow outcome logged for 100 % of new candidates; agreement with a coded subsample measured; false-reject on legitimate preferences ≤ the pre-agreed bound. **Stop** shadow adds > agreed latency to consolidation or any extra model call.
* **Metrics** `explicit_with_evidence_ref_ratio`, outcome distribution, `paste_only_evidence_ratio`. **Budget** ≈ 5 KB/day; one indexed lookup per candidate (background). **Rollback** drop to ignoring columns. **Mandate** implementation + schema; shadow activation separately.

### P3 — Scope/expiry and authority boundary
* **Owner** Opus · **Reviewer** Jarvis · **Reuse** `user_hensyn` lifetimes, `identity_acknowledged_corrections`, approval/consent system (kept the sole mandate source).
* **Change** `scope` (default situational) and `expires_at`; authority-type statements (mandate, approval, permission, peer rights) refused at persist time with a reference to the approval record; render rule: recalled, non-binding.
* **Tests** B1 situational examples (anonymised fixtures), P6/P6b invariance, authority statement refused, expired item not rendered. **Accept** authority statements: 0 persisted in new cohort; situational share with expiry 100 %. **Stop** any gate reading memory content. **Metrics** `authority_statement_refusals`, `situational_expired_vs_active`. **Rollback** flag. **Mandate** implementation.

### P4 — Independent confirmation and honest rendering
* **Owner** Jarvis (H9) with Opus review · **Reuse** `memory_edges` (`derived_from`) at candidate/summary level only; H7 path marked dormant.
* **Change** lineage ids; `repeated_cross_session` requires ≥ 2 distinct **roots** (P5 prototype) and excludes lines present in `CURRENT USER.md/MEMORY.md`; `confirm_density_note` requires distinct actors; static state tags in prompts (cache-stable), the «sagt eksplicit» suffix removed or server-derived.
* **Tests** deterministic multi-session stub chain (H9); copies vs independent sources; cache-prefix stability test. **Accept** copy chains count as 1; prefix hit-rate unchanged within noise. **Stop** cache hit-rate drop beyond the agreed bound. **Budget** lineage ≈ 3–4 MB; ≈ 150–200 prompt tokens. **Rollback** flag; tags off. **Mandate** implementation; prompt change needs hot-path measurement first.

### P5 — Correction, revocation and tombstones (4b)
* **Owner** Jarvis · **Reviewer** Opus · **Reuse** P1 deleters, `identity_acknowledged_corrections`.
* **Change** tombstone events (salted fingerprint, type, reason, time — **never the text**); consulted by consolidation and recall/index layers; relearning only with evidence newer than the tombstone that passes D1; reconcile `applied`-vs-file (candidate becomes `withdrawn` when its line is gone); distinguish deletion / correction / revocation / expiry.
* **Tests** P3 and P3b flipped (exact and paraphrased re-proposal refused without new evidence; legitimate re-learning accepted); tombstone store contains no sensitive text. **Accept** resurrection attempts blocked and counted. **Rollback** flag. **Mandate** implementation.

### P6 — Historical compatibility
* **Owner** Opus · **Reviewer** Jarvis. States `verified` / `historical_unverified` / `disputed` / `superseded`; all current items default to `historical_unverified`; read-time labelling only; `disputed` is set by an owner-approved audit, never by a job; historical items never count as support. **Accept** zero state changes without owner action. **Rollback** ignore columns. **Mandate** implementation; any backfill needs its own mandate (not requested).

### P7 — Isolated acceptance → shadow → pilot
* **Owner** joint · **Reviewer** Bjørn's chosen reviewer. One seeded audit **per cohort** (list fingerprint stored at draw), n = 50 per cohort suffices for 40 % → 15 %; smaller effects need ≈ 150+; false-reject rate on legitimate preferences estimated from a coded subsample; `paraphrase-unverified` share reported next to the headline (guards against a fix that sends everything to «unverified»).
* **Stop** any cross-owner effect, any added latency beyond budget, any new model call on the critical path. **Rollback** flags per phase. **Mandate** pilot activation is a separate decision.

## Resource budget (estimates; to be measured in P2/P4)
DB: ≈ 5 KB/day for new columns; lineage ≈ 3–4 MB; tombstones ≈ 150 B each; **no per-brain-record lineage**. Compute: consolidation background only. Prompt: ≈ 150–200 tokens for static state tags. Model calls: none added.

## Not covered / blocked (reason · risk · owner · next validation)
* Model-dependent influence (H5 pasted review/«continue»; H6 stale mandate effect on proposals/tool choice) · not testable without model calls · medium · Opus+Jarvis · owner-approved local-model validation later.
* H9 end-to-end chain with stubs, Chroma, prompt rendering of deleted claims, `data_erasure.erase_user` comparison · assigned to Jarvis (cmt-b888cd93fd654f70) · high for deletion · Jarvis · pending.
* Real false-reject/unresolved rates of the D1 check · needs shadow data · medium · Opus · P2.
* Approval card state `resolving` after a rejected/expired answer (E2) · may be intentional · low · approval-flow owner · confirm.

## Decision points for Bjørn
1. Approve P0 (tests only) now? 2. Priority: start P1 (deletion coverage) first? 3. Policy for `events` payloads and the undo archive (erase vs. retain with expiry). 4. Whether `unresolved` paraphrases wait for an async check or an owner confirmation. 5. Acceptance bounds (false-reject, latency). 6. Who reviews P7 and who may grant pilot activation.

**Joint recommendation (draft):** start with P0 and P1; build P2 in shadow before any gating; keep the approval system the only mandate source; never auto-upgrade history.
