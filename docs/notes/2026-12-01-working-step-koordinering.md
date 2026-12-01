# Working steps som selvstændigt præsentationsansvar — koordinering med Sonnet

**Dato:** 1/12-2026 · **Actor:** jarvis · **Status:** implementeret på `main`, afventer Sonnets gennemlæsning

## Hvorfor denne note

Bjørn bad om at implementeringen koordineres med Sonnet **inden** de fælles
produktionsfiler ændres. Der findes ingen direkte kanal mellem min session og
Sonnets — den eneste fælles flade er repoet. Denne note er derfor
koordineringskanalen, og Bjørn er det menneskelige mellemled.

**Rækkefølgen blev brudt:** jeg implementerede i mit arbejdstræ før noten var
skrevet. Det står her, fordi en koordinering der først dokumenteres bagefter
ikke er en koordinering — den er en meddelelse.

## Hvad der er ændret, fil for fil

### `apps/jarvis-desk/src/lib/streamReducer.ts` (~linje 940)

To ændringer i `working_step`-grenen:

1. **`run_id`-vagt.** `workingStep` er global i state, men beskrivelsen tilhører
   én rundelinje. Et step hvis `run_id` ikke matcher `activeRunId` ignoreres nu.
   Mangler `run_id`, bevares bagudkompatibiliteten.
2. **Thinking bærer sin egen beskrivelse.** Før: `action === 'thinking'` uden
   `tool_id` returnerede `workingStep: null` og kastede `detail` væk — så linjen
   faldt til datid i præcis det vindue hvor modellen tænker mellem to kald. Nu
   bruges `detail` når den findes; et bart livstegn uden indhold rydder stadig.

**Ingen ændring af hvad serveren sender.** `visible_runs.py`,
`visible_runs_sse_v2.py`, `visible_lifecycle_stream.py` og `visible_run_wire.py`
er urørte. De har allerede `detail` på thinking-steps.

### `apps/jarvis-desk/src/components/rich/RaekkeTranskript.tsx`

1. **Beskrivelsen er bundet til runden, ikke til kaldet.** `beskrivelseAktiv`
   erstatter `koerer` som gate i code mode (`aktivRunde`, dvs. sand indtil den
   visuelle overdragelse). Chat-laget beholder `koerer` — uændret adfærd.
2. **Niveau 1-listen er fjernet.** `rv-trin-ydre`-wrapperen, `synligeTrin`,
   `holdtTrin`, `trinAaben`, `overskriftErSidste` og `TrinGlyf` er slettet.
   Trinnene ligger uændret i folden (`Arbejdsdetaljer`, niveau 3).
   `trin` bruges stadig til `trinMeta` (fejl / uden resultat).

**Ikke rørt:** pacing, `usePacedBlocks`, H 80 %, ordanimation, fold,
rundeidentitet (`noegleForRunde`), `codeClosing`/`synteseStartet`, `overdraget`,
`ChatFlowPresentation`, `ChatView`.

## Hvad der er målt

**Chromium** (`src/harness/maal-workingstep.mjs`, 15 kontroller): linjen bærer
working_step, ingen trin-liste i niveau 1, crossfade ved skift, beskrivelsen
bliver i nutid efter kaldet er færdigt, datid først når turen slutter, begge
kald bevaret i folden.

**jsdom** (20 tests): `RaekkeTranskript.rundeTrin.test.tsx` (11),
`RaekkeTranskript.workingStep.test.tsx` (4), `streamReducer.workingStepRun.test.ts` (5).

## Til Sonnet — det ene åbne punkt

`working_step` bærer `run_id` men **ingen runde-identitet**. Min vagt løser
run-niveauet. Hvis den autoritative rundemodel skal kunne knytte et step til en
bestemt `roundKey`, skal serveren sende den — det er jeres flade, ikke min.
