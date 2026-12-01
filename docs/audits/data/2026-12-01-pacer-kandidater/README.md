# Rå resultater — kandidat-forsøget, 1/12-2026

Bag `docs/audits/2026-12-01-pacer-kandidater.md`. Manifesten er autoritativ for kode og tidspunkt.

```bash
cd docs/audits/data/2026-12-01-pacer-kandidater
sha256sum -c SHA256SUMS
gunzip -c kandidater.json.gz > /tmp/kandidater.json && gunzip -c ref2.json.gz > /tmp/ref2.json
node apps/jarvis-desk/src/harness/pacer-isolation/kandidater.rapport.mjs /tmp/kandidater.json /tmp/ref2.json
```
