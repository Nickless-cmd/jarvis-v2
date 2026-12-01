# Code Mode — kontinuitetsbaseline (1/12-2026)

**Status: reproducerbar baseline. Ikke en accepttest.** Harnessen registrerer den
nuværende oplevelse; den erklærer den ikke korrekt. Der er ingen assertions, og
exit-koden afhænger ikke af resultatet. Ny kode sammenlignes med en baseline optaget
på en kendt commit.

Ingen produktionskode er ændret i commit'en der indfører harnessen.

## 1. Hvad der er målt, og på hvad

| | |
|---|---|
| Målt kode | `origin/main` @ `9cc8ff163` (merge 1/12 13:28) |
| Klientversion | `apps/jarvis-desk/package.json` = **0.6.466** |
| Browser | Chromium headless-shell 145.0.7632.6 (Playwright 1.58) |
| Pacing-lag | `chat` (= «Jævn tekststrøm»: `useChatPacedBlocks` + `paceRate.ts`) og `code` (standard: `usePacedBlocks`) |
| Scroll-betingelser | container 420 px høj, 1200 px historik over turen, rullet til bund før start |
| Rå data | **ikke** i repoet (ca. 2 MB pr. kørsel). Genereres med runneren; hver fil bærer commit, klientversion og browser i `meta`. |

**Soft-branchen er ikke målt her.** `codePaceClock.ts`, `CodePaceObserver` og Soft-reveal
findes kun på `codex/code-pacing-soft`, ikke på main. Pacer-telemetri (`paceFrames`) er
derfor tom; pacerens adfærd aflæses af DOM'en (tegn pr. frame).

### Hvorfor main og ikke branchen
Første måleserie blev lavet på `HEAD` af `codex/code-pacing-soft` (47 commits bag main).
Den viste en for tidlig rundelinje, som main allerede havde rettet (`265ca3fad`, 30/11
20:35, med i tag `jarvis-desktop-v0.6.465`). Den serie er **kun** bevaret som reference
for genskabelse af videoerne (afsnit 4), ikke som baseline.

## 2. Målemetode

Vejen er produktionens, uden et eneste felt sat af harnessen:

```
SSE-events (v2) → streamReducer → liveBlokke → MessageRow presentation="code"
```

- **Eventrækkefølge** efter serveren (`visible_capability_round.py`):
  `working_step(running)` → `working_step(done)` + `tool_result` → `round_complete` →
  modelkald → syntese-deltas → næste `tool_use`. Slutsvar: `final_answer_start`, derefter
  `final_answer`-blok med `code_answer_start` og `delivery: terminal`.
- **Samme ur som StreamContext:** `elapsedMs` opdateres hvert 500 ms.
- **Én monoton akse** (`performance.now()`): `log` (hvert event når det afleveres til
  reduceren, plus milepæle) og `frames` (DOM pr. `requestAnimationFrame`).
- **Pr. frame og pr. række:** node-identitet (WeakMap), akkumuleret opacity, højde og y
  (i scroll-containerens koordinater), **synlig** højde (klippet af overflow-forfædre),
  `data-round-state`, shimmer/ring/trin, tegnantal i synteser og svar; for hele
  visningen: overlap mellem delvist overlappende synlige rækker, scrollTop,
  scrollHeight, hovedets og foldets tilstand.
- **Rigtige timere** (`setTimeout`), fast seed til ordvalg. Ingen kunstige delays er
  indført i produktionskoden.

### Scenarier
Alle i `kontinuitet.kor.mjs` (`SCENARIER`). Pakker = SSE-deltas à `pakOrd` ord hver `pakMs`.

| | runder | værktøjstid | serverlatens efter værktøj | syntese | pakker | slutsvar |
|---|---|---|---|---|---|---|
| `roeg` | 2 | 0,8 s | 1,5 s | 25 ord | 10 ord / 500 ms | 40 ord |
| `kort` | 5 | 0,5–5 s | 1,5–8 s | 18–30 ord | 13–22 ord / 500 ms | 140 ord |
| `lang` | 3 | 1–9 s | 2–7 s | 90–150 ord | 6–15 ord / 150–500 ms | 220 ord |

`kort` ligner video 1, `lang` ligner video 2 (begge optaget 1/12 13:16 og 13:21).

## 3. Resultater — main @ 9cc8ff163, klient 0.6.466

Alle tal er målt i denne kørsel; tid i ms fra tur-start.

### 3.1 Rundelinjens livscyklus (`kort`, `chat`)

| r | først tegnet (efter tool-start) | aktiv synlig | `round_complete` | forlader (Δ til 1. delta) | syntese sidste tegn vist (Δ sidste delta) | næste linje (Δ sidste tegn) |
|---|---|---|---|---|---|---|
| 0 | 617 (+17) | 8466 | 1101 | 9113 (**+12**) | 12047 (+2946) | 12096 (+49) |
| 1 | 12047 (+2582) | 5400 | 14465 | 17480 (+15) | 19747 (+2282) | 19796 (+49) |
| 2 | 19747 (+1764) | 1916 | 18684 | 21696 (+12) | 24580 (+2396) | 24629 (+49) |
| 3 | 24580 (+1812) | 866 | 23968 | 25479 (+11) | 27863 (+2395) | 27913 (+50) |
| 4 | 27863 (+1803) | 1267 | 26661 | 29166 (+5) | 32262 (+2601) | — |

- Linjen forlader **5–15 ms efter syntesens første delta**, ikke ved `round_complete`.
- Næste linje tegnes ca. **50 ms efter forrige syntese er færdigvist** (gating i
  `codeVisibleBlocks`, `codeTurnPresentation.ts:7`).
- Overdragelsen glider: højde 67,8 → 38 px over ca. 400 ms, opacity 1, y konstant.
- Stilhed (ingen aktiv linje og ingen tekstvækst ≥ 250 ms): **4 %** (`kort`), **6 %** (`lang`),
  kun efter sidste syntese.
- Dobbelteksponering: **0 frames** i alle otte kørsler.

### 3.2 Fremvisning (DOM-tegn)
| kørsel | tegn/s i 0,5 s-vinduer: median / p95 / max | CV | længste hul inde i en syntese |
|---|---|---|---|
| `kort` chat | 50 / 152 / 156 | 0,56 | 51 ms |
| `lang` chat | 136 / 164 / 170 | 0,28 | 51 ms |
| `kort` code | 176 / 224 / 224 | 0,34 | ikke målt (`lang` code: op til 463 ms) |

`chat` har ingen huller > 100 ms. `code` har (`lang`) 8–14 huller > 100 ms pr. syntese. Hastigheden i
`chat` skifter ×2–3 (fx 46 → 118, 104 → 170 tegn/s). Se åbent problem 1.

### 3.3 Fold og scroll
- Fold begynder i **samme frame** som svarets første synlige tegn (`kort`: 34130; 32 ms efter
  `final_answer_start`), varer ca. 366 ms; gruppehøjde 442 → 0 px; opacity forbliver 1.
- Bunden holdes: 0 af 2557 frames med afstand til bund > 2 px; scrollTop 1274 → 865
  under foldet uden spring ud over selve sammenfoldningen.
- Svarets første ord flytter sig **12 → 43 px pr. frame** (`lang`: op til 56) under foldet.
- Hoved-linjen monteres i foldets første frame uden y-spring.
- scrollHeight hopper **31–68 px i én frame** ved nye rundelinjer og synteser, og under foldet
  (11–14 gange pr. kørsel). Se åbent problem 2.

## 4. Reference: genskabelse af videoerne (ikke baseline)

Samme harness mod `5ec32ece8` (`codex/code-pacing-soft`), som endnu havde den mekaniske
afslutning (`aktivRunde = … && !alleKaldFaerdige`):

| | branch `5ec32ece8` | main `9cc8ff163` |
|---|---|---|
| linje forlader | **3–17 ms efter `round_complete`** | 5–15 ms efter 1. syntese-delta |
| stilhed (`kort`, code) | **8033 ms** efter runde 0, 38 % af turen | 11 % |
| runder der aldrig var aktive (`kort`) | **3 af 5** | 0 af 5 |
| scroll-hop ved fold | +18,2 px på alle rækker (hovedet monteres) | ingen |

Video 1 viser det samme mønster (værktøjslinjen synlig under 1 s, ca. 8 s uden indhold,
afsnittet som et ryk). Klientversionen i optagelserne er **ikke verificeret**; Jarvis'
svar i video 2 nævner «Desk 0.6.464», som er før rettelsen. Det er et indicium.

## 5. Fire åbne problemer — hvad der er verificeret, og hvad der er hypotese

### 5.1 Hastighedsvariation ×2–3 ved jævn indgående tekst
**Verificeret i koden** (`lib/paceRate.ts`, `naesteRate`): målraten er
`max(PACE_GULV 48, kilde, indh)`; `indh` er en **ratchet** mod `pending / PACE_CATCH_UP_SECONDS`
(linje 355, 363, 367) og nulstilles kun når `pending <= 0` (linje 315). Hastigheden er
dermed proportional med backloggen med tidskonstant 3 s: den starter i gulvet og stiger
mod ankomsthastigheden, og ratchetten holder den oppe mens bufferen tømmes.
**Verificeret af måling:** `lang` chat: 46 → 120 → 102–168 tegn/s gennem en syntese med
jævn ankomst, hale 102–106.
**Verificeret af måling (burst):** ved en pakke efter 500 ms stilhed hopper fremvisningen
fra 50 til 159 tegn/s ca. 120 ms senere og falder over ca. 400 ms (`kort` syntese 2, pakke
@22184). Årsagen er sandsynligvis linje 390, `rate = max(rate, min(ankomst, LOFT))`, når et
0,3 s-vindue (`PACE_ANKOMST_VINDUE_S`) rammer en pakke.
**Hypotese, ikke isoleret:** hvor stor del af variationen der kommer fra ratchetten, og hvor
stor del fra burst-stien. Det kræver et kontrolleret sweep af `naesteRate` med konstant
ankomst og pakkeafstande på 100/300/500 ms. Ikke kørt.

### 5.2 Rundelinjens indgang animerer opacity, ikke geometri
**Verificeret:** `styles/raekkevisning.css:1008–1010`, `@keyframes rv-code-runde-ind
{ from { opacity: 0 } to { opacity: 1 } }`, og `[data-code-round]` har ingen højde- eller
grid-række-overgang ved indgang. Målt: opacity 0 → 0,89 på ca. 110 ms, højde 67,8 px fra
første frame, scrollHeight +67/+68 px i én frame. Udgangen har en geometri-overgang
(`useCodeCollapsePresence`, `.rv-code-hoved`), indgangen har ikke.
**Ikke afprøvet:** om samme `grid-template-rows`-mønster som `.rv-code-hoved` også fjerner
viewport-hoppet, når bunden er forankret af `overflow-anchor`.

### 5.3 Fold starter ved svarets første synlige tegn
**Verificeret:** `MessageRow.tsx:82–83` udleder `shownAnswerStarted = codeAnswerStarted(visible)`
af pacerens **synlige** output og sender den som `finalAnswerStarted` (`:172`);
`RaekkeTranskript.tsx:712, 826, 831` gør den til `svarBegyndt` og dermed `aaben`. Foldet
*læser* altså pacerens fremdrift (envejs) frem for den strukturelle grænse.
**Målt:** forskellen mellem foldets start og svarets første synlige tegn er **0 frames**;
mellem `final_answer_start` og første synlige tegn **28–47 ms**.
**Konsekvens for kravet:** en strukturel trigger (grænse-eventet) giver højst den
serverlatens der ligger mellem grænse-event og første delta. I harnessen er den kun
ca. 30 ms; på en rigtig server er den **ikke målt**. Et reelt forspring uden at koble
pacerens fremdrift til foldet kræver en målt vindue-størrelse fra en rigtig strøm.

### 5.4 Shimmer og ring signalerer aktivitet efter værktøjerne er færdige
**Verificeret:** for `codeLifecycle` er `aktivRunde = !codeClosing`, altså **visuelt ejerskab**
(`RaekkeTranskript.tsx:462`), mens `mekaniskAktiv` (`:388`) kun styrer uret
(`frozenSeconds`, `:419`) og trinlisten. Shimmer (`:556`) og ring (`:553`) læser `aktivRunde`.
**Målt:** etiketten bliver datid («Kørte 0») 13 ms efter værktøjet, uret står på «1s», og ring
og shimmer kører videre i **8466 ms** (`kort`, runde 0).
**Kontinuitet mellem sidste syntese og svar — verificeret:** efter sidste syntese er
færdigvist findes ingen runde, og hovedet monteres først ved foldet. `venterPaaModel`
(`RaekkeTranskript.tsx:845`) dækker kun tiden før første indhold. Målt: **1618 ms** (`kort`) og
**3284 ms** (`lang`) uden noget element, før svaret begynder. Længden er scenariets egen
serverlatens; tomheden er der uanset.

## 6. Begrænsninger

- **Ikke målt:** thinking-blokke og `Tænker`-etiketten, godkendelseskortet, overgangen fra
  levende til gemt besked, mere end fem runder, netværksjitter (alle pakker leveres på
  faste intervaller).
- **Scenarierne er mine egne**, ikke fanget fra en rigtig tur. Pakkestørrelse og
  -afstand (500 ms) er valgt efter commit `5ec32ece8`s observation af tilbagevendende
  500 ms-pakker, ikke målt på hans server.
- **Headless Chromium uden GPU.** Spøgelsesbillederne i videoerne (hele listen
  dobbelteksponeret i ca. 200 ms, forskudt ca. 25 px) kunne **ikke** genskabes: 0
  overlap-frames i alle kørsler. Årsagen kan ligge i GPU-compositing i Electron, som
  harnessen ikke ser. Uafklaret.
- `commitDirty` i metadata er sand, indtil harnessens egne filer er committet.
- **Testsuiten på main:** `MarkdownRenderer.codeFodnoter.test.tsx` har 2 fejl (3837 bestået /
  2 fejlet / 33 sprunget; 499 filer bestået, 1 fejlet, 12 sprunget) på `origin/main` @ `9cc8ff163` uden tracked ændringer
  (`package.json` afviger kun i versionsnummer fra branchens). Ikke undersøgt; harnessen
  rører ingen produktionsfil.

## 7. Kørsel

```bash
cd apps/jarvis-desk
npx vite --port 5391 --strictPort &
CH=<valgfri sti til Chromium> node src/harness/kontinuitet.kor.mjs kort chat /tmp/kort-chat.json
node src/harness/kontinuitet.analyse.mjs /tmp/kort-chat.json   # milepæle, stilhed, layout, scroll, fold
node src/harness/kontinuitet.rytme.mjs   /tmp/kort-chat.json   # tegn/s pr. syntese
```

Sammenlign altid to filer optaget på hver sin commit; `meta` i filen siger hvilken.
Harnessen skal efterfølgende udvides med netværksjitter, længere ture, thinking-blokke og
overgangen fra levende til gemt besked (ikke gjort).
