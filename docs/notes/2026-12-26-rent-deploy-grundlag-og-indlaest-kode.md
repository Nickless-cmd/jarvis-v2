# Rent deploy-grundlag og hvad der faktisk er indlæst (26/12-2026)

Ingen deploy, flagændring eller oprydning er udført. Alt nedenfor er læsning på CT105 samt forberedelse.

## 1. Hvad kører, og hvor sikkert kan det rekonstrueres?

| spørgsmål | svar | grundlag |
|---|---|---|
| Hvilket SHA er `HEAD` på CT105? | `f2877602a` siden 25/12 15:34:06 | reflog |
| Er server-koden i arbejdstræet lig `HEAD`? | ja | `git diff --quiet HEAD -- core apps/api scripts workspace` er sand |
| Er nogen kodefil nyere end processernes start? | nej | mtime-sammenligning mod api-start |
| Hvornår startede processerne? | api 26/12 07:21:01; runtime 26/12 06:41:52 og igen 08:14:55 | systemd |
| Matcher UI-bundlen? | bundlen `index-CEQ4z31m.js` (bygget 25/12 15:36) er den der serveres; Jarvis' CSS-WIP er **ikke** i den | grep i bygget CSS: 0 |
| Jarvis' WIP | kun klient-/dokumentfiler, ingen server-kode | `status.txt`/`tracked.stat` i backup |

**Konklusion:** begge processers server-kode er `f2877602a`. Sikkerheden er høj, men bygger på at træet ikke har ændret sig mellem
processtart og min måling; jeg kan ikke læse de *indlæste* moduler ud af en kørende proces.

**Resterende ukendt (markeret):**

1. **Hvem startede tjenesterne om** 26/12 06:41, 07:21 og 08:14? Ikke fundet. Det ændrer ikke koden, men ændrer hvornår en evt. mellemliggende
   ændring kunne være indlæst. Træet viser ingen sådan ændring.
2. **Python-afhængigheder og runtime-konfiguration** er ikke sammenholdt med et frosset sæt (ingen lockfile-sammenligning).
3. **Frontend-bundlen** er identificeret på filnavn og tidspunkt, ikke ved bygge-hash mod en kendt kilde.

## 2. Jarvis' WIP

Ikke-destruktiv kopi taget (`~/.jarvis-v2/backups/wip-2026-12-26/`: HEAD, status, `tracked.patch`, `tracked.stat`, untracked-arkiv,
filer, `SHA256SUMS`). Arbejdstræet er urørt.

**Koordinering med Jarvis er ikke gennemført:** mit MCP-princip mangler `message.propose` (`nexus_inbox_post`) og `nexus.central.message`
(`central_message`). Jeg har ikke omgået det. Bjørn skal enten give kapabiliteten eller formidle: *«bevar WIP, commit eller stash den selv
inden deploy, og rør ikke `core/`/`apps/api/` før deployet er kørt.»*

Hvorfor det blokerer: `deploy_efter_commit.sh` afbryder med rc=2 på snavset checkout.

## 3. Deploy-grundlag (forberedt, ikke kørt)

* **Fra:** `f2877602a` (indlæst). **Til:** `origin/main` = `8712d53eb`, 26 commits foran. Diff, regressioner og fuld suite står i
  `2026-12-26-foer-deploy-diff-gennemgang.md`.
* **Kendt rollback:** `f2877602a`, og den eneste skemaændring (`flade_late_tickets.failure_context`, nullable) kan ignoreres af ældre kode.
  Procedure: ren checkout på `f2877602a`, genstart via `scripts/deploy_efter_commit.sh`/`deferred_restart.py` (aldrig direkte genstart under en levende tur).
* **Skemaverifikation før deploy (skal køres på CT105, kun der virker gaten):** schema-drift-gaten (`--only-host Jarvis`), og
  efter første brug `PRAGMA table_info(flade_late_tickets)` skal vise `failure_context`.
* **Efterkontrol efter deploy:**
  1. begge units på samme SHA (`git rev-parse HEAD` + `systemctl show -p ActiveEnterTimestamp`), inkl. `jarvis-api` **og** `jarvis-runtime`;
  2. `deploy-historik.log` SLUT rc=0;
  3. vagt-ticks (ordinære) uden brud; pilotflag uændrede;
  4. `/chat/render-ack`: 204/425-fordeling i loggen (`udfald niveau=`), ingen 5xx;
  5. kolonnen `failure_context` findes; ingen rækker med `failure_context` og `terminal=0` ældre end 120 s;
  6. `flade_render_feedback_v1` er stadig OFF (aktivering kræver separat mandat).
* **Uflagede adfærdsændringer** (gælder så snart koden er deployet, uanset flag): se §3 i diff-gennemgangen; flade-evidens skrives nu uanset
  `flade_render_feedback_v1`, kun *læsningen* er flagget.

## 4. `gut_baseline`-fejlene

**Ikke reproduceret, årsag ikke fundet.** `tests/test_gut_baseline.py` består 24/24 alene og i en seriel kørsel af alle 1.376 filer der sorterer
før og inklusive den (16.218 bestået, 141 fejlet andre steder, 16 errors; ingen `gut_baseline`-fejl). De fem fejl er derfor kun set i shard-kørslen
(173 filer, anden sammensætning/rækkefølge). Testen patcher `core.runtime.db.connect` med `raising=False`, og `gut_engine._observed_baseline`
importerer `connect` lokalt ved kald, så en tidligere fil der erstatter modulet `core.runtime.db` eller efterlader en patchet `connect`/cache
kunne forklare det, men det er en hypotese, ikke målt. Næste skridt (ikke gjort): kør den præcise shard-liste med `-p no:randomly` og bisect.
