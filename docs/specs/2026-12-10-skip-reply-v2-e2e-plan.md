> **Status: DRAFT — accept- og E2E-testplan for skip-reply v2. Intet er kørt.**
> Hver sektion angiver hvad der testes, hvor det hører hjemme, og hvad der tæller
> som bestået. Alt skal være grønt i repoets CI før merge (se "Acceptgates før merge"
> nederst i planen).

# Del E — Accept- og E2E-testplan for skip-reply v2

**Status:** plan + udkast til testcases. Intet er kørt her (ingen repo-checkout).
Alle tests skal køres i repoet før merge. Hver sektion angiver hvad der testes,
hvor det hører hjemme, og hvad der tæller som bestået.

## E1. Kontekstuelle negative cases (unit, del A)

Kilde: `parts/a-context/test_context_v2_draft.py` (221 linjer, `py_compile`-OK,
ikke kørt). Rene unit-tests mod fabrikerede `SvarKontekst`-objekter — ingen DB,
ingen fil, ingen LLM. Bestået = alle cases grønne.

- `"fint"` / `"perfekt"` / `"godt"` / `"modtaget"` + ventende spørgsmål → svar.
- 👍 / ✅ / 😀 + ventende spørgsmål → svar (uden repertoire-antagelse).
- `pause_and_ask` + `"fint"` / `"perfekt"` / 👍 → svar.
- Samme ord + klar kontekst (`SvarKontekst.ingen_ventende()`) → stilhed (🙂/🙏 som i v1).
- Hvert veto for sig (godkendelse, aktivt run, plan mode, åben side-opgave,
  fyret wakeup) → svar.
- `context=None` → svar. `ukendt=True` → svar. `samle_svar_kontekst("")` → `ukendt`,
  kaster aldrig.
- v1-adfærd bevaret med klar kontekst: `"ja"`/`"nej"`/`"ok"` svarer stadig, `"?"` i
  teksten svarer, vedhæftning svarer, paste-reference svarer, lang besked svarer,
  flag fra svarer.

## E2. Integration: kontekst-samleren mod test-DB

Seed en session med, ét flag ad gangen + samlet:

- (a) sidste assistent-række `"Skal jeg fortsætte?"` → `spoergsmaal_afventer`.
- (b) en `pause_and_ask`-tool-række + ægte `tool_result_store`-post →
  `pause_and_ask_afventer`. Verificér samtidig resultatets persistede form
  (dict vs. JSON-streng — del A åbent punkt 2).
- (c) et `pending_for_session`-kort → `godkendelse_afventer`; et **udløbet** kort
  → IKKE veto (fælden fra del A §2.1).
- (d) `plan_mode=1` → veto; DB-fejl ved opslag → veto (`fail_closed=True`).
- (e) en åben side-opgave med `arbejds_session` → veto.
- (f) en `fired` wakeup for sessionen → veto; én for en anden session → IKKE veto.
- Negativ integration: almindeligt udsagn som sidste assistent-række + `"perfekt"` →
  `reply is False` med ægte samlet kontekst.
- Mål `samle_svar_kontekst`-latens pr. kald (målet <10 ms; dyreste led er
  `arbejds_session_for`s fillæsning).

## E3. E2E: route → SSE → streamReducer → Desk/PWA → persistens / reaction reload

- Start en skip-tur via `POST /chat/stream/v2` med `"modtaget"` efter et almindeligt
  assistent-svar. Assert SSE-sekvensen: `message_start` → `system_event`
  (`reply_skipped`, payload med `reason`, `message_id`, `reaction_registered`) →
  `message_delta(stop_reason="end_turn")` → `message_stop`. Ingen content-blok.
- Assert i Desk (statisk + browser, hvis harness findes): ingen assistent-boble,
  status forlader `working` på `message_stop`, ingen stale fold, ingen tom række
  i transcriptet, ingen `delivery_committed`.
- Assert persistens: brugerbeskeden findes præcis én gang; ingen assistent-række;
  ingen `visible_runs`-række; usage 0/0.
- Assert reaction reload: `GET /sessions/{id}/assistant-reactions` returnerer
  reaktionen; Desk viser den på brugerens besked efter stream-slut. Mobil: reaktionen
  er usynlig indtil parity besluttes (dokumenteret hul, ikke testfejl).
- Retry: re-POST samme besked inden for dedup-vinduet (900 s) → samme `message_id`,
  reaktion højst én gang (noop, ingen ny revision).
- Flere skips i samme session: to skips i træk må ikke tælle som replay af samme run
  (guards), og `observedChatRuns` må ikke miste observationer.
- Restart/reconnect: afbrudt skip-stream mellem `message_start` og `message_stop` →
  klienten må ikke resume et ikke-eksisterende run (404 `run_unknown` er acceptabelt
  som udfald, men guard'en skal forhindre resume-forsøget); efter reconnect er
  tilstanden `done`, ikke fastlåst `working`.

## E4. Discord-integration

- `"tak"` i DM + i kanal → intet run, reaktion registreret + synlig Discord-reaktion.
- Stub `registrer_jarvis_reaktion` til `{"status": "error"}` → **ingen**
  `add_reaction`-kald; stub til exception → samme; turen skippes stadig.
- Stub `add_reaction` til `discord.Forbidden` → DB-rækken står, warning logges,
  skip'et står.
- Fravalg: `message_reactions_enabled == False` for Desk-brugeren → ingen
  registrering/påstand i v2 (Discord-mappingen er uverificeret — test markerer
  det som kendt hul, ikke som bestået).
- Dedup: reconnect-re-delivery af samme Discord `message_id` → én behandling.
- `guest`/ukendt bruger i public-kanal: dokumentér adfærd (beslutningspunkt,
  ikke implementeret her).

## E5. Flere samtidige brugere, opt-out, attachments/pastes, tool/approval/wakeup

- To brugere, samme session-mønster: skip i den ene session påvirker ikke den anden
  (kontekst er pr. session).
- Opt-out (`message_reactions_enabled == False`): skip sker stadig, ingen reaktion
  registreres eller påstås; `reply_skip_enabled = False` (globalt): altid-svar.
- Attachments: besked med vedhæftning → svar (begge kaldere).
- Paste: besked med `[paste:<id> ...]`-reference → svar.
- Tool/approval/wakeup: skip under pending approval → kvittering, ikke godkendelse
  (godkendelsen bliver liggende; beslutningspunkt om skip skal undertrykkes — se
  PR_BODY.md); skip under aktivt run → intet attach/nudge af det levende run.
- Model-valgt stilhed (hvis runtime-delen lander): `no_reply`-kald med gyldig
  enum-`reason` → samme lukning som deterministisk skip, `reason` skelnes i logs
  (`model_no_reply:*` vs. deterministisk); prosa ved siden af kaldet → normalt svar;
  ukendt `reason`/emoji → normalt svar; `"ok"` efter spørgsmål → svar, efter udsagn
  → må tie stille.

## E6. Acceptgates før merge (hårde)

1. E1–E5 grønne i repoets CI (inkl. `test_verify_silent_except` — grundlinjen
   holder; de to guarded loads er urørte).
2. Golden-review: Code-golden uberørt af chat-ændringen; ny prefix-epoke kræver
   warm/live-paritet for begge scopes + måling på de seks scenarier (del B §6).
3. `SystemEvent`-dokumentationen lister `reply_skipped` med sentinel-advarslen.
4. Koordinering af prompt-ordlyd mod Codex' A–D (`prompt-evidence-20261209/design-v1/`)
   — blokeret på adgang; Jarvis/Codex skal checke eller give adgang før merge.
5. `no_reply`-værktøjets runtime-del findes, før prompt-teksten merges.
6. Jarvis + Codex review. Ingen deployment som del af denne PR.
