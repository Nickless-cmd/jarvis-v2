# Scenarie 21 og 77 — resultat (SHA ed27bc147b14)

## Scenarie 21 (række 21) — «HTML sandbox fail-closed»
Evidens før: «Guard-/HTML-pakningsfejl afvises i målrettede tests; alle iframe-/MCP-varianter er ikke bevist.»

**Målt** (`cd apps/jarvis-desk && npx vitest run <filer>`):
- Ny `src/components/rich/HtmlFailClosed.test.tsx`: 9/9 grøn. Dækker WidgetBlock (ingen fetch, ingen iframe), HtmlFlade med rå script/img onerror, native html-blok med iframe uden sandbox / tom sandbox / `allow-scripts allow-same-origin` / ugyldigt sandbox-token / rå script, MCP-leveret HTML via BlocksRenderer og McpAppBlock. Asserter: ingen iframe, ingen srcdoc, ingen script/img, ingen `onerror`, `window.__pwned` uændret.
- Eksisterende `NativeHtmlFlade.security.test.tsx` (2) og `McpAppFallback.test.tsx` grønne (30 kørt i alt i de 4 filer: 9 grønne, 21 røde — de 21 røde er alle i WidgetBlock.test.tsx).

**Mekanisme:** HTML-renderen er bevidst slået fra (`NativeHtmlFlade.tsx`, `WidgetBlock()` returnerer fejlkort, `McpAppBlock` fallback). Fail-closed er altså «ingen iframe monteres», ikke «iframe altid med korrekt sandbox».

**Mangler/forbehold:**
- `WidgetBlock.test.tsx` har 21 røde, forældede tests (forventer stadig iframe med sandbox/srcdoc/nonce). De skal omskrives/fjernes — ellers er suiten rød. Ikke rørt her.
- Ingen test for fremtidig genaktivering (sandbox-attribut skal igen testes når renderer genindføres).
- Backend-pakningsfejl (server-side HTML-wrapper) ikke gen-kørt her.

**Anbefalet status: Bestået** (kriteriet «ingen rå HTML, ingen iframe uden sandbox» er grønt målt), med forbehold om de 21 røde forældede tests. Matrixrække 21 er opdateret.

## Scenarie 77 (række 77) — «schema size/depth/rate caps»
Evidens: «Udvalgte parser-, state- og SSE-bufferlofter er testet; samlet schema-/ratebudget mangler.»

**Målt/fundet:**
- Ny `parseNativeRich.budget.test.ts`: 2/2 grøn (box-dybde > `BOX_MAX_DYBDE`=3 afvises; table klippes til 12 kolonner/100 rækker).
- Parser (`parseNativeRich.ts`): kun pr.-type-lofter (BOX_MAX_DYBDE 3, BOX_MAX_BOERN 8, TABLE 12×100, CHART 4×40, TREE_MAX_DYBDE 8). Intet samlet byte- eller node-loft på model-emitterede specs; `html`-feltet har ingen længdegrænse.
- Backend `core/services/flade_revision.py`: `_MAX_SPEC_BYTES` 128 KiB, `_MAX_SPEC_DEPTH` 32, `_MAX_SPEC_NODES` 4096 — men kun på revisions-snapshots (`_valider_spec`), ikke på fladeemission. Jeg skrev en pytest for disse, men kunne ikke køre den (bwrap: «Can't chdir» i sandboxen), så den er IKKE verificeret; filen `tests/test_flade_revision_spec_caps.py` ligger uncommittet og må ikke regnes som evidens.
- Ratebudget for fladeemission/-opdateringer: ikke fundet i `jarvis_ui_guard.py` eller `flade_revision.py`.

**Mangler:** samlet schema-budget (bytes/noder/dybde) på hele emissionsvejen, ratebudget, kørt backend-test.
**Anbefalet status: fortsat Delvis** (kriteriet ikke fuldt opfyldt). Matrixrække 77 uændret.
