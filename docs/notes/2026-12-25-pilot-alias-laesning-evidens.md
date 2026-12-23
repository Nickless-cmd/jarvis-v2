# Pilot: alias-læsning (`inbox_alias_laesning`) — evidens for BEGGE kørsler (løbende; slutrapport følger ved T+24 t)

Deploy: `713a9ca9c` i `jarvis-api` (8080) og `jarvis-runtime` (8011) 23/12 08:45:36 (begge enheder målt). Flag: kun `inbox_alias_laesning`; `inbox_kanonisk_skrivning` og `inbox_stempl_afsendt` aldrig tændt.
Rådata på CT105: `~/.jarvis-v2/pilot/` (kørsel 1 i `koersel1/`, kørsel 2 i roden: `t0.json`, `T_on.txt`, `vagt_log.jsonl`, `heartbeat.json`).

## Kørsel 1 — 08:46:38 → 09:17:25 (30 min 47 s), AFBRUDT AF MIN EGEN FEJL
| | T0 (08:46) | T+15…T+31 |
|---|---|---|
| Åbne (K+L) | 234 (103+131) | 236 |
| Unikke tvetydige grupper | 1 (0 åbne) | 1 (0 åbne) |
| Negative kontroller | bestået (før og efter tænding) | bestået |
| Visning/gate p95 (A/B) | 58,1/1,6 ms (flag til) vs 63,6/1,1 (fra) | 59,4/1,6 vs 62,0/1,0 |
| `database is locked` pr. 15 min | 0 | 0–1 |
| Telemetri api / runtime | p95 1,2 ms · `ukendt_ejer` 12–13/25 · 0 `resolver_fejl` / p95 0,74 ms · `ukendt_ejer` 0/235 · 0 `resolver_fejl` | uændret |
| Persistente mutationer / `alias_brugt` | 0 / 0 | 0 / 0 |
| Snapshot-diff mod T0 | – | 2 nye rækker, 0 forsvundne, 0 ejer flyttet |
**Afbrydelsen:** `inbox_alias_laesning` blev sat til `null` 09:17:25. Ingen af de otte kriterier var brudt. Årsag (rettet fra min første, forkerte rapport om «ekstern aktør»): min egen testkørsel af den deployede
pilotvagt rev. 1 uden `VAGT_UNDER_TEST`; rev. 1 respekterede kun `VAGT_RUNTIME_JSON`, skrev til den ægte fil, og testen fremkalder med vilje et kriterium-1-brud. Dokumenteret og gentaget på en kopi i
`2026-12-25-sikkerhedsspor-runtime-config-skriveren.md`. Kørsel 1 er bevaret uændret og tæller ikke som del af 24-timersperioden.

## Kørsel 2 — genoptaget 09:32:59 (nyt T0, udløb 24/12 10:02:59)
Baseline før tænding: åbne 236 (K103/L131 + nye), 1 gruppe, rækker K142/L4138, 0 legacy-admission-spor, snapshot 4.333 rækker (`t0.json`), negative kontroller bestået før og efter.
Pilotvagt rev. 2 (cron, hvert 5. min; 36 kontrakttests) · heartbeat · `ok` ved seq 6–8 (09:35–09:45), 0 brud, 0 ukendt, 0 persistente mutationer.
Genoptagelsen afslørede en separat fejl: husets skriver gav `runtime.json` mode 0664 → eget sikkerhedsspor (commit `1c44b4a64`; deployet 23/12 12:22, se nedenfor).

### Deploy midt i kørsel 2 — 23/12 12:22 (Bjørns udtrykkelige godkendelse)
Begge enheder genstartet fra `713a9ca9c` til `e071957ba` (kodeidentitet verificeret i BEGGE). Indhold ud over pilotens kode: vektorindeks-rettelsen `5e32cf568` (`_grow`), runtime-config-skriveren rev. 2 (`1c44b4a64`, `77966d660`; **ikke** en del af den observerede kode før dette punkt), Jarvis' witness_daemon-fix (`e071957ba`, genanvendt fra lokal `4c1655137`) og evidensdokumenter. Ingen inbox-kode ændret. Flag uændrede (kun `inbox_alias_laesning`). Vagten tikkede `ok` kl. 12:20 (seq 39) og 12:25 (seq 40), 0 brud. Observationer før/efter 12:22 skal i slutrapporten læses som to delvinduer; skriveren har ikke været med i T0..T+2h50m.

### Deploy nr. 2 midt i kørsel 2 — 23/12 14:51 (Bjørns udtrykkelige godkendelse)
Begge enheder genstartet fra `e071957ba` til `99fea07c3` (kodeidentitet verificeret i BEGGE, deferred restart ventede 5 s på idle). Indhold siden forrige deploy: nulvektor-tæller og -værn i brain-embeddings (`004e3910f`), hukommelses-/DB-planer (`c3521239a`, kun dokument) og seks commits fra Jarvis om værktøjs-parallelitet (`c1d804690` … `99fea07c3`: `tool_concurrency`, `simple_tool_executor`, `prompt_workflow_contract`). **Ingen inbox-kode ændret** (kontrolleret med diff `e071957ba..99fea07c3`: ingen `inbox*`/`alias*`/identitetsfil). Flag uændrede (kun `inbox_alias_laesning`), `runtime.json` 0600, vagten `ok` ved seq 69 (14:50) og 0 brud. Jarvis' commits lå pushet og checkout'en var ren, så intet lokalt arbejde kunne gå tabt; hans tidligere commit `4c1655137` er bevaret som branch `jarvis/witness-cadence-4c1655137`. Delvinduer: 09:33–12:22, 12:22–14:51, 14:51–. Telemetrivinduerne for begge processer nulstilles ved genstart.

### Deploy nr. 3 midt i kørsel 2 — 23/12 16:14 (IKKE foretaget fra Opus-sessionen)
Begge enheder genstartet 16:14:49 fra `99fea07c3` til `f752beb55` (vagten målte kodeidentitet `f752beb55` på begge porte fra seq 86, kl. 16:15; den forrige skiftede 14:55, seq 70). Hvem der udløste deployet, er ikke afgjort her; commits er `Actor: jarvis` (og én `claude`). Indhold (8 commits, `99fea07c3..f752beb55`): budget-awareness fase 2–6 (`e48a7697d`, `2320ec147`, `cc15fb196`, `f752beb55`), PTC fase 3 (`1ac8cd2e6`, `e64a60175`), trådinventaret fra Opus (`807e50c36`, read-only) og dokumenter. **Ingen inbox-, alias-, identitets-, binding- eller runtime_json-fil er ændret** (diff af filnavne og af tilføjede linjer med `inbox|registrer_kilde|db_inbox|ejer_matcher`: 0 træffere). Flag uændrede, `runtime.json` 0600, vagten `ok` ved seq 100 (17:25), 0 brud.

Delvinduer: 09:33–12:22 (`713a9ca9c`), 12:22–14:51 (`e071957ba`, skriveren tilføjet), 14:51–16:14 (`99fea07c3`), 16:14– (`f752beb55`). Telemetrivinduerne nulstilles ved hver genstart; tabellen med dækningen skal i slutrapporten vise vinduerne hver for sig.

### Observation: persistent mutation på post 851337 (fra seq 63, 14:20)
`background_attention` / `background-oauth-expiry-watch-refresh-token-udloeb`, bruger_id = Discord-id (det id producenterne skriver). Status `drop` → `aaben`, `afgjort_at`/`vist_at` ryddet, beskrivelse `[critical/failed]` → `[high/failed]`. Kun én række findes for kilden (ingen dublet under kanonisk id). Det stemmer med husets regel om at en droppet post genåbnes, når dens kilde registrerer den igen, og vagten tæller den ikke som brud. **Ikke bevist:** at alias-læsningen ikke har været involveret (et opslag på nøjagtigt id ville også have fundet rækken); skal efterprøves mod koden før slutrapporten.
