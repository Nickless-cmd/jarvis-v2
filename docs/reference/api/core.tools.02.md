# `core.tools.02` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/tools/desk_view_tools.py`
_Jarvis styrer desk-vinduet indefra — Claude Desktops `ccd_view`-værktøjer._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_session` | `()` | — | [src](../../../core/tools/desk_view_tools.py#L31) |
| function | `_spoerg` | `(op, args)` | — | [src](../../../core/tools/desk_view_tools.py#L39) |
| function | `_runtime` | `(args)` | De `_`-nøgler runtime sprøjter ind (samtalens id) — skal med videre. | [src](../../../core/tools/desk_view_tools.py#L58) |
| function | `_exec_get_layout` | `(args)` | — | [src](../../../core/tools/desk_view_tools.py#L63) |
| function | `_exec_show_pane` | `(args)` | — | [src](../../../core/tools/desk_view_tools.py#L67) |
| function | `_exec_close_pane` | `(args)` | — | [src](../../../core/tools/desk_view_tools.py#L81) |
| function | `_exec_set_chat_flow_preference` | `(args)` | Persist presentation state for the verified current run principal. | [src](../../../core/tools/desk_view_tools.py#L88) |

## `core/tools/desktop_tools.py`
_Jarvis' desktop som ét kaldbart værktøj — ni medlemmer i én handling._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ejer_workspace` | `()` | Ejerens workspace-navn. Kontekstens default når intet er bundet. | [src](../../../core/tools/desktop_tools.py#L42) |
| function | `_session` | `()` | Kalderens X-session, startet hvis den ikke kører. | [src](../../../core/tools/desktop_tools.py#L53) |
| function | `_gem` | `(jpeg, navn)` | Skriv JPEG'en til en fil og svar med stien. | [src](../../../core/tools/desktop_tools.py#L90) |
| function | `_svar` | `(resultat)` | — | [src](../../../core/tools/desktop_tools.py#L100) |
| function | `_koer` | `(action, args)` | Udfør én handling. Aldrig exception — en fejl er et svar, ikke et crash. | [src](../../../core/tools/desktop_tools.py#L106) |
| function | `_exec_jarvis_desktop` | `(args)` | — | [src](../../../core/tools/desktop_tools.py#L178) |
| function | `_nr` | `(desc)` | — | [src](../../../core/tools/desktop_tools.py#L189) |

## `core/tools/document_create_tools.py`
_Opret-dokumenter: Word, Excel, PowerPoint og PDF._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_udgiv` | `(sti, filnavn, args=…)` | Send en genereret fil gennem den ene udlevering der findes. | [src](../../../core/tools/document_create_tools.py#L52) |
| function | `_filnavn` | `(raa, standard_navn, endelse)` | Sikrér en brugbar fil-endelse; ellers tilføj den. | [src](../../../core/tools/document_create_tools.py#L79) |
| function | `_linjer` | `(indhold)` | Normalisér `indhold` til linjer — accepterer streng eller liste. | [src](../../../core/tools/document_create_tools.py#L88) |
| function | `_blokke` | `(linjer)` | Parse linjer til (slags, tekst, niveau). | [src](../../../core/tools/document_create_tools.py#L95) |
| function | `_exec_pdf_create` | `(args)` | Opret en PDF af overskrifter, afsnit og punktopstilling. | [src](../../../core/tools/document_create_tools.py#L240) |
| function | `_exec_docx_create` | `(args)` | Opret et Word-dokument af overskrifter, afsnit og punktopstilling. | [src](../../../core/tools/document_create_tools.py#L310) |
| function | `_exec_xlsx_create` | `(args)` | Opret et regneark. `ark` = [{navn, kolonner, rækker}] eller `rækker`. | [src](../../../core/tools/document_create_tools.py#L349) |
| function | `_exec_pptx_create` | `(args)` | Opret en præsentation. `slides` = [{titel, punkter, note}]. | [src](../../../core/tools/document_create_tools.py#L455) |

## `core/tools/file_tools_exec.py`
_Fil-tool executors (read_file / write_file / edit_file / read_tool_result /_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ws_read_text` | `(path)` | Læs encryption-aware (member .enc transparent). None hvis intet findes. | [src](../../../core/tools/file_tools_exec.py#L24) |
| function | `_ws_write_text` | `(path, content)` | Skriv encryption-aware (member → .enc når ENCRYPT_ON_WRITE on). | [src](../../../core/tools/file_tools_exec.py#L30) |
| function | `_ws_path_exists` | `(path)` | Eksistens encryption-aware: plaintext eller member .enc. | [src](../../../core/tools/file_tools_exec.py#L36) |
| function | `_record_active_file` | `(path, op, args)` | Live-highlight: notér at Jarvis (i brugerens kontekst) rører `path`, så | [src](../../../core/tools/file_tools_exec.py#L44) |
| function | `_safe_readback` | `(path)` | Læs filen tilbage — selv-sikker. None = den kunne ikke læses. | [src](../../../core/tools/file_tools_exec.py#L75) |
| function | `_disk_readback` | `(path, *, start_line, span=…, mark=…)` | Nummereret udsnit af filen som den står på disken EFTER skrivningen. | [src](../../../core/tools/file_tools_exec.py#L88) |
| function | `_er_stor_almindelig_fil` | `(target)` | En almindelig fil over `MAX_FULD_LAESNING_BYTES`? Krypterede `.enc`-filer og alt | [src](../../../core/tools/file_tools_exec.py#L125) |
| function | `_noter_laesning_guard` | `(path, args)` | Registrér `path` som LÆST i denne session — nøglen read-before-write-vagten slår op i. | [src](../../../core/tools/file_tools_exec.py#L134) |
| function | `_noter_laesning` | `(target, args)` | Fælles for begge læsestier: read-before-write-guarden og live-fremhævningen. | [src](../../../core/tools/file_tools_exec.py#L166) |
| function | `_laes_stor_fil` | `(target, args, *, opened=…)` | Læs en STOR fil uden at indlæse den: afvis binære, stream et linjeinterval, ellers | [src](../../../core/tools/file_tools_exec.py#L172) |
| function | `_missing_read_target` | `(path)` | — | [src](../../../core/tools/file_tools_exec.py#L261) |
| function | `_exec_read_file` | `(args)` | — | [src](../../../core/tools/file_tools_exec.py#L269) |
| function | `_exec_read_tool_result` | `(args)` | — | [src](../../../core/tools/file_tools_exec.py#L387) |
| function | `_exec_read_self_docs` | `(args)` | — | [src](../../../core/tools/file_tools_exec.py#L481) |
| function | `_trust_giver_adgang` | `(args)` | Har dette kald adgang til at springe «uden for workspace»-kortet over? | [src](../../../core/tools/file_tools_exec.py#L497) |
| function | `_confined_gate` | `(args, path, kind)` | Klassifikation for bundet skrivning. Ingen resolve()/canonicalize: stien er ``normpath``. | [src](../../../core/tools/file_tools_exec.py#L538) |
| function | `_exec_write_file_confined` | `(args, path, content)` | Skrivning i bundet scope: descriptor-relativ aabning, ingen .enc, ingen omdirigering. | [src](../../../core/tools/file_tools_exec.py#L554) |
| function | `_exec_edit_file_confined` | `(args, path, old_text, new_text)` | Redigering i bundet scope: ÉN read-write descriptor til laes og skriv (ingen TOCTOU). | [src](../../../core/tools/file_tools_exec.py#L579) |
| function | `_exec_write_file` | `(args)` | — | [src](../../../core/tools/file_tools_exec.py#L628) |
| function | `linjetal` | `(gammel, ny, erstatninger)` | (tilføjet, fjernet) for én erstatning ganget op — git-diff-semantik. | [src](../../../core/tools/file_tools_exec.py#L721) |
| function | `_exec_edit_file` | `(args)` | — | [src](../../../core/tools/file_tools_exec.py#L753) |

## `core/tools/force_handlers.py`
_Force-handlere — værktøjer der kører EFTER et menneske har godkendt._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_exec_operator_bash` | `(args)` | Sen import: simple_tools_operator traekker paa broen, som traekker paa | [src](../../../core/tools/force_handlers.py#L54) |
| function | `_exec_bash` | `(args)` | Facade → ``simple_tools._exec_bash`` (honorér test-patch-søm). | [src](../../../core/tools/force_handlers.py#L69) |
| function | `_canonicalize_workspace_target` | `(target)` | Sen import: bor i simple_tools, som importerer DENNE fil. En import paa | [src](../../../core/tools/force_handlers.py#L81) |
| function | `_force_write_file` | `(args)` | Write file bypassing approval (blocked paths still blocked). | [src](../../../core/tools/force_handlers.py#L88) |
| function | `_force_edit_file` | `(args)` | Edit file bypassing approval (blocked paths still blocked). | [src](../../../core/tools/force_handlers.py#L132) |
| function | `_force_bash` | `(args)` | Kør bash uden godkendelses-prompt. Blokerede kommandoer stoppes stadig. | [src](../../../core/tools/force_handlers.py#L183) |
| function | `_force_operator_bash` | `(args)` | Kør operator_bash direkte efter chat-godkendelse. | [src](../../../core/tools/force_handlers.py#L213) |
| function | `_force_operator_open_url` | `(args)` | Åbn URL direkte efter chat-godkendelse. | [src](../../../core/tools/force_handlers.py#L218) |
| function | `_force_stripe_create_issuing_card` | `(args)` | Opret kortet EFTER at Bjørn har sagt ja. Uden denne ville godkendelsen | [src](../../../core/tools/force_handlers.py#L232) |
| function | `_force_gmail_send` | `(args)` | Send mailen direkte efter chat-godkendelse. | [src](../../../core/tools/force_handlers.py#L239) |
| function | `_force_calendar_create_event` | `(args)` | Opret begivenheden direkte efter chat-godkendelse. | [src](../../../core/tools/force_handlers.py#L244) |
| function | `_force_docs_append` | `(args)` | Skriv i dokumentet direkte efter chat-godkendelse. | [src](../../../core/tools/force_handlers.py#L249) |
| function | `_force_sheets_write` | `(args)` | Skriv i regnearket direkte efter chat-godkendelse. | [src](../../../core/tools/force_handlers.py#L254) |
| function | `_force_docs_create` | `(args)` | Opret dokumentet direkte efter chat-godkendelse. | [src](../../../core/tools/force_handlers.py#L259) |
| function | `_force_sheets_create` | `(args)` | Opret regnearket direkte efter chat-godkendelse. | [src](../../../core/tools/force_handlers.py#L264) |
| function | `_force_slides_create` | `(args)` | Opret præsentationen direkte efter chat-godkendelse. | [src](../../../core/tools/force_handlers.py#L269) |
| function | `_force_operator_write_file` | `(args)` | Skriv filen paa operatoerens maskine direkte efter chat-godkendelse. | [src](../../../core/tools/force_handlers.py#L274) |
| function | `_force_operator_edit_file` | `(args)` | Redigér filen paa operatoerens maskine direkte efter chat-godkendelse. | [src](../../../core/tools/force_handlers.py#L279) |
| function | `_force_operator_launch_app` | `(args)` | Start program direkte efter chat-godkendelse. | [src](../../../core/tools/force_handlers.py#L284) |
| function | `_force_operator_browser_evaluate` | `(args)` | Kør browser-JavaScript direkte efter chat-godkendelse. | [src](../../../core/tools/force_handlers.py#L289) |
| function | `_force_operator_kill_process` | `(args)` | Afslut proces direkte efter chat-godkendelse. | [src](../../../core/tools/force_handlers.py#L294) |
| function | `_force_operator_record_audio` | `(args)` | Optag lyd direkte efter chat-godkendelse. | [src](../../../core/tools/force_handlers.py#L299) |

## `core/tools/forgetting_tools.py`
_Forgetting tools — Lag 11 self-track._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_exec_release_memory` | `(args)` | Hard-delete a memory and leave an absence-marker. | [src](../../../core/tools/forgetting_tools.py#L15) |

## `core/tools/fuzzy_edit.py`
_Fuzzy tekst-match til fil-redigering — porteret fra jarvis-code._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_exact_find` | `(content, old_text)` | All exact-match spans of old_text in content. [] if none. | [src](../../../core/tools/fuzzy_edit.py#L33) |
| function | `_whitespace_fuzzy_find` | `(content, old_text)` | Match old_text against content with ALL whitespace (on BOTH sides) | [src](../../../core/tools/fuzzy_edit.py#L48) |
| function | `_indent_insensitive_find` | `(content, old_text)` | Match old_text LINE-BY-LINE ignoring leading indent — each content | [src](../../../core/tools/fuzzy_edit.py#L81) |
| function | `_reapply_indent` | `(new_text, indent)` | Re-apply `indent` as a leading prefix on every non-blank line of | [src](../../../core/tools/fuzzy_edit.py#L109) |
| function | `_difflib_fuzzy_find` | `(content, old_text, threshold=…)` | Best-matching line-window in content vs. old_text, by | [src](../../../core/tools/fuzzy_edit.py#L126) |
| function | `resolve_edit` | `(content, old_text, new_text, replace_all=…)` | Loes et redigerings-oenske mod filens FAKTISKE indhold. | [src](../../../core/tools/fuzzy_edit.py#L159) |

## `core/tools/gate_override_tools.py`
_Gate-override-værktøj — Jarvis' eksplicitte svar på en gate der tog fejl._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_exec_override_gate` | `(args)` | — | [src](../../../core/tools/gate_override_tools.py#L15) |
| function | `_exec_gate_override_status` | `(_args)` | — | [src](../../../core/tools/gate_override_tools.py#L30) |

## `core/tools/genstart_vagt.py`
_I code mode genstarter Jarvis kun sig selv via `restart_self(defer_until_idle=true)`._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_fjern_kommentarer` | `(tekst)` | Fjern `# …` til linjeskift, men ikke inde i citater. | [src](../../../core/tools/genstart_vagt.py#L104) |
| function | `_fjern_heredocs` | `(tekst)` | Heredoc-bodies er data — kun den indledende linje bevares. | [src](../../../core/tools/genstart_vagt.py#L135) |
| function | `_udtraek_subshells` | `(tekst)` | (indre kommandoer, tekst hvor indholdet er sat ind på plads). | [src](../../../core/tools/genstart_vagt.py#L155) |
| function | `_segmenter` | `(tekst)` | Del på ; && || | & og linjeskift — uden at røre citater. | [src](../../../core/tools/genstart_vagt.py#L198) |
| function | `_ord` | `(segment)` | — | [src](../../../core/tools/genstart_vagt.py#L243) |
| function | `_kommando` | `(segment)` | (kommandonavn, ord efter præfikserne er strippet). | [src](../../../core/tools/genstart_vagt.py#L250) |
| function | `_c_argument` | `(ord_)` | Argumentet til `-c` i `bash -c '…'` / `sh -lc '…'`. | [src](../../../core/tools/genstart_vagt.py#L278) |
| function | `_undersoeg` | `(tekst)` | — | [src](../../../core/tools/genstart_vagt.py#L288) |
| function | `er_jarvis_genstart` | `(command)` | Genstarter, stopper eller dræber kommandoen jarvis-api/jarvis-runtime? | [src](../../../core/tools/genstart_vagt.py#L317) |
| function | `_i_code_mode` | `()` | — | [src](../../../core/tools/genstart_vagt.py#L322) |
| function | `_ejer_godkendt` | `()` | — | [src](../../../core/tools/genstart_vagt.py#L327) |
| function | `afvisning` | `(name, arguments)` | Svaret på et genstartskald der ikke er udskudt — eller None: kør videre. | [src](../../../core/tools/genstart_vagt.py#L332) |

## `core/tools/geolocation_tools.py`
_Native geolocation-tools til Jarvis — geocode, reverse-geocode, routing,_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_http_get_json` | `(url, *, timeout=…, data=…, max_bytes=…)` | GET (eller POST hvis data) JSON med Jarvis User-Agent. Kaster ved fejl. | [src](../../../core/tools/geolocation_tools.py#L58) |
| function | `_http_post_json` | `(url, payload, headers=…, *, timeout=…)` | POST JSON med ekstra headers (Google kræver X-Goog-Api-Key + field mask). | [src](../../../core/tools/geolocation_tools.py#L71) |
| function | `_google_maps_key` | `()` | Nøglen, eller None når den ikke er sat. | [src](../../../core/tools/geolocation_tools.py#L86) |
| function | `_google_seconds` | `(value)` | Google sender varighed som '144s' (protobuf-duration), ikke som tal. | [src](../../../core/tools/geolocation_tools.py#L102) |
| function | `_throttle_nominatim` | `()` | — | [src](../../../core/tools/geolocation_tools.py#L119) |
| function | `_google_geocode_kald` | `(params, kilde_navn)` | Fælles Google-geocode-kald. Normaliserer svaret til OSM-formen. | [src](../../../core/tools/geolocation_tools.py#L136) |
| function | `_google_komponent` | `(raa, *typer)` | Træk ét felt ud af Googles address_components efter type. | [src](../../../core/tools/geolocation_tools.py#L182) |
| function | `_google_geocode` | `(addr)` | — | [src](../../../core/tools/geolocation_tools.py#L198) |
| function | `_google_reverse_geocode` | `(lat_f, lon_f)` | — | [src](../../../core/tools/geolocation_tools.py#L213) |
| function | `_osm_geocode` | `(addr)` | — | [src](../../../core/tools/geolocation_tools.py#L230) |
| function | `_osm_reverse_geocode` | `(lat_f, lon_f)` | — | [src](../../../core/tools/geolocation_tools.py#L249) |
| function | `_kilde_valg` | `(source)` | Normalisér kilde-navnet. Ukendt input falder til osm, ikke til google. | [src](../../../core/tools/geolocation_tools.py#L272) |
| function | `geocode` | `(address, source=…)` | Adresse → koordinater. ``source``: 'osm' (standard), 'google' eller 'compare'. | [src](../../../core/tools/geolocation_tools.py#L282) |
| function | `reverse_geocode` | `(lat, lon, source=…)` | Koordinater → adresse. Samme kildevalg som :func:`geocode`. | [src](../../../core/tools/geolocation_tools.py#L317) |
| function | `_resolve_point` | `(point)` | Accepter enten 'adresse'-streng eller [lat, lon] / {lat,lon}. | [src](../../../core/tools/geolocation_tools.py#L366) |
| function | `_route_number` | `(value, limit)` | — | [src](../../../core/tools/geolocation_tools.py#L385) |
| function | `_osrm_geometry` | `(raw)` | Keep exact provider geometry or explain why it cannot be drawn. | [src](../../../core/tools/geolocation_tools.py#L391) |
| function | `_osm_route` | `(from_, to, profile=…)` | — | [src](../../../core/tools/geolocation_tools.py#L422) |
| function | `google_route` | `(from_, to, profile=…)` | Rute via Google Routes API v2. Svarer ærligt hvis nøglen mangler. | [src](../../../core/tools/geolocation_tools.py#L504) |
| function | `compare_routes` | `(from_, to, profile=…)` | Kør samme rute gennem begge kilder og vis hvor de er uenige. | [src](../../../core/tools/geolocation_tools.py#L562) |
| function | `route_directions` | `(from_, to, profile=…, source=…)` | Rute A → B. ``source``: 'osm' (standard, gratis), 'google' eller 'compare'. | [src](../../../core/tools/geolocation_tools.py#L609) |
| function | `_haversine_m` | `(lat1, lon1, lat2, lon2)` | — | [src](../../../core/tools/geolocation_tools.py#L646) |
| function | `_osm_nearby` | `(lat_f, lon_f, query, radius=…)` | Steder i nærheden via Overpass (OSM). Gratis, ingen nøgle. | [src](../../../core/tools/geolocation_tools.py#L655) |
| function | `_google_places` | `(lat_f, lon_f, query, radius=…)` | Steder i nærheden via Places API (New). Kræver nøgle; fejler højt uden. | [src](../../../core/tools/geolocation_tools.py#L723) |
| function | `nearby_search` | `(lat, lon, query, radius=…, source=…)` | Steder i nærheden. ``source``: 'osm' (standard, gratis), 'google' eller 'compare'. | [src](../../../core/tools/geolocation_tools.py#L791) |
| function | `google_weather` | `(lat, lon)` | Aktuelt vejr fra Google Weather API. Normaliseret til geo-familiens form. | [src](../../../core/tools/geolocation_tools.py#L837) |
| function | `google_air_quality` | `(lat, lon)` | Aktuel luftkvalitet fra Google Air Quality API. | [src](../../../core/tools/geolocation_tools.py#L908) |
| function | `_ip_location` | `()` | — | [src](../../../core/tools/geolocation_tools.py#L961) |
| function | `geolocation_lookup` | `(user_id=…)` | Find en brugers nuværende lokation. Læser delt presence-lokation først; | [src](../../../core/tools/geolocation_tools.py#L974) |
| function | `exec_geolocation_lookup` | `(args)` | — | [src](../../../core/tools/geolocation_tools.py#L1010) |
| function | `exec_geocode` | `(args)` | — | [src](../../../core/tools/geolocation_tools.py#L1021) |
| function | `exec_reverse_geocode` | `(args)` | — | [src](../../../core/tools/geolocation_tools.py#L1025) |
| function | `exec_route_directions` | `(args)` | — | [src](../../../core/tools/geolocation_tools.py#L1031) |
| function | `exec_nearby_search` | `(args)` | — | [src](../../../core/tools/geolocation_tools.py#L1039) |
| function | `exec_google_weather` | `(args)` | — | [src](../../../core/tools/geolocation_tools.py#L1045) |
| function | `exec_google_air_quality` | `(args)` | — | [src](../../../core/tools/geolocation_tools.py#L1049) |

## `core/tools/git_command_classification.py`
_Argument-aware classification of read-only Git commands._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_subcommand_tokens` | `(command)` | — | [src](../../../core/tools/git_command_classification.py#L41) |
| function | `_options_are_read_only` | `(args, allowed)` | Accept flags in ``allowed`` and values attached to/after those flags. | [src](../../../core/tools/git_command_classification.py#L66) |
| function | `is_read_only_git_command` | `(command)` | Return whether one shell-free Git invocation is semantically read-only. | [src](../../../core/tools/git_command_classification.py#L94) |

## `core/tools/github_pr_tools.py`
_GitHub PR creation and CI status tools via the per-user connector._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_user_id` | `(args)` | — | [src](../../../core/tools/github_pr_tools.py#L7) |
| function | `execute_github_create_pr` | `(args)` | — | [src](../../../core/tools/github_pr_tools.py#L15) |
| function | `execute_github_ci_status` | `(args)` | — | [src](../../../core/tools/github_pr_tools.py#L39) |
| function | `execute_github_list_prs` | `(args)` | List PRs through the same per-user connector used by the tool catalog. | [src](../../../core/tools/github_pr_tools.py#L106) |

## `core/tools/github_tools.py`
_Git introspection tools — operates on the Jarvis v2 repo._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_git` | `(args, cwd=…)` | — | [src](../../../core/tools/github_tools.py#L11) |
| function | `_exec_git_log` | `(args)` | — | [src](../../../core/tools/github_tools.py#L22) |
| function | `_exec_git_diff` | `(args)` | — | [src](../../../core/tools/github_tools.py#L32) |
| function | `_exec_git_status` | `(args)` | — | [src](../../../core/tools/github_tools.py#L46) |
| function | `_exec_git_branch` | `(args)` | — | [src](../../../core/tools/github_tools.py#L54) |
| function | `_exec_git_blame` | `(args)` | — | [src](../../../core/tools/github_tools.py#L65) |

## `core/tools/goals_tools.py`
_Long-horizon goals tools — Jarvis-facing CRUD for persistent goals._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_normalize_tags` | `(raw)` | — | [src](../../../core/tools/goals_tools.py#L18) |
| function | `_exec_goal_create` | `(args)` | — | [src](../../../core/tools/goals_tools.py#L30) |
| function | `_exec_goal_update` | `(args)` | — | [src](../../../core/tools/goals_tools.py#L55) |
| function | `_exec_goal_list` | `(args)` | — | [src](../../../core/tools/goals_tools.py#L86) |
| function | `_exec_goal_get` | `(args)` | — | [src](../../../core/tools/goals_tools.py#L108) |

## `core/tools/graf_tools.py`
_`vis_graf` — en graf der faktisk kan SES, i baade desk og mobil._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_graf_dir` | `()` | — | [src](../../../core/tools/graf_tools.py#L44) |
| function | `_exec_vis_graf` | `(args)` | Tegn en graf og laeg den i traaden. Kaster aldrig. | [src](../../../core/tools/graf_tools.py#L49) |

## `core/tools/health_monitor_tools.py`
_API health monitor tools — Jarvis can watch services and be notified of outages._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_port` | `(navn, standard)` | Processens port fra den etablerede resolver (`jarvisx_bridge`), ellers standarden. | [src](../../../core/tools/health_monitor_tools.py#L14) |
| function | `_presets` | `()` | De navngivne endpoints, beregnet FRISKT så en ændret port-env slår igennem. | [src](../../../core/tools/health_monitor_tools.py#L30) |
| function | `_load` | `()` | — | [src](../../../core/tools/health_monitor_tools.py#L49) |
| function | `_save` | `(data)` | — | [src](../../../core/tools/health_monitor_tools.py#L56) |
| function | `_ping` | `(url, expected_status=…, timeout=…)` | — | [src](../../../core/tools/health_monitor_tools.py#L61) |
| function | `_record_check` | `(name, result)` | — | [src](../../../core/tools/health_monitor_tools.py#L90) |
| function | `_exec_health_check` | `(args)` | — | [src](../../../core/tools/health_monitor_tools.py#L107) |
| function | `_exec_health_register` | `(args)` | — | [src](../../../core/tools/health_monitor_tools.py#L143) |
| function | `_exec_health_status` | `(args)` | — | [src](../../../core/tools/health_monitor_tools.py#L167) |
| function | `_exec_health_history` | `(args)` | — | [src](../../../core/tools/health_monitor_tools.py#L198) |

## `core/tools/heartbeat_status_tool.py`
_User-facing heartbeat status assembled from runtime state and liveness signals._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_exec_heartbeat_status` | `(_args)` | Return heartbeat scheduler status and recent tick history. | [src](../../../core/tools/heartbeat_status_tool.py#L11) |

## `core/tools/hf_inference_tools.py`
_Hugging Face Inference API tools — free-tier text-to-video + fallback image gen._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_hf_token` | `()` | Read HF token from runtime.json (never hardcoded). | [src](../../../core/tools/hf_inference_tools.py#L43) |
| function | `_auth_headers` | `()` | — | [src](../../../core/tools/hf_inference_tools.py#L55) |
| function | `_video_dir` | `()` | — | [src](../../../core/tools/hf_inference_tools.py#L66) |
| function | `_safe_filename` | `(prompt, gen_id, ext)` | — | [src](../../../core/tools/hf_inference_tools.py#L71) |
| function | `_write_sidecar` | `(path, metadata)` | — | [src](../../../core/tools/hf_inference_tools.py#L79) |
| function | `generate_video` | `(*, prompt, model=…, num_frames=…, guidance_scale=…, negative_prompt=…, num_inference_steps=…, seed=…, save_dir=…)` | Generate a video via HF serverless inference API. | [src](../../../core/tools/hf_inference_tools.py#L88) |
| function | `_exec_hf_text_to_video` | `(args)` | — | [src](../../../core/tools/hf_inference_tools.py#L221) |
| function | `_read_audio_bytes` | `(source)` | Read audio from a local path or HTTP(S) URL. Returns raw bytes. | [src](../../../core/tools/hf_inference_tools.py#L283) |
| function | `transcribe_audio` | `(*, audio_source, model=…, return_timestamps=…, language=…)` | Transcribe audio via HF Whisper. audio_source can be file path or URL. | [src](../../../core/tools/hf_inference_tools.py#L295) |
| function | `_exec_hf_transcribe_audio` | `(args)` | — | [src](../../../core/tools/hf_inference_tools.py#L391) |
| function | `semantic_similarity` | `(*, source, candidates, model=…)` | Compute cosine similarity between source and each candidate via HF. | [src](../../../core/tools/hf_inference_tools.py#L426) |
| function | `_exec_hf_embed` | `(args)` | Semantic similarity via HF sentence-similarity pipeline. | [src](../../../core/tools/hf_inference_tools.py#L503) |
| function | `zero_shot_classify` | `(*, text, labels, model=…, multi_label=…)` | Classify text against provided candidate labels via MNLI. | [src](../../../core/tools/hf_inference_tools.py#L552) |
| function | `_exec_hf_zero_shot_classify` | `(args)` | — | [src](../../../core/tools/hf_inference_tools.py#L620) |
| function | `_image_to_data_url` | `(source)` | Convert file path / URL / raw-bytes path to a data URL for VLM input. | [src](../../../core/tools/hf_inference_tools.py#L652) |
| function | `vision_analyze` | `(*, image_source, prompt=…, model=…, max_tokens=…)` | Analyze an image via a vision-language model. image_source = path or URL. | [src](../../../core/tools/hf_inference_tools.py#L666) |
| function | `_exec_hf_vision_analyze` | `(args)` | — | [src](../../../core/tools/hf_inference_tools.py#L729) |

## `core/tools/identity_pin_tools.py`
_Identity-pinning — pin a snippet from chronicle/MILESTONES/letters as_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now_iso` | `()` | — | [src](../../../core/tools/identity_pin_tools.py#L39) |
| class | `IdentityPin` | `` | — | [src](../../../core/tools/identity_pin_tools.py#L44) |
| class | `IdentityPinsState` | `` | — | [src](../../../core/tools/identity_pin_tools.py#L54) |
| method | `IdentityPinsState.to_dict` | `(self)` | — | [src](../../../core/tools/identity_pin_tools.py#L58) |
| function | `_load` | `()` | — | [src](../../../core/tools/identity_pin_tools.py#L65) |
| function | `_save` | `(state)` | — | [src](../../../core/tools/identity_pin_tools.py#L78) |
| function | `list_pins` | `()` | — | [src](../../../core/tools/identity_pin_tools.py#L87) |
| function | `add_pin` | `(*, title, content, source=…, pinned_by=…)` | — | [src](../../../core/tools/identity_pin_tools.py#L92) |
| function | `remove_pin` | `(pin_id)` | — | [src](../../../core/tools/identity_pin_tools.py#L118) |
| function | `awareness_section` | `()` | Render the pin store as a prompt-awareness block. Used by | [src](../../../core/tools/identity_pin_tools.py#L129) |
| function | `_exec_pin_identity` | `(args)` | — | [src](../../../core/tools/identity_pin_tools.py#L145) |
| function | `_exec_list_identity_pins` | `(_args)` | — | [src](../../../core/tools/identity_pin_tools.py#L154) |
| function | `_exec_unpin_identity` | `(args)` | — | [src](../../../core/tools/identity_pin_tools.py#L158) |

## `core/tools/identity_sketch_tools.py`
_Tools for Persistent Identity Sketch — read and update._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_exec_read_identity_sketch` | `(args)` | — | [src](../../../core/tools/identity_sketch_tools.py#L12) |
| function | `_exec_update_identity_sketch` | `(args)` | — | [src](../../../core/tools/identity_sketch_tools.py#L33) |

## `core/tools/inbox_tools.py`
_De tre indbakke-værktøjer: `inbox`, `inbox_done`, `inbox_drop`._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_bruger` | `()` | Den autentificerede bruger. Tom streng når ingen er bundet. | [src](../../../core/tools/inbox_tools.py#L180) |
| function | `_tekst` | `(v)` | Visningen som ÉN tekst. Tomme sektioner udelades helt. | [src](../../../core/tools/inbox_tools.py#L228) |
| function | `_strip_runtime` | `(arguments)` | Fjern runtime-injicerede `_runtime_*`-selectors; de er ikke bruger-input. | [src](../../../core/tools/inbox_tools.py#L261) |
| function | `_exec_inbox` | `(arguments=…, **_kw)` | Scope-afgraenset indbakke-laesning (overview/items/detail). Skriver intet. | [src](../../../core/tools/inbox_tools.py#L268) |
| function | `_exec_inbox_done` | `(arguments=…, **_kw)` | — | [src](../../../core/tools/inbox_tools.py#L278) |
| function | `_blokeret_for_autonom` | `(post_id, bruger)` | Grund til at NÆGTE en autonom afvisning — ellers tom streng. | [src](../../../core/tools/inbox_tools.py#L299) |
| function | `_exec_inbox_drop` | `(arguments=…, **_kw)` | — | [src](../../../core/tools/inbox_tools.py#L338) |
| function | `_exec_inbox_ack` | `(arguments=…, **_kw)` | — | [src](../../../core/tools/inbox_tools.py#L364) |

## `core/tools/jarvis_brain_tools.py`
_Visible Jarvis' værktøjer til hjernen._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now` | `()` | — | [src](../../../core/tools/jarvis_brain_tools.py#L133) |
| function | `_day_key` | `(now)` | — | [src](../../../core/tools/jarvis_brain_tools.py#L137) |
| function | `_get_caps` | `()` | Read caps from RuntimeSettings if available, else defaults. | [src](../../../core/tools/jarvis_brain_tools.py#L141) |
| function | `_exec_remember_this` | `(args)` | Executor for remember_this tool. | [src](../../../core/tools/jarvis_brain_tools.py#L159) |
| function | `_exec_search_jarvis_brain` | `(args)` | Executor for search_jarvis_brain tool. | [src](../../../core/tools/jarvis_brain_tools.py#L205) |
| function | `_exec_read_brain_entry` | `(args)` | Executor for read_brain_entry tool. | [src](../../../core/tools/jarvis_brain_tools.py#L218) |
| function | `_exec_archive_brain_entry` | `(args)` | Executor for archive_brain_entry tool. | [src](../../../core/tools/jarvis_brain_tools.py#L223) |
| function | `_exec_adopt_brain_proposal` | `(args)` | Executor for adopt_brain_proposal tool. | [src](../../../core/tools/jarvis_brain_tools.py#L231) |
| function | `_exec_discard_brain_proposal` | `(args)` | Executor for discard_brain_proposal tool. | [src](../../../core/tools/jarvis_brain_tools.py#L239) |
| function | `remember_this` | `(*, kind, title, content, visibility, domain, session_id, turn_id, related=…, tags=…, source_url=…, source_chronicle=…, importance=…)` | Skriv en post i Jarvis' egen hjerne. | [src](../../../core/tools/jarvis_brain_tools.py#L252) |
| function | `search_jarvis_brain` | `(*, query=…, date=…, session_visibility_ceiling=…, kinds=…, limit=…, domain=…, tags=…, include_archived=…, min_cosine=…)` | Søg Jarvis' egen hjerne. Returnerer excerpts; brug read_brain_entry for fuld content. | [src](../../../core/tools/jarvis_brain_tools.py#L383) |
| function | `read_brain_entry` | `(entry_id)` | Hent fuld content for én brain entry. | [src](../../../core/tools/jarvis_brain_tools.py#L476) |
| function | `_bound_visibility_ceiling` | `()` | Derive the ceiling only from the authenticated request context. | [src](../../../core/tools/jarvis_brain_tools.py#L509) |
| function | `archive_brain_entry` | `(entry_id, *, reason=…)` | Mark entry as archived and move file to _archive/<kind>/. | [src](../../../core/tools/jarvis_brain_tools.py#L526) |
| function | `adopt_brain_proposal` | `(proposal_id, edits=…)` | Flyt en pending proposal til den rigtige kind/-mappe og stempel som visible_jarvis. | [src](../../../core/tools/jarvis_brain_tools.py#L538) |
| function | `discard_brain_proposal` | `(proposal_id, *, reason=…)` | Slet en pending proposal og log reason. | [src](../../../core/tools/jarvis_brain_tools.py#L614) |

## `core/tools/jc_tool_catalog.py`
_Single source of truth for what jarvis-code (jc) presents as tools._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `alias_for` | `(name)` | runtime_ alias for a colliding tool name. | [src](../../../core/tools/jc_tool_catalog.py#L30) |
| function | `unalias` | `(name)` | Strip the runtime_ prefix iff it maps to a colliding tool; else unchanged. | [src](../../../core/tools/jc_tool_catalog.py#L35) |
| function | `is_runtime_alias` | `(name)` | True only for runtime_<one-of-the-four-colliding-tools>. | [src](../../../core/tools/jc_tool_catalog.py#L42) |
| function | `execution_location` | `(name)` | Hvor et tool med DETTE præsenterede navn eksekverer: | [src](../../../core/tools/jc_tool_catalog.py#L59) |
| function | `execution_map` | `(defs)` | Kortlæg en liste af tool-defs → {navn: execution_location}. Muterer IKKE | [src](../../../core/tools/jc_tool_catalog.py#L74) |
| function | `build_jc_catalog_text` | `()` | Jarvis-code-SPECIFIK toolbox-forklaring til prompten (Bjørn: der manglede en | [src](../../../core/tools/jc_tool_catalog.py#L95) |
| function | `_def_name` | `(d)` | — | [src](../../../core/tools/jc_tool_catalog.py#L120) |
| function | `_all_native_defs` | `(role)` | Full native tool defs for a role. Wrapped as a module function for test injection. | [src](../../../core/tools/jc_tool_catalog.py#L124) |
| function | `build_jc_catalog` | `(*, role, unlocked)` | Native-side tool defs jc should present (WITHOUT the 8 local client tools — | [src](../../../core/tools/jc_tool_catalog.py#L130) |

## `core/tools/kaldt_vaerktoej.py`
_`call_loaded_tool` — en transport, ikke en udfører._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `pak_ud` | `(navn, argumenter)` | Oversæt et dispatcher-kald til det ægte kald. Alt andet går uændret igennem. | [src](../../../core/tools/kaldt_vaerktoej.py#L77) |
| function | `_laes_argumenter` | `(ydre)` | Find det ægte værktøjs argumenter i dispatcher-kaldet. | [src](../../../core/tools/kaldt_vaerktoej.py#L94) |

## `core/tools/kommando_beskrivelse.py`
_Jarvis' egen beskrivelse af en kommando — linjen i klienterne._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_norm` | `(s)` | — | [src](../../../core/tools/kommando_beskrivelse.py#L80) |
| function | `brugbar_beskrivelse` | `(beskrivelse, kommando=…)` | Beskrivelsen hvis den kan stå som linjen, ellers `""`. | [src](../../../core/tools/kommando_beskrivelse.py#L84) |

## `core/tools/load_more_tools.py`
_Lazy tool schema loader for visible-lane tool pruning._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_tool_name` | `(tool_def)` | — | [src](../../../core/tools/load_more_tools.py#L10) |
| function | `_tool_load_more_tools` | `(arguments)` | Resolve tools to add to the next round and return their full schemas. | [src](../../../core/tools/load_more_tools.py#L15) |

## `core/tools/madopskrift_tools.py`
_Madopskrifter på dansk — TheMealDB + MyPlate.food med oversættelseslag._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_http_get_json` | `(url, *, timeout=…)` | GET JSON med Jarvis User-Agent. Kaster ved netværks-/parse-fejl. | [src](../../../core/tools/madopskrift_tools.py#L86) |
| function | `_cheap_lane` | `(prompt)` | Ét kald til cheap-lane. Returnerer tom streng hvis den ikke kan. | [src](../../../core/tools/madopskrift_tools.py#L95) |
| function | `_split_sammensat` | `(ord)` | Del et dansk sammensat ord i to kendte ordbogsord. | [src](../../../core/tools/madopskrift_tools.py#L109) |
| function | `oversaet_ord_til_engelsk` | `(ord)` | Dansk mad-ord → engelsk søgeord. Returnerer (engelsk, kilde). | [src](../../../core/tools/madopskrift_tools.py#L130) |
| function | `oversaet_til_dansk` | `(tekst, *, kontekst=…)` | Engelsk tekst → dansk. Returnerer (tekst, blev_oversat). | [src](../../../core/tools/madopskrift_tools.py#L170) |
| function | `_ullas_kald` | `(vaerktoej, argumenter)` | Kald Ullas-MCP og returnér den parsede JSON-payload. | [src](../../../core/tools/madopskrift_tools.py#L203) |
| function | `_ullas_soeg` | `(dansk, *, limit=…)` | Søg i Ullas med det DANSKE ord, uændret. | [src](../../../core/tools/madopskrift_tools.py#L246) |
| function | `_ullas_hent` | `(ident)` | Hent én Ullas-opskrift. ``ident`` er slug eller numerisk id. | [src](../../../core/tools/madopskrift_tools.py#L269) |
| function | `_ullas_koleskab` | `(ingredienser, *, limit=…)` | Find danske retter ud fra råvarer. Ét opslag pr. ingrediens, flettet. | [src](../../../core/tools/madopskrift_tools.py#L307) |
| function | `_themealdb_soeg` | `(engelsk, *, limit=…)` | — | [src](../../../core/tools/madopskrift_tools.py#L330) |
| function | `_themealdb_hent` | `(meal_id)` | — | [src](../../../core/tools/madopskrift_tools.py#L346) |
| function | `_myplate_soeg` | `(engelsk, *, limit=…)` | — | [src](../../../core/tools/madopskrift_tools.py#L371) |
| function | `_myplate_hent` | `(slug)` | — | [src](../../../core/tools/madopskrift_tools.py#L388) |
| function | `_myplate_koleskab` | `(ingredienser, *, limit=…)` | — | [src](../../../core/tools/madopskrift_tools.py#L411) |
| function | `_exec_madopskrift` | `(args)` | Slå opskrifter op på dansk. Se ``madopskrift``-definitionen. | [src](../../../core/tools/madopskrift_tools.py#L431) |
| function | `_soeg` | `(args)` | — | [src](../../../core/tools/madopskrift_tools.py#L461) |
| function | `_hent` | `(args)` | — | [src](../../../core/tools/madopskrift_tools.py#L561) |
| function | `_koleskab` | `(args)` | — | [src](../../../core/tools/madopskrift_tools.py#L640) |

## `core/tools/mail_tools.py`
_Mail tools for Jarvis — jarvis@srvlab.dk_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_mail_config` | `()` | — | [src](../../../core/tools/mail_tools.py#L24) |
| function | `_exec_send_mail` | `(args)` | Send an email from jarvis@srvlab.dk. | [src](../../../core/tools/mail_tools.py#L27) |
| function | `_exec_read_mail` | `(args)` | Read recent emails from jarvis@srvlab.dk inbox. | [src](../../../core/tools/mail_tools.py#L70) |

## `core/tools/mandate_tools.py`
_Mandat-værktøjer — så et mandat holder gennem flere ture._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_exec_mandate_grant` | `(args)` | — | [src](../../../core/tools/mandate_tools.py#L18) |
| function | `_exec_mandate_list` | `(args)` | — | [src](../../../core/tools/mandate_tools.py#L48) |
| function | `_exec_mandate_revoke` | `(args)` | — | [src](../../../core/tools/mandate_tools.py#L57) |

## `core/tools/math_tools.py`
_Precise math and unit conversion tools using sympy._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_exec_calculate` | `(args)` | — | [src](../../../core/tools/math_tools.py#L37) |
| function | `_exec_unit_convert` | `(args)` | — | [src](../../../core/tools/math_tools.py#L50) |
| function | `_exec_percentage` | `(args)` | — | [src](../../../core/tools/math_tools.py#L80) |

## `core/tools/mcp_tool.py`
_Jarvis-toolindgangen til MCP-register, tillid og MCP Apps._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `exec_mcp` | `(args)` | Se, godkend, list og kald MCP-tools gennem én kompakt toolindgang. | [src](../../../core/tools/mcp_tool.py#L10) |

## `core/tools/media_tool_registry.py`
_Samlet registrering af medie-værktøjer (Boy Scout-udskillelse fra ``simple_tools``)._

_(no top-level classes or functions)_

## `core/tools/memory_tools.py`
_Memory duplicate-check and safe-write tools for MEMORY.md._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_resolve_memory_uid` | `(user_id=…)` | Hvilken brugers MEMORY.md skal vi røre. Best-effort: | [src](../../../core/tools/memory_tools.py#L11) |
| function | `_memory_md` | `(user_id=…)` | Brugerens MEMORY.md (workspace) — IKKE shared. Fald tilbage til shared | [src](../../../core/tools/memory_tools.py#L36) |
| function | `_read_memory` | `()` | — | [src](../../../core/tools/memory_tools.py#L69) |
| function | `_parse_headings` | `(text)` | — | [src](../../../core/tools/memory_tools.py#L76) |
| function | `_normalize` | `(heading)` | — | [src](../../../core/tools/memory_tools.py#L80) |
| function | `_exec_memory_check_duplicate` | `(args)` | — | [src](../../../core/tools/memory_tools.py#L84) |
| function | `_exec_memory_upsert_section` | `(args)` | Write or update a section in MEMORY.md. Replaces existing section if heading matches. | [src](../../../core/tools/memory_tools.py#L121) |
| function | `_exec_memory_list_headings` | `(args)` | — | [src](../../../core/tools/memory_tools.py#L186) |
| function | `_exec_memory_consolidate` | `(args)` | Find fuzzy-overlapping sections in MEMORY.md and propose/execute merges. | [src](../../../core/tools/memory_tools.py#L196) |

## `core/tools/memory_topic_tools.py`
_Kuraterede memory-topic-tools (spec 2026-07-10 Spec B)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_exec_read_memory_topic` | `(args)` | Læs en kurateret memory-topic-fil (pull, LLM-led). Scoped til aktuel bruger. | [src](../../../core/tools/memory_topic_tools.py#L12) |
| function | `_exec_write_memory_topic` | `(args)` | Skriv/opdatér en kurateret memory-topic (streng bekraeftelse). Scoped til bruger. | [src](../../../core/tools/memory_topic_tools.py#L22) |

## `core/tools/mermaid_tool.py`
_`render_mermaid` — et diagram der også når telefonen._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_generated_dir` | `()` | Samme mappe som `openrouter_image` skriver i — den er allerede synlig. | [src](../../../core/tools/mermaid_tool.py#L69) |
| function | `_svg_til_png` | `(svg)` | Kompatibilitetsvej for tests; samme sandbox/admission som facaden. | [src](../../../core/tools/mermaid_tool.py#L85) |
| function | `_exec_render_mermaid` | `(args)` | Mermaid-kilde → PNG i tråden, så diagrammet også ses på mobilen. | [src](../../../core/tools/mermaid_tool.py#L98) |

## `core/tools/message_reaction_tools.py`
_Optional expression in an existing visible turn; never human feedback._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `react_to_message` | `(args)` | — | [src](../../../core/tools/message_reaction_tools.py#L5) |

## `core/tools/meta_learning_tools.py`
_Meta-læring tools — Phase 1 (AGI track #3)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_phase1_enabled` | `()` | — | [src](../../../core/tools/meta_learning_tools.py#L23) |
| function | `_safe_publish` | `(family_event, payload)` | — | [src](../../../core/tools/meta_learning_tools.py#L30) |
| function | `_exec_read_learning_memo` | `(args)` | Read full memo and acknowledge it. | [src](../../../core/tools/meta_learning_tools.py#L38) |
| function | `_exec_list_learning_memos` | `(args)` | — | [src](../../../core/tools/meta_learning_tools.py#L73) |
| function | `_exec_register_hypothesis` | `(args)` | Promote a memo hypothesis_candidate to an active tracked hypothesis. | [src](../../../core/tools/meta_learning_tools.py#L136) |
| function | `_exec_record_hypothesis_sample` | `(args)` | — | [src](../../../core/tools/meta_learning_tools.py#L154) |

## `core/tools/mic_listen_tool.py`
_Mic listen tool — Jarvis hears the room when he actively chooses to._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_normalize_for_match` | `(text)` | Lowercase + replace punctuation with spaces + collapse whitespace. | [src](../../../core/tools/mic_listen_tool.py#L86) |
| function | `detect_trigger` | `(text)` | Return the action_key of a trigger matched in text, or None. | [src](../../../core/tools/mic_listen_tool.py#L98) |
| function | `_strip_trigger` | `(text, action_key)` | Remove the matched trigger phrase from the transcript so the remainder | [src](../../../core/tools/mic_listen_tool.py#L110) |
| function | `_route_trigger` | `(action_key, transcript, metadata)` | Route a detected trigger to the appropriate downstream system. | [src](../../../core/tools/mic_listen_tool.py#L134) |
| function | `_recording_dir` | `()` | — | [src](../../../core/tools/mic_listen_tool.py#L203) |
| function | `_preference_rank` | `(name)` | — | [src](../../../core/tools/mic_listen_tool.py#L210) |
| function | `_probe_level` | `(sd, idx, rate)` | AC rms (int16 units) of a short recording, or None if it cannot record. | [src](../../../core/tools/mic_listen_tool.py#L217) |
| function | `_pick_by_signal` | `(sd, devices)` | Index of the hardware input with the most signal, or None. | [src](../../../core/tools/mic_listen_tool.py#L242) |
| function | `_pick_input_device` | `(sd)` | Choose an input device. Returns (index, name, native_rate). | [src](../../../core/tools/mic_listen_tool.py#L282) |
| function | `_resample_to_16k` | `(samples, native_rate)` | Resample int16 mono samples from ``native_rate`` to 16 kHz. | [src](../../../core/tools/mic_listen_tool.py#L337) |
| function | `_capture_sounddevice` | `(duration)` | Capture via sounddevice/ALSA at the device's native rate. | [src](../../../core/tools/mic_listen_tool.py#L368) |
| function | `_capture_audio` | `(duration)` | Capture audio. sounddevice/ALSA is the only path. | [src](../../../core/tools/mic_listen_tool.py#L406) |
| function | `_write_wav` | `(raw_pcm, path)` | Wrap raw s16le mono 16kHz bytes as a WAV file. | [src](../../../core/tools/mic_listen_tool.py#L416) |
| function | `_transcribe_hf` | `(wav_path, language)` | — | [src](../../../core/tools/mic_listen_tool.py#L427) |
| function | `_transcribe_local` | `(raw_pcm, language)` | — | [src](../../../core/tools/mic_listen_tool.py#L439) |
| function | `listen_and_transcribe` | `(*, duration=…, backend=…, language=…, save_recording=…)` | Active mic listen. Captures audio, transcribes, returns text. | [src](../../../core/tools/mic_listen_tool.py#L453) |
| function | `_exec_mic_listen` | `(args)` | — | [src](../../../core/tools/mic_listen_tool.py#L590) |

## `core/tools/monitor_tools.py`
_Tool wrappers for pinned monitor streams (monitor_streams)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_exec_monitor_open` | `(args)` | — | [src](../../../core/tools/monitor_tools.py#L13) |
| function | `_exec_monitor_close` | `(args)` | — | [src](../../../core/tools/monitor_tools.py#L22) |
| function | `_exec_monitor_list` | `(args)` | — | [src](../../../core/tools/monitor_tools.py#L29) |

## `core/tools/nano_banana_tools.py`
_Nano Banana billedgenerering og -redigering via eksisterende AGY CLI (inkluderet abonnement)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `agy_executable` | `()` | Find AGY CLI eksekverbar via config, PATH eller standardsti. | [src](../../../core/tools/nano_banana_tools.py#L62) |
| function | `_default_agy_model` | `()` | Læs valgfri konfigureret AGY CLI-model (ingen hårdkodede udfasede id'er). | [src](../../../core/tools/nano_banana_tools.py#L80) |
| function | `discover_agy_capabilities` | `(*, timeout=…)` | Afdæk AGY CLI-tilgængelighed og aktuelle modeller via ``agy models``. | [src](../../../core/tools/nano_banana_tools.py#L92) |
| function | `_extract_conversation_id` | `(stdout)` | — | [src](../../../core/tools/nano_banana_tools.py#L160) |
| function | `_parse_paths_from_response` | `(text)` | Udtræk (paths, model_note) fra AGY-svarets JSON (også hvis indpakket i kodeblok). | [src](../../../core/tools/nano_banana_tools.py#L177) |
| function | `_allowed_agy_output_roots` | `(conversation_id, workdir)` | — | [src](../../../core/tools/nano_banana_tools.py#L205) |
| function | `_is_under_any` | `(path, roots)` | — | [src](../../../core/tools/nano_banana_tools.py#L212) |
| function | `_discover_brain_images` | `(conversation_id)` | — | [src](../../../core/tools/nano_banana_tools.py#L222) |
| function | `_build_agy_prompt` | `(*, prompt, references, aspect_ratio, resolution, n)` | — | [src](../../../core/tools/nano_banana_tools.py#L236) |
| function | `_run_agy_subprocess` | `(*, executable, prompt, workdir, model=…, timeout=…)` | — | [src](../../../core/tools/nano_banana_tools.py#L275) |
| function | `generate_nano_banana_image` | `(*, prompt, references=…, aspect_ratio=…, resolution=…, model=…, n=…, save_dir=…, timeout=…, extra_allowed_ref_roots=…, session_id=…)` | Generér eller redigér billeder via Nano Banana (AGY CLI, inkluderet abonnement). | [src](../../../core/tools/nano_banana_tools.py#L305) |
| function | `edit_nano_banana_image` | `(*, reference, prompt, aspect_ratio=…, resolution=…, model=…, n=…, save_dir=…, timeout=…, extra_allowed_ref_roots=…, session_id=…)` | Redigér et eksisterende autoriseret billede via Nano Banana (AGY CLI). | [src](../../../core/tools/nano_banana_tools.py#L541) |
| function | `_exec_nano_banana_image` | `(args)` | — | [src](../../../core/tools/nano_banana_tools.py#L576) |
| function | `_exec_nano_banana_image_edit` | `(args)` | — | [src](../../../core/tools/nano_banana_tools.py#L613) |

