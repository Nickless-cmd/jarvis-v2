# Paste resolver authorization isolation

Task: side-9264959262. The in-flight map previously keyed only server URL, optional local-store scope, and paste ID. When credentials changed while a request was outstanding, another request with that same key reused its response without making its own authorized GET. This is demonstrated at the resolver boundary, both with no local store and with a reused store scope; it is not evidence that a production account disclosed content.

The key now includes authToken and uses a JSON tuple to avoid separator ambiguity. It exists only during the request in memory, is removed on success/failure, and is never logged or persisted. Existing same-credential coalescing and local-hit zero-network behavior remain covered.

Validation: two new negative controls failed before the change (owner-only fixture text returned instead of unauthorized); 91 focused tests pass after, including real local-store logic with fake-indexeddb, sync and Composer integration. TypeScript and web production build pass. React act warnings in existing Composer tests remain. No model/API probes were made.

This change covers resolver coalescing only. Real deployed Desk/PWA visual QA, component lifecycle behavior across identity changes, and standalone mobile support or direct owner-accepted blocker remain acceptance work. Browser inventory in this session had no open app tabs and no native-app access; it does not prove that no usable client exists on the machine.
