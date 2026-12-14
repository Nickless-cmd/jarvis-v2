# Visuel prøve af acceptkandidaten (1/12-2026)

**Kandidat:** tag `accept-kandidat-rundeidentitet` = `c17f02ecf` på `claude/maaleharness-kontinuitet` (frosset; branchen og tagget er uændrede). Denne gren (`claude/visuel-proeve`) ligger OVEN PÅ kandidaten og tilføjer kun prøvesiden og tre prøve-scenarier i harnessen (`visuel-proeve.*`, `scenarier.mjs`, læsbar tekst og mellem-working-steps i `kontinuitet.tsx`). Ingen klientfil i `src/lib`/`src/components` er ændret.

**Isoleret testvej:** en separat vite-server på port 5400 (loopback), ingen backend, ingen produktionsbuild, ingen delt tilstand. Den kører den rigtige Code Mode-præsentation (SSE-events → reducer → `MessageRow presentation="code"`, rundelinjer, synteser, fold, ordanimation) med serverens nye `round_key`/`round_start`.

```bash
cd apps/jarvis-desk
npx vite --config vite.proeve.config.ts --port 5400 --strictPort --host 127.0.0.1
# åbn http://127.0.0.1:5400/src/harness/visuel-proeve.html
```

Vælg scenarie og pacer øverst og tryk «Afspil» (siden genindlæses for frisk tilstand): **H 80 % (kandidat)**, **Main Code-standard** og **Chat Mode-hook** som referencer. Scenarier: kort tur (3 runder), **lang agentisk tur** (9 runder med tænkning før/mellem kald, korte og 5 s lange kald med skiftende working steps, mellemsynteser, slutsvar og fold) og efterslæb (serveren langt foran visningen).
Hvad prøven viser og ikke viser: tekst og kald er syntetiske (læsbar dansk, generiske `bash`-kald); tempoet er H 80 %/Main-hookens, ikke en rigtig models; der er ingen netværkslatens.
Målingerne og integrationscommit står uændret som reference: `docs/audits/2026-12-01-runde-implementering.md` §10 og `docs/audits/data/`.
