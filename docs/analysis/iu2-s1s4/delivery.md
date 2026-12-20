# S1/S4 · afgrænset kandidat

Ejer har godkendt designet og nulmåling → S1/S4. Alle IU2-A01–A30 i `contract.md` bevares; S2/S3/S5/S6 påbegyndes ikke. Baseline/rollback: 0973bcc777e61390584cb4ef238dd93793ff372d. Kandidat er ikke integreret eller deployeret.

## Ændring
- Eksisterende `vaelg_flade` kan komponere box/tabs og give et on-demand feltkatalog. Eksisterende guard, renderer, præferencer og tælling genbruges. Ingen ny action authority, service, dependency eller obligatorisk helper-call.
- Valgfrit bounded grid-layout giver 1–3 kolonner og spans i læserækkefølge. Containeren stables ved smal bredde. Lange etiketter ombrydes.
- Ugyldige underdele, for stor/dyb komposition og HTML/tool-genveje afvises. Fanenavne højst 60 tegn. Ingen stilkode fra modellen.
- Kun to importlinjer og boxens eksisterende wrapper/div ændres i NativeRichBlock; ingen ændring i keys, fold, syntesebegrænsning, pacing eller transkriptlevering.

## Målt forbedring
Samme frosne 24 requests, håndsatte route-argumenter: 20/24 → 24/24. De fire nye kompositionsmuligheder er forskellen; alle otte prosa-negativer bevares. Dette måler ruten, ikke naturlig modelselektion.

Samme syntetiske MessageRow-rapport ved 1280 px: nøgletal 306 → 938 px; graf 306 → 622 px; kilden fortsat 306 px. Ved smal bredde én kolonne i samme rækkefølge. Chat/Code × 320/768/1280: ingen dokument-overløb eller pageerrors. Separat stressprøve: 200% root-tekststørrelse, lange fanenavne, tastatur, resizing med bevaret fokus/checkbox, disclosure; alle seks konfigurationer bestået. Ingen skærmlæseraccept udført.

Værktøjets faste JSON-schema: 9.979 → 5.838 tegn (-41,5%). Det er tegn, ikke målte tokens eller faktureret besparelse. Ingen betalte/modelgenererede benchmarkkald. Et read-only Centralen-snapshot blev hentet; modelkvoterest er ukendt.

## Verifikation
- Baseline før ændringer: 150 backend, 397 fokuserede frontendtests; seks browserkonfigurationer.
- Kandidat: 178 backendtests bestået, to eksisterende DeprecationWarnings.
- Fuld frontend: 5.306 bestået, 40 eksisterende skip; 679 beståede testfiler, 15 eksisterende skip.
- `npm run build` og `npm run build:web` bestået. Eksisterende store-chunk/lottie-advarsler. Separat preview-entry build ændrer ikke produktionsentry.
- ESLint ændrede TS-filer: ingen fejl; én eksisterende useEffect-afhængighedsadvarsel i NativeRichBlock (beskyttet leveringsområde, ikke ændret).
- Én uafhængig slutreview; begge vigtige fund rettet med RED→GREEN: ugyldigt indlejret fanebarn og tavs afkortning af for langt fanenavn. Ingen udestående minor-fund.
- Git attribution hooks aktive; ingen bypass.

## Begrænsninger og beslutninger
- Source-revisioner remounter allerede på baseline via content-key. Denne beskyttede adfærd ændres ikke; source-opdatering kan fortsat nulstille lokal tilstand. S3/A15 er ikke accepteret.
- Små integrationer i de eksisterende store filer er valgt frem for en bred refaktor af præsentationen. Ny logik ligger i fokuserede moduler; størrelsesgælden består.
- Deterministiske fixtures og en installeret-shell-prøve er ikke naturlig modelselektion, fuld 90-case accept, fuld UF-genaccept, PWA-runtimeparitet, stream/reconnect-accept eller produktionsrelease.
- Ingen p95-regressionspåstand; der er ikke en sammenlignelig render/interaction-performancemåling med lange sessioner. A28 står delvis.
- Kandidat forbliver isoleret til ejerreview. Ingen næste fase, merge eller deployment.

## Reproducerbarhed
Fra repo: `python -m pytest tests/test_surface_tools.py tests/test_jarvis_ui_guard.py tests/test_flade_negativ_kontrol.py tests/test_flade_adoption.py tests/test_surface_composition.py tests/test_surface_catalog.py tests/test_flade_layout.py -q`.
Fra apps/jarvis-desk: `npm test`; `npm run build`; `npm run build:web`; `npx vite build --config vite.iu2.config.ts`.
Frosset corpus og begge rapporter ligger ved siden af denne fil. Baseline- og kandidatscreenshots, målescripts, JSON-resultater og logs leveres i chat-outputarkivet.

## Installeret klientprøve
Kodekandidat `d80ef40a7` blev bygget som separat preview-entry og vist i installeret Desk 0.6.591 (AppImage main/preload), separat profil. Chat og Code: ingen pageerrors; resize bevarede fokus/checkbox; tastaturskift af faner bestod. To optagelser og screenshots ligger i leverancearkivet. Preview er efterladt åbent; normal klientinstallation er urørt. Et plus i buildmærket skyldes lokale, utracked målefiler, ikke ucommittet produktkode.

Read-only Centralen-snapshot viser faktiske cache/DB-værdier og den accepterede git-baseline. Grafens eksisterende brøkdelstiks for antal er ikke rettet i S1/S4; A08/S2 er fortsat uafsluttet. Snapshot-data er ikke en friskhedsgaranti.
