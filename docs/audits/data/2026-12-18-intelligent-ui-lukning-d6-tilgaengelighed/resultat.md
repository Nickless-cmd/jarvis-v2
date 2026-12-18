# Lukning D6 — scenarie 25, 71, 72, 73, 74, 75 (2026-12-18)

Base aff26138c. Intet committet. Stier relativt til `apps/jarvis-desk/`.

Målemiljø: vitest 2.1.9 + jsdom + Testing Library. Det er IKKE en rigtig browser og IKKE en skærmlæser.
Kørt: `npx vitest run src/components/rich/NativeRichBlock src/styles/reducedMotion` → 7 filer, 139 grønne.
Nye tests: `src/components/rich/NativeRichBlock.lukning-d6.test.tsx` (76) og `src/styles/reducedMotion.daekning.test.ts` (5).

Kendte røde tests uden for de seks rækker: `WidgetBlock.test.tsx` (flere røde, fx «Unable to find an element with the title: w.html»), `WidgetBlock.live.test.tsx` (2) og `ChatFlowPresentation.fladtFlow.test.tsx` (1; `blocks` er undefined i `ChatFlowPresentation.tsx:214`). Jeg har ikke rørt de filer og ikke kørt dem mod ren base, så jeg kan ikke bevise at de var røde før mine ændringer.

## Produktionsrettelser (reelle huller)
- Tabs manglede ARIA tabs-mønstret: nu aria-controls/labelledby, roving tabindex og piletaster/Home/End — `src/components/rich/NativeRichBlock.tsx:759`.
- Chart: `role=img`-navnet bar kun serienavne; nu også kategorier og værdier — `NativeRichBlock.tsx:856`.
- Tree: dybde og mappe/fil var kun visuelt; nu `aria-level` + skjult tekst — `NativeRichBlock.tsx:985` (hjælper l. 32).
- Berøringsmål: tab (34 px), tabelsorter, citat-knap, select, toggle og slider var under 44 px; ny `@media (pointer: coarse)` — `src/styles/app.css:1077`.
- Reduceret bevægelse (alle uden reduced-motion-regel før): `.koerer-nu-prik` (`styles/koerer-nu.css`, ny blok i bunden), `.liveness-dot` (`styles/liveness.css:43`), `.shimmer` (`styles/app.css`, efter `@keyframes shimmer-sweep`), `.toolgroup.er-koerende` (`app.css:2787`), `.chat-flow-preview--living span` (`styles/chat-flow.css:701`), `.markoer-ring` (`markoer/markoer.css:143`, skalering erstattet af ren udtoning), samt 12 uendelige pulser/blink i `app.css` (blok i bunden: banner-reconnecting, composer listening/transcribing, filetree highlight/active-file, ch-scan/dot/ring/cell, jm-pulse-dot, mc-live-dot, central-dot-red).

## Domme

| # | Dom | Evidens |
|---|-----|---------|
| 25 | **Delvis** | Headless/no-deadlock målt i `NativeRichBlock.lukning-d6.test.tsx:284-330`: netværksfejl (fladen tegnes, slider virker, fejl vises ærligt), promise der aldrig løses (fladen forbliver betjenelig), alle 19 katalogtyper uden `matchMedia`/Provider/api-config kaster ikke og laver nul netværkskald, halv JSON lækker ikke. Mangler: ægte offline (service worker/cache-politik) og ægte headless Chromium er ikke målt her; rigtig browser er kun dækket af den tidligere harness (76/76). |
| 71 | **Bestået** (jsdom) | `lukning-d6.test.tsx:66-140`: 19 katalogtyper har navngivet rod, navn på alle knapper/felter og ingen positiv tabindex; tabs-tastatur (`:83`), chart-navn (`:107`), tree-niveau/type (`:117`), progressbar (`:125`), leverance-status (`:132`). Udeladt: `tool`, `html`, `scene` (kræver vært-infrastruktur, har egne tests). Faktisk skærmlæser ikke målt. |
| 72 | **Delvis** | Touch-pointer (`pointerType` touch) på table, tabs, choices, form: `lukning-d6.test.tsx:141-178`; ingen hover/dobbeltklik/kontekstmenu-afhængighed i `NativeRichBlock.tsx` (`:179`); ≥44 px-regel i `app.css:1077` verificeret som CSS-tekst (`:186`). IKKE målt: faktiske pixelmål, layout, scroll/pinch/swipe — kræver rigtig browser med touch-emulering. |
| 73 | **Delvis** | `reducedMotion.daekning.test.ts`: hver CSS-fil med animation har reduced-motion-blok; hver animerende regel er dækket eller på navngiven undtagelsesliste; ingen `infinite` i reduced-blokke; de seks navngivne huller er låst. Undtaget: `src/figur/` (separat Electron-vindue; `figur.css:141` dækker `.figur-*`-elementerne, men at `.h-*`-klasserne ligger på dem er ikke verificeret). Statisk måling — ikke bevis for at animationen står stille i en browser (`emulateMedia({ reducedMotion: 'reduce' })` mangler). Transitions er ikke revideret. Selektor-matchen er heuristisk (sidste klasse i første selektor). |
| 74 | **Bestået** (for fladeindholdet) | `lukning-d6.test.tsx:201-240`: samme besked i 1280 px/mus og 390 px/touch giver identisk DOM (useId normaliseret) og a11y-fodaftryk for alle 19 typer, samme flade-rækkefølge, og ingen viewport-forgrening i `NativeRichBlock.tsx`. Begrænsning: «PWA» er her samme web-build i smalt viewport; `apps/mobile` (React Native, ingen node_modules) er ikke sammenlignet; CSS-layoutparitet kun i browser. |
| 75 | **Delvis** | `lukning-d6.test.tsx:241-283`: 19 typer i Chat og Code har samme rod, tekst og tastaturfodaftryk; `control`/`form` er bevidst Chat-only (`NativeRichBlock.tsx:480` og `:896` returnerer null uden kontroltilladelse) og testes som sådan. Pace: median af 20 renders pr. type under 50 ms i jsdom — kun et regressionsloft. Mangler: pace mod «eksisterende pace» (stream-/ordtempo) i rigtig browser og e2e-måling af alle typer gennem den autentificerede kæde. |

## Målte begrænsninger (kun i rigtig browser)
Faktiske touchmål i px, responsivt layout, pinch/swipe, ægte offline/service worker, faktisk reduced-motion-render, skærmlæser, ægte renderingstid.

## Proveniens
Denne fil lå allerede i worktree'et (staget, sammen med mine ændrede filer) før jeg skrev den; jeg har ikke selv kørt `git add`. Indholdet her er skrevet ud fra mine egne målinger.
