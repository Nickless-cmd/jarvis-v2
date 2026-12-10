# Spec — Hovedfoldet: chat-hovedet og codex-hovedet

**Dato:** 9. december 2026
**Status:** Grundlag **delvist** målt. Tre uafhængige reviews 9/12 har nedgraderet §2.5 og varighedstallene — læs §0.5 før noget her citeres som evidens. Implementering ikke startet.
**Kilder:** Udpakket mobil-APK (`/home/bs/rea/out_res/resources/assets/`) + egen desk-kode.

---

## 0. Formål

Vi skal bygge ét hovedfold i Jarvis Desk der matcher GPT-appens — men GPT-appen har **to forskellige hoveder**, ikke ét. Denne spec fastlægger hvad der er målt, hvad der er antaget, og hvad der skal bygges i hvilken rækkefølge.

**Den bærende beslutning (Bjørn, 9/12-2026):** det visuelle indgreb er lille — fold + animation, og **pacen skal fortsætte upåvirket af foldens animation**. Alt det bagvedliggende skal matche, ellers bliver «glidende» teater.

---

## 0.5 Review-status — tre uafhængige reviews, 9/12-2026

Tre reviews blev indhentet gennem Nexus-rummet (ChatGPT, Claude, Muse). De er enige om kernen, og de ramte. Dette afsnit er skrevet **efter** dem, og det nedgraderer spec'ens eget grundlag.

### Hvad der er bekræftet ved egen måling

| Påstand | Status |
|---|---|
| Spec'en var **untracked** — ikke i HEAD (`git cat-file -e HEAD:…` fejlede) | ✅ bekræftet |
| Den publicerede URL giver **401** uden token (`curl -o /dev/null -w '%{http_code}'` → 401) | ✅ bekræftet |
| Der er **tre** varighedskilder, ikke én: `CODE_FOLD_MS = 379` (`codeTurnPresentation.ts:3`), `FOLD_MS = 200` (`Fold.tsx:4`), og et **1200 ms-loft** på `transitionend` (`ChatFlowPresentation.tsx:729`) | ✅ bekræftet |
| `transitioncancel` findes **ikke** i vores kode (0 træf i `apps/jarvis-desk/src`) | ✅ bekræftet |

### Hvad der er nedgraderet — og hvorfor

**§2.5's flag-tabel kan ikke reproduceres.** Muse og Claude påpegede uafhængigt at en strengtabel ikke er en tælling: hver streng optræder typisk én gang pr. modul, så «1 forekomst» betyder *navnet findes*, ikke *flaget sættes her*. Min egen kontrol med en ny parser gav 55 og 57 strenge for de to præsentator-filer og **nul** forekomster af `joinsFollowingItem` — altså kan jeg med den parser jeg har nu ikke genskabe mine egne oprindelige tal. Det kan betyde at parseren er defekt, eller at de oprindelige tal kom fra en anden udpakning. **Konklusionen er den samme uanset hvilken:** tallene kan ikke stå som evidens, og §2.5's semantik (at et element absorberes ind i det næste) er udledt af navnet, ikke af en dekompileret `flatMap`.

**De 240 ms er ikke codex-hovedets varighed.** Tallet findes i `oai_ui`s `DisclosureMotion` — det er målt at *filen* indeholder det. At codex-hovedet bruger netop den instans er ikke målt. `CodexWorkingDurationView` har 2,5 og 2,125, ingen 0,24, og enhederne for de to tal er ikke fastlagt. 240 ms er derfor **vores valg**, ikke en måling.

### Hvad reviewet tilføjede som ny viden

- **Lookahead-problemet (Claude):** et `joinsFollowingItem`-flag kan ikke afgøres for det *sidste* element, fordi det næste ikke findes endnu under streaming. Når det ankommer, skal en allerede tegnet række flyttes ind i en fold — layoutskift og muligt remount, præcis det pacingen ikke må se. **Kopier invarianten, ikke flaget.**
- **Identitetskilden mangler (Muse):** vores segment-id udledes af første bloks indeks (`chatFlowModel.ts:74-78`) og er kun stabilt så længe blokke appendes. En `splice` flytter indeks → id'er skifter → fold-tilstand nulstilles lydløst. `startsGroup` kræver en stabil groupId fra fødslen, ellers er «strukturel garanti» bare `plassering` flyttet ét lag ned.
- **Blink-hypotesen (Claude):** kollaps-wrapperen afmonteres på sin egen `transitionend`, ellers efter 1200 ms. En **afbrudt** transition fyrer `transitioncancel` — som vi ikke lytter på. Skifter tilstanden midt i en fold, venter wrapperen til loftet, og indholdet er væk i mellemtiden. Det forklarer «sekunder», som 429 ms ikke kan. Test: log `transitionrun`/`transitionend`/`transitioncancel` gennem en hurtig to-skifts-tur.
- **429 ms er overdragelse, ikke pacing (alle tre):** `onAnswerPaced` gates af `CODE_FOLD_MS + 50` (`ChatFlowPresentation.tsx:470`) og af `MessageRow.tsx:178` ved `hasLateWork`. Foldens livscyklus er en *tredje* separat mekanisme. «Handoff» skal måles som **tre** tal, ikke ét.
- **Scope:** de fire paritetsfeatures i §7.2 (tæller, agenter, kompaktering, datastyret tilstand) er ikke fold og kan køre på eget spor uden at blokere.

### Konsekvens for rækkefølgen

Trin 0 er nu **mål kontrolvarianten (instant) før nogen animation vurderes**. Tilstand og identitet først, derefter event/fixture-tests, derefter afkobling af `CODE_FOLD_MS`-gaten fra paceren, og først til sidst en valgfri bevægelse med 240 ms som *vores* startværdi.

**Det bærende princip herefter:** garantien skal være en **Jarvis-ejet total partition** over de eksisterende kanoniske segmenter — hvert blokId/round_key har præcis én destination, stabil groupId fra fødsel, ingen genklassifikation fra tekst/position/pacing, ingen tab eller dublet ved append, reconnect og reload. GPT's flag kan være afledte hints, aldrig eneste autoritet.

---

## 0.6 Trin 0 — kontrolvarianten er målt (9/12-2026)

**Målt, ikke udledt.** Ægte `ChatFlowPresentation` monteret i Chromium gennem harnessen `src/harness/turhoved.html`, samme instans pr. variant, kun `--fold-varighed` skiftet (379 ms → 0 ms). Playwright 1.58, Chromium 1208.

| Kollaps | Variant | Mellemframes | Største hop/frame | Sidste bevægelse |
|---|---|---|---|---|
| Lukket runde (72,8 px) | animeret 379 ms | 22 | **7,29 px** | 344 ms |
| Lukket runde (72,8 px) | instant 0 ms | 0 | **72,8 px** (ét spring) | 0 ms |
| Udfoldet runde (222 px) | animeret 379 ms | 22 | **22,15 px** | 374 ms |
| Udfoldet runde (222 px) | instant 0 ms | 0 | **222 px** (ét spring) | 0 ms |

**Svar på trin 0's spørgsmål:** det instant skift giver **ikke** et værre *scrollhop* — `scrollY` flyttede sig 0 px i alle fire målinger. Det instant skift giver et større **frame-hop** (222 px på én frame mod 22,15 px fordelt over 22 frames). Animationens eneste målte gevinst er altså at fordele højdeændringen over frames, **ikke** at undgå et scrollspring. Det er en anden begrundelse end den spec'en hidtil har givet, og den skal stå sådan.

**Bekræftet i samme måling:**

- **Ingen remount af besvarelsen** i nogen variant (`isSameNode` = sand gennem hele kollapset). Blink-hypotesen blev ikke udløst af et rent fold.
- **`transitionrun`/`transitionstart`/`transitionend` fyrer korrekt** for alle tre properties (`grid-template-rows`, `margin-bottom`, `opacity`) — både ved 72,8 og 222 px.
- **Containerhøjden er uafhængig af indholdsmængde** i lukket tilstand: 1 kald og 6 kald giver begge 72,8 px. Folden gør sit arbejde; det var ikke en utæt harness.
- **`transitioncancel` blev ikke fyret** i det afbrudte scenarie — fordi tilstanden blev *vendt* (terminal → live), ikke afbrudt. Containeren kom tilbage til 73 px, og `transitionend` fyrede normalt efter 366 ms. Hypotesen er derfor **ikke bekræftet** ved en tilbagevenden; den kræver et scenarie hvor elementet fjernes fra DOM'en eller en anden transition overtager. Det er stadig en åben test, ikke et afvist fund.

**Hvad det betyder for rækkefølgen:** animationen er nu et *valg med en målt pris og en målt gevinst*, ikke en forudsætning. Den kan slås fra uden at pacen eller scroll-positionen påvirkes — hvilket er præcis den invariant Bjørn satte: foldet må ikke påvirke pacen.

**Begrænsning:** målingen er på harnessen med syntetiske blokke, ikke på en ægte tur med pacing i gang. De tre handoff-tal (429 ms-overdragelsen) er stadig ikke målt separat.

**Verificeret mod repoets egen kode (samme dag).** Den første kørsel ramte en vite-dev-server der servede en anden worktree (`/tmp/mneiu-merge2`), hvor `ChatFlowPresentation.tsx` afviger i leverings-gaten (`faseErSlutsvar`/`turAfventerLeverance`). Målingen blev derfor kørt igen mod repoets eget træ på en frisk port: **22,03 px** største frame-hop animeret (22 mellemframes, sidste bevægelse 391 ms) mod **221,58 px på én frame** instant, `maxScrollHop` 0 i begge, og besvarelsen findes uændret efter kollapset. Tallene ovenfor holder inden for måleusikkerhed.

---

## 0.7 Sene runder og dobbeltsvar — målt 10/12-2026 (CT105 + Chromium)

**Opgave:** «Hovedfold Chat + Code: én logisk besvarelse, stabile sene runder og fuld animationsoplevelse». Alt nedenfor er målt, ikke udledt; metoden står ved hvert punkt.

### Dobbeltsvar: runtime genererede svaret en gang til

| Faktum | Tal | Hvordan |
|---|---|---|
| Beskeder med en `delivery: terminal`-blok (26/11–10/12) | 669 af 2.454 | `content_json` på CT105 |
| …hvoraf modellen selv havde skrevet et `final_answer` først | 602 | samme |
| …hvoraf modellens sidste tekst stod i en runde UDEN værktøjskald | 666 | samme (`round_key` mod `tool_use`) |
| Median længde på modellens eget slutsvar | 2.195 tegn | samme |
| Lighed mellem de to svar (`SequenceMatcher`) | median 0,20 | omskrivning, ikke kopi — derfor fangede dublet-tælleren dem aldrig |

Konkret tur `visible-2fdfb11e` (13:18 UTC): modellens svar på 1.981 tegn i runde 43, derefter `delivery_committed` 13:18:04, nyt svar på 1.248 tegn i SAMME `round_key`, afsluttet 13:18:08. Delivery-kaldet kostede **145.492 input-tokens, heraf 58.580 cache-miss** (værktøjsdefinitionerne står før beskederne, og `tools=None` ændrer præfikset), 412 output, ca. 3,5 s.

**Årsag:** `complete_delivery` havde kun to afvisningsgrunde (shutdown, unfinished intent). Et eksplicit `[[jarvis:answer]]`-svar i halen af arbejdet blev behandlet som «arbejdstekst» og fik et nyt runtime-svar oven på.

**Rettelse:** `WorkContentProjection.declared_closing_answer()` — modellens egen deklarerede besvarelse efter det sidste rigtige værktøjskald (`suggest_next_task` og `pause_and_ask` tæller ikke som arbejde). Findes den, bekræfter `delivery_committed` (`source: declared`) den uden nyt modelkald; ingen terminal-blok. Svar efterfulgt af mere arbejde, tom lever og recovery går den gamle vej. Ingen heuristik om tekstlængde, ingen gate slået fra.

### Markøren lækkede i chatten

23 beskeder 1–10/12 viste `[[jarvis:answer]]` bogstaveligt: begge parsere kendte den kun ved linjestart, og modellen skriver den ofte limet til en sætning (`…ude.[[jarvis:answer]]`). Nu genkendes den midt i linjen, medmindre den står i inline-kode, på en citatlinje eller i et kodehegn (`LineQuoting`).

### Sene runder: hop ved vending midt i en fold

Frame-målt (rAF) i Chromium. Samme fejl i begge modes: en indgangs-*animation* overstyrer transitionen og genstarter fra nul, hver gang tilstanden skifter tilbage. Højden gik `50→0`, `26→13`, `3→0` px på én frame (chat) og `33→0` (code). Indgangen er nu kun på rundens fødsel (`live` i chat, `@starting-style` i code); alle senere skift er transitioner fra den aktuelle værdi. Efter: største skridt 7,6 px.

### Code mode: svarets nøgle ændrede sig ved append

`stabilSektionsNoegle` sammenkædede alle blokkes referencer: `svar:b4` blev til `svar:b4|b5` i det øjeblik en sen syntese begyndte i samme sektion. Nøglen er React-key, så svaret blev remountet midt i læsningen. Nu er nøglen sektionens anker (første stabile reference), som i chat-modellen.

### Hvad der IKKE er løst

- `maal-rundelivscyklus.mjs` har **10 fejl både før og efter** disse rettelser (ligger på `main`): bl.a. «pacerens fremdrift er monoton gennem 4 åbn/luk-skift (694→651)» — formentlig et måleartefakt (tæller synteselængden i DOM), men ikke afgjort — og «turhovedet er lukket under turen».
- `verify-code-fold.py` fejler på en forældet selector (`.rv-modelventer rect`) før den når runderne.
- Fuld live-E2E med rå provider-events er ikke kørt for Desk/PWA; harnessens data er syntetiske.
- Prompt-batching/180-tegns synteser og A/B/C er ikke rørt.

---

## 1. Verifikationsniveau — læs dette først

| Faktum | Niveau | Hvordan |
|---|---|---|
| Valdi-arkivformatet | **målt** | Parser skrevet og kørt; 318 + 397 entries udpakket |
| Chat-hovedets moduler og størrelser | **målt** | 7 entries udpakket fra `oai_reasoning.bin` |
| De seks doubles (0.18/0.12/0.24/0.18/0.12/0.08) | **målt** | Offset 7146-7198 i udpakket `ReasoningStyle.js` |
| `DisclosureMotion` = 240 ms, `EaseInOut` | **målt** | Double 0.24 ved offset 1283 i udpakket fil |
| Codex-hovedets filer og strenge | **målt** | 397 entries udpakket fra `codex_ui` |
| De fire række-typer (Summary/History/Active/Placeholder) | **målt** | Strengtabel i `oai_reasoning` |
| De fem konstanter (navne) | **målt** | Strengtabel i `ReasoningStyle.js` |
| **Værdien** af `ACTIVE_TITLE_INTERVAL_MS` | **IKKE målt** | Ligger i QuickJS-bytekode. 372 heltals-kandidater kunne ikke bindes til navnet |
| **Værdien** af `MAX_TOOL_ICONS` | **IKKE målt** | Samme |
| Chat-hovedets egen disclosure-varighed | **IKKE målt** | Ligger i bytekoden |

**Regel:** intet i denne spec må citeres som «målt» uden at stå i tabellen ovenfor. Alt andet er udledt af strengnavne og skal verificeres før det bruges som faktum.

---

## 2. De to hoveder — de er ikke samme komponent

GPT-appen er **én APK med to selvstændige UI-stakke**. Det er ikke ét hoved i to forklædninger.

| | Chat-hovedet | Codex-hovedet |
|---|---|---|
| **Modul** | `oai_reasoning` (49.912 B, 6 filer) | `codex_ui` (407.711 B zstd → 2.712.876 B rå, 397 entries) |
| **Søskende-moduler** | `oai_reasoning_api` (555 B) | `codex_core` 347 KB, `codex_feature` 15 KB, `codex_api` 7 KB, `codex_protocol` 5 KB, `codex_logging` 4 KB |
| **Række-typer** | Fire faste: Summary → History → Active → Placeholder | `ReasoningActiveKind` + `AgentActivity` + `WorkingDuration` + `ContextCompaction` |
| **Fold-animation** | `REASONING_DISCLOSURE_TRANSITION` (egen konstant) | `DisclosureMotion` fra `oai_ui` |
| **Varighed** | — | **Levende tæller** (`startedAtSeconds`, `nowSeconds`, `tick`, `formatDuration`, `"Working for "`) |
| **Subagenter** | — | `knownAgents`, `details`, `onOpen`, `AgentActivity` |
| **Kompaktering** | — | `isCompacting`, `"Compacting context"`, `"Context compacted"`, `ShimmerText` |
| **Chevron/titel** | 180° rotation, `accessibilityLabel` skifter | `reasoningSummaryTitle`, `isPlanUpdate`, `durationMs`, `startedAtMs` |

**Konsekvens:** de tre nederste rækker er det der gør codex-hovedet til noget andet. Chat-hovedet tæller ikke, ved ikke at det komprimerer, og viser ikke subagenter.

---

## 2.5 Hvordan de garanterer at synteser og runder før foldet kommer MED i foldet

Dette er svaret på «hvordan sørger de for at alt før foldet altid havner inde i foldet». Svaret er: **de løser det ikke med et gennemløb der fejer alt op — de vender invarianten om.** Folden er en *destination*, ikke en container der skal fyldes.

### 2.5.1 De to flag — ⚠️ navnene er målt, semantikken er udledt

> **Læs dette som en hypotese, ikke som et svar.** `joinsFollowingItem` og `startsGroup` er **talt** i strengtabellen — det er målt. At de *betyder* «elementet absorberes ind i det næste» er **udledt af navnene**. Den faktiske løkke (den `flatMap` der grupperer) er ikke dekompileret. Anbefalingen i 2.5.5 bygger derfor på en ulæst funktion og skal verificeres mod bytekoden eller observeret adfærd, før den bruges som kontrakt.

| Navn | Forekomster | Betydning (udledt) |
|---|---|---|
| `joinsFollowingItem` | 1 i `CodexTranscriptPresenter`, 1 i `CodexTranscriptItemPresenter` | Elementet erklærer at det hører til det *næste* element — det bliver absorberet ind i gruppen der følger |
| `startsGroup` | 1 i `CodexTranscriptPresenter`, 0 i `ItemPresenter` | Markerer gruppe-grænsen; kun præsentatoren sætter den |

Begge er medlemmer af `CodexTranscriptFeatureKind`-familien og optræder i samme strengblok som `Disclosure`, `expanded`, `expandable`, `summary`, `attributedText`, `elapsed`.

**Udledningen:** et element kan ikke blive forældreløst uden for folden, fordi folden er det sted elementet *søger hen* (`joinsFollowingItem`), og grænsen sættes eksplicit af den der starter gruppen (`startsGroup`). Der findes ingen særskilt «samle-op-før-folden»-funktion at glemme at kalde — og det er netop poenget: en sådan funktion ville være den slags mekanisme der kan mangle et kald uden at nogen opdager det.

### 2.5.2 Hele tidligere ture bliver ét element

| Navn | Kontekst |
|---|---|
| `OlderTurnItems` | Medlem af `CodexTranscriptFeatureKind` |
| `codex-older-items:` | Id-præfiks for det sammenklappede element |
| `olderItemTurnIds` | Præsentatorens input: hvilke turn-ids der er «ældre» |
| `findIndex` → `splice` → `Disclosure` | Rækkefølgen i strengtabellen: find positionen, indsæt elementet, render det som Disclosure |

**Udledning:** problemet «alt før foldet» findes også på turn-niveau, og der er løsningen at *hele tidligere ture* bliver ét enkelt foldbart element, indsat på en fundet position. Det er samme greb som på element-niveau, bare en størrelse op.

### 2.5.3 `CodexTranscriptFeatureKind` — den fulde liste (målt)

```
SubmissionStatus · PendingMessage · File · Command · WorkingDuration
ContextCompaction · Notice · AutomationCaption · Attachment · UserAttachments
Visualization · Mermaid · TurnDiff · Question · ProposedPlan · AgentActivity
OlderTurnItems · FileCitation · ResponseAnnotations
```

Bemærk at `WorkingDuration` er en **egen feature-kind** — varighedstælleren er ikke et attribut på hovedet, den er et selvstændigt element der bærer `joinsFollowingItem` og derfor følger med ind i gruppen. Samme mønster for `AgentActivity` og `ContextCompaction`.

### 2.5.4 Chat-hovedets modsatte greb

Chat-hovedet har ingen `joinsFollowingItem`. Det bruger `ReasoningActivitySequence` som en tilstandsmaskine:

`start` · `synchronize` · `itemCount` · `sequenceIndex` · `activeId` · `canAdvance` · `sameReasoningRow` · `visibleHistory` · `sectionId` · `fallbackItemId`

**Udledning:** chat-hovedet *absorberer* aktiviteter ind i en sekvens der ejes af præsentatoren, og `visibleHistory` begrænser hvad der vises. Der er ingen elementer der kan stå uden for sekvensen — sekvensen ER listen. Det er en anden vej til samme garanti: codex lader elementer melde sig ind, chat lader sekvensen eje dem.

### 2.5.5 Hvad det betyder for vores byggeri

Vores nuværende fold (`chatFlowModel.ts`) bygger `segmenter` med en `plassering` (`foer`/`foerste`/`efter`). Det er en **positionel** model: nogen skal beslutte placeringen. GPT's model er **deklarativ**: elementet bærer sit eget tilhørsforhold.

Forskellen er ikke kosmetisk. En positionel model kan efterlade et segment uden for folden hvis placeringen beregnes forkert. En deklarativ model kan ikke — det værste der kan ske er at elementet havner i den *forkerte* gruppe, ikke uden for alle.

**Anbefaling til implementeringen:** indfør `joinsFollowingItem` som et felt på vores segmenter, og lad `startsGroup` være den eneste måde en ny gruppe opstår. Så arver vi garantien strukturelt i stedet for at genopfinde den som en check.

---

## 3. Chat-hovedet (`oai_reasoning`)

### 3.1 Moduler

| Fil | Størrelse | Ansvar |
|---|---|---|
| `src/components/ReasoningView.js` | 19.279 B | Selve komponenten |
| `src/ReasoningPresenter.js` | 11.791 B | Forretningslogik |
| `src/internal/ReasoningActivitySequence.js` | 7.032 B | Sekvensen af aktiviteter |
| `src/internal/ReasoningStyle.js` | 7.400 B | Styles + de tre transitions |
| `src/internal/ReasoningRenderItems.js` | 3.854 B | De fire række-typer |
| `src/api/ReasoningRenderModel.js` | 213 B | Render-modellen |

### 3.2 Typer (fra `oai_reasoning_api`)

- `ReasoningStatus`: `InProgress` · `Complete`
- `ReasoningActiveKind`: `Activity` · `Preamble` · `Thought` · `Placeholder`
- `ReasoningActivityStyle`: inkl. `TextOnly`
- `ReasoningRowKind`: `Summary` → `History` → `Active` → `Placeholder`

### 3.3 De fem konstanter (navne målt, værdier ikke)

- `ACTIVE_TITLE_INTERVAL_MS` — hvor ofte den aktive titel skifter
- `MAX_TOOL_ICONS` — loft over værktøjsikoner i rækken
- `REASONING_STREAM_TRANSITION` — animation når streamen opdateres
- `REASONING_TITLE_TRANSITION` — animation når titlen skifter
- `REASONING_DISCLOSURE_TRANSITION` — **fold-animationen**

### 3.4 De seks doubles — ind/ud-værdier

Ved offset 7146-7198 i `ReasoningStyle.js`, i denne rækkefølge:

```
0.18 · 0.12 · 0.24 · 0.18 · 0.12 · 0.08
```

Det er `opacity`/`translationY` for `enterAttributes`/`exitAttributes` — indgang og udgang for de tre transitions. 0.18 og 0.12 går igen to gange; 0.24 og 0.08 er de afledte trin.

### 3.5 Fold-mekanik

`toggleExpanded` → `setStateAnimated(REASONING_DISCLOSURE_TRANSITION)`, bundet til `onExpandedChange`. Chevronen roterer `PI` (180°). `accessibilityLabel` skifter mellem `expand`/`collapse` og «Assistant is thinking» / «Assistant is reasoning».

Mens den kører: `activeTextTimer` driver `setTimeout(ACTIVE_TITLE_INTERVAL_MS)` og skifter titelteksten med `REASONING_TITLE_TRANSITION`. Når turen er færdig: `clearTimeout`, rækken går til `Summary`.

**Folden er tilstandsdrevet, ikke timerstyret.**

### 3.6 Værktøjsikoner

`resolveToolIcon` mapper til 21 navne: `sparkles`, `api_tool`, `check`, `approved`, `book-open`, `brush-stroke`, `code`, `search`, `code-searching`, `denied`, `pencil`, `edit-files`, `globe`, `library`, `folder-open`, `list-files`, `terminal`, `run-command`, `stop`, `lightbulb`, `thoughts`. Ukendte falder til `fallback`; eksterne hentes via `makeAssetFromUrl` hvis URL'en starter med `https://`.

---

## 4. Codex-hovedet (`codex_ui`)

### 4.1 De bærende filer

| Fil | Størrelse | Ansvar |
|---|---|---|
| `src/thread_page/transcript/CodexTranscriptPresenter.js` | 69.769 B | Hele transcript-visningen |
| `src/thread_page/transcript/CodexTranscriptItemPresenter.js` | 52.845 B | **Én tur** — reasoning, header, activity |
| `src/thread_page/transcript/CodexAssistantMessageParser.js` | 18.779 B | Parser assistent-beskeder |
| `src/thread_page/transcript/CodexProposedPlanView.js` | 17.224 B | Plan-visning |
| `src/thread_page/agents/CodexAgentActivityView.js` | 6.727 B | **Subagent-aktivitet** |
| `src/thread_page/transcript/CodexContextCompactionView.js` | 4.208 B | **Kompakterings-tilstand** |
| `src/thread_page/transcript/CodexWorkingDurationView.js` | 3.946 B | **Varighedstæller** |
| `src/thread_page/transcript/CodexStartingTranscript.js` | 2.756 B | Start-tilstand |

### 4.2 Varighedstælleren — målte strenge

`CodexWorkingDurationView`: `onViewModelUpdate` · `onRender` · `stopTimer` · `tick` · `now` · `nowSeconds` · `startedAtSeconds` · `setState` · `"Working for "` · `formatDuration` · `timer` · `clearTimeout` · `setTimeout` · `isDestroyed`

Mønsteret: en `setTimeout`-baseret tick der læser `nowSeconds - startedAtSeconds` og formaterer via `formatDuration`. Ryddes op i `onDestroy`/`isDestroyed`.

### 4.3 Subagent-visningen — målte strenge

`CodexAgentActivityView`: `details` · `prompt` · `promptLabel` · `activity` · `knownAgents` · `onOpen` · `agents` · `title` · `fallbackName` · `accessibilityLabel` · `Pressable` · `onPress` · `accessibilityCategory: caption`

Den viser en liste af agenter med navn og prompt, og `onOpen` åbner en agent. Ukendte agenter får `fallbackName`.

### 4.4 Kompaktering — målte strenge

`CodexContextCompactionView`: `isCompacting` · `"Compacting context"` · `"Context compacted"` · `ShimmerText` · `enabled` · `Icon` · `Caption` · `lineHeightMultiple`

To tilstande: mens den komprimerer (shimmer) og efter (statisk tekst).

### 4.5 Turens egne felter — målte strenge

`CodexTranscriptItemPresenter`: `Reasoning` · `header` · `ConversationActivityStatus` · `summary` · `durationMs` · `startedAtMs` · `expandable` · `AgentActivity` · `Disclosure` · `items` · `folders` · `formatDuration` · `isPlanUpdate` · `reasoningSummaryTitle`

**Vigtigt:** `Disclosure` er en **egen komponent** — ikke en inline-betinget className. Og `expandable` er et felt på turen, ikke en udledning i visningen.

---

## 5. Animationen (`oai_ui` → `DisclosureMotion`)

**Målt:** `src/animation/DisclosureMotion.js`, 1.299 B, 318 entries i `oai_ui` (538.012 B rå).

Strenge: `run` · `duration` · `AnimationCurve` · `EaseInOut` · `curve` · `beginFromCurrentState` · `opacity` · `enterAttributes` · `exitAttributes` · `appearanceBehavior` · `owner` · `reduced` · `getReduceMotion` · `context` · `subscribe` · `registerDisposable` · `unsubscribe` · `animate`

Doubles: `2.125` (offset 771, ukendt formål) · **`0.24` (offset 1283) = 240 ms**.

> ⚠️ **Forbehold — dette er ikke codex-hovedets dokumenterede varighed.** De 240 ms er `oai_ui`s `DisclosureMotion`. Det er **målt** at filen findes og at dens varighed er 0.24 s. Det er **ikke målt** at codex-hovedet bruger netop denne instans og ikke en egen override. `CodexWorkingDurationView` indeholder doubles 2.5 og 2.125, men ingen 0.24 — det modsiger ikke 240 ms, men det beviser dem heller ikke. Behandl 240 ms som «den værdi vi vælger», ikke som «codex-hovedets målte varighed». (Et tidligere udkast kaldte den «målt» i §5 og «ikke målt» i §9 på samme tid; det er hermed rettet.)

### 5.1 Hvorfor `beginFromCurrentState` er den vigtigste

Det er ikke kurven der gør oplevelsen flydende — det er at en **afbrudt animation glider videre fra sin nuværende position** i stedet for at springe til start. Skifter tilstanden midt i en fold, fortsætter bevægelsen derfra. Det er præcis den mekanisme der gør at et hurtigt tilstandsskift ikke føles som et hak.

### 5.2 Reduce-motion

`getReduceMotion` + `reduced` + `registerDisposable` — der er en eksplicit gren der slår animationen fra når OS'et beder om det. Den skal vi også have.

---

## 6. Vores nuværende fold (Jarvis Desk)

### 6.1 Filer

- `apps/jarvis-desk/src/lib/chatFlowModel.ts` — 534 linjer
- `apps/jarvis-desk/src/lib/foldHukommelse.ts` — 116 linjer
- `apps/jarvis-desk/src/components/rich/ChatFlowPresentation.tsx` — renderer hovedet

### 6.2 To akser — de må ikke blandes

**`HovedTilstand`** = hvad turen ER:
`aktiv` · `formidlet` · `afbrudt` · `fejlet`

**`ArbejdsTilstand`** = hvad visningen GØR:
`placeholder` · `active` · `history` · `summary`

### 6.3 Udledningen (målt i koden)

De tre funktioner står i `chatFlowModel.ts`: `hovedTilstandFor` på **linje 188**, `hovedTekst` på **linje 201**, `arbejdsTilstandFor` på **linje 428**. (Et tidligere udkast citerede `191-215`; det interval indeholder ikke funktionerne, og henvisningen er hermed rettet.)

```
hovedTilstandFor:
  failed        → 'fejlet'
  interrupted   → 'afbrudt'
  arbejdeEfterSvar → 'aktiv'
  koerer && !finalAnswerStarted → 'aktiv'
  ellers        → 'formidlet'

arbejdsTilstandFor:
  end !== 'active' → 'summary'
  finalAnswerStarted → 'history'
  harArbejde     → 'active'
  harSvar        → 'history'
  ellers         → 'placeholder'
```

`hovedTekst` bøjer ordet i tid: `aktiv`+arbejde → «Arbejder», `aktiv` uden → «Tænker», `formidlet`+arbejde → «Arbejdet», uden → «Tænkte». `afbrudt` → «Arbejdet afbrudt»/«Afbrudt». `fejlet` → «Arbejdet fejlede»/«Fejlede».

### 6.4 Den ENE «kører»-definition

```ts
const koerer = input.status === 'working' || !!input.arbejdeEfterSvar
```

Før blev ordet og gaten udledt af **hver sin** definition, og derfor kunne hovedet sige «Tænkte» mens turen kørte (målt 18/11-2026). Nu læser begge denne.

### 6.5 Rækkefølgen som data

`segmenter` bevarer rækkefølgen (26/11-2026). `workBlocks`/`finalBlocks` er **afledt** af segmenterne, så eksisterende læsere er uændrede. Segment-id'et kommer fra `kildeNoegle` — `blokId` først, derefter `tool_use.id`, til sidst forekomsten. Aldrig `hash(block.text)`: teksten vokser under pacing, og så skiftede React-key'en hvert frame.

### 6.6 Fold-hukommelsen

`aabenManuelt` var `useState` i komponenten og blev nulstillet ved remount (målt 30/10-2026). Nu en Map keyed på `runId ?? beskedId`, læst i `useState`'s initializer. `runId` er den fælles nøgle: levende række har `activeRunId`, persisteret besked har `run_id`.

### 6.7 `hasObservableWork`

`thinking` tæller **ikke** som observerbart arbejde (målt 14/11-2026). Uden den udelukkelse sagde hovedet «Arbejder» på en tur der kun tænkte. Bjørns regel fra 17/10-2026: «hvis det er tekst uden tool kald så tænker under kørsel og tænkte efter».

---

## 7. Delta — hvad der skal ændres

### 7.1 Visuelt (det lille indgreb)

1. **Foldet skal ikke flytte pacen.** Paceren kører uforstyrret gennem fold-animationen. Dette er en hård regel, ikke en optimering.
2. **Animation: 240 ms, `EaseInOut`, `beginFromCurrentState`.** Én kilde til varigheden.
3. **Reduce-motion-gren** der slår animationen fra.

### 7.2 Bagvedliggende (det store arbejde)

4. **Tilstanden skal være datastyret.** I dag udleder vi `hovedTilstand` af `status` + `finalAnswerStarted`. Codex læser `reasoningRecap`/`prefixActivity` (`visibility`, `default_expanded`, `title`) fra serveren. Kopierer vi kun animationen, får vi et smukt fold omkring en tilstandsmaskine der stadig gætter.
5. **Varighedstæller.** `startedAtSeconds` → `nowSeconds` → `formatDuration`, med `"Working for "`. Vi har ingen tæller i dag.
6. **Subagent-tilstand.** `knownAgents`, `details`, `onOpen`. Vores tur har agenter der arbejder — hovedet ved det ikke.
7. **Kompakterings-tilstand.** `isCompacting` + shimmer + «Context compacted». Vores runtime komprimerer faktisk; hovedet viser det ikke.

### 7.3 Rækkefølgen er ikke valgfri

**Tilstand først. Varighed som én kilde. Tæller og subagent-tilstand som data. Animation sidst.**

Starter vi med animationen, får vi et fold der glider smukt rundt om tilstande der stadig skifter forkert — og så ser det ud som om det virker, mens det er teater. Det er den fejlform der oftest fanges.

---

## 8. Valdi-formatet (reference, så det ikke skal måles igen)

```
.valdimodule
  └─ zstd (magic fd2fb528)                    ← kun nogle moduler; oai_reasoning.bin er rå
      └─ ValdiPacket: [magic 0x0100C633:4][total:4][data]
          └─ ValdiArchive: gentagne entries
              [len:4 LE][navn][pad til 4 hvis topbit][len:4][indhold][pad til 4 hvis topbit]
                  └─ modul: [magic 0x0100C634][strengtabel: 1-byte len][QuickJS-bytekode]
```

**Fælden der kostede ti forsøg:** topbit `0x80000000` i længdefeltet betyder **padding til 4-byte-grænse** — og paddingen gælder **både navnet og indholdet**. Springer man navne-paddingen over, læser man indholdslængden forskudt og får 0 entries uden nogen fejlmeddelelse.

**Bytekoden er QuickJS.** Værdierne bag `ACTIVE_TITLE_INTERVAL_MS` og `MAX_TOOL_ICONS` kan ikke læses med en strengtabel-parser. Det kræver enten Valdis Swift-compilerkæde (`compiler/` i repoet) eller en QuickJS-disassembler.

---

## 9. Åbne punkter

| Punkt | Status |
|---|---|
| `ACTIVE_TITLE_INTERVAL_MS` værdi | Ikke målt — sættes af os |
| `MAX_TOOL_ICONS` værdi | Ikke målt — sættes af os |
| Chat-hovedets disclosure-varighed | Ikke målt — vi bruger 240 ms fra `DisclosureMotion` |
| Codex-foldens egen varighed (vs. `oai_ui`s) | Ikke målt — `codex_ui` kan have egen override |
| Hvilket hoved vi bygger | **Anbefaling: codex-hovedet** — det matcher vores code mode (tæller, agenter, kompaktering) |

---

## 10. Kilder på disk

Udpakket på Bjørns maskine — **uden for repoet**, i hans workspace. Overlever genstart (et tidligere udkast pegede på `/tmp`, som er væk ved næste boot og derfor ikke er en kilde):

```
/home/bs/.jarvis-v2/workspaces/bjorn/research/gpt-apk/
├── valdi_extract.py     ← parseren, kørbar, ingen tredjepartsmodul nødvendig
├── raw/                 ← de ni originale .valdimodule-filer
└── out/
    ├── oai_reasoning/       7 entries
    ├── oai_reasoning_api/   2 entries
    ├── oai_ui/              318 entries (inkl. DisclosureMotion.js)
    ├── codex_ui/            397 entries
    ├── codex_core/          400 entries
    ├── codex_feature/       16 entries
    ├── codex_api/           33 entries
    ├── codex_protocol/      368 entries
    └── codex_logging/       4 entries
```

Genskab en enkelt udpakning med:

```bash
python3 ~/.jarvis-v2/workspaces/bjorn/research/gpt-apk/valdi_extract.py \
  ~/.jarvis-v2/workspaces/bjorn/research/gpt-apk/raw/codex_ui.valdimodule \
  ~/.jarvis-v2/workspaces/bjorn/research/gpt-apk/out/codex_ui
```

Parseren læser zstd via `zstd`-CLI'en når Python-modulet ikke findes — den afhænger ikke af et installeret tredjepartsmodul.

Originalerne: `/home/bs/rea/out_res/resources/assets/*.valdimodule`
