<!-- DSH-gap-analyse. Kilde: pinnet dsh-v0.2.3-alpha.4 (da0d9842537f4ce472691d53ad9467eaa5a0b0a8). Agent: agent-aeb99f6a9bc44137ab9fd76d64d9f4e2 -->

**Summary:** DSH kører en versioneret, typet birpc-forbindelse med et fladt lossless-JSON-format. Jarvis har en håndskrevet JSON-lines-bro med to pipes, som mister eller ændrer værdier og kan hænge til timeout på dårlige frames. Filen `docs/analysis/dsh-runtime-rpc-gap.md` er **ikke skrevet**, fordi plan mode og CLI-grænsen forbyder ændringer. Indholdet står herunder, klar til at gemme.

**Findings**

---

# DSH runtime/RPC vs. Jarvis PTC

Stier: `D/` = `.dsh-ref/ptc-runtime/ptc-runtime-node/src/`. `RT` = `core/services/ptc_runtime.py` og `BR` = `core/services/ptc_bridge.py`, begge fra `retention/g2@64a6b7e18` (findes ikke på `main`).

## 1. Frame-transport

| DSH | Jarvis | Forskel | Kan arves |
|---|---|---|---|
| Én duplex `control`-pipe adskilt fra stdout/stderr (`D/worker.ts:320`). fd-nummeret kan ikke verificeres: `dsh-subprocess/control` er ikke i kopien (`D/process-entry.ts:2`) | To envejs-pipes fra `os.pipe()` (`RT:390-391`), givet videre med `pass_fds` (`RT:403,410`) | **Numrene er ikke garanteret 3/4.** Preluden får de faktiske numre (`RT:146,157,400`). `PROTOCOL_FD_OUT/IN = 3/4` (`BR:58-60`) styrer ikke transporten | Nej, ejes af subprocess-laget |
| birpc over newline-JSON, kald begge veje (`D/rpc.ts:1,33-57`; `D/protocol.ts:46-93`) | Egne rammer: `ready`, `value`, `call`, `reply` (`RT:148-150,123`; `BR:185-189`) | Jarvis har ingen host→barn-metoder. `done` parses (`BR:159-166`), men preluden sender den aldrig | Delvist: metodesættet som model |
| UTF-8, `JSON.stringify`/`parse` fanget før programkode (`D/rpc.ts:6-7,72`) | UTF-8. Barnet bruger globalt `JSON` (`RT:80,123,150`) | Programmet kan overskrive `JSON` i Jarvis | Ja |
| Grænse pr. linje **under** buffering og på udgående kø (`D/rpc.ts:60-66,43`); 128 MiB (`D/config.ts:49`) | 1 MiB tjekkes først, når linjen er komplet (`BR:403-406,148`); svar maks. 8 MiB (`BR:67,191`) | Ubegrænset `buffer` uden newline (`BR:402`) | Ja, princippet |
| Event-drevet læsning (`D/rpc.ts:67-80`) | Barnet poller med `readSync` hver 2 ms (`RT:95-116`); værten bruger selector (`BR:368`) | Polling i barnet | Uafklaret: stream på arvet fd under permission-model er ikke testet |
| Ugyldig trafik fælder kørslen (`D/rpc.ts:79`; `D/worker.ts:399`) | Rammen droppes og noteres (`BR:216-218`) | Droppet `call` får intet svar, så promiset hænger til timeout (fx argumenter over 1 MiB) | Tilpasses |
| Maks. 128 ventende kald og et byte-loft (`D/config.ts:50`; `D/worker.ts:376-381`) | 64 kald i alt, 8 parallelle (`BR:65,73`) | DSH fælder kørslen, Jarvis afviser kaldet (`BR:222-226`) | Byte-loftet: ja |

## 2. Proces-livscyklus

| DSH | Jarvis | Forskel | Kan arves |
|---|---|---|---|
| Spawn: confine, nyt afbrydelsestjek, spawn (`D/worker.ts:302-320`) | `bwrap` + `prlimit` + node, frisk tmpdir, egen session (`RT:239-275,378,404-412`) | Jarvis fejler lukket (`RT:372-374`); DSH kan køre uconfined ved `danger-full-access` (`D/worker.ts:310`) | Nej, behold Jarvis' |
| Handshake: barnet sender `ready(5)` (`D/process.ts:269`; `D/protocol.ts:6`); værten afviser forkert version og dublet og sender først derefter koden (`D/worker.ts:334-342`) | `ready` skrives af preluden (`RT:148`) og tjekkes **efter** kørslen (`RT:330,454`) | Ingen version eller gating; `call` accepteres uden `ready` (`BR:219-233`) | Tilpasses |
| Genbrug af processer pr. owner (`D/execution.ts:94-117`) | Én proces pr. kald (`RT:3-4`) | Bevidst designforskel | Nej uden designændring |
| Timeout/abort: ét `finish`-punkt (`D/worker.ts:127-134,163-189`). Retained: `revoke()` og vent `stopGraceMs` (`:212-229`) | Timeout/afbrydelse: `stop` og straks `SIGKILL` på gruppen (`BR:341-366`) | Jarvis giver ikke programmets `finally` en chance | Nej for per-call: DSH terminerer også (`D/worker.ts:172-175`) |
| `dispose`: afslut aktiv evaluering, derefter `terminate` (`D/worker.ts:233-236`; `D/execution.ts:63-70`) | Intet dispose-API; oprydning i `finally` (`RT:435-446`) | Jarvis har ingen langlivet tilstand | Ikke relevant |
| Rækkefølge: `closed`, abort, luk kanal, vent på start, `terminate()`, vent på exit, dræn, destroy (`D/worker.ts:239-261`; `D/output-stream.ts:38-49`) | `SIGKILL`, annullér ventende futures, 2 s nåde, `wait`, ny `SIGKILL`, luk pipes og fd'er (`BR:361-365,430-460`; `RT:436-446`) | Signalrækkefølgen i `handle.terminate()` kan ikke verificeres (ikke i kopien) | Idempotent terminering findes reelt allerede (`RT:278-282`) |
| Sene bindingresultater afvises (`D/worker.ts:393-395`; `D/process.ts:99-114`) | Efterladte kald tælles og navngives (`BR:435-447`) | Jarvis' rapportering af mulige sideeffekter går videre | Behold Jarvis' |
| `signal` virker i alle kørsler (`D/worker.ts:192-193`) | `er_afbrudt` ignoreres uden bro (`RT:434`) | Hul i bro-løs sti | Ja, princippet |
| `uncaughtException`/`unhandledRejection` bliver struktureret fejl (`D/process.ts:83-97`) | Kun exit-kode og stderr (`RT:449-459`) | Ingen fejltype | Tilpasses |

## 3. Lossless JSON

| DSH | Jarvis | Forskel | Kan arves |
|---|---|---|---|
| Snapshot afviser `NaN`, `Infinity`, `-0` (`D/json-wire.ts:197-199`) | `JSON.stringify` (`RT:123,150`) | `NaN` bliver `null` og `-0` bliver `0`, uden fejl | Ja |
| Afviser `undefined`, funktion, bigint, cyklus, sparse array, fremmed prototype, symbol-nøgler (`D/json-wire.ts:121-127,171,202-225`) | Ingen validering | `Map` bliver `{}`, `undefined`-felter forsvinder | Ja |
| Ugyldige argumenter giver rejection før afsendelse (`D/bootstrap.ts:359-365`) | `__pending.set` og `ref()` sker før `stringify` (`RT:121-124`) | Cyklus eller BigInt efterlader en ventende post, så processen kan hænge til timeout, selv om fejlen fanges (læst, ikke kørt) | Ja |
| Fladt pre-order token-array, iterativ encode/decode (`D/json-wire.ts:262-309,382-455`) | Indlejret JSON; `RecursionError` fanges (`BR:152`) | Dybe værdier fejler i Jarvis | Ja i barnet; Python-port kræves |
| Værten validerer argumenter og resultat (`D/worker.ts:374-375`; `D/bindings.ts:66-68`) | `parse_frame` accepterer `NaN` (`BR:151`) | Forfalsket ramme giver `nan` i gatewayen (bekræftet) | Ja |
| Ugyldigt resultat giver rejection (`D/bindings.ts:66-68`) | `encode_reply` udsender `NaN` (`BR:190`; bekræftet) | `JSON.parse` fejler, linjen ignoreres (`RT:80`), og kaldet hænger | Ja |
| Samme | `set` giver `TypeError`, enlig surrogat giver `UnicodeEncodeError` (`BR:190`; bekræftet) | `execute` fanger kun `OSError` (`RT:381`), så kontrakten "kaster ikke" (`RT:347`) brydes. `raw` sendes uvalideret (`core/services/ptc_dispatch.py:296`) | Ja |
| JS-vært: tal er allerede JS-numbers | Python-int over 2^53 sendes uændret (bekræftet) | JS runder stille; `json-wire.ts` løser det **ikke** på tværs af Python/JS | Python-encoder skal selv afvise |

## 4. Arv

| DSH | Jarvis | Forskel | Kan arves |
|---|---|---|---|
| `json-wire.ts`: kun en type-import (`D/json-wire.ts:6`) | Node med type-stripping (`RT:271`) | Kan lægges i `/sandbox`; ikke afprøvet | Direkte (barnesiden) |
| `protocol.ts`: version og resultatvalidering (`:6,102-116`) | Python-vært | Skal genskrives | Tilpasses |
| `rpc.ts`: kræver `birpc` 4.2.0 | Ingen npm i sandkassen (`RT:246-252`) | Bundling i barnet og birpc-klon i Python | Nej, kun grænserne |
| `process.ts`: evaluators, bootstrap, `AsyncLocalStorage` (`:1-14`) | Lille prelude (`RT:135-160`) | Stor afhængighedsflade | Nej som kode |
| `worker.ts`/`execution.ts`: cordis, sandbox- og subprocess-services (`D/worker.ts:6-10`) | `subprocess.Popen` | Andet sprog og andre services | Nej |

**Direkte arvbart**
- `json-wire.ts` i barnet. Det kræver samtidig en Python-modpart.

**Kræver tilpasning**
- Python-encoder/decoder til token-formatet med afvisning af ikke-endelige tal, `-0`, heltal over 2^53 og ikke-JSON-typer.
- Versioneret `ready`, der gates før kald accepteres.
- Linjegrænse under buffering og byte-loft for ventende kald.
- Fejlsvar eller fældet kørsel i stedet for tavst droppede `call`-rammer.
- Bevidst valg om argumentløse kald: DSH's snapshot afviser `undefined`, Jarvis sender `{}` (`RT:124`).

**Kan ikke arves**
- `worker.ts`, `execution.ts`, `process.ts` og `rpc.ts` som kode.
- Persistent/REPL-tilstand uden ændring af én-proces-pr.-kald.

---

**Recommendation**
1. Ret de konkrete fejl først; de kræver ikke DSH-kode:
   - `encode_reply` skal fange serialiseringsfejl og bruge `allow_nan=False`.
   - `__call` skal serialisere, før posten lægges i `__pending`.
   - Afviste `call`-rammer med gyldigt id skal have et fejlsvar.
   - `buffer` skal have et loft.
2. Fjern `_bridged_pump` (`RT:470-489`). Jeg fandt ingen kaldere, og dens kald af `run_bridge` passer ikke til signaturen (`BR:267-277`).
3. Tag derefter `json-wire.ts` sammen med Python-modparten.
4. Tjek `main`: `git status` ved start viste uløste konflikter (`UU`) i `DEVLOG.md` og `STATUS.md`.

**Confidence:** Høj for kildehenvisningerne. De punkter, der er mærket "bekræftet", er prøvet i hukommelsen mod `encode_reply` og `parse_frame`. Hængene og exception-propagationen er udledt af koden; hele sandkassen er ikke kørt, og testene er ikke kørt.

**Blockers**
- Rapportfilen er ikke skrevet (read-only). Gem afsnittet mellem de to vandrette streger som `docs/analysis/dsh-runtime-rpc-gap.md`.
- `dsh-subprocess` mangler i `.dsh-ref`, så DSH's fd-nummer og signalrækkefølge er ukendte.
- Jeg så ingen licensfil øverst i `.dsh-ref`. Afklar licensen, før `json-wire.ts` kopieres.

DÆKNING: 1,2,3,4 (undtagen DSH's fd-nummer i 1 og signalrækkefølge i 2; filleverancen mangler)