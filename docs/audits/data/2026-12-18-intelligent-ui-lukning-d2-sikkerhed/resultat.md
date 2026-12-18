# Lukning D2 — sikkerhedsguards og grænser (08, 09, 38, 39, 77)

Base aff26138c. Intet committet. Målrettede tests: 322 grønne (ny fil + reference/gate/revision/fencing/presentation/stream-gate/surface).

Ændringer
- `core/services/jarvis_ui_guard.py:945-950` — `_validér` afviser blokke over `KONTROL_MAX_TEGN` (20000). Før: live stream-gaten degraderede (`flade_stream_gate.py:55`), men persistens-vejen `normalisér` accepterede en 2 MB-blok.
- `tests/test_reference_vertical_production.py` (`prod`-fixturen) — isolerer `TOOL_RESULTS_DIR` (bindes ved import; `isolated_runtime` flytter kun HOME). Testen skrev ellers i den ægte `~/.jarvis-v2/tool_results`.
- `tests/test_ui_lukning_d2_sikkerhed.py` — 20 nye tests.

| Række | Dom | Evidens |
|---|---|---|
| 08 | Bestået | `tests/test_ui_lukning_d2_sikkerhed.py:35` (web_fetch/web_search/mcp_*/scout_agent gennem `_finalize_call`, `simple_tool_executor.py:350-380`: fjendtlig tekst hegnes, angriberens falske `[/UTROET]`/`[/UNTRUSTED]` neutraliseres, præcis én lukker, både `result_text` og `result_text_full`); `:48` (lokalt værktøj ikke hegnet; fjendtlig html-blok afvises af guard). Supplerer `test_tool_presentation_registry.py:105-125`. Forbehold: fritekst vises stadig kappet til 160 tegn; hegnet er en markør modellen kan følge, ikke en mekanisk garanti. |
| 09 | Bestået | `tests/test_reference_vertical_production.py:536` kørt grøn (20/20 i filen) efter fixture-isolering; gate-test `test_classified_source_model_gate.py:135` grøn. Tidligere fejl var testisolation (OSError read-only FS), ikke produktionskode. |
| 38 | Delvis | Målt med rigtig token-middleware, pilot slukket (produktionsstandard): `test_ui_lukning_d2_sikkerhed.py:83` (fremmed workspace → 403 på GET/liste/POST; egen workspace ser intet af andres historik; ejerens data uændret), `:107` (pilot ON: 403). rr:-referencer fremmed principal: `test_reference_vertical_production.py:204,310`. Mangler: med pilot slukket (standard) bindes revisionen IKKE til session/besked-ejerskab (`flade_revision_authority.py:28-29`); med pilot tændt returnerer ruten 503 «midlertidigt utilgængelig` (`:50-52`). Server-udstedt flade-identitet + atomisk binding til filskrivningen er ikke bygget — ud over dette scope. |
| 39 | Bestået | `test_ui_lukning_d2_sikkerhed.py:124` (v1-række uden session/besked/spec, v2 uden spec, minimal række uden mandate/foraelder/created_at: læses, listes, kan udvides med revision 4, ældre revision bevaret), `:154` (legacy stadig ejer-afgrænset), `:162` (beskadiget historik → 503 uden ekko). Kode: `flade_revision.py:fra_json` (`.get`-defaults). Note: allerførste format brugte anden flade-id-hash (`typ+binds`); de rækker nås ikke af nuværende rute (ikke lækket, ikke slettet). |
| 77 | Delvis | Samlet budget gennem produktionsindgange: dybde (`:200`, live gate = `normalisér`), størrelse (`:207`, nu paritet — se rettelse), 32 flade-identiteter pr. besked (`:213`), revisionsrutens schema-lofter state/tekst/spec-dybde/spec-bytes/413-krop (`:222`), retention 200 pr. flade (`:242`). Mangler: ingen tidsbaseret rate-grænse på `POST /flade/revision` (kun krop-, schema- og retentionsloft; concurrency-loft findes kun for live-streams, `widgets_live.py:191`). En rate-limiter er nyt design og ikke bygget her. |

Kendte røde tests uden for scope (identiske med og uden min guard-ændring, 8 stk.): `test_box_retning.py::test_desk_parser_ukendt_retning_falder_til_kolonne`, `test_widget_dokument.py::test_guarden_pakker_html_uden_luft`, 6 i `test_visible_delivery_runtime.py`.
