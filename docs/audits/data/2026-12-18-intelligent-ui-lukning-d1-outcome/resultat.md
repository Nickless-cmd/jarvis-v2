# Lukning D1 — række 01, 03, 04, 06, 07, 12 (Intelligent UI vNext)

Base aff26138c. Intet committet. Måling 18/12-2026.

## Produktionsændringer
- `core/services/tool_presentation_registry.py`: `Descriptor.kind/strict` (:49), `schema_hash` (:52), `project_routine_change` (:118), `ROUTINE_CHANGE` (:137), item-afvisning i `project` (:155–180), `is_trivial` (:182).
- `core/services/registered_tool_cards.py`: trivial-undertrykkelse (:73), `schema` i kort + MAC (:51, :78), verifikation af `schema` (:105–111).
- `core/services/routine_change_card.py` (ny): producent `build_result`/`present_routine_change` (read-back → verified/partial, draft → pending).
- Testjusteringer: `tests/test_intelligent_ui_lukning_b1.py` (xfail for 06 fjernet), `tests/test_tool_presentation_contract.py`, `tests/test_tool_client_projection.py:108` (kort med `schema`).

## Domme
| Række | Dom | Evidens |
|---|---|---|
| 01 | **Delvis** | Descriptor + producent + kort→historik virker: `ROUTINE_CHANGE` registry:137, `routine_change_card.py`; test `tests/test_intelligent_ui_lukning_d1_outcome.py:82` (kort via `remember_native`→`lookup_native`→`project_historical_session`→`seal_delivery`, ingen instruktion/trigger-felter lækker), :100 (fejl → intet kort). **Mangler:** intet model-værktøj eller kaldested kalder `present_routine_change`; routine create/edit sker kun i `apps/api/jarvis_api/routes/routines.py:152,282` uden chat-eksekveringsscope, så kortet udløses ikke i en rigtig chat-tur. Kræver et besluttet native routine-skrive-værktøj (ud over de seks rækker). |
| 03 | **Bestået** | `classify_outcome` bundet til producent og kort: tests :115 (pending/partial/ok-tekst på kort og i historik), :130 (failed/fritekst/dict/error → intet kort), :137 (draft→pending; read-back-afvigelse→partial). Gælder for producenten `routine_change`; ingen anden producent sætter pending/partial. |
| 04 | **Bestået** | `verified` kun ved read-back (`routine_change_card.py` `build_result`) og kun for boolsk True: tests :151 (verified-tekst «bekræftet ved aflæsning» ≠ «kun rapporteret af værktøjet»), :172 (str/int/None → reported). Samme begrænsning som 01: gælder via producenten, ikke fra en live chat-tur. |
| 06 | **Bestået** | `is_trivial` registry:182 + kald registered_tool_cards.py:73. Tests :181 (tom `list_my_routines`/`list_side_tasks` → intet kort, ikke i `_pending`; ikke-tom → kort), :193 (det rigtige værktøj `list_routines` med ingen rutiner → ingen kort). b1-xfail fjernet (`test_intelligent_ui_lukning_b1.py`). |
| 07 | **Bestået** | Kataloghash `schema_hash` registry:52, indlejret i kort og MAC (registered_tool_cards.py:51,78) og krævet i `verify_card` (:105–111). Tests :212 (kontraktændring uden versionsbump → gammelt kort vises ikke i historik, tekstsvar består), :230 (forfalsket/manglende `schema` afvist). Gamle kort uden `schema` afvises (bevidst degradering). Eksisterende version-test i b1 består. |
| 12 | **Delvis** | Afvisning i produktionsvejen: `project` registry:155–180 afviser element/resultat med uklassificeret felt (`strict=True`: routines, routine_change). Tests :242 (element med `instruction` afvist, øvrige vist), :254 (alle uklassificerede / ekstra felt på outcome → intet kort). **Mangler:** `list_side_tasks` leverer rå kilderækker med mange felter, så den står `strict=False` (registry:132): uklassificerede felter strippes fra visningen men afvises ikke; test :254 dokumenterer det. Streng afvisning kræver at side-task-producenten først projicerer til en klassificeret række. Modelsiden (`test_classified_source_model_gate.py`) er uændret og grøn. |

## Tests kørt (målrettet)
- `tests/test_intelligent_ui_lukning_d1_outcome.py` 21 passed.
- Sammen med `test_registered_tool_cards.py`, `test_tool_client_projection.py`, `test_tool_presentation_contract.py`, `test_tool_presentation_registry.py`, `test_intelligent_ui_lukning_b1/b2.py`, `test_classified_source_model_gate.py`: kun fejl var 6 i `tests/test_visible_delivery_runtime.py` (`test_registered_card_real_chat_stream_and_history[*]`, `test_direct_http_surface_and_private_offer[*-True]`). **Samme 6 fejler identisk på base aff26138c** (verificeret ved midlertidigt at gendanne de to produktionsfiler) — ikke forårsaget af D1, men også ikke løst; den end-to-end SSE-vej er derfor ikke bevist grøn her.
