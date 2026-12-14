# Renderingsprofil af den rigtige Desk-app, før og efter Puls-rettelsen (2/12-2026)

**Status: målt, én rettelse frigivet (0.6.481). Resten er målte omkostninger og forslag, ikke ændret kode.**
Metode og rå-scripts: `docs/audits/data/2026-12-02-app-profil/` (`profil.mjs` før, `profil2.mjs` efter, `ab.mjs`, `anim.mjs`, `analyser.mjs`). Appen er startet fra worktree med en ikke-minificeret production-build (`vite build --minify false --sourcemap`) og fjernfejlfinding på 127.0.0.1:9333, på Bjørns egen profil. Skærmene kører 144 og 165 Hz (frame-budget ca. 6-7 ms). Rå optagelser er ikke gemt.

## 1. Før og efter (hovedtråd, under en tur)

| | før (0.6.480) | efter (0.6.481) |
|---|---|---|
| hovedtråd optaget | 65 % (op til 99 %) | 44 % i hele vinduet; 19 % i «som den er»-vinduet med puls kørende |
| layouts/s | 154-166 (7169 på 46,5 s) | 7 (328 på 45,4 s); 5 i det kontrollerede vindue |
| layouttid | 9,9 s (21 %) | 0,42 s (0,9 %) |
| Paint / PrePaint / Layerize | 2,4 / 2,2 / 1,3 s | 3,9 / 0,8 / 0,3 s |
| script (FunctionCall) | 4,9 s | 5,1 s |
| GC | ~~1,5 s, 8263 hændelser~~ (se §9: tæller var forkert) | ~~1,9 s, 9884 hændelser (220/s)~~ (se §9) |
| profilens `(program)` / `(idle)` | 53 % / 35 % | 32 % / 56 % |

**Forbehold:** de to vinduer er ikke identiske i aktivitet (første var strømmende hele vejen, andet havde stille faser, `aktiv` var falsk i flere A/B-vinduer). Den robuste sammenligning er den kontrollerede: «som den er» (puls kørende, intet andet ændret) gav **95-170 layouts/s og 76-97 % hovedtråd før** og **5 layouts/s og 19 % efter**. Layoutarbejdet pr. frame er væk; resten af forskellen i hovedtråd kan delvis skyldes mindre aktivitet.

## 2. Hvad der er tilbage (målt, ikke rettet)

- **Indlæsning:** hele samtalen mountes på én gang: 992 DOM-noder ved 1,1 s, **69.206 ved 3,2 s**; én opgave på **993 ms** blokerer hovedtråden (derudover 126 og 60 ms); script 2,8 s og GC 1,1 s på 11,7 s; JS-heap ca. 555 MB lige efter indlæsning (321 MB under turen). Indlæsningen vokser med samtalens længde.
- **DOM-størrelse:** 69.733 elementer (214.075 `Nodes` inkl. frakoblede), 483 beskeder, 330 rundelinjer, **9.333 SVG-elementer**, 431 billeder, 75 tabeller, 38 kodeblokke, **39.366 JS-lyttere** (31.353 under turen). 1.837 `msg-action-btn`, 1.109 `ref-link`, 1.105 hver af `rv-r`/`rv-hoved`/`rv-ikon`/`rv-sum`/`rv-chev`.
- **Det der holder layout billigt:** `content-visibility` på alle 483 beskeder (layouttræet er kun ca. 2.300-2.800 objekter af 69.733 noder). Uden den ville hvert layout koste mange gange mere.
- **Paint:** 78 paints/s, 3,9 s af 45 s: shimmer (`background-position`) og ikon-glimt (`mask-position`) gentegner hver frame; det kan ikke ligge på compositoren som skrevet.
- ~~**GC-tryk:** ca. 220 mindre GC'er i sekundet~~ — **forkert** (se §9): tallet talte V8's GC-DELFASER (ca. 40 trace-hændelser pr. GC), ikke GC'er. Rigtigt tal: 127 GC'er på 40 s (ca. 3/s).
- **Færdige animationer der bliver stående:** 329 `rv-code-runde-ind`-animationer (opacity, fill) ligger i animationslisten på alle gamle rundelinjer.
- **Sidebar:** 57 `scrollbar-color`-transitions (120 ms) på sidebarens rækker ved hver opdatering; små, men de udløser stilberegning.

## 3. Konsekvenser

1. Frame-budgettet på 144-165 Hz er 6-7 ms. Før rettelsen brugte appen ca. 6,5 ms pr. frame på pipelinen alene; det forklarer timing-jagten i det visuelle lag (rAF-hakker, forsinkede overdragelser). Efter rettelsen er pipelinen ikke længere den dominerende post under en tur.
2. Resten af tidsbudgettet er nu script (11 %) og paint (9 %), plus det store DOM. GC-andelen på 4 % var en optællingsfejl; den rigtige er ca. 1 % (§9).
3. Indlæsning og hukommelse skalerer med samtalelængden, ikke med det der er synligt. Det er den største resterende post og den der giver «tung at loade».

## 4. Forslag (rækkefølge efter forventet gevinst pr. indsats; intet er gjort)

1. Virtualiser transcripten (monter kun beskeder nær viewport; behold `content-visibility` som fald): angriber indlæsning, DOM, heap, lyttere og GC samtidigt.
2. Flyt shimmer og ikon-glimt til compositoren (`transform`/`opacity` på et overlay i stedet for `background-position`/`mask-position`): fjerner de fleste af 78 paints/s.
3. Fjern fill fra de færdige indgangsanimationer (`rv-code-runde-ind`) og delegér hændelser på `msg-action-btn`/`ref-link` (39k lyttere).
4. ~~Find allokeringen bag de 220 GC'er/s~~ — udgår: GC-antallet var en optællingsfejl, og allokeringsprofilen (§9) viser ingen enkelt post der koster mærkbar CPU.

## 5. Virtualisering af historikken (0.6.482, målt i den rigtige app)

`lib/vindueretHistorik.ts` + `components/code/VisAeldre.tsx` (Code Mode): kun de seneste 60 beskeder monteres; ældre hentes ind 40 ad gangen når man ruller mod toppen (IntersectionObserver, 800 px luft) eller klikker «Vis ældre beskeder (N)». Vinduet er forankret i halen, men toppen fastholdes når man har udvidet; skift af samtale nulstiller; rullepositionen holdes ved at justere `scrollTop` med forskellen i `scrollHeight`. Rail-hop til en ældre besked monterer den først (`sikrRendering`). `content-visibility` er beholdt som fald. Chat Mode er ikke ændret.

Målt i Electron-appen på Bjørns profil, samme samtale (485 beskeder), skift til samtalen:

| | før | efter |
|---|---|---|
| beskeder monteret | 483 | 60 (425 skjulte) |
| DOM-noder | 69.733 | 9.485 |
| SVG-elementer | 9.333 | 1.222 |
| JS-lyttere | 39.366 | 2.448 |
| JS-heap | 555 MB | 111 MB |
| længste hovedtråds-opgave | 993 ms | ingen over 50 ms |
| script ved indlæsning | 2,8 s | 0,16 s |
| første beskeder synlige | ca. 3 s (genindlæsning) | 576 ms (skift) |

Rullepositionen ved udvidelse: 0 px drift (to målinger, én med 1.611 px forskydning). «Rul til toppen» henter alt ind i én omgang (146 af 146); rail-hop til den ældste besked monterer samtalen og lander på den. Når alt er hentet ind, er omkostningen den gamle (32.000 noder i 146-beskeders-samtalen).

**Konsekvenser og forbehold:** browserens indbyggede søgning (Ctrl+F) finder kun monterede beskeder; ældre skal hentes ind først (rul op eller klik). Rail og StickyPrompt arbejder på de monterede beskeder (rail-hop monterer selv). Mobil/PWA (<700 px) har ikke `content-visibility`, så vinduet betyder mest dér. Chat Mode (ChatView) har samme lange-samtale-problem og er ikke taget.

## 6. Chat Mode (0.6.483)

Chat Mode havde allerede et vindue (120 beskeder, en knap, +120, positionsjustering), men det blev aldrig målt: i den rigtige app er **120 chat-beskeder stadig ca. 55.000 DOM-noder** (ca. 420 pr. besked, mod ca. 160 i Code Mode). `ChatView` bruger nu det delte `lib/vindueretHistorik.ts` med grundvindue **40** og trin **30**: automatisk indhentning ved rulning mod toppen, fastholdt top efter udvidelse, positionsjustering, rail-hop til ældre beskeder, nulstilling ved samtaleskift uden blink (den gamle `useEffect`). Den gamle knap og dens CSS er fjernet; `VisAeldre` deles med Code Mode.

Målt i den rigtige app (chat-samtale på 149 beskeder, «Discord DM»): 40 beskeder monteret, **20.416 noder**, 3.402 SVG, heap 58 MB, ingen opgave over 50 ms, første beskeder efter 3,2 s (netværk + montering); 0 px positionsdrift ved udvidelse (to målinger); alt hentet ind = 41.196 noder; rail-hop til den ældste lander på den. Før/efter er ikke målt på samme chat-samtale (før-målingen på 55.000 noder var en 485-beskeders samtale i 120-vinduet), så 3× pr. monteret besked-forholdet er et overslag, ikke en parret måling.

## 7. Shimmer og glimt på compositoren (0.6.486)

**Måling før ændringen (harness, aktiv rundelinje, 60 Hz headless):** shimmer og glimt står for ca. 90 % af linjens hovedtrådsomkostning (18-20 ms/s → 2 ms/s uden dem, 110 → 0 paints/s). Hver for sig giver de kun 20-30 %, fordi de deler pipeline pr. frame; derfor er begge flyttet. Kun at begrænse sweepet til 30 fps (`steps()`) gav 5-30 % og er forkastet.

**Ændring (kun den aktive rundelinje):** teksten står i sin egen farve (`--fg-3`), og et lysbånd (`::after`) glider hen over den med `transform`; `-webkit-mask-clip: text` klipper båndet til glyfferne. Foldpilens glimt ligger i et 50 % bredt vindue med en statisk gradientmaske, som flyttes med `transform`, mens ikonet inde i det flyttes modsat. Bane, 1,8 s, 300 ms opstart og hvile er som før. Masken sidder på tekstbæreren, ikke på `.rv-arbejdsindhold`: en forælder-maske udelader tekst i børn med egen animation og gjorde titlen usynlig (målt: 0 pixels; fanget af pixelkontrollerne 9-10 i `titel-glid.maal.mjs`). De gamle `.shimmer`/`rv-ikon-glimt`-regler gælder uændret alle andre steder (rækker i folden, tænkelinjer m.fl.).

**Harness efter:** aktiv linje 18-23 → 2,9 ms/s hovedtråd, 110 → 0 paints/s, raster 3,6-4,6 → 0 ms/s; titlen synlig stabil og under glid (kontrol 9-10); bånd set midt i sweepet, klippet til glyfferne.

**Den rigtige app (Electron, 45,1 s under en tur, efter 0.6.486):** hovedtråd optaget 16 % (65 % før Puls-rettelsen, 44 % efter), layouttid 0,19 s (9,9 → 0,42 → 0,19), paint 0,26 s og 22 paints/s (3,9 s og 78/s), script 1,9 s (5,1 s), `(idle)` 84 % (35 % → 56 %), DOM 17.543 noder, heap 49 MB. **Forbehold:** de tre vinduer er ikke ens i aktivitet (denne tur var lettere), så forskellen kan ikke tilskrives alene shimmer; det parrede tal er harnessen (18-23 → 2,9 ms/s). A/B-vinduerne i den rigtige app ramte turens afslutning (`aktiv` falsk), og «som den er» viste 127 layouts/s og 64 % hovedtråd — det er den streamede svartekst, der vokser frame for frame, ikke animationerne.

**Ikke gjort:** shimmer på `.rv-sumT`, tænkelinjer og rækkeikoner (`.rv-ikon-glimt`) i åbne folder er uændrede; `klokke-glow` (box-shadow) og 78 færdige `rv-code-runde-ind`-animationer er stadig der.

### 7b. RULLET TILBAGE i 0.6.488 (samme dag)

Bjørn: «shimmer i den aktive linje er blevet en stor firkantet blok der kører igennem». Lysbåndet (`::after`) blev altså IKKE klippet til glyfferne i hans klient: `-webkit-mask-clip: text` er et legacy-værdi, og Electron 33 er Chromium 130, mens harnessens Chromium er nyere; min måling og mine billeder kom udelukkende fra harnessen (og i den rigtige app målte jeg kun tal, ikke udseende). **Årsagen er ikke bekræftet** (hypotese: `text` er ikke gyldigt for den upræfikserede `mask-clip` som `-webkit-mask-clip` er blevet alias for i nyere Chromium; i så fald ignoreres deklarationen og masken klipper ikke). Hele ændringen (tekst-bånd og foldpilens vindue) er rullet tilbage; de gamle `.shimmer`/`rv-ikon-glimt`-regler gælder igen. Tallene i §7 (harness 18-23 → 2,9 ms/s) står som MÅLT PÅ HARNESSENS CHROMIUM, ikke som en gevinst i appen. **Lærdom:** en visuel ændring skal ses i den rigtige Electron-version (og i PWA'en), ikke kun i harnessen; og en glyf-klippet teknik skal have en pixelkontrol på selve klippet (at båndet IKKE er synligt mellem glyfferne), ikke kun at teksten er synlig.

## 8. Lyttere og genmontering — afklaret uden kodeændring

**Lyttere** (`lyttere.mjs`, `getEventListeners` over alle elementer i den rigtige app, 61 beskeder monteret, 12.337 noder): **1.349 lyttere** (1.024 elementer), mod 39.366 før historikvinduet. De 39.000 var DOM-størrelse (§5), ikke noget delegering kan fikse. Fast overhead ca. 260 (Reacts rodcontainer 139, `window` 120 heraf 88 `storage` fra én lytter pr. komponentinstans i `lib/visningsPref.ts`). De øvrige ca. 950 er `click` pr. element: 232 `msg-action-btn`, 229 `rv-r`, 96 `img.link-github`, 78 `rv-arbejdsknap`, 48+42 `ref-link` — React sætter selv en `onclick` på hvert element med en `onClick`-prop. Delegering ville kræve at fjerne `onClick` fra dusinvis af komponenter for en ubetydelig gevinst; **ikke gjort**.

**Genmontering** (`genmontering.mjs`, MutationObserver på rundelinjer og beskeder under en rigtig tur, 62 s): rundelinjer mountes ÉN ad gangen under turen (+1 pr. runde, højst 1 kørende `rv-code-runde-ind`-animation, aldrig ≥ 20 samtidige). Ved turens afslutning sker ÉN batch (+5 runder, +1 besked, −29 runder, −2 beskeder): den levende række erstattes af den gemte, og det haleforankrede vindue (§5) lader de to ældste beskeder falde ud af DOM'en. Der er **ingen total genmontering af transcripten**. De «329 kørende animationer» i den tidligere måling (§2-3) var et målefejl-øjeblik ved indlæsning, og `rv-code-runde-ind` har ingen fill-mode, så der er heller ikke «stående færdige animationer»; begge punkter i forslag 3 er derfor ugyldige og fjernet fra listen.

## 9. Allokeringsprofil under en tur (V8 sampling-heap-profiler) og rettelse af GC-tallene

**Rettelse først:** «8263 / 9884 GC'er (220/s)» i §1-§4 var en optællingsfejl. Mit filter tog alle trace-hændelser der hed `V8.GC…`, og hver GC udsender ca. 40 sådanne DELFASER (`V8.GC_SCAVENGER_*`, `V8.GC_MC_*`). Den rigtige optælling i denne måling: **117 `MinorGC` + 10 `MajorGC` = 127 GC'er på 40 s (ca. 3/s)**, samlet GC-tid højst 0,43 s af 40 s (≈ 1 %, og det tal summerer også indlejrede hændelser). GC er ikke en flaskehals. «Mistanke» i §4.4 om pacing-hooken var altså ugrundet.

**Målingen** (`alloc.mjs`, 40 s under en rigtig tur, `HeapProfiler.startSampling` med `includeObjectsCollectedByMajor/MinorGC`, kilder via sourcemap): **690 MB allokeret = 17 MB/s**; heap flad (45 → 45 MB), altså kortlivet affald der samles af scavengeren.

| post (inklusiv, appens egen kode) | andel af allokeret | |
|---|---|---|
| `GlobalAst` (`MarkdownRenderer.tsx:407`): re-parse af hele blokteksten ved hver ændring (micromark, gfm-autolink, unist, hast-til-JSX) | 55 % (377 MB) | er memoiseret på `md`, men `md` ændrer sig ved hvert pacet trin, så hele blokken parses forfra: O(n) pr. opdatering |
| `SessionContext` `mergeServer` → `sameMessage` (`JSON.stringify(a.content)` for hver besked ved hvert server-refresh) | 9 % (59 MB) | stringificerer hele historikken pr. refresh |
| `CodeView` / `CodeAssistantTranscript` / `RaekkeTranskriptImpl` (React-render) | 4-8 % hver | |
| `tildelRunder` (rundemodellen), `godkendelseIFolden`, `mergeEnvironmentEvidence` | 1,7 %, 1,6 %, 2 % | |

**Vurdering:** ingen af dem koster mærkbar CPU. I den tidligere CPU-profil (46,5 s) var `GlobalAst` 0,9 % af tiden, `maalteRedigeringer` 0,7 %, `formatRelativeTime` 0,5 %; JS i alt ca. 10 %, mest React. Allokering er altså ikke årsagen til timing-problemerne, og der er ingen kodeændring at tage her. To mulige småting, hvis man vil have dem alligevel: (1) parse kun den voksende sidste markdown-gruppe frem for hele blokken ved streaming; (2) i `sameMessage` sammenlign billige felter og indholdets længde/versionsstempel før `JSON.stringify`. Begge er ubevisede gevinster; mål før.

### 7c. Andet forsøg (0.6.491): lyskopi i et glidende vindue — uden klip til tekst

**Hvorfor blokken ikke kunne gengives:** `-webkit-mask-clip: text` klipper korrekt i den rigtige Electron 33 / Chromium 130 på Bjørns maskine (statisk, animeret og med `will-change`; `klip-test2.mjs`) og i Chromium 145 (også mobilemuleret). Årsagen til blokken hos Bjørn er derfor stadig ukendt (muligvis en anden browser end Electron). I stedet for at gætte er teknikken skiftet til en der ikke KAN give en blok.

**Teknikken:** titlen står i `--fg-3`; en KOPI af teksten i lys farve (`.shimmer-i`: `data-t` + `::before`, så `textContent` og skærmlæsere er uændrede) ligger i et 50 % bredt vindue (`.shimmer-v`: `overflow: hidden`, statisk gradientmaske) der flyttes med `transform`, mens kopien inde i det flyttes modsat og dermed står stille. Højlyset er en del af selve teksten og kan fysisk kun stå på glyffer. Teknikken bruger kun `overflow`, `transform` og en gradient-`mask-image` (som foldpilens glimt gør). Kun glid-varianten (standard i Code Mode) får den; `organisk`/`original` beholder den gamle `.shimmer`.

**Pixelkontrol af SELVE klippet** (`titel-glid.maal.mjs` kontrol 11-13): basisbillede uden kopien giver tekstmasken; i 40 billeder under sweepet skal ALLE lyse pixels ligge inden for masken (±2 px). Harness: 0 uden for masken. Mutationen «vinduet får hvid baggrund» giver 4.051 pixels uden for masken og kontrol 12 fejler. **Rigtig Electron på Bjørns maskine** (`aktiv-linje2.mjs`, en levende aktiv linje): vindue 79,97 px = 50 % af 159,95 px, kopien 200 %, `textContent` = titlen, 25 billeder, 131 lyse pixels, **0 uden for glyfferne**; billede set.

**Ydelse (harness, aktiv linje, 60 Hz):** 4,1 ms/s hovedtråd og 0 paints/s mod 18-23 ms/s og 110 paints/s med den gamle shimmer.

**Ikke verificeret:** PWA'en på telefonen (Android-browser og version ukendt) og Safari/iOS; teknikken er konstrueret til ikke at afhænge af noget klip, men er ikke set dér.

## 10. Aktiv rundelinje: livscyklus mod runtime (to årsager rettet)

**Symptom (Bjørn):** linjen vises, forsvinder lidt, kommer igen; kommer nogle gange aldrig; pauser mellem agentiske runder. **Princippet:** runtime ejer sandheden om arbejdet; præsentationen ejer sandheden om hvad brugeren ser; de koordineres, men er ikke samme tidslinje.

**Måling (`tidslinje.mjs` + `livscyklus.analyse.mjs`; opsummeringerne ligger i `data/2026-12-02-app-profil/livscyklus-*.opsummering.json`, de rå optagelser på 3 MB stykket er ikke gemt):** fetch-tee af SSE-strømmen og en DOM-sampler på ÉT ur i den rigtige Electron-app (Bjørns profil, hans app lukket, debug-port 9333), dømt på TOMRUM / FOR TIDLIGT / ALDRIG AKTIV. Harness-matrix A-M i `livscyklus.scripts.mjs` / `livscyklus.kor.mjs`.

| | baseline (0.6.491) | efter |
|---|---|---|
| tidsrum midt i turen uden aktiv linje | 6 huller, 29,6 s (3,4-6,1 s hver) | 1 hul, 6,0 s (se nedenfor) |
| linjer der aldrig var aktive | 4 af 7 | 0 |
| linjer der forlod aktiv tilstand før efterfølgerens første tegn | 1 (1,5 s) | 0 |

**Årsager:** (1) en linje blev FØDT lukket, hvis runtime allerede havde afsluttet runden, selvom brugeren endnu ikke havde set efterfølgeren (`saaAktiv`/`runtimeAktiv`). Nu: aktiv ⇔ `streaming && !efterfoelgerSet`, dvs. indtil efterfølgerens første synlige tegn. Historik, replay og en linje født med synlig efterfølger er stadig lukket. (2) Tænkning efter en syntese blev buffer-lagt i `ventende` (Situation A, som hører til FØR rundens første kald) også når den kom EFTER en syntese (Situation B) og gav et hul; den opretter nu straks en strækning i begge baner (`opdelEfterRundeidentitet` og `sektionerFraSvarEfterRundeidentitet`). Titlen falder tilbage til `staaendeTitel` og dernæst linjens egen beskrivelse. `visuelFaerdig`-proppen er fjernet. Testen ved rundeidentitet ~122 er erstattet af fem tests for den visuelle front, ikke slettet.

**Rettelse til min egen analysator:** appens optager gemmer kun billeder ved ÆNDRING, så «sidst aktiv» blev sat til den sidste ændring i stedet for til næste billede; det gav en falsk «for tidligt» (2,7 s) i efter-optagelsen og overdrev baselinens (5,3 s → 1,5 s). Rettet så en tilstand gælder til næste optagne billede; harnessen (hvert billede) er upåvirket.

**Restpunkter, ikke rettet:**
- **Turens start (6,0 s i begge optagelser):** `round_start`/`working_step` kommer efter 0,2 s, men modellen sender ingen blok (hverken tænkning, tekst eller kald) før 6,7 s. Der er ingen indhold at hænge en linje på; det er serverlatens før første token. Ikke undersøgt hvad der ellers vises i headeren i det tidsrum.
- **M (tekst, så lang tavshed uden blokke):** reproducerbar i harnessen, ikke set i rigtige streams.
- **Én ægte tur i hver optagelse.** K (genoprettelse midt i en tur) er kun dækket af harnessen og jsdom, ikke gentaget i den rigtige app. Efter en genindlæsning var 55 historiske linjer lukkede; den ene aktive hørte til en stadig kørende anden tur.
- **PWA og telefon ikke verificeret.**

**Cache-hypotesen:** målt pr. agentisk iteration i `costs` (lane `agentic_round`): ingen systematisk fejl, så ikke årsag til pauserne. Ingen serverændring nødvendig, derfor ingen koordinering med Jarvis om `visible_runs.py`.
