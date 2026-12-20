# Nulmåling · 20 december 2026
Revision: 0973bcc777e61390584cb4ef238dd93793ff372d. Målt før produktændringer.
- 150 pytest bestået: surface_tools, jarvis_ui_guard, flade_negativ_kontrol, flade_adoption (to eksisterende DeprecationWarnings).
- 397 Vitest bestået / 29 filer: NativeRichBlock, ChatFlowPresentation, MessageRow.unified, roundPresentation, foldHukommelse.
- 24 frosne request-cases: 20/24 korrekte deterministiske route-resultater; V01–V04 komposition er prosa på baseline.
- Browser, produktions-MessageRow med tydeligt mærkede offline-data: Chat/Code × 320/768/1280 px. Ingen pageerrors eller dokument-overløb i de seks målinger. Layoutet vægter alle tre flader ens; layout.columns/spans ignoreres.
- 0 modelkald. Håndsatte route-argumenter er IKKE evidens for naturlig modelselektion. Fuld live benchmark og fuld 90-rækkers genaccept er ikke kørt.
- Rå beviser: work/iu2/baseline-{python.txt,frontend.txt,routes.json,browser.json} og seks screenshots; kopieres til leverancearkivet.
