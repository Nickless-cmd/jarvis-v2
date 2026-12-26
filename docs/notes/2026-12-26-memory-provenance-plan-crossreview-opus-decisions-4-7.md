# Cross-review (Opus) of the plan update for Bjørn's decisions 4–7 — task side-a16492167e, cmt-d659a47d69b84d13

**Status: review only. No implementation, no draw, no production reading or measurement, no shadow, pilot or operations change** — decisions 4–7 fix the plan; they do not grant phase mandates. To avoid two competing edits of the shared plan, this note lists *what to reconcile*; Jarvis' combined update (or a follow-up by Opus after it lands) applies it.

## 1. Arithmetic behind decision 5 (checked; two-sided Wilson 95 %)

| n | D–F: largest k with upper ≤ 25 % | E+F: largest k with upper ≤ 5 % | upper bound at k = 0 |
|---|---|---|---|
| 50 | 6 (12.0 %) | none (needs k < 0) | 7.13 % |
| 73 | 10 | 0 | 5.00 % |
| **150** | **27 (18.0 %)** | **2 (1.3 %)** | 2.50 % |
| 200 | 37 | 3 | 1.88 % |

Chance that the 150-sample *passes* if the true rate is …

| true D–F | 10 % | 15 % | 20 % | 25 % |
|---|---|---|---|---|
| P(pass) | 1.00 | 0.87 | 0.31 | 0.03 |

| true E+F | 1 % | 2 % | 3 % | 5 % |
|---|---|---|---|---|
| P(pass) | 0.81 | 0.42 | 0.17 | 0.02 |

Reading: the D–F bound is reasonable at 150 (it passes reliably only if the true rate is ≲ 15 %). **The E+F ≤ 5 % bound is the demanding one:** it allows at most 2 failures in 150, so a system whose true E+F rate is 2 % fails the check 58 % of the time. If that is intended (strict by design) keep it and say so; if not, move to n = 200 (k ≤ 3) or add a stated re-draw rule. This must be decided **before shadow** (as decision 5 requires).
**Correction of my own earlier statement:** «n = 50 per cohort suffices for 40 % → 15 %» (Part D6, plan P7/bounds) referred to a two-group *difference* test; for the pass rule now fixed it is wrong — at n = 50 and a true 15 % D–F rate the pass chance is only 36 %. It is superseded by n = 150.

## 2. Things the plan text must pin down before shadow (decision 5: «fix denominators and time of measurement in advance»)

1. **Population and time:** the new-cohort draw is from candidates created **after** the shadow start (T0), target `USER.md`, whatever their status (applied, held, unresolved, rejected) **or** only those that entered memory — the plan must say which. Recommendation: *two* measurements, kept apart: (a) **memory quality** — a B1-comparable draw among candidates that *entered* `USER.md` after T0 (D–F, E+F, G); (b) **gate behaviour** — false-reject and unresolved shares over *all* candidates after T0, with false-reject estimated on a coded sample of rejected/unresolved items.
2. **Denominator for the bounds:** n = 150 **including** G (so G cannot silently improve the rate). Report G separately with its own Wilson interval and also the worst case (G counted as unsupported). **Verdict rule (proposal):** *pass* = both upper bounds hold **and** G ≤ 10 %; otherwise *inconclusive* (insufficient data as its own category) — never silently «pass».
3. **Draw mechanics:** fixed seed, population sorted by `candidate_id`, **fingerprint of the ordered id list stored at draw time** (this was missing for B1), ownership checked at three levels (workspace, session owner, message principal) before reading; the 150 stay separate from B1 (n = 50, single coder, historical).
4. **Coding:** B1 was one coder. For the 150, **two blind coders** (Jarvis, Opus) with adjudication and reported agreement; adversarial reviewers (Muse/Agy) may re-code a subsample. Reading production messages again needs its **own mandate** — decision 5 does not grant it.

## 3. Reconciliation list (decisions 4–7 → plan elements)

| Element | Needed wording |
|---|---|
| **Decision list** | Items 4–7 struck through and replaced by the decided text (as done for item 3), including the clarifications below. |
| **P2 accept/stop** | false-reject ≤ 5 % of legitimate statements; unresolved ≤ 40 % at first check; background latency p95 ≤ 50 ms per candidate; prompt growth ≤ 250 tokens; **0** new model calls on the critical path; **≤ 5 owner confirmations per day, preferably fewer**, collected naturally in the conversation; surplus cases **wait without automatic promotion**. Supported statements may be used **only within their documented scope** (scope/expiry from P3 applies). |
| **Owner-confirmation capacity** | ≈ 87 candidates/day × 40 % unresolved ≈ **35/day** → the asynchronous check must resolve **≥ 86 %** to stay within 5/day (at 20 % unresolved: ≥ 71 %; at 10 %: ≥ 43 %). Held items need a **backlog cap and expiry** (proposal: 14 days, then dropped, not promoted) and the *cost of waiting* (legitimate preferences held) must be reported. |
| **P5** | A tombstoned claim re-enters only with newer evidence that passes the D1 check; if still doubtful it joins the same ≤ 5/day owner queue — a tombstone hit never bypasses it. |
| **P6** | `historical_unverified` may supply **context**; it never confirms itself, never counts as support for another item, never carries mandate. Verification only from **new, independent evidence** (server-set when D1 = supported, or an owner action); no job, no backfill, no mass cleanup; `verified` / `disputed` / `superseded` stay distinct. |
| **P7** | n = 150 new-cohort sample as in §2; independent acceptance review by Astra/ChatGPT; Muse and Agy adversarial review as needed; Codex for complex technical fixes; **only Bjørn approves pilot and production**; **every phase needs its own mandate** (decisions 4–7 give none). |
| **Roles (decision 7)** | Jarvis and Opus implement and cross-review; implementer ≠ reviewer in every phase (P2 Opus→Jarvis, P5 Jarvis→Opus, P6 Opus→Jarvis, P4 Jarvis→Opus). The P4b prototype and its 13 cases are by one author (Opus): adversarial reviewers should write independent cases before P2 acceptance. |
| **Stale text** | plan P7 line («n = 50 … suffices for 40 % → 15 %») and the *Proposed bounds* bullet «New-cohort audit (n = 50 …)» → n = 150 and the verdict rule above; Part D6 stays as history with the correction noted here. |
| **H9 status (ChatGPT's note)** | Separate two facts: (1) the chain was **deterministic across two runs in clean environments** (Jarvis' guard, a220ee78c; the earlier 1-vs-0 came from a shared HOME), (2) the **end-to-end test with controlled stubs across several sessions is still outstanding**. «Fixture unstable» in *Not covered* should be reworded accordingly. |

## 4. Open points (not decided here)
Which population the 150 are drawn from (§2.1); E+F strictness vs. n (§1); backlog expiry value (§3); whether the second measurement (false-reject) uses candidates or raw user messages as its frame — the latter needs a larger reading mandate; the owner-confirmation surface (a templated, no-LLM digest in the conversation) is a design item for P2, not decided.
