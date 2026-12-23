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
Genoptagelsen afslørede en separat fejl: husets skriver gav `runtime.json` mode 0664 → eget sikkerhedsspor (commit `1c44b4a64`, ikke deployet).
