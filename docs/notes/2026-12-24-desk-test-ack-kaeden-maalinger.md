# Desk-test 24/12-2026 efter deploy 4fe06cbba → a74be03bc: hvor ACK-kæden brød (målt live i Bjørns klient)

Alle tal er målt i en ny, mærket samtale (`[Test af Opus …]`), 11 ture, med de nye målepunkter (`render-ack: gate-ud / release-fjernet / release-spor`).

| Tur | Hvad | Måling | Konklusion |
|---|---|---|---|
| 1 | direkte skrevet ```jarvis-ui | `gate=klar`; ny session ejet af K | **Fund 20 lukket**: ny session får kanonisk ejer; `gate=klar` i stedet for `generation` |
| 1–2 | fence skrevet af modellen | hook: `gate_afventer_fence` | hooken kunne ikke skelne «gaten frigav intet» fra «feltet forsvandt nedstrøms» → nye målepunkter |
| 3–4 | vaelg_flade | `gate-ud surfaces=1` men `release-fjernet sted=wire dele=2` | wire-scanneren (svarmarkør `[[jarvis:answer]]`) flyttede offsets og releasen blev droppet (rettet: `_flyt_release`, indholdsverificeret) |
| 5 | vaelg_flade | `release_udsendt`, **offer udstedt** | første tilbud efter rettelsen |
| 6 | vaelg_flade | `gate grund=generation:OperationalError` | kortvarig skrivelås: genforsøg (3×) før fail-closed |
| 7–8 | vaelg_flade | klient modtog `flade_surface_release` og `flade_ack_offer` (block_index=3, start=1, end=151) | tilbuddet NÅR klienten; `POST /chat/render-ack` udeblev |
| 9 | klienttilstand | komponentens `ackTurn`/`streamIndex` undefined, attributions-provider `null` | roundPresentation droppede attributionen ved indledende blanktegn (rettet: `ackLead`, klientbundle `index-CqGRvFeR.js`) |
| 10–11 | vaelg_flade | `fase=commentary`, offers `[9,0,150]`, `[15,0,150]` udløber uden `mounted`; flade-elementet findes først efter turens slutning | fladen stod i arbejdsfoldens **commentary-lane** (lukket `details`) og var ikke monteret/synlig inden for tilbuddets 2 s |

## Status mod endgame
1. Positiv ACK: **ikke opnået**. Tilbud udstedes og når klienten; kvitteringen udebliver af to uafhængige grunde (blanktegns-attribution — rettet i klient; commentary-lane skjuler fladen — åben).
2. interactive_ready: ikke nået (kræver `rendered`).
3. Kontrolleret render-fejl: ikke gennemført (kræver et monteret tilbud).
4. Feedback i modellens kontekst: ikke verificeret.

## Åben designbeslutning
Skal et tilbud udstedes for en flade der leveres i commentary-fasen (skjult i den lukkede arbejdsfold)? Muligheder: (a) udsted kun tilbud for flader i svar-laneen; (b) lad klienten montere/inspicere ved åbning af folden og forlæng tilbuddets levetid betinget af synlighed; (c) frigiv først tilbuddet når fladen er synlig. (a) er billigst og ændrer ikke Jarvis' spontane brug; (b)/(c) er klientarbejde.

## Driftsrelateret
Web-bundlen på CT105 (`apps/jarvis-desk/dist-web`) er bygget lokalt med `npm run build:web`; den forrige ligger som `dist-web.bak-20261224` (untracked) til tilbagerulning.

## Tillæg 24/12 20:30–20:55 — præsentationsforankret tilbud, ny måling og klientversion

**Placering (tur 10–14).** Fladen ligger i en `commentary`-runde fulgt af værktøjskald (`no_reply`) og et terminalt slutsvar; i tur 410892 indeholder slutsvaret ikke fladen. Placeringen er altså den runtimen selv giver tekst foran et værktøjskald; den er ikke en nedgradering af et svar. Fladen står i DOM'en uden for en lukket fold (`lastFlInDetails=false`, 780×101 px), men dukker op 6–19 s EFTER tilbuddet, fordi klienten pacer teksten ud.

**Måling.** Tilbud→terminal er cirka 1 s (tur 13: offer 20:50:56, slut 20:50:57; tur 14: offer t=88,9 s, terminal t=89,8 s). Fladen monteres først t=105,7 s, når koordinatoren er lukket (live=false fra t=91,7 s). Serveren ignorerer desuden bevidst en sen positiv kvittering (`_late_positive_ack_for_terminal_run`). Modellen leverer fladen i sidste runde (også med eksplicit instruktion om det modsatte), så «tidlig flade + fortsat arbejde» lader sig ikke fremprovokere ved prompt.

**Klientrettelser (deployet, bundle `index-Hu_7ElYn.js`):** (1) attributionen bevares ved indledende blanktegn (`ackLead`); (2) tilbuddet følger præsentationen: gyldigt mens kørslen er live, 2 s nåde efter terminal (var 2 s fra modtagelse); (3) `status()` skelner `afventer_praesentation | monteret | fejlet | ukendt`, og en aldrig præsenteret/foldet flade melder aldrig `render_failed`. Mutationstestet; 102 Desk-tests grønne, `tsc` rent.

**Åbent (strukturelt):** med paceret præsentation og terminal ~1 s efter release kan en positiv kvittering ikke nå serveren før terminal. Muligheder: (Q) acceptér en sen positiv kvittering inden for ticket-levetiden som `observation=rendered` til næste tur (ændrer en serverinvariant, svækker ikke provenance); (R) lad flader forbigå pacingkøen (UX-ændring); (S) hold terminal til første præsentation (tvinger runtimens adfærd — ikke valgt).

## Klientversion og reproducerbarhed (web)
- Kilde: `main` @ `f988554ec` (inkluderer Jarvis' `feat(agentring)`-commit, bevaret på grenen `jarvis/agentring-f988554ec`); `apps/jarvis-desk/package.json` version `0.6.608`.
- Bundle: `dist-web/assets/index-Hu_7ElYn.js`, sha256 `1fa79023b95cf97abf9216c0…`. Genbygget fra samme commit **i samme checkout-sti** gav identisk filliste og identisk indeks-hash. Bygget i en anden sti (anden worktree + symlinket `node_modules`) giver andre chunk-hashes: buildet er stiafhængigt og skal derfor altid køres i `/media/projects/jarvis-v2/apps/jarvis-desk` (`npm run build:web`).
- Tilbagerulning: `dist-web.bak-20261224` (untracked, bundle før `ackLead`).
- **Electron-Desk er IKKE bygget og IKKE verificeret** med disse rettelser.

## Tillæg 25/12 07:50–08:05 — tre klientfejl og et identitetskrav fundet ved at måle i Bjørns klient

Q (server) er deployet og testet mod rigtig DB. Den første rigtige måling efter deploy afslørede at kæden aldrig har kunnet virke fra en browser:

1. **Attributionen blev tabt ved flet af transportfragmenter** (`tegnBlokke`): rettet (`ec90d88bf`).
2. **Attributionen blev tabt ved commit**: den committede besked erstatter de levende blokke og mister `ackTurn`/`streamIndex`, men beholder serverens `blokId`. Koordinatoren husker nu blok_id→strømindeks, og committede blokke genattribueres (`ea15a633e`).
3. **ROD-ÅRSAG: `this.send(...)` kaldte den globale `fetch` som metode → `TypeError: Illegal invocation`, slugt i `try/catch`.** Ingen kvittering (rendered, interactive_ready, render_failed) er nogensinde nået serveren fra en rigtig browser; tests brugte en mock. Rettet og regressionstestet med en fetch der kaster ved metodekald (`f25fbb3df`, bundle `index-CStSXfFH.js`).
4. **Identitetskrav (ikke ændret):** med fix 3 når klientens POST nu serveren (to POST /chat/render-ack, 204), men serveren afviser dem på `claims`: Bjørns web-token er et LEGACY-bearer (`sub`=Discord-id, `role=owner`, ingen `jti`, ingen `canonical_generation`). ACK-piloten accepterer kun generation-stemplede bearere (`flade_ack_authority`, `flade_late_positive`), så hverken aktiv eller sen kvittering kan registreres for dette token. Et login, der udsteder `canonical_generation` (login-ruten gør det for brugere i `users`-tabellen), er forudsætningen. Kravet er ikke lempet.

Åbent: `interactive_ready` sendes i samme millisekund som `rendered`; serveren kræver `rendered` først — rækkefølgen bør serialiseres i klienten.
