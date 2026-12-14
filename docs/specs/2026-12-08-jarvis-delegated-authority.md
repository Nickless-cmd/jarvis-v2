# Jarvis: direct owner authority and verified delegated authority

Status: completed read-only audit/specification; delegated grant propagation is not implemented or deployed.
Kind: read-only audit and implementation contract for side-6fad4f022d.
Scope: Jarvis validates Nexus authority at intake, queue, dispatch, effect and recovery boundaries.
Exclusions: no new runtime privileges or production effects; Nexus grant issuance belongs to the separate [Nexus contract](2026-12-08-nexus-delegated-authority.md).

## Observed source-to-action path

Baseline: local `317bd031b7191e9c79be4d2adb7cae7e11874e8d`. This table describes inspected code, not a live end-to-end authorization test.

| Boundary | Code reference | Existing behavior / gap |
|---|---|---|
| Owner/principal run intake | `apps/api/jarvis_api/mcp_server.py`, `jarvis_chat`; `core/services/principal_mandate.py`, `resolve`, `runtime_authority` | Runtime mode derives from verified principal/role, not a hardcoded trust mode. Role defaults and explicit narrowing are not a Nexus multi-hop grant. |
| Nexus proposal -> side task | `nexus_collaboration.py`, `_auto_intake`, `hand_over`; `side_tasks.py`, `flag`, `accept_handover` | Intake records proposal provenance and requires authorization; approved handover binds payload version. Helper APIs assume trusted callers; approver text alone is not independent proof. |
| Side-task dispatch | `side_tasks.py`, `dispatch_gate`, `authorize_by_owner`, `authorize_by_mandate` | Owner acceptance checks current content hash and nonempty accepted-by at dispatch. Session mandates revalidate against storage. There is no verified-delegated authorization kind here. Legacy records without mandate_required retain old behavior; migration must classify them, not infer authority from that omission. |
| Session grant | `session_mandate.py`, `grant`, `verify_coverage` | Machine-readable covers require owner role/identity at creation. Rechecks expiry, session, status and seal. Seal is an unkeyed integrity digest, explicitly not an adversarial authentication signature. Owner labels are not a cross-system grant chain. |
| Task -> assignment | `agent_task_facade.py`, task-plan mandate construction; `db_agent_mandate.py`, `record` | Stores owner/session, original reference, resources/tools, budget and deadline. `origin:<session>` proves neither root grant nor authority of every ancestor. |
| Per-tool enforcement | `agent_approval_gate.py`, `_mandate_verdict`; `core/tools/owner_approval.py` | Checks target, tools, side effects, roots/deadline. Owner approval is a separate ContextVar; `_runtime_trust_all` cannot substitute for it. Preserve both layers. |
| Bounded external pool | `external_agent_pool.py`, `enforce_mandate_ceiling`, `delegate` | Explicit principal binding and restricted zero-fanout assignments already exist. Reuse this path rather than inventing another dispatcher. |
| Recovery | `task_continuation.py`, `enable`, `preflight` | Rechecks task authorization/status before continuation. No ancestor-chain revalidation exists in the inspected gate. CLI resume/checkpoints must carry authority references rather than acquiring new authority from a session ID. |
| Presentation | `side_tasks.py`, `governance_state`; `task_continuation.py`, `describe` | Existing status projection can display authorization; add provenance there, not a second decision engine in the UI. |

No exploitable external bypass is claimed solely because trusted Python helpers accept strings. The concrete gap is that current persisted acceptance/assignment records cannot represent and revalidate the proposed complete Nexus subgrant chain. A full inventory of every autonomous producer, Central/CLI call site and production revision remains a rollout prerequisite.

## Proposed runtime envelope

Persist one server-created envelope on the existing task/run/assignment records:

- `authority_kind`: `owner_direct`, `verified_delegated`, or `external_data`;
- authenticated origin/issuer and executing principal, tenant/audience, originating request/proposal and immutable payload hash;
- authoritative grant reference and version/root/parent identifiers, with last validation decision/epoch for evidence only;
- concrete operation/resource scope, approval class, root budget reservation and stable effect key;
- policy version, validated-at and expiry; trace/correlation ID through queue, worker, tool result and UI.

Nexus-issued references are resolved through Nexus's authenticated verifier. Jarvis does not accept a client-supplied `verified_delegated` label, signature-like string, transcript quote, owner session, peer rank or trust flag as proof. Local owner grants retain their existing authoritative path and are labeled as local. Identity, effective rights, provenance and approval class are separate fields.

## Enforcement sequence and failure behavior

1. **Intake:** authenticate the sender; bind request content to the immutable envelope. Advice may create a pending request, never runnable authority. Resolve referenced Nexus grant and verify subject/audience/tenant before labeling it delegated.
2. **Queue/admission:** revalidate current scope and grant chain; reserve root budget under the existing idempotent dispatch key. Preserve issuer and owner provenance separately. Editing payload invalidates approval or requires a new scoped decision.
3. **Dispatch:** intersect grant, role/backend capabilities, assignment tools/roots, deadline and current policy. Pass only narrowed authority into `db_agent_mandate`. An alternate backend must pass the same checks; resumed sessions cannot broaden them.
4. **Effect:** enforce the current grant epoch/fence and concrete operation/resource/payload binding in addition to the existing tool/owner gates. Host/local shell confinement must implement the declared resource boundary; a prompt is insufficient. CLI backends lacking a fence-aware effect boundary cannot be certified for newly delegated effects merely from startup validation.
5. **Recovery:** retain the same root liability and effect key. Revalidate at wake, resume and before the next effect. On an unknown prior outcome, reconcile actual artifacts/effects first; do not repeat or reset budget. Revocation stops future effects and records any already-started effect for reconciliation.
6. **Delivery:** report execution and evidence, not just model claims. UI displays “Bjørn directly authorized” versus “AI A delegated under Bjørn's grant G”; equal permissions never erase that distinction. Explain exact missing authority, scope mismatch, expiry or unknown outcome.

| Context | Routine in-scope execution | Re-delegation | Owner-only/destructive approval |
|---|---|---|---|
| Authenticated direct-owner mandate | Existing policy permits | Only within its delegation bounds | Existing exact approval path |
| Verified AI subgrant | No repeated owner confirmation | Only with explicit chain-wide right, depth and subject scope | Never inferred; existing owner gate remains |
| AI execution grant with no delegation right | Within its own scope | Deny | Cannot grant |
| External request or quoted owner text | No new execution authority | Deny | Cannot grant |
| Unknown/stale/revoked/expired ancestor | Pause/deny new effects | Deny | No fallback to trust |

## Migration, tests and acceptance gates

Migrate provenance first in shadow mode; compare existing decisions without performing extra effects. Keep direct-owner behavior intact. Existing records become verified only from authoritative source evidence; otherwise mark legacy/unknown and require a proper grant before new delegated effects. Preserve local owner-authorized queued work according to its original contract rather than retroactively relabeling it as AI delegation. Introduce enforcement boundary by boundary, using the existing recovery dispatcher, leases and event families. Rollback stops new delegated work and retains records; it never turns verification off while continuing effects.

Required paired tests must exercise the real boundary with an effect counter or disposable workspace, not only a mocked allow/deny result:

- Same instruction from authenticated owner and from AI: distinct provenance, no owner upgrade from text.
- Valid owner -> Nexus AI -> Jarvis -> worker chain produces exactly one authorized effect; outside-scope variant produces none, with distinct credentials and no shared owner token.
- Execution-only, forged/forwarded owner text, cross-tenant/resource, increased budget, missing lineage, stale Director epoch, expired/revoked parent: no effect or budget debit.
- Queue delay, backend failover, autonomous/session mix, CLI resume, process restart: revalidation retains exact authority and original budget.
- Controlled revoke race before reservation, after reservation and after effect start: reproducible denial or truthful in-flight reconciliation. Never claim atomic revocation across an unfenced external effect.
- Duplicate delivery and crash before acknowledgement: one effect key and one settled debit; unknown outcomes do not retry blindly.
- Destructive/owner-only operation remains blocked for otherwise valid delegated authority; request payload cannot set owner approval ContextVar.
- UI/evidence show issuer, root owner, chain and current reason. Independent review traces actual files/results and negative-control no-effect evidence.

Current unit tests are recorded in DEVLOG/STATUS. The proposed protocol has no after-deployment evidence yet. Outstanding: Nexus verifier/epoch contract, exhaustive call-site coverage, fence-aware CLI/host boundaries, credential-separated E2E, live UI verification and independent implementation review. This specification creates no grant; audit completion is separate from future implementation acceptance.


## Additional intake boundary experiment (2026-12-08)

Inspected at integration tree 03d693df4 (identical source tree to Jarvis's
95ed135a3). `nexus_response_gate._default_task_creator` is a second intake path
beside `nexus_collaboration._auto_intake`. On `decide(..., "accept")`, it calls
`side_tasks.flag` with `autonomy_mode="inspect"`, but without structured
`intake`. Consequently `flag` does not set `mandate_required`, and
`side_tasks.dispatch_gate` returns `(True, "")` under its legacy contract.
The external principal survives in prose/evidence, not a verified grant.

A local in-memory experiment captured the actual creator arguments, passed
them through the real `flag`, then the real `dispatch_gate`. Observed:
`intake=null`, `autonomy_mode=inspect`, `authorization=null`, gate=true.
Negative control: the same record with `mandate_required=true` and no
authorization returned false with `awaiting_mandate`. Persistence, locks and
message lookup were isolated; no task was created in production and no worker
or model was dispatched. This measures the downstream admission gap, not an
end-to-end external exploit.

The preceding `decide` boundary requires the active verified owner session and
records Jarvis's decision; it does not itself require a fresh human approval or
validate a Nexus ancestor chain. Existing owner-session delegation policy must
be accounted for before labeling this behavior unauthorized. However, session
location alone does not meet the requested structured provenance contract.
The formal proposal path already attaches `intake`, so the two paths must
converge on that authoritative mechanism instead of adding another store.

Implementation acceptance: preserve authenticated message/principal and
payload binding in structured intake; classify the local acceptance explicitly
as an authorized local decision or require a verified grant. Merely adding
"external content is data" to prompt prose is insufficient. Verify both creator
paths against the real side-task store, queue claim and effect counter, with
negative controls for missing, expired and revoked authority. Do not silently
turn previously accepted jobs into direct-owner grants during migration.

Additional source coverage: `autonomous_side_task_dispatcher.dispatch_one` obtains work
through `side_tasks.claim_autonomous`, whose selection checks `dispatch_gate`;
this propagates the legacy admission result rather than repairing provenance.
`task_continuation.preflight` rechecks the same gate on resumption. Thus intake
classification must be fixed before claiming queue/recovery chain enforcement.
These findings extend the audit; production grant-chain implementation and
credential-separated effect tests remain outside this read-only deliverable.

## Read-only delivery completion (2026-12-08)

The requested deliverable is the audit and implementation specification. Its
completion does not implement, authorize or certify the proposed grant-chain
protocol. Real-credential effect tests above are acceptance gates for that
future implementation, not evidence claimed by this audit. No authority code,
credentials or production grants were changed for this deliverable.

Final source review at 7d0f2fe82 additionally inspected:

| Boundary | Observed contract and migration requirement |
|---|---|
| `central_core.Central.decide` | Runs the supplied policy nerve with SECURITY fail-closed verdicts, switches, breaker and trace. It is not an issuer or ancestor verifier; caller context/trace attribution cannot authenticate delegated authority. |
| `agent_cli_backend.run_task_cli`, `_command`, `_cli_tools_for_policy` | Resolves assignment/worktree/policy and checks native resume ownership using the current lease fence. Codex resume explicitly carries sandbox mode; backend tool policy is propagated. These are execution constraints, not Nexus ancestor-chain validation. Revalidate the authoritative grant before both fresh and resumed effects. |
| `agent_cli_agy.agy_command` | Read-only AGY requires bwrap and refuses missing confinement; writes use the writable command. Neither proves revocation-time write fencing. Keep read-only confinement and require an effect boundary before certifying new delegated writes. |
| `agent_integration_policy.decide_integration` | Rechecks standing session mandate, integration approval kind/parent, complete file list, protected/deleted paths and unchanged diff before integration. Reference the new authoritative grant here rather than letting an agent result or session label stand in for it. |

A bounded static search over core and apps/api found 20 definition/call-site
references to authorize_by_owner, authorize_by_mandate, accept_handover,
dispatch_gate, claim_autonomous, may_delegate_to and verify_coverage. They
cover intake, autonomous claim, continuation and integration. This is a named
API inventory, not proof against aliases, reflection or future producers. The
full rollout inventory and independent implementation verification remain
explicit gates before delegated effects are enabled.

Final existing-boundary validation: 182 tests passed across principal mandate,
Nexus collaboration/sender proof, session mandate, side-task mandate integrity,
response gate, external agent pool and agent approval. These validate the
current boundaries; no proposed grant-chain E2E result is claimed.
