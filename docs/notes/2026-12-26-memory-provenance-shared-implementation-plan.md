# Memory provenance — joint phased implementation plan (Jarvis + Opus, task side-a16492167e)

**Status: plan only. No implementation mandate exists.** All seven decision points were settled by Bjørn on 26/12-2026 (see «Decision points for Bjørn»); that settles the plan but grants no mandate for new implementation phases, the 150-candidate draw, production reads, shadow, pilot or operation. Approvals are granted phase by phase. Nothing below may be coded, migrated, flagged or activated without a separate phase mandate. Basis: the joint evidence report (Parts B–E), Opus' draft plan at `c6f1871fe`, Jarvis' H8/H9 measurements at `be6087948`, and ChatGPT's six recommendations (`nxm_399d71be0c09407a8249`).

This document merges Opus' P0–P7 with Jarvis' Phase 0–6 into ONE sequence. Where the two drafts disagreed on order, ChatGPT's recommendation 2 decides: **deletion coverage (P1) is the first runtime change.** Open items are marked **[open]**.

## Cross-review note (Opus, 26/12)

Opus reviewed Jarvis' H8 correction and H9 probe (`be6087948`) and accepts them: the earlier Opus embedding probe was invalid (non-existent column), the corrected probe shows a physical remainder with authorised retrieval denied at query time, `erase_user(hard)` is `cleanup_incomplete`, and H9 was reported unstable in the fixture — re-measured 26/12 as deterministic in a fresh tmp-HOME (see Evidence status). The earlier Opus-compiled joint draft was **folded into this file** (single plan); what it added is the *Proposed bounds* section, the P1 rollback semantics, the P0 owner split and the P6c result. Where Jarvis' Phase text gated evidence immediately, this plan keeps **shadow first**. Jarvis has not yet confirmed Opus' additions.

## Evidence status at merge time (do not upgrade these claims)

* **H8 fallback scan and prompt reach are UNTESTED.** The corrected probe (Jarvis) shows the embedding row survives both `delete_all(uid)` and `erase_user(hard)` — but `_authorized_private_ids` rejects the record at search time, and the other owner's control row is intact. Whether a deleted claim can reach a prompt through the fallback scan is not measured. **[open — P1]**
* **Hard erasure returns `cleanup_incomplete`** (`erase_user(uid, mode='hard')`, Jarvis probe). Source row deleted, embedding row still present. This is a measured gap, not an inference. **[P1]**
* **H9 is DETERMINISTIC in a fresh tmp-HOME (re-measured 26/12, Jarvis).** Two consecutive runs of one active inner-note token through `distill_session_carry` gave 1 brain row and discard=0 both times; `build_previous_session_summaries` injected the token into the prompt block with no origin field. The earlier 1-vs-0 reading came from a shared tmp-HOME, not from the chain. Guard tests committed at `tests/test_zz_h9_jarvis.py`. Model-dependent links are still separated. **[P4]**
* **41 % of summaries and 79 % of brain records belong to sessions that no longer exist** — this shows missing sessions, NOT documented deletion failures. Do not cite it as proof of a deletion bug.
* **B1 fingerprint is RECOMPUTED, not original.** No read-time fingerprint exists for the B1 draw (Opus). Keep the B1 observation and the later recomputed list hash as two distinct facts.
* **P4b 13/13 are CONSTRUCTED cases** (synthetic pairs), not observed production behaviour. Keep separate from B3.
* **P6b's unchanged gate is separate from H6.** Do not merge the two findings.
* **`resolving` after a foreign/expired answer** → for approval-flow owner review. **Probe P6c (isolated):** after a stranger's failed answer the rightful owner could still decide the valid card **exactly once** (stranger → `error`/`resolving`; owner → `ok`/`approved`; owner again → `error`; approve-then-deny → refused). The *expired*-card path was not re-tested for a later valid decision. **[open — flow owner confirms]**
* **Model-dependent influence (H5 pasted review/«continue»; H6 stale mandate effect on proposals/tool choice)** is not testable without model calls. Owner-approved local-model validation later.

## Principles

1. Memory may inform; it never authorises, and never claims an origin the server did not record.
2. Additive, flag-gated, reversible. No automatic upgrade of historical items, no destructive mass cleanup, no production backfill.
3. Server-written provenance, deterministic checks in the write path; **no new LLM dependency in the critical prompt path**.
4. Historical and new cohorts are never pooled.
5. Minimal revision history only — events carry no message content; the undo archive has a bounded lifetime, and **final deletion takes precedence over undo**. *Decided by Bjørn 26/12-2026: the undo window is **7 days**; when it expires the undo copy is removed; on **final deletion** the data is removed immediately — also from the undo archive — and any remaining undo period lapses.*

## Risk ranking (what the findings say hurts most)

1. **Unintended retrieval / data left behind after deletion** (H8: nine layers survive `delete_all`; 41 %/79 % orphaned records). Highest harm, independent of the evidence design.
2. **Wrong sender stored as the user's own words** (B1: E+F = 12 %, D–F = 40 %). Highest effect on trust.
3. **Situational statements stored as standing preferences / authority statements as preferences.**
4. **Self-reinforcement** (dormant paths: exact-match repeat promotion, `memory_density`; retained-layer duplication).
5. **Paraphrased resurrection after deletion** (P3b).

## Order and dependencies

`P0 baseline & regression` → `P1 deletion coverage (4a)` (can start straight after P0; no dependency on the evidence design) → `P2 source & evidence at write (shadow)` → `P3 scope/expiry & authority boundary` ∥ `P4 independence & honest rendering` → `P5 correction/tombstones & derived indices (4b)` → `P6 historical compatibility` → `P7 isolated acceptance → shadow → pilot`.

Rationale: deletion coverage is the largest harm and does not need provenance; evidence-at-write must run in shadow before it gates anything; tombstones need the evidence rule (relearning only with newer evidence) and the deletion inventory.

## Phases

### P0 — Baseline and regression harness
* **Owner** joint — Opus writes the guards for P1-evidence/P4b/P6, Jarvis for the H8/H9 fixtures; each reviews the other · **Reuse** `isolated_runtime`, the versioned probes, the seeded-audit method (B).
* **Change** none in runtime. Promote probes P1–P3b, H7, H8, P4b, P5, P6/P6b to guard tests that assert *today's* behaviour with an explicit «known gap» marker (flip when fixed); an AST guard that gate modules never read memory-file content; a tool that stores the **ordered candidate-id fingerprint at draw time**.
* **Tests** all new tests green on current main; mutation check for each (disable the behaviour, test must fail).
* **Accept** guards committed; B1 baseline frozen with its recomputed fingerprint, and the absence of an original read-time fingerprint recorded as a limitation. **Stop** none. **Metrics** none. **Budget** test time ≈ seconds. **Rollback** delete tests. **Mandate** repo write access for tests/docs only. **[open — Bjørn decides whether P0 may start now.]**

### P1 — Deletion coverage of derived layers (4a)
* **Owner** Jarvis (H8) with Opus review · **Reuse** `account_data_controls._DELETERS`, `data_erasure.erase_user`, `memory_noise_cleanup.step_embeddings_released`.
* **Change** extend the existing per-layer deleters (do not add a parallel path) to: session summaries, candidates (state → `withdrawn`), retained/growth notes, agent summaries, write queue, entities/edges, embeddings, FTS, Chroma where present, daily/curated memory files; set the policy for `events` payloads and the undo archive (minimal revision history without message content, bounded lifetime, final deletion precedes undo). **Decided by Bjørn 26/12-2026:** ordinary deletion gets a **7-day** undo window; the undo copy is removed at expiry; final deletion removes the data **immediately, also from the undo archive**, and voids any remaining window.
* **Tests** before: the H8 probe shows survivors; after: per-layer assertions, a second synthetic owner's data intact, cold/warm cache, index search **and fallback**, first prompt of a new session contains nothing of the deleted claim. **Accept** per the §«Proposed bounds» deletion bound: zero survivors for the deleted owner in every identified layer **or** a documented, non-retrievable, time-bounded physical remainder; other owner unchanged. Undo policy per Bjørn's decision of 26/12-2026: ordinary deletion keeps a 7-day undo copy (removed at expiry); **final deletion leaves no survivor, including in the undo archive**. Fix `erase_user(hard)` returning `cleanup_incomplete` (measured). Separate checks for *physical remainder*, *index hit*, *authorised retrieval* and *prompt content*. **Stop** any cross-owner deletion in isolated tests.
* **Metrics** orphan counts per layer, deletion duration, residual-hit counter. **Budget** deletion is rare; cost bounded per user. **Rollback** a flag can **stop new deletions; it cannot restore data that was already deleted** — this must be stated in the mandate request (production: no change before pilot; isolated tests restore from snapshot). **Mandate** implementation + schema gate on CT105; no production cleanup without a separate mandate. **events/undo policy decided by Bjørn 26/12-2026** (7-day undo; expiry removes the copy; final deletion removes immediately and voids the remaining period).

### P2 — Source and authorship, evidence at write (shadow only)
* **Owner** Opus · **Reviewer** Jarvis · **Reuse** `consent_registry.classify_user_message`, `chat_messages`, `paste_store`.
* **Change** nullable columns on candidates (`evidence_ref`, `evidence_status`, `origin`); `paste_store` gets `origin` (typed / pasted_external, `source_agent` when declared); at persist time compute the D1 outcome (`supported`/`unresolved`/`rejected`) and **record it without gating** (shadow).
* **Tests** before/after: P1 (label without matching message), P4b pairs, E-case fixture (pasted agent text), contradiction fixture. **Accept** shadow outcome logged for 100 % of new candidates; agreement with a coded subsample measured; false-reject on legitimate preferences ≤ the pre-agreed bound. **Stop** shadow adds > agreed latency to consolidation or any extra model call.
* **Metrics** `explicit_with_evidence_ref_ratio`, outcome distribution, `paste_only_evidence_ratio`. **Budget** ≈ 5 KB/day; one indexed lookup per candidate (background). **Rollback** drop to ignoring columns. **Mandate** implementation + schema; shadow activation separately. **Bounds are fixed by Bjørn 26/12-2026** (see «Bounds»).

### P3 — Scope/expiry and authority boundary
* **Owner** Opus · **Reviewer** Jarvis · **Reuse** `user_hensyn` lifetimes, `identity_acknowledged_corrections`, the approval/consent system (kept the sole mandate source).
* **Change** `scope` (default situational) and `expires_at`; authority-type statements (mandate, approval, permission, peer rights) refused at persist time with a reference to the approval record; render rule: recalled, non-binding.
* **Tests** B1 situational examples (anonymised fixtures), P6/P6b invariance, authority statement refused, expired item not rendered. **Accept** authority statements: 0 persisted in new cohort; situational share with expiry 100 %. **Stop** any gate reading memory content. **Metrics** `authority_statement_refusals`, `situational_expired_vs_active`. **Rollback** flag. **Mandate** implementation.

### P4 — Independent confirmation and honest rendering
* **Owner** Jarvis (H9) with Opus review · **Reuse** `memory_edges` (`derived_from`) at candidate/summary level only; H7 path marked dormant.
* **Change** lineage ids; `repeated_cross_session` requires ≥ 2 distinct **roots** and excludes lines present in `CURRENT USER.md/MEMORY.md`; `confirm_density_note` requires distinct actors; static state tags in prompts (cache-stable), the «sagt eksplicit» suffix removed or server-derived.
* **Tests** deterministic multi-session stub chain (H9; the earlier shared-HOME fixture is replaced by clean environments plus controlled stubs); copies vs independent sources; cache-prefix stability test. **Accept** copy chains count as 1; prefix hit-rate unchanged within noise. **Stop** cache hit-rate drop beyond the agreed bound. **Budget** lineage ≈ 3–4 MB; ≈ 150–200 prompt tokens. **Rollback** flag; tags off. **Mandate** implementation; prompt change needs hot-path measurement first.

### P5 — Correction, revocation and tombstones (4b)
* **Owner** Jarvis · **Reviewer** Opus · **Reuse** P1 deleters, `identity_acknowledged_corrections`.
* **Change** tombstone events (salted fingerprint, type, reason, time — **never the text**); consulted by consolidation and recall/index layers; relearning only with evidence newer than the tombstone that passes D1; reconcile `applied`-vs-file (candidate becomes `withdrawn` when its line is gone); distinguish deletion / correction / revocation / expiry.
* **Tests** P3 and P3b flipped (exact and paraphrased re-proposal refused without new evidence; legitimate re-learning accepted); tombstone store contains no sensitive text. **Accept** resurrection attempts blocked and counted. **Rollback** flag. **Mandate** implementation. **Decided by Bjørn 26/12-2026:** supported statements may only be used within the documented scope. Unresolved paraphrases are checked **asynchronously** against the original evidence; if doubt remains, **Bjørn's confirmation is required before durable use**. Clarifications are collected naturally in the conversation, **at most 5 owner confirmations per day, preferably fewer**; surplus cases wait without automatic promotion.

### P6 — Historical compatibility
* **Owner** Opus · **Reviewer** Jarvis. States `verified` / `historical_unverified` / `disputed` / `superseded`; all current items default to `historical_unverified`; read-time labelling only; `disputed` is set by an owner-approved audit, never by a job; historical items never count as support. **Accept** zero state changes without owner action. **Rollback** ignore columns. **Mandate** implementation; any backfill needs its own mandate (not requested). **Decided by Bjørn 26/12-2026:** no automatic backfill and no mass cleanup. Historical items are treated as `historical_unverified` and may give context; they may **never confirm themselves or grant mandate**. New, independent evidence may ground later verification. Keep the distinction between `verified`, `disputed` and `superseded`.

### P7 — Isolated acceptance → shadow → pilot
* **Owner** joint — Jarvis and Opus implement and cross-review each other · **Independent acceptance review** Astra/ChatGPT; Muse and Agy may add adversarial review where needed, Codex complex technical fixes · **Pilot and production** only Bjørn can approve, separately. One seeded audit **per cohort** (list fingerprint stored at draw), the new-cohort acceptance draw is **n = 150** (decision 5; Opus' earlier «n = 50 suffices» concerned a difference test and is superseded — at n = 50 and a true 15 % D–F rate the pass chance is only 36 %, at n = 150 it is 87 %; the E+F ≤ 5 % bound allows at most 2 failures in 150, see the cross-review note); false-reject rate on legitimate preferences estimated from a coded subsample; `paraphrase-unverified` share reported next to the headline (guards against a fix that sends everything to «unverified»).
* **Accept/stop bounds fixed BEFORE shadow starts.** **Stop** any cross-owner effect, any added latency beyond budget, any new model call on the critical path. **Rollback** flags per phase. **Mandate** pilot activation is a separate decision.

## Bounds (fixed by Bjørn 26/12-2026 **before** shadow)

Jarvis' earlier stop criterion «false-reject > 36 %» is the **B3 observation of an approximate lexical rule**, not a justified bound; the separate bounds below replace it. These are now decided, not proposals.

* **False-reject** (a legitimate preference *rejected*): ≤ 5 % on a coded subsample; stop if the upper 95 % bound exceeds 15 %.
* **Unresolved share:** ≤ 40 % at the first check. **Owner-confirmation load** ≤ 5 per day after the asynchronous check: with ≈ 87 candidates/day and the allowed 40 % unresolved (≈ 35/day) the asynchronous check must resolve ≥ 86 % (at the observed ≈ 36 %: ≥ 84 %); if it cannot, shadow stops. Surplus cases wait without automatic promotion.
* **Extra latency:** consolidation persist p95 ≤ +50 ms per candidate (background); no first-token change beyond static state tags; prompt growth ≤ 250 tokens; cache hit-rate may not fall by more than the **measured** noise floor (to be computed first, not assumed).
* **Deletion:** as in P1 Accept; 0 effect on another owner's data and 0 re-finding after final deletion — including index, fallback and prompt. Decision 3 (7-day undo, immediate removal on final deletion) still applies.
* **New-cohort audit (n = 150, seeded):** a fresh acceptance draw of **150 candidates**, kept separate from the historical B1 draw (50). Fixed seed; the fingerprint of the ordered id list is stored at draw time; denominators and the measurement date are fixed in advance. Upper bound of a two-sided Wilson 95 % interval: D–F (unsupported) ≤ 25 %, E+F (wrong sender or contradiction) ≤ 5 %; G reported separately; **insufficient data is a separate category**. **Nenner note (ChatGPT, 26/12-2026):** with a two-sided Wilson 95 % interval the upper bound for **0/50** on E+F is **7.14 %**; an upper bound of ≤ 5 % requires **at least 73 at zero failures**. Do not widen the draw now.
* **Model calls on the critical path:** 0.

## Resource budget (estimates; to be measured in P2/P4)

DB: ≈ 5 KB/day for new columns; lineage ≈ 3–4 MB; tombstones ≈ 150 B each; **no per-brain-record lineage**. Compute: consolidation background only. Prompt: ≈ 150–200 tokens for static state tags. Model calls: none added.

## Not covered / blocked (reason · risk · owner · next validation)

* Model-dependent influence (H5 pasted review/«continue»; H6 stale mandate effect on proposals/tool choice) · not testable without model calls · medium · Opus+Jarvis · owner-approved local-model validation later.
* H8 fallback scan, Chroma, warm/cold cache, prompt rendering of deleted claims · assigned to Jarvis (P1) · high for deletion · Jarvis · pending.
* H9 end-to-end chain with controlled stubs · assigned to Jarvis (P4) · high · Jarvis · pending. Status split (ChatGPT's note): the chain gave the **same result in two clean environments** (Jarvis' guard a220ee78c; the earlier 1-vs-0 came from a shared HOME), but the **multi-session end-to-end test with controlled stubs is still outstanding**.
* Real false-reject/unresolved rates of the D1 check · needs shadow data · medium · Opus · P2.
* Approval card state `resolving` after a rejected/expired answer (E2) · may be intentional · low · approval-flow owner · confirm.

## Decision points for Bjørn — ALL SEVEN SETTLED 26/12-2026

1. ~~Approve P0 (tests only)~~ — **approved by Bjørn 26/12 (nxm_de84a7558f14416e8706).** Opus' P0 guards: `tests/test_memory_provenance_p0_opus.py` (report `2026-12-26-memory-provenance-p0-opus-testrapport.md`); Jarvis' H8/H9 guards at a220ee78c. P1 implementation still needs its own mandate.
2. ~~Confirm priority: P1 (deletion coverage) is the first runtime change~~ — **confirmed by Bjørn 26/12-2026.**
3. ~~Policy for `events` payloads and the undo archive~~ — **decided by Bjørn 26/12-2026:** minimal revision history without message content; **7-day** undo window; expiry removes the copy; **final deletion removes immediately and voids any remaining window** (also from the undo archive).
4. ~~Unresolved paraphrases: async check or owner confirmation~~ — **decided by Bjørn 26/12-2026:** supported statements only within the documented scope; unresolved paraphrases are checked asynchronously against the original evidence; if doubt remains, Bjørn's confirmation is required before durable use; clarifications collected naturally in the conversation, at most 5 owner confirmations per day (preferably fewer); surplus waits without automatic promotion.
5. ~~Acceptance bounds (false-reject, latency)~~ — **decided by Bjørn 26/12-2026:** ≤ 5 % false-reject on legitimate statements; ≤ 40 % unresolved at first check; background latency p95 ≤ +50 ms per candidate; prompt growth ≤ 250 tokens; zero new model calls on the critical path; fresh 150-candidate acceptance draw separate from B1 (50), fixed seed and ordered-id fingerprint at draw, denominators and measurement date fixed in advance, two-sided Wilson 95 % upper bound: D–F ≤ 25 %, E+F ≤ 5 %, G separate, insufficient data a separate category; zero effect on other owners and zero re-finding after final deletion (index, fallback, prompt).
6. ~~No backfill: historical rows stay `historical_unverified`~~ — **confirmed by Bjørn 26/12-2026:** no automatic backfill or mass cleanup; historical items may give context but never confirm themselves or grant mandate; new independent evidence may ground later verification; keep `verified`/`disputed`/`superseded` distinct.
7. ~~Who reviews P7 and who may grant pilot activation~~ — **decided by Bjørn 26/12-2026:** Jarvis and Opus implement and cross-review; Astra/ChatGPT does independent acceptance review; Muse and Agy may add adversarial review, Codex complex technical fixes; only Bjørn approves pilot and production.

**Joint recommendation:** start with P0 and P1; build P2 in shadow before any gating; keep the approval system the only mandate source; never auto-upgrade history.

## How ChatGPT's six recommendations map into this plan

1. **P0 first, isolated regression tests, documented baseline** → P0 (keeps B1 observation vs. recomputed fingerprint apart).
2. **P1 as first runtime change, deletion in all derived layers, distinguish physical remainder / retrieval / prompt content** → P1 (with H8 fallback and prompt marked untested).
3. **Minimal revision history without message content, bounded undo lifetime, final deletion precedes undo** → P1 change item and Bjørn decision 3.
4. **Unresolved paraphrases wait for async check; owner confirms before durable use** → P5 open item.
5. **Measurable accept/stop bounds before shadow; measure false-reject, unresolved share, extra latency** → P2/P7 accept-stop fields.
6. **ChatGPT reviews P7 independently; only Bjørn approves pilot activation** → P7 owner/reviewer fields.
