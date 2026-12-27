# Render-ACK: credential gate for an incompatible pilot combination

Candidate on `codex/render-ack-credential-gate-20261226`, based on
`origin/main` `604d715c5`. This is a local change; no live flag, data, service,
merge or deployment was changed.

## Observed on CT105, 26 December 20:42–20:45 CET

Both health endpoints and the checkout reported
`e8249cab84fd5d050ad110faf7ed93b87569b32d`. The ACK pilot was on, while
`canonical_token_generation_pilot` and `flade_render_feedback_v1` were absent
(off). From 16:39 to 20:44, the journal showed 15 render offers and 14 POSTs
to `/chat/render-ack`: all 14 returned 404. Each authority rejection logged
`canonical_generation=NoneType`, with matching principal and present role.
Thirteen outcome records were `rendered/ukendt_tilbud_404`. There were no
successful ACK responses and no HTTP 5xx in the access lines. The ticket table
had one expired `unknown` row, no `render_failed` observation and no
`failure_context`; the column exists. A 404 ACK does **not** show whether the
client displayed the surface.

## Code contract and change

`/api/auth/login` intentionally issues a legacy token without
`canonical_generation` while the canonical-token pilot is off. Existing tests
assert this behavior. `/chat/render-ack` requires a signed generation claim
and rechecks account, role, workspace, session, generation, epoch, expiry and
revocation before accepting a client report. Relaxing those checks would make
an ambiguous or stale token authoritative for a render observation.

`flade_render_ack_state.enabled()` now requires **both** the ACK pilot and the
canonical-token pilot. An absent, false, malformed or unreadable token-pilot
state fails closed. With the live flag combination, the stream no longer
issues an offer that an ordinary login token cannot redeem. The report route
remains unavailable. The change does not add a token claim, accept a legacy
claim, turn on a flag or change a stored observation.

With both pilots on in an isolated runtime, a **new login** issues a token
carrying the generation claim. Existing legacy tokens are rejected by token
verification when the canonical-token pilot is on. `/auth/renew` preserves the
old token's claim shape; the legacy refresh-token path also cannot upgrade a
legacy record after the pilot is on. A new login or owner-controlled reissue
is therefore needed after a separate rollout decision. Merely retrying an old
ACK does not repair it.

## Verification

The isolated end-to-end server chain exercises login, middleware, tickets and
the ACK route with synthetic identities. It now uses the real flag gate instead
of overriding `enabled()`:

- ACK pilot on + canonical-token pilot off: no offer; `rendered` and
  `render_failed` reports return 404 and leave the observation `unknown`.
- After the canonical-token pilot is on: the legacy token remains rejected;
  a new login token carries a generation claim and `rendered` is recorded.
- With both pilots on: active `rendered`, then `interactive_ready`; active
  `render_failed` with an idempotent retry; late positive and late failure
  reports, including persistent failure context and one follow-up message.
- Existing authority/route tests cover wrong owner, revision, generation,
  epoch, revoked token, duplicate ACK, 425 retry, late persistence and
  fail-closed read errors. HTTP 204 is paired with stored observation checks.

The real Desk-client 425 retry test passed after installing the worktree's
locked Node dependencies. It observed repeated 425 responses followed by one
204, one stored `render_failed` observation with late `failure_context`, and
one follow-up message. No production request was generated for this change.

## Rollout and rollback

Deploying this candidate without changing flags would stop sending unusable
ACK offers and leave the pilot effectively off. It would **not** demonstrate a
successful live render ACK. Enabling `canonical_token_generation_pilot` needs
a separate owner decision and its own migration/identity gates; this candidate
does not make that decision or turn on `flade_render_feedback_v1`.

Rollback is a revert of this isolated commit before any flag decision. It
restores the prior offer behavior, including the observed legacy-token 404s.
No database migration or flag rollback is needed for this candidate.
