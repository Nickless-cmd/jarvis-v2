# Scenarie 67 og 71 — resultat (2026-12-17, kandidat ed27bc147b14)

Kommando: `cd apps/jarvis-desk && npx vitest run src/components/rich/NativeRichBlock`
(jsdom + Testing Library + user-event; ingen live-DB, ingen browser).

## Scenarie 67 — «typed action failure updates same originating surface»
1. Række 67. Før: «gemmet blev bekræftet af serveren … En typet FEJLHÅNDTERING der opdaterer den oprindelige flade er ikke målt.»
2. Målt: ny fil `NativeRichBlock.typetFejl.test.tsx`, **12/12 grønne**:
   - valgkort × 7 typede fejlkoder (`component_unavailable`, `empty_action`, `tool_failed`, `invalid_tool_result`, `stale_revision`, `unknown_outcome`, `outcome_unknown`): `role=note` med `beskrivUdfald(kode)` vises INDE i det oprindelige kort (region ud fra titel);
   - kastet undtagelse → typet `tool_failed` på samme kort;
   - to søsterkort: fejlen rammer kun kortet der blev trykket på, og forsvinder ved senere succes;
   - tool-kort: `failed`/retryable viser note + «Prøv igen»; `stale_revision` viser note, ingen «Prøv igen», og næste kald bærer serverens revision (7); «Prøv igen» der lykkes rydder noten og viser resultatet på samme kort.
3. Mangler: ikke målt i rigtig browser mod isoleret API med ægte server-fejl (kun komponent-kontrakten `FladeUdfald`). Serverens egen generering af typede fejl er uden for denne test.
4. Anbefalet status: **Bestået** (UI-kriteriet: typet fejl opdaterer oprindelig flade), med forbehold ovenfor.

## Scenarie 71 — «keyboard/screenreader/focus»
1. Række 71. Før: slider via Tab/piletast; én statsflades region/label/værdi i Chromes a11y-træ; «faktisk screenreader og øvrige kontroller mangler».
2. Målt: ny fil `NativeRichBlock.tilgaengelighed.test.tsx`, **5/5 grønne**:
   - table: region med navn, `columnheader`, Tab-rækkefølge = kolonnerækkefølge, Enter og Space sorterer lokalt (9 før 10), fokus bevares, nul `send`-kald;
   - control: `slider` med navn, min/max, Tab når den, `output` (role status) viser værdien, ingen ekstra tab-stop;
   - form: slider→select(`combobox`)→toggle(`checkbox`) i feltrækkefølge med navne; Space toggler, select ændres, tekst følger lokalt;
   - stats: navngiven region, `dt/dd`-semantik, ingen falske tab-stop.
   Fund: sliderens tilgængelige navn er hele label-indholdet (fx «Timer 8», fordi `<output>` ligger i `<label>`); testen matcher derfor `/^Timer/`. Ikke en fejl, men en screenreader læser værdien i navnet.
3. Mangler: **faktisk screenreader** (NVDA/VoiceOver) er ikke kørt; jsdom beregner ikke Chromes fulde a11y-træ; piletast på range/select er ikke målt i jsdom (målt tidligere i browser for slider); øvrige flader (tabs, tree, chart, timeline, choices, tool) ikke dækket her.
4. Anbefalet status: **fortsat Delvis** (kriteriet nævner screenreader, som ikke er målt — ikke sænket).
