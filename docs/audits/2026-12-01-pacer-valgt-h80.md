# Valgt oplevelse: H (fastholdt tempo) ved 80 % (1/12-2026)

**Status: frosset reference, ikke en implementering.** Bjørn valgte efter visuel afprøvning i `fart-lab` *fast tempo ved 80 % hastighed* og ønsker den bløde ordanimation bevaret. Intet i produktionen er ændret; Chat Mode er urørt.
Dette dokument fastholder præcis hvad der blev set, så en senere implementering kan måles mod det i stedet for mod en erindring.

## 1. Konfigurationen

Motor: `apps/jarvis-desk/src/harness/pacer-isolation/candidates.mjs` (commit 798bebb5f), kaldt som `advance(holdCfg(0.8), clock, now, target, shown)`.

```js
{ hold: { f: 0.8, sDef: 180, vindue: 4, minData: 0.9, tauUp: 2, tauDown: 8, smax: 350, lMax: 6, min: 30 },
  glideTau: 0.35, catchUp: 'off', retain: false }
```

| parameter | værdi | betydning |
|---|---|---|
| `f` | 0,8 | hastighedsfaktor: tempo = 0,8 × låst kildetempo |
| `sDef` | 180 tegn/s | antaget kildetempo før det er målt (start = 144 tegn/s) |
| `vindue` / `minData` | 4 s / 0,9 s | estimat = gennemsnit *mellem ankomster*; bruges først efter 0,9 s data |
| `tauUp` / `tauDown` | 2 s / 8 s | det låste tempo stiger blødt (maks. 1,5× pr. skridt) og falder langsomt; værdier under 60 % af det låste ignoreres |
| `smax` | 350 tegn/s | loft for kildetempoet |
| `lMax` | 6 s | blødt loft: tempo ≥ ventende / 6 s, så intet hænger mere end ca. 6 s |
| `min` | 30 tegn/s | bundgrænse |
| `glideTau` | 0,35 s | tempoet glider mod målet (1 − e^(−dt/τ)) |
| `catchUp` / `retain` | off / false | ingen aggressiv indhentning, ingen hukommelse mellem synteser |

Tempoet reagerer **ikke** på pakkestørrelser, kun på det målte kildetempo over tid. Ingen kunstige pauser.

## 2. Ordanimationen (uændret)

Samme som main: `MarkdownRenderer` (`streaming`, `hale`, `bevarBlokke`, `blokId`) i `.msg-jarvis-wrap`. Pacerens tempo (`clock.rate`, uden ekstra faktor — H bærer selv de 80 %) skrives som `--pace-fade-ms` / `--pace-delay-ms`
via `fadeMsForRate` / `delayMsForFade` (`lib/paceFade.ts`: fade 70–220 ms, forsinkelse 0,33 × fade, loft 60 ms). Ved ca. 140 tegn/s ligger fade på gulvet (70 ms). Frameløkken er `requestAnimationFrame` med `lastFrame = performance.now()` ved aktivering.

## 3. Frosset bevis

`docs/audits/data/2026-12-01-pacer-valgt/valgt-konfiguration.json` indeholder konfigurationen, SHA-256 af de seks filer der udgør oplevelsen og en kontrolsum af hele vist-tekst-serien (60 Hz, fase 0) for de ti lab-scenarier.

```bash
cd apps/jarvis-desk
node src/harness/pacer-isolation/valgt.mjs --tjek ../../docs/audits/data/2026-12-01-pacer-valgt/valgt-konfiguration.json
```

Exit 1 hvis motoren er ændret. Tjekket opdager *utilsigtet ændring*; det er ikke en accepttest af oplevelsen.

## 4. Kendt egenskab, som Bjørn valgte med

Korte enkelt-pakke-synteser vises hurtigere (ca. 115–144 tegn/s) end med de gulvbaserede varianter, og en syntese på 100 tegn varer derfor under 1,9 s («roligt kontrakt» brudt). I scenariet «Én kort syntese, så slutsvar» er første sekund 144 tegn/s, derefter tomt.
Hypotesen om kildeestimatet i uregelmæssig levering er stadig åben og ikke undersøgt.

## 5. Næste skridt

Afprøvning i den komplette Code Mode-præsentation (rundelinjer, efterladte runder, synteser, fold), se `2026-12-01-pacer-kode-proeve.md`.
