# Overdragelse-måling — fem tidspunkter pr. runde mod dens syntese (1/12-2026)

Jarvis' uafhængige verifikation af Sonnets autoritative rundemodel (`claude/maaleharness-kontinuitet`),
read-only mod hans branch. Ingen ændring, intet merge/cherry-pick/rebase.

## Formål

Besvare spørgsmålet: **forlader den aktive rundelinje ved syntesens første MODTAGNE tegn
eller ved dens første FAKTISK SYNLIGE tegn** — og verificere at rundemodellen ikke mister
kendskab til thinking/tool_use/round_complete, fordi de endnu ikke er frigivet af paceren.

## Metode

1. Worktree af Sonnets branch (HEAD `99b34006c`), hans egen harness `rundeliv.kor.mjs`
   (rigtige v2-SSE-events → `streamReducer` → `liveBlokke` → `MessageRow presentation="code"`).
2. `kontinuitet.tsx` udvidet med to målefelter (IKKE produktionskode):
   - `ikonO` / `urO` — rundens `.rv-arbejdsikon` / `.rv-rundeur` egen opacity (den FAKTISKE
     afvikling, ikke hele linjens opacity).
   - `foersteOrdO` — syntesens første `.streaming-word-tail` egen opacity (ordanimationen).
3. To nye scripts: `aktiv-foer-syntese` (runden aktiv og synlig 1,5 s FØR syntesen ankommer)
   og `efterslaeb-aktiv` (en stor syntese bygger efterslæb, derpå kører runden, og syntesen
   ankommer mens paceren er bagud).
4. `overdragelse.analyse.mjs` uddrager de fem tidspunkter pr. runde.

## Definitioner

- **modtaget tegn** — loggens `S{n}:foerste-delta` (serveren leverer syntesens første delta).
- **pacede tegn** — første frame hvor syntese-noden har `len > 0` (pacerens cursor har frigivet ≥1 tegn).
- **synligt tegn** — første frame hvor syntesens FØRSTE ord har egen opacity > 0,05 (ordanimationen maler det).
- **afvikling start** — første frame hvor rundens ikon/ur falder under 0,9 (faden begynder).
- **afvikling slut** — første frame hvor ikon/ur er under 0,05 (faden er færdig).

Præcision: DOM samples pr. requestAnimationFrame (~16,7 ms); loggen er `performance.now()` i reduceren.

## Målte resultater (ms fra tur-start)

### `aktiv-foer-syntese / code` (runden aktiv og synlig før syntesen)
R0: modtaget 2101 · paced 2156 · **synligt 2171** · afvikling START **2156** (Δ synligt **-15 ms**) · SLUT 2388 (232 ms)

### `aktiv-foer-syntese / h80` (samme, H 80 %-uret)
R0: synligt 2162 · afvikling START **2162** (Δ synligt **0 ms**) · SLUT 2396

### `efterslaeb-aktiv / code` (efterslæb mens runden er aktiv)
S1: modtaget 3111 · paced 3156 · **synligt 3172** · R0 afvikling START **3172** (Δ synligt **0 ms**) · SLUT 3406 (234 ms)

### `mekanisk-foer-visuel / code` (runde afsluttes bag fronten)
Runderne fødes som `settling`/`settled` — de har aldrig en aktiv fase at fade fra.
**Tilsigtet adfærd**: en runde der afsluttes bag den visuelle front, fremkommer som afsluttet.

## Konklusion (korrigeret)

**`runtimeBlokke={paced}` mister IKKE runtime-information.** `usePacedBlocks` mapper over
`blocks` og returnerer alle ikke-tekstblokke (thinking/tool_use/round_complete) uændret —
kun tekstens længde truncates. GPT's korrektion holder; Jarvis' tidligere hovedkonklusion
var forkert og er korrigeret i DEVLOG.md/STATUS.md.

**Overdragelsen sker ved det faktisk synlige tegn** (Δ = -15 til 0 ms i de målte scenarier),
ikke ved modtagelse. Afviklingen (ikon/ur-faden) følger syntesens visuelle begyndelse.
