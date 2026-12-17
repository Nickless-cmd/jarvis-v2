# Scenarie 35 og 53 — resultat (17/12-2026, kandidat ed27bc147b14)

## Scenarie 35 — række 35: «historical replay no duplicate flade»
**Målt:** ny klienttest `apps/jarvis-desk/src/lib/replayIngenDobbelt.test.tsx`, 6/6 grønne.
Kommando: `cd apps/jarvis-desk && npx vitest run src/lib/replayIngenDobbelt.test.tsx src/lib/streamReducer.test.ts` → 64/64 grønne (6 nye + 58 eksisterende).
Testene bruger fixturen `__fixtures__/streamFrames.json` (1 message_start, 1 message_stop) gennem den rigtige `streamReducer`:
- hele run-streamen spillet to gange giver de samme blokke (antal, rækkefølge, id, roundKey, tekst) som én gang;
- replay midt i en kørende tur (reconnect) giver de samme blokke;
- tool_use-id og tekster er unikke efter replay;
- status ender `done`;
- `BlocksRenderer` tegner hver tekst præcis én gang efter replay.
`startet` (vægur) og `blokId` (løbenummer) er udeladt af sammenligningen. De afviger mellem to kørsler, men er stempler og ikke indhold. Antallet af blokke er uændret.
Server-siden (kædetest e9ac586db, `tests/test_terminal_persist_failure.py`: én message_stop, frisk proces) blev IKKE kørt igen. I denne worktree gav pytest `bwrap: Can't chdir …` i to forsøg. Den tidligere måling står uændret.
**Mangler:** replay gennem en rigtig browser/SSE-forbindelse i accept-harnessen (`scripts/run_flade_acceptance.py`). Det er ikke tilføjet. Reducer- og rendererniveau er målt.
**Anbefalet status:** Bestået. Server-kæden er målt tidligere, og klientens replay-vej er målt nu.

## Scenarie 53 — række 53: «historical snapshot distinct from live projection»
**Målt:** intet nyt. Der findes ingen livedata-flade i flade-koden.
- Fladerne (`fladeProgram`, `fladeRevision`, `NativeRichBlock`) er spec-drevne med lokal state via `bind`. Søgning efter abonnement, poll, datakilde og live i `lib/flade*.ts` og `components/rich` fandt ingen livedata-binding.
- Live-data findes kun i jobs (`lib/liveJobs.ts`, snapshot og events med replay-beskyttelse) og i godkendelser (`HistoriskGodkendelse.tsx`). Ingen af dem er en flade.
**Mangler:** en flade med livedata-kilde, før skelnen kan måles. Kriteriet kan ikke måles uden at opfinde et produktkrav.
**Anbefalet status:** fortsat Delvis. Hvis fladen aldrig får livedata, bør Jarvis afgøre, om rækken skal være «Ikke relevant». Det er en kravændring, og jeg har ikke gjort det.
