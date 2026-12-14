> **Status: DRAFT — accept- og E2E-testplan for skip-reply v2. Intet er kørt.**
> Hver sektion angiver hvad der testes, hvor det hører hjemme, og hvad der tæller
> som bestået. Alt skal være grønt i repoets CI før merge (se "Acceptgates før merge"
> nederst i planen).
>
> **Rettet 2026-12-10 efter GPT's PR #29-review:** E1's pre-set flag-objekter
> tester IKKE opsamlingen (GPT P2) — opsamlingen dækkes af
> `tests/test_samle_kontekst_v2.py` (stubbede services) og E2 (ægte DB).
> E4 er omskrevet: Discord-reaktionen er SLÅET FRA indtil en verificeret
> id-mapping findes — den gamle forventning om registreret + synlig
> Discord-reaktion gælder ikke længere. E7 er ny: `no_reply`-runtime efter
> GPT's rettede regler.

# Del E — Accept- og E2E-testplan for skip-reply v2

**Status:** plan + udkast til testcases. Intet er kørt her (ingen repo-checkout).
Alle tests skal køres i repoet før merge. Hver sektion angiver hvad der testes,
hvor det hører hjemme, og hvad der tæller som bestået.

## E1. Kontekstuelle negative cases (unit, del A)

Kilde: `tests/test_context_v2.py` i PR'en (rene unit-tests mod fabrikerede
`SvarKontekst`-objekter — ingen DB, ingen fil, ingen LLM). Bestået = alle cases
grønne. **Begrænsning (GPT P2):** pre-set flags tester beslutningen, ikke
opsamlingen — opsamlingen dækkes af `tests/test_samle_kontekst_v2.py` + E2.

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

**GPT's PR #29-regressioner (P1) — skal dækkes i E2, ikke kun med stubs:**

- 7+ rækker hvor spørgsmålet ligger uden for limit=6-vinduet → `ukendt`, svar.
- Første besked `"perfekt"`: tom historik (ankeret mangler) → `ukendt`, svar;
  forankret første besked (eneste række er den indkommende) → ren kontekst.
- Flere ubesvarede bruger-rækker → `ubesvaret_tidligere_besked`, svar.
- Go-ahead uden spørgsmålstegn (`"Skriv perfekt når jeg må fortsætte"`) →
  `go_ahead_invitation`, svar.
- DIL-valg: sidste assistent-tur med interaktiv ```jarvis-ui-flade (Choice/
  Radio/Checkbox/Button/Form) → `dil_valg_afventer`, svar; ren callout-flade
  → ikke veto. Verificér samtidig hvordan DIL-flader persisteres i
  `chat_messages` (fenced blok i assistent-rækken, som antaget her — ellers
  skal scanningen flyttes).
- Beskåret/ukendt historik: anker mangler, nyere rækker end ankeret, anker er
  ikke en bruger-række → `ukendt`, svar.
- Aktivt run i en ANDEN proces: start et run i api-processen, kald
  `samle_svar_kontekst` fra runtime-processen → `aktivt_run` (delt journal),
  svar. Samtidige beskeder i samme session under et levende run → svar.
- 31 fyrede wakeups hvor sessionens relevante er nr. 31 → veto (ikke ignoreret).
- `samle_svar_kontekst` uden `message_id` → `ukendt`, svar.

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
- **Reducer-sekvenser (GPT P2, dækket som unit-tests i
  `streamReducer.skipReply.test.ts` + E2E her):** normal→skip→skip→normal;
  forsinket skip under et nyt reelt run (ignoreres); passiv cross-device
  (skip under et fulgt run ignoreres); reconnect/reload efter skip; PWA/Desk —
  ingen tom boble, ingen hoved-fold uden indhold.

## E4. Discord-integration

**RETTET 2026-12-10 efter GPT's PR #29-review (P1): Discord-reaktionen er
SLÅET FRA.** Der findes ingen verificeret Discord-id → Jarvis `user_id`-
mapping, så hverken identitet eller præference kan afgøres i Discord. Den
gamle forventning (registreret + synlig Discord-reaktion) gælder ikke længere:

- `"tak"` i DM + i kanal → intet run, INGEN reaktion (hverken DB-registrering
  eller Discord-reaktion), stilheden står. Log-linjen "ingen reaktion
  (ukendt identitet/præference)" skrives.
- Når en verificeret mapping findes (separat opgave, ikke denne PR): re-aktiver
  register-first (DB-række før Discord-reaktion), og test da: stub
  `registrer_jarvis_reaktion` til `{"status": "error"}` → **ingen**
  `add_reaction`-kald; stub til exception → samme; turen skippes stadig.
  Stub `add_reaction` til `discord.Forbidden` → DB-rækken står, warning logges,
  skip'et står. DB-registreret og Discord-leveret testes som to tilstande.
- Fravalg: `message_reactions_enabled == False` for Desk-brugeren → ingen
  registrering/påstand i v2 (Discord-mappingen er uverificeret — kendt hul,
  ikke bestået).
- Dedup: reconnect-re-delivery af samme Discord `message_id` → én behandling.
- `guest`/ukendt bruger i public-kanal: dokumentér adfærd (beslutningspunkt,
  ikke implementeret her).

## E5. Flere samtidige brugere, opt-out, attachments/pastes, tool/approval/wakeup

- To brugere, samme session-mønster: skip i den ene session påvirker ikke den anden
  (kontekst er pr. session).
- Opt-out (`message_reactions_enabled == False`): skip sker stadig, ingen reaktion
  registreres eller påstås; `reply_skip_enabled = False` (globalt): altid-svar.
- **Reaktionspræference (GPT P1, dækket som unit-tests i
  `tests/test_reaktion_v2.py` + handler-tests her):** settings exception →
  ingen reaktion; opt-out → ingen reaktion; manglende bruger-id → ingen
  reaktion; DB-fejl ved registrering → ingen påstand om reaktion, stilheden
  står kun fordi den er selvstændigt berettiget (ellers fallback til normal
  behandling); reload → reaktionen vises højst én gang; idempotency/revision →
  re-POST giver samme reaktion, ingen ny revision.
- Attachments: besked med vedhæftning → svar (begge kaldere).
- Paste: besked med `[paste:<id> ...]`-reference → svar.
- Tool/approval/wakeup: skip under pending approval → kvittering, ikke godkendelse
  (godkendelsen bliver liggende; beslutningspunkt om skip skal undertrykkes — se
  PR_BODY_WIP2.md); skip under aktivt run → intet attach/nudge af det levende run.
- Model-valgt stilhed (hvis runtime-delen lander): `no_reply`-kald med gyldig
  enum-`reason` → samme lukning som deterministisk skip, `reason` skelnes i logs
  (`model_no_reply:*` vs. deterministisk); prosa ved siden af kaldet → normalt svar;
  ukendt `reason`/emoji → normalt svar; `"ok"` efter spørgsmål → svar, efter udsagn
  → må tie stille.

## E7. `no_reply`-runtime (ny, efter GPT's PR #29-review P1)

Kræver runtime-implementeringen i
`docs/specs/2026-12-10-skip-reply-v2-no-reply-design.md` (afsnit "Rettet
lukning for model-valgt no-reply"). Prompt aktiveres FØRST efter runtime:

- `no_reply` bevarer det reelle `run_id`: ingen anden `message_start`,
  ingen phantom-run, ingen dobbelt terminal.
- Gyldigt kald: ingen leveret tekst, ingen uafsluttet opgave/approval, ingen
  andre operationelle tool calls (inkl. samme batch) → lukning med
  `reply_skipped` som reason-signal på det reelle run.
- Ugyldigt kald (tekst leveret, opgave/approval åben, andre tool calls,
  forkert mandat/pending state ved server-side revalidering) → normal
  fortsættelse uden falsk terminal.
- Genbrug af eksisterende terminal-machinery, ikke et nyt system; begge modes
  (Chat/Code) og cache-gates (warm/live-paritet) dækket.

## E6. Acceptgates før merge (hårde)

1. E1–E5 + E7 grønne i repoets CI (inkl. `test_verify_silent_except` — grundlinjen
   holder; de to guarded loads er urørte).
2. Golden-review: Code-golden uberørt af chat-ændringen; ny prefix-epoke kræver
   warm/live-paritet for begge scopes + måling på de seks scenarier (del B §6).
3. `SystemEvent`-dokumentationen lister `reply_skipped` med sentinel-advarslen.
4. Koordinering af prompt-ordlyd mod Codex' A–D (`prompt-evidence-20261209/design-v1/`)
   — blokeret på adgang; Jarvis/Codex skal checke eller give adgang før merge.
5. `no_reply`-værktøjets runtime-del findes, før prompt-teksten merges.
6. GPT + Jarvis review. Codex review er udskudt til kvoten er tilbage (ikke
   blocker i denne runde, pr. Bjørn 2026-12-10). Ingen deployment som del af
   denne PR.
7. Ingen merge før både de eksisterende og GPT's nye blockers er lukket —
   hver blocker med evidens (fil + linje + test) i PR-beskrivelsen.
