# Rå resultater — pacer-isolering, 1/12-2026

Bag `docs/audits/2026-12-01-pacer-isolation.md`. Hver fil er en JSON med leveringsplaner og
tidsserier (`shown` pr. frame/tick) eller færdige metrikker; manifesten er autoritativ for kode og tidspunkt.

```bash
cd docs/audits/data/2026-12-01-pacer-isolation
sha256sum -c SHA256SUMS
gunzip -c ref.json.gz > /tmp/ref.json && gunzip -c soft.json.gz > /tmp/soft.json
node apps/jarvis-desk/src/harness/pacer-isolation/rapport.mjs /tmp/soft.json /tmp/ref.json
```
