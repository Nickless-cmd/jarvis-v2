# Rå måledata — kontinuitets-harness, 1/12-2026

De oprindelige, urørte JSON-optagelser bag `docs/audits/2026-12-01-code-kontinuitet-baseline.md`,
gzippet deterministisk (mtime 0). **Manifesten er autoritativ for metadata**: de fleste filer blev
optaget, før runneren skrev `meta` ind i filen.

| rolle | filer | hvad |
|---|---|---|
| `baseline` | `kort-*`, `lang-*` | `origin/main` @ `9cc8ff163`, klient 0.6.466 |
| `smoke` | `ny-roeg` | røgtest efter omdøbning; eneste fil med indlejret `meta` |
| `reference-forældet-branch` | `branch-*` | `codex/code-pacing-soft` @ `5ec32ece8`, 47 commits bag main. **Ikke baseline.** Kun til genskabelse af videoerne. |
| `smoke-forældet-branch` | `branch-roeg-code` | første røgtest, sampler v0 (overlap kan være falske positive) |

`branch-*-h420` har `hist=0`: scrollTop var 0, hvor Chromiums scroll-anker er inaktivt, så scroll
er **ikke** gyldigt målt i dem.

## Verificér

```bash
cd docs/audits/data/2026-12-01-kontinuitet
sha256sum -c SHA256SUMS                      # de komprimerede filer
gunzip -c kort-chat.json.gz | sha256sum      # skal give sha256Raa (efter «sha256:») for kort-chat i MANIFEST.json
```

## Analysér

```bash
gunzip -c kort-chat.json.gz > /tmp/kort-chat.json
node apps/jarvis-desk/src/harness/kontinuitet.analyse.mjs /tmp/kort-chat.json
node apps/jarvis-desk/src/harness/kontinuitet.rytme.mjs   /tmp/kort-chat.json
```
