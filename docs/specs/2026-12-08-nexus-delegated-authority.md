# Nexus mandate provenance and bounded delegated authority

Status: completed read-only audit/specification; proposed grant-chain behavior is not implemented or deployed.
Kind: read-only audit and implementation contract for side-fb3a13f45e.
Scope: Nexus owns grant issuance, validation, revocation and authority provenance.
Exclusions: no new permissions, credentials, production grants, model calls or live effects; Jarvis enforcement is a separate work item.

## Evidence and present boundaries

Source baseline: `317bd031b7191e9c79be4d2adb7cae7e11874e8d` on the local side-task branch. Function references below identify inspected code; this is not certification of every entry point or the deployed revision.

| Existing authority | Inspected source | Observed behavior and limit |
|---|---|---|
| Authenticated transport principal | `apps/api/jarvis_api/mcp_server.py`, `_principal_fra_request`, `nexus_hand_over` | Handover checks both a principal ID and owner role before approval. Transport access alone is not a delegated execution grant. |
| Nexus capability and principal configuration | `core/services/nexus_collaboration.py`, `resolve_principal`, `resolve_external` | Explicit principal records, allowed recipients and capability sets; revoked or unreadable revocation state denies resolution. No multi-hop grant chain in these resolved records. |
| Closed operation registry | `core/services/nexus_operations.py`, `act`; `nexus_ops_agent_pool.py`, `OPERATIONS` | Registry maps operations to capabilities and services. `approval=owner` cannot be approved through `act`. Reuse this registry. |
| Proposal acceptance | `nexus_collaboration.py`, `approve_proposal`, `hand_over` | Approval binds an exact payload hash; handover recomputes it and uses versioned deduplication. Service helpers rely on the authenticated caller boundary for approver identity. |
| Signed sender record | `core/services/nexus_sender_proof.py`, `sign_record`, `verify_record` | Server-derived per-principal HMAC binds message fields. Integrity/attribution does not grant execution rights, establish a human sender, or prove an externally held independent private key. |
| Existing bounded delegation | `core/services/external_agent_pool.py`, `enforce_mandate_ceiling`, `_agent_mandate`, `delegate` | Principal binding, side-effect ceiling, restricted tools, capacity/budget checks, zero onward depth/fanout, existing dispatch engine and lineage. This already authorizes limited work without another owner approval. It is not a general subgrant tree. |
| Assignment authority | `core/runtime/db_agent_mandate.py`, `record` | Immutable assignment row with roots/tools, deadline, budget, depth and fanout. `original_mandate_id` is a reference string, not an authenticated ancestor-chain proof. |

Search of `core` and `apps/api` found no `parent_grant_id`, `root_owner_grant_id` or `director_epoch` implementation in the inspected authority path. `reference_contract.py` has resource-access grants; those must not be reinterpreted as execution grants. No independent Director service/epoch contract was established by this audit; its integration is an explicit dependency.

## Proposed authoritative contract

Extend the existing Nexus authority service and persistence boundary with versioned grant records and validation operations. Do not copy grants into a second editable Jarvis registry. Existing principal/capability policy remains an intersecting ceiling, not a second source that can widen a grant.

A grant record contains:

- `grant_id`, immutable `version`, `authority_kind` (`owner_direct` or `delegated`), `root_owner_grant_id`, nullable `parent_grant_id`;
- authenticated `issuer_principal`, `subject_principal`, audience/recipient, tenant, exact resources/workspace roots, allowed operations and side-effect ceiling;
- `issued_at`, `not_before`, `expires_at`, constraints, explicit `can_delegate`, remaining depth, permitted delegate subjects;
- budget units/currency, maximum liability, root reservation reference; root budget is shared, never cloned into each child;
- issuing policy version, revocation epoch, authenticated approval reference and payload hash; Director epoch only when a validated Director participates;
- revocation state, timestamp/reason and audit reference. The authentication scheme/key version is server-managed, never model supplied.

Requests/advice are a separate envelope kind, not a grant with an empty scope. An owner's quoted words, authenticated AI message, forwarded owner message, peer rank or thread membership cannot produce `owner_direct`.

For an effect e and complete ancestor chain G:

`permitted(e) = authenticated_subject AND valid_chain(G) AND e ∈ intersection(scopes(G), current_policy, recipient_capabilities) AND budget_reserved(e) AND approval_class_satisfied(e)`.

At creation, require that the authenticated caller is the parent subject and has explicit onward-delegation authority. Validate all ancestors, immutable parent/root links, tenant/audience, expiry, version, depth and resource/operation subsets. Reject cycles, unknown fields that affect authority, missing ancestors, self-approval and any widening. A child may execute without being allowed to delegate. Direct-owner and delegated provenance remain distinct even if effective scopes match.

| Operation | Direct authenticated owner | Verified AI subgrant | Request/advice or invalid chain |
|---|---|---|---|
| Read in named scope | Existing policy applies | Allow within full intersection | Existing read capability only; no authority inherited from prose |
| Routine bounded effect | Existing explicit mandate/policy applies | Allow without repeated owner approval | Deny effect; keep proposal or request proper approval |
| Issue child grant | Explicit delegation permission required | Require every ancestor's onward permission, subject restriction and depth | Deny |
| Approve owner-only/destructive operation | Existing concrete approval gate | Cannot manufacture owner approval | Deny |
| Broaden budget/resource/recipient | New owner-authorized grant version | Deny | Deny |
| Revoke descendants | Owner/root policy or explicitly scoped revoker | Only explicitly authorized revocation scope | Deny |

## Execution, race handling and recovery

Validation occurs both at grant creation and immediately before each effect, including delayed jobs, retries, resumed CLI sessions and workflow transitions. A cached admission decision is evidence of admission only. Unavailable authority/revocation state pauses new effects; it never becomes a permissive fallback.

Reuse existing leases/fencing, outbox and idempotent assignment mechanisms. Add a bounded execution reservation binding grant version/epoch, operation, resource, exact payload hash, budget and stable effect key. Reservation and revocation ordering must be serialized by the authority service. The effect boundary must validate the current fence; a remote effect that cannot check this fence needs a brokered boundary before rollout. Merely checking a timestamp before a subprocess starts does not close the revoke-versus-effect race.

Revocation invalidates unstarted descendant reservations and blocks further effects. An effect already past its documented point of no return is recorded as in-flight and reconciled; do not claim that revocation undoes it. Crash after dispatch but before acknowledgement produces `outcome_unknown`, lookup/reconciliation under the same effect key, not blind retry. Actual usage settles the root reservation; unknown liability remains reserved until resolved. Never multiply a root budget by fanout or reset it on resume.

## Migration and acceptance

1. Inventory all current issuers/callers and freeze the operation/resource vocabulary. Preserve current principal policy and bounded pool behavior.
2. Add the Nexus grant facet, authenticated verifier and audit events, initially shadow-only. Import only grants with verified source approval; preserve provenance/version. Legacy text or unsigned rows remain legacy/request-only.
3. Add reference-only propagation to consumers, then enforce at intake and effect boundaries. A disabled verifier disables delegated effects, not their guards. Keep the existing direct-owner path under its existing checks.
4. Exercise failure injection and credential-separated E2E below before enabling new delegation classes. Migrate queued jobs explicitly; do not silently relabel them as owner grants. Rollback retains history and blocks new delegated execution.

Required tests and observable acceptance:

| Scenario | Required evidence |
|---|---|
| Owner -> AI -> different AI -> bounded effect | Distinct real credentials, authenticated root/parent links, one permitted effect, truthful UI; no repeated owner prompt |
| Execution-only AI attempts delegation | Denial and zero child grants/effects |
| Scope, recipient, tenant, budget or depth expansion; cycle/unknown ancestor | Denial before reservation and zero effect |
| Forged owner text or forwarded message | Request-only provenance; no grant or owner approval |
| Expired/revoked parent; stale policy/Director epoch | Refusal at queue dequeue and effect boundary, even after prior admission |
| Concurrent revoke vs effect | Controlled barrier demonstrates ordering; either no effect or explicitly recorded pre-revocation in-flight effect |
| Replay/crash/unknown acknowledgement | Same effect key; no duplicate effect or duplicate budget debit |
| Owner-only/destructive call | Valid AI chain still cannot bypass concrete owner approval |
| Verifier outage, malformed chain, legacy migration | Fail closed with actionable reason and preserved evidence |

Existing tests run for this audit are recorded in DEVLOG/STATUS. They validate current contracts, not the proposed chain. Real credential-separated E2E, Director integration, cross-process fencing and UI presentation remain unperformed acceptance work. No tokens or authentication material were read for this audit.


## Alternate message-acceptance intake (2026-12-08)

The separate Jarvis audit now reproduces a provenance gap in
`nexus_response_gate._default_task_creator`: accepted messages create an
inspect-mode task without structured `intake`; the legacy side-task dispatch
gate admits it without an authorization record. Its preceding owner-session
check remains in force. This is a downstream admission experiment, not proof
of an external caller bypassing authentication or producing a live effect.

Include this path alongside `nexus_collaboration._auto_intake` and `hand_over`
in migration. Nexus's authenticated message identity must remain distinct from
a verified delegated grant. The existing message decision and proposal approval
must bind to the same authority envelope when they authorize execution, while
retaining their different provenance. The paired real-store/effect tests in the
Jarvis specification are a prerequisite to certifying that convergence.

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
