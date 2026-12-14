# Muse UI findings: current review and bounded stale-status repair

Status: partial implementation and source review; not full MN-EIU acceptance.
Kind: evidence for side-a02c609438, item 6.
Source: nexus-file://chat-mode-review/nsf_efa9f3ce2c5e4b1c@rev:1#sha256:7b807c79300340e341bb03fc3252c667701462c3679f53a1bae7e9fc4b742ff2

The report was retrieved through authorized shared.file.read. It reviewed
c145e15c5 and 70261e279 statically, with no browser proof. The follow-up below
compares the current b6c628b4b source; old claims are not assumed still current.

| Finding | Current evidence | Remaining work |
|---|---|---|
| Desk phase fallback | ChatFlowPresentation excludes interrupted/error from normal delivery but still opens the phase on other non-working statuses; aborted artifacts are separately labeled | Authoritative phase/history semantics and real interruption/reconnect acceptance remain with Jarvis's MN-EIU work |
| Epoch/revision reset | widget_dokument handles epoch changes and d.ramme heartbeat; client envelope preserves epoch/ramme | Live server/widget restart proof remains separate; no restart was induced for this review |
| Code legacy answer gate | RaekkeTranskript legacy fallback still counts image/file/video as answer-started | Review and test that legacy path before claiming universal phase gating |
| Invisible stale state | WidgetBlock/WidgetFlade did not consume onStatus or display a client-owned stale indicator | Repaired here, as described below; installed native-app and browser production acceptance remain separate |
| Instance/auth boundary | Server descriptor/request carry instans; widgets_live still uses the non-strict owner helper, and sandbox envelope/checks do not carry/verify instans | These are static observations, not proof of an exploitable production bypass; Jarvis retains ownership of this boundary |

## Stale indicator implementation

Both clients now display “Data kan være forældede” when the stream reports a
disconnect or no frame arrives within the descriptor's bounded stale interval.
Opening/reopening a connection does not assert freshness: only a data or
heartbeat callback clears the indicator. Timers and callbacks are inert after
cleanup. Re-rendering the warning does not replace the iframe document.
Mobile displays the warning inline and in its fullscreen view; a live descriptor
without API configuration is also visibly stale instead of silently appearing live.

The pure freshness observer is identical in both client packages and both
implementations are exercised by the same clock-driven tests. Real component
tests exercise the subscription callbacks and visible status, including mobile
fullscreen and recovery. The transport is simulated; no browser/device result
is inferred from these tests.

Validation: 40 focused Desk tests and 30 mobile component tests pass. Both
TypeScript checks pass. Existing Desk tests produce act warnings also present
before this change. No phase gate, live route, authorization rule or instance
binding is changed by this patch. Coordination was sent to Jarvis in Nexus;
message receipt is not treated as acknowledgement or acceptance.

## Bound-owner stream admission follow-up

The live route now rejects an empty identity before calling the shared strict
owner gate, including when the development unbound-owner exception is enabled.
Two negative controls failed before the correction. Peer/guest callers remain
denied before snapshot reads; a bound owner receives a real generated SSE data
frame in the isolated route test. The focused widget/epoch/document/composition
suite passes 88 tests. These are route-level tests with injected identity, not
credential-separated production UI acceptance.

The instance regex still does not establish attachment/workspace ownership;
that work remains open with Jarvis's broader presentation changes. The route's
opening contract now says this explicitly rather than claiming a binding it
does not enforce. Existing instance ids and client transport are unchanged.

## Instance correlation through both clients

A widget's document now gets a fresh UUID even when the same HTML is delivered
twice in one run. Both live transports check source and instance before
processing epoch, revision and heartbeat; both sandbox envelopes carry the
instance. The generated sandbox script rejects a supplied mismatched instance
before touching data, revision or its stale timer. This prevents a foreign
high-revision frame from poisoning later valid data, and a foreign heartbeat
from keeping the wrong document fresh.

Five regressions failed before the change: one real generated-document
collision test and four tests against the actual Desk and mobile transport
implementations. Tests additionally execute the actual server JS template with
both object and string envelopes, proving foreign frames cannot change data
or freshness and subsequent valid frames recover. Validation: 73 Python,
23 Desk/cross-client transport+template and 28 mobile component tests pass.
Mobile typecheck passes. These are isolated tests, not installed-app proof.

Compatibility: the existing server already includes instance in SSE frames.
Updated clients keep working with older descriptors and documents. Older
installed hosts omit instance when building sandbox envelopes, so the sandbox
retains that legacy path during rollout; an explicit mismatch is rejected.
New clients reject missing instance at the server transport boundary. Native
clients must update to obtain that protection; full strict sandbox enforcement
cannot be certified while the compatibility path remains. A specific test
keeps the existing native-host envelope working with newly packed documents.
Desk typecheck and web build also pass. The UUID is not a bearer credential and does not close
the server attachment/workspace authorization gap. No instance registry or
new permission store is introduced by this checkpoint.

## Legacy Code fold heuristic

A rendered file alone reproduced premature closure of the active Code work
fold while `finalAnswerStarted=false`. The legacy fallback now counts media
as answer content only in completed history; live runtime/text semantics are
unchanged. Tests cover image, file and video arrival, transition to declared
answer start, and attachment visibility in persisted history. All 158
transcript tests pass (one existing measurement skipped), with TypeScript and
web build passing. This is a fold-state repair, not a universal artifact
mounting/phase gate or installed-native acceptance.
