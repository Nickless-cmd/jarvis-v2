# Lukning 55 / 56 / 59 / 60 / 61 / 67 — autorisation og typede handlinger (2026-12-18)

Base aff26138c. Ingen commit, ingen merge, ingen live-DB. Kun målrettede tests.

## Produktionskode ændret (1 reelt hul, række 60)
`apps/api/jarvis_api/routes/chat.py:1052` ny `_kraev_svarer`, brugt i `chat_approve_tool` (:1083) og
`chat_deny_tool` (:1103). Før: tom `current_user_id()` → `answered_by=None` → ejertjekket i
`visible_runs_approvals.py:148` (`_ejer and _svarer and ...`) blev sprunget over, så et kald uden principal kunne
godkende/afvise et ejet kort. Nu: tom principal + `auth_required()` → 401. Auth slået fra (single-user dev)
bevarer gammel adfærd (kontroltest).

## Nye tests: `tests/test_flade_lukning_d5_autoritet.py` (18 passed)
Alle går gennem de rigtige route-funktioner med ægte manifest, kvitteringsvagt og genvalidering mod temp-DB;
kun værktøjsudførelsen er optaget for at tælle dispatch.

## Dom pr. række
- **55 — Bestået (server/route).** Gestus uden for server-manifestet (fremmed tool, fremmede argumenter, forfalsket
  widgetInstanceId, anden principal) → afvist, 0 dispatch: test_flade_lukning_d5_autoritet.py:39,46,61. Den scopede
  gestus udfører præcis manifestets `list_side_tasks {}`: :55. Produktionsguard: `flade_deferred_turn.py:208-213`
  (`_authorise_manifest`: id/tool/arguments skal være lig serverens manifest).
- **56 — Bestået (server).** Samme action-id to gange → 1 dispatch, andet svar `recorded`: :82; samtidigt dobbeltklik
  (asyncio.gather) → 1 dispatch: :89; nyt id samme revision → `stale_revision`, 0 ekstra dispatch: :100.
  Klientsiden (knap-disable i browser) IKKE målt — se Mangler.
- **59 — Bestået for klik-mandatet** (token-jti, rolle, konto, workspace, session-ejerskab, før-dispatch):
  test_flade_lukning_b4_58_59_60.py:136 (5 varianter) + nyt :109 (tilbagekaldelse EFTER claim, FØR dispatch →
  `component_unavailable`, 0 dispatch; guard `flade_deferred_turn.py:~425-432`). Den bredere
  delegations-mandatmodel er dækket separat i test_multi_hop_delegation.py (kørt nu: grøn, inkl.
  `test_revoking_parent_mandate_cascades_and_blocks_descendant_effects`:365), men flade-klikvejen bruger ikke
  `db_agent_mandate` — den er ikke bundet til den vej, og jeg har ikke konstrueret en binding.
- **60 — Bestået efter kodeændring.** Agent/delegeret principal afvist: b4:185 (agents-route 403), b4:230
  (chat-kort). Tom principal: tidligere xfail b4:252 (reelt hul) nu rettet; bevis :128 (approve+deny → 401, kort
  pending, 0 udførelser) og kontrol :139. test_multi_hop_delegation.py + test_owner_approval.py kørt: grønne.
  Bemærk: b4:252-xfail står stadig (strict) fordi den kører uden JARVISX_AUTH_REQUIRED; den skal ikke fjernes
  uden at beslutte at tom principal også skal afvises når auth er slået fra.
- **61 — Bestået.** Kort fra ægte `approval_runtime.build_request`, nyttelast ændret efter visning →
  afvist før udførelse: test_ui_acceptance_61_changed_payload.py:41, nyt via chat-ruten :158 (404, 0 udførelser),
  og agents-ruten afviser forkert digest og lader kortet være pending: :148.
- **67 — DELVIS.** Server-siden bundet gennem produktionsruten: tool-fejl/afvist → `failed`, typet kode
  (`tool_failed`), `retryable=false`, adresse = oprindelig widgetInstanceId/conversation/message, generisk
  besked uden lækage: test :181. Komponentniveau (NativeRichBlock.typetFejl.test.tsx 12/12 jsdom) kunne ikke
  genkøres her (ingen node_modules, ingen browser). Mangler: ægte server-fejl → ægte browser, der viser fejlen
  på det oprindelige kort (accept-harness).

## Kørt
- d5 + b4 + 61 + test_owner_approval + test_approval_runtime + chat-approval-tests: 59 passed, 1 xfailed (den strikte b4:252).
- Før ændring: 7 filer (b4, 61, multi_hop, owner_approval, approval_runtime, action_manifest, action_receipt): 112 passed, 1 xfailed.

## Mangler
- 56/67: klient/browser-måling (node_modules + harness).
- 59: ingen binding mellem flade-klik og delegations-mandatmodellen (designspørgsmål).
- 60: stadig åbent hvis auth bevidst er slået fra på en eksponeret instans.
