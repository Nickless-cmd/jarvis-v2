# Unified Inbox — alias-læsning: status, utilgængelige K-rækker, latensbruddet og to særskilt godkendte trin (25/12-2026)

Status: **måling + plan. Intet er ændret i produktion.** Målt skrivebeskyttet på CT105 25/12 ca. 20:00.

## 1. Aktuel tilstand
* `runtime.json`: `inbox_alias_laesning = null`, `inbox_kanonisk_skrivning = null`, `inbox_stempl_afsendt = null`. Alle tre er FRA.
* Alias-læsning blev slukket af **vagt rev3.3 24/12 kl. 21:30:01** (`BRUD.json`, kriterium 3, `handling.slukket = true`, kun nøglen `inbox_alias_laesning` ændret). Siden: `SLUKKET_VED_BRUD`; vagten kører videre hvert 5. minut.
* FORLAENG-filen (til 27/12 10:02) er derfor uden virkning — der er intet flag at forlænge.
* Rev4 er IKKE installeret (`vagt.py` sha `f3c5e792…`, `vagt_rev4.py` sha `5b6e2c6d…`); 23/23 tests grønne mod aktuel kode (kørt med `VAGT_UNDER_TEST`).

## 2. De utilgængelige K-rækker (flag FRA)
`inbox_items`: 4.278 rækker under L (ejerens eksterne id; 201 åbne), **292 under K** (`cec46ec0…`; **196 åbne**, 84 `done`, 7 `afsluttet_af_kilde`, 4 `udloebet`, 1 `drop`), 44 under `bjorn`, øvrige små.
* 279 af de 292 K-rækker er `vaekning`-rækker (producenterne skriver allerede K); fordelt 21/12 (112), 22/12 (25), 23/12 (25), 24/12 (112), 25/12 (17).
* Uden alias-læsning ser en L-nøglet kalder **ingen** af de 196 åbne K-rækker (målt 0/10 i skrivepilotens slutrapport). Det er baseline-tilstanden fra før pilotens start — ikke en ny skade — men den bliver ved med at vokse så længe producenter skriver K (ca. 17–112 pr. dag).

## 3. Årsagen til latensbruddet (kriterium 3)
Kriteriet bryder når `til − fra > 25 ms` i visning- ELLER gate-p95. Ved 21:30 var `fra` 320,2 ms og `til` 361,1 ms (Δ = +40,9) og gate 123,7 / 127,5 ms.
* **Begge arme** var 3–100× over deres normale niveau (visning ≈ 60–100 ms, gate ≈ 1,5 ms kl. 19:30–21:15). Flaget (`al.aktiv`) er den eneste forskel mellem armene; en forskel på det niveau kan ikke komme fra flaget alene.
* Over alle 59 A/B-slots: i **rolige** slots (`fra` < 150 ms, n = 23) er Δ median **+6,4 ms** (min −21,9, max +27,6). I **urolige** slots (`fra` ≥ 150 ms, 36 slots) svinger Δ fra −742,9 til +79,5 uden fortegn — målestøjen er større end tærsklen på 25 ms.
* Vagten er derfor ikke «lavet rigtigt»: en absolut margin på 25 ms og én enkelt måling pr. slot kan ikke skelne flag-effekt fra værtsstøj. Værten var travl: journalen viser en lang agentisk tur (≥ 4 runder med værktøjskald) fra 21:24, og samplerens anon-hukommelse var ca. 4,0 GiB (runtime) og 5,6 GiB (api) uden afvigelse kl. 21:30. Selve årsagen til netop dette slots støj er IKKE entydigt påvist — kun at den ramte begge arme.
* Konklusion: bruddet var **støj-udløst, ikke flag-forårsaget**. Den reelle flag-omkostning i rolige slots er ca. +6 ms p95 pr. visning.

## 4. To særskilt godkendte trin (ingen af dem er udført)
### Trin A — installér rev4 (kræver Bjørns godkendelse)
1. Backup: `cp vagt.py vagt.py.rev3_3.bak` (sha `f3c5e792…`).
2. `cp vagt_rev4.py vagt.py` (sha `5b6e2c6d…`); cron-linjen er uændret.
3. Verificér første tick: `heartbeat.json` (status, `udloeber`), `vagt_log.jsonl`.
4. **Rollback:** `cp vagt.py.rev3_3.bak vagt.py`. Ingen tilstandsmigrering (kun nye felter i `vagt_state.json`).
5. Virkning alene: ingen — flaget er FRA. Rev4 virker først når Trin B tænder flaget.
6. **Anbefalet ændring FØR trin B (rev4.1, ikke bygget):** kriterium 3 skal kræve brud i ≥ 2 sammenhængende A/B-slots OG et Δ der overstiger målestøjen (fx > 3× medianabsolut afvigelse over de seneste slots), og skal interleave arme (ABAB…) i stedet for fra→til. Uden det slukker næste støjtop pilotens læsning igen.

### Trin B — tænd alias-læsning igen (særskilt mandat, efter A)
Forudsætninger: Trin A installeret og verificeret; `inbox_kanonisk_skrivning` FRA og forbliver FRA; værtens last ikke i en støjtop (A/B-baseline `fra` < 150 ms i to slots); en gyldig, root-ejet `ROLLBACK_GODKENDT.json` er IKKE nødvendig (der er ingen skrivepilot); rollback-plan: sæt `inbox_alias_laesning` til `null` via `write_runtime_merged` (samme vej som vagten).
Målinger før/efter: åbne L/K, negative kontroller, visning/gate p95 (interleavet), `resolver_fejl`. Stopkriterier = vagtens otte, uændret for sikkerhed (1, 5).
Observation: ≥ 24 timer med vagt rev4; ingen migrering, ingen skrivning af K fra klienter.
