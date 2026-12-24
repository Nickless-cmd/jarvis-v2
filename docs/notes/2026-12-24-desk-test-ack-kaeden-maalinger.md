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
