# Critical Prompt Bridges Design

## Intent

Repair the documented heartbeat prompt-chain omissions so active critical
self-knowledge reaches the heartbeat model, and restore two dead state bridges.

## Constraints

- Keep the existing architecture and state ownership.
- Do not increase the ordinary `self_knowledge` budget.
- Preserve `NoUserContextError` as the relational ownership boundary.
- Extract a natural unit before changing logic in files over 2,000 lines.

## Approach

Critical self-knowledge gets a distinct, heartbeat-only `must_include` budget
lane. It is rendered before foreground/background content and may overshoot the
ordinary attention envelope; this is smaller and safer than raising the broad
self-knowledge budget. The existing compass DB getter and mood oscillator
surface supply the two dead bridges. Relational warmth remains absent without a
user context, but the expected omission becomes observable in logs.

Alternatives rejected: merely ordering critical first still clips later critical
entries; silently assigning an implicit user violates relational ownership; new
state stores would duplicate existing truth.
