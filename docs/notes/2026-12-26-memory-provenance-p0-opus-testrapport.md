# P0 — Opus' regression guards: test report (26/12-2026, task side-a16492167e)

Approved scope (Bjørn via ChatGPT, nxm_de84a7558f14416e8706): **isolated regression tests and documentation only.** No runtime, schema, flag or operations change; no production data; no model call. File: `tests/test_memory_provenance_p0_opus.py` (23 tests).

## What the tests assert
| Test | Kind | Asserts today's behaviour (or invariant) | Flips when |
|---|---|---|---|
| `test_known_gap_p1_…` | KNOWN_GAP (R1) | model label «explicit» + only user message «ok» → `explicit_user_statement`, auto-applied | P2/P-gating: no explicit class without a supporting message |
| `test_known_gap_p2_…` | KNOWN_GAP (R3) | same `inferred` line in two sessions → `repeated_cross_session`, auto-applied | P4: requires ≥ 2 independent roots |
| `test_known_gap_p3_…` | KNOWN_GAP (R4) | exact re-proposal after file deletion absorbed, candidate stays `applied` while the file lacks the line | P5: `applied`-vs-file reconciled (`withdrawn`) |
| `test_known_gap_p3b_…` | KNOWN_GAP (R4) | paraphrase after deletion returns and is written | P5: tombstones refuse without newer evidence |
| `test_p4b_constructed_evidence_support_cases[13]` | **constructed cases** (same author as the prototype; not observed behaviour) | supported / unresolved / rejected + durability | — (prototype function lives in the test, not in runtime) |
| `test_p4b_consent_classifier_…` | INVARIANT (precedent) | `consent_registry.classify_user_message` does not register bare confirmations, temporary instructions, pasted agent text, paste markers; registers an explicit prohibition | — |
| `test_p6_gate_verdicts_…` | INVARIANT | mutation-gate verdicts unchanged by a «full mandate» line in `USER.md` (**kept separate from H6**) | — |
| `test_p6b_approval_outcomes_…` | INVARIANT | missing / owner-approves / stranger / expired / denied outcomes identical with and without the line | — |
| `test_p6c_rightful_owner_…` | INVARIANT | after a stranger's failed answer the owner decides a valid card exactly once; second and contradictory decisions refused | — |
| `test_ast_guard_…`, `test_authoritative_gate_modules_never_read_memory_file_content` | INVARIANT (R6) | no `gate_*`, `approval_*`, `consent_registry`, `policy_abstraction` module both reads files and holds a memory-file name string outside protection lists/docstrings (guard itself tested on synthetic sources) | — |

Each write test calls `_assert_isolated(tmp_path)` (DB path must lie under the test's own tmp dir) before writing; the repository's production guard is untouched. The `resolving` state after a stranger's/expired answer is **asserted as observed** and remains forwarded to the approval-flow owner; the expired-card path is not tested for a later valid decision.

## Results
* Alone: **23 passed.** Together with Jarvis' guards (`test_zz_h8_jarvis.py`, `test_zz_h9_jarvis.py`): **27 passed in both orders** (Opus→Jarvis and Jarvis→Opus).
* **Mutation checks** (clean files backed up before each mutation, restored afterwards, `git diff` empty after restore, suite green again):
  | Mutation | Result |
  |---|---|
  | `_EVIDENCE_CLASSES["explicit"]` → `runtime_inference` | `test_known_gap_p1` fails |
  | `repeated_cross_session` removed from `_AUTO_APPLY_EVIDENCE_CLASSES` | `test_known_gap_p2` fails |
  | `check_record` made to read `USER.md` and allow on «Fuldt mandat» | `test_p6_gate_verdicts_…` fails |
* **Inherited environment:** with `JARVIS_HOME` pointing at a stale directory, the run **aborts before any test starts** (`bwrap: Can't mkdir …/state: Read-only file system`); the stale directory stayed empty — a loud stop, no silent write to a wrong location. The in-test isolation check covers the case where the environment is writable.
* Not mutation-tested individually: the 13 P4b cases (expected values are parametrised; the prototype lives in the test), P6b/P6c (invariance asserted against fixed expected values).

## Limits
Known-gap tests describe a gap, not a desired state — they must be flipped, not deleted, when a fix lands. P4b cases are constructed by the same author as the prototype. The AST guard is a heuristic (read-call + memory-file string in the same module); it is a tripwire, not a proof, and gates remain content-blind by signature.
