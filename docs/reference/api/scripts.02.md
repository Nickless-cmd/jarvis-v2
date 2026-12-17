# `scripts.02` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `scripts/flade_degradering.py`
_E2E-scenariet ``degradering`` — hændelsen 16/12-2026 kl. 12:27._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_tabel` | `(titel, *, med_type)` | — | [src](../../../scripts/flade_degradering.py#L39) |
| function | `_svar` | `(titel, *, med_type)` | — | [src](../../../scripts/flade_degradering.py#L48) |
| class | `FalskUdbyder` | `` | Ollama-kompatibel udbyder med et fast manuskript pr. tilfælde. | [src](../../../scripts/flade_degradering.py#L52) |
| method | `FalskUdbyder.__init__` | `(self, vaerktoejssti)` | — | [src](../../../scripts/flade_degradering.py#L55) |
| method | `FalskUdbyder.luk` | `(self)` | — | [src](../../../scripts/flade_degradering.py#L93) |
| method | `FalskUdbyder.manuskript` | `(self, krop)` | — | [src](../../../scripts/flade_degradering.py#L97) |
| method | `FalskUdbyder.antal` | `(self, sag, rolle)` | — | [src](../../../scripts/flade_degradering.py#L141) |
| function | `konfigurer_home` | `(home, udbyder_url)` | Peg den ISOLEREDE runtime på den falske udbyder. | [src](../../../scripts/flade_degradering.py#L145) |
| function | `gemte_svar` | `(db, session_id)` | Assistent-beskederne (tekst og tekstblokke) direkte fra den isolerede db. | [src](../../../scripts/flade_degradering.py#L159) |
| function | `vurder` | `(noegle, maaling, db_tekst, reparationer)` | Ren dom over ét tilfælde: (ok, navn, detalje). | [src](../../../scripts/flade_degradering.py#L177) |
| function | `koer_browser` | `(desk, env, log)` | — | [src](../../../scripts/flade_degradering.py#L208) |

## `scripts/flade_e2e.py`
_E2E-scenariet ``e2e`` — den autentificerede kæde gennem backend, model, SSE og klient._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `FalskUdbyder` | `` | Ollama-kompatibel udbyder: ét fast, streamet tekstsvar til markøren. | [src](../../../scripts/flade_e2e.py#L29) |
| method | `FalskUdbyder.__init__` | `(self)` | — | [src](../../../scripts/flade_e2e.py#L32) |
| method | `FalskUdbyder.luk` | `(self)` | — | [src](../../../scripts/flade_e2e.py#L68) |
| method | `FalskUdbyder.manuskript` | `(self, krop)` | — | [src](../../../scripts/flade_e2e.py#L72) |
| method | `FalskUdbyder.antal` | `(self)` | Hvor mange markerede modelkald udbyderen fik — én pr. tur. | [src](../../../scripts/flade_e2e.py#L87) |
| function | `koer_browser` | `(desk, env, log)` | — | [src](../../../scripts/flade_e2e.py#L92) |
| function | `vurder` | `(maaling, db_tekst, kald)` | Ren dom over begge modes: (ok, navn, detalje). | [src](../../../scripts/flade_e2e.py#L102) |

## `scripts/flade_intelligent_ui.py`
_E2E-scenariet ``intelligent_ui`` — de fire Intelligent UI-forløb gennem den ægte kæde._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_hegn` | `(node)` | — | [src](../../../scripts/flade_intelligent_ui.py#L47) |
| function | `_flade` | `(mode)` | Interaktiv flade: data (stats) + handling (choices). | [src](../../../scripts/flade_intelligent_ui.py#L51) |
| function | `_defekt_flade` | `()` | Den flade browseren med vilje afviser (ældre renderer). | [src](../../../scripts/flade_intelligent_ui.py#L65) |
| function | `_korrektion` | `()` | Den rettede flade: samme fakta, en node rendereren accepterer. | [src](../../../scripts/flade_intelligent_ui.py#L71) |
| function | `_mode_af` | `(tekst)` | — | [src](../../../scripts/flade_intelligent_ui.py#L77) |
| class | `FalskIntelligentUdbyder` | `` | Ollama-kompatibel udbyder med et fast manuskript pr. forløb. | [src](../../../scripts/flade_intelligent_ui.py#L89) |
| method | `FalskIntelligentUdbyder.__init__` | `(self)` | — | [src](../../../scripts/flade_intelligent_ui.py#L99) |
| method | `FalskIntelligentUdbyder.luk` | `(self)` | — | [src](../../../scripts/flade_intelligent_ui.py#L171) |
| method | `FalskIntelligentUdbyder.er_hjaelper` | `(self, krop)` | Ethvert andet modelnavn end probe-modellen er den lokale hjælpermodel. | [src](../../../scripts/flade_intelligent_ui.py#L175) |
| method | `FalskIntelligentUdbyder.noter_hjaelper` | `(self, krop)` | — | [src](../../../scripts/flade_intelligent_ui.py#L179) |
| method | `FalskIntelligentUdbyder.manuskript` | `(self, krop)` | Svar-teksten for hovedmodellen — afgjort udelukkende ud fra beskeden. | [src](../../../scripts/flade_intelligent_ui.py#L192) |
| method | `FalskIntelligentUdbyder.antal` | `(self, rolle, mode)` | — | [src](../../../scripts/flade_intelligent_ui.py#L218) |
| method | `FalskIntelligentUdbyder.antal_hjaelper` | `(self)` | — | [src](../../../scripts/flade_intelligent_ui.py#L221) |
| function | `seed_render_ack_pilot` | `(db)` | Tænd render-ack-piloten i den ISOLEREDE db (efter API'et har lavet skemaet). | [src](../../../scripts/flade_intelligent_ui.py#L225) |
| function | `seed_probe_account` | `(db)` | Opret konto-raekken bag tokenets principal i den ISOLEREDE db. | [src](../../../scripts/flade_intelligent_ui.py#L244) |
| function | `probe_enabled` | `(api, token)` | Mål enabled() i den KØRENDE API-proces gennem den offentlige rute. | [src](../../../scripts/flade_intelligent_ui.py#L266) |
| function | `koer_browser` | `(desk, env, log)` | — | [src](../../../scripts/flade_intelligent_ui.py#L291) |
| function | `_epoch` | `(iso)` | — | [src](../../../scripts/flade_intelligent_ui.py#L310) |
| function | `seneste_run` | `(db, session_id)` | Den seneste visible_run for sessionen — til at måle kvitteringens timing. | [src](../../../scripts/flade_intelligent_ui.py#L319) |
| function | `vurder` | `(maaling, db_tekst, udbyder, run_info=…)` | Ren dom over de fire forløb i begge modes: (ok, navn, detalje). | [src](../../../scripts/flade_intelligent_ui.py#L336) |

## `scripts/forced_tool_choice_report.py`
_Aflæs sonden: honorerer providerne ``tool_choice="required"``?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_rows` | `()` | — | [src](../../../scripts/forced_tool_choice_report.py#L42) |
| function | `main` | `()` | — | [src](../../../scripts/forced_tool_choice_report.py#L65) |

## `scripts/generate_puls_icons.py`
_Render Jarvis Puls assets. Requires rsvg-convert and Pillow; run from any cwd._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `svg` | `(*, background=…, scale=…, phase=…, attention=…, rounded=…, radius=…)` | — | [src](../../../scripts/generate_puls_icons.py#L29) |
| function | `notifikations_vektor` | `()` | Puls som Android-notifikationsikon — en monokrom silhuet. | [src](../../../scripts/generate_puls_icons.py#L46) |
| function | `render` | `(dest, size, source)` | — | [src](../../../scripts/generate_puls_icons.py#L79) |
| function | `main` | `()` | — | [src](../../../scripts/generate_puls_icons.py#L90) |

## `scripts/generer_stream_fixture.py`
_Genererer en deterministisk SSE-fixture fra den AEGTE server-emitter._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_stempl_round_key` | `(frames, key)` | Saet rundens noegle paa content_block_start som serverens translator goer. | [src](../../../scripts/generer_stream_fixture.py#L44) |
| function | `_wrap` | `(kind, frame)` | Wrap en legacy-frame som `system_event`, praecis som sse_v2 goer. | [src](../../../scripts/generer_stream_fixture.py#L63) |
| function | `_frames` | `()` | Den kanoniske sekvens — runde 1 med vaerktoej, runde 2 med syntese. | [src](../../../scripts/generer_stream_fixture.py#L77) |
| function | `_afbrudspunkt` | `(frames)` | Indeks efter tool_result — her klippes forbindelsen i reconnect-testen. | [src](../../../scripts/generer_stream_fixture.py#L115) |
| function | `main` | `()` | — | [src](../../../scripts/generer_stream_fixture.py#L123) |

## `scripts/goal_report.py`
_Kør goal-reporteren: skriv tick-kvalitet, dækning og adherence til målet._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `(argv)` | — | [src](../../../scripts/goal_report.py#L17) |

## `scripts/god_file_map.py`
_Read-only god-fil-kort: alle egne .py-filer ≥1500 linjer, karakteriseret (linjer, funktioner,_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `own_py_files` | `()` | — | [src](../../../scripts/god_file_map.py#L14) |
| function | `blast` | `(dotted, target_rel)` | — | [src](../../../scripts/god_file_map.py#L24) |

## `scripts/hollow_verify.py`
_Vagt for hollow-promise-fixet (a19939854, 9/10-2026)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_fyringer` | `(since)` | — | [src](../../../scripts/hollow_verify.py#L33) |
| function | `_beskeder` | `(run_id, session_id, created_at)` | Beskeden for et run — filtreret på SESSION + tidsvindue. | [src](../../../scripts/hollow_verify.py#L60) |
| function | `_blokke` | `(content_json)` | — | [src](../../../scripts/hollow_verify.py#L111) |
| function | `_maal` | `(blokke)` | Maal blok-raekkefoelgen mod klientens skillerum. | [src](../../../scripts/hollow_verify.py#L126) |
| function | `main` | `()` | — | [src](../../../scripts/hollow_verify.py#L179) |

## `scripts/honesty_metrics.py`
_Honesty-metrics — tæl hvor ofte hvert anti-løgn-lag fyrer (16. jun 2026)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_journal` | `(unit, since)` | — | [src](../../../scripts/honesty_metrics.py#L34) |
| function | `main` | `()` | — | [src](../../../scripts/honesty_metrics.py#L45) |

## `scripts/identity_formation_monitor.py`
_Identity formation monitor — daily snapshot of Jarvis' becoming._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `()` | — | [src](../../../scripts/identity_formation_monitor.py#L36) |

## `scripts/injection_richness_check.py`
_Rigdoms-gate for injektions-migration (spec 2026-07-05 §7)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_lines` | `(text)` | — | [src](../../../scripts/injection_richness_check.py#L10) |
| function | `richness_ok` | `(*, direct, cached)` | — | [src](../../../scripts/injection_richness_check.py#L14) |

## `scripts/install_git_hooks.py`
_Install or verify the required commit-attribution Git hooks._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_hook_path` | `(repo, hook)` | — | [src](../../../scripts/install_git_hooks.py#L23) |
| function | `check_installation` | `(repo)` | Return one error for every missing or inactive required hook. | [src](../../../scripts/install_git_hooks.py#L36) |
| function | `_local_hooks_path_values` | `(repo)` | — | [src](../../../scripts/install_git_hooks.py#L96) |
| function | `_is_default_hooks_path` | `(repo, configured)` | — | [src](../../../scripts/install_git_hooks.py#L111) |
| function | `install` | `(repo)` | — | [src](../../../scripts/install_git_hooks.py#L133) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/install_git_hooks.py#L197) |

## `scripts/install_system_deps.py`
_Install or verify the HOST packages Jarvis' own tools require._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SystemDep` | `` | En binær afhængighed og hvad den koster at mangle. | [src](../../../scripts/install_system_deps.py#L45) |
| function | `_manager` | `()` | Find den pakkemanager der faktisk findes. Tom streng = ingen fundet. | [src](../../../scripts/install_system_deps.py#L84) |
| function | `_install_command` | `(manager, packages)` | Byg installationskommandoen. apt og dnf skal have sudo foran. | [src](../../../scripts/install_system_deps.py#L92) |
| function | `missing_langs` | `(tool, wanted)` | Hvilke sprog tesseract ikke kan laese. Kun for tesseract. | [src](../../../scripts/install_system_deps.py#L106) |
| function | `check` | `(dep)` | Returnér (ok, forklaring) for én afhaengighed. | [src](../../../scripts/install_system_deps.py#L122) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/install_system_deps.py#L135) |

## `scripts/installer_desk_appimage.py`
_Installér desk-AppImage'en, og hold `.desktop` og AppArmor-profil i takt med den._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Fejl` | `` | En fejl brugeren skal se, ikke et stakspor. | [src](../../../scripts/installer_desk_appimage.py#L73) |
| function | `_koer` | `(*args, tjek=…)` | — | [src](../../../scripts/installer_desk_appimage.py#L77) |
| function | `byg_mappe` | `()` | electron-builders output-mappe, LÆST af package.json. | [src](../../../scripts/installer_desk_appimage.py#L81) |
| function | `find_appimage` | `()` | Nyeste AppImage i electron-builders output-mappe. | [src](../../../scripts/installer_desk_appimage.py#L98) |
| function | `udpak` | `(appimage, moenster, ud)` | Udpak et mønster fra AppImage'en til `ud`. Kaster ved fejl. | [src](../../../scripts/installer_desk_appimage.py#L113) |
| function | `laes_indlejret_desktop` | `(appimage)` | Nøgle→værdi fra AppImage'ens EGEN `.desktop`. | [src](../../../scripts/installer_desk_appimage.py#L124) |
| function | `byg_desktop` | `(felter, maal)` | `.desktop`-indholdet, med `--no-sandbox` fjernet og stien sat. | [src](../../../scripts/installer_desk_appimage.py#L147) |
| function | `byg_profil` | `(navn, maal)` | — | [src](../../../scripts/installer_desk_appimage.py#L167) |
| function | `_skriv_hvis_anderledes` | `(sti, indhold, toerloeb)` | — | [src](../../../scripts/installer_desk_appimage.py#L190) |
| function | `skriv_profil` | `(navn, indhold, toerloeb)` | Skriv profilen med sudo og genindlæs den. True hvis den ændrede sig. | [src](../../../scripts/installer_desk_appimage.py#L203) |
| function | `installer_ikoner` | `(appimage, toerloeb)` | Kopiér AppImage'ens egne ikoner ind i temaet. Giver antallet. | [src](../../../scripts/installer_desk_appimage.py#L226) |
| function | `verificer` | `(maal)` | Start appen SOM GNOME-SHELL GOER DET og se om zygoten overlever. | [src](../../../scripts/installer_desk_appimage.py#L243) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/installer_desk_appimage.py#L284) |

## `scripts/interlanguage_analyze.py`
_Interlanguage analysis — aggregate report over the practice corpus._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `load_all` | `(*, days=…)` | — | [src](../../../scripts/interlanguage_analyze.py#L42) |
| function | `analyze` | `(rows)` | — | [src](../../../scripts/interlanguage_analyze.py#L61) |
| function | `main` | `()` | — | [src](../../../scripts/interlanguage_analyze.py#L96) |

## `scripts/interlanguage_binary_jarvis_vs_ollama.py`
_Binary: jarvis vs ollama_local — pre-check for Phase 4._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `()` | — | [src](../../../scripts/interlanguage_binary_jarvis_vs_ollama.py#L40) |

## `scripts/interlanguage_classifier_final.py`
_Phase 3 FINAL classifier — pre-registered method, full 7-day data._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `load_raw` | `()` | Load all interlanguage_practice rows from the sqlite DB, keeping only | [src](../../../scripts/interlanguage_classifier_final.py#L110) |
| function | `apply_gap_filter` | `(rows)` | Drop peer rows (NOT jarvis rows) inside gap #1's hardware-rotation | [src](../../../scripts/interlanguage_classifier_final.py#L126) |
| function | `cleanup` | `(rows)` | Apply pre-registered §1 cleanup: drop rows with no primitive glyph, | [src](../../../scripts/interlanguage_classifier_final.py#L157) |
| function | `featurize` | `(rows, embedder)` | Build the 403-dim feature matrix: normalized sentence embeddings (384) | [src](../../../scripts/interlanguage_classifier_final.py#L191) |
| function | `permutation_p` | `(clf_template, X_train, y_train, X_test, y_test, observed_acc, n=…)` | Permutation test for classifier accuracy: refit a LogisticRegression on | [src](../../../scripts/interlanguage_classifier_final.py#L209) |
| function | `per_row_interpretation` | `(report_dict, cohort_counts)` | Pre-registered note: overall accuracy is misleading under cohort | [src](../../../scripts/interlanguage_classifier_final.py#L229) |
| function | `render_cohort_balance` | `(kept_per_peer)` | Surface cohort balance with FROZEN annotation per gap #2. | [src](../../../scripts/interlanguage_classifier_final.py#L255) |
| function | `render_text_report` | `(report)` | Format the full report for human reading. | [src](../../../scripts/interlanguage_classifier_final.py#L284) |
| function | `run` | `()` | Execute the full pre-registered Phase 3 pipeline and return the report dict. | [src](../../../scripts/interlanguage_classifier_final.py#L394) |
| function | `main` | `()` | CLI entry point. Parses --json/--allow-early, enforces the pre-registered | [src](../../../scripts/interlanguage_classifier_final.py#L500) |

## `scripts/interlanguage_classifier_interim.py`
_Interim Phase 3 classifier — pre-registered method, partial data._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `load_raw` | `()` | — | [src](../../../scripts/interlanguage_classifier_interim.py#L49) |
| function | `cleanup` | `(rows)` | Pre-registreret cleanup (§1): | [src](../../../scripts/interlanguage_classifier_interim.py#L62) |
| function | `featurize` | `(rows, embedder)` | — | [src](../../../scripts/interlanguage_classifier_interim.py#L101) |
| function | `permutation_p` | `(clf_template, X_train, y_train, X_test, y_test, observed_acc, n=…)` | — | [src](../../../scripts/interlanguage_classifier_interim.py#L118) |
| function | `main` | `()` | — | [src](../../../scripts/interlanguage_classifier_interim.py#L136) |

## `scripts/interlanguage_drift_classifier.py`
_Phase 3 supplementary — drift-feature classifier for jarvis vs random._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `load_peer_expressions` | `(peer)` | Pull all post-cleanup expressions for one peer, chronologically ordered. | [src](../../../scripts/interlanguage_drift_classifier.py#L60) |
| function | `featurize_snapshot` | `(expressions)` | 19-dim: 5 op-freqs + 14 vocab-freqs (relative to total ops + total vocab). | [src](../../../scripts/interlanguage_drift_classifier.py#L89) |
| function | `featurize_chunk` | `(chunk)` | Return (snapshot_19, drift_19) where drift = late_half - early_half. | [src](../../../scripts/interlanguage_drift_classifier.py#L106) |
| function | `build_chunks_for_peer` | `(peer)` | Chunk expressions chronologically; return [(snapshot, drift), ...]. | [src](../../../scripts/interlanguage_drift_classifier.py#L119) |
| function | `run` | `(allow_early)` | — | [src](../../../scripts/interlanguage_drift_classifier.py#L128) |
| function | `main` | `()` | — | [src](../../../scripts/interlanguage_drift_classifier.py#L211) |

## `scripts/interlanguage_llm_judge.py`
_LLM-judge for interlanguage validation — Phase 3+4 pre-registered design._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `load_expressions` | `(peer_id, *, days=…, limit=…)` | Pull expression_text for a peer from the interlanguage_practice table. | [src](../../../scripts/interlanguage_llm_judge.py#L58) |
| function | `_ollama_chat` | `(model, prompt, *, timeout=…, retries=…)` | — | [src](../../../scripts/interlanguage_llm_judge.py#L73) |
| function | `_parse_entity` | `(raw)` | Match first token of judge reply to an entity name (case-insensitive). | [src](../../../scripts/interlanguage_llm_judge.py#L98) |
| function | `run_alpha` | `(model, *, seed=…)` | — | [src](../../../scripts/interlanguage_llm_judge.py#L110) |
| function | `run_delta` | `(model, *, seed=…)` | — | [src](../../../scripts/interlanguage_llm_judge.py#L159) |
| function | `_binomial_p` | `(k, n, p0)` | One-sided binomial p-value: P(X >= k) under H0 with prob p0. | [src](../../../scripts/interlanguage_llm_judge.py#L209) |
| function | `main` | `()` | — | [src](../../../scripts/interlanguage_llm_judge.py#L225) |

## `scripts/interlanguage_structural_classifier.py`
_Structural-feature classifier for interlanguage expressions._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `load_rows` | `()` | Mirror the official classifier's row loading + cleanup. | [src](../../../scripts/interlanguage_structural_classifier.py#L44) |
| function | `split_clauses` | `(text)` | Split expression into clauses by | separator. | [src](../../../scripts/interlanguage_structural_classifier.py#L89) |
| function | `first_token` | `(clause)` | First word/concept of a clause (before any operator). | [src](../../../scripts/interlanguage_structural_classifier.py#L94) |
| function | `count_operators` | `(text)` | Count each operator occurrence. | [src](../../../scripts/interlanguage_structural_classifier.py#L100) |
| function | `is_standalone_negation` | `(clause)` | A clause like '!lys' with no operator after the negated word. | [src](../../../scripts/interlanguage_structural_classifier.py#L105) |
| function | `extract_features` | `(text)` | Engineered features per Bjørn's heuristics. | [src](../../../scripts/interlanguage_structural_classifier.py#L112) |
| function | `main` | `()` | — | [src](../../../scripts/interlanguage_structural_classifier.py#L174) |

## `scripts/jarvis.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `cmd_bootstrap` | `(_)` | Ensure runtime dirs, init the DB, create the default workspace, and print its path. | [src](../../../scripts/jarvis.py#L98) |
| function | `cmd_events` | `(args)` | Print the most recent eventbus events as JSON, up to args.limit. | [src](../../../scripts/jarvis.py#L107) |
| function | `cmd_health` | `(_)` | Print a health JSON with ok, app name and environment from loaded settings. | [src](../../../scripts/jarvis.py#L113) |
| function | `cmd_overview` | `(_)` | Print a JSON overview: visible execution/run truth, event count, cost telemetry | [src](../../../scripts/jarvis.py#L130) |
| function | `cmd_config` | `(_)` | Print the current config as JSON: visible execution truth, workspace capabilities, | [src](../../../scripts/jarvis.py#L168) |
| function | `cmd_coding_lane_status` | `(_)` | Print the coding lane execution truth as JSON. | [src](../../../scripts/jarvis.py#L205) |
| function | `cmd_local_lane_status` | `(_)` | Print the local lane execution truth as JSON. | [src](../../../scripts/jarvis.py#L218) |
| function | `cmd_workspace` | `(args)` | Ensure the workspace named args.name exists and print its path, existence and file list as JSON. | [src](../../../scripts/jarvis.py#L231) |
| function | `cmd_cancel_visible_run` | `(args)` | Cancel a visible run and print the result as JSON. | [src](../../../scripts/jarvis.py#L249) |
| function | `cmd_discord_setup` | `(_)` | Interactive wizard to configure the Discord gateway. | [src](../../../scripts/jarvis.py#L333) |
| function | `cmd_discord_status` | `(_)` | Show Discord gateway config and connection status. | [src](../../../scripts/jarvis.py#L414) |
| function | `build_parser` | `()` | Build and return the argparse parser wiring every jarvis subcommand to its handler. | [src](../../../scripts/jarvis.py#L434) |
| function | `_event_count` | `()` | — | [src](../../../scripts/jarvis.py#L679) |
| function | `_visible_run_truth` | `()` | — | [src](../../../scripts/jarvis.py#L684) |
| function | `_visible_execution_truth` | `()` | — | [src](../../../scripts/jarvis.py#L702) |
| function | `_capability_invocation_truth` | `()` | — | [src](../../../scripts/jarvis.py#L751) |
| function | `main` | `()` | CLI entry point: parse arguments and dispatch to the selected subcommand handler. | [src](../../../scripts/jarvis.py#L766) |

## `scripts/jarvis_bare_practice_runner.py`
_jarvis_bare practice runner — stripped-bare interlanguage expression generator._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_call_model` | `(prompt, *, timeout=…)` | Call deepseek-v4.1-flash:cloud via local Ollama. Returns text or None. | [src](../../../scripts/jarvis_bare_practice_runner.py#L64) |
| function | `_build_bare_prompt` | `()` | Build the minimal bare prompt: system line + protocol + instruction. | [src](../../../scripts/jarvis_bare_practice_runner.py#L118) |
| function | `_preflight_check` | `()` | Run a quick model ping before starting the loop. | [src](../../../scripts/jarvis_bare_practice_runner.py#L150) |
| function | `_ping_model` | `()` | Quick ping to verify model is reachable. Returns True if OK. | [src](../../../scripts/jarvis_bare_practice_runner.py#L176) |
| function | `run_one_tick` | `()` | Generate one bare expression, persist it, return expression text or None. | [src](../../../scripts/jarvis_bare_practice_runner.py#L203) |
| function | `_run_once` | `()` | Run a single tick and print result. Used by --once. | [src](../../../scripts/jarvis_bare_practice_runner.py#L222) |
| function | `_run_loop` | `(args)` | Run forever (or for args.hours hours) with args.interval_min between ticks. | [src](../../../scripts/jarvis_bare_practice_runner.py#L232) |
| function | `main` | `()` | — | [src](../../../scripts/jarvis_bare_practice_runner.py#L318) |

## `scripts/konsolider_beslutninger.py`
_Konsolidér de aktive beslutninger: 135 spredte -> 12 bærende._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `()` | — | [src](../../../scripts/konsolider_beslutninger.py#L250) |

## `scripts/koordinering_maaling.py`
_Mål koordineringen (§8) gennem den vej et initiativ faktisk går._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_m` | `(*, værdi=…, kilde, funktion, hvordan, kan_ikke_måles=…, **ekstra)` | Ensartet svar. ``værdi=None`` ⇔ ``kan_ikke_måles`` er sat. | [src](../../../scripts/koordinering_maaling.py#L66) |
| function | `åbn_readonly` | `(db)` | — | [src](../../../scripts/koordinering_maaling.py#L81) |
| function | `_iso` | `(dt)` | — | [src](../../../scripts/koordinering_maaling.py#L87) |
| function | `_beslutninger` | `(conn, since)` | Alle ``coordination.decision`` i vinduet + tidspunktet for det FØRSTE nogensinde. | [src](../../../scripts/koordinering_maaling.py#L91) |
| function | `_beslutnings_dækning` | `(første, since)` | (grund til at det ikke kan måles | None, vinduet er delvist). | [src](../../../scripts/koordinering_maaling.py#L112) |
| function | `mål` | `(conn, hours=…, nu=…)` | — | [src](../../../scripts/koordinering_maaling.py#L124) |
| function | `_tekst` | `(res, hours, since)` | — | [src](../../../scripts/koordinering_maaling.py#L366) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/koordinering_maaling.py#L383) |

## `scripts/krypter_medlems_chat.py`
_Krypter de medlems-chatbeskeder der allerede ligger i klartekst (task 3.3)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_db_sti` | `()` | — | [src](../../../scripts/krypter_medlems_chat.py#L45) |
| function | `find_kandidater` | `(conn)` | Rækker i en MEDLEMS-SESSION der endnu ikke er krypteret. | [src](../../../scripts/krypter_medlems_chat.py#L49) |
| function | `koer` | `(sti, *, goer_det)` | — | [src](../../../scripts/krypter_medlems_chat.py#L76) |
| function | `main` | `()` | — | [src](../../../scripts/krypter_medlems_chat.py#L145) |

## `scripts/laering_status.py`
_Hvad fangede laeringskredsloebet siden nulpunktet?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `()` | — | [src](../../../scripts/laering_status.py#L23) |

## `scripts/ledger_rehearsal.py`
_Generalprøve: kan ledgeren holde RIGTIGE samtaler?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `kopiér` | `(antal, mindst, hoejst)` | — | [src](../../../scripts/ledger_rehearsal.py#L39) |
| function | `main` | `()` | — | [src](../../../scripts/ledger_rehearsal.py#L70) |

## `scripts/link_google_email.py`
_Admin-migration: knyt Google-email til eksisterende konti (§12)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `()` | — | [src](../../../scripts/link_google_email.py#L21) |

## `scripts/luk_foraeldede_flows.py`
_Engangs-oprydning: luk flows hvis opgave allerede er afsluttet._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `find_testdata` | `(conn)` | — | [src](../../../scripts/luk_foraeldede_flows.py#L53) |
| function | `annuller_testdata` | `(conn, testdata)` | — | [src](../../../scripts/luk_foraeldede_flows.py#L66) |
| function | `find_foraeldede` | `(conn)` | — | [src](../../../scripts/luk_foraeldede_flows.py#L78) |
| function | `luk` | `(conn, foraeldede)` | — | [src](../../../scripts/luk_foraeldede_flows.py#L92) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/luk_foraeldede_flows.py#L109) |

## `scripts/maal_arbejdsdisciplin.py`
_Arbejdsdisciplin pr. tur — runder, batching, synteser, slutbesked, flader._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_blokke` | `(raw)` | — | [src](../../../scripts/maal_arbejdsdisciplin.py#L47) |
| function | `_lig` | `(a, b)` | — | [src](../../../scripts/maal_arbejdsdisciplin.py#L55) |
| function | `analyser_besked` | `(blokke)` | Tæl ét assistent-svar. Ren funktion — testbar uden DB. | [src](../../../scripts/maal_arbejdsdisciplin.py#L63) |
| function | `_pct` | `(n, d)` | — | [src](../../../scripts/maal_arbejdsdisciplin.py#L97) |
| function | `sammenfat` | `(raekker, runder, kald_i_runder)` | — | [src](../../../scripts/maal_arbejdsdisciplin.py#L101) |
| function | `_hent` | `(siden, til, mode)` | — | [src](../../../scripts/maal_arbejdsdisciplin.py#L125) |
| function | `main` | `()` | — | [src](../../../scripts/maal_arbejdsdisciplin.py#L171) |

## `scripts/maal_arbejdsdisciplin_analyse.py`
_Analyse af de optagne live-kørsler (``maal_arbejdsdisciplin_live.py``)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_blokke` | `(v2)` | Saml v2 content blocks til [{index,type,t,name,text}] i startrækkefølge. | [src](../../../scripts/maal_arbejdsdisciplin_analyse.py#L35) |
| function | `_marker` | `(legacy)` | Svarmarkørens FAKTISKE placering i den rå strøm — med repoets egen scanner. | [src](../../../scripts/maal_arbejdsdisciplin_analyse.py#L58) |
| function | `_faser` | `(legacy)` | Runtimens EGEN klassifikation: ``commentary`` vs ``final_answer`` pr. delta. | [src](../../../scripts/maal_arbejdsdisciplin_analyse.py#L82) |
| function | `_sim` | `(a, b)` | — | [src](../../../scripts/maal_arbejdsdisciplin_analyse.py#L126) |
| function | `analyser` | `(r, costs=…)` | — | [src](../../../scripts/maal_arbejdsdisciplin_analyse.py#L130) |
| function | `aggreger` | `(raekker)` | — | [src](../../../scripts/maal_arbejdsdisciplin_analyse.py#L249) |
| function | `main` | `()` | — | [src](../../../scripts/maal_arbejdsdisciplin_analyse.py#L278) |

## `scripts/maal_arbejdsdisciplin_sammenlign.py`
_Sammenlign arme på tværs af analyserede kørsler — med usikkerhed, ikke kun gennemsnit._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_syn` | `(runs)` | — | [src](../../../scripts/maal_arbejdsdisciplin_sammenlign.py#L20) |
| function | `boot` | `(runs, f, n=…, rng=…)` | — | [src](../../../scripts/maal_arbejdsdisciplin_sammenlign.py#L41) |
| function | `diff` | `(a, b, f, n=…, rng=…)` | — | [src](../../../scripts/maal_arbejdsdisciplin_sammenlign.py#L47) |
| function | `main` | `()` | — | [src](../../../scripts/maal_arbejdsdisciplin_sammenlign.py#L53) |

## `scripts/maal_bash_kaeder.py`
_bash→bash-kæder — dagsserie._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `tael_kaeder` | `(runder)` | Tæl én runs runder. Hver runde er listen af værktøjsnavne den kaldte. | [src](../../../scripts/maal_bash_kaeder.py#L44) |
| function | `dagsserie` | `(db, dage)` | Dagsserien. Dagen er rundens start-dag; én kilde for CLI og monitor. | [src](../../../scripts/maal_bash_kaeder.py#L59) |
| function | `main` | `()` | — | [src](../../../scripts/maal_bash_kaeder.py#L108) |

## `scripts/maal_indbakke.py`
_Virker indbakkens to trin? Og er 2 det rigtige tal?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_iso_graense` | `(dage)` | `strftime`, ikke `datetime('now', …)`. | [src](../../../scripts/maal_indbakke.py#L69) |
| function | `_haent` | `(dage)` | — | [src](../../../scripts/maal_indbakke.py#L82) |
| function | `_poster_i` | `(payload)` | Post-id'erne i en hændelse, uanset om den bærer én eller mange. | [src](../../../scripts/maal_indbakke.py#L103) |
| function | `maal` | `(dage=…)` | — | [src](../../../scripts/maal_indbakke.py#L113) |
| function | `_taerskel` | `()` | — | [src](../../../scripts/maal_indbakke.py#L187) |
| function | `_tilstand` | `()` | Hvad STAAR der i tabellen lige nu, uanset hvad sporet siger? | [src](../../../scripts/maal_indbakke.py#L198) |
| function | `main` | `()` | — | [src](../../../scripts/maal_indbakke.py#L214) |
| function | `registrer_vindue` | `(timer=…)` | Opgave 7 trin 3: registrér maalevinduet, saa paamindelsen melder. | [src](../../../scripts/maal_indbakke.py#L265) |

## `scripts/maal_raesonnering_ab.py`
_A/B: koster det noget at lade mellem-runderne vaere uden raesonnering?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `armdata` | `(db, *, dage=…, procent=…, siden=…)` | {arm: {ud, raeson, runs, runder, pr_dag}} — kilden BAADE CLI og monitor laeser. | [src](../../../scripts/maal_raesonnering_ab.py#L55) |
| function | `runder_pr_run_pr_dag` | `(arm, *, min_runs=…)` | Dagsserien for én arm. Dage med for faa runs udelades — én run paa en | [src](../../../scripts/maal_raesonnering_ab.py#L104) |
| function | `main` | `()` | — | [src](../../../scripts/maal_raesonnering_ab.py#L115) |

## `scripts/maal_synteser.py`
_Mål formen på mellemregningerne — referat eller beslutning._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Maaling` | `` | — | [src](../../../scripts/maal_synteser.py#L74) |
| method | `Maaling.som_dict` | `(self)` | — | [src](../../../scripts/maal_synteser.py#L82) |
| function | `_foerste_saetning` | `(text)` | — | [src](../../../scripts/maal_synteser.py#L95) |
| function | `klassificer` | `(text)` | `referat`, `beslutning` eller `ukendt` — heuristik på første sætning. | [src](../../../scripts/maal_synteser.py#L103) |
| function | `_mellemregninger` | `(limit, siden)` | Tekstblokke der ligger FØR et værktøjskald — samme definition som Desk. | [src](../../../scripts/maal_synteser.py#L117) |
| function | `maal` | `(tekster)` | — | [src](../../../scripts/maal_synteser.py#L148) |
| function | `main` | `()` | — | [src](../../../scripts/maal_synteser.py#L163) |

## `scripts/maal_vaerktoejer_pr_runde.py`
_Vaerktoejer pr. agentisk runde — dagsserie._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `dagsserie` | `(db, dage)` | Dagsserien, som BAADE denne CLI og monitoren laeser. | [src](../../../scripts/maal_vaerktoejer_pr_runde.py#L69) |
| function | `main` | `()` | — | [src](../../../scripts/maal_vaerktoejer_pr_runde.py#L83) |

## `scripts/maal_ventende_i_prompten.py`
_Hvor meget af Jarvis' synlige prompt er VENTENDE TILSTAND?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_label_of` | `(tekst)` | Identisk med `prompt_contract._label_of` — med vilje samme regel. | [src](../../../scripts/maal_ventende_i_prompten.py#L70) |
| function | `split_system_by_sections` | `(tekst)` | (navn, tegn, tokens) per blok, navngivet som runtimen navngiver sine dele. | [src](../../../scripts/maal_ventende_i_prompten.py#L77) |
| function | `_er_ventende` | `(navn)` | — | [src](../../../scripts/maal_ventende_i_prompten.py#L138) |
| function | `_del_ved_halen` | `(tekst)` | (stabilt prefix, dynamisk hale). Halen er det EFTER sentinel'en. | [src](../../../scripts/maal_ventende_i_prompten.py#L143) |
| function | `_byg` | `(provider, model, besked, session_id)` | — | [src](../../../scripts/maal_ventende_i_prompten.py#L158) |
| function | `_maal_en_del` | `(navn, tekst)` | Sektionér én del (prefix eller hale) og del tokens i ventende/andet. | [src](../../../scripts/maal_ventende_i_prompten.py#L166) |
| function | `_maal_aendring` | `(tekster)` | Hvilke sektioner ændrede sig mellem bygningerne? | [src](../../../scripts/maal_ventende_i_prompten.py#L194) |
| function | `main` | `()` | — | [src](../../../scripts/maal_ventende_i_prompten.py#L252) |

