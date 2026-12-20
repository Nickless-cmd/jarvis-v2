# Regression follow-up — 2026-12-20

The existing automated checks give useful regression evidence, but do **not** establish original90/90 acceptance or final integrated release acceptance. Expectations were not weakened and protected transport/fold files were not edited during this investigation.

## Candidate and baselines

The candidate was an evolving working tree at HEAD `47f58fce5cd1bf36bef9ed48814642290fcc3c41`, with the S2/S3/media/policy changes uncommitted. The start fingerprint is in `work/iu2/acceptance-candidate-start.json`. Focused browser failures were rerun after the candidate dependency refresh. These are execution-time observations, not a final committed SHA claim.

The detached comparison baseline `47f58fce5` contains the prior S1/S4 work. It is **not** the accepted UnifiedFold baseline `0973bcc777e61390584cb4ef238dd93793ff372d`. Against that accepted baseline, the eight checked existing files had zero diff: `roundPresentation.ts`, `foldHukommelse.ts`, `streamPacing.ts`, `svarPacing.ts`, `useChatPacedBlocks.ts`, `streamClient.ts`, `streamReducer.ts`, and `core/services/visible_runs.py` (`acceptance-protected-diff.json`).

## Executed evidence

All artifact names below are relative to `work/iu2/`.

| Check | Current outcome | Evidence |
|---|---:|---|
| 96 Python files cited by original90 matrix | 1,787 passed; 29 failed; 1 xfailed, 1,817 total | `acceptance-90-python.log`, `acceptance-90-collection.log`, `acceptance-90-recovered.json` |
| 24 nonbrowser failures, focused rerun | 24 failed, 38.05s | `acceptance-90-failure-rerun.log` |
| Same 24 on prior S1/S4 baseline | 24 failed, 34.00s, matching assertion categories | `acceptance-90-baseline-failure-rerun.log` |
| Five browser failures, focused rerun | Five failed, 20.47s | `acceptance-90-browser-failure-rerun.log` |
| Same five on prior S1/S4 baseline | Five failed, 19.91s, matching assertion categories | `acceptance-90-baseline-browser-rerun.log` |
| Isolated flade/mobil/streaming/replay/degradering harness | 70/70 checks passed | `acceptance-default-absolute.json` |
| Intelligent UI harness | 61/62, ACK404 console failure | `acceptance-intelligent.json` |
| Intelligent UI on prior S1/S4 baseline | Same 61/62 and ACK404 | `acceptance-intelligent-baseline.json` |
| Focused UnifiedFold-related client tests | 104/104 across 12 files, no skipped tests | `acceptance-uf-focused.json` |
| Fold PWA harness, refreshed candidate build | 104/104 checks | `acceptance-fold-pwa-current.json` |

The full Python run completed all 1,817 outcomes, but its final JUnit write failed because the normal test sandbox mounts the repository read-only. Counts were recovered from exactly 1,817 console status markers and reconciled with a fresh ordered 1,817-node collection. Every failing node was then rerun with ordinary console reporting, with the same result. No isolation bypass was used. The single xfail is `test_60_chat_approval_with_unresolved_principal_must_not_approve`.

The client tests started at 14:13:20 UTC (15:13:20 Copenhagen). The 12 files cover UnifiedFold contract/frontier/image delivery/late thinking/synthesis limit; roundPresentation mode invariance; foldHukommelse reload/turn; fold remount measurement; ChatFlowPresentation and MessageRow pacing; and StreamContext fold preservation. The PWA report was generated at 14:14:13 UTC using the build reported complete around 15:07 Copenhagen (`extended-build-web.txt`). That build includes S2/S3/media/policy, predates the subsequent OSM and KaTeX changes, and is not final-build verification. The earlier `acceptance-fold-pwa.json` used a stale build and must not be cited as current evidence.

## Reproduced failures

All 29 failed nodes also fail on unchanged `47f58fce5`; this establishes pre-existence relative to the S2/S3 candidate, not correctness or permission to ignore them.

- Cross-process ACK tests: 16 variants return404 instead of204; four ledger variants lack the expected persisted exact surface. The terminal render-ACK route test also returns404 instead of204.
- Two malformed `emptystate` cases retain raw JSON containing the synthetic private sentinel. One terminal-prose test loses expected trailing whitespace.
- Catalogue row25 expects19 types but receives44. Row72 identifies96 touch targets below44px, including Pip38.9×26 and fullscreen87×26. Row75 reports three XMLHttpRequest errors from reading `responseText` with `responseType=json`.
- Both row64 browser tests expect exact `frame-src blob:` but receive the additional `https://www.youtube-nocookie.com` source. The tests stop at this mismatch; subsequent forgery/CSP assertions are not thereby proven.

The intelligent UI404 comes from the existing `/chat/render-ack` route returning “Render offer unavailable” after broker rejection and forwarding to a terminal lifecycle, not from an absent route. Both candidate and baseline reproduce it. No ACK authority/proxy/transport repair was attempted. Test guards also blocked stale module-bound database connection attempts; production storage remained protected by the read-only sandbox.

## Coverage and isolation limits

The complete90-row source-to-test mapping is in `acceptance-90-mapping.md` and `.json`, derived from `docs/analysis/2026-12-15-intelligent-ui-acceptance.md`. Historical statuses are not carried forward. File-level passes are supporting evidence, not proof of every criterion. Six rows have no resolvable explicit filename citation (22,42,43,74,86,87); several citations are stale/missing and remain recorded. No authoritative UF-A01–A24 numbered mapping was available locally, so none was invented.

The acceptance harness uses isolated temporary HOME/database/auth secrets and loopback servers. Its read-only production-token rejection probe returned HTTP0/unreachable; that rejection is unmeasured, even though the harness does not mark it failed. The initial default run had a report-path failure because a relative replay report path was interpreted under the Desk directory; the absolute-path rerun above passed70/70 without changing any assertion. No saved user settings or live production records were changed.

## Final official local build

The completed0.6.592 official PWA build (including OSM, aligned KaTeX,44px targets and stable media error frame) passed104/104 fold checks in40.4 seconds, report time14:24:00UTC. Artifacts: `acceptance-fold-pwa-final.json`, `.log`, and `acceptance-fold-pwa-final-build.json` (739-file build fingerprint). Source commits happened concurrently; this is fixed-build verification, not an exact final integrated SHA claim. The earlier build-time limitation above remains applicable only to its earlier report.

Full frontend:5359 passed,40 existing skips in84.13s (`final-frontend.txt`); subsequent permanent KaTeX overlay/CSS regression11/11 (`math-regression-final.txt`). New backend suites63/63 (`final-backend.txt`), in addition to the earlier199 relevant checks. Lint0errors/97warnings, official Desk/PWA builds passed. Shared-renderer visual fixture matrix36/36 (`extended-final.json`), including visible narrow-column media retry and math overlays. These fixture checks do not substitute for production-model or human screen-reader acceptance.
