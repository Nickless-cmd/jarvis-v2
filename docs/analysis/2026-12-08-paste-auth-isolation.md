# Paste resolver authorization isolation

Task: side-9264959262. The in-flight map previously keyed only server URL, optional local-store scope, and paste ID. When credentials changed while a request was outstanding, another request with that same key reused its response without making its own authorized GET. This is demonstrated at the resolver boundary, both with no local store and with a reused store scope; it is not evidence that a production account disclosed content.

The key now includes authToken and uses a JSON tuple to avoid separator ambiguity. It exists only during the request in memory, is removed on success/failure, and is never logged or persisted. Existing same-credential coalescing and local-hit zero-network behavior remain covered.

Validation: two new negative controls failed before the change (owner-only fixture text returned instead of unauthorized); 91 focused tests pass after, including real local-store logic with fake-indexeddb, sync and Composer integration. TypeScript and web production build pass. React act warnings in existing Composer tests remain. No model/API probes were made.

This change covers resolver coalescing only. Real deployed Desk/PWA visual QA, component lifecycle behavior across identity changes, and standalone mobile support or direct owner-accepted blocker remain acceptance work. Browser inventory in this session had no open app tabs and no native-app access; it does not prove that no usable client exists on the machine.

## Display lifecycle follow-up

The shared PasteReferenceChip had a separate lifecycle gap: text remained in component state after credentials, server, reference or account changed. An outstanding request also retained the ability to replace new-account content. Its alive guard was set false during StrictMode cleanup and never restored on setup.

The outer component now tracks those context values and advances an opaque numeric child key on change. React retries the guarded state adjustment before committing children; all old display, loading and error state is discarded together. Credentials are not put into React keys or DOM attributes. The old mount's cleanup blocks delayed results, and effect setup resets the live guard for StrictMode. Equivalent config objects preserve the existing cache and fold behavior.

Seven component tests cover four context changes, a delayed old response after the new response, StrictMode, and equivalent-config folding without refetch. Six fail on the old source; all seven and the existing 91 focused paste tests pass after (98 total). TypeScript/web build passes. No inference calls or authenticated live paste probes. Desktop release 0.6.545 was already building separately when this patch was prepared; that existing tag does not contain these paste fixes and is not modified.

## Duplicate retry follow-up

syncMany deduplicates identical content, then marks each follower syncing before copying the lead reference. On a subsequent send attempt the follower is already synced, so markSyncing correctly refuses the lease. The caller wrongly interpreted this as busy forever. This blocks direct helper retries that include confirmed duplicates. The production usePendingPastes hook filters already-synced entries before calling syncMany, so a blocked normal Composer send was NOT reproduced.

A refused follower lease now reads current durable state: a complete synced reference is reused, a deleted record is gone, and genuinely unfinished state stays busy. It does not use stale input snapshots or reupload confirmed content. Two negative controls use the real local store with fake-indexeddb; both fail before, and the complete 100-test focused paste set passes after. One control retries after all uploads succeeded, the other after an unrelated upload failed. They assert one upload for repeated content, unchanged attempts and identical canonical references. TypeScript and web production build pass. This remains client test evidence, not a live user send.

## Unsent draft retention

Cleanup previously selected every synced record, including uploaded pastes whose message had not been sent. listDraft recovers drafts from those records, so age/size eviction also removed the pending chip and its only durable draft link. Two negative controls reproduce the deletion under 14-day retention and zero cache budget. They now preserve exact text/reference across a new store instance and permit eviction only after markSent. The actual first-use cleanup path is covered as well. Existing eviction fixtures now explicitly acknowledge their messages; genuine sent-cache eviction remains exercised.

The filter requires state=synced, sentAt non-null and draftKey null. Unsent drafts can exceed the evictable-cache budget; deletion is not used to pretend that they fit. This does not impose a new hard storage quota. All 102 focused tests pass; desktop version 0.6.548 is prepared for the existing gated release workflow. Publication and authenticated visual QA must be verified separately.
