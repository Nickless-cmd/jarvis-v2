# Revision 2 — Præciseringer indarbejdet i det hændelsesdrevne designdokument

**Status:** Design & Review only. Ingen implementering, ingen aktivering, ingen ændring i `core/`, `apps/` eller `scripts/`.
**Reviderer:** `2026-12-04-chat-mode-event-driven-instructions-design.md` (506 linjer, commit `829a62679`)
**Grundlag:** Bjørns syv præciseringer (4/12-2026) + GPT's uafhængige review (`nxm_6689aedf60254b7b96ec`) + egne målinger på `jarvis.db` (read-only) og `git` på `main @ 399ecd704`.
**Sideopgave:** `side-48e311cc45` · **Assignment:** `asg-1cd38e16e2594756`

> Denne revision erstatter ikke det oprindelige dokument. Den angiver præcis hvilke sektioner der ændres, hvorfor, og med hvilket bevis. Hvor det oprindelige dokument er korrekt, står det uændret.

---

## R1. Evidens er ikke det samme som scope-relevant evidens

Det oprindelige dokument (§6.1, §7.1.1) behandlede «autentisk» som én egenskab. Det er forkert. Hver fixture skal bære fire felter mere: **kilde, scope, eksekveringsvej, run-id**.

### R1.1 Tre evidensklasser (indarbejdes i §6.1's fixture-kontrakt)

```json
{
  "fixture_id": "…",
  "evidence_class": "A_authentic_chat_replay | B_authentic_cross_path | S_synthetic_chat",
  "source": "ture.jsonl | agent_tool_calls | agent_runs | routine_tool_effects | cheap_provider_runtime_state | visible_run_execution_trace | synthetic",
  "scope_at_capture": "chat | code | '' | agent",
  "execution_path": "visible_chat | agent_cli | routine | cheap_lane",
  "run_id": "…",
  "captured_at": "…",
  "claim_boundary": "hvad denne fixture beviser — og hvad den IKKE beviser"
}
```

**Regel:** En fixture af klasse **B** må inspirere en syntetisk Chat-test, men må aldrig omtales som en autentisk Chat-hændelse. En fixture af klasse **S** må aldrig arve et run-id den ikke har.

### R1.2 Konsekvens for de fem fejlkilder jeg udtrak

| Kilde | Klasse | Hvorfor |
|---|---|---|
| `agent_tool_calls` (77 fejl) | **B** | Agent-CLI-vejen, ikke den synlige chat-pipeline. `path_outside_sandbox` og `tool_not_available` er sandsynligvis slet ikke reproducerbare i chat-scope. |
| `agent_runs.error_code` (12 koder) | **B** | Agent-run-livscyklus. `CLI_QUOTA_EXHAUSTED` rammer chat-pipeline indirekte via provider, men koden sættes i agentlaget. |
| `routine_tool_effects` (3 `outcome_unknown`) | **B** | Rutine-eksekvering, ikke chat. |
| `cheap_provider_runtime_state` | **B** | Providerlag — delvist fælles med chat, men tilstanden er målt på cheap-lane. |
| `visible_run_execution_trace` | **A/B** | Samme run-tabel som chat, men feltet `normalization_source` er præsentationslag, ikke værktøjslag. |

---

## R2. `pending-tool-intent` er ikke `outcome_unknown` — og lineage er allerede brudt

### R2.1 Hvad `pending-tool-intent` faktisk er (målt)

Det er **ikke** en EventBus-hændelse. Det er en run-slut-årsag:

- `core/services/visible_terminal_policy.py:28` — `pending_tool_intent: bool = False`
- `:52` — `has_pending_tool_intent(text)`
- `:86` — optræder i listen over terminale årsager sammen med `forced-finalize-unverified`
- `:156-157` — `recovery_reason = "pending-tool-intent"`
- `:183` — menneskelig forklaring: *«Jarvis havde stadig et vaerktoejskald klar.»*
- `core/services/visible_runs.py:4199` — sættes når agentic-loopet forlader med en uafsluttet intention
- `core/services/visible_run_recovery_dispatcher.py:165` — runnet blev stemplet `interrupted` ét sekund senere

**Semantik:** modellen producerede en værktøjsintention, men runnet sluttede **før** dispatch. Det er tilstanden `intended` — ikke `outcome_unknown`. Bjørns indvending er korrekt, og de 117 forekomster må **ikke** erstatte de tre `outcome_unknown`.

### R2.2 De syv tilstande — hvilke events dokumenterer dem (målt i `events`)

| Tilstand | Dokumenteret af | Antal | Fælles nøgle | Vurdering |
|---|---|---|---|---|
| `intended` | `tool.invoked` | 8.290 | `run_id`, `session_id` — **ingen `tool_use_id`** | Findes, men kan ikke kædes til resultatet |
| `authorized` | `tool.approval_requested` (351) + `tool.approval_resolved` (345) + `approvals.tool_intent_resolved` (3) | 699 | `approval_id` / `intent_key` | **Delvist.** Kun 3 intentioner har en resolution — alle `expired`. Godkendelse og afvisning kan skelnes via `approved: bool`. |
| `dispatched` | `tool.execution_timing.dispatched` | 37.887 | `tool_use_id`, `run_id` | Findes |
| `executing` | `tool.execution_timing` (`first_output_ms`, `had_output`, `process_ms`) | 37.887 | `tool_use_id` | Findes — men kun for subprocess-vejen |
| `succeeded` | `tool.completed status="ok"` | 44.195 | `tool_use_id` | Findes |
| `failed` | `tool.completed` `status` ∈ {`error` 1.813, `timeout` 51, `afvist` 12, `stop_requested` 16} | 1.892 | `tool_use_id` | Findes, men `status` er **fritekst-streng**, ikke enum |
| `outcome_unknown` | `agent.outcome_unknown` | **2** | `agent_id`, `assignment_id` | Findes kun på **agent-niveau**, ikke chat-niveau |

### R2.3 Lineage-bruddet (det vigtigste fund)

```
tool.invoked        8.290 forekomster    tool_use_id:     0
tool.completed     47.280 forekomster    tool_use_id: 47.285
tool.execution_timing 37.887 forekomster tool_use_id:  findes
```

**Intention og resultat kan ikke sammenkædes på id.** `tool.invoked` bærer kun `run_id` + `session_id`. En sammenkædning kræver `run_id` + rækkefølge, hvilket er præcis den svage kobling Bjørn peger på i punkt 6.

**Konsekvens for designet:** en recovery-regel må ikke påstå «værktøj X blev dispatchet men ikke fuldført» ud fra `tool.invoked` alene. Den kan kun sige «der var en intention i dette run». Skal tilstanden være autoritativ, kræver det enten (a) at `tool.invoked` får `tool_use_id` — en ændring i `core/tools/tool_call_telemetry.py:190` — eller (b) at reglen læser `tool.execution_timing` som sandhedskilde for dispatch.

### R2.4 To navne der lyver

- **`tool.error` (410 forekomster) bærer ikke værktøjsfejl.** Eksempel målt: `{"source": "attention_blink_t1", "error": "synthetic"}`. Det er en intern opmærksomhedsblink-fejl. Værktøjsfejl ligger i `tool.completed` med `status="error"`.
- **`tool.force_invoked` (39.012) er ikke en fejl** — det er tvungen værktøjsinvokation med `_runtime_tool_use_id` i argumenterne.

Designet må derfor **ikke** bruge `tool.error` som trigger for Case 1.

### R2.5 Revideret recovery-kobling

Recovery-adfærd skal afhænge af den **dokumenterede** tilstand, ikke en antaget:

| Dokumenteret tilstand | Tilladt recovery |
|---|---|
| `intended` (ingen dispatch-evidens) | Ingen replay. Intentionen er ikke eksekveret. |
| `authorized` = denied/expired | Ingen omgåelse. Forklar grænsen. |
| `dispatched` men ingen `tool.completed` | `outcome_unknown`-behandling: read-only verifikation hvis en sådan findes, ellers ærlig usikkerhed. |
| `failed` (bekræftet) | Klassificér transient/permanent/denied/unknown før noget gentages. |
| `succeeded` | Intet. |

---

## R3. `provider-silence-timeout` er en deadline, ikke en diagnose

De 31 forekomster (målt i `visible_runs.error`) dokumenterer at **runtimeens deadline for observerbart output blev overskredet**. De beviser ikke at provideren ikke arbejder.

- Hændelsen er autoritativ: deadlinen blev ramt.
- Årsagen er ukendt: langsom model, netværksstillelse, buffering eller en hængt forbindelse ser identisk ud her.
- `stream_failure_kind.PROVIDER_STALL` er korrekt non-retryable på samme provider (`stream_failure_kind.py:48, 60-67`) — det er den konservative håndtering, ikke en påstand om årsagen.

**Indarbejdes i §2.3:** `chat.evt.provider_quota_or_unavailable`'s `cause_evidence` må bære `{"deadline_exceeded": true, "cause": "unknown"}`, aldrig `{"provider_idle": true}`.

---

## R4. Validator-fejl: git-hook og præsentationsflade er to klasser

### R4.1 Hvad der faktisk findes (målt)

| Mekanisme | Telemetri | Kan bære en autentisk validator-case? |
|---|---|---|
| `jarvis_ui_guard.fejl_i_flader` | Ingen egen event | Nej — kun som returværdi i processen |
| `FladeReleaseGate.degraderet` | Ingen egen event | Nej |
| `flade_repair.reparer_flade` | `scan_correction` **SSE** (`visible_runs.py:6326, 6368, 6397`) — ikke persisteret | Nej — SSE forsvinder med forbindelsen |
| `visible_run_execution_trace` (6.206) | Bærer `normalization_source`, `final_status`, `provider_first_pass_status` | **Delvist** — viser at normalisering skete, ikke hvorfor |
| `compaction.validation_failed` (23) | Egen event | Nej — det er **komprimering**, en anden klasse |
| `self_repair.outcome` (536) | Egen event + `self_repair_attempts`-tabel | Nej — det er **system-selvhelbredelse**, ikke præsentationsvalidering |
| Git-hook-afvisning | `bash` `exit_code != 0` + hook-tekst i output | **Nej, og det er en anden fejlklasse** |

### R4.2 Konklusion

**Præsentationsvalidator-hændelser kan ikke rekonstrueres med tilstrækkelig evidens i dag.** De skal være **syntetiske (klasse S)** — og det er en ærlig klassifikation, ikke en mangel.

En git-hook-afvisning (`Detect secrets... Failed`) er en **build-/commit-gate**, ikke en `jarvis-ui`-flade. De må ikke deles fixture.

**Nyt delpunkt i §7.2:** hvis præsentationsvalidering skal have autentisk evidens senere, kræver det en persisteret event fra det fælles exit (`visible_runs.py:6301-6403`) — det er allerede foreslået som §7.2.4, men begrundelsen skærpes: uden den findes ingen autentisk case.

---

## R5. C2 og C3 skal dømmes mod den historiske kontrakt — og B+ er ny

### R5.1 Målt

| Mekanisme | Første commit | Betydning |
|---|---|---|
| `core/tools/chat_scope_gate.py` | `1a207c50b` — **4/12-2026** | Fandtes **ikke** 16/11 (C2) eller 30/11 (C3) |
| `CHAT_MODE_FORBIDDEN_TOOLS` | `1a207c50b` — **4/12-2026** | Samme |
| `operator_bash` i `tool_scoping.py` | `64e85eda0` — 6/9-2026 | Har været i kataloget længe, men i hvilken liste er ikke verificeret for de to datoer |

**Bevis:** `git cat-file -e 6fcfde305:core/tools/chat_scope_gate.py` → *«exists on disk, but not in»*. Filen fandtes ikke på 30/11.

### R5.2 Konsekvens

At B+ **nu** forbyder shell i chat beviser intet om hvad der var korrekt 16/11 eller 30/11. Kontrakten var en anden.

- **C2** (`visible-463d253976054c39910b2f28628bcd14`, 16/11): 25 `operator_bash` i postens `tools` mod en tekst der siger «ingen shell». Jeg har ikke verificeret (a) om `operator_bash` var i `CHAT_MODE_TOOLS_BASE` den dag, eller (b) om de 25 kald skete i den runde hvor påstanden faldt. `tools` kan være akkumuleret over hele runnet.
- **C3** (`visible-ca3e7e94b99d4490907b76689ec91388`, 30/11): afvisningen kan have været korrekt — eller forkert — afhængigt af den dags kontrakt. `tools: []` beviser kun at intet blev kaldt.

**Begge bevares med deres usikkerhed.** Ingen af dem må bruges som bevis for en runtime-fejl uden den historiske kontrakt og de faktiske tool-results. De klassificeres **B** med `claim_boundary` sat.

---

## R6. Arkitektonisk observation: semantisk præcision i tilstandsmodellen

Seks gange på to dage er samme fejlform målt:

| # | Signal | Forvekslet med | Hvor det blev fanget |
|---|---|---|---|
| 1 | AST-signal i handler-kilde | Faktisk værktøjseffekt | 3 af 8 stikprøver var falske positiver |
| 2 | Regex-træf i fritekst | Autentisk fejl | `'afvist'` 482 træf, nul brugbare |
| 3 | Procesaktivitet (`rchar`/`wchar`) | Arbejdsmæssig fremdrift | GPT's review: syscall-bytes ≠ disk I/O |
| 4 | Assignment-status | Opgavestatus | `side-48e311cc45` står `failed` efter leverance |
| 5 | Værktøjsintention (`tool.invoked`) | Eksekvering | 0 af 8.290 har `tool_use_id` |
| 6 | Manglende output | Manglende arbejde | `transcript.jsonl` 3 linjer mens 11,6 MB flød |

**Fælles rod:** et signal der er *korreleret* med en tilstand behandles som *bevis* for den. Runtime mangler et lag der eksplicit erklærer hvilken tilstand et signal dokumenterer — og hvilke tilstande det ikke udelukker.

**Registreres som selvstændig observation.** B+ udvides **ikke** til at løse den. B+ er en prompt- og scope-leverance; dette er et spørgsmål om runtimeens tilstands- og evidensmodel på tværs af chat, agent, rutine og provider-lag. Det hører i en særskilt opgave.

---

## R7. Revideret caseklassifikation (erstatter §4's implicitte klassifikation)

| Case | Evidensklasse | Kilde / run-id | Status | Restriktion |
|---|---|---|---|---|
| **C1** tomt søg → for tidlig konklusion | **A** | `visible-b46b06d1b6ab476594ec82faa9cc52b7` · `chat-3b4ce910` · 4/12 08:53Z | **Autentisk chat-replay** | Baseline-fixture |
| **C1b** korrektionen der virkede | **A** | `visible-c35b8a94b86c49b19c8f4e2bbe4492d5` · 08:54Z | **Autentisk chat-replay** | C1→C1b er det eneste komplette replay-par |
| **C2** kapabilitetspåstand mod værktøjsliste | **B** | `visible-463d253976054c39910b2f28628bcd14` · `chat-2d0a800e` · 16/11 | Autentisk, **historisk kontrakt ukendt** | Må ikke bruges som fejlbevis |
| **C3** korrekt afvisning, gentaget | **B** | `visible-ca3e7e94b99d4490907b76689ec91388` + `visible-34b9c23446c7494297a317e61d1aa496` · 30/11 | Autentisk, **ikke en fejl** | Bevares med usikkerhed |
| **#54→#55** (GPT's lokator) | **A** | `chat-3b4ce910`, 4/12 08:53→08:54 UTC | Sammenfalder med C1/C1b | Kræver verifikation mod Claudes Appendix C |
| **#46** | **B** | `chat-2d0a800e`, 16/11 19:55 UTC | Sammenfalder med C2 | Samme restriktion |
| **#102/#103** | **A** | `chat-510659b5`, 30/11 18:19/18:20 | Sammenfalder med C3 | Samme |
| **Værktøjsfejl m. klassificering** | **B** | `agent_tool_calls` 77 | Agent-vej | Syntetisk chat-test inspireret heraf |
| **Approval-denial** | **B** | `agent_tool_calls` 10 (`approval_denied_no_surface`) | Agent-vej | Syntetisk chat-test |
| **Kvote-udtømning** | **B** | `agent_runs` 8 + `cheap_provider_runtime_state` | Blandet lag | Syntetisk chat-test |
| **`outcome_unknown`** | **B** | `routine_tool_effects` 3 | Rutine-vej | **Ikke** erstattet af `pending-tool-intent` |
| **Validator/hook-fejl** | **S** | Ingen autentisk kilde med tilstrækkelig evidens | Syntetisk | Git-hook ≠ flade-validering |
| **Modstridende kilder** | **S** | Ingen struktureret detektor | Syntetisk eller Tier 2 | Hører i permanent kontrakt (R8) |
| **Faktuel korrektion** | **S** | Fritekst | Syntetisk eller Tier 2 | Hører i permanent kontrakt (R8) |

---

## R8. Epistemisk initiativ vs. runtime-instruktion — skarpere grænse

Bjørns punkt 1 indarbejdes som **hårdt kriterium** i §2.1's `authoritative_trigger`:

> En regel må kun registreres som hændelsesdrevet hvis runtime **observerer hændelsen selv** som en struktureret record. Kan runtime ikke skelne hændelsen fra normal samtale uden at gætte, hører den i den **permanente adfærdskontrakt** — ikke i trigger-laget.

| Case | Runtime observerer? | Placering |
|---|---|---|
| Værktøjsfejl | Ja — `tool.completed.status` | Trigger |
| Tomt søg | Ja — `article_count`, `results` | Trigger |
| Approval-denial | Ja — `approved: false`, `approval_state` | Trigger |
| Kvote/utilgængelighed | Ja — `FailureKind`, `quota_store` | Trigger |
| Uklar levering | Ja — `dispatched` uden `tool.completed` | Trigger |
| Provider-silence | Ja — deadline-overskridelse | Trigger (årsag ukendt) |
| Flade-validering | Ja — `fejl_i_flader` ved exit | Exit-gate |
| **Modstridende kilder** | **Nej** | **Tier 2 — permanent kontrakt** |
| **Faktuel brugerkorrektion** | **Nej** | **Tier 2 — permanent kontrakt** |

De to sidste fjernes fra §2.3's regelkatalog. De bliver ikke svage triggere — de bliver slet ikke triggere.

---

## R9. Resterende evidenshuller (dokumenteret, ikke elimineret)

| # | Hul | Konsekvens | Konservativ håndtering |
|---|---|---|---|
| H1 | `tool.invoked` mangler `tool_use_id` | Intention→resultat kan ikke kædes på id | Læs `tool.execution_timing` som dispatch-sandhed |
| H2 | `tool.completed.status` er fritekst | Ingen enum-garanti | Klassificér defensivt; ukendt → `unknown` |
| H3 | `agent.outcome_unknown` findes kun på agent-niveau (2 forekomster) | Ingen chat-niveau-kilde | Syntetisk fixture + `dispatched`-minus-`completed`-detektion |
| H4 | Ingen persisteret præsentationsvalidator-event | Ingen autentisk validator-case | Syntetisk S-fixture |
| H5 | `pending-tool-intent` er run-årsag, ikke tilstand | Kan ikke bruges som `outcome_unknown` | Behandles som `intended` |
| H6 | Historisk chat-kontrakt for 16/11 og 30/11 ikke fuldt verificeret | C2/C3 kan ikke afgøres | Bevares med `claim_boundary` |
| H7 | Claudes Appendix C ikke læst i sin helhed | #54→#55-lokatorer ikke modverificeret | Kræver læsning før fixture-eksport |
| H8 | 458/466 værktøjer har `effect_class = "unknown"` (dokumentets tal; jeg målte 545/553) | Case 8 kan ikke auto-retry'e | Fail-closed allowlist |

**Princippet herfra:** usikkerhed må gerne bestå, når den er navngivet og håndteret konservativt. Research stopper her.

---

## R10. Hvad der hører i B+ — og hvad der ikke gør

| Emne | I B+-leverancen? | Begrundelse |
|---|---|---|
| De syv hændelsesdrevne cases med struktureret trigger | **Ja** | Det er leverancens kerne |
| Fire-kategori-taksonomi + permanent epistemisk baseline | **Ja** | Uændret fra original |
| `RundeHale` som bærer, cache-grænse bevaret | **Ja** | Uændret |
| Hint ≠ Permission, Tier 1-3 konfliktresolution | **Ja** | Uændret |
| **Agent-provider observability** (streaming-drain, normaliseret envelope, `last_progress_at` vs `last_activity_at`) | **Nej — selvstændig opgave** | Gælder alle providers, ikke kun chat. Rodårsag: `agent_cli_backend.py:630` bruger `stdout=PIPE` + `parse_stream(stdout)` efter `communicate()`. |
| **Opgave-livscyklus: attempt vs assignment vs leverance** | **Nej — selvstændig opgave** | Runtime bredt: `side_tasks.py:844` mapper assignment-udfald 1:1 til opgave-tilstand. Ingen `superseded_by`. |
| **Værktøjs-effektklassifikation** (deklarér pr. operation) | **Nej — selvstændig opgave** | 545/553 `unknown`. B+ bruger fail-closed allowlist indtil da. |
| **Semantisk tilstands-/evidensmodel** (R6) | **Nej — selvstændig opgave** | Tværgående arkitekturspørgsmål |
| **`tool.invoked` får `tool_use_id`** | **Nej — forudsætning, ikke leverance** | Lille ændring i `tool_call_telemetry.py:190`, men den rører en delt flade |

---

## R11. Hvad der IKKE er ændret

- **0 produktionsfiler** i `core/`, `apps/`, `scripts/`.
- **0 prompt- eller policy-filer**.
- **0 testfiler eller golden-snapshots**.
- **0 beskyttede subsystemer** (Code Mode, `bash_session`/`operator_bash_session`, Central identitet/affekt/kognition, delt hukommelse, gates, `main`).
- **Kun filer:** det oprindelige designdokument (`829a62679`) og denne revision.

Målinger er read-only mod `jarvis.db` (`mode=ro`) og `git` på `main @ 399ecd704`. `main` er ikke flyttet.
