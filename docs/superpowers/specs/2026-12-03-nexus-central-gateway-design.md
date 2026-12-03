# Nexus Central Gateway Design

## Intent

Give an active Nexus principal a small, server-authorized gateway to Central's existing read projections and existing inbox without exposing the house MCP surface, owner credentials, commands, mutations, secrets, callback locations, or private household data.

## Constraints

- The three public tools are `central_discover`, `central_read`, and `central_message`, mounted only on `/nexus`.
- Authorization uses the verified Nexus principal and the new collision-resistant capabilities `nexus.central.read` and `nexus.central.message`.
- Read areas are an explicit allowlist backed by the same projection builders used by `/central`; no HTTP forwarding and no alternate data stores.
- Projection output is recursively reduced: credentials, secrets, tokens, callback/network locations, filesystem paths, and user-identifying/private-content fields are removed. A projection that cannot be safely normalized fails closed.
- Unknown areas are denied and audited. Mutating `/central` routes, `/central/command`, user activity, and arbitrary arguments are not discoverable.
- `central_message` delegates to `nexus_inbox.post_to_jarvis`, preserving its principal-bound provenance, lineage, idempotency, rate limits, private body storage, non-gating source kind, and inability to start a run.

## Approaches

1. **Selected: explicit projection registry.** Map stable area names to the existing zero-argument projection builders. This keeps the gateway small, testable, and fail-closed while reusing source-of-truth code.
2. **Rejected: internal HTTP proxy to `/central`.** It would require owner-token reuse or an authorization bypass and could accidentally reach mutations.
3. **Rejected: one MCP tool per route.** It would duplicate the Central surface and make authorization and redaction harder to audit.

## Behavior

`central_discover` returns only areas permitted by the caller's active mandate. `central_read(area)` accepts one exact catalog name, evaluates that projection, redacts the result, and returns a structured error plus audit event for anything outside the catalog. `central_message` accepts the existing Nexus inbox message vocabulary and lineage fields and submits an external contribution, never an instruction or approval.

