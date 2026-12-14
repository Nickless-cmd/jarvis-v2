# Scoped prompt capture and section accounting

Status: implemented and tested locally after owner approval of this measurement scope. Based on deployed disk revision `302f68ab6d47d4014dcc5cfbdb15e0577e1c266d`, in an isolated worktree. Not deployed, not armed on production, and no prompt layout candidate adopted.

## Behavior

The existing `prompt_dump` facade now exposes opt-in final-request capture. The first-pass adapter snapshots its completed payload with the installed HTTPX JSON encoder immediately before dispatch. The followup adapter captures the exact `urllib.request.Request.data` bytes after all request shaping. Both leave the outbound request unchanged. Records contain full messages (including reasoning replay and tool exchanges), tools, request parameters, resolved provider profile, requested model, scope/run/round identity, raw wire hash/size, component hashes, and a separate hash of the redacted payload. Request headers are not recorded.

Successful stream-return paths append correlated outcome records with actual available usage and first-event/elapsed timing. First event is not asserted to be first text token. Requested and observed model are distinct; followup observed model is currently unavailable. A prepared request without an outcome does not prove dispatch, success, or zero usage. Exceptions, expiry, quotas and storage failure can leave incomplete evidence.

The existing assembly/cache and attention budget paths emit optional accounting for producer availability/timeouts/errors, awareness/tail gates, budget outcomes, unknown budget inputs and final assembly parts. Events carry hashes and character lengths without duplicating section content. Assembly records retain the assembled text, attention trace, excluded files and cache-hit status. Cached assemblies built before capture was enabled explicitly report unavailable accounting. No additional content selection, registry, scheduler, provider call or model-generated composition is introduced.

Accounting covers observed decisions, not every unexecuted branch. Final parts have ordinal rather than canonical semantic labels. Some scope/observer reasons are grouped. These limitations remain visible in records and must be resolved against the existing static inventory during the six-scenario audit; this implementation does not establish a complete section-by-section semantic disposition by itself.

The future-resolution helper and followup request builder were extracted from the large existing modules as required by repository guidance. Public behavior and entry points are preserved. No identity file, tool schema, prompt order, stable prefix, dynamic-tail placement or golden file was changed.

## Opt-in configuration and storage

Configuration is `CONFIG_DIR/prompt_capture.json`; storage is `LOG_DIR/prompt-captures`. Runtime directories are resolved using existing `core.runtime.config`, not the source checkout. Configuration must be a regular, non-symlink file owned by the runtime user with no group/other permissions (use 0600). Example shape, deliberately disabled:

```json
{
  "enabled": false,
  "run_ids": ["REPLACE_WITH_EXACT_AUTHORIZED_RUN_ID"],
  "expires_at": "REPLACE_WITH_FUTURE_ISO_TIMESTAMP_WITH_TIMEZONE",
  "max_records": 200,
  "max_record_bytes": 8000000,
  "deployment_label": "REPLACE_WITH_VERIFIED_DEPLOYMENT_ID"
}
```

Only explicitly listed, non-wildcard run IDs are eligible. First pass uses the existing run context; followup uses its explicit run ID. Missing, invalid, expired or insecure configuration disables capture. Removing the configuration or setting enabled false disables subsequent writes immediately; it does not delete old evidence. Legacy global prompt-dump sentinels remain separate and do not authorize this capture.

The capture directory is owner-only (0700), and both raw and review files are 0600. The review copy applies the shared secret redactor plus credential-key masking; it is NOT anonymized and must still be treated as private. Neither file should be published automatically. Raw files retain exact UTF-8 request bodies; review files omit the duplicate raw body and contain redacted parsed payloads. Storage errors fail closed for diagnostics without blocking the request. Failed paired writes attempt cleanup. Process termination can still leave a partial pair.

The quota is shared across all captures in the directory, including assembly/request/result records and previous runs: default 200 raw records, hard maximum 1000, maximum 8 MB per file by default (hard maximum 32 MB). Two copies are stored per record. Event collection is capped at 4096 with an explicit overflow count. There is no automatic retention deletion. Before an authorized audit, inspect available quota and archive/remove old evidence deliberately. Missing records cannot be interpreted as omitted prompt sections.

Source provenance is the disk revision plus selected source hashes at first capture in that process, not proof of the loaded module revision. The operator deployment label must be verified against the actual restarted process. Raw/redacted hashes are explicitly different evidence. `compare_wire` computes exact byte common prefix and first differing byte; it does not predict provider-internal cache-token boundaries.

## Validation

Final focused suite: **138 passed**. It covers both real outbound boundaries with capture on/off byte identity, Unicode bytes and input immutability, private storage and redaction, invalid grants, run isolation, concurrency/quota, symlink rejection, fail-closed redactor/storage behavior, paired-write cleanup, actual usage correlation, context reset/limits, producer fallback and exception preservation, existing followup behavior, attention budget, turn cache, section contracts and emitted-prefix tests. Tests write to temporary directories. The network guard blocked one existing followup test's attempted local connection; no provider request was sent.

`python -m compileall -q core apps/api scripts` and `git diff --check` passed.

The existing Code golden suite run alone remains **3 passed, 1 failed**, with exactly the pre-implementation mismatch: observed system hash `570a1f3621c75f5ce1dc19e32cb94b489df9447310ef19f1c3bf18b530a9d04e`, older expected `c47bf781cf9dce31c62dc493f50517c92bf3658f3e5ff9eb3122169790b37716`. Tools, section list and source guard pass in that isolated suite. Golden was not regenerated. An exploratory full assembly with accounting forced on also matched the pre-implementation observed hash; its repeated use alongside the golden harness exposed shared fixture state, so it was not retained as a second golden test. Isolated evidence is used for the baseline comparison.

This is local focused validation, not a full CI pass, behavior-quality evaluation, or live cache non-regression result. The two additional pre-existing audit-suite failures remain recorded in the earlier audit report.

## Remaining gate

No production deployment or activation was performed. The mandate requires separate owner approval for rollout and says to keep the current default until comparable repeated baseline/candidate measurements demonstrate non-regression. This scoped change creates the measurement capability; it does not complete the larger architecture redesign or its acceptance gate.

For an approved measurement rollout: verify deployed process/source identity; enable a short-lived exact-run allowlist; collect ordinary chat, reflective chat, substantive code, tool followup, compacted continuation and autonomous-envelope runs; inspect record completeness and redact reviewed examples; reconcile observed sections with the inventory. Separate first-pass and followup metrics. Use matched task/model/effort/route repetitions, actual input/hit/miss/output/reasoning usage, cost and timing, then agree a noise-based acceptance threshold. Keep original layout and golden protections while deciding any later architecture candidate. Disable capture after the bounded audit and verify normal request bytes remain unchanged.
