# `scripts.04` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `scripts/primary_cache_warmer.py`
_Primary lane cache warmer._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_konfigureret_model` | `()` | Den model den SYNLIGE lane bruger lige nu. | [src](../../../scripts/primary_cache_warmer.py#L65) |
| function | `_discover_active_workspaces` | `()` | Find aktive bruger-workspaces der skal cache-warmes. | [src](../../../scripts/primary_cache_warmer.py#L123) |
| function | `_fetch_system_prompt` | `(workspace_name=…, *, tool_scope=…)` | Hent primary lane system prompt. | [src](../../../scripts/primary_cache_warmer.py#L160) |
| function | `_save_prompt_to_file` | `(content)` | Gem prompt til fil så standalone kald kan bruge det senere. | [src](../../../scripts/primary_cache_warmer.py#L250) |
| function | `_check_dedup` | `(*, force=…)` | Tjek om et kald er for nyligt. | [src](../../../scripts/primary_cache_warmer.py#L263) |
| function | `_touch_last_run` | `()` | — | [src](../../../scripts/primary_cache_warmer.py#L287) |
| function | `_nyeste_session_id` | `(*, workspace_name, user_id, tool_scope)` | Select an active session belonging to this user/workspace and mode. | [src](../../../scripts/primary_cache_warmer.py#L297) |
| function | `_fetch_warmer_tools` | `(session_id=…, *, tool_scope=…)` | Hent det tools-array som visible-chats FAKTISK sender. | [src](../../../scripts/primary_cache_warmer.py#L323) |
| function | `_build_payload` | `(system_prompt, *, session_id=…, tool_scope=…)` | Byg request body til DeepSeek chat completions. | [src](../../../scripts/primary_cache_warmer.py#L380) |
| function | `_build_headers` | `(api_key)` | — | [src](../../../scripts/primary_cache_warmer.py#L410) |
| function | `_call_api` | `(api_key, base_url, payload, *, timeout_s=…)` | Kald DeepSeek chat completions API. | [src](../../../scripts/primary_cache_warmer.py#L417) |
| function | `_insert_cost_row` | `(result)` | Indsæt warmer-kald i costs-tabellen. | [src](../../../scripts/primary_cache_warmer.py#L489) |
| function | `_rotér` | `(sti)` | Flyt filen til `.1` naar den bliver for stor. Én generation, ikke fem. | [src](../../../scripts/primary_cache_warmer.py#L543) |
| function | `_append_log` | `(entry)` | — | [src](../../../scripts/primary_cache_warmer.py#L562) |
| function | `_read_key_from_runtime_json` | `()` | Læs deepseek_api_key fra ~/.jarvis-v2/config/runtime.json. | [src](../../../scripts/primary_cache_warmer.py#L578) |
| function | `_resolve_api_key` | `(*, override=…)` | Resolve DeepSeek API key: override > env > runtime.json. | [src](../../../scripts/primary_cache_warmer.py#L588) |
| function | `warm_primary_cache` | `(*, api_key=…, base_url=…, system_prompt=…, force=…, workspace_name=…)` | Udfør ét cache-warmer kald og returnér resultat. | [src](../../../scripts/primary_cache_warmer.py#L605) |
| function | `_brugere_pr_workspace` | `()` | Map workspace-navn → bruger-id. `None` betyder «ved det ikke». | [src](../../../scripts/primary_cache_warmer.py#L685) |
| function | `_bruger_id_for_workspace` | `(workspace_name)` | Slå brugerens id op ud fra workspace-navnet. | [src](../../../scripts/primary_cache_warmer.py#L710) |
| function | `_sæt_warmer_kontekst` | `(workspace_name, *, user_id=…, session_id=…)` | Sæt BRUGERKONTEKSTEN for én workspace — ikke kun tool-scopet. | [src](../../../scripts/primary_cache_warmer.py#L730) |
| function | `_nulstil_warmer_kontekst` | `(token)` | — | [src](../../../scripts/primary_cache_warmer.py#L766) |
| function | `_warm_one_workspace` | `(workspace_name, *, api_key, base_url, dry_run, tool_scope=…, session_id=…)` | Cache-warm én bestemt workspace i ÉN mode. Logger separat per (workspace, mode). | [src](../../../scripts/primary_cache_warmer.py#L777) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/primary_cache_warmer.py#L858) |

## `scripts/prompt_dump_readable.py`
_Læsbar version af et prompt-dump (30/9-2026)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_chars` | `(obj)` | — | [src](../../../scripts/prompt_dump_readable.py#L36) |
| function | `_text` | `(m)` | — | [src](../../../scripts/prompt_dump_readable.py#L43) |
| function | `_split_user` | `(t)` | (bjoern-tegn, tool-resultat-tegn, rest) inde i ÉN user-besked. | [src](../../../scripts/prompt_dump_readable.py#L52) |
| function | `_kind` | `(i, m)` | (kategori-noegle, menneske-etikette) for én besked. | [src](../../../scripts/prompt_dump_readable.py#L69) |
| function | `_pct` | `(n, total)` | — | [src](../../../scripts/prompt_dump_readable.py#L93) |
| function | `build` | `(dump, full=…)` | — | [src](../../../scripts/prompt_dump_readable.py#L97) |
| function | `main` | `()` | — | [src](../../../scripts/prompt_dump_readable.py#L253) |

## `scripts/prompt_dump_split.py`
_Splitter et prompt-dump fra /tmp/jarvis-prompt-dumps/latest.json i sektioner._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_chars` | `(obj)` | — | [src](../../../scripts/prompt_dump_split.py#L28) |
| function | `_role_title` | `(m)` | — | [src](../../../scripts/prompt_dump_split.py#L35) |
| function | `_msg_body` | `(m)` | Indholdet som tekst — håndterer både streng og strukturerede blokke. | [src](../../../scripts/prompt_dump_split.py#L41) |
| function | `build_markdown` | `(dump)` | — | [src](../../../scripts/prompt_dump_split.py#L51) |
| function | `main` | `()` | — | [src](../../../scripts/prompt_dump_split.py#L145) |

## `scripts/prune_stale_worktrees.py`
_Sikker, dry-run-first audit og oprydning af foraeldede git-worktrees._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_is_deploy_nexus_node_modules_only` | `(st_lines)` | Sandt kun hvis samtlige status-linjer er untracked ``apps/nexus/node_modules``. | [src](../../../scripts/prune_stale_worktrees.py#L46) |
| class | `WorktreeAuditEntry` | `` | Klassifikation af ét registreret git-worktree. | [src](../../../scripts/prune_stale_worktrees.py#L59) |
| function | `_git` | `(args, *, cwd)` | — | [src](../../../scripts/prune_stale_worktrees.py#L75) |
| function | `_active_process_blob` | `()` | Saml læsbare cwd/exe/cmdline-strenge fra /proc til proces-kollisionstjek. | [src](../../../scripts/prune_stale_worktrees.py#L86) |
| function | `parse_worktree_porcelain` | `(raw)` | Parse ``git worktree list --porcelain`` til en liste af dicts. | [src](../../../scripts/prune_stale_worktrees.py#L108) |
| function | `_is_ancestor` | `(repo, commit, target_ref)` | — | [src](../../../scripts/prune_stale_worktrees.py#L125) |
| function | `_gitdir_all_merged` | `(repo, gitdir, target_ref)` | — | [src](../../../scripts/prune_stale_worktrees.py#L131) |
| function | `audit_worktrees` | `(repo, *, target_ref=…, min_age_days=…, now_ts=…, active_blob=…, protect_substrings=…)` | Auditér alle registrerede worktrees i ``repo`` uden bivirkninger. | [src](../../../scripts/prune_stale_worktrees.py#L139) |
| function | `apply_removals` | `(repo, entries)` | Fjern kun de poster som ``audit_worktrees`` har markeret ``action='remove'``. | [src](../../../scripts/prune_stale_worktrees.py#L241) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/prune_stale_worktrees.py#L272) |

## `scripts/publish_mobile_apk.py`
_Læg en ny mobil-APK op — og behold præcis én version tilbage._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `apk_navn` | `(version_code)` | — | [src](../../../scripts/publish_mobile_apk.py#L49) |
| function | `find_apksigner` | `()` | — | [src](../../../scripts/publish_mobile_apk.py#L53) |
| function | `kontroller_apk_signatur` | `(apk)` | — | [src](../../../scripts/publish_mobile_apk.py#L58) |
| function | `vaelg_hvad_der_slettes` | `(filer, ny, forrige)` | Hvilke APK'er beholdes, og hvilke ryger? | [src](../../../scripts/publish_mobile_apk.py#L80) |
| function | `_kald` | `(host, kommando, *, dry)` | Kør en kommando lokalt eller på host. Returnerer stdout. | [src](../../../scripts/publish_mobile_apk.py#L108) |
| function | `apk_version` | `(apk)` | (versionCode, versionName) læst ud af APK'ens EGEN manifest. | [src](../../../scripts/publish_mobile_apk.py#L120) |
| function | `hovedet` | `(argv=…)` | — | [src](../../../scripts/publish_mobile_apk.py#L147) |

## `scripts/record_integration_recovery.py`
_Register an owner-authorized recovery for an integration that landed without a record._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_git` | `(repo, *args)` | — | [src](../../../scripts/record_integration_recovery.py#L58) |
| function | `_first_parent` | `(repo, commit)` | — | [src](../../../scripts/record_integration_recovery.py#L64) |
| function | `_diff_sha256` | `(repo, base, commit)` | sha256 of the commit's own diff against its first parent. | [src](../../../scripts/record_integration_recovery.py#L74) |
| function | `_is_on_origin_main` | `(repo, commit)` | The deviation this recovers is 'landed on origin/main without a record'. | [src](../../../scripts/record_integration_recovery.py#L94) |
| function | `_already_recorded` | `(repo, commit)` | — | [src](../../../scripts/record_integration_recovery.py#L104) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/record_integration_recovery.py#L117) |

## `scripts/regenerate_tier1.py`
_Regenerate TIER_1_PRIORITY in copilot_tool_pruning.py from 30-day usage data._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `load_usage` | `()` | Count tool.invoked events per tool over the last WINDOW_DAYS from the runtime DB. | [src](../../../scripts/regenerate_tier1.py#L50) |
| function | `load_registered_tools` | `()` | Return the set of tool names from the live TOOL_DEFINITIONS catalog. | [src](../../../scripts/regenerate_tier1.py#L71) |
| function | `compute_new_tier1` | `(usage, registered)` | Build the new Tier-1 set: tools used >= USAGE_THRESHOLD unioned with | [src](../../../scripts/regenerate_tier1.py#L88) |
| function | `render_literal` | `(names)` | Render the tool names as the source text of a TIER_1_PRIORITY frozenset | [src](../../../scripts/regenerate_tier1.py#L96) |
| function | `replace_literal_in_file` | `(new_literal)` | Rewrite the TIER_1_PRIORITY literal in copilot_tool_pruning.py in place. | [src](../../../scripts/regenerate_tier1.py#L108) |
| function | `main` | `()` | CLI entry point: compute the new Tier-1 set and print the diff vs current. | [src](../../../scripts/regenerate_tier1.py#L129) |

## `scripts/repro_streaming_fault.py`
_Manuel repro af de tre streaming-fejl-former (Fase 0-harness)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_install_hermetic_mocks` | `(persisted, nerves)` | — | [src](../../../scripts/repro_streaming_fault.py#L50) |
| function | `main` | `()` | — | [src](../../../scripts/repro_streaming_fault.py#L77) |

## `scripts/requirements_gen.py`
_Scan core/+apps/+scripts for THIRD-PARTY top-level imports (filter stdlib + first-party)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `top_level_imports` | `(tree)` | Root module names of ABSOLUTE imports in one parsed file (relative imports ignored). | [src](../../../scripts/requirements_gen.py#L15) |
| function | `scan` | `(repo=…)` | — | [src](../../../scripts/requirements_gen.py#L29) |
| function | `third_party` | `(mods)` | — | [src](../../../scripts/requirements_gen.py#L40) |
| function | `main` | `()` | — | [src](../../../scripts/requirements_gen.py#L46) |

## `scripts/reset_heartbeat_state.py`
_Reset heartbeat scheduler state when it gets stuck._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `()` | — | [src](../../../scripts/reset_heartbeat_state.py#L36) |

## `scripts/retire_execution_budget_idempotency.py`
_Retire the unused, empty legacy budget column without discarding data._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `migrate` | `(conn, *, apply=…)` | — | [src](../../../scripts/retire_execution_budget_idempotency.py#L15) |
| function | `main` | `()` | — | [src](../../../scripts/retire_execution_budget_idempotency.py#L46) |

## `scripts/review_consent_registry.py`
_Read-only audit of CONSENT_REGISTRY.json. Deletes and modifies nothing._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `()` | — | [src](../../../scripts/review_consent_registry.py#L19) |

## `scripts/rewrite_legacy_memory_provenance.py`
_Bulk-rewrite legacy `[MEMORY.md]` / `[USER.md]` prefixes in daily memory._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `rewrite_file` | `(path, *, dry_run)` | Return (matched_lines, rewritten_lines). | [src](../../../scripts/rewrite_legacy_memory_provenance.py#L36) |
| function | `main` | `()` | — | [src](../../../scripts/rewrite_legacy_memory_provenance.py#L57) |

## `scripts/run_flade_acceptance.py`
_Reproducerbar klientaccept for G5 — flade, streaming, replay og mobil._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_basis_env` | `()` | Det arvede miljø, skåret ned til det en processtart kræver. | [src](../../../scripts/run_flade_acceptance.py#L113) |
| function | `_forbudte_i` | `(env)` | Navne i `env` der bærer produktionsidentitet eller -stier. | [src](../../../scripts/run_flade_acceptance.py#L120) |
| function | `_ledig_port` | `(undgaa=…)` | En ledig TCP-port på loopback. Undgår en allerede valgt port. | [src](../../../scripts/run_flade_acceptance.py#L128) |
| function | `_start` | `(cmd, cwd, env, log)` | Start en proces med sin uddata i en logfil. | [src](../../../scripts/run_flade_acceptance.py#L139) |
| function | `_stop` | `(proc)` | — | [src](../../../scripts/run_flade_acceptance.py#L160) |
| function | `_vent_paa` | `(url, timeout=…, headers=…)` | Vent til `url` svarer 200 — og husk HVORFOR den ikke gjorde. | [src](../../../scripts/run_flade_acceptance.py#L183) |
| function | `_bind_isolated_db` | `(home, database, base)` | Lad direkte state-opslag og db_core åbne den samme isolerede fil. | [src](../../../scripts/run_flade_acceptance.py#L209) |
| function | `_skriv_home` | `(home)` | Skriv den isolerede runtime.json og users.json. Returnerer hemmeligheden. | [src](../../../scripts/run_flade_acceptance.py#L221) |
| function | `_konfigurer_real_fold` | `(home)` | Configure a real model only inside this disposable test home. | [src](../../../scripts/run_flade_acceptance.py#L260) |
| function | `_udsted_token` | `(home, *, betroet_desk=…)` | Udsted et kortlivet token med testhemmeligheden (HOME=temp). | [src](../../../scripts/run_flade_acceptance.py#L340) |
| function | `_produktion_secret_sha` | `()` | sha256 af produktionens signeringshemmelighed — til SAMMENLIGNING. | [src](../../../scripts/run_flade_acceptance.py#L376) |
| function | `_http` | `(url, *, token=…, metode=…, krop=…, timeout=…)` | — | [src](../../../scripts/run_flade_acceptance.py#L393) |
| function | `_kendt_starttilstand` | `(api, token, session)` | Verificér at flade A i DENNE session ikke har historik endnu. | [src](../../../scripts/run_flade_acceptance.py#L417) |
| class | `Kontekst` | `` | Alt et scenarie må bruge. Ét fundament, ingen parallelle arkitekturer. | [src](../../../scripts/run_flade_acceptance.py#L442) |
| method | `Kontekst.sig` | `(self, ok, navn, detalje=…)` | — | [src](../../../scripts/run_flade_acceptance.py#L461) |
| method | `Kontekst.fejlede` | `(self)` | — | [src](../../../scripts/run_flade_acceptance.py#L465) |
| function | `_verificer_isolation` | `(k, secret)` | Bevis at miljøet er adskilt — ikke bare at det har et andet navn. | [src](../../../scripts/run_flade_acceptance.py#L469) |
| function | `_scenarie_flade` | `(k)` | Den faktiske flade i en rigtig browser — desktop-viewport. | [src](../../../scripts/run_flade_acceptance.py#L515) |
| function | `_scenarie_mobil` | `(k)` | Samme harness, mobil viewport. Ingen separat mobil-harness. | [src](../../../scripts/run_flade_acceptance.py#L520) |
| function | `_koer_browser_harness` | `(k, enhed, session)` | — | [src](../../../scripts/run_flade_acceptance.py#L525) |
| function | `_parse_checks` | `(tekst)` | `OK  navn — detalje` / `FEJL navn — detalje` → strukturerede checks. | [src](../../../scripts/run_flade_acceptance.py#L552) |
| function | `_scenarie_streaming` | `(k)` | SSE-transporten mod den isolerede API — to ruter, to sandheder. | [src](../../../scripts/run_flade_acceptance.py#L571) |
| function | `_blokke_fra_fixture` | `()` | `streamFrames.json` som den persisterede blokliste (`content_json`). | [src](../../../scripts/run_flade_acceptance.py#L609) |
| function | `_scenarie_replay_samtale` | `(k)` | Gem en assistent-besked med blokke og hent den med klientens `getSession`. | [src](../../../scripts/run_flade_acceptance.py#L629) |
| function | `_scenarie_replay` | `(k)` | Replay = samtalens blokke og fladens revisioner overlever en genindlæsning. | [src](../../../scripts/run_flade_acceptance.py#L694) |
| function | `_scenarie_degradering` | `(k)` | Hændelsen 16/12: tabel uden `type` i followup-runden — se flade_degradering. | [src](../../../scripts/run_flade_acceptance.py#L743) |
| function | `_degradering_tilfaelde` | `(k, noegle, markoer, url)` | — | [src](../../../scripts/run_flade_acceptance.py#L764) |
| function | `_scenarie_e2e` | `(k)` | Den autentificerede kæde: klient -> API -> modeludbyder -> SSE -> klient. | [src](../../../scripts/run_flade_acceptance.py#L794) |
| function | `_scenarie_fold` | `(k, *, desk=…, pwa=…, real=…)` | Unified Round, Synthesis and Fold gennem den autentificerede kæde. | [src](../../../scripts/run_flade_acceptance.py#L844) |
| function | `_scenarie_intelligent_ui` | `(k, *, modes=…, navn_ui=…)` | De fire Intelligent UI-forløb gennem den autentificerede kæde. | [src](../../../scripts/run_flade_acceptance.py#L961) |
| function | `_scenarie_code_mode` | `(k)` | Code Mode-fladen: frigivet, renderet og kvitteret i code-mode-fladen. | [src](../../../scripts/run_flade_acceptance.py#L1046) |
| function | `_koer_en_runde` | `(n, scenarier, artefakt_dir)` | Kør alle scenarier i ét isoleret miljø. Rydder op uanset udfald. | [src](../../../scripts/run_flade_acceptance.py#L1086) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/run_flade_acceptance.py#L1253) |
| function | `_sammenfatning` | `(resultat)` | Resultatet som markdown — det menneske-læsbare spejl af JSON'en. | [src](../../../scripts/run_flade_acceptance.py#L1332) |

## `scripts/run_intelligent_ui_browser_fixture.py`
_Run synthetic Desk Chat/Code smoke in an isolated user/network namespace._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `()` | — | [src](../../../scripts/run_intelligent_ui_browser_fixture.py#L24) |

## `scripts/run_isolated_api.py`
_Start the API against a throwaway database — for the standalone live probes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_account_home` | `()` | The account's home directory, even when HOME points somewhere else. | [src](../../../scripts/run_isolated_api.py#L32) |
| function | `production_db_path` | `()` | The live database, resolved the same way the runtime resolves it. | [src](../../../scripts/run_isolated_api.py#L50) |
| function | `resolve_db_path` | `(explicit=…)` | Return an isolated database path; refuse the production one. | [src](../../../scripts/run_isolated_api.py#L55) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/run_isolated_api.py#L77) |

## `scripts/ryd_ejerloese_kandidater.py`
_Ryd ejerløse kandidater i runtime_contract_candidates._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `()` | — | [src](../../../scripts/ryd_ejerloese_kandidater.py#L33) |

## `scripts/score_frozen_predictions.py`
_Scor frosne forudsigelser om min egen adfaerd — mekanisk, ikke paa hukommelse._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_kanonisk` | `(post, version=…)` | — | [src](../../../scripts/score_frozen_predictions.py#L118) |
| function | `frozen_hash` | `(post, version=…)` | Fingerprint af de felter der ikke maa aendres efter frysning. | [src](../../../scripts/score_frozen_predictions.py#L129) |
| function | `udfalds_hash` | `(post)` | Fingerprint af det udfald der blev SKREVET — None hvis intet er skrevet. | [src](../../../scripts/score_frozen_predictions.py#L148) |
| function | `_post_version` | `(post)` | Hvilken hash-regel posten blev forseglet under. | [src](../../../scripts/score_frozen_predictions.py#L162) |
| function | `_nu` | `()` | — | [src](../../../scripts/score_frozen_predictions.py#L179) |
| function | `_parse` | `(ts)` | — | [src](../../../scripts/score_frozen_predictions.py#L183) |
| function | `verificer_forsegling` | `(poster, forsegling)` | Id'er hvis frosne felter er aendret siden forseglingen blev skrevet. | [src](../../../scripts/score_frozen_predictions.py#L194) |
| function | `_arkiv_aeldste` | `()` | Foerste (aeldste) arkiverede hash pr. post-id fra governance_ledger. | [src](../../../scripts/score_frozen_predictions.py#L222) |
| function | `_arkiv_udfald` | `()` | Foerste (aeldste) arkiverede UDFALDS-hash pr. post-id. | [src](../../../scripts/score_frozen_predictions.py#L247) |
| function | `arkiver_udfald` | `(poster, ids)` | Arkivér udfaldet for netop de poster der blev scoret i DENNE koersel. | [src](../../../scripts/score_frozen_predictions.py#L272) |
| function | `stemple_versioner` | `(data)` | Saet ``_forsegling_version`` paa poster forseglet under den gamle regel. | [src](../../../scripts/score_frozen_predictions.py#L314) |
| function | `arkiver_forsegling` | `(poster)` | Skriv hashes til governance_ledger for poster der ikke er arkiveret endnu. | [src](../../../scripts/score_frozen_predictions.py#L346) |
| function | `_hent_tal` | `(conn, sql)` | Koer én laesende spoergring og returnér foerste kolonne som tal. | [src](../../../scripts/score_frozen_predictions.py#L379) |
| function | `_hent_fra_state` | `(spec)` | Laes en aggregeret vaerdi fra en state_store JSON-noegle. | [src](../../../scripts/score_frozen_predictions.py#L391) |
| function | `evaluer` | `(post, conn, nu=…)` | Afgoer om én post kan scores nu, og i saa fald om den ramte. | [src](../../../scripts/score_frozen_predictions.py#L420) |
| function | `kalibrering` | `(poster)` | Kalibrering paa HAENDELSE-niveau, ikke post-niveau. | [src](../../../scripts/score_frozen_predictions.py#L450) |
| function | `score` | `(fil=…, db=…, *, dry_run=…, nu=…, arkiver=…)` | Scor alle modne poster. Skriver kun til filen hvis noget faktisk blev scoret. | [src](../../../scripts/score_frozen_predictions.py#L537) |
| function | `_vis` | `(resultat)` | — | [src](../../../scripts/score_frozen_predictions.py#L692) |
| function | `main` | `()` | — | [src](../../../scripts/score_frozen_predictions.py#L744) |

## `scripts/seed_cognitive_state.py`
_Seed cognitive state tables with initial values based on known context._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `seed_personality_vector` | `()` | Seed personality-vektoren (confidence/stil/præferencer/fejl/styrker/baseline). | [src](../../../scripts/seed_cognitive_state.py#L33) |
| function | `seed_taste_profile` | `()` | Seed taste-profilen (kode-/design-/kommunikations-smag + evidence_count). | [src](../../../scripts/seed_cognitive_state.py#L84) |
| function | `seed_relationship_texture` | `()` | Seed relations-teksturen (humor, inside-referencer, korrektions-mønstre, | [src](../../../scripts/seed_cognitive_state.py#L118) |
| function | `seed_compass` | `()` | Seed kompas-tilstanden (bearing, rationale, open_loop_count). | [src](../../../scripts/seed_cognitive_state.py#L164) |
| function | `seed_rhythm` | `()` | Seed rytme-tilstanden ud fra nuværende UTC-time. | [src](../../../scripts/seed_cognitive_state.py#L180) |
| function | `seed_chronicle` | `()` | Seed en initial chronicle-post (2026-W14: narrativ, key_events, lessons). | [src](../../../scripts/seed_cognitive_state.py#L208) |
| function | `main` | `()` | Kør alle seed-funktioner i rækkefølge og print samlet status. | [src](../../../scripts/seed_cognitive_state.py#L241) |

## `scripts/setup_google_calendar.py`
_One-time OAuth setup for Google Calendar._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `()` | — | [src](../../../scripts/setup_google_calendar.py#L17) |

## `scripts/signal_noise_cleanup.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_signal_archive_table` | `(conn)` | — | [src](../../../scripts/signal_noise_cleanup.py#L31) |
| function | `_archive_row` | `(conn, *, table, id_column, row, reason)` | — | [src](../../../scripts/signal_noise_cleanup.py#L52) |
| function | `_row_is_noise` | `(row)` | — | [src](../../../scripts/signal_noise_cleanup.py#L87) |
| function | `cleanup_signal_noise` | `(*, db_path=…)` | — | [src](../../../scripts/signal_noise_cleanup.py#L103) |
| function | `_archive_low_support_run_audit_rows` | `(conn, *, table, id_column, keep_latest, where_clause)` | — | [src](../../../scripts/signal_noise_cleanup.py#L160) |
| function | `main` | `()` | — | [src](../../../scripts/signal_noise_cleanup.py#L191) |

## `scripts/silent_chain_verify.py`
_Bagud-maaling af tavse kaede-knaek (10/10-2026)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_kald` | `(db, since)` | Shell-kald der baerer en exit-kode — substansen bagud-maalingen kraever. | [src](../../../scripts/silent_chain_verify.py#L48) |
| function | `_knaek` | `(kald)` | Afspil den aegte detektor over historikken. | [src](../../../scripts/silent_chain_verify.py#L68) |
| function | `_lessons` | `(db)` | Hvor mange fund har detektoren selv skrevet i drift? | [src](../../../scripts/silent_chain_verify.py#L78) |
| function | `main` | `()` | — | [src](../../../scripts/silent_chain_verify.py#L88) |

## `scripts/smoke_test_startup.py`
_Smoke-test the jarvis-runtime startup path WITHOUT serving traffic._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_run_lifespan` | `()` | Import app + drive lifespan context to completion. | [src](../../../scripts/smoke_test_startup.py#L51) |
| function | `_start_vagthund` | `(started)` | Bagstopper i en TRAAD for det haeng `asyncio.wait_for` ikke kan se. | [src](../../../scripts/smoke_test_startup.py#L465) |
| function | `main` | `()` | — | [src](../../../scripts/smoke_test_startup.py#L498) |

## `scripts/tag_untagged_skills.py`
_Batch-tag untagged skills for C2 — Skills meta-tags._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `infer_tags` | `(name, description, use_when)` | Infer domain/context tags from skill metadata. | [src](../../../scripts/tag_untagged_skills.py#L81) |
| function | `update_skill_md` | `(path)` | Add tags to SKILL.md frontmatter. Returns True if changed. | [src](../../../scripts/tag_untagged_skills.py#L101) |
| function | `main` | `()` | — | [src](../../../scripts/tag_untagged_skills.py#L155) |

## `scripts/think_language_ab.py`
_Tænke-sprog A/B — snapshot og sammenligning (30/9-2026)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_roundtime_proxy` | `(conn, lane, since, until)` | Median afstand mellem på hinanden følgende runder i samme run_id. | [src](../../../scripts/think_language_ab.py#L58) |
| function | `snapshot` | `(since, until=…)` | Tag et snapshot af alle laner i vinduet [since, until). | [src](../../../scripts/think_language_ab.py#L88) |
| function | `_fmt` | `(snap)` | — | [src](../../../scripts/think_language_ab.py#L141) |
| function | `compare` | `(a, b)` | — | [src](../../../scripts/think_language_ab.py#L161) |
| function | `main` | `()` | — | [src](../../../scripts/think_language_ab.py#L185) |

## `scripts/tool_latency_report.py`
_Read-only report for visible tool latency and prompt assembly cache behavior._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_number` | `(value)` | — | [src](../../../scripts/tool_latency_report.py#L25) |
| function | `_percentile` | `(values, fraction)` | — | [src](../../../scripts/tool_latency_report.py#L31) |
| function | `_stats` | `(values)` | — | [src](../../../scripts/tool_latency_report.py#L42) |
| function | `_dominant_wait` | `(payload)` | — | [src](../../../scripts/tool_latency_report.py#L51) |
| function | `aggregate` | `(events, *, slow_ms=…)` | Aggregate already-decoded event rows without changing runtime state. | [src](../../../scripts/tool_latency_report.py#L64) |
| function | `load_events` | `(*, days, db_path=…)` | Read only the three report event kinds from a rolling UTC window. | [src](../../../scripts/tool_latency_report.py#L138) |
| function | `_fmt_stats` | `(stats)` | — | [src](../../../scripts/tool_latency_report.py#L164) |
| function | `_print_text` | `(report, *, days)` | — | [src](../../../scripts/tool_latency_report.py#L171) |
| function | `main` | `()` | — | [src](../../../scripts/tool_latency_report.py#L185) |

## `scripts/tool_result_cleanup.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `()` | — | [src](../../../scripts/tool_result_cleanup.py#L6) |

## `scripts/tool_router_bootstrap.py`
_One-shot bootstrap: generate tool tags via cheap LLM and warm embedding cache._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `()` | — | [src](../../../scripts/tool_router_bootstrap.py#L22) |

## `scripts/user_md_learned_migration.py`
_Flyt USER.md «## Durable Preferences» ind i «## Lært» (lærings-sløjfe, blok A)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_user_md_path` | `(workspace)` | — | [src](../../../scripts/user_md_learned_migration.py#L40) |
| function | `migrate` | `(*, workspace, apply)` | — | [src](../../../scripts/user_md_learned_migration.py#L48) |
| function | `main` | `()` | — | [src](../../../scripts/user_md_learned_migration.py#L118) |

## `scripts/vaert_boot_vagt.py`
_Boot-vagt paa pve i9: klassificér hver boot som REN eller CUT._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Boot` | `` | — | [src](../../../scripts/vaert_boot_vagt.py#L70) |
| method | `Boot.udfald` | `(self)` | — | [src](../../../scripts/vaert_boot_vagt.py#L79) |
| method | `Boot.varighed_s` | `(self)` | Sekunder mellem start og slut. Korte boots er i sig selv et signal. | [src](../../../scripts/vaert_boot_vagt.py#L87) |
| function | `parse_boot_liste` | `(tekst)` | `journalctl --list-boots` → Boot-objekter. Header og tomme linjer springes over. | [src](../../../scripts/vaert_boot_vagt.py#L101) |
| function | `klassificer` | `(haler)` | Journal-halen for ÉN boot → True hvis REN nedlukning, False hvis CUT. | [src](../../../scripts/vaert_boot_vagt.py#L125) |
| function | `_ssh` | `(host, kommando, timeout=…)` | — | [src](../../../scripts/vaert_boot_vagt.py#L134) |
| function | `maal` | `(host, antal=…)` | Hent boot-liste og klassificér de nyeste `antal` boots. | [src](../../../scripts/vaert_boot_vagt.py#L146) |
| function | `nye_siden` | `(boots, kendte)` | Boots der ikke er rapporteret foer. Boot-id er noeglen — idx flytter sig. | [src](../../../scripts/vaert_boot_vagt.py#L164) |
| function | `indlaes_state` | `(sti)` | — | [src](../../../scripts/vaert_boot_vagt.py#L169) |
| function | `gem_state` | `(sti, kendte)` | — | [src](../../../scripts/vaert_boot_vagt.py#L180) |
| function | `rapport` | `(boots, nye)` | — | [src](../../../scripts/vaert_boot_vagt.py#L190) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/vaert_boot_vagt.py#L219) |

## `scripts/validate_commit_attribution.py`
_Validate commit attribution for commit-msg and pre-push hooks._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_git` | `(repo, *args)` | — | [src](../../../scripts/validate_commit_attribution.py#L20) |
| function | `validate_message_file` | `(path)` | Validate one COMMIT_EDITMSG-style file. | [src](../../../scripts/validate_commit_attribution.py#L29) |
| function | `_rev_list` | `(repo, revision)` | — | [src](../../../scripts/validate_commit_attribution.py#L39) |
| function | `commits_in_enforced_range` | `(repo, baseline, from_ref, to_ref)` | Return pushed commits that are also newer than the activation baseline. | [src](../../../scripts/validate_commit_attribution.py#L47) |
| function | `validate_range` | `(repo, commits)` | Return validation failures keyed by commit hash. | [src](../../../scripts/validate_commit_attribution.py#L68) |
| function | `_print_failures` | `(failures)` | — | [src](../../../scripts/validate_commit_attribution.py#L88) |
| function | `_pre_push` | `(repo)` | — | [src](../../../scripts/validate_commit_attribution.py#L95) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/validate_commit_attribution.py#L122) |

## `scripts/verify_capability_reconciliation.py`
_commit-msg-vagt: en ændret tool-kontrakt skal vurderes mod promptlaget._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `GitUtilgaengelig` | `` | git kunne ikke køre her (ikke et repo, eller git mangler). | [src](../../../scripts/verify_capability_reconciliation.py#L36) |
| function | `_git` | `(*args)` | — | [src](../../../scripts/verify_capability_reconciliation.py#L40) |
| function | `er_kontrakt` | `(sti)` | — | [src](../../../scripts/verify_capability_reconciliation.py#L51) |
| function | `navne_fra_diff` | `(diff)` | Værktøjsnavne på tilføjede/fjernede linjer, dedupliceret, stabil orden. | [src](../../../scripts/verify_capability_reconciliation.py#L55) |
| function | `prompt_filer` | `(rod)` | — | [src](../../../scripts/verify_capability_reconciliation.py#L67) |
| function | `rammer` | `(navne, rod)` | navn -> prompt-filer der nævner det som helt ord. | [src](../../../scripts/verify_capability_reconciliation.py#L75) |
| function | `main` | `(argv)` | — | [src](../../../scripts/verify_capability_reconciliation.py#L92) |

## `scripts/verify_commit_test_evidence.py`
_Require named test files when a commit message reports test counts._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `has_traceable_test_count` | `(message)` | The file names identify what to rerun; they do not prove the count. | [src](../../../scripts/verify_commit_test_evidence.py#L16) |
| function | `main` | `(argv)` | — | [src](../../../scripts/verify_commit_test_evidence.py#L21) |

## `scripts/verify_fase_a.py`
_Fase A acceptance (kør på containeren). Beviser aldrig-tør-bunden:_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `check_selection_floor_no_raise` | `()` | — | [src](../../../scripts/verify_fase_a.py#L9) |
| function | `check_balancer_floor_no_raise` | `()` | — | [src](../../../scripts/verify_fase_a.py#L21) |
| function | `check_central_visibility` | `()` | — | [src](../../../scripts/verify_fase_a.py#L33) |

## `scripts/verify_guard_tests.py`
_Vagt over vagterne: hver hook skal have en test der ser den sige nej._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `vagter` | `()` | Modulnavne på de scripts hookene kører. | [src](../../../scripts/verify_guard_tests.py#L38) |
| function | `_tester_der_naevner` | `(modul)` | — | [src](../../../scripts/verify_guard_tests.py#L45) |
| function | `mangler` | `()` | (vagt, årsag) for hver vagt uden en test der ser den afvise. | [src](../../../scripts/verify_guard_tests.py#L56) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/verify_guard_tests.py#L69) |

## `scripts/verify_history_reads.py`
_Vagt: ingen NYE kaldere der læser en hel samtale-historik synkront._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_navn` | `(node)` | — | [src](../../../scripts/verify_history_reads.py#L49) |
| function | `fund_i_fil` | `(sti)` | — | [src](../../../scripts/verify_history_reads.py#L54) |
| function | `_filer` | `(a)` | — | [src](../../../scripts/verify_history_reads.py#L76) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/verify_history_reads.py#L92) |

## `scripts/verify_memory_status.py`
_Skraldespærre mod statuspåstande i MEMORY.md der ikke kan efterprøves._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_qf_loft` | `()` | Promptens FAKTISKE klip-loft for QUICK_FACTS — læst fra kilden. | [src](../../../scripts/verify_memory_status.py#L164) |
| function | `quick_facts_brud` | `(sti)` | QUICK_FACTS.md skal være et OPSLAG — ikke en hukommelsesbank. | [src](../../../scripts/verify_memory_status.py#L201) |
| function | `_filer` | `()` | De vogtede filer — stien løses ved KALDSTID, ikke ved import. | [src](../../../scripts/verify_memory_status.py#L240) |
| function | `fund_i_fil` | `(sti)` | (linjenummer, tekst) for hver `## `-overskrift der er en påstand uden spor. | [src](../../../scripts/verify_memory_status.py#L263) |
| function | `fund_i_broedtekst` | `(sti)` | (linjenummer, tekst) for hver brødtekst-linje der er en påstand uden spor. | [src](../../../scripts/verify_memory_status.py#L275) |
| function | `_navn` | `(sti)` | Kort, entydigt navn til grundlinjen: <workspace>/<fil>. | [src](../../../scripts/verify_memory_status.py#L301) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/verify_memory_status.py#L306) |

## `scripts/verify_notes.py`
_Vagt: en note skal have en status, en slags, og sine fire overskrifter._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `noter` | `()` | Kun noter i den NYE form. Den flade bunke er frosset og røres ikke. | [src](../../../scripts/verify_notes.py#L39) |
| function | `fejl_i` | `(sti)` | — | [src](../../../scripts/verify_notes.py#L50) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/verify_notes.py#L67) |

## `scripts/verify_persistens.py`
_Vagt: et nyt varigt format skal skrives ind i registret med en dato._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_strengkonstanter` | `(traeet)` | Modul-globale strenge, så `save_json(_NAVN, …)` kan slås op. | [src](../../../scripts/verify_persistens.py#L51) |
| function | `_jsonl_stier` | `(traeet, konst)` | Filnavne på JSONL-filer der ÅBNES til skrivning i modulet. | [src](../../../scripts/verify_persistens.py#L77) |
| function | `_filnavn_fra` | `(udtryk, konst)` | Træk det sidste filnavn ud af `_LOG_PATH` eller `dir / "x.jsonl"`. | [src](../../../scripts/verify_persistens.py#L105) |
| function | `noegler_i_traeet` | `()` | nøgle -> filer der skriver eller læser den. | [src](../../../scripts/verify_persistens.py#L118) |
| function | `_modulbeskrivelse` | `(rel_sti)` | Første linje af ejerens modul-docstring, eller en UDFYLD-plads. | [src](../../../scripts/verify_persistens.py#L154) |
| function | `_register` | `()` | — | [src](../../../scripts/verify_persistens.py#L166) |
| function | `_egne_noder` | `(scope)` | Noderne i et scope uden at gå ind i indlejrede funktioner og klasser. | [src](../../../scripts/verify_persistens.py#L184) |
| function | `_sql_tekst` | `(udtryk, navne, set_foer=…)` | Den statisk kendte tekst i et SQL-argument. | [src](../../../scripts/verify_persistens.py#L195) |
| function | `_bindinger` | `(scope)` | navn -> udtryk; ``None`` når navnet ikke har én entydig værdi. | [src](../../../scripts/verify_persistens.py#L212) |
| function | `_koerte_sql` | `(traeet)` | SQL der gives til et execute-kald, renset for kommentarer og literaler. | [src](../../../scripts/verify_persistens.py#L231) |
| function | `_bruger_tabellen` | `(sql, tabel)` | Er ``tabel`` — hele navnet — målet for en SQL-operation? | [src](../../../scripts/verify_persistens.py#L247) |
| function | `_i_ejer_filen` | `(noegle, post)` | Bruger ejer-filen stadig nøglen som tabel i en SQL-operation? | [src](../../../scripts/verify_persistens.py#L258) |
| function | `afvigelser` | `()` | (uregistrerede nøgler, registrerede nøgler ingen rører længere). | [src](../../../scripts/verify_persistens.py#L282) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/verify_persistens.py#L292) |

## `scripts/verify_silent_except.py`
_Vagt: en slugt undtagelse skal navngives, og dens `try` skal være kort._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_er_tavs` | `(handler)` | Sluger denne handler fejlen uden at sige noget? | [src](../../../scripts/verify_silent_except.py#L51) |
| function | `_naevner_fejlen` | `(handler, kommentarlinjer)` | Er der en forklaring? En kommentar på `except`-linjen eller i kroppen. | [src](../../../scripts/verify_silent_except.py#L59) |
| function | `_kommentarlinjer` | `(sti)` | — | [src](../../../scripts/verify_silent_except.py#L70) |
| function | `fund_i_fil` | `(sti)` | (linje, årsag) for hver tavs handler uden forklaring. | [src](../../../scripts/verify_silent_except.py#L81) |
| function | `_filer` | `(argumenter)` | — | [src](../../../scripts/verify_silent_except.py#L102) |
| function | `_laes_grundlinje` | `()` | — | [src](../../../scripts/verify_silent_except.py#L118) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/verify_silent_except.py#L125) |

