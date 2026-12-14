# MN-EIU — afsluttende accept efter visuel finpudsning

**Dato:** 2026-12-09
**Verificeret mod:** `main` @ `dbc8d735f` (lokal = `origin/main`, verificeret med `git rev-parse` i begge ender)
**Spec:** `docs/analysis/2026-12-07-model-native-execution-spec.md` (MN-EIU v0.1)
**Forrige verifikation:** `docs/analysis/2026-12-07-model-native-execution-verifikation.md` (mod `29e6e6048`)

---

## 0. Kort konklusion

Den isolerede klientaccept er **grøn: 37 af 37 checks** gennem alle fire scenarier
(flade, mobil, streaming, replay) på 32,9 s. Streaming-, reconnect- og replay-evidens
er separat kørt og grøn: **13 af 13 tests**.

Backend og frontend kører samme commit. Den udskudte genstart blev gennemført
kl. 16:47:29, og `/health` melder nu `dbc8d735f` — ikke længere `e1e9e7c04`.

**Hvad accepten beviser, og hvad den ikke beviser.** Den beviser fladeinteraktion,
persistens, eksportveje, API-kontrakter og klient-rendering i en rigtig browser ved
både desktop- og mobilviewport. Den beviser **ikke** de dele af MN-EIU-spec'en der
ligger uden for præsentationslaget — typed canonical outputs (J05), media/vision
(J10), agent-kontrakt (J16) og operator-bro (J17) er fortsat ikke målt adfærd.

---

## 1. Genstart og commit-paritet (målt)

| Mål | Værdi |
|---|---|
| `jarvis-api` MainPID | 2422420, startet 16:47:29 CET |
| `jarvis-runtime` MainPID | 2422426, startet 16:47:29 CET |
| `/health` → `commit` | `dbc8d735f` |
| Git HEAD på disken | `dbc8d735f769a1b523e8a25ab294e0fb84072995` |
| Frontend-bundle serveret | `assets/index-CNBU62CZ.js` |
| Samme fil på disk | `apps/jarvis-desk/dist-web/assets/index-CNBU62CZ.js` |
| Finpudsningskode i bundtet | fundet |

Genstarten blev booket med `defer_until_idle` og ventede på et faktum — at ingen
kørsler var i live — ikke på et antal sekunder. Der var præcis ét aktivt run på
bookingtidspunktet: den tur der bookede den.

---

## 2. Isoleret klientaccept — 37/37

Kørsel: `scripts/run_flade_acceptance.py --runder 1`, artefakter i `/tmp/acc-final/`.

Accepten beviser sin egen isolation: databasen ligger i kørslens temp-mappe,
testhemmeligheden har et andet fingeraftryk end produktionens, og produktionen
**afviser** testtokenet med HTTP 401.

### 2.1 Flade (desktop)

| Check | Målt |
|---|---|
| Tre flader tegnet i browseren | 3 slidere fundet |
| Fladerne har hver sin værdi | 10, 70, 40 |
| Fladen har faktiske dimensioner | 720×160 |
| Fladens titel er synlig | «Flade A / Antal / 10 …» |
| Slideren kan flyttes lokalt | 10 → 55 |
| Isolation: kun den rørte flade ændrede sig | 55, 70, 40 |
| Fladen virker offline | 70 → 33 |
| Gemt revision hentes efter reload | A=55 (forventet 55) |

### 2.2 Mobil (PWA-viewport)

| Check | Målt |
|---|---|
| Tre flader tegnet i browseren | 3 slidere fundet |
| Fladen har faktiske dimensioner | **390×229** (telefonbredde, ikke nedskaleret desktop) |
| Slideren kan flyttes lokalt | 10 → 55 |
| Trækket udløste et gem | 1 POST |
| Gemmet blev bekræftet af serveren | HTTP 200 |
| Isolation | 55, 70, 40 |
| Ingen konsol-/sidefejl | ingen |
| Fladen virker offline | 70 → 33 |
| Gemt revision hentes efter reload | A=55 (forventet 55) |

### 2.3 Streaming

| Check | Målt |
|---|---|
| Tom session svarer 204 | HTTP 204 |
| Follow-ruten svarer 200 | HTTP 200 |
| Svaret er en event-stream | `text/event-stream; charset=utf-8` |
| Strømmen sender frames | 256 byte |

### 2.4 Replay

| Check | Målt |
|---|---|
| Revision med 11 gemt | HTTP 200, `revision: 1` |
| Revision med 12 gemt | HTTP 200, `revision: 2` |
| Historikken kan hentes | HTTP 200 |
| Begge revisioner i historikken | 2 poster |
| Nyeste revision er den sidst gemte | `{"antal": 12}` |

---

## 3. Streaming, reconnect og replay — separat evidens

Kørt som `vitest run` på de tre dedikerede accept-filer:

| Fil | Tests |
|---|---|
| `src/lib/streamAcceptance.test.ts` | grøn |
| `src/lib/streamReconnectAcceptance.test.tsx` | 3 grønne |
| `src/lib/replayAcceptance.test.ts` | grøn |
| **I alt** | **13/13 passed** |

Reconnect-testen beviser klientens egen genforbindelse: den genoptager fra
vandmærket (`from_idx=10`) mod run-loggen og duplikerer intet.

**Skeln:** 37/37-accepten måler fladeinteraktion og API-kontrakter i en browser.
Disse 13 måler strømmens og genforbindelsens mekanik i reducers og klientlogik.
De er to forskellige bevisniveauer og skal ikke lægges sammen til ét tal.

---

## 4. Visuel finpudsning — hvad der blev ændret

To konkrete fejl, hver med sin rod-årsag:

1. **Hvide browser-standardknapper.** Klassen `.flade-vaerktoej-knap` havde **nul CSS**.
   Browserens egen knap stod igennem, fordi der ikke var noget at overskrive med.
   Nu: primær handling synlig med accent-kant, sekundære handlinger (HTML, JSON,
   Markdown, Skabelon, Historik) i en overflow-menu med Escape og klik-udenfor.
   Alle funktioner bevaret.

2. **Grafetiketter ude af flugt.** Kategorierne lå i en **separat flex-række** med
   `space-between`, så de aldrig kunne flugte med søjlerne uanset styling.
   Nu: etiketter, akseværdier og hjælpelinjer tegnes inde i SVG'en på samme geometri
   som data. Søjler måles fra nul, linjer får punkter med præcise tooltips.

Verifikation: screenshots ved 1100 px og 390 px, set med egne øjne. Målt:
kategori-centre 44 px fra hinanden (man=78, tir=122, ons=166 …), transparent
knapbaggrund med accent-kant, **ingen vandret overflow** ved 390 px, begge
linjeserier tegnet (2 polylinjer, 12 punkter), hover-effekt 0 → 1.

---

## 5. Hvad der IKKE er verificeret

- **J05 typed canonical outputs:** fil-eksistens kun, ikke kontrakt-dækning.
- **J10 media/vision, J14 klient-paritet, J16 agent-kontrakt, J17 operator-bro:**
  filer findes, adfærd ikke målt.
- **Native Android:** udskudt, ikke blokerende. Dokumenteret i
  `docs/analysis/2026-12-09-native-android-udskudt.md`.
- **Spec'ens DSH-tal (C1–C4):** citeret, ikke reproduceret mod egne data.
- **Live resources (epoch + revision):** revisionsreglen er målt; server-epoch og
  separat heartbeat er ikke målt i denne accept.

---

## 6. Ændringer foretaget i denne accept

**Ingen kodeændring.** Dette er en måling plus dokumentation. Den visuelle
finpudsning blev committet før accepten (`dbebc14bd`, merget i `dbc8d735f`) og er
den kode der blev målt på.
