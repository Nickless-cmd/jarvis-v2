# Lukning C2 — widget-live og cancel (rækker 30, 47, 48, 49, 52)

Base 434db96ec. Ingen commit. Ingen live-DB (isolated_runtime).

## Rettet
- `apps/api/jarvis_api/routes/widgets_live.py` modul-docstring pkt. 4 var forældet («endnu ikke en attachment/workspace-binding»). Den beskriver nu, at bindingen findes bag pilot-flaget `widget_live_scope_pilot`, og at den er fraværende uden flaget.
- Ingen adfærdsændring i produktionskoden. Release i `_gen`s finally, `CancelledError`-håndtering, `_still_authorized` og `broker.close` i finally findes allerede. Målingen viser, at de virker. Der manglede tests, ikke kode.
- Nye tests: `tests/test_widget_live_cancel_closure.py` (6) og `tests/test_flade_ack_stream.py::test_cancel_mid_render_closes_connection_and_rejects_late_record`.

## Kørt (python -m pytest)
Samlet kørsel af test_widget_live_cancel_closure, test_flade_ack_stream, test_widget_live_authority, test_widget_live_scope_pilot, test_widgets_live og test_widgets_live_epoch: **66 passed**.

| Række | Test | Resultat |
|---|---|---|
| 30 | test_flade_ack_stream.py::test_cancel_mid_render_closes_connection_and_rejects_late_record (task.cancel med åbent tilbud → `broker._connections` tom, sen `record(...,'rendered')` = `rejected`) | passed |
| 47 | test_widget_live_cancel_closure.py::test_47_wrong_workspace_is_403_through_route (rigtig register → route → authorize; forkert workspace → 403; ingen lease) | passed |
| 47 | ::test_47_pilot_off_gives_no_binding (dokumenterer default: authorize kaldes ikke) | passed |
| 48 | ::test_48_revoke_mid_stream_sends_revoked_frame_and_releases (revoked-ramme uden data, stream slutter, lease 0). Eksisterende `test_widget_live_scope_pilot.py::test_widget_live_subscribe_reconnect_and_revocation` dækker token-revoke med ægte jti | passed |
| 49 | ::test_49_workspace_switch_mid_stream_revokes_and_releases (server-side) | passed |
| 52 | ::test_52_cancelled_sse_task_releases_lease (cancel under søvn i loopet → lease 1→0) | passed |
| 52 | ::test_52_slow_consumer_gets_no_unbounded_buffer (pull-baseret generator; ingen læsning → ingen nye snapshots) | passed |

## Hvad der fortsat mangler (præcis grund)
- **47 og 48 i drift: pilot-flaget er FRA som default** (`widget_live_authority.enabled()` giver False, når rækken mangler i `runtime_state_kv`). Uden flaget er der ingen attachment/workspace-binding og ingen revoke midt i strømmen. Jeg har ikke ændret default. Flaget slår samtidig live-kilder ud, der ikke er `system` (`widget_tools.py:134`), så det er en produktbeslutning. Jeg har ikke målt flaget i mål-runtime (ingen adgang). Rækkerne er kun lukket under flaget.
- **Klientdelen af 48/49** (`widgetLive.ts`, `WidgetBlock.tsx`, `WidgetBlock.live.test.tsx`): vitest er ikke kørt. `apps/jarvis-desk/node_modules` findes ikke i worktree'et. Jeg har heller ikke tilføjet en klient-test for workspace-skift. Dertil er `widgetBridgeVerified()` hårdkodet `false` (WidgetBlock.tsx:115, fra kortlægningen), så desk åbner ingen live-subscription i produktion. Klientdelen er derfor kun enhedstestet.
- **49 logout:** server-testen dækker kun kontoændring/workspace-skift, ikke en reel logout-hændelse i klienten.
- **52 backpressure:** der er ingen eksplicit grænse for en langsom læser. Det holder kun fordi generatoren er pull-baseret, og en blokeret skriver holder leasen, til den udløber efter 15 s uden renew. Jeg har ikke testet en SSE-skrivning, der hænger i selve transporten (kræver ASGI-server).
- **30, user-cancelled run:** «ack-status ikke rendered» for bruger-afbrudt run (`visible_runs.py:1703/1830`) er ikke målt. Kun broker-cancel er dækket.
