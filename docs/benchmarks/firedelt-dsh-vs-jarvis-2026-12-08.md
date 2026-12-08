# Firedelt benchmark: Jarvis vs DSH — 8/12-2026

Målt på `retention/g2` @ `bf08520bd`. Fem opgaver, to kørsler pr. arm.
Hypotese: identificér forskellen, ikke gentag den to-armede måling.

## Resultat (normaliseret)

| Arm | n | korrekt | total input | output | værktøjskald | runder | sek |
|---|---|---|---|---|---|---|---|
| A — Jarvis native værktøj | 10 | 9/10 | 4528 | 478 | 3 | 2.8 | 4.4 |
| B — Jarvis PTC (run_code) | 10 | 10/10 | 6346 | 267 | 1.7 | 2.7 | 3.7 |
| C — DSH headless (native) | 10 | 10/10 | 14464 | 136 | 2.1 | 2.3 | 4.5 |
| D — DSH PTC | — | — | — | — | — | — | — |

**Arm D er ikke etableret.** `ptc-runtime` er symlinket ind i `node_modules` og mountet i
profilen (`--dump-config` viser `ptc-runtime`, `workflow-ptc`, `tool-registry-ptc`), men et
`--patch` med `tools.ptc: true` ændrede ikke adfærd: DSH kaldte `read` nativt. `tools:ptc-only`
er en systemPrompt-sektion i `tool-registry-ptc`, ikke en config-flag — den korrekte
aktiveringsvej er ikke fundet.

## Målefælde der blev håndteret

DSH's `usage.inputTokens` er **kun den ikke-cachede del**; total input er
`inputTokens + cacheReadTokens`. Jarvis' `in` er derimod `prompt_tokens` = hit+miss.
Uden normalisering ser DSH ~10× billigere ud end den er. Alle tal ovenfor er total input.

## Hvad forskellen faktisk er

- **Korrekthed:** A 9/10 (én fejl på `4-filtrering`), B 10/10, C 10/10.
- **Input-tokens:** C bruger 14464 mod A's 4528 og B's 6346 — DSH's
  systemprompt + værktøjskatalog er markant større pr. kald.
- **Værktøjskald:** A 3, B 1.7, C 2.1 — PTC-vejen (B) samler
  kaldene i ét program; DSH kalder nativt som A.
- **Latens:** A 4.4s, B 3.7s, C 4.5s. DSH starter en Electron-host
  pr. opgave, hvilket dominerer forskellen.
