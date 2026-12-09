# Widget phase gate during stalled transports

## Scope

The 8 December Muse review identified that a client status other than `working`
could release generated presentations without the runtime's terminal phase
signal. The current Desk implementation had already distinguished `error` and
`interrupted`, but still treated `hung` and `reconnecting` as if delivery had
finished.

## Change

Desk now treats `working`, `hung`, and `reconnecting` as unresolved for
generated presentations. They remain withheld until `final_answer_start` sets
the runtime-owned phase. `error` and `interrupted` retain their existing
interrupted presentation behavior. Completed legacy history retains its
status-based fallback for old persisted turns.

Code presentation also keeps its work fold open and prevents its pacing handoff
for `hung` and `reconnecting` until the runtime confirms the final-answer phase.

## Validation

- `ChatFlowPresentation.afbrudt.test.tsx`: 8 passed, including new `hung` and
  `reconnecting` cases.
- `MessageRow.test.tsx`: 26 passed, including Code-mode transport cases.
- `RaekkeTranskript.mediaPhase.test.tsx`: 4 passed.
- `streamAcceptance.test.ts`: 4 passed; its type guard uses an explicit narrow
  cast for the legacy `tool_result` comparison.
- Related Desk suites (`ChatFlowPresentation.afbrudt`,
  `RaekkeTranskript.mediaPhase`, `streamReducer`): 68 passed.
- `npm run build:web`: passed. Existing Rollup dependency/chunk-size warnings
  remain.

This is a focused Desk regression fix. It is not live browser evidence, does
not establish installed mobile behavior, and does not close side-a02c609438.
