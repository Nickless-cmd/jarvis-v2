# DSH-armen: reproducerbar opsætning

Målt 8/12-2026 på `retention/g2`. Denne fil gør benchmark-armen C (DSH headless)
reproducerbar; uden den lever profilen kun i `/tmp` og forsvinder.

## 1. Kilden (pinnet)

```bash
git -C /home/bs/refs/deepseek-harness rev-parse HEAD
# da0d9842537f4ce472691d53ad9467eaa5a0b0a8
```

## 2. Profilen

```bash
export DSH_HOME=/tmp/dsh-home
node /home/bs/refs/deepseek-harness/apps/desktop-host/lib/cli.js \
  --profile benchmark --from-default-profile headless
```

`--from-default-profile headless` kopierer den medfølgende headless-skabelon til
`$DSH_HOME/profiles/benchmark/` **og forsøger derefter at boote**. Kommandoen
afslutter derfor med `error: a task is required` — det er forventet, og profilen
er oprettet på det tidspunkt. Målt 8/12-2026: de fire filer (`cordis.yml`,
`cordis.patch.yml`, `package.json`, `pnpm-workspace.yaml`) ligger derefter i
mappen. Skabelonen har `dsh-base` + `dsh-headless` som
bundles, og `dsh-base` mount er `llm-deepseek` — derfor virker booten uden en
håndskrevet patch. `cordis.yml` forbliver `[]` med vilje: træet komponeres af
bundle-lagene, ikke af den fil.

## 3. Nøglen

DSH læser `DEEPSEEK_API_KEY` fra launch-miljøet (`apiKeyEnv` i
`packages/llm/llm-deepseek-api-key/src/config.ts`) og sender den som **`x-api-key`**,
ikke `Authorization: Bearer`. Base-URL er `https://api.deepseek.com/anthropic`;
`DEEPSEEK_BASE_URL` er override.

```bash
export DEEPSEEK_API_KEY=$(python3 -c "
import json;print(json.load(open('$HOME/.jarvis-v2/config/runtime.json')).get('deepseek_api_key',''))")
```

Nøglen må aldrig i prompts, logs, kommandohistorik eller git.

## 4. Boot-bevis

```bash
cd /tmp/ptc_bench
node /home/bs/refs/deepseek-harness/apps/desktop-host/lib/cli.js \
  --profile benchmark "Svar kun med ordet OK"
```

Forventet: `OK` på ~2,7 s, plus linjen
`[llm-deepseek-api-key] model listing from https://api.deepseek.com/models loaded 2 model(s)`.
Uden nøglen: `MISSING_CREDENTIAL: llm-deepseek: no API key for provider route "deepseek-official"`.

## 5. Målingen

```bash
/home/bs/miniconda3/envs/ai/bin/python3 /tmp/ptc_bench/bench_dsh_arms.py
```

Telemetrien læses fra DSH's egen session-persistens:

```
$DSH_HOME/sessions/<workspace>/session-*/session.v4.jsonl.zstd
```

Udpak med `zstd -dc`. Filen bærer `usage` pr. `assistant/message` og hvert
`tool/call` + `tool/result`.

## 6. Målefælde — læs før du sammenligner

**DSH's `usage.inputTokens` er kun den ikke-cachede del.** Total input er:

```
inputTokens + cacheReadTokens
```

Jarvis' `in` er derimod `prompt_tokens` = `hit + miss`, altså allerede totalen.
Uden normalisering ser DSH ~10× billigere ud end den er. Alle tal i
`firedelt-dsh-vs-jarvis-2026-12-08.json` er normaliserede.

## 7. Arm D (DSH PTC) — ikke etableret

`ptc-runtime` er symlinket ind (`node_modules/@deepseek-ai/dsh-ptc-runtime-node`)
og mountet i profilen — `--dump-config` viser `ptc-runtime`, `workflow-ptc` og
`tool-registry-ptc`. Men et `--patch` med `tools.ptc: true` ændrede ingen adfærd:
DSH kaldte `read` nativt.

`tools:ptc-only` er en **systemPrompt-sektion** i `packages/core/tool-registry-ptc/src/index.ts`
(mountet via `mountRoot()`), ikke en config-flag. Den korrekte aktiveringsvej er
ikke fundet. Arm D skal derfor ikke rapporteres som målt.
